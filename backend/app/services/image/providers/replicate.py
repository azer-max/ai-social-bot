"""Replicate predictions API (official models endpoint, synchronous `Prefer: wait`)."""

import asyncio

import httpx

from app.core.errors import ExternalAPIError, NotConfiguredError, RetryableAPIError
from app.services.ai.base import ImageInput, ImageResult
from app.services.image.providers.base import ImageAIProvider
from app.services.image.providers.http_common import data_uri, download_result, raise_for_response

API = "https://api.replicate.com/v1"


class ReplicateImageProvider(ImageAIProvider):
    name = "replicate"

    def __init__(self, *, api_token: str, model: str, timeout: float = 300.0) -> None:
        if not api_token:
            raise NotConfiguredError("Replicate is NOT CONFIGURED: set REPLICATE_API_TOKEN")
        self.api_token = api_token
        self.model = model
        self.timeout = timeout

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        headers = {"Authorization": f"Bearer {self.api_token}", "Prefer": "wait=60"}
        payload = {"input": {"image": data_uri(image.data, image.mime_type), "prompt": prompt}}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{API}/models/{self.model}/predictions", headers=headers, json=payload)
                raise_for_response(response, self.name)
                prediction = response.json()
                deadline = asyncio.get_running_loop().time() + self.timeout
                while prediction.get("status") in ("starting", "processing"):
                    if asyncio.get_running_loop().time() > deadline:
                        raise RetryableAPIError("Replicate prediction timed out", provider=self.name)
                    await asyncio.sleep(2)
                    poll = await client.get(prediction["urls"]["get"], headers=headers)
                    raise_for_response(poll, self.name)
                    prediction = poll.json()
                if prediction.get("status") != "succeeded":
                    raise ExternalAPIError(
                        f"Replicate prediction {prediction.get('status')}: {prediction.get('error')}",
                        provider=self.name,
                    )
                output = prediction.get("output")
                url = output[0] if isinstance(output, list) else output
                if not url:
                    raise ExternalAPIError("Replicate returned no output", provider=self.name)
                data, mime = await download_result(client, str(url), self.name)
        except httpx.TimeoutException as exc:
            raise RetryableAPIError("Replicate request timed out", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise RetryableAPIError(f"Replicate network error: {exc}", provider=self.name) from exc
        return ImageResult(provider=self.name, model=self.model, data=data, mime_type=mime)
