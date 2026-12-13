"""Render the job's 9:16 video and thumbnail; persist stderr on failure."""

import asyncio
import shutil
import time
import uuid
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.enums import LogLevel, MediaType
from app.models.job import Job
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.models.video import Video
from app.services.image.utils import prepare_video_frame
from app.services.logging import log_event
from app.services.media_service import store_media_file
from app.services.music.music_service import track_path
from app.services.music.selection import track_notes
from app.services.settings_service import RuntimeSettings
from app.services.storage import StorageBackend
from app.services.video.beats import AudioAnalysis, analyze_audio
from app.services.video.command_builder import (
    RenderOptions,
    build_render_command,
    build_thumbnail_command,
)
from app.services.video.end_card import make_end_card
from app.services.video.ffmpeg import FFmpegError, command_to_string, probe, run_command
from app.services.video.frame_analysis import FrameInfo, analyze_frame, hero_first
from app.services.video.timeline import Timeline, plan_timeline

SERVICE = "VideoRenderer"


def options_from_runtime(runtime: RuntimeSettings) -> RenderOptions:
    return RenderOptions(
        width=runtime.video_width,
        height=runtime.video_height,
        fps=runtime.video_fps,
        image_duration=runtime.image_duration,
        transition=runtime.video_transition,
        transition_duration=runtime.transition_duration,
        zoom_intensity=runtime.zoom_intensity,
    )


def uses_end_card(runtime: RuntimeSettings) -> bool:
    # In "ai" mode the photos already carry AI-written text; an end card would only repeat it.
    return runtime.video_end_card and runtime.configured_branding is not None and runtime.branding_mode == "overlay"


def planned_seconds(runtime: RuntimeSettings, photos: int) -> float:
    """Video length for `photos` photos before beat snapping (used to prefer tracks that are long enough)."""

    return plan_timeline(
        max(1, photos), options_from_runtime(runtime), smart_motion=runtime.video_smart_motion, beat_sync=False, end_card=uses_end_card(runtime), seed=0
    ).total


def music_start(track: MusicTrack | None) -> float:
    """Where the music really kicks in, from the track's listening notes."""

    notes = track_notes(track) if track is not None else None
    return float(notes.get("start_offset") or 0.0) if notes else 0.0


