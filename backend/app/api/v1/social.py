import uuid
from urllib.parse import urlencode

from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from sqlalchemy import update

from app.api.deps import DB, AppSettings, CurrentUser
from app.config import Settings
from app.core.errors import AppError, ExternalAPIError, NotConfiguredError, NotFoundError
from app.models.base import utcnow
from app.models.enums import AccountStatus, LogLevel, Platform
from app.models.social import SocialAccount
from app.schemas.common import Message
from app.services.ai.factory import get_text_provider
from app.services.logging import log_event
from app.services.publishing.accounts import (
    create_oauth_state,
    facebook_client,
    get_credentials,
    list_accounts,
    mark_account_error,
    public_account,
    save_facebook_pages,
    save_tiktok_account,
    tiktok_client,
    verify_oauth_state,
)
from app.services.publishing.facebook import FacebookPublisher
from app.services.publishing.tiktok import TikTokPublisher
from app.services.status_service import system_status

router = APIRouter(prefix="/social", tags=["social"])


def _redirect(settings: Settings, platform: str, ok: bool, message: str) -> RedirectResponse:
    query = urlencode({"platform": platform, "result": "connected" if ok else "error", "message": message[:300]})
    return RedirectResponse(f"{settings.dashboard_public_url.rstrip('/')}/social-accounts?{query}")


@router.get("")
async def overview(db: DB, settings: AppSettings, _: CurrentUser) -> dict:
    status = await system_status(db, settings)
    return {
        "status": status,
        "accounts": [public_account(a) for a in await list_accounts(db)],
        "config": {
            "tiktok_redirect_uri": settings.tiktok_redirect_uri,
            "facebook_redirect_uri": settings.facebook_redirect_uri,
            "tiktok_scopes": settings.tiktok_scopes,
            "facebook_scopes": settings.facebook_scopes,
            "graph_api_version": settings.graph_api_version,
            "facebook_env_page": bool(settings.facebook_page_id and settings.facebook_page_access_token),
        },
    }


# TikTok ---------------------------------------------------------------------


@router.get("/tiktok/connect")
async def tiktok_connect(settings: AppSettings, _: CurrentUser) -> dict:
    if not settings.tiktok_configured():
        raise NotConfiguredError("TikTok is NOT CONFIGURED: set TIKTOK_CLIENT_ID and TIKTOK_CLIENT_SECRET")
    state = create_oauth_state(settings, "tiktok")
    return {"url": tiktok_client(settings).authorize_url(state, settings.tiktok_scopes)}


@router.get("/tiktok/callback")
async def tiktok_callback(db: DB, settings: AppSettings, state: str = "", code: str = "", error: str = "", error_description: str = "") -> RedirectResponse:
    if error:
        await log_event(service="SocialAccounts", event="tiktok.oauth_denied", message=f"TikTok OAuth error: {error} {error_description}", level=LogLevel.ERROR)
        return _redirect(settings, "tiktok", False, f"{error}: {error_description}")
    try:
        verify_oauth_state(settings, state, "tiktok")
        client = tiktok_client(settings)
        token = await client.exchange_code(code)
        user = await client.user_info(token["access_token"])
        account = await save_tiktok_account(db, token, user)
        await db.commit()
    except (AppError, ExternalAPIError) as exc:
        await log_event(service="SocialAccounts", event="tiktok.connect_failed", message=f"TikTok connection failed: {exc.message}", level=LogLevel.ERROR)
        return _redirect(settings, "tiktok", False, exc.message)
    await log_event(service="SocialAccounts", event="tiktok.connected", message=f"TikTok account connected: {account.name or account.external_id} (scopes: {account.scopes})", level=LogLevel.SUCCESS)
    return _redirect(settings, "tiktok", True, f"Connected {account.name or 'TikTok account'}")


# Facebook -------------------------------------------------------------------


@router.get("/facebook/connect")
async def facebook_connect(settings: AppSettings, _: CurrentUser) -> dict:
    if not (settings.facebook_app_id and settings.facebook_app_secret):
        raise NotConfiguredError("Facebook is NOT CONFIGURED: set FACEBOOK_APP_ID and FACEBOOK_APP_SECRET")
    state = create_oauth_state(settings, "facebook")
    return {"url": facebook_client(settings).authorize_url(state, settings.facebook_scopes)}


