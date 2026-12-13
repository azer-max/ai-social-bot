import asyncio
import uuid
from typing import Literal

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, AppSettings, CurrentUser, Storage
from app.core.errors import AppError, NotFoundError
from app.models.enums import JobSource, JobStatus, JobTarget, LogLevel, MediaType, StepName
from app.models.job import Job
from app.models.log import SystemLog
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.schemas.common import Message, Page
from app.schemas.job import (
    CaptionOut,
    CaptionRegenerate,
    CaptionUpdate,
    DashboardStats,
    JobDetail,
    JobSummary,
    JobUpdate,
    MusicSelect,
    PublishRequestIn,
)
from app.schemas.log import LogOut
from app.schemas.media import JobMediaOut, MediaOut, MediaPair
from app.services.ai.gemini_service import GeminiService
from app.services.image.utils import InvalidImageError, make_thumbnail, validate_image
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job, reset_steps
from app.services.jobs.serializers import job_detail, summarize, thumbnails_for
from app.services.jobs.stats import dashboard_counts, dashboard_series
from app.services.logging import log_event
from app.services.media_service import store_media_bytes
from app.services.queue import get_queue
from app.services.settings_service import get_runtime_settings

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _list_query():
    return select(Job).options(selectinload(Job.steps), selectinload(Job.publications))


@router.get("/stats", response_model=DashboardStats)
async def stats(db: DB, _: CurrentUser) -> DashboardStats:
    counts = await dashboard_counts(db)
    series = await dashboard_series(db)
    recent = (await db.execute(_list_query().order_by(Job.created_at.desc()).limit(6))).scalars().all()
    thumbs = await thumbnails_for(db, [j.id for j in recent])
    return DashboardStats(**counts, **series, recent_jobs=[summarize(j, thumbs.get(j.id)) for j in recent])


@router.get("", response_model=Page[JobSummary])
async def list_jobs(
    db: DB,
    _: CurrentUser,
    status_filter: str | None = Query(None, alias="status"),
    source: str | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
) -> Page[JobSummary]:
    query = _list_query()
    count_query = select(func.count(Job.id))
    filters = []
    if status_filter:
        filters.append(Job.status.in_(status_filter.split(",")))
    if source:
        filters.append(Job.source == source)
    if search:
        term = search.strip().lstrip("#")
        conditions = [Job.code.ilike(f"%{term}%"), Job.telegram_username.ilike(f"%{term}%")]
        if term.isdigit():
            conditions.append(Job.number == int(term))
        filters.append(or_(*conditions))
    for condition in filters:
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = (await db.execute(count_query)).scalar_one()
    rows = (
        await db.execute(query.order_by(Job.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    ).scalars().all()
    thumbs = await thumbnails_for(db, [j.id for j in rows])
    return Page(items=[summarize(j, thumbs.get(j.id)) for j in rows], total=total, page=page, page_size=page_size)


@router.post("", response_model=JobSummary, status_code=status.HTTP_201_CREATED)
async def create_dashboard_job(
    db: DB,
    settings: AppSettings,
    storage: Storage,
    user: CurrentUser,
    files: list[UploadFile] = File(...),
    language: str | None = Form(None),
    auto_process: bool = Form(True),
) -> JobSummary:
    runtime = await get_runtime_settings(db)
    if not files:
        raise AppError("Upload at least one image")
    if len(files) > runtime.max_images_per_job:
        raise AppError(f"Too many images: limit is {runtime.max_images_per_job}")
    payloads = []
    for upload in files:
        data = await upload.read()
        try:
            info = await asyncio.to_thread(validate_image, data, settings.max_image_bytes)
        except InvalidImageError as exc:
            raise AppError(f"{upload.filename}: {exc}") from exc
        payloads.append((upload.filename, data, info))

    job = await create_job(db, source=JobSource.DASHBOARD, language=language or runtime.caption_language, image_count=len(payloads))
    for position, (filename, data, info) in enumerate(payloads):
        original = await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE, data=data,
            mime_type=info.mime_type, original_filename=filename, position=position,
            width=info.width, height=info.height, storage=storage,
        )
        thumb = await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.THUMBNAIL,
            data=await asyncio.to_thread(make_thumbnail, data), mime_type="image/jpeg",
            original_filename=f"thumb_original_{position:03d}.jpg", position=position,
            source_media_id=original.id, storage=storage,
        )
        original.thumbnail_id = thumb.id
    await db.commit()
    await log_event(service="Dashboard", event="job.created", message=f"Job {job.code} created from dashboard upload by {user.email} ({len(payloads)} images)", level=LogLevel.SUCCESS, job_id=job.id)
    if auto_process:
        await actions.start_processing(db, job)
    job = (await db.execute(_list_query().where(Job.id == job.id))).scalar_one()
    return summarize(job)


