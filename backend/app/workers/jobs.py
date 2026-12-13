"""Pipeline orchestrator. Steps already COMPLETED are skipped, so retries resume where they failed."""

import asyncio
import html
import logging
import shutil
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Bot
from telegram.error import TelegramError

from app.config import Settings
from app.core.errors import AppError, ExternalAPIError, NotConfiguredError
from app.core.retry import RetryExhausted, with_retry
from app.database import SessionLocal
from app.models.base import utcnow
from app.models.enums import ImageMode, JobSource, JobStatus, JobTarget, LogLevel, MediaType, StepName, StepStatus
from app.models.job import Job
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.models.telegram import TelegramMessage
from app.services.image.batch import BatchStatus, get_batch_client
from app.services.image.utils import InvalidImageError, make_thumbnail, validate_image
from app.services.jobs import actions
from app.services.jobs.job_service import (
    complete_step,
    fail_step,
    get_job,
    get_step,
    mark_failed,
    set_progress,
    set_status,
    track_step,
)
from app.services.logging import log_event
from app.services.media_service import store_media_bytes
from app.services.queue import enqueue_pipeline
from app.services.settings_service import RuntimeSettings, get_runtime_settings
from app.services.storage import StorageBackend
from app.services.telegram.notifier import TelegramNotifier
from app.services.telegram.texts import error_ar, images_count, job_title
from app.workers.ai import BATCH_SERVICE, finish_image_batch, step_analyze, step_generate_copy, step_process_images, step_select_music
from app.workers.video import step_render

logger = logging.getLogger(__name__)
SERVICE = "Pipeline"
# Google expires batches after 48h; give up shortly after if we never saw a final state.
BATCH_MAX_AGE = timedelta(hours=50)


class JobCancelled(Exception):
    pass


async def _check_cancelled(session: AsyncSession, job: Job) -> None:
    await session.refresh(job)
    if job.status == JobStatus.CANCELLED:
        raise JobCancelled()


async def _step_done(session: AsyncSession, job: Job, name: StepName) -> bool:
    step = await get_step(session, job.id, name)
    return step.status in (StepStatus.COMPLETED, StepStatus.SKIPPED)


async def step_download(session: AsyncSession, job: Job, runtime: RuntimeSettings, storage: StorageBackend, settings: Settings) -> None:
    await set_status(session, job, JobStatus.DOWNLOADING, progress=5, message="Downloading images…")
    async with track_step(session, job, StepName.DOWNLOAD, service="TelegramDownloader"):
        if job.source != JobSource.TELEGRAM:
            count = len((await session.execute(select(MediaFile.id).where(MediaFile.job_id == job.id, MediaFile.type == MediaType.ORIGINAL_IMAGE, MediaFile.is_deleted.is_(False)))).all())
            if count == 0:
                raise AppError("Job has no uploaded images")
            await log_event(service="TelegramDownloader", event="download.skipped", message=f"Dashboard upload: {count} image(s) already stored", job_id=job.id)
            return
        if not settings.telegram_configured():
            raise NotConfiguredError("Telegram is NOT CONFIGURED: TELEGRAM_BOT_TOKEN is required to download images")

        messages = (
            await session.execute(
                select(TelegramMessage)
                .where(TelegramMessage.job_id == job.id, TelegramMessage.direction == "IN", TelegramMessage.file_id.is_not(None))
                .order_by(TelegramMessage.telegram_message_id)
            )
        ).scalars().all()
        messages = messages[: runtime.max_images_per_job]
        existing = set(
            (await session.execute(select(MediaFile.telegram_file_id).where(MediaFile.job_id == job.id, MediaFile.type == MediaType.ORIGINAL_IMAGE))).scalars()
        )
        await log_event(service="TelegramDownloader", event="download.started", message=f"Download started: {len(messages)} file(s)", job_id=job.id)
        started = time.monotonic()
        invalid = 0
        async with Bot(settings.telegram_bot_token) as bot:
            for position, message in enumerate(messages):
                if message.file_id in existing:
                    continue

                async def fetch(file_id: str = message.file_id) -> bytes:
                    file = await bot.get_file(file_id)
                    return bytes(await file.download_as_bytearray())

                try:
                    data, _ = await with_retry(fetch, max_retries=runtime.max_retries, operation_name="telegram.download", retry_on=(TelegramError, OSError))
                except RetryExhausted as exc:
                    raise AppError(f"Telegram download failed for message {message.telegram_message_id}: {exc.last_error}") from exc
                try:
                    info = await asyncio.to_thread(validate_image, data, settings.max_image_bytes)
                except InvalidImageError as exc:
                    invalid += 1
                    await log_event(service="TelegramDownloader", event="download.invalid_image", message=f"Skipped message {message.telegram_message_id}: {exc}", level=LogLevel.WARNING, job_id=job.id)
                    continue
                original = await store_media_bytes(
                    session,
                    job_id=job.id,
                    job_code=job.code,
                    media_type=MediaType.ORIGINAL_IMAGE,
                    data=data,
                    mime_type=info.mime_type,
                    original_filename=message.file_name or f"telegram_{message.telegram_message_id}.jpg",
                    position=position,
                    width=info.width,
                    height=info.height,
                    telegram_file_id=message.file_id,
                    storage=storage,
                )
                thumb = await store_media_bytes(
                    session,
                    job_id=job.id,
                    job_code=job.code,
                    media_type=MediaType.THUMBNAIL,
                    data=await asyncio.to_thread(make_thumbnail, data),
                    mime_type="image/jpeg",
                    original_filename=f"thumb_original_{position:03d}.jpg",
                    position=position,
                    source_media_id=original.id,
                    storage=storage,
                )
                original.thumbnail_id = thumb.id
                await session.commit()
                await set_progress(session, job, 5 + int(10 * (position + 1) / len(messages)), f"Downloaded {position + 1} / {len(messages)} images")

        count = len((await session.execute(select(MediaFile.id).where(MediaFile.job_id == job.id, MediaFile.type == MediaType.ORIGINAL_IMAGE, MediaFile.is_deleted.is_(False)))).all())
        if count == 0:
            raise AppError("No valid images were downloaded")
        job.image_count = count
        await session.commit()
        await log_event(
            service="TelegramDownloader",
            event="download.completed",
            message=f"Download completed: {count} image(s)" + (f", {invalid} invalid skipped" if invalid else ""),
            level=LogLevel.SUCCESS,
            job_id=job.id,
            duration_ms=int((time.monotonic() - started) * 1000),
        )


