import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class MediaOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None
    type: str
    original_filename: str | None
    mime_type: str
    size: int
    width: int | None
    height: int | None
    position: int
    source_media_id: uuid.UUID | None
    thumbnail_id: uuid.UUID | None
    provider: str | None
    created_at: datetime


class MediaPair(ORMModel):
    position: int
    original: MediaOut
    processed: MediaOut | None = None


class JobMediaOut(ORMModel):
    pairs: list[MediaPair]
    videos: list[MediaOut]
    thumbnails: list[MediaOut]