async def _job(db, job_id: uuid.UUID) -> Job:
    return await get_job(db, job_id, with_relations=True)


@router.get("/{job_id}", response_model=JobDetail)
async def get_job_detail(job_id: uuid.UUID, db: DB, _: CurrentUser) -> JobDetail:
    return await job_detail(db, await _job(db, job_id))


@router.patch("/{job_id}", response_model=JobDetail)
async def update_job(job_id: uuid.UUID, body: JobUpdate, db: DB, _: CurrentUser) -> JobDetail:
    job = await _job(db, job_id)
    if body.language:
        job.language = body.language
    await db.commit()
    return await job_detail(db, await _job(db, job_id))


@router.delete("/{job_id}", response_model=Message)
async def delete_job(job_id: uuid.UUID, db: DB, storage: Storage, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    if job.status in actions.ACTIVE_JOB_STATUSES:
        raise AppError("Cancel the job before deleting it")
    for media in job.media_files:
        await storage.delete(media.storage_path)
    code = job.code
    await db.delete(job)
    await db.commit()
    await log_event(service="Dashboard", event="job.deleted", message=f"Job {code} deleted", level=LogLevel.WARNING)
    return Message(message=f"Job {code} deleted")


@router.get("/{job_id}/media", response_model=JobMediaOut)
async def job_media(job_id: uuid.UUID, db: DB, _: CurrentUser) -> JobMediaOut:
    rows = (
        await db.execute(
            select(MediaFile).where(MediaFile.job_id == job_id, MediaFile.is_deleted.is_(False)).order_by(MediaFile.position, MediaFile.created_at.desc())
        )
    ).scalars().all()
    processed_by_source: dict = {}
    for row in rows:
        if row.type == MediaType.PROCESSED_IMAGE and row.source_media_id not in processed_by_source:
            processed_by_source[row.source_media_id] = row
    pairs = [
        MediaPair(
            position=row.position,
            original=MediaOut.model_validate(row),
            processed=MediaOut.model_validate(processed_by_source[row.id]) if row.id in processed_by_source else None,
        )
        for row in rows
        if row.type == MediaType.ORIGINAL_IMAGE
    ]
    return JobMediaOut(
        pairs=pairs,
        videos=[MediaOut.model_validate(r) for r in rows if r.type == MediaType.VIDEO],
        thumbnails=[MediaOut.model_validate(r) for r in rows if r.type == MediaType.THUMBNAIL],
    )


@router.post("/{job_id}/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
async def add_job_image(job_id: uuid.UUID, db: DB, settings: AppSettings, storage: Storage, _: CurrentUser, file: UploadFile = File(...)) -> MediaFile:
    job = await _job(db, job_id)
    data = await file.read()
    try:
        info = await asyncio.to_thread(validate_image, data, settings.max_image_bytes)
    except InvalidImageError as exc:
        raise AppError(str(exc)) from exc
    position = max([m.position for m in job.media_files if m.type == MediaType.ORIGINAL_IMAGE and not m.is_deleted] or [-1]) + 1
    original = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE, data=data, mime_type=info.mime_type,
        original_filename=file.filename, position=position, width=info.width, height=info.height, storage=storage,
    )
    thumb = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.THUMBNAIL, data=await asyncio.to_thread(make_thumbnail, data),
        mime_type="image/jpeg", original_filename=f"thumb_original_{position:03d}.jpg", position=position,
        source_media_id=original.id, storage=storage,
    )
    original.thumbnail_id = thumb.id
    job.image_count += 1
    await db.commit()
    await log_event(service="Dashboard", event="media.added", message=f"Image added at position {position + 1}", job_id=job.id)
    return original


