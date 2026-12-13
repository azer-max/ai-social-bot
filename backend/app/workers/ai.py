"""AI steps: analysis, image enhancement, copywriting, music selection, regeneration tasks."""

import asyncio
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import AppError, ExternalAPIError, NotConfiguredError
from app.database import SessionLocal
from app.models.base import utcnow
from app.models.enums import ImageMode, JobStatus, LogLevel, MediaType, PromptType, StepName
from app.models.job import Job
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.services.ai.base import ImageInput, ImageResult
from app.services.ai.gemini_service import GeminiService
from app.services.ai.json_utils import render_prompt
from app.services.ai.prompt_service import get_active_prompt
from app.services.events import publish_event
from app.services.image.batch import BatchRequest, get_batch_client
from app.services.image.branding import Branding
from app.services.image.image_processor import ImageProcessor
from app.services.image.providers import get_image_provider
from app.services.image.utils import to_jpeg
from app.services.jobs.job_service import (
    complete_step,
    fail_step,
    get_job,
    get_step,
    set_progress,
    set_status,
    start_step,
    track_step,
)
from app.services.logging import log_event
from app.services.music.music_service import (
    analysis_mood,
    describe_track,
    pick_track,
    playable_tracks,
    recent_track_ids,
    resolve_recommendation,
    tracks_for_prompt,
)
from app.services.music.selection import brief_for_job, score_track
from app.services.settings_service import RuntimeSettings, get_runtime_settings
from app.services.storage import StorageBackend
from app.services.video.renderer import planned_seconds

MAX_ANALYSIS_IMAGES = 16
DETAILS_BATCH = 10
# Providers that follow the text prompt; upscalers (fal, replicate) and local ignore it.
PROMPT_DRIVEN_PROVIDERS = {"gemini", "mock"}
BATCH_SERVICE = "ImageBatch"


async def originals_for(session: AsyncSession, job_id: uuid.UUID) -> list[MediaFile]:
    return list(
        (
            await session.execute(
                select(MediaFile)
                .where(MediaFile.job_id == job_id, MediaFile.type == MediaType.ORIGINAL_IMAGE, MediaFile.is_deleted.is_(False))
                .order_by(MediaFile.position)
            )
        ).scalars()
    )


async def processed_for(session: AsyncSession, job_id: uuid.UUID) -> list[MediaFile]:
    return list(
        (
            await session.execute(
                select(MediaFile)
                .where(MediaFile.job_id == job_id, MediaFile.type == MediaType.PROCESSED_IMAGE, MediaFile.is_deleted.is_(False))
                .order_by(MediaFile.position, MediaFile.created_at.desc())
            )
        ).scalars()
    )


def _summary(analysis: dict[str, Any] | None) -> str:
    if not analysis:
        return "general lifestyle content"
    parts = [str(analysis.get(k)) for k in ("theme", "subject", "style", "location") if analysis.get(k)]
    return ", ".join(parts) or "general lifestyle content"


async def _preview_jpegs(storage: StorageBackend, originals: list[MediaFile]) -> list[ImageInput]:
    async def one(media: MediaFile) -> ImageInput:
        jpeg, _, _ = await asyncio.to_thread(to_jpeg, await storage.read(media.storage_path), max_side=1024, quality=85)
        return ImageInput(jpeg, "image/jpeg")

    return list(await asyncio.gather(*(one(media) for media in originals)))


async def fetch_image_details(
    session: AsyncSession, job: Job, originals: list[MediaFile], images: list[ImageInput], runtime: RuntimeSettings, settings: Settings
) -> dict[uuid.UUID, dict[str, str]]:
    """Per-photo editing details from the text model, one call per DETAILS_BATCH photos."""

    service = GeminiService(session, settings=settings, max_retries=runtime.max_retries, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list)
    details: dict[uuid.UUID, dict[str, str]] = {}
    for start in range(0, len(originals), DETAILS_BATCH):
        chunk = originals[start : start + DETAILS_BATCH]
        described = await service.describe_images(job, images[start : start + DETAILS_BATCH])
        details.update({media.id: item for media, item in zip(chunk, described, strict=True)})
    return details


async def _wants_image_details(session: AsyncSession, job: Job, runtime: RuntimeSettings) -> bool:
    return (
        job.image_mode != ImageMode.ORIGINAL
        and runtime.image_enhancement_enabled
        and runtime.image_provider == "gemini"
        and "image_details" in await _enhancement_template(session)
    )


