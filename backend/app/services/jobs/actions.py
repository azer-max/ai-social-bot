"""User-triggered job actions shared by the dashboard API and the Telegram bot."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.errors import AppError, ExternalAPIError, NotConfiguredError
from app.models.enums import (
    ACTIVE_JOB_STATUSES,
    SUCCESSFUL_PUBLICATION_STATUSES,
    ImageMode,
    JobStatus,
    JobTarget,
    LogLevel,
    Platform,
    PublicationStatus,
    PublishKind,
    StepName,
    StepStatus,
)
from app.models.job import Job
from app.models.music import MusicTrack
from app.models.social import Publication
from app.services.image.batch import get_batch_client
from app.services.jobs.job_service import get_step, reset_failed_steps, reset_steps, set_status
from app.services.logging import log_event
from app.services.music.music_service import choose_track, describe_track
from app.services.music.selection import brief_for_job
from app.services.publishing.publish_service import current_video
from app.services.queue import enqueue_pipeline, enqueue_publish, enqueue_rerender
from app.services.settings_service import RuntimeSettings
from app.services.storage import get_storage
from app.services.video.renderer import planned_seconds

SERVICE = "JobActions"
FINAL_STATUSES = {JobStatus.PUBLISHED, JobStatus.PARTIALLY_PUBLISHED}


async def start_processing(session: AsyncSession, job: Job, mode: str = "full") -> None:
    if job.status in ACTIVE_JOB_STATUSES:
        raise AppError(f"Job #{job.number} is already {job.status}")
    if job.image_count == 0:
        raise AppError("Job has no images")
    job.error_message = None
    await set_status(session, job, JobStatus.QUEUED, progress=0, message="Queued")
    await enqueue_pipeline(job.id, mode)
    await log_event(service=SERVICE, event="job.queued", message=f"Job {job.code} queued ({mode})", job_id=job.id)


async def cancel_job(session: AsyncSession, job: Job) -> None:
    if job.status in FINAL_STATUSES | {JobStatus.CANCELLED}:
        raise AppError(f"Job #{job.number} is {job.status} and cannot be cancelled")
    if job.status == JobStatus.PUBLISHING:
        raise AppError("Publishing is in progress and cannot be cancelled safely")
    if job.status == JobStatus.WAITING_FOR_AI_BATCH and job.ai_batch:
        await _cancel_ai_batch(job)
    await set_status(session, job, JobStatus.CANCELLED, message="Cancelled")
    await log_event(service=SERVICE, event="job.cancelled", message=f"Job {job.code} cancelled", level=LogLevel.WARNING, job_id=job.id)


async def _cancel_ai_batch(job: Job) -> None:
    batch = dict(job.ai_batch or {})
    try:
        await get_batch_client(get_settings(), get_storage()).cancel(batch["name"])
        job.ai_batch = {**batch, "state": "CANCELLED_BY_USER"}
    except (ExternalAPIError, NotConfiguredError) as exc:
        await log_event(service=SERVICE, event="image_batch.cancel_failed", message=f"Could not cancel AI batch {batch.get('name')}: {exc}", level=LogLevel.WARNING, job_id=job.id)


async def failed_platforms(session: AsyncSession, job: Job, kind: PublishKind = PublishKind.VIDEO) -> list[str]:
    rows = (await session.execute(select(Publication).where(Publication.job_id == job.id, Publication.kind == kind))).scalars().all()
    latest: dict[str, Publication] = {}
    for row in rows:
        if row.platform not in latest or row.created_at > latest[row.platform].created_at:
            latest[row.platform] = row
    return [p for p, pub in latest.items() if pub.status == PublicationStatus.FAILED]


async def last_publish_kind(session: AsyncSession, job: Job) -> PublishKind | None:
    row = (
        await session.execute(select(Publication.kind).where(Publication.job_id == job.id).order_by(Publication.created_at.desc()).limit(1))
    ).scalar_one_or_none()
    return PublishKind(row) if row else None


def _publishable(job: Job, platforms: list[str]) -> list[str]:
    valid = [p for p in platforms if p in {Platform.TIKTOK.value, Platform.FACEBOOK.value}]
    if not valid:
        raise AppError("Select at least one platform")
    if job.status in ACTIVE_JOB_STATUSES:
        raise AppError(f"Job #{job.number} is {job.status}; wait for it to finish")
    if job.status == JobStatus.CANCELLED:
        raise AppError("Job is cancelled")
    return valid


async def request_publish(
    session: AsyncSession, job: Job, platforms: list[str], overrides: dict[str, str] | None = None
) -> None:
    valid = _publishable(job, platforms)
    if await current_video(session, job.id) is None:
        raise AppError("Job has no rendered video yet")
    await set_status(session, job, JobStatus.PUBLISHING, message=f"Publishing queued: {', '.join(valid)}")
    await enqueue_publish(job.id, valid, overrides)
    await log_event(service=SERVICE, event="publish.queued", message=f"Publishing queued for {', '.join(valid)}", job_id=job.id)


async def request_photo_publish(session: AsyncSession, job: Job, platforms: list[str]) -> None:
    """Publish the job's photos: the latest processed set when there is one, else the originals."""

    valid = _publishable(job, platforms)
    if job.image_count == 0:
        raise AppError("Job has no images")
    await set_status(session, job, JobStatus.PUBLISHING, message=f"Photo publishing queued: {', '.join(valid)}")
    await enqueue_publish(job.id, valid, None, PublishKind.PHOTOS.value)
    await log_event(service=SERVICE, event="publish.photos_queued", message=f"Photo publishing queued for {', '.join(valid)}", job_id=job.id)