@router.get("/facebook/callback")
async def facebook_callback(db: DB, settings: AppSettings, state: str = "", code: str = "", error: str = "", error_description: str = "") -> RedirectResponse:
    if error:
        await log_event(service="SocialAccounts", event="facebook.oauth_denied", message=f"Facebook OAuth error: {error} {error_description}", level=LogLevel.ERROR)
        return _redirect(settings, "facebook", False, f"{error}: {error_description}")
    try:
        verify_oauth_state(settings, state, "facebook")
        client = facebook_client(settings)
        short_token = await client.exchange_code(code)
        long_lived = await client.long_lived_user_token(short_token)
        pages = await client.pages(long_lived["access_token"])
        info = await client.debug_token(long_lived["access_token"])
        saved = await save_facebook_pages(db, pages, ",".join(info.get("scopes") or []))
        await db.commit()
    except (AppError, ExternalAPIError) as exc:
        await log_event(service="SocialAccounts", event="facebook.connect_failed", message=f"Facebook connection failed: {exc.message}", level=LogLevel.ERROR)
        return _redirect(settings, "facebook", False, exc.message)
    names = ", ".join(a.name or a.external_id for a in saved)
    await log_event(service="SocialAccounts", event="facebook.connected", message=f"Facebook Pages connected: {names}", level=LogLevel.SUCCESS)
    return _redirect(settings, "facebook", True, f"Connected {len(saved)} Page(s). Active: {saved[0].name}")


@router.post("/accounts/{account_id}/activate", response_model=Message)
async def activate_account(account_id: uuid.UUID, db: DB, _: CurrentUser) -> Message:
    account = await db.get(SocialAccount, account_id)
    if account is None:
        raise NotFoundError("Account not found")
    await db.execute(update(SocialAccount).where(SocialAccount.platform == account.platform).values(is_active=False))
    account.is_active = True
    await db.flush()
    await log_event(service="SocialAccounts", event=f"{account.platform}.activated", message=f"{account.platform} account '{account.name}' set as publishing target")
    return Message(message=f"{account.name} is now the active {account.platform} account")


@router.delete("/{platform}", response_model=Message)
async def disconnect(platform: Platform, db: DB, _: CurrentUser) -> Message:
    accounts = [a for a in await list_accounts(db) if a.platform == platform]
    for account in accounts:
        await db.delete(account)
    await log_event(service="SocialAccounts", event=f"{platform}.disconnected", message=f"{platform} disconnected ({len(accounts)} account(s) removed)", level=LogLevel.WARNING)
    return Message(message=f"{platform} disconnected")


@router.post("/{service}/test")
async def test_connection(service: str, db: DB, settings: AppSettings, _: CurrentUser) -> dict:
    if service == "gemini":
        try:
            result = await get_text_provider(settings).health_check()
        except NotConfiguredError as exc:
            return {"ok": False, "status": AccountStatus.NOT_CONFIGURED, "error": exc.message}
        await log_event(service="SocialAccounts", event="gemini.tested", message=f"Gemini test: {result.get('status')}", level=LogLevel.SUCCESS if result.get("ok") else LogLevel.ERROR)
        return result
    if service == "telegram":
        if not settings.telegram_configured():
            return {"ok": False, "status": AccountStatus.NOT_CONFIGURED, "error": "TELEGRAM_BOT_TOKEN is not set"}
        from telegram import Bot
        from telegram.error import TelegramError

        try:
            async with Bot(settings.telegram_bot_token) as bot:
                me = await bot.get_me()
                webhook = await bot.get_webhook_info()
        except TelegramError as exc:
            return {"ok": False, "status": AccountStatus.ERROR, "error": str(exc)}
        return {"ok": True, "status": AccountStatus.CONNECTED, "username": me.username, "mode": settings.telegram_mode, "webhook_url": webhook.url or None, "pending_updates": webhook.pending_update_count}
    if service not in ("tiktok", "facebook"):
        raise NotFoundError("Unknown service")

    platform = Platform(service)
    if settings.mock_external_apis:
        return {"ok": True, "status": AccountStatus.MOCK}
    credentials, account = await get_credentials(db, settings, platform)
    if credentials is None:
        configured = settings.tiktok_configured() if platform == Platform.TIKTOK else settings.facebook_configured()
        return {"ok": False, "status": AccountStatus.NOT_CONNECTED if configured else AccountStatus.NOT_CONFIGURED, "error": "No connected account"}
    publisher = TikTokPublisher() if platform == Platform.TIKTOK else FacebookPublisher(version=settings.graph_api_version)
    try:
        result = await publisher.test_connection(credentials)
    except ExternalAPIError as exc:
        await mark_account_error(db, account, exc)
        if account is not None and exc.code not in ("TOKEN_EXPIRED", "PERMISSION_ERROR"):
            account.status = AccountStatus.ERROR
            account.last_error = exc.message
        await log_event(service="SocialAccounts", event=f"{service}.test_failed", message=f"{service} connection test failed: {exc.message}", level=LogLevel.ERROR)
        return {"ok": False, "status": exc.code, "error": exc.message}
    if account is not None:
        account.status = AccountStatus.CONNECTED
        account.last_error = None
        account.last_checked_at = utcnow()
    await log_event(service="SocialAccounts", event=f"{service}.tested", message=f"{service} connection OK", level=LogLevel.SUCCESS)
    return {**result, "status": AccountStatus.CONNECTED}
