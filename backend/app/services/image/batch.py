"""Gemini Batch API for image editing: one asynchronous job per pipeline run at ~50% of the price.

Results arrive in minutes to hours (24h target, Google expires jobs after 48h), so callers submit,
persist the batch name, and poll later instead of waiting.
"""

import asyncio
import base64
import io
import json
import shutil
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from app.config import Settings
from app.core.errors import ExternalAPIError, NotConfiguredError
from app.services.ai.base import ImageInput, ImageResult
from app.services.ai.gemini import PROVIDER, _translate_error
from app.services.image.utils import local_enhance
from app.services.storage import StorageBackend

SUCCESS_STATES = {"JOB_STATE_SUCCEEDED", "JOB_STATE_PARTIALLY_SUCCEEDED"}
FAILED_STATES = {"JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}
# Inline requests must stay under 20MB in total; larger batches go through an uploaded JSONL file.
INLINE_LIMIT_BYTES = 18 * 1024 * 1024
RESPONSE_MODALITIES = ["TEXT", "IMAGE"]


@dataclass
class BatchRequest:
    key: str
    image: ImageInput
    prompt: str


@dataclass
class BatchStatus:
    state: str
    error: str | None = None
    # Only set on success: request key -> edited image, or the per-request error text.
    results: dict[str, ImageResult | str] | None = None

    @property
    def succeeded(self) -> bool:
        return self.state in SUCCESS_STATES

    @property
    def failed(self) -> bool:
        return self.state in FAILED_STATES


class ImageBatchClient(ABC):
    name: str
    is_mock: bool = False

    @abstractmethod
    async def submit(self, requests: list[BatchRequest], *, model: str, display_name: str) -> str:
        """Create the batch job and return its name (e.g. `batches/abc123`)."""

    @abstractmethod
    async def get(self, name: str, *, model: str, keys: list[str]) -> BatchStatus:
        """Current state; on success also the per-request results keyed by request key."""

    @abstractmethod
    async def cancel(self, name: str) -> None: ...


def _error_text(error: Any) -> str:
    if error is None:
        return "unknown error"
    if isinstance(error, dict):
        code, message = error.get("code"), error.get("message")
    else:
        code, message = getattr(error, "code", None), getattr(error, "message", None)
    return f"{code}: {message}" if code is not None and message else str(message or error)


def _no_image(finish_reason: Any) -> str:
    reason = str(finish_reason or "")
    return f"Gemini returned no image data{f' (finish_reason={reason})' if reason else ''}"


def _image_from_response(response: Any, model: str) -> ImageResult | str:
    usage = getattr(response, "usage_metadata", None)
    input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        for part in getattr(getattr(candidate, "content", None), "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline and inline.data:
                return ImageResult(PROVIDER, model, inline.data, inline.mime_type or "image/png", input_tokens, output_tokens)
    return _no_image(getattr(candidates[0], "finish_reason", None) if candidates else None)


def _image_from_dict(response: dict[str, Any], model: str) -> ImageResult | str:
    """Same as `_image_from_response` for a raw JSON result line (camelCase, base64 data)."""

    usage = response.get("usageMetadata") or {}
    candidates = response.get("candidates") or []
    for candidate in candidates:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return ImageResult(
                    PROVIDER,
                    model,
                    base64.b64decode(inline["data"]),
                    inline.get("mimeType") or inline.get("mime_type") or "image/png",
                    int(usage.get("promptTokenCount") or 0),
                    int(usage.get("candidatesTokenCount") or 0),
                )
    return _no_image(candidates[0].get("finishReason") if candidates else None)


def _jsonl(requests: list[BatchRequest]) -> bytes:
    lines = []
    for item in requests:
        request = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": item.image.mime_type, "data": base64.b64encode(item.image.data).decode()}},
                        {"text": item.prompt},
                    ],
                }
            ],
            "generationConfig": {"responseModalities": RESPONSE_MODALITIES},
        }
        lines.append(json.dumps({"key": item.key, "request": request}))
    return ("\n".join(lines) + "\n").encode()


