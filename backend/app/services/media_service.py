"""Create and remove MediaFile records backed by the storage abstraction."""

import mimetypes
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import MediaType
from app.models.media import MediaFile
from app.services.storage import StorageBackend, get_storage

_EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
}


def extension_for(mime_type: str, filename: str | None = None) -> str:
    if filename and Path(filename).suffix:
        return Path(filename).suffix.lower()
    return _EXT_BY_MIME.get(mime_type) or mimetypes.guess_extension(mime_type) or ".bin"


def media_key(job_code: str, media_type: MediaType, ext: str) -> str:
    return f"jobs/{job_code}/{media_type.value.lower()}/{uuid.uuid4().hex}{ext}"


async def store_media_bytes(
    session: AsyncSession,
    *,
    job_id: uuid.UUID | None,
    job_code: str,
    media_type: MediaType,
    data: bytes,
    mime_type: str,
    original_filename: str | None = None,
    position: int = 0,
    width: int | None = None,
    height: int | None = None,
    source_media_id: uuid.UUID | None = None,
    telegram_file_id: str | None = None,
    provider: str | None = None,
    storage: StorageBackend | None = None,
) -> MediaFile:
    storage = storage or get_storage()
    key = media_key(job_code, media_type, extension_for(mime_type, original_filename))
    path = await storage.save(key, data)
    media = MediaFile(
        job_id=job_id,
        type=media_type,
        original_filename=original_filename,
        mime_type=mime_type,
        storage_path=path,
        size=len(data),
        width=width,
        height=height,
        position=position,
        source_media_id=source_media_id,
        telegram_file_id=telegram_file_id,
        provider=provider,
    )
    session.add(media)
    await session.flush()
    return media


async def store_media_file(
    session: AsyncSession,
    *,
    job_id: uuid.UUID,
    job_code: str,
    media_type: MediaType,
    source: Path,
    mime_type: str,
    original_filename: str | None = None,
    width: int | None = None,
    height: int | None = None,
    storage: StorageBackend | None = None,
) -> MediaFile:
    storage = storage or get_storage()
    size = source.stat().st_size
    key = media_key(job_code, media_type, extension_for(mime_type, original_filename or source.name))
    path = await storage.save_file(key, source)
    media = MediaFile(
        job_id=job_id,
        type=media_type,
        original_filename=original_filename or source.name,
        mime_type=mime_type,
        storage_path=path,
        size=size,
        width=width,
        height=height,
    )
    session.add(media)
    await session.flush()
    return media


async def delete_media(
    session: AsyncSession, media: MediaFile, storage: StorageBackend | None = None
) -> None:
    storage = storage or get_storage()
    await storage.delete(media.storage_path)
    media.is_deleted = True
    await session.flush()
