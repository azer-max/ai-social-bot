"""Runtime settings: env defaults overridden by values saved from the dashboard.

Only non-secret values are editable here. API keys stay in the environment.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.models.setting import Setting
from app.services.image.branding import Branding

TRANSITIONS = [
    "mixed",
    "fade",
    "dissolve",
    "slideleft",
    "slideright",
    "slideup",
    "smoothleft",
    "circleopen",
    "wipeleft",
    "none",
]


class RuntimeSettings(BaseModel):
    image_provider: Literal["gemini", "fal", "replicate", "local"] = "gemini"
    image_enhancement_enabled: bool = True
    image_batch_mode: bool = True
    gemini_model: str = "gemini-3.5-flash"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_fallback_models: str = "gemini-3-flash-preview,gemini-3.1-flash-lite"
    image_concurrency: int = Field(5, ge=1, le=20)
    max_images_per_job: int = Field(40, ge=1, le=100)
    image_duration: float = Field(1.35, ge=0.5, le=6.0)
    transition_duration: float = Field(0.35, ge=0.0, le=1.5)
    video_width: int = Field(1080, ge=360, le=2160)
    video_height: int = Field(1920, ge=640, le=3840)
    video_fps: int = Field(30, ge=15, le=60)
    zoom_intensity: float = Field(0.12, ge=0.0, le=0.4)
    # mixed: a different tasteful transition at each cut.
    video_transition: str = "mixed"
    # Varied, subject-aware camera moves (zoom in/out, pans) instead of a fixed cycle.
    video_smart_motion: bool = True
    # Cut on the music's beat; durations snap to the detected tempo.
    video_beat_sync: bool = True
    # Open with the sharpest, best-exposed photo.
    video_smart_order: bool = True
    # Closing card with the branding text (overlay branding only; AI-written photos already carry it).
    video_end_card: bool = True
    # smart: weighted random among the tracks whose listening notes fit the photos best (services/music/selection.py);
    # random: random track of the analysis mood (any mood if none match); any: ignore mood; ai: Gemini picks (paid call).
    music_selection: Literal["smart", "random", "any", "ai"] = "smart"
    max_retries: int = Field(3, ge=0, le=10)
    caption_language: str = "Arabic Egyptian"
    telegram_auto_process: bool = True
    # ask: the bot shows a menu and waits; images | video | publish start that pipeline automatically.
    telegram_default_target: Literal["ask", "images", "video", "publish"] = "ask"
    telegram_send_images: bool = True
    telegram_send_video: bool = True
    telegram_send_caption: bool = True
    tiktok_post_mode: Literal["direct", "inbox"] = "direct"
    tiktok_privacy_level: str = "SELF_ONLY"
    facebook_publish_mode: Literal["reels", "video"] = "reels"
    default_platforms: list[str] = Field(default_factory=lambda: ["tiktok", "facebook"])
    branding_enabled: bool = False
    branding_title: str = Field("", max_length=60)
    branding_subtitle: str = Field("", max_length=80)
    branding_footer: str = Field("", max_length=80)
    # ai: the image model writes the text (prompt variables); overlay: drawn by code with exact fonts.
    branding_mode: Literal["ai", "overlay"] = "overlay"

    @property
    def fallback_model_list(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    @property
    def uses_image_batch(self) -> bool:
        return self.image_enhancement_enabled and self.image_batch_mode and self.image_provider == "gemini"

    def job_uses_image_batch(self, image_mode: str | None) -> bool:
        """A job's own fast/batch choice overrides `image_batch_mode`; batch stays Gemini-only."""

        if image_mode is None:
            return self.uses_image_batch
        return image_mode == "batch" and self.image_enhancement_enabled and self.image_provider == "gemini"

    @property
    def configured_branding(self) -> Branding | None:
        if not self.branding_enabled:
            return None
        branding = Branding(self.branding_title, self.branding_subtitle, self.branding_footer)
        return None if branding.is_empty else branding

    @property
    def branding(self) -> Branding | None:
        """Branding the system draws on processed photos; None when the AI writes it instead."""
        return self.configured_branding if self.branding_mode == "overlay" else None

    @property
    def prompt_branding(self) -> Branding | None:
        """Branding the image prompt asks the AI to write."""
        return self.configured_branding if self.branding_mode == "ai" else None


def env_defaults(settings: Settings) -> dict[str, Any]:
    return {
        "image_provider": settings.image_provider,
        "image_enhancement_enabled": settings.image_enhancement_enabled,
        "image_batch_mode": settings.image_batch_mode,
        "gemini_model": settings.gemini_model,
        "gemini_image_model": settings.gemini_image_model,
        "gemini_fallback_models": settings.gemini_fallback_models,
        "image_concurrency": settings.image_concurrency,
        "max_images_per_job": settings.max_images_per_job,
        "image_duration": settings.image_duration,
        "transition_duration": settings.transition_duration,
        "video_width": settings.video_width,
        "video_height": settings.video_height,
        "video_fps": settings.video_fps,
        "zoom_intensity": settings.zoom_intensity,
        "video_transition": settings.video_transition,
        "max_retries": settings.max_retries,
        "caption_language": settings.caption_language,
        "telegram_default_target": settings.telegram_default_target,
        "tiktok_post_mode": settings.tiktok_post_mode,
        "tiktok_privacy_level": settings.tiktok_privacy_level,
        "facebook_publish_mode": settings.facebook_publish_mode,
        "branding_enabled": settings.branding_enabled,
        "branding_title": settings.branding_title,
        "branding_subtitle": settings.branding_subtitle,
        "branding_footer": settings.branding_footer,
        "branding_mode": settings.branding_mode,
    }


async def get_runtime_settings(session: AsyncSession) -> RuntimeSettings:
    values = env_defaults(get_settings())
    rows = (await session.execute(select(Setting))).scalars().all()
    for row in rows:
        if row.key in RuntimeSettings.model_fields:
            values[row.key] = row.value
    return RuntimeSettings.model_validate(values)


async def update_runtime_settings(session: AsyncSession, changes: dict[str, Any]) -> RuntimeSettings:
    current = await get_runtime_settings(session)
    merged = RuntimeSettings.model_validate({**current.model_dump(), **changes})
    if merged.video_transition not in TRANSITIONS:
        raise ValueError(f"Unsupported transition: {merged.video_transition}")
    for key in changes:
        if key not in RuntimeSettings.model_fields:
            continue
        value = getattr(merged, key)
        existing = await session.get(Setting, key)
        if existing:
            existing.value = value
        else:
            session.add(Setting(key=key, value=value))
    await session.flush()
    return merged