async def _send_processed_images(notifier: TelegramNotifier, runtime: RuntimeSettings, job: Job, processed: list[MediaFile]) -> None:
    # Video-only jobs use the photos the user just sent; echoing them back adds nothing.
    if runtime.telegram_send_images and job.image_mode != ImageMode.ORIGINAL:
        next_step = "" if job.target == JobTarget.IMAGES else "\n⏳ جارٍ إنشاء الفيديو…"
        await notifier.send_images(job, processed, f"🖼 {job_title(job.number)} · الصور جاهزة ({images_count(len(processed))}){next_step}")


async def run_pipeline(ctx: dict, job_id: str, mode: str = "full") -> str:
    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    async with SessionLocal() as session:
        job = await get_job(session, uuid.UUID(job_id))
        if job.status == JobStatus.CANCELLED:
            return "cancelled"
        runtime = await get_runtime_settings(session)
        notifier = TelegramNotifier(session, settings=settings, storage=storage)
        if job.started_at is None or mode == "full":
            job.started_at = job.started_at or utcnow()
        await session.commit()
        await log_event(service=SERVICE, event="pipeline.started", message=f"Pipeline started for {job.code} ({mode})", job_id=job.id)

        try:
            if not await _step_done(session, job, StepName.DOWNLOAD):
                await step_download(session, job, runtime, storage, settings)
            await _check_cancelled(session, job)
            if not await _step_done(session, job, StepName.ANALYZE):
                await step_analyze(session, job, runtime, storage, settings)
            await _check_cancelled(session, job)
            if not await _step_done(session, job, StepName.PROCESS_IMAGES):
                processed = await step_process_images(session, job, runtime, storage, settings, force=mode == "redo_images")
                if processed is None:
                    count = len((job.ai_batch or {}).get("keys", []))
                    await notifier.send_text(
                        job,
                        f"🕐 {job_title(job.number)} · أُرسلت {images_count(count)} للذكاء الاصطناعي بالوضع الاقتصادي (أرخص ٥٠٪). "
                        "النتيجة عادةً خلال دقائق إلى ساعة أو أكثر، وسأرسلها هنا عندما تجهز.",
                    )
                    return "waiting_for_ai_batch"
                await _send_processed_images(notifier, runtime, job, processed)
            await _check_cancelled(session, job)
            if job.target == JobTarget.IMAGES:
                job.error_message = None
                await set_status(session, job, JobStatus.IMAGES_READY, progress=100, message="Images ready")
                await log_event(service=SERVICE, event="job.images_ready", message=f"{job.code}: images ready", level=LogLevel.SUCCESS, job_id=job.id)
                await notifier.notify_images_ready(job)
                return "images_ready"
            if not await _step_done(session, job, StepName.GENERATE_COPY):
                await step_generate_copy(session, job, runtime, settings)
            await _check_cancelled(session, job)
            track = None
            if not await _step_done(session, job, StepName.SELECT_MUSIC):
                track = await step_select_music(session, job, runtime, settings)
                if track is None:
                    await notifier.notify_no_music(job)
            elif job.music_track_id:
                track = await session.get(MusicTrack, job.music_track_id)
            await _check_cancelled(session, job)
            if not await _step_done(session, job, StepName.RENDER_VIDEO):
                await step_render(session, job, runtime, storage, settings, track)
            await _check_cancelled(session, job)

            async with track_step(session, job, StepName.READY_FOR_REVIEW, service=SERVICE):
                pass
            job.error_message = None
            await set_status(session, job, JobStatus.READY_FOR_REVIEW, progress=100, message="Ready for review")
            await log_event(service=SERVICE, event="job.ready", message=f"{job.code} is ready for review", level=LogLevel.SUCCESS, job_id=job.id, details={"processing_seconds": job.processing_seconds})
        except JobCancelled:
            await log_event(service=SERVICE, event="pipeline.cancelled", message=f"Pipeline stopped: {job.code} was cancelled", level=LogLevel.WARNING, job_id=job.id)
            return "cancelled"
        except Exception as exc:
            logger.exception("Pipeline failed for %s", job_id)
            await session.rollback()
            job = await get_job(session, uuid.UUID(job_id))
            await mark_failed(session, job, str(exc))
            await TelegramNotifier(session, settings=settings, storage=storage).notify_failed(job)
            return "failed"

        auto_publish = job.target == JobTarget.PUBLISH
        await notifier.notify_ready(
            job,
            send_video=runtime.telegram_send_video,
            send_caption=runtime.telegram_send_caption,
            publishing=runtime.default_platforms if auto_publish else None,
        )
        if not auto_publish:
            return "ready"
        try:
            await actions.request_publish(session, job, runtime.default_platforms)
        except AppError as exc:
            await log_event(service=SERVICE, event="publish.auto_failed", message=f"Automatic publishing not started: {exc.message}", level=LogLevel.ERROR, job_id=job.id)
            await notifier.send_text(job, f"❌ لم يبدأ النشر التلقائي لـ {job_title(job.number)}: {html.escape(error_ar(exc.message))}")
            return "ready"
        return "publishing"


