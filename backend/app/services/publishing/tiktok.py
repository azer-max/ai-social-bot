"""TikTok Login Kit (OAuth v2) + Content Posting API.

Docs: https://developers.tiktok.com/doc/content-posting-api-get-started
Flow: creator_info -> video/init (FILE_UPLOAD) -> PUT chunks -> status/fetch polling.
Photos: creator_info -> content/init (media_type PHOTO, PULL_FROM_URL only) -> status/fetch polling.
"""

import asyncio
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.errors import (
    ExternalAPIError,
    PermissionAPIError,
    RetryableAPIError,
    TokenExpiredError,
)
from app.models.enums import LogLevel, PublicationStatus
from app.services.publishing.base import (
    AccountCredentials,
    PublishLogger,
    PublishRequest,
    PublishResult,
    SocialPublisher,
)

PROVIDER = "tiktok"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com/v2"
MIN_CHUNK = 5 * 1024 * 1024
MAX_SINGLE = 64 * 1024 * 1024
CHUNK = 10 * 1024 * 1024
MAX_PHOTOS = 35
PHOTO_DOMAIN_CODE = "PHOTO_DOMAIN_REQUIRED"
PHOTO_DOMAIN_MESSAGE = (
    "TikTok photo posts only support PULL_FROM_URL from a domain/URL prefix verified in the TikTok developer portal. "
    "Set TIKTOK_PHOTO_URL_PREFIX to that public https address."
)

PERMISSION_CODES = {
    "scope_not_authorized",
    "scope_permission_missed",
    "unaudited_client_can_only_post_to_private_accounts",
    "privacy_level_option_mismatch",
    "url_ownership_unverified",
    "spam_risk_user_banned_from_posting",
    "reached_active_user_cap",
}
TOKEN_CODES = {"access_token_invalid", "token_not_authorized_for_specified_scope"}
RETRY_CODES = {"rate_limit_exceeded", "internal_error", "spam_risk_too_many_pending_share"}


def chunk_plan(size: int) -> tuple[int, int]:
    """Return (chunk_size, total_chunk_count) following TikTok's FILE_UPLOAD rules."""

    if size <= MAX_SINGLE:
        return size, 1
    count = size // CHUNK
    return CHUNK, count


def _raise_tiktok(response: httpx.Response, body: dict[str, Any], context: str) -> None:
    error = body.get("error") or {}
    code = str(error.get("code") or "")
    if response.is_success and code in ("", "ok"):
        return
    message = f"TikTok {context} failed ({response.status_code} {code}): {error.get('message') or body}"
    safe = {"error": error}
    if code in TOKEN_CODES or response.status_code == 401:
        raise TokenExpiredError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    if code in PERMISSION_CODES or response.status_code == 403:
        raise PermissionAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    if code in RETRY_CODES or response.status_code == 429 or response.status_code >= 500:
        raise RetryableAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    raise ExternalAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
        return value if isinstance(value, dict) else {"data": value}
    except ValueError:
        return {"error": {"code": "invalid_response", "message": response.text[:300]}}


