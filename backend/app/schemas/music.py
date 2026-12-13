import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORMModel


class TrackOut(ORMModel):
    id: uuid.UUID
    title: str
    artist: str | None
    file: str
    mime_type: str
    size: int
    duration: float | None
    mood: str
    genre: str | None
    language: str | None
    tags: list[str]
    active: bool
    created_at: datetime
    analysis: dict[str, Any] | None = None
    analyzed_at: datetime | None = None
    analysis_error: str | None = None


class TrackUpdate(BaseModel):
    title: str | None = None
    artist: str | None = None
    mood: str | None = None
    genre: str | None = None
    language: str | None = None
    tags: list[str] | None = None
    active: bool | None = None
