"""String enums persisted as plain VARCHAR columns."""

from enum import StrEnum


class JobStatus(StrEnum):
    RECEIVED = "RECEIVED"
    QUEUED = "QUEUED"
    DOWNLOADING = "DOWNLOADING"
    ANALYZING = "ANALYZING"
    PROCESSING_IMAGES = "PROCESSING_IMAGES"
    WAITING_FOR_AI_BATCH = "WAITING_FOR_AI_BATCH"
    IMAGES_READY = "IMAGES_READY"
    GENERATING_COPY = "GENERATING_COPY"
    SELECTING_MUSIC = "SELECTING_MUSIC"
    RENDERING_VIDEO = "RENDERING_VIDEO"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    PUBLISHING = "PUBLISHING"
    PUBLISHED = "PUBLISHED"
    PARTIALLY_PUBLISHED = "PARTIALLY_PUBLISHED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ACTIVE_JOB_STATUSES = {
    JobStatus.QUEUED,
    JobStatus.DOWNLOADING,
    JobStatus.ANALYZING,
    JobStatus.PROCESSING_IMAGES,
    JobStatus.WAITING_FOR_AI_BATCH,
    JobStatus.GENERATING_COPY,
    JobStatus.SELECTING_MUSIC,
    JobStatus.RENDERING_VIDEO,
    JobStatus.PUBLISHING,
}


class JobTarget(StrEnum):
    """How far the pipeline runs: images only, images + video, or everything + publish."""

    IMAGES = "images"
    VIDEO = "video"
    PUBLISH = "publish"


class ImageMode(StrEnum):
    """Per-job image editing choice; a NULL column follows the global runtime settings."""

    FAST = "fast"  # interactive Gemini edit
    BATCH = "batch"  # Gemini Batch API: half price, minutes to hours
    ORIGINAL = "original"  # no AI editing: the original photos (plus system-drawn branding)


class PublishKind(StrEnum):
    VIDEO = "video"
    PHOTOS = "photos"


class JobSource(StrEnum):
    TELEGRAM = "TELEGRAM"
    DASHBOARD = "DASHBOARD"


class StepName(StrEnum):
    TELEGRAM_RECEIVED = "TELEGRAM_RECEIVED"
    DOWNLOAD = "DOWNLOAD"
    ANALYZE = "ANALYZE"
    PROCESS_IMAGES = "PROCESS_IMAGES"
    GENERATE_COPY = "GENERATE_COPY"
    SELECT_MUSIC = "SELECT_MUSIC"
    RENDER_VIDEO = "RENDER_VIDEO"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    PUBLISH_TIKTOK = "PUBLISH_TIKTOK"
    PUBLISH_FACEBOOK = "PUBLISH_FACEBOOK"


PIPELINE_STEPS: list[StepName] = [
    StepName.TELEGRAM_RECEIVED,
    StepName.DOWNLOAD,
    StepName.ANALYZE,
    StepName.PROCESS_IMAGES,
    StepName.GENERATE_COPY,
    StepName.SELECT_MUSIC,
    StepName.RENDER_VIDEO,
    StepName.READY_FOR_REVIEW,
    StepName.PUBLISH_TIKTOK,
    StepName.PUBLISH_FACEBOOK,
]


class StepStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class MediaType(StrEnum):
    ORIGINAL_IMAGE = "ORIGINAL_IMAGE"
    PROCESSED_IMAGE = "PROCESSED_IMAGE"
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    THUMBNAIL = "THUMBNAIL"


class Platform(StrEnum):
    TIKTOK = "tiktok"
    FACEBOOK = "facebook"


class PublicationStatus(StrEnum):
    PENDING = "PENDING"
    PUBLISHING = "PUBLISHING"
    PROCESSING = "PROCESSING"
    PUBLISHED = "PUBLISHED"
    DRAFT_SENT = "DRAFT_SENT"
    FAILED = "FAILED"


SUCCESSFUL_PUBLICATION_STATUSES = {PublicationStatus.PUBLISHED, PublicationStatus.DRAFT_SENT}


class AccountStatus(StrEnum):
    CONNECTED = "CONNECTED"
    NOT_CONNECTED = "NOT_CONNECTED"
    EXPIRED = "EXPIRED"
    ERROR = "ERROR"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    PERMISSION_ERROR = "PERMISSION_ERROR"
    MOCK = "MOCK"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    SUCCESS = "SUCCESS"


class PromptType(StrEnum):
    IMAGE_ANALYSIS = "IMAGE_ANALYSIS"
    CAPTION = "CAPTION"
    HOOK = "HOOK"
    HASHTAGS = "HASHTAGS"
    MUSIC_SELECTION = "MUSIC_SELECTION"
    CONTENT_STRATEGY = "CONTENT_STRATEGY"
    IMAGE_ENHANCEMENT = "IMAGE_ENHANCEMENT"
    IMAGE_DETAILS = "IMAGE_DETAILS"


class GenerationStatus(StrEnum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class CaptionLanguage(StrEnum):
    ARABIC_EGYPTIAN = "Arabic Egyptian"
    MODERN_ARABIC = "Modern Arabic"
    ENGLISH = "English"
    MIXED = "Mixed Arabic/English"
