"""Integration status for the dashboard top bar and the /status command."""

import shutil
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.enums import AccountStatus, Platform
from app.services.publishing.accounts import active_account


async def _redis_ok(settings: Settings) -> bool:
    client = Redis.from_url(settings.redis_url)
    try:
        return bool(await client.ping())
    except Exception:
        return False
    finally:
        await client.aclose()


async def _db_ok(session: AsyncSession) -> bool:
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def platform_status(session: AsyncSession, settings: Settings, platform: Platform) -> dict[str, Any]:
    if settings.mock_external_apis:
        return {"status": AccountStatus.MOCK, "configured": True, "account": None}
    configured = settings.tiktok_configured() if platform == Platform.TIKTOK else settings.facebook_configured()
    account = await active_account(session, platform)
    if account is not None:
        return {
            "status": account.status,
            "configured": configured,
            "account": account.name or account.username or account.external_id,
            "error": account.last_error,
        }
    if platform == Platform.FACEBOOK and settings.facebook_page_id and settings.facebook_page_access_token:
        return {"status": AccountStatus.CONNECTED, "configured": True, "account": f"Page {settings.facebook_page_id} (env)"}
    if not configured:
        return {"status": AccountStatus.NOT_CONFIGURED, "configured": False, "account": None}
    return {"status": AccountStatus.NOT_CONNECTED, "configured": True, "account": None}


async def system_status(session: AsyncSession, settings: Settings) -> dict[str, Any]:
    if settings.mock_external_apis:
        gemini = {"status": AccountStatus.MOCK, "configured": True, "model": "mock"}
    elif settings.gemini_configured():
        gemini = {"status": AccountStatus.CONNECTED, "configured": True, "model": settings.gemini_model}
    else:
        gemini = {"status": AccountStatus.NOT_CONFIGURED, "configured": False, "model": settings.gemini_model}

    telegram = {
        "status": AccountStatus.CONNECTED if settings.telegram_configured() else AccountStatus.NOT_CONFIGURED,
        "configured": settings.telegram_configured(),
        "mode": settings.telegram_mode,
    }
    db_ok = await _db_ok(session)
    redis_ok = await _redis_ok(settings)
    ffmpeg_ok = shutil.which(settings.ffmpeg_path) is not None
    return {
        "mock_mode": settings.mock_external_apis,
        "system": {
            "status": "OK" if db_ok and redis_ok and ffmpeg_ok else "DEGRADED",
            "database": db_ok,
            "redis": redis_ok,
            "ffmpeg": ffmpeg_ok,
        },
        "gemini": gemini,
        "telegram": telegram,
        "tiktok": await platform_status(session, settings, Platform.TIKTOK),
        "facebook": await platform_status(session, settings, Platform.FACEBOOK),
    }