async def _prefetch_image_details(
    job: Job, originals: list[MediaFile], images: list[ImageInput], runtime: RuntimeSettings, settings: Settings
) -> dict[str, dict[str, str]] | None:
    """Runs alongside the analysis call on its own session (an AsyncSession is not safe to share)."""

    try:
        async with SessionLocal() as own:
            details = await fetch_image_details(own, job, originals, images, runtime, settings)
            await own.commit()
    except Exception as exc:  # the image step fetches the details itself when this fails
        await log_event(
            service="ImageProcessor",
            event="image_details.prefetch_failed",
            message=f"Per-image details not prefetched ({exc}); they will be requested before editing",
            level=LogLevel.WARNING,
            job_id=job.id,
        )
        return None
    return {str(media_id): item for media_id, item in details.items()}


async def cached_image_details(session: AsyncSession, job: Job) -> dict[uuid.UUID, dict[str, str]]:
    step = await get_step(session, job.id, StepName.ANALYZE)
    cached = (step.details or {}).get("image_details") or {}
    result = {}
    for key, value in cached.items():
        try:
            result[uuid.UUID(key)] = value
        except ValueError:
            continue
    return result


async def step_analyze(session: AsyncSession, job: Job, runtime: RuntimeSettings, storage: StorageBackend, settings: Settings) -> None:
    await set_status(session, job, JobStatus.ANALYZING, progress=18, message="Analyzing images with AI…")
    async with track_step(session, job, StepName.ANALYZE, service="GeminiService") as step:
        originals = await originals_for(session, job.id)
        if not originals:
            raise AppError("No images to analyze")
        wants_details = await _wants_image_details(session, job, runtime)
        previews = await _preview_jpegs(storage, originals if wants_details else originals[:MAX_ANALYSIS_IMAGES])
        prefetch = (
            asyncio.create_task(_prefetch_image_details(job, originals, previews, runtime, settings)) if wants_details else None
        )
        try:
            service = GeminiService(session, settings=settings, max_retries=runtime.max_retries, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list)
            job.analysis = await service.analyze_images(job, previews[:MAX_ANALYSIS_IMAGES])
            await session.commit()
        except BaseException:
            if prefetch is not None:
                prefetch.cancel()
                await asyncio.gather(prefetch, return_exceptions=True)
            raise
        if prefetch is not None:
            details = await prefetch
            if details:
                step.details = {**(step.details or {}), "image_details": details}
                await session.commit()


def format_image_details(details: dict[str, str]) -> str:
    if not details:
        return ""
    subject = "a model wearing the clothes" if details.get("subject") == "model" else "clothing only (no person)"
    lines = [f"This photo shows {subject}." + (f" {details['scene']}" if details.get("scene") else "")]
    if details.get("keep"):
        lines.append(f"Keep exactly as in the photo: {details['keep']}")
    if details.get("remove") and details["remove"].lower() not in ("nothing", "none"):
        lines.append(f"Remove completely: {details['remove']}")
    return "\n".join(lines)


def spell_out(text: str) -> str:
    """Letters separated by spaces, words by ' / ', so the image model can copy Arabic letter by letter."""
    return " / ".join(" ".join(word) for word in text.split())


def branding_variables(branding: Branding | None) -> dict[str, str]:
    title, subtitle, footer = (branding.title, branding.subtitle, branding.footer) if branding else ("", "", "")
    spelled = [f'"{line.strip()}" = {spell_out(line)}' for line in (title, subtitle) if line.strip()]
    return {
        "branding_title": title.strip(),
        "branding_subtitle": subtitle.strip(),
        "branding_footer": footer.strip(),
        "branding_spelling": "\n".join(spelled),
    }


async def image_prompts(
    session: AsyncSession,
    job: Job,
    originals: list[MediaFile],
    template: str,
    provider_name: str,
    runtime: RuntimeSettings,
    storage: StorageBackend,
    settings: Settings,
    cached_details: dict[uuid.UUID, dict[str, str]] | None = None,
) -> tuple[str, dict[uuid.UUID, str] | None]:
    """Shared prompt plus, when the template asks for {{image_details}}, one prompt per photo.

    Details come from `cached_details` (prefetched during analysis) when they cover every photo, otherwise
    from one text-model call per batch of photos; any failure falls back to the shared prompt.
    """

    variables = {"analysis": _summary(job.analysis), "image_details": "", **branding_variables(runtime.prompt_branding)}
    shared = render_prompt(template, variables)
    if provider_name not in PROMPT_DRIVEN_PROVIDERS or "image_details" not in template:
        return shared, None
    try:
        if cached_details and all(media.id in cached_details for media in originals):
            details = cached_details
        else:
            details = await fetch_image_details(session, job, originals, await _preview_jpegs(storage, originals), runtime, settings)
        prompts = {
            media.id: render_prompt(template, {**variables, "image_details": format_image_details(details.get(media.id, {}))})
            for media in originals
        }
    except (ExternalAPIError, NotConfiguredError) as exc:
        await log_event(
            service="ImageProcessor",
            event="image_details.failed",
            message=f"Per-image details unavailable ({exc}); using the shared prompt for every photo",
            level=LogLevel.WARNING,
            job_id=job.id,
        )
        return shared, None
    await log_event(service="ImageProcessor", event="image_details.ready", message=f"Built {len(prompts)} per-image prompt(s)", job_id=job.id)
    return shared, prompts