def _batch_age(batch: dict) -> timedelta:
    try:
        submitted = datetime.fromisoformat(batch["submitted_at"])
    except (KeyError, TypeError, ValueError):
        return timedelta(0)
    return utcnow() - (submitted if submitted.tzinfo else submitted.replace(tzinfo=timezone.utc))


async def _fail_batch(session: AsyncSession, job: Job, notifier: TelegramNotifier, error: str) -> str:
    await fail_step(session, job, StepName.PROCESS_IMAGES, error, service=BATCH_SERVICE)
    await mark_failed(session, job, error)
    await notifier.notify_failed(job)
    return "failed"


async def poll_image_batch(ctx: dict, job_id: str) -> str:
    """Check one job's Gemini batch. Finished batches are persisted and the pipeline is re-queued in resume mode."""

    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    async with SessionLocal() as session:
        job = await get_job(session, uuid.UUID(job_id))
        batch = dict(job.ai_batch or {})
        if job.status != JobStatus.WAITING_FOR_AI_BATCH or not batch.get("name"):
            return "skipped"
        runtime = await get_runtime_settings(session)
        notifier = TelegramNotifier(session, settings=settings, storage=storage)
        batch["polls"] = int(batch.get("polls", 0)) + 1
        batch["polled_at"] = utcnow().isoformat()
        try:
            client = get_batch_client(settings, storage)
            status = await client.get(batch["name"], model=batch.get("model") or runtime.gemini_image_model, keys=batch.get("keys", []))
        except (ExternalAPIError, NotConfiguredError) as exc:
            batch["last_error"] = str(exc)
            job.ai_batch = batch
            await session.commit()
            await log_event(service=BATCH_SERVICE, event="image_batch.poll_failed", message=f"Batch status check failed, will retry: {exc}", level=LogLevel.WARNING, job_id=job.id)
            if _batch_age(batch) < BATCH_MAX_AGE:
                return "poll_error"
            status = BatchStatus("JOB_STATE_EXPIRED", error=f"no answer from the Batch API after {BATCH_MAX_AGE}: {exc}")

        if not status.succeeded and not status.failed:
            if _batch_age(batch) >= BATCH_MAX_AGE:
                status = BatchStatus("JOB_STATE_EXPIRED", error=f"still {status.state} after {BATCH_MAX_AGE}")
            else:
                changed = status.state != batch.get("state")
                batch["state"] = status.state
                job.ai_batch = batch
                await session.commit()
                if changed:
                    label = status.state.removeprefix("JOB_STATE_").lower()
                    await set_progress(session, job, job.progress, f"Waiting for AI batch ({len(batch.get('keys', []))} photo(s), {label})…")
                return "pending"

        # Claim the job so a concurrent poll cannot persist the same batch twice.
        claimed = await session.execute(
            update(Job).where(Job.id == job.id, Job.status == JobStatus.WAITING_FOR_AI_BATCH).values(status=JobStatus.PROCESSING_IMAGES)
        )
        await session.commit()
        if claimed.rowcount == 0:
            return "skipped"
        await session.refresh(job)
        batch["state"] = status.state
        job.ai_batch = batch
        await session.commit()

        if status.failed:
            label = status.state.removeprefix("JOB_STATE_").lower()
            return await _fail_batch(session, job, notifier, f"Gemini batch {batch['name']} {label}: {status.error}")

        await set_status(session, job, JobStatus.PROCESSING_IMAGES, progress=60, message="Saving AI batch results…")
        try:
            processed = await finish_image_batch(session, job, storage, settings, status.results or {}, runtime.branding)
        except Exception as exc:
            logger.exception("Saving batch results failed for %s", job_id)
            await session.rollback()
            job = await get_job(session, uuid.UUID(job_id))
            return await _fail_batch(session, job, notifier, str(exc))
        await complete_step(session, job, StepName.PROCESS_IMAGES)
        await log_event(
            service=BATCH_SERVICE,
            event="image_batch.completed",
            message=f"Batch {batch['name']} finished after {int(_batch_age(batch).total_seconds() // 60)} min; {len(processed)} image(s) saved",
            level=LogLevel.SUCCESS,
            job_id=job.id,
        )
        await _send_processed_images(notifier, runtime, job, processed)
        await set_status(session, job, JobStatus.QUEUED, message="Queued")
        await enqueue_pipeline(job.id, "resume")
        return "succeeded"


