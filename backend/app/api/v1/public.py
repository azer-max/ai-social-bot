"""Unauthenticated, signed photo links used by TikTok photo posts (PULL_FROM_URL)."""

import asyncio
import uuid

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.api.deps import DB, AppSettings, Storage
from app.core.errors import NotFoundError
from app.models.enums import MediaType
from app.models.media import MediaFile
from app.services.image.utils import to_jpeg
from app.services.publishing.public_links import verify_public_photo

router = APIRouter(prefix="/public", tags=["public"])
PUBLIC_TYPES = {MediaType.ORIGINAL_IMAGE, MediaType.PROCESSED_IMAGE}


@router.get("/photos/{media_id}.jpg")
async def public_photo(media_id: uuid.UUID, db: DB, storage: Storage, settings: AppSettings, exp: int = Query(...), sig: str = Query(...)) -> Response:
    if not verify_public_photo(settings, media_id, exp, sig):
        raise NotFoundError("Link expired or invalid")
    media = await db.get(MediaFile, media_id)
    if media is None or media.is_deleted or media.type not in PUBLIC_TYPES:
        raise NotFoundError("Media not found")
    data = await storage.read(media.storage_path)
    if media.mime_type not in ("image/jpeg", "image/webp"):
        data, _, _ = await asyncio.to_thread(to_jpeg, data, max_side=4096, quality=92)
        mime = "image/jpeg"
    else:
        mime = media.mime_type
    return Response(content=data, media_type=mime, headers={"Cache-Control": "public, max-age=3600"})