class VideoRenderer:
    def __init__(self, session: AsyncSession, *, settings: Settings, storage: StorageBackend) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage

    async def _prepare_frames(self, images: list[MediaFile], workdir: Path, options: RenderOptions) -> list[FrameInfo]:
        semaphore = asyncio.Semaphore(4)

        def prepare_and_analyze(source: Path, target: Path) -> FrameInfo:
            prepare_video_frame(source, target, options.width, options.height)
            return analyze_frame(source, target)

        async def prepare(index: int, media: MediaFile) -> FrameInfo:
            async with semaphore:
                source = await self.storage.local_path(media.storage_path)
                return await asyncio.to_thread(prepare_and_analyze, source, workdir / f"frame_{index:03d}.jpg")

        return list(await asyncio.gather(*(prepare(i, m) for i, m in enumerate(images))))

    async def _analyze_music(self, job: Job, audio: Path, start: float = 0.0) -> AudioAnalysis | None:
        try:
            return await analyze_audio(self.settings.ffmpeg_path, audio, start=start)
        except (RuntimeError, OSError) as exc:
            await log_event(service=SERVICE, event="music.beat_analysis_failed", message=f"Beat analysis skipped: {exc}", level=LogLevel.WARNING, job_id=job.id)
            return None

    async def plan(
        self,
        job: Job,
        images: list[MediaFile],
        workdir: Path,
        *,
        runtime: RuntimeSettings,
        options: RenderOptions,
        audio: Path | None,
        audio_start: float = 0.0,
    ) -> tuple[list[Path], Timeline, dict]:
        """Prepare frames and decide order, timing, motion and transitions (no AI calls)."""

        infos = await self._prepare_frames(images, workdir, options)
        if runtime.video_smart_order:
            infos = hero_first(infos)
        analysis = await self._analyze_music(job, audio, audio_start) if audio is not None else None
        branding = runtime.configured_branding
        end_card = uses_end_card(runtime)
        frames = [info.path for info in infos]
        if end_card:
            card = workdir / "end_card.jpg"
            await asyncio.to_thread(make_end_card, frames[0], card, options.width, options.height, branding)
            frames.append(card)
        timeline = plan_timeline(
            len(infos),
            options,
            focal_points=[info.focal for info in infos],
            audio=analysis,
            smart_motion=runtime.video_smart_motion,
            beat_sync=runtime.video_beat_sync,
            end_card=end_card,
            text_safe=branding is not None,
        )
        details = {
            "order": [int(info.path.stem.split("_")[-1]) for info in infos],
            "bpm": timeline.bpm,
            "beat_confidence": analysis.confidence if analysis else None,
            "audio_offset": timeline.audio_offset,
            "music_start": audio_start,
            "end_card": end_card,
            "motions": [c.motion for c in timeline.clips],
            "transitions": [c.transition for c in timeline.clips[:-1]],
            "duration": timeline.total,
        }
        return frames, timeline, details

    async def render(
        self,
        job: Job,
        images: list[MediaFile],
        *,
        runtime: RuntimeSettings,
        track: MusicTrack | None,
    ) -> Video:
        options = options_from_runtime(runtime)
        workdir = self.storage.temp_dir(f"{job.code}-render-{uuid.uuid4().hex[:8]}")
        await self.session.execute(update(Video).where(Video.job_id == job.id).values(is_current=False))
        video = Video(
            job_id=job.id,
            music_track_id=track.id if track else None,
            status="RENDERING",
            is_current=True,
            render_settings={**options.__dict__, "images": len(images), "music": track.title if track else None},
        )
        self.session.add(video)
        await self.session.commit()

        audio = track_path(self.settings, track) if track else None
        if audio is not None and not audio.exists():
            await log_event(
                service=SERVICE,
                event="music.missing_file",
                message=f"Music file missing on disk ({track.file}); rendering with silent audio",
                level=LogLevel.WARNING,
                job_id=job.id,
            )
            audio = None

        await log_event(
            service=SERVICE,
            event="video_render.started",
            message=f"Video rendering started: {len(images)} images, {options.width}x{options.height} @ {options.fps}fps, transition '{options.transition}'",
            job_id=job.id,
        )
        started = time.monotonic()
        command: list[str] = []
        try:
            frames, timeline, details = await self.plan(
                job, images, workdir, runtime=runtime, options=options, audio=audio, audio_start=music_start(track) if audio else 0.0
            )
            video.render_settings = {**(video.render_settings or {}), **details}
            beat = f"cuts on the beat at {timeline.bpm} BPM" if timeline.bpm else "fixed timing (no clear beat or beat sync off)"
            await log_event(
                service=SERVICE,
                event="video_render.planned",
                message=f"Render plan: {timeline.total}s, photo #{details['order'][0] + 1} first, {beat}" + (", end card" if details["end_card"] else ""),
                job_id=job.id,
                details=details,
            )
            output = workdir / "video.mp4"
            command = build_render_command(
                ffmpeg=self.settings.ffmpeg_path, frames=frames, output=output, options=options, audio=audio, timeline=timeline
            )
            video.ffmpeg_command = command_to_string(command)
            _, stderr = await run_command(command, timeout=self.settings.ffmpeg_timeout_seconds)

            thumb_path = workdir / "thumbnail.jpg"
            await run_command(
                build_thumbnail_command(ffmpeg=self.settings.ffmpeg_path, video=output, output=thumb_path),
                timeout=60,
            )
            info = await probe(self.settings.ffprobe_path, output)

            video_media = await store_media_file(
                self.session,
                job_id=job.id,
                job_code=job.code,
                media_type=MediaType.VIDEO,
                source=output,
                mime_type="video/mp4",
                original_filename=f"{job.code}.mp4",
                width=info.width,
                height=info.height,
                storage=self.storage,
            )
            thumb_media = await store_media_file(
                self.session,
                job_id=job.id,
                job_code=job.code,
                media_type=MediaType.THUMBNAIL,
                source=thumb_path,
                mime_type="image/jpeg",
                original_filename=f"{job.code}_thumbnail.jpg",
                storage=self.storage,
            )
            video.media_file_id = video_media.id
            video.thumbnail_file_id = thumb_media.id
            video.width, video.height = info.width, info.height
            video.duration, video.fps = info.duration, info.fps
            video.codec, video.audio_codec = info.codec, info.audio_codec
            video.size = info.size
            video.status = "READY"
            video.ffmpeg_stderr = stderr[-4000:] or None
            video.render_seconds = round(time.monotonic() - started, 2)
            await self.session.commit()
        except FFmpegError as exc:
            video.status = "FAILED"
            video.error = str(exc)
            video.ffmpeg_stderr = exc.stderr or str(exc)
            video.ffmpeg_command = video.ffmpeg_command or exc.command or None
            video.render_seconds = round(time.monotonic() - started, 2)
            await self.session.commit()
            await log_event(
                service=SERVICE,
                event="video_render.ffmpeg_error",
                message=f"FFmpeg failed: {exc}",
                level=LogLevel.ERROR,
                job_id=job.id,
                details={"stderr_tail": (exc.stderr or "")[-2000:]},
            )
            raise
        except Exception as exc:
            video.status = "FAILED"
            video.error = str(exc)
            await self.session.commit()
            raise
        finally:
            await asyncio.to_thread(shutil.rmtree, workdir, True)

        await log_event(
            service=SERVICE,
            event="video_render.completed",
            message=f"Video rendering completed: {info.duration}s, {info.width}x{info.height}, {round((info.size or 0) / 1_048_576, 2)}MB",
            level=LogLevel.SUCCESS,
            job_id=job.id,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return video
