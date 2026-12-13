"""Shared HTTP error mapping and result download for hosted image providers."""

import base64

import httpx

from app.core.errors import ExternalAPIError, PermissionAPIError, RetryableAPIError


def data_uri(data: bytes, mime_type: str) -> str:
    return f"data:{mime_type};base64,{base64.b64encode(data).decode('ascii')}"


def raise_for_response(response: httpx.Response, provider: str) -> None:
    if response.is_success:
        return
    try:
        body = response.json()
    except ValueError:
        body = {"text": response.text[:500]}
    message = f"{provider} API {response.status_code}: {body}"
    if response.status_code in (401, 403):
        raise PermissionAPIError(message, provider=provider, http_status=response.status_code)
    if response.status_code in (408, 429) or response.status_code >= 500:
        raise RetryableAPIError(message, provider=provider, http_status=response.status_code)
    raise ExternalAPIError(message, provider=provider, http_status=response.status_code)


async def download_result(client: httpx.AsyncClient, url: str, provider: str) -> tuple[bytes, str]:
    if url.startswith("data:"):
        header, encoded = url.split(",", 1)
        mime = header.split(";")[0].removeprefix("data:") or "image/png"
        return base64.b64decode(encoded), mime
    response = await client.get(url)
    raise_for_response(response, provider)
    return response.content, response.headers.get("content-type", "image/png").split(";")[0]