@router.post("/{job_id}/process", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def process_job(job_id: uuid.UUID, db: DB, _: CurrentUser, target: Literal["images", "video"] | None = None) -> Message:
    job = await _job(db, job_id)
    if target:
        return Message(message=await actions.run_target(db, job, JobTarget(target)), job_id=job.id)
    await actions.start_processing(db, job, "resume")
    return Message(message=f"Job #{job.number} queued", job_id=job.id)


@router.post("/{job_id}/retry", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def retry_job(job_id: uuid.UUID, db: DB, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    result = await actions.retry_job(db, job)
    return Message(message=result, job_id=job.id)


@router.post("/{job_id}/cancel", response_model=Message)
async def cancel_job(job_id: uuid.UUID, db: DB, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    await actions.cancel_job(db, job)
    return Message(message=f"Job #{job.number} cancelled", job_id=job.id)


@router.post("/{job_id}/publish", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def publish(job_id: uuid.UUID, body: PublishRequestIn, db: DB, user: CurrentUser) -> Message:
    if not body.confirm:
        raise AppError("Publishing requires confirmation (confirm=true)")
    job = await _job(db, job_id)
    await log_event(service="Dashboard", event="publish.requested", message=f"{user.email} requested publishing to {', '.join(body.platforms)}", job_id=job.id)
    await actions.request_publish(db, job, list(body.platforms), body.overrides)
    return Message(message=f"Publishing queued for {', '.join(body.platforms)}", job_id=job.id)


@router.get("/{job_id}/logs", response_model=list[LogOut])
async def job_logs(job_id: uuid.UUID, db: DB, _: CurrentUser, limit: int = Query(500, le=2000)) -> list[SystemLog]:
    return list(
        (await db.execute(select(SystemLog).where(SystemLog.job_id == job_id).order_by(SystemLog.created_at.asc()).limit(limit))).scalars()
    )


@router.put("/{job_id}/caption", response_model=CaptionOut)
async def save_caption(job_id: uuid.UUID, body: CaptionUpdate, db: DB, user: CurrentUser):
    job = await _job(db, job_id)
    caption = await GeminiService(db).save_manual_caption(job, body.model_dump())
    await db.commit()
    await log_event(service="Dashboard", event="caption.saved", message=f"Caption v{caption.version} saved manually by {user.email}", job_id=job.id)
    return caption


@router.post("/{job_id}/caption/regenerate", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_caption(job_id: uuid.UUID, body: CaptionRegenerate, db: DB, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    await get_queue().enqueue("regenerate_caption", str(job.id), body.mode)
    await log_event(service="Dashboard", event="caption.regenerate_requested", message=f"Caption regeneration requested ({body.mode})", job_id=job.id)
    return Message(message=f"Regenerating {body.mode}…", job_id=job.id)


@router.put("/{job_id}/music", response_model=Message)
async def select_music(job_id: uuid.UUID, body: MusicSelect, db: DB, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    title = "no music"
    if body.track_id:
        track = await db.get(MusicTrack, body.track_id)
        if track is None:
            raise NotFoundError("Track not found")
        title = track.title
    job.music_track_id = body.track_id
    await db.commit()
    await log_event(service="Dashboard", event="music.changed", message=f"Music changed to '{title}'. Regenerate the video to apply.", job_id=job.id)
    return Message(message=f"Music set to {title}. Regenerate the video to apply it.", job_id=job.id)


@router.post("/{job_id}/video/regenerate", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_video(job_id: uuid.UUID, db: DB, _: CurrentUser) -> Message:
    job = await _job(db, job_id)
    if job.status in actions.ACTIVE_JOB_STATUSES:
        raise AppError(f"Job is {job.status}; wait for it to finish")
    await reset_steps(db, job, [StepName.RENDER_VIDEO])
    job.status = JobStatus.QUEUED
    job.progress_message = "Video re-render queued"
    await db.commit()
    await get_queue().enqueue("rerender_video", str(job.id))
    await log_event(service="Dashboard", event="video.regenerate_requested", message="Video re-render requested", job_id=job.id)
    return Message(message="Video re-render queued", job_id=job.id)
