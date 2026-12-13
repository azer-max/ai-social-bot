"""Meta Graph API: Facebook Login for Pages + Page Reels / Page video / multi-photo publishing.

Reels docs: https://developers.facebook.com/docs/video-api/guides/reels-publishing
Flow (reels): start -> rupload binary -> finish(PUBLISHED) -> poll status -> permalink.
Flow (photos): POST /{page}/photos published=false per photo -> POST /{page}/feed attached_media.
"""

import asyncio
import json
import mimetypes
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

PROVIDER = "facebook"
RETRY_CODES = {1, 2, 4, 17, 32, 341, 368, 613}
PERMISSION_CODES = {3, 10, 200, 270, 299}


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
        return value if isinstance(value, dict) else {"data": value}
    except ValueError:
        return {"error": {"message": response.text[:300], "code": None}}


def raise_graph_error(response: httpx.Response, body: dict[str, Any], context: str) -> None:
    error = body.get("error")
    if response.is_success and not error:
        return
    error = error or {}
    code = error.get("code")
    sub = error.get("error_subcode")
    message = f"Facebook {context} failed ({response.status_code}, code {code}{f'/{sub}' if sub else ''}): {error.get('message') or body}"
    safe = {"error": {k: error.get(k) for k in ("message", "type", "code", "error_subcode", "fbtrace_id")}}
    if code == 190:
        raise TokenExpiredError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    if code in PERMISSION_CODES or (isinstance(code, int) and 200 <= code < 300):
        raise PermissionAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    if code in RETRY_CODES or response.status_code >= 500 or error.get("is_transient"):
        raise RetryableAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)
    raise ExternalAPIError(message, provider=PROVIDER, http_status=response.status_code, response=safe)


