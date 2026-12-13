import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, Boolean, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.job import Job


class Video(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "videos"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    media_file_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_files.id", ondelete="SET NULL")
    )
    thumbnail_file_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_files.id", ondelete="SET NULL")
    )
    music_track_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("music_tracks.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default="RENDERING")
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    duration: Mapped[float | None] = mapped_column(Float)
    fps: Mapped[float | None] = mapped_column(Float)
    codec: Mapped[str | None] = mapped_column(String(32))
    audio_codec: Mapped[str | None] = mapped_column(String(32))
    size: Mapped[int | None] = mapped_column(BigInteger)
    render_seconds: Mapped[float | None] = mapped_column(Float)
    render_settings: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    ffmpeg_command: Mapped[str | None] = mapped_column(Text)
    ffmpeg_stderr: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)

    job: Mapped["Job"] = relationship(back_populates="videos")