async def step_process_images(
    session: AsyncSession, job: Job, runtime: RuntimeSettings, storage: StorageBackend, settings: Settings, *, force: bool = False
) -> list[MediaFile] | None:
    """Processed images, or None when they were sent to the Gemini Batch API and the pipeline must wait."""

    skip_ai = job.image_mode == ImageMode.ORIGINAL
    await set_status(session, job, JobStatus.PROCESSING_IMAGES, progress=25, message="Preparing original images…" if skip_ai else "Enhancing images…")
    if not skip_ai and runtime.job_uses_image_batch(job.image_mode):
        return await submit_image_batch(session, job, runtime, storage, settings, force=force)
    async with track_step(session, job, StepName.PROCESS_IMAGES, service="ImageProcessor"):
        originals = await originals_for(session, job.id)
        provider = None
        prompt = ""
        if skip_ai:
            prompts = None
            await log_event(service="ImageProcessor", event="image_processing.ai_skipped", message="AI image editing skipped for this job: using the original photos", job_id=job.id)
        elif runtime.image_enhancement_enabled:
            provider = get_image_provider(settings, runtime.image_provider, gemini_image_model=runtime.gemini_image_model)
            try:
                template = (await get_active_prompt(session, PromptType.IMAGE_ENHANCEMENT)).prompt
            except NotConfiguredError:
                template = "Enhance lighting, color and sharpness. Keep composition identical. Context: {{analysis}}"
            prompt, prompts = await image_prompts(
                session, job, originals, template, provider.name, runtime, storage, settings, await cached_image_details(session, job)
            )
        else:
            prompts = None

        async def progress(done: int, total: int) -> None:
            pct = 25 + int(45 * done / max(total, 1))
            await set_progress(session, job, pct, f"Processing {done} / {total} images")

        processor = ImageProcessor(
            session,
            settings=settings,
            storage=storage,
            provider=provider,
            concurrency=runtime.image_concurrency,
            max_retries=runtime.max_retries,
            # Without the AI there is nobody to write "ai"-mode branding, so the system draws it.
            branding=runtime.configured_branding if skip_ai else runtime.branding,
        )
        previous = await processed_for(session, job.id) if force else []
        results = await processor.process_batch(job, originals, prompt=prompt, on_progress=progress, force=force, prompts=prompts)
        for item in previous:
            item.is_deleted = True
        await session.commit()
        return results


async def _enhancement_template(session: AsyncSession) -> str:
    try:
        return (await get_active_prompt(session, PromptType.IMAGE_ENHANCEMENT)).prompt
    except NotConfiguredError:
        return "Enhance lighting, color and sharpness. Keep composition identical. Context: {{analysis}}"