class TikTokClient:
    def __init__(self, *, client_key: str, client_secret: str, redirect_uri: str, timeout: float = 60.0) -> None:
        self.client_key = client_key
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.timeout = timeout

    def authorize_url(self, state: str, scopes: str) -> str:
        query = urlencode(
            {
                "client_key": self.client_key,
                "scope": scopes,
                "response_type": "code",
                "redirect_uri": self.redirect_uri,
                "state": state,
            }
        )
        return f"{AUTH_URL}?{query}"

    async def _token_request(self, data: dict[str, str]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{API}/oauth/token/",
                data={"client_key": self.client_key, "client_secret": self.client_secret, **data},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        body = _json(response)
        if not response.is_success or "access_token" not in body:
            description = body.get("error_description") or body.get("error") or body
            raise ExternalAPIError(
                f"TikTok token request failed ({response.status_code}): {description}",
                provider=PROVIDER,
                http_status=response.status_code,
            )
        return body

    async def exchange_code(self, code: str) -> dict[str, Any]:
        return await self._token_request(
            {"code": code, "grant_type": "authorization_code", "redirect_uri": self.redirect_uri}
        )

    async def refresh(self, refresh_token: str) -> dict[str, Any]:
        return await self._token_request({"grant_type": "refresh_token", "refresh_token": refresh_token})

    async def user_info(self, access_token: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{API}/user/info/",
                params={"fields": "open_id,union_id,avatar_url,display_name,username"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
        body = _json(response)
        if (body.get("error") or {}).get("code") == "scope_not_authorized":
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    f"{API}/user/info/",
                    params={"fields": "open_id,avatar_url,display_name"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            body = _json(response)
        _raise_tiktok(response, body, "user info")
        return (body.get("data") or {}).get("user") or {}


class TikTokPublisher(SocialPublisher):
    platform = PROVIDER

    def __init__(self, *, timeout: float = 120.0, poll_interval: float = 5.0, poll_timeout: float = 600.0) -> None:
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout

    @staticmethod
    def _headers(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}

    async def creator_info(self, client: httpx.AsyncClient, token: str) -> dict[str, Any]:
        response = await client.post(f"{API}/post/publish/creator_info/query/", headers=self._headers(token))
        body = _json(response)
        _raise_tiktok(response, body, "creator_info")
        return body.get("data") or {}

    async def publish(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        creds = request.credentials
        if creds is None:
            raise ExternalAPIError("TikTok account is not connected", provider=PROVIDER, code="NOT_CONNECTED")
        token = creds.access_token
        size = request.video_size
        chunk_size, chunks = chunk_plan(size)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            body: dict[str, Any]
            if request.mode == "inbox":
                init_url = f"{API}/post/publish/inbox/video/init/"
                payload: dict[str, Any] = {
                    "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk_size, "total_chunk_count": chunks}
                }
            else:
                info = await self.creator_info(client, token)
                options = info.get("privacy_level_options") or []
                await log("creator_info", f"Creator @{info.get('creator_username')} privacy options: {options}", response={"privacy_level_options": options, "max_video_post_duration_sec": info.get("max_video_post_duration_sec")})
                privacy = request.privacy_level
                if options and privacy not in options:
                    raise PermissionAPIError(
                        f"Privacy level {privacy} not allowed for this TikTok account. Allowed: {options}. "
                        "Unaudited apps can only post SELF_ONLY.",
                        provider=PROVIDER,
                    )
                init_url = f"{API}/post/publish/video/init/"
                payload = {
                    "post_info": {
                        "title": request.caption[:2200],
                        "privacy_level": privacy,
                        "disable_duet": False,
                        "disable_comment": False,
                        "disable_stitch": False,
                        "video_cover_timestamp_ms": request.cover_timestamp_ms,
                    },
                    "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk_size, "total_chunk_count": chunks},
                }

            response = await client.post(init_url, headers=self._headers(token), json=payload)
            body = _json(response)
            _raise_tiktok(response, body, "video init")
            data = body.get("data") or {}
            publish_id, upload_url = data.get("publish_id"), data.get("upload_url")
            if not publish_id or not upload_url:
                raise ExternalAPIError(f"TikTok init returned no publish_id/upload_url: {body}", provider=PROVIDER)
            await log("init", f"Upload initialized (publish_id={publish_id}, {chunks} chunk(s))", http_status=response.status_code)

            await self._upload(client, upload_url, request, size, chunk_size, chunks, log)
            return await self._poll(client, token, publish_id, creds, request.mode, log)

    async def publish_photos(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        """Photo post via /post/publish/content/init/. TikTok only pulls photos from verified public URLs."""

        creds = request.credentials
        if creds is None:
            raise ExternalAPIError("TikTok account is not connected", provider=PROVIDER, code="NOT_CONNECTED")
        if not request.photo_urls:
            raise ExternalAPIError(PHOTO_DOMAIN_MESSAGE, provider=PROVIDER, code=PHOTO_DOMAIN_CODE)
        urls = request.photo_urls[:MAX_PHOTOS]
        token = creds.access_token
        title = request.caption.split("\n", 1)[0][:90]
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if request.mode == "inbox":
                post_mode = "MEDIA_UPLOAD"
                post_info: dict[str, Any] = {"title": title, "description": request.caption[:4000]}
            else:
                info = await self.creator_info(client, token)
                options = info.get("privacy_level_options") or []
                await log("creator_info", f"Creator @{info.get('creator_username')} privacy options: {options}", response={"privacy_level_options": options})
                if options and request.privacy_level not in options:
                    raise PermissionAPIError(
                        f"Privacy level {request.privacy_level} not allowed for this TikTok account. Allowed: {options}.",
                        provider=PROVIDER,
                    )
                post_mode = "DIRECT_POST"
                post_info = {
                    "title": title,
                    "description": request.caption[:4000],
                    "privacy_level": request.privacy_level,
                    "disable_comment": False,
                    "auto_add_music": True,
                    "brand_content_toggle": False,
                    "brand_organic_toggle": False,
                }
            payload = {
                "media_type": "PHOTO",
                "post_mode": post_mode,
                "post_info": post_info,
                "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": urls},
            }
            response = await client.post(f"{API}/post/publish/content/init/", headers=self._headers(token), json=payload)
            body = _json(response)
            _raise_tiktok(response, body, "photo init")
            publish_id = (body.get("data") or {}).get("publish_id")
            if not publish_id:
                raise ExternalAPIError(f"TikTok photo init returned no publish_id: {body}", provider=PROVIDER)
            await log("init", f"Photo post initialized (publish_id={publish_id}, {len(urls)} photo(s))", http_status=response.status_code)
            return await self._poll(client, token, publish_id, creds, request.mode, log, media="photo")

    async def _upload(self, client, upload_url, request, size, chunk_size, chunks, log) -> None:
        with request.video_path.open("rb") as handle:
            for index in range(chunks):
                start = index * chunk_size
                end = size - 1 if index == chunks - 1 else start + chunk_size - 1
                handle.seek(start)
                data = handle.read(end - start + 1)
                response = await client.put(
                    upload_url,
                    content=data,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(len(data)),
                        "Content-Range": f"bytes {start}-{end}/{size}",
                    },
                    timeout=max(self.timeout, 300),
                )
                if response.status_code not in (200, 201, 206):
                    raise ExternalAPIError(
                        f"TikTok upload chunk {index + 1}/{chunks} failed ({response.status_code}): {response.text[:300]}",
                        provider=PROVIDER,
                        http_status=response.status_code,
                    )
        await log("upload", f"Video uploaded ({round(size / 1_048_576, 2)}MB)", level=LogLevel.SUCCESS)

    async def _poll(self, client, token, publish_id, creds, mode, log, media: str = "video") -> PublishResult:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.poll_timeout
        last_status = None
        while loop.time() < deadline:
            response = await client.post(
                f"{API}/post/publish/status/fetch/", headers=self._headers(token), json={"publish_id": publish_id}
            )
            body = _json(response)
            _raise_tiktok(response, body, "status fetch")
            data = body.get("data") or {}
            status = data.get("status")
            if status != last_status:
                await log("status", f"TikTok status: {status}", response={"status": status, "fail_reason": data.get("fail_reason")})
                last_status = status
            if status == "FAILED":
                raise ExternalAPIError(f"TikTok processing failed: {data.get('fail_reason') or 'unknown reason'}", provider=PROVIDER, response=data)
            if status == "SEND_TO_USER_INBOX" and mode == "inbox":
                return PublishResult(
                    status=PublicationStatus.DRAFT_SENT,
                    external_id=publish_id,
                    message="Delivered to the TikTok inbox. Open the TikTok app to finish posting.",
                    response=data,
                )
            if status == "PUBLISH_COMPLETE":
                ids = data.get("publicaly_available_post_id") or data.get("publicly_available_post_id") or []
                post_id = str(ids[0]) if ids else None
                url = f"https://www.tiktok.com/@{creds.username}/{media}/{post_id}" if post_id and creds.username else None
                return PublishResult(
                    status=PublicationStatus.PUBLISHED,
                    post_id=post_id,
                    external_id=publish_id,
                    url=url,
                    message=None if post_id else "Published (post ID not public, e.g. SELF_ONLY privacy)",
                    response=data,
                )
            await asyncio.sleep(self.poll_interval)
        raise ExternalAPIError(
            f"TikTok still processing after {int(self.poll_timeout)}s (last status {last_status}). Check the TikTok app before retrying.",
            provider=PROVIDER,
            code="PROCESSING_TIMEOUT",
        )

    async def test_connection(self, credentials: AccountCredentials) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30) as client:
            info = await self.creator_info(client, credentials.access_token)
        return {
            "ok": True,
            "creator": info.get("creator_username"),
            "nickname": info.get("creator_nickname"),
            "privacy_level_options": info.get("privacy_level_options"),
            "max_video_post_duration_sec": info.get("max_video_post_duration_sec"),
        }