class FacebookClient:
    def __init__(self, *, app_id: str, app_secret: str, redirect_uri: str, version: str, timeout: float = 60.0) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.redirect_uri = redirect_uri
        self.version = version
        self.timeout = timeout
        self.graph = f"https://graph.facebook.com/{version}"

    def authorize_url(self, state: str, scopes: str) -> str:
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "state": state,
                "scope": scopes,
                "response_type": "code",
            }
        )
        return f"https://www.facebook.com/{self.version}/dialog/oauth?{query}"

    async def _get(self, path: str, params: dict[str, str], context: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{self.graph}/{path}", params=params)
        body = _json(response)
        raise_graph_error(response, body, context)
        return body

    async def exchange_code(self, code: str) -> str:
        body = await self._get(
            "oauth/access_token",
            {"client_id": self.app_id, "client_secret": self.app_secret, "redirect_uri": self.redirect_uri, "code": code},
            "code exchange",
        )
        return body["access_token"]

    async def long_lived_user_token(self, short_token: str) -> dict[str, Any]:
        return await self._get(
            "oauth/access_token",
            {
                "grant_type": "fb_exchange_token",
                "client_id": self.app_id,
                "client_secret": self.app_secret,
                "fb_exchange_token": short_token,
            },
            "long-lived token exchange",
        )

    async def pages(self, user_token: str) -> list[dict[str, Any]]:
        body = await self._get(
            "me/accounts",
            {"fields": "id,name,access_token,tasks,picture{url}", "limit": "100", "access_token": user_token},
            "list pages",
        )
        return body.get("data") or []

    async def debug_token(self, token: str) -> dict[str, Any]:
        body = await self._get(
            "debug_token",
            {"input_token": token, "access_token": f"{self.app_id}|{self.app_secret}"},
            "debug token",
        )
        return body.get("data") or {}


class FacebookPublisher(SocialPublisher):
    platform = PROVIDER

    def __init__(self, *, version: str, timeout: float = 120.0, poll_interval: float = 5.0, poll_timeout: float = 600.0) -> None:
        self.version = version
        self.graph = f"https://graph.facebook.com/{version}"
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout

    async def publish(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        creds = request.credentials
        if creds is None:
            raise ExternalAPIError("Facebook Page is not connected", provider=PROVIDER, code="NOT_CONNECTED")
        if request.mode == "video":
            return await self._publish_video(request, creds, log)
        return await self._publish_reel(request, creds, log)

    async def _publish_reel(self, request: PublishRequest, creds: AccountCredentials, log: PublishLogger) -> PublishResult:
        page_id, token = creds.external_id, creds.access_token
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.graph}/{page_id}/video_reels", data={"upload_phase": "start", "access_token": token}
            )
            body = _json(response)
            raise_graph_error(response, body, "reel start")
            video_id = body.get("video_id")
            upload_url = body.get("upload_url") or f"https://rupload.facebook.com/video-upload/{self.version}/{video_id}"
            if not video_id:
                raise ExternalAPIError(f"Facebook reel start returned no video_id: {body}", provider=PROVIDER)
            await log("start", f"Reel upload session created (video_id={video_id})", http_status=response.status_code)

            data = await asyncio.to_thread(request.video_path.read_bytes)
            response = await client.post(
                upload_url,
                content=data,
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(request.video_size),
                    "Content-Type": "application/octet-stream",
                },
                timeout=max(self.timeout, 600),
            )
            body = _json(response)
            raise_graph_error(response, body, "reel upload")
            if body.get("success") is not True:
                raise ExternalAPIError(f"Facebook reel upload not confirmed: {body}", provider=PROVIDER)
            await log("upload", f"Video uploaded ({round(request.video_size / 1_048_576, 2)}MB)", level=LogLevel.SUCCESS)

            response = await client.post(
                f"{self.graph}/{page_id}/video_reels",
                data={
                    "upload_phase": "finish",
                    "video_id": video_id,
                    "video_state": "PUBLISHED",
                    "description": request.caption,
                    "access_token": token,
                },
            )
            body = _json(response)
            raise_graph_error(response, body, "reel finish")
            if body.get("success") is not True:
                raise ExternalAPIError(f"Facebook reel publish not confirmed: {body}", provider=PROVIDER)
            await log("finish", "Publish requested; waiting for Facebook processing", http_status=response.status_code)
            return await self._poll(client, video_id, token, log)

    async def _publish_video(self, request: PublishRequest, creds: AccountCredentials, log: PublishLogger) -> PublishResult:
        page_id, token = creds.external_id, creds.access_token
        async with httpx.AsyncClient(timeout=max(self.timeout, 600)) as client:
            with request.video_path.open("rb") as handle:
                response = await client.post(
                    f"https://graph-video.facebook.com/{self.version}/{page_id}/videos",
                    data={"description": request.caption, "access_token": token, "published": "true"},
                    files={"source": (request.video_path.name, handle, "video/mp4")},
                )
            body = _json(response)
            raise_graph_error(response, body, "video upload")
            video_id = body.get("id")
            if not video_id:
                raise ExternalAPIError(f"Facebook video upload returned no id: {body}", provider=PROVIDER)
            await log("upload", f"Page video uploaded (video_id={video_id})", level=LogLevel.SUCCESS)
            return await self._poll(client, video_id, token, log)

    async def publish_photos(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        """Multi-photo Page post: upload each photo unpublished, then one feed post with attached_media."""

        creds = request.credentials
        if creds is None:
            raise ExternalAPIError("Facebook Page is not connected", provider=PROVIDER, code="NOT_CONNECTED")
        if not request.photo_paths:
            raise ExternalAPIError("No photos to publish", provider=PROVIDER, code="NO_MEDIA")
        page_id, token = creds.external_id, creds.access_token
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            media_ids: list[str] = []
            for index, path in enumerate(request.photo_paths):
                data = await asyncio.to_thread(path.read_bytes)
                response = await client.post(
                    f"{self.graph}/{page_id}/photos",
                    data={"published": "false", "access_token": token},
                    files={"source": (path.name, data, mimetypes.guess_type(path.name)[0] or "image/jpeg")},
                )
                body = _json(response)
                raise_graph_error(response, body, f"photo {index + 1} upload")
                if not body.get("id"):
                    raise ExternalAPIError(f"Facebook photo {index + 1} upload returned no id: {body}", provider=PROVIDER)
                media_ids.append(str(body["id"]))
            await log("upload", f"{len(media_ids)} unpublished photo(s) uploaded", level=LogLevel.SUCCESS)

            form = {"message": request.caption, "access_token": token}
            form.update({f"attached_media[{i}]": json.dumps({"media_fbid": media_id}) for i, media_id in enumerate(media_ids)})
            response = await client.post(f"{self.graph}/{page_id}/feed", data=form)
            body = _json(response)
            raise_graph_error(response, body, "photo post")
            post_id = body.get("id")
            if not post_id:
                raise ExternalAPIError(f"Facebook photo post not confirmed: {body}", provider=PROVIDER)
            await log("post", f"Photo post created (post_id={post_id})", http_status=response.status_code, level=LogLevel.SUCCESS)
            return PublishResult(
                status=PublicationStatus.PUBLISHED,
                post_id=str(post_id),
                external_id=str(post_id),
                url=f"https://www.facebook.com/{post_id}",
                response={"id": post_id, "photos": len(media_ids)},
            )

    async def _poll(self, client: httpx.AsyncClient, video_id: str, token: str, log: PublishLogger) -> PublishResult:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.poll_timeout
        last = None
        while loop.time() < deadline:
            response = await client.get(
                f"{self.graph}/{video_id}",
                params={"fields": "status,permalink_url", "access_token": token},
            )
            body = _json(response)
            raise_graph_error(response, body, "status check")
            status = body.get("status") or {}
            video_status = status.get("video_status")
            publishing = (status.get("publishing_phase") or {}).get("status")
            processing = status.get("processing_phase") or {}
            snapshot = f"{video_status}/{publishing}"
            if snapshot != last:
                await log("status", f"Facebook status: video={video_status}, publishing={publishing}", response={"status": status})
                last = snapshot
            if video_status == "error" or publishing == "error" or processing.get("status") == "error":
                errors = processing.get("errors") or (status.get("publishing_phase") or {}).get("errors")
                raise ExternalAPIError(f"Facebook processing error: {errors or status}", provider=PROVIDER, response={"status": status})
            if video_status == "ready" and publishing in (None, "complete"):
                permalink = body.get("permalink_url")
                url = (f"https://www.facebook.com{permalink}" if permalink and permalink.startswith("/") else permalink)
                return PublishResult(
                    status=PublicationStatus.PUBLISHED,
                    post_id=str(video_id),
                    external_id=str(video_id),
                    url=url,
                    response={"status": status},
                )
            await asyncio.sleep(self.poll_interval)
        raise ExternalAPIError(
            f"Facebook still processing after {int(self.poll_timeout)}s (last {last}). Check the Page before retrying.",
            provider=PROVIDER,
            code="PROCESSING_TIMEOUT",
        )

    async def test_connection(self, credentials: AccountCredentials) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.graph}/{credentials.external_id}",
                params={"fields": "id,name,fan_count,link", "access_token": credentials.access_token},
            )
        body = _json(response)
        raise_graph_error(response, body, "page lookup")
        return {"ok": True, "page_id": body.get("id"), "page_name": body.get("name"), "followers": body.get("fan_count"), "link": body.get("link")}