async def submit_image_batch(
    session: AsyncSession, job: Job, runtime: RuntimeSettings, storage: StorageBackend, settings: Settings, *, force: bool = False
) -> list[MediaFile] | None:
    """Send every photo that still needs editing as one Batch API job; the step stays RUNNING until it is collected."""

    await start_step(session, job, StepName.PROCESS_IMAGES)
    try:
        originals = await originals_for(session, job.id)
        existing = {} if force else await ImageProcessor(
            session, settings=settings, storage=storage, provider=None, concurrency=1, max_retries=0
        ).existing_processed(job.id)
        todo = [item for item in originals if item.id not in existing]
        if not todo:
            await complete_step(session, job, StepName.PROCESS_IMAGES)
            return [existing[item.id] for item in originals if item.id in existing]
        provider = get_image_provider(settings, "gemini", gemini_image_model=runtime.gemini_image_model)
        prompt, prompts = await image_prompts(
            session, job, todo, await _enhancement_template(session), provider.name, runtime, storage, settings, await cached_image_details(session, job)
        )
        requests = []
        for media in todo:
            prepared, _, _ = await asyncio.to_thread(to_jpeg, await storage.read(media.storage_path), max_side=2048, quality=92)
            requests.append(BatchRequest(str(media.id), ImageInput(prepared, "image/jpeg"), (prompts or {}).get(media.id, prompt)))
        client = get_batch_client(settings, storage)
        name = await client.submit(requests, model=runtime.gemini_image_model, display_name=f"{job.code}-images")
    except Exception as exc:
        await session.rollback()
        await session.refresh(job)
        await fail_step(session, job, StepName.PROCESS_IMAGES, exc, service=BATCH_SERVICE)
        raise

    job.ai_batch = {
        "name": name,
        "state": "JOB_STATE_PENDING",
        "model": runtime.gemini_image_model,
        "keys": [str(media.id) for media in todo],
        "force": force,
        "mock": client.is_mock,
        "submitted_at": utcnow().isoformat(),
        "polls": 0,
    }
    (await get_step(session, job.id, StepName.PROCESS_IMAGES)).details = {"batch": name, "images": len(todo)}
    await set_status(session, job, JobStatus.WAITING_FOR_AI_BATCH, progress=30, message=f"Waiting for AI batch ({len(todo)} photo(s))…")
    await log_event(
        service=BATCH_SERVICE,
        event="image_batch.submitted",
        message=f"Sent {len(todo)} photo(s) to the Gemini Batch API as {name} ({runtime.gemini_image_model})",
        level=LogLevel.SUCCESS,
        job_id=job.id,
        details={"batch": name, "images": len(todo), "skipped_existing": len(existing), "mock": client.is_mock},
    )
    return None


async def finish_image_batch(
    session: AsyncSession, job: Job, storage: StorageBackend, settings: Settings, results: dict[str, ImageResult | str], branding: Branding | None
) -> list[MediaFile]:
    """Persist a finished batch through the regular processor path (branding, thumbnails, cost at batch price)."""

    batch = job.ai_batch or {}
    provider = get_image_provider(settings, "gemini", gemini_image_model=batch.get("model"))
    processor = ImageProcessor(
        session,
        settings=settings,
        storage=storage,
        provider=provider,
        concurrency=1,
        max_retries=0,
        branding=branding,
        cost_factor=settings.gemini_batch_cost_factor,
        request_type="IMAGE_ENHANCEMENT_BATCH",
    )
    force = bool(batch.get("force"))
    originals = await originals_for(session, job.id)
    previous = await processed_for(session, job.id) if force else []
    existing = {} if force else await processor.existing_processed(job.id)
    by_media: dict[uuid.UUID, ImageResult | str] = {}
    for key, value in results.items():
        try:
            by_media[uuid.UUID(key)] = value
        except ValueError:
            continue
    processed = await processor.apply_results(job, originals, by_media, existing=existing)
    for item in previous:
        item.is_deleted = True
    await session.commit()
    return processed


async def step_generate_copy(session: AsyncSession, job: Job, runtime: RuntimeSettings, settings: Settings) -> None:
    await set_status(session, job, JobStatus.GENERATING_COPY, progress=72, message="Writing caption & hashtags…")
    async with track_step(session, job, StepName.GENERATE_COPY, service="GeminiService"):
        service = GeminiService(session, settings=settings, max_retries=runtime.max_retries, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list)
        await service.generate_caption(job, "full")
        await session.commit()


