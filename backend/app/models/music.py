from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin

MUSIC_MOODS = [
    "Luxury",
    "Travel",
    "Energetic",
    "Cinematic",
    "Chill",
    "Fashion",
    "Business",
    "Arabic",
    "Trending",
    "Dramatic",
]


class MusicTrack(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "music_tracks"

    title: Mapped[str] = mapped_column(String(200))
    artist: Mapped[str | None] = mapped_column(String(200))
    file: Mapped[str] = mapped_column(String(500), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100), default="audio/mpeg")
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    duration: Mapped[float | None] = mapped_column(Float)
    mood: Mapped[str] = mapped_column(String(32), index=True, default="Trending")
    genre: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str | None] = mapped_column(String(32))
    tags: Mapped[list[str]] = mapped_column(JSONType, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Local listening notes (services/music/analysis.py): bpm, energy 1-5, tags, start offset, ...
    analysis: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    analysis_error: Mapped[str | None] = mapped_column(String(500))