async def retry_job(session: AsyncSession, job: Job) -> str:
    """Retry from the failed point: failed publications if a video exists, else resume the pipeline."""

    if job.status in ACTIVE_JOB_STATUSES:
        raise AppError(f"Job #{job.number} is already {job.status}")
    job.retry_count += 1
    if await last_publish_kind(session, job) == PublishKind.PHOTOS:
        failed_photos = await failed_platforms(session, job, PublishKind.PHOTOS)
        if failed_photos:
            await log_event(service=SERVICE, event="job.retry", message=f"Retrying photo publishing for {', '.join(failed_photos)} (retry #{job.retry_count})", job_id=job.id)
            await request_photo_publish(session, job, failed_photos)
            return f"Retrying photo publishing: {', '.join(failed_photos)}"
    failed = await failed_platforms(session, job)
    has_video = await current_video(session, job.id) is not None
    if failed and has_video:
        await log_event(service=SERVICE, event="job.retry", message=f"Retrying publishing for {', '.join(failed)} (retry #{job.retry_count})", job_id=job.id)
        await request_publish(session, job, failed)
        return f"Retrying publishing: {', '.join(failed)}"
    await reset_failed_steps(session, job)
    await log_event(service=SERVICE, event="job.retry", message=f"Retrying pipeline (retry #{job.retry_count})", job_id=job.id)
    await start_processing(session, job, "resume")
    return "Retrying processing"


TARGET_LABEL = {
    JobTarget.IMAGES: "images",
    JobTarget.VIDEO: "images → video",
    JobTarget.PUBLISH: "images → video → publish",
}


async def step_completed(session: AsyncSession, job: Job, name: StepName) -> bool:
    return (await get_step(session, job.id, name)).status == StepStatus.COMPLETED


def _uses_originals(image_mode: str | None) -> bool:
    return image_mode == ImageMode.ORIGINAL


async def run_target(
    session: AsyncSession,
    job: Job,
    target: JobTarget,
    platforms: list[str] | None = None,
    image_mode: ImageMode | None = None,
) -> str:
    """Run the pipeline up to `target`. Finished stages are redone when they are the target itself.

    `image_mode` stores the job's own image choice; switching between AI-edited and original
    photos redoes the images (and everything after them).
    """

    if job.status in ACTIVE_JOB_STATUSES:
        raise AppError(f"Job #{job.number} is already {job.status}")
    images_done = await step_completed(session, job, StepName.PROCESS_IMAGES)
    video_done = await step_completed(session, job, StepName.RENDER_VIDEO) and await current_video(session, job.id) is not None
    source_changed = image_mode is not None and _uses_originals(image_mode) != _uses_originals(job.image_mode)
    if image_mode is not None:
        job.image_mode = image_mode

    if target == JobTarget.PUBLISH and video_done and not source_changed:
        job.target = target
        await request_publish(session, job, platforms or [])
        return f"Publishing to {', '.join(platforms or [])}"

    mode = "resume"
    if images_done and (target == JobTarget.IMAGES or source_changed):
        await reset_steps(session, job, [StepName.PROCESS_IMAGES, StepName.RENDER_VIDEO, StepName.READY_FOR_REVIEW])
        mode = "redo_images"
    elif target == JobTarget.VIDEO and video_done:
        await reset_steps(session, job, [StepName.RENDER_VIDEO, StepName.READY_FOR_REVIEW])
    job.target = target
    await start_processing(session, job, mode)
    return f"Job #{job.number} queued: {TARGET_LABEL[target]}"


async def change_music(session: AsyncSession, job: Job, runtime: RuntimeSettings | None = None) -> MusicTrack:
    """Swap in a different suitable track and re-render only the video (no image or AI work; "ai" mode uses smart)."""

    runtime = runtime or RuntimeSettings()

    if job.status in ACTIVE_JOB_STATUSES:
        raise AppError(f"Job #{job.number} is already {job.status}")
    if job.status == JobStatus.CANCELLED:
        raise AppError("Job is cancelled")
    if await current_video(session, job.id) is None:
        raise AppError("Job has no rendered video yet")
    track = await choose_track(
        session,
        get_settings(),
        mode="smart" if runtime.music_selection == "ai" else runtime.music_selection,
        brief=brief_for_job(job.analysis, seconds=planned_seconds(runtime, job.image_count or 1), beat_sync=runtime.video_beat_sync),
        exclude_ids=[job.music_track_id] if job.music_track_id else [],
    )
    if track is None:
        raise AppError("Music library is empty")
    if track.id == job.music_track_id:
        raise AppError("Only one music track is available")
    job.music_track_id = track.id
    await reset_steps(session, job, [StepName.RENDER_VIDEO])
    await set_status(session, job, JobStatus.QUEUED, message="Video re-render queued (new music)")
    await enqueue_rerender(job.id, notify=True)
    await log_event(
        service=SERVICE,
        event="music.changed",
        message=f"New music ({runtime.music_selection}) '{track.title}' ({track.mood}; {describe_track(track) or 'no notes'}); re-rendering the video",
        job_id=job.id,
    )
    return track


def publication_summary(publications: list[Publication]) -> dict[str, str]:
    latest: dict[str, Publication] = {}
    for row in publications:
        if row.platform not in latest or row.created_at > latest[row.platform].created_at:
            latest[row.platform] = row
    return {p: ("OK" if pub.status in SUCCESSFUL_PUBLICATION_STATUSES else pub.status) for p, pub in latest.items()}
