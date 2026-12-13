"""Content intelligence on top of the AI provider: analysis, captions, hashtags, music."""

import time
import uuid
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.errors import ExternalAPIError, RetryableAPIError
from app.core.retry import RetryExhausted, with_retry
from app.models.caption import Caption
from app.models.enums import LogLevel, PromptType
from app.models.job import Job
from app.services.ai.base import AIResult, ImageInput, TextAIProvider
from app.services.ai.factory import estimate_cost, get_text_provider
from app.services.ai.json_utils import (
    AIResponseParseError,
    normalize_analysis,
    normalize_caption,
    normalize_hashtags,
    render_prompt,
)
from app.services.ai.prompt_service import get_active_prompt
from app.services.ai.usage import record_generation, record_usage
from app.services.logging import log_event

SERVICE = "GeminiService"

CaptionMode = Literal["full", "hook", "hashtags"]


class GeminiService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        provider: TextAIProvider | None = None,
        settings: Settings | None = None,
        max_retries: int | None = None,
        model: str | None = None,
        fallback_models: list[str] | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self._provider = provider
        self._model = model
        self._fallback_models = fallback_models or []
        self.max_retries = self.settings.max_retries if max_retries is None else max_retries

    @property
    def provider(self) -> TextAIProvider:
        if self._provider is None:
            self._provider = get_text_provider(self.settings, model=self._model)
        return self._provider

    def _candidates(self) -> list[TextAIProvider]:
        """Primary provider first, then one provider per fallback model."""

        primary = self.provider
        if primary.is_mock or not self._fallback_models:
            return [primary]
        seen = {getattr(primary, "model", None)}
        candidates = [primary]
        for model in self._fallback_models:
            if model not in seen:
                seen.add(model)
                candidates.append(get_text_provider(self.settings, model=model))
        return candidates

    @staticmethod
    def _can_fall_back(exc: Exception) -> bool:
        if isinstance(exc, RetryExhausted):
            return True
        return isinstance(exc, ExternalAPIError) and exc.http_status == 404

    async def _call(
        self,
        *,
        job_id: uuid.UUID | None,
        request_type: str,
        prompt_text: str,
        images: list[ImageInput] | None,
        temperature: float,
        prompt_id: uuid.UUID | None = None,
        prompt_version: int | None = None,
    ) -> AIResult:
        candidates = self._candidates()
        provider = candidates[0]
        started = time.monotonic()
        await log_event(
            service=SERVICE,
            event=f"{request_type.lower()}.started",
            message=f"{provider.name} {request_type} started"
            + (f" with {len(images)} image(s)" if images else ""),
            job_id=job_id,
        )

        for index, provider in enumerate(candidates):

            async def attempt(provider: TextAIProvider = provider) -> AIResult:
                try:
                    return await provider.generate_json(prompt_text, images=images, temperature=temperature)
                except AIResponseParseError as exc:
                    raise RetryableAPIError(str(exc), provider=provider.name, code="PARSE_ERROR") from exc

            try:
                result, retries = await with_retry(
                    attempt,
                    max_retries=self.max_retries,
                    operation_name=f"{provider.name}.{request_type}",
                    retry_on=(RetryableAPIError,),
                )
                break
            except (RetryExhausted, ExternalAPIError) as exc:
                error = exc.last_error if isinstance(exc, RetryExhausted) else exc
                if index + 1 < len(candidates) and self._can_fall_back(exc):
                    model = getattr(provider, "model", "unknown")
                    next_model = getattr(candidates[index + 1], "model", "unknown")
                    await log_event(
                        service=SERVICE,
                        event=f"{request_type.lower()}.fallback",
                        message=f"{model} unavailable ({error}). Falling back to {next_model}",
                        level=LogLevel.WARNING,
                        job_id=job_id,
                    )
                    continue
                await self._record_failure(job_id, provider, request_type, error, started, prompt_id, prompt_version)
                if isinstance(error, ExternalAPIError):
                    raise error from exc
                raise ExternalAPIError(str(error), provider=provider.name) from exc

        duration = int((time.monotonic() - started) * 1000)
        await record_usage(
            self.session,
            job_id=job_id,
            provider=result.provider,
            model=result.model,
            request_type=request_type,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            estimated_cost=estimate_cost(self.settings, result.input_tokens, result.output_tokens),
            is_mock=result.is_mock,
        )
        self._last_generation = await record_generation(
            self.session,
            job_id=job_id,
            provider=result.provider,
            model=result.model,
            request_type=request_type,
            success=True,
            prompt_id=prompt_id,
            prompt_version=prompt_version,
            input_summary={"images": len(images or []), "retries": retries, "fallback_index": index},
            output=result.data,
            duration_ms=duration,
            is_mock=result.is_mock,
        )
        await log_event(
            service=SERVICE,
            event=f"{request_type.lower()}.completed",
            message=f"{result.provider} {request_type} completed with {result.model} ({result.total_tokens} tokens)",
            level=LogLevel.SUCCESS,
            job_id=job_id,
            duration_ms=duration,
            details={"model": result.model, "input_tokens": result.input_tokens, "output_tokens": result.output_tokens, "mock": result.is_mock},
        )
        return result

    async def _record_failure(
        self,
        job_id: uuid.UUID | None,
        provider: TextAIProvider,
        request_type: str,
        error: Exception,
        started: float,
        prompt_id: uuid.UUID | None,
        prompt_version: int | None,
    ) -> None:
        duration = int((time.monotonic() - started) * 1000)
        model = getattr(provider, "model", "unknown")
        await record_generation(
            self.session,
            job_id=job_id,
            provider=provider.name,
            model=model,
            request_type=request_type,
            success=False,
            prompt_id=prompt_id,
            prompt_version=prompt_version,
            error=str(error),
            duration_ms=duration,
            is_mock=provider.is_mock,
        )
        await record_usage(
            self.session,
            job_id=job_id,
            provider=provider.name,
            model=model,
            request_type=request_type,
            success=False,
            is_mock=provider.is_mock,
        )
        await self.session.commit()
        await log_event(
            service=SERVICE,
            event=f"{request_type.lower()}.failed",
            message=f"{provider.name} {request_type} failed: {error}",
            level=LogLevel.ERROR,
            job_id=job_id,
            duration_ms=duration,
        )

    async def run_prompt(
        self,
        prompt_type: PromptType,
        variables: dict[str, Any],
        *,
        job_id: uuid.UUID | None = None,
        images: list[ImageInput] | None = None,
        temperature: float = 0.7,
    ) -> tuple[dict[str, Any], uuid.UUID | None]:
        prompt = await get_active_prompt(self.session, prompt_type)
        result = await self._call(
            job_id=job_id,
            request_type=prompt_type.value,
            prompt_text=render_prompt(prompt.prompt, variables),
            images=images,
            temperature=temperature,
            prompt_id=prompt.id,
            prompt_version=prompt.version,
        )
        return result.data, self._last_generation.id

    async def test_prompt(
        self, prompt_text: str, variables: dict[str, Any], images: list[ImageInput] | None = None
    ) -> AIResult:
        return await self._call(
            job_id=None,
            request_type="PROMPT_TEST",
            prompt_text=render_prompt(prompt_text, variables),
            images=images,
            temperature=0.7,
        )

    async def analyze_images(self, job: Job, images: list[ImageInput]) -> dict[str, Any]:
        data, _ = await self.run_prompt(
            PromptType.IMAGE_ANALYSIS,
            {"image_count": len(images)},
            job_id=job.id,
            images=images,
            temperature=0.3,
        )
        return normalize_analysis(data)

    async def describe_images(self, job: Job, images: list[ImageInput]) -> list[dict[str, str]]:
        """Per-image editing details (subject, what to keep, what to remove), in input order."""

        data, _ = await self.run_prompt(
            PromptType.IMAGE_DETAILS,
            {"image_count": len(images)},
            job_id=job.id,
            images=images,
            temperature=0.2,
        )
        entries = next((data[key] for key in ("images", "items") if isinstance(data.get(key), list)), [])
        by_index = {}
        for position, entry in enumerate(entries):
            if isinstance(entry, dict):
                index = entry.get("index") if isinstance(entry.get("index"), int) else position + 1
                by_index[index] = {key: str(entry.get(key) or "").strip() for key in ("subject", "scene", "keep", "remove")}
        return [by_index.get(i + 1, {}) for i in range(len(images))]

    async def _current_caption(self, job_id: uuid.UUID) -> Caption | None:
        return (
            await self.session.execute(
                select(Caption).where(Caption.job_id == job_id, Caption.is_current.is_(True)).limit(1)
            )
        ).scalar_one_or_none()

    async def _save_caption(self, job: Job, values: dict[str, Any], generation_id: uuid.UUID | None, source: str = "AI") -> Caption:
        current = await self._current_caption(job.id)
        version = (current.version + 1) if current else 1
        await self.session.execute(
            update(Caption).where(Caption.job_id == job.id).values(is_current=False)
        )
        caption = Caption(
            job_id=job.id,
            version=version,
            is_current=True,
            language=values.get("language") or job.language,
            hook=values.get("hook", ""),
            caption=values.get("caption", ""),
            cta=values.get("cta", ""),
            hashtags=values.get("hashtags", []),
            tiktok_caption=values.get("tiktok_caption", ""),
            facebook_caption=values.get("facebook_caption", ""),
            source=source,
            generation_id=generation_id,
        )
        self.session.add(caption)
        await self.session.flush()
        return caption

    async def generate_caption(self, job: Job, mode: CaptionMode = "full") -> Caption:
        current = await self._current_caption(job.id)
        variables = {
            "language": job.language,
            "analysis": job.analysis or {},
            "image_count": job.image_count,
            "caption": current.caption if current else "",
            "current_hook": current.hook if current else "",
        }
        if mode == "full" or current is None:
            data, generation_id = await self.run_prompt(PromptType.CAPTION, variables, job_id=job.id, temperature=0.9)
            try:
                values = normalize_caption(data)
            except AIResponseParseError as exc:
                raise ExternalAPIError(str(exc), provider=self.provider.name, code="PARSE_ERROR") from exc
            return await self._save_caption(job, values, generation_id)

        base = {
            "hook": current.hook,
            "caption": current.caption,
            "cta": current.cta,
            "hashtags": list(current.hashtags or []),
            "tiktok_caption": current.tiktok_caption,
            "facebook_caption": current.facebook_caption,
            "language": current.language,
        }
        if mode == "hook":
            data, generation_id = await self.run_prompt(PromptType.HOOK, variables, job_id=job.id, temperature=1.0)
            hook = str(data.get("hook") or "").strip()
            if not hook:
                raise ExternalAPIError("Hook response did not contain 'hook'", provider=self.provider.name, code="PARSE_ERROR")
            base["hook"] = hook
        else:
            data, generation_id = await self.run_prompt(PromptType.HASHTAGS, variables, job_id=job.id, temperature=0.8)
            tags = normalize_hashtags(data.get("hashtags"))
            if not tags:
                raise ExternalAPIError("Hashtag response was empty", provider=self.provider.name, code="PARSE_ERROR")
            base["hashtags"] = tags
        return await self._save_caption(job, base, generation_id)

    async def save_manual_caption(self, job: Job, values: dict[str, Any]) -> Caption:
        values = {**values, "hashtags": normalize_hashtags(values.get("hashtags", []))}
        return await self._save_caption(job, values, None, source="MANUAL")

    async def recommend_music(self, job: Job, tracks: list[dict[str, Any]]) -> dict[str, Any]:
        data, _ = await self.run_prompt(
            PromptType.MUSIC_SELECTION,
            {"analysis": job.analysis or {}, "tracks": tracks},
            job_id=job.id,
            temperature=0.4,
        )
        return data
