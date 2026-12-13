"""Environment configuration. Secrets come only from the environment."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Social Studio"
    env: str = "development"
    log_level: str = "INFO"
    secret_key: str = "change-this-to-a-long-random-string"
    dashboard_public_url: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    cookie_secure: bool = False

    database_url: str = "postgresql+asyncpg://studio:studio@localhost:5432/ai_social_studio"
    redis_url: str = "redis://localhost:6379/0"

    admin_email: str = "admin@aisocial.studio"
    admin_password: str = "change-me-now"
    access_token_expire_hours: int = 12

    telegram_bot_token: str = ""
    run_telegram_bot: bool = True
    telegram_mode: str = "polling"
    telegram_webhook_url: str = ""
    telegram_webhook_secret: str = ""
    telegram_allowed_user_ids: str = ""
    album_window_seconds: float = 2.5
    # ask | images | video | publish: ask = show a menu; otherwise how far new Telegram batches go automatically
    telegram_default_target: str = "ask"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_fallback_models: str = "gemini-3-flash-preview,gemini-3.1-flash-lite"
    gemini_input_cost_per_million: float = 0.30
    gemini_output_cost_per_million: float = 2.50
    gemini_image_output_cost_per_image: float = 0.067
    gemini_timeout_seconds: float = 120.0
    # Batch API is billed at a fraction of the interactive price (50% per Google's pricing page).
    gemini_batch_cost_factor: float = 0.5
    gemini_batch_timeout_seconds: float = 600.0

    mock_external_apis: bool = False

    image_provider: str = "gemini"
    image_enhancement_enabled: bool = True
    # Gemini only: send all photos of a run as one Batch API job (cheaper, results in minutes to hours).
    image_batch_mode: bool = True
    fal_api_key: str = ""
    fal_model: str = "fal-ai/clarity-upscaler"
    replicate_api_token: str = ""
    replicate_model: str = "nightmareai/real-esrgan"
    image_concurrency: int = 5
    max_images_per_job: int = 40
    max_image_bytes: int = 25 * 1024 * 1024
    branding_enabled: bool = False
    branding_title: str = ""
    branding_subtitle: str = ""
    branding_footer: str = ""
    # ai | overlay: who draws the branding text on processed photos
    branding_mode: str = "overlay"

    image_duration: float = 1.35
    transition_duration: float = 0.35
    video_width: int = 1080
    video_height: int = 1920
    video_fps: int = 30
    zoom_intensity: float = 0.12
    video_transition: str = "mixed"
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    ffmpeg_timeout_seconds: int = 900
    max_retries: int = 3
    caption_language: str = "Arabic Egyptian"

    storage_backend: str = "local"
    storage_root: str = "../storage"
    audio_root: str = "../assets/audio"
    temp_retention_hours: int = 6
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = ""

    tiktok_client_id: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = "http://localhost:8000/api/v1/social/tiktok/callback"
    tiktok_scopes: str = "user.info.basic,user.info.profile,video.publish,video.upload"
    tiktok_post_mode: str = "direct"
    tiktok_privacy_level: str = "SELF_ONLY"
    # TikTok photo posts only accept PULL_FROM_URL from a URL prefix verified in the TikTok developer portal.
    # Public https base that reaches this API (e.g. https://media.example.com); empty = photo posts disabled.
    tiktok_photo_url_prefix: str = ""
    public_media_link_hours: int = 6

    facebook_app_id: str = ""
    facebook_app_secret: str = ""
    facebook_redirect_uri: str = "http://localhost:8000/api/v1/social/facebook/callback"
    facebook_scopes: str = "pages_show_list,pages_read_engagement,pages_manage_posts"
    facebook_page_id: str = ""
    facebook_page_access_token: str = ""
    facebook_publish_mode: str = "reels"
    graph_api_version: str = "v21.0"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_root).resolve()

    @property
    def audio_path(self) -> Path:
        return Path(self.audio_root).resolve()

    @property
    def allowed_telegram_users(self) -> set[int]:
        return {
            int(item.strip())
            for item in self.telegram_allowed_user_ids.split(",")
            if item.strip().lstrip("-").isdigit()
        }

    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token.strip())

    def tiktok_configured(self) -> bool:
        return bool(self.tiktok_client_id.strip() and self.tiktok_client_secret.strip())

    def facebook_configured(self) -> bool:
        app = bool(self.facebook_app_id.strip() and self.facebook_app_secret.strip())
        manual = bool(self.facebook_page_id.strip() and self.facebook_page_access_token.strip())
        return app or manual


@lru_cache
def get_settings() -> Settings:
    return Settings()