async def poll_image_batches(ctx: dict) -> dict[str, str]:
    """Cron: poll every job that is waiting on a Gemini batch."""

    async with SessionLocal() as session:
        ids = (await session.execute(select(Job.id).where(Job.status == JobStatus.WAITING_FOR_AI_BATCH))).scalars().all()
    outcomes: dict[str, str] = {}
    for job_id in ids:
        try:
            outcomes[str(job_id)] = await poll_image_batch(ctx, str(job_id))
        except Exception:
            logger.exception("Batch poll failed for %s", job_id)
            outcomes[str(job_id)] = "error"
    return outcomes


async def cleanup_temp_files(ctx: dict) -> int:
    """Remove temporary processing directories older than TEMP_RETENTION_HOURS."""

    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    root = storage.temp_dir("").resolve()
    cutoff = time.time() - settings.temp_retention_hours * 3600
    removed = 0
    for path in root.iterdir() if root.exists() else []:
        try:
            if path.stat().st_mtime < cutoff:
                if path.is_dir():
                    await asyncio.to_thread(shutil.rmtree, path, True)
                else:
                    path.unlink(missing_ok=True)
                removed += 1
        except OSError as exc:
            logger.warning("Cleanup failed for %s: %s", path, exc)
    for partial in storage.temp_dir("").parent.rglob("*.part"):
        if partial.stat().st_mtime < cutoff:
            partial.unlink(missing_ok=True)
            removed += 1
    if removed:
        await log_event(service="Cleanup", event="cleanup.completed", message=f"Removed {removed} temporary item(s)")
    return removed
