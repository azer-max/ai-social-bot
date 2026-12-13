"""Fal.ai synchronous endpoint (https://fal.run/{model}).

The input schema differs per model; the defaults below fit image-to-image /
upscaler models that accept `image_url` and `prompt`. Adjust FAL_MODEL as needed.
"""

import httpx

from app.core.errors import ExternalAPIError, NotConfiguredError, RetryableAPIError
from app.services.ai.base import ImageInput, ImageResult
from app.services.image.providers.base import ImageAIProvider
from app.services.image.providers.http_common import data_uri, download_result, raise_for_response


class FalImageProvider(ImageAIProvider):
    name = "fal"

    def __init__(self, *, api_key: str, model: str, timeout: float = 180.0) -> None:
        if not api_key:
            raise NotConfiguredError("Fal.ai is NOT CONFIGURED: set FAL_API_KEY")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        payload = {"image_url": data_uri(image.data, image.mime_type), "prompt": prompt}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"https://fal.run/{self.model}",
                    headers={"Authorization": f"Key {self.api_key}"},
                    json=payload,
                )
                raise_for_response(response, self.name)
                body = response.json()
                images = body.get("images") or ([body["image"]] if body.get("image") else [])
                if not images:
                    raise ExternalAPIError(f"Fal.ai returned no image: {str(body)[:300]}", provider=self.name)
                first = images[0]
                url = first.get("url") if isinstance(first, dict) else str(first)
                data, mime = await download_result(client, url, self.name)
        except httpx.TimeoutException as exc:
            raise RetryableAPIError("Fal.ai request timed out", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise RetryableAPIError(f"Fal.ai network error: {exc}", provider=self.name) from exc
        return ImageResult(provider=self.name, model=self.model, data=data, mime_type=mime)
