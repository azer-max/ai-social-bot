import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin
from app.models.enums import JobSource, JobStatus, JobTarget, StepStatus

if TYPE_CHECKING:
    from app.models.caption import Caption
    from app.models.media import MediaFile
    from app.models.social import Publication
    from app.models.telegram import TelegramMessage
    from app.models.video import Video


class Job(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "jobs"

    number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default=JobStatus.RECEIVED, index=True)
    source: Mapped[str] = mapped_column(String(16), default=JobSource.TELEGRAM)
    target: Mapped[str] = mapped_column(String(16), default=JobTarget.VIDEO, server_default=JobTarget.VIDEO.value)

    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger)
    telegram_username: Mapped[str | None] = mapped_column(String(120))
    media_group_id: Mapped[str | None] = mapped_column(String(64), index=True)

    image_count: Mapped[int] = mapped_column(Integer, default=0)
    language: Mapped[str] = mapped_column(String(32))
    analysis: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    # Pending/last Gemini Batch API job for image editing: name, state, request keys, timestamps.
    ai_batch: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    # ImageMode chosen for this job (fast / batch / original); NULL follows the runtime settings.
    image_mode: Mapped[str | None] = mapped_column(String(16))
    music_track_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("music_tracks.id", ondelete="SET NULL")
    )
    progress: Mapped[int] = mapped_column(Integer, default=0)
    progress_message: Mapped[str | None] = mapped_column(String(255))

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_seconds: Mapped[float | None] = mapped_column(Float)
    publishing_seconds: Mapped[float | None] = mapped_column(Float)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)

    steps: Mapped[list["JobStep"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="JobStep.position"
    )
    media_files: Mapped[list["MediaFile"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    telegram_messages: Mapped[list["TelegramMessage"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    captions: Mapped[list["Caption"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    videos: Mapped[list["Video"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    publications: Mapped[list["Publication"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )

    @property
    def display_number(self) -> str:
        return f"#{self.number}"


class JobStep(UUIDMixin, Base):
    __tablename__ = "job_steps"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(32))
    position: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default=StepStatus.PENDING)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONType)

    job: Mapped[Job] = relationship(back_populates="steps")
