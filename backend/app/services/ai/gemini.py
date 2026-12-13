"""Google Gemini provider (google-genai SDK). Real API calls only."""

import asyncio
import logging
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.errors import (
    ExternalAPIError,
    NotConfiguredError,
    PermissionAPIError,
    RetryableAPIError,
)
from app.services.ai.base import AIResult, ImageInput, ImageResult, TextAIProvider
from app.services.ai.json_utils import parse_json_object

logger = logging.getLogger(__name__)

PROVIDER = "gemini"


def _translate_error(exc: Exception) -> ExternalAPIError:
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        message = getattr(exc, "message", None) or str(exc)
        text = f"Gemini API {code}: {message}"
        if code in (401, 403):
            return PermissionAPIError(text, provider=PROVIDER, http_status=code)
        if code == 400 and "API key" in message:
            return PermissionAPIError(text, provider=PROVIDER, http_status=code)
        if code in (408, 429, 500, 502, 503, 504):
            return RetryableAPIError(text, provider=PROVIDER, http_status=code)
        return ExternalAPIError(text, provider=PROVIDER, http_status=code)
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return RetryableAPIError("Gemini request timed out", provider=PROVIDER)
    name = type(exc).__name__
    if "Timeout" in name or "Connect" in name:
        return RetryableAPIError(f"Gemini network error: {exc}", provider=PROVIDER)
    return ExternalAPIError(f"Gemini error: {exc}", provider=PROVIDER)


class GeminiProvider(TextAIProvider):
    name = PROVIDER

    def __init__(self, *, api_key: str, model: str, image_model: str, timeout_seconds: float) -> None:
        if not api_key:
            raise NotConfiguredError("GEMINI_API_KEY is not configured")
        self.model = model
        self.image_model = image_model
        self.timeout_seconds = timeout_seconds
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )

    @staticmethod
    def _usage(response: Any) -> tuple[int, int]:
        usage = getattr(response, "usage_metadata", None)
        if not usage:
            return 0, 0
        prompt = getattr(usage, "prompt_token_count", 0) or 0
        output = getattr(usage, "candidates_token_count", 0) or 0
        return int(prompt), int(output)

    async def generate_json(
        self,
        prompt: str,
        *,
        images: list[ImageInput] | None = None,
        model: str | None = None,
        temperature: float = 0.7,
    ) -> AIResult:
        model_name = model or self.model
        contents: list[Any] = [
            types.Part.from_bytes(data=image.data, mime_type=image.mime_type) for image in images or []
        ]
        contents.append(prompt)
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        response_mime_type="application/json",
                    ),
                ),
                timeout=self.timeout_seconds,
            )
        except Exception as exc:
            raise _translate_error(exc) from exc

        text = response.text or ""
        input_tokens, output_tokens = self._usage(response)
        data = parse_json_object(text)
        return AIResult(
            provider=PROVIDER,
            model=model_name,
            text=text,
            data=data,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    async def edit_image(
        self, prompt: str, image: ImageInput, *, model: str | None = None
    ) -> ImageResult:
        model_name = model or self.image_model
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model_name,
                    contents=[types.Part.from_bytes(data=image.data, mime_type=image.mime_type), prompt],
                    config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
                ),
                timeout=self.timeout_seconds,
            )
        except Exception as exc:
            raise _translate_error(exc) from exc

        input_tokens, output_tokens = self._usage(response)
        for candidate in response.candidates or []:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    return ImageResult(
                        provider=PROVIDER,
                        model=model_name,
                        data=inline.data,
                        mime_type=inline.mime_type or "image/png",
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                    )
        reason = ""
        if response.candidates:
            reason = str(getattr(response.candidates[0], "finish_reason", "") or "")
        raise ExternalAPIError(
            f"Gemini returned no image data{f' (finish_reason={reason})' if reason else ''}",
            provider=PROVIDER,
        )

    async def health_check(self) -> dict[str, Any]:
        try:
            model = await self._client.aio.models.get(model=self.model)
        except Exception as exc:
            err = _translate_error(exc)
            return {"ok": False, "status": err.code, "error": err.message}
        return {"ok": True, "status": "CONNECTED", "model": getattr(model, "name", self.model)}
