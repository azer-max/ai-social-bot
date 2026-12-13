import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class StepOut(ORMModel):
    id: uuid.UUID
    name: str
    position: int
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None
    attempts: int
    error: str | None


class PublicationLogOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None = None
    platform: str | None = None
    step: str
    level: str
    message: str
    http_status: int | None
    created_at: datetime


class PublicationOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID
    platform: str
    kind: str = "video"
    status: str
    post_id: str | None
    external_id: str | None
    url: str | None
    caption_used: str | None
    error: str | None
    error_code: str | None
    attempts: int
    is_mock: bool
    started_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    logs: list[PublicationLogOut] = []


class PublicationHistoryOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_number: int | None = None
    platform: str
    status: str
    post_id: str | None
    url: str | None
    error: str | None
    error_code: str | None
    attempts: int
    is_mock: bool
    started_at: datetime | None
    published_at: datetime | None
    created_at: datetime


class CaptionOut(ORMModel):
    id: uuid.UUID
    version: int
    language: str
    hook: str
    caption: str
    cta: str
    hashtags: list[str]
    tiktok_caption: str
    facebook_caption: str
    source: str
    created_at: datetime


class CaptionUpdate(BaseModel):
    hook: str = ""
    caption: str = ""
    cta: str = ""
    hashtags: list[str] = Field(default_factory=list)
    tiktok_caption: str = ""
    facebook_caption: str = ""
    language: str | None = None


class CaptionRegenerate(BaseModel):
    mode: Literal["full", "hook", "hashtags"] = "full"


class VideoOut(ORMModel):
    id: uuid.UUID
    media_file_id: uuid.UUID | None
    thumbnail_file_id: uuid.UUID | None
    music_track_id: uuid.UUID | None
    status: str
    width: int | None
    height: int | None
    duration: float | None
    fps: float | None
    codec: str | None
    audio_codec: str | None
    size: int | None
    render_seconds: float | None
    render_settings: dict[str, Any] | None
    ffmpeg_stderr: str | None
    error: str | None
    created_at: datetime


class TelegramMessageOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None
    telegram_message_id: int
    telegram_chat_id: int
    telegram_user_id: int | None
    media_group_id: str | None
    direction: str
    message_type: str
    file_id: str | None
    file_name: str | None
    text: str | None
    received_at: datetime


class JobSummary(ORMModel):
    id: uuid.UUID
    number: int
    code: str
    status: str
    source: str
    target: str
    image_mode: str | None = None
    image_count: int
    language: str
    progress: int
    progress_message: str | None
    telegram_username: str | None
    created_at: datetime
    started_at: datetime | None
    ready_at: datetime | None
    completed_at: datetime | None
    failed_at: datetime | None
    processing_seconds: float | None
    publishing_seconds: float | None
    retry_count: int
    error_message: str | None
    thumbnail_id: uuid.UUID | None = None
    publication_status: dict[str, str] = {}
    step_status: dict[str, str] = {}


class JobDetail(JobSummary):
    telegram_chat_id: int | None
    telegram_user_id: int | None
    media_group_id: str | None
    analysis: dict[str, Any] | None
    music_track_id: uuid.UUID | None
    music_track: dict[str, Any] | None = None
    published_at: datetime | None
    cancelled_at: datetime | None
    step_list: list[StepOut] = []
    caption: CaptionOut | None = None
    caption_versions: int = 0
    video: VideoOut | None = None
    publication_list: list[PublicationOut] = []
    telegram_messages: list[TelegramMessageOut] = []


class JobUpdate(BaseModel):
    language: str | None = None


class PublishRequestIn(BaseModel):
    platforms: list[Literal["tiktok", "facebook"]] = Field(min_length=1)
    overrides: dict[str, str] = Field(default_factory=dict)
    confirm: bool = False


class MusicSelect(BaseModel):
    track_id: uuid.UUID | None


class DashboardStats(BaseModel):
    total_jobs: int
    today_jobs: int
    processing: int
    ready_for_review: int
    published: int
    partially_published: int
    failed: int
    tiktok_published: int
    facebook_published: int
    telegram_received: int
    jobs_per_day: list[dict[str, Any]]
    publishing_success: list[dict[str, Any]]
    ai_usage: list[dict[str, Any]]
    processing_time: list[dict[str, Any]]
    recent_jobs: list[JobSummary]
