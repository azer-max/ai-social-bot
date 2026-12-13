"""Video steps and the re-render task."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import AppError
from app.database import SessionLocal
from app.models.enums import JobStatus, LogLevel, StepName
from app.models.job import Job
from app.models.music import MusicTrack
from app.services.jobs.job_service import get_job, mark_failed, reset_steps, set_status, track_step
from app.services.logging import log_event
from app.services.settings_service import RuntimeSettings, get_runtime_settings
from app.services.storage import StorageBackend
from app.services.telegram.notifier import TelegramNotifier
from app.services.video.renderer import VideoRenderer
from app.workers.ai import originals_for, processed_for


async def images_for_video(session: AsyncSession, job: Job) -> list:
    processed = await processed_for(session, job.id)
    by_source: dict = {}
    for item in processed:
        by_source.setdefault(item.source_media_id, item)
    originals = await originals_for(session, job.id)
    ordered = [by_source.get(o.id, o) for o in originals]
    return ordered


async def step_render(session: AsyncSession, job: Job, runtime: RuntimeSettings, storage: StorageBackend, settings: Settings, track: MusicTrack | None) -> None:
    await set_status(session, job, JobStatus.RENDERING_VIDEO, progress=85, message="Rendering video…")
    async with track_step(session, job, StepName.RENDER_VIDEO, service="VideoRenderer"):
        images = await images_for_video(session, job)
        if not images:
            raise AppError("No images available to render")
        renderer = VideoRenderer(session, settings=settings, storage=storage)
        await renderer.render(job, images, runtime=runtime, track=track)


async def rerender_video(ctx: dict, job_id: str, notify: bool = False) -> None:
    """Re-render with the job's current images and track. `notify` sends the result to Telegram."""

    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    async with SessionLocal() as session:
        job = await get_job(session, uuid.UUID(job_id))
        runtime = await get_runtime_settings(session)
        track = await session.get(MusicTrack, job.music_track_id) if job.music_track_id else None
        await reset_steps(session, job, [StepName.RENDER_VIDEO])
        notifier = TelegramNotifier(session, settings=settings, storage=storage)
        try:
            await step_render(session, job, runtime, storage, settings, track)
        except Exception as exc:
            await mark_failed(session, job, f"Video re-render failed: {exc}")
            if notify:
                await notifier.notify_failed(job)
            return
        await set_status(session, job, JobStatus.READY_FOR_REVIEW, progress=100, message="Ready for review")
        await log_event(service="VideoRenderer", event="video.rerendered", message="Video re-rendered", level=LogLevel.SUCCESS, job_id=job.id)
        if notify:
            await notifier.notify_rerendered(job, track)
