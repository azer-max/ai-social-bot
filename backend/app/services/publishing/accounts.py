"""Social account storage, OAuth state and token lifecycle."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.errors import AppError, ExternalAPIError
from app.models.base import utcnow
from app.models.enums import AccountStatus, LogLevel, Platform
from app.models.social import SocialAccount
from app.services.logging import log_event
from app.services.publishing.base import AccountCredentials
from app.services.publishing.facebook import FacebookClient
from app.services.publishing.tiktok import TikTokClient

SERVICE = "SocialAccounts"


def create_oauth_state(settings: Settings, platform: str) -> str:
    payload = {
        "platform": platform,
        "nonce": secrets.token_urlsafe(12),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def verify_oauth_state(settings: Settings, state: str, platform: str) -> None:
    try:
        payload = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise AppError("Invalid or expired OAuth state. Start the connection again.") from exc
    if payload.get("platform") != platform:
        raise AppError("OAuth state does not match platform")


def tiktok_client(settings: Settings) -> TikTokClient:
    return TikTokClient(
        client_key=settings.tiktok_client_id,
        client_secret=settings.tiktok_client_secret,
        redirect_uri=settings.tiktok_redirect_uri,
    )


def facebook_client(settings: Settings) -> FacebookClient:
    return FacebookClient(
        app_id=settings.facebook_app_id,
        app_secret=settings.facebook_app_secret,
        redirect_uri=settings.facebook_redirect_uri,
        version=settings.graph_api_version,
    )


async def active_account(session: AsyncSession, platform: Platform) -> SocialAccount | None:
    return (
        await session.execute(
            select(SocialAccount)
            .where(SocialAccount.platform == platform, SocialAccount.is_active.is_(True))
            .order_by(SocialAccount.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def list_accounts(session: AsyncSession) -> list[SocialAccount]:
    return list((await session.execute(select(SocialAccount).order_by(SocialAccount.platform, SocialAccount.name))).scalars())


def _expires(seconds: Any) -> datetime | None:
    try:
        return utcnow() + timedelta(seconds=int(seconds))
    except (TypeError, ValueError):
        return None


async def save_tiktok_account(session: AsyncSession, token: dict[str, Any], user: dict[str, Any]) -> SocialAccount:
    open_id = token.get("open_id") or user.get("open_id")
    account = (
        await session.execute(
            select(SocialAccount).where(SocialAccount.platform == Platform.TIKTOK, SocialAccount.external_id == open_id)
        )
    ).scalar_one_or_none()
    if account is None:
        account = SocialAccount(platform=Platform.TIKTOK, external_id=open_id)
        session.add(account)
    await session.execute(update(SocialAccount).where(SocialAccount.platform == Platform.TIKTOK).values(is_active=False))
    account.name = user.get("display_name")
    account.username = user.get("username")
    account.avatar_url = user.get("avatar_url")
    account.access_token_enc = encrypt_secret(token["access_token"])
    account.refresh_token_enc = encrypt_secret(token.get("refresh_token"))
    account.expires_at = _expires(token.get("expires_in"))
    account.refresh_expires_at = _expires(token.get("refresh_expires_in"))
    account.scopes = token.get("scope")
    account.status = AccountStatus.CONNECTED
    account.is_active = True
    account.last_error = None
    account.last_checked_at = utcnow()
    await session.flush()
    return account


async def save_facebook_pages(session: AsyncSession, pages: list[dict[str, Any]], scopes: str | None) -> list[SocialAccount]:
    if not pages:
        raise AppError("No Facebook Pages were returned. Make sure you selected at least one Page and granted pages_show_list.")
    saved = []
    await session.execute(update(SocialAccount).where(SocialAccount.platform == Platform.FACEBOOK).values(is_active=False))
    for index, page in enumerate(pages):
        account = (
            await session.execute(
                select(SocialAccount).where(SocialAccount.platform == Platform.FACEBOOK, SocialAccount.external_id == page["id"])
            )
        ).scalar_one_or_none()
        if account is None:
            account = SocialAccount(platform=Platform.FACEBOOK, external_id=page["id"])
            session.add(account)
        account.name = page.get("name")
        account.avatar_url = ((page.get("picture") or {}).get("data") or {}).get("url")
        account.access_token_enc = encrypt_secret(page.get("access_token"))
        account.expires_at = None
        account.scopes = scopes
        account.status = AccountStatus.CONNECTED
        account.is_active = index == 0
        account.last_error = None
        account.last_checked_at = utcnow()
        account.extra = {"tasks": page.get("tasks")}
        saved.append(account)
    await session.flush()
    return saved


async def refresh_tiktok_if_needed(session: AsyncSession, settings: Settings, account: SocialAccount) -> None:
    if account.expires_at is None or account.expires_at > utcnow() + timedelta(minutes=10):
        return
    refresh_token = decrypt_secret(account.refresh_token_enc)
    if not refresh_token:
        account.status = AccountStatus.EXPIRED
        account.last_error = "Access token expired and no refresh token is stored. Reconnect TikTok."
        await session.flush()
        return
    try:
        token = await tiktok_client(settings).refresh(refresh_token)
    except ExternalAPIError as exc:
        account.status = AccountStatus.EXPIRED
        account.last_error = f"Token refresh failed: {exc.message}"
        await session.flush()
        await log_event(service=SERVICE, event="tiktok.refresh_failed", message=account.last_error, level=LogLevel.ERROR)
        return
    account.access_token_enc = encrypt_secret(token["access_token"])
    if token.get("refresh_token"):
        account.refresh_token_enc = encrypt_secret(token["refresh_token"])
    account.expires_at = _expires(token.get("expires_in"))
    account.refresh_expires_at = _expires(token.get("refresh_expires_in")) or account.refresh_expires_at
    account.status = AccountStatus.CONNECTED
    account.last_error = None
    await session.flush()
    await log_event(service=SERVICE, event="tiktok.token_refreshed", message="TikTok access token refreshed", level=LogLevel.SUCCESS)


async def get_credentials(
    session: AsyncSession, settings: Settings, platform: Platform
) -> tuple[AccountCredentials | None, SocialAccount | None]:
    account = await active_account(session, platform)
    if account is None:
        if platform == Platform.FACEBOOK and settings.facebook_page_id and settings.facebook_page_access_token:
            return (
                AccountCredentials(
                    platform=platform,
                    external_id=settings.facebook_page_id,
                    access_token=settings.facebook_page_access_token,
                    name="Page from FACEBOOK_PAGE_ID",
                ),
                None,
            )
        return None, None
    if platform == Platform.TIKTOK:
        await refresh_tiktok_if_needed(session, settings, account)
    token = decrypt_secret(account.access_token_enc)
    if not token:
        return None, account
    return (
        AccountCredentials(
            platform=platform,
            external_id=account.external_id,
            access_token=token,
            name=account.name,
            username=account.username,
            account_id=account.id,
        ),
        account,
    )


async def mark_account_error(session: AsyncSession, account: SocialAccount | None, error: ExternalAPIError) -> None:
    if account is None:
        return
    if error.code == "TOKEN_EXPIRED":
        account.status = AccountStatus.EXPIRED
    elif error.code == "PERMISSION_ERROR":
        account.status = AccountStatus.PERMISSION_ERROR
    else:
        return
    account.last_error = error.message[:1000]
    account.last_checked_at = utcnow()
    await session.flush()


def public_account(account: SocialAccount) -> dict[str, Any]:
    return {
        "id": str(account.id),
        "platform": account.platform,
        "external_id": account.external_id,
        "name": account.name,
        "username": account.username,
        "avatar_url": account.avatar_url,
        "status": account.status,
        "is_active": account.is_active,
        "scopes": account.scopes,
        "expires_at": account.expires_at.isoformat() if account.expires_at else None,
        "last_error": account.last_error,
        "last_checked_at": account.last_checked_at.isoformat() if account.last_checked_at else None,
    }