async def step_select_music(session: AsyncSession, job: Job, runtime: RuntimeSettings, settings: Settings) -> MusicTrack | None:
    await set_status(session, job, JobStatus.SELECTING_MUSIC, progress=78, message="Selecting music…")
    async with track_step(session, job, StepName.SELECT_MUSIC, service="MusicService"):
        if job.music_track_id:
            track = await session.get(MusicTrack, job.music_track_id)
            if track is not None:
                await log_event(service="MusicService", event="music.kept", message=f"Keeping selected track '{track.title}'", job_id=job.id)
                return track
        tracks = await playable_tracks(session, settings)
        if not tracks:
            await log_event(
                service="MusicService",
                event="music.library_empty",
                message=f"Music library is empty; the video will use a silent audio track. Put audio files in {settings.audio_path}/<Mood>/ or upload them in the Music page.",
                level=LogLevel.WARNING,
                job_id=job.id,
            )
            return None
        mood = analysis_mood(job)
        recent = await recent_track_ids(session)
        brief = brief_for_job(job.analysis, seconds=planned_seconds(runtime, job.image_count or 1), beat_sync=runtime.video_beat_sync)
        track = None
        how = runtime.music_selection
        if runtime.music_selection == "ai":
            try:
                service = GeminiService(session, settings=settings, max_retries=runtime.max_retries, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list)
                recommendation = await service.recommend_music(job, tracks_for_prompt(tracks))
                track = resolve_recommendation(tracks, recommendation, mood)
            except (ExternalAPIError, NotConfiguredError) as exc:
                how = "smart random (AI unavailable)"
                await log_event(
                    service="MusicService",
                    event="music.ai_fallback",
                    message=f"AI music recommendation unavailable ({exc}); picked by the track notes instead",
                    level=LogLevel.WARNING,
                    job_id=job.id,
                )
        if track is None:
            mode = "smart" if runtime.music_selection == "ai" else runtime.music_selection
            track = pick_track(tracks, mode=mode, brief=brief, recent_ids=recent)
        job.music_track_id = track.id if track else None
        await session.commit()
        if track:
            fit, parts = score_track(track, brief)
            await log_event(
                service="MusicService",
                event="music.selected",
                message=(
                    f"Music selected ({how}): '{track.title}' ({track.mood}; {describe_track(track) or 'no notes'}); "
                    f"analysis mood {mood or 'unknown'}, wanted energy {brief.energy_range[0]}-{brief.energy_range[1]}, fit {fit}"
                ),
                level=LogLevel.SUCCESS,
                job_id=job.id,
                details={"fit": fit, "parts": parts, "wanted_tags": sorted(brief.tags), "video_seconds": brief.seconds},
            )
        return track


async def regenerate_caption(ctx: dict, job_id: str, mode: str = "full") -> None:
    settings: Settings = ctx["settings"]
    async with SessionLocal() as session:
        job = await get_job(session, uuid.UUID(job_id))
        runtime = await get_runtime_settings(session)
        try:
            service = GeminiService(session, settings=settings, max_retries=runtime.max_retries, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list)
            caption = await service.generate_caption(job, mode)  # type: ignore[arg-type]
            await session.commit()
            await publish_event("caption.updated", job_id=job_id, caption_id=str(caption.id), mode=mode)
        except (ExternalAPIError, NotConfiguredError, AppError) as exc:
            await publish_event("caption.failed", job_id=job_id, mode=mode, error=str(exc))
            await log_event(service="GeminiService", event="caption.regenerate_failed", message=f"Caption regeneration ({mode}) failed: {exc}", level=LogLevel.ERROR, job_id=job.id)


async def regenerate_image(ctx: dict, media_id: str) -> None:
    """Re-run enhancement for one original (or the original behind a processed image)."""

    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    async with SessionLocal() as session:
        media = await session.get(MediaFile, uuid.UUID(media_id))
        if media is None or media.job_id is None:
            return
        original = media
        if media.type == MediaType.PROCESSED_IMAGE and media.source_media_id:
            original = await session.get(MediaFile, media.source_media_id) or media
        job = await get_job(session, media.job_id)
        runtime = await get_runtime_settings(session)
        try:
            provider = get_image_provider(settings, runtime.image_provider, gemini_image_model=runtime.gemini_image_model)
            template = (await get_active_prompt(session, PromptType.IMAGE_ENHANCEMENT)).prompt
            prompt, prompts = await image_prompts(session, job, [original], template, provider.name, runtime, storage, settings)
            old = (
                await session.execute(
                    select(MediaFile).where(
                        MediaFile.source_media_id == original.id,
                        MediaFile.type == MediaType.PROCESSED_IMAGE,
                        MediaFile.is_deleted.is_(False),
                    )
                )
            ).scalars().all()
            processor = ImageProcessor(session, settings=settings, storage=storage, provider=provider, concurrency=1, max_retries=runtime.max_retries, branding=runtime.branding)
            result = await processor.process_batch(job, [original], prompt=prompt, force=True, prompts=prompts)
            for item in old:
                item.is_deleted = True
            await session.commit()
            await publish_event("media.updated", job_id=str(job.id), media_id=str(result[0].id) if result else None)
            await log_event(service="ImageProcessor", event="image.regenerated", message=f"Image {original.position + 1} regenerated", level=LogLevel.SUCCESS, job_id=job.id)
        except (ExternalAPIError, NotConfiguredError, AppError) as exc:
            await publish_event("media.failed", job_id=str(job.id), error=str(exc))
            await log_event(service="ImageProcessor", event="image.regenerate_failed", message=f"Image regeneration failed: {exc}", level=LogLevel.ERROR, job_id=job.id)
