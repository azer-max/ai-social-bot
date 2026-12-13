from typing import Any

from fastapi import APIRouter

from app.api.deps import DB, AppSettings, CurrentUser
from app.core.errors import AppError
from app.models.enums import CaptionLanguage
from app.services.logging import log_event
from app.services.settings_service import TRANSITIONS, get_runtime_settings, update_runtime_settings
from app.services.video.ffmpeg import ffmpeg_version

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
async def read_settings(db: DB, settings: AppSettings, _: CurrentUser) -> dict[str, Any]:
    runtime = await get_runtime_settings(db)
    return {
        "runtime": runtime.model_dump(),
        "options": {
            "languages": [lang.value for lang in CaptionLanguage],
            "transitions": TRANSITIONS,
            "image_providers": ["gemini", "fal", "replicate", "local"],
            "tiktok_privacy_levels": ["SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE"],
        },
        "environment": {
            "env": settings.env,
            "mock_external_apis": settings.mock_external_apis,
            "storage_backend": settings.storage_backend,
            "storage_root": str(settings.storage_path),
            "audio_root": str(settings.audio_path),
            "ffmpeg": await ffmpeg_version(settings.ffmpeg_path),
            "telegram_mode": settings.telegram_mode,
            "graph_api_version": settings.graph_api_version,
            "secrets": {
                "TELEGRAM_BOT_TOKEN": settings.telegram_configured(),
                "GEMINI_API_KEY": settings.gemini_configured(),
                "TIKTOK_CLIENT_ID": bool(settings.tiktok_client_id),
                "TIKTOK_CLIENT_SECRET": bool(settings.tiktok_client_secret),
                "FACEBOOK_APP_ID": bool(settings.facebook_app_id),
                "FACEBOOK_APP_SECRET": bool(settings.facebook_app_secret),
                "FAL_API_KEY": bool(settings.fal_api_key),
                "REPLICATE_API_TOKEN": bool(settings.replicate_api_token),
            },
        },
    }


@router.put("")
async def write_settings(changes: dict[str, Any], db: DB, user: CurrentUser) -> dict[str, Any]:
    try:
        runtime = await update_runtime_settings(db, changes)
    except ValueError as exc:
        raise AppError(str(exc)) from exc
    await log_event(service="Settings", event="settings.updated", message=f"{user.email} updated settings: {', '.join(sorted(changes))}", details=changes)
    return {"runtime": runtime.model_dump()}
