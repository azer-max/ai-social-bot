import asyncio
import uuid

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.api.deps import DB, AppSettings, CurrentUser, Storage
from app.core.errors import AppError, NotFoundError
from app.models.enums import LogLevel, MediaType
from app.models.job import Job
from app.models.media import MediaFile
from app.schemas.common import Message, Page
from app.schemas.media import MediaOut
from app.services.image.utils import InvalidImageError, make_thumbnail, validate_image
from app.services.logging import log_event
from app.services.media_service import delete_media, store_media_bytes
from app.services.queue import get_queue

router = APIRouter(prefix="/media", tags=["media"])


async def _media(db, media_id: uuid.UUID) -> MediaFile:
    media = await db.get(MediaFile, media_id)
    if media is None or media.is_deleted:
        raise NotFoundError("Media not found")
    return media


@router.get("", response_model=Page[MediaOut])
async def list_media(
    db: DB,
    _: CurrentUser,
    media_type: str | None = Query(None, alias="type"),
    job_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(48, ge=1, le=200),
) -> Page[MediaOut]:
    query = select(MediaFile).where(MediaFile.is_deleted.is_(False))
    count = select(func.count(MediaFile.id)).where(MediaFile.is_deleted.is_(False))
    if media_type:
        query, count = query.where(MediaFile.type == media_type), count.where(MediaFile.type == media_type)
    else:
        query, count = query.where(MediaFile.type != MediaType.THUMBNAIL), count.where(MediaFile.type != MediaType.THUMBNAIL)
    if job_id:
        query, count = query.where(MediaFile.job_id == job_id), count.where(MediaFile.job_id == job_id)
    total = (await db.execute(count)).scalar_one()
    rows = (await db.execute(query.order_by(MediaFile.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return Page(items=[MediaOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/files/{media_id}")
async def media_file(media_id: uuid.UUID, db: DB, storage: Storage, _: CurrentUser, download: bool = False) -> FileResponse:
    media = await db.get(MediaFile, media_id)
    if media is None:
        raise NotFoundError("Media not found")
    path = await storage.local_path(media.storage_path)
    if not path.exists():
        raise NotFoundError("Media file missing from storage")
    return FileResponse(
        path,
        media_type=media.mime_type,
        filename=(media.original_filename or path.name) if download else None,
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.delete("/{media_id}", response_model=Message)
async def remove_media(media_id: uuid.UUID, db: DB, storage: Storage, _: CurrentUser) -> Message:
    media = await _media(db, media_id)
    if media.type == MediaType.ORIGINAL_IMAGE and media.job_id:
        processed = (await db.execute(select(MediaFile).where(MediaFile.source_media_id == media.id, MediaFile.is_deleted.is_(False)))).scalars().all()
        for item in processed:
            await delete_media(db, item, storage)
        job = await db.get(Job, media.job_id)
        if job:
            job.image_count = max(0, job.image_count - 1)
    await delete_media(db, media, storage)
    await db.commit()
    await log_event(service="Dashboard", event="media.deleted", message=f"{media.type} at position {media.position + 1} deleted. Regenerate the video to apply.", level=LogLevel.WARNING, job_id=media.job_id)
    return Message(message="Deleted")


@router.post("/{media_id}/replace", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
async def replace_media(media_id: uuid.UUID, db: DB, settings: AppSettings, storage: Storage, _: CurrentUser, file: UploadFile = File(...)) -> MediaFile:
    media = await _media(db, media_id)
    original = media
    if media.type == MediaType.PROCESSED_IMAGE and media.source_media_id:
        original = await _media(db, media.source_media_id)
    if original.type != MediaType.ORIGINAL_IMAGE or original.job_id is None:
        raise AppError("Only job images can be replaced")
    job = await db.get(Job, original.job_id)
    data = await file.read()
    try:
        info = await asyncio.to_thread(validate_image, data, settings.max_image_bytes)
    except InvalidImageError as exc:
        raise AppError(str(exc)) from exc
    replacement = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE, data=data, mime_type=info.mime_type,
        original_filename=file.filename, position=original.position, width=info.width, height=info.height, storage=storage,
    )
    thumb = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.THUMBNAIL, data=await asyncio.to_thread(make_thumbnail, data),
        mime_type="image/jpeg", original_filename=f"thumb_original_{original.position:03d}.jpg", position=original.position,
        source_media_id=replacement.id, storage=storage,
    )
    replacement.thumbnail_id = thumb.id
    processed = (await db.execute(select(MediaFile).where(MediaFile.source_media_id == original.id, MediaFile.type == MediaType.PROCESSED_IMAGE))).scalars().all()
    for item in processed:
        item.is_deleted = True
    original.is_deleted = True
    await db.commit()
    await log_event(service="Dashboard", event="media.replaced", message=f"Image {original.position + 1} replaced. Regenerate the image/video to apply.", job_id=job.id)
    return replacement


@router.post("/{media_id}/regenerate", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_media(media_id: uuid.UUID, db: DB, _: CurrentUser) -> Message:
    media = await _media(db, media_id)
    if media.type not in (MediaType.ORIGINAL_IMAGE, MediaType.PROCESSED_IMAGE):
        raise AppError("Only images can be regenerated")
    await get_queue().enqueue("regenerate_image", str(media.id))
    await log_event(service="Dashboard", event="image.regenerate_requested", message=f"Regeneration requested for image {media.position + 1}", job_id=media.job_id)
    return Message(message="Image regeneration queued", job_id=media.job_id)