class GeminiBatchClient(ImageBatchClient):
    name = PROVIDER

    def __init__(self, *, api_key: str, timeout_seconds: float) -> None:
        if not api_key:
            raise NotConfiguredError("GEMINI_API_KEY is not configured")
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)))

    async def submit(self, requests: list[BatchRequest], *, model: str, display_name: str) -> str:
        size = sum(len(item.image.data) * 4 // 3 + len(item.prompt.encode()) + 512 for item in requests)
        try:
            if size <= INLINE_LIMIT_BYTES:
                src: Any = [
                    types.InlinedRequest(
                        contents=[
                            types.Content(
                                role="user",
                                parts=[
                                    types.Part.from_bytes(data=item.image.data, mime_type=item.image.mime_type),
                                    types.Part.from_text(text=item.prompt),
                                ],
                            )
                        ],
                        config=types.GenerateContentConfig(response_modalities=RESPONSE_MODALITIES),
                        metadata={"key": item.key},
                    )
                    for item in requests
                ]
            else:
                uploaded = await self._client.aio.files.upload(
                    file=io.BytesIO(_jsonl(requests)),
                    config=types.UploadFileConfig(display_name=display_name, mime_type="jsonl"),
                )
                src = uploaded.name
            job = await self._client.aio.batches.create(model=model, src=src, config=types.CreateBatchJobConfig(display_name=display_name))
        except Exception as exc:
            raise _translate_error(exc) from exc
        if not job.name:
            raise ExternalAPIError("Gemini batch create returned no job name", provider=PROVIDER)
        return job.name

    async def get(self, name: str, *, model: str, keys: list[str]) -> BatchStatus:
        try:
            job = await self._client.aio.batches.get(name=name)
        except Exception as exc:
            raise _translate_error(exc) from exc
        state = getattr(job.state, "name", None) or str(job.state or "JOB_STATE_UNSPECIFIED")
        if state in FAILED_STATES:
            return BatchStatus(state, error=_error_text(job.error) if job.error else state.removeprefix("JOB_STATE_").lower())
        if state not in SUCCESS_STATES:
            return BatchStatus(state)

        results: dict[str, ImageResult | str] = {}
        dest = job.dest
        if dest is not None and dest.inlined_responses is not None:
            for index, item in enumerate(dest.inlined_responses):
                key = (item.metadata or {}).get("key") or (keys[index] if index < len(keys) else str(index))
                results[key] = _image_from_response(item.response, model) if item.response else _error_text(item.error)
        elif dest is not None and dest.file_name:
            try:
                raw = await self._client.aio.files.download(file=dest.file_name)
            except Exception as exc:
                raise _translate_error(exc) from exc
            for line in raw.decode("utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                key = str(row.get("key", ""))
                results[key] = _image_from_dict(row["response"], model) if row.get("response") else _error_text(row.get("error") or row.get("status"))
        else:
            return BatchStatus("JOB_STATE_FAILED", error="Batch succeeded but returned no results")
        return BatchStatus(state, results=results)

    async def cancel(self, name: str) -> None:
        try:
            await self._client.aio.batches.cancel(name=name)
        except Exception as exc:
            raise _translate_error(exc) from exc


class MockImageBatchClient(ImageBatchClient):
    """MOCK_EXTERNAL_APIS=true: keeps inputs on disk and 'completes' on the first poll with local enhancement."""

    name = "mock"
    is_mock = True

    def __init__(self, root: Path) -> None:
        self.root = root

    def _dir(self, name: str) -> Path:
        return self.root / name.removeprefix("batches/")

    async def submit(self, requests: list[BatchRequest], *, model: str, display_name: str) -> str:
        name = f"batches/mock-{uuid.uuid4().hex}"
        folder = self._dir(name)
        folder.mkdir(parents=True, exist_ok=True)
        for item in requests:
            (folder / f"{item.key}.img").write_bytes(item.image.data)
        return name

    async def get(self, name: str, *, model: str, keys: list[str]) -> BatchStatus:
        folder = self._dir(name)
        if not folder.exists():
            return BatchStatus("JOB_STATE_EXPIRED", error="Mock batch inputs are gone (temp files cleaned up)")
        results: dict[str, ImageResult | str] = {}
        for key in keys:
            path = folder / f"{key}.img"
            if not path.exists():
                results[key] = "Mock batch request missing"
                continue
            data = await asyncio.to_thread(local_enhance, path.read_bytes())
            results[key] = ImageResult("mock", "mock-batch", data, "image/jpeg", is_mock=True)
        return BatchStatus("JOB_STATE_SUCCEEDED", results=results)

    async def cancel(self, name: str) -> None:
        shutil.rmtree(self._dir(name), ignore_errors=True)


def get_batch_client(settings: Settings, storage: StorageBackend) -> ImageBatchClient:
    if settings.mock_external_apis:
        return MockImageBatchClient(storage.temp_dir("mock-batches"))
    if not settings.gemini_configured():
        raise NotConfiguredError("Gemini is NOT CONFIGURED: set GEMINI_API_KEY in backend/.env")
    return GeminiBatchClient(api_key=settings.gemini_api_key, timeout_seconds=settings.gemini_batch_timeout_seconds)
