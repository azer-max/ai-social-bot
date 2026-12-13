"""Concurrent image enhancement pipeline.

Original -> validate -> AI enhancement (bounded concurrency + retries) -> processed
copy + thumbnail. Originals are never overwritten.
"""

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import ExternalAPIError, RetryableAPIError
from app.core.retry import RetryExhausted, with_retry
from app.models.enums import LogLevel, MediaType
from app.models.job import Job
from app.models.media import MediaFile
from app.services.ai.base import ImageInput, ImageResult
from app.services.ai.factory import estimate_cost
from app.services.ai.usage import record_usage
from app.services.image.branding import Branding, apply_branding
from app.services.image.providers.base import ImageAIProvider
from app.services.image.utils import (
    InvalidImageError,
    make_thumbnail,
    to_jpeg,
    validate_image,
)
from app.services.logging import log_event
from app.services.media_service import store_media_bytes
from app.services.storage import StorageBackend

SERVICE = "ImageProcessor"
ProgressCallback = Callable[[int, int], Awaitable[None]]


@dataclass
class _Outcome:
    original: MediaFile
    result: ImageResult | None
    error: str | None
    retries: int = 0


class ImageProcessor:
    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings,
        storage: StorageBackend,
        provider: ImageAIProvider | None,
        concurrency: int,
        max_retries: int,
        branding: Branding | None = None,
        cost_factor: float = 1.0,
        request_type: str = "IMAGE_ENHANCEMENT",
    ) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.provider = provider
        self.concurrency = max(1, concurrency)
        self.max_retries = max_retries
        self.branding = branding
        self.cost_factor = cost_factor
        self.request_type = request_type
        self._db_lock = asyncio.Lock()

    async def existing_processed(self, job_id: uuid.UUID) -> dict[uuid.UUID, MediaFile]:
        rows = (
            await self.session.execute(
                select(MediaFile).where(
                    MediaFile.job_id == job_id,
                    MediaFile.type == MediaType.PROCESSED_IMAGE,
                    MediaFile.is_deleted.is_(False),
                )
            )
        ).scalars()
        return {row.source_media_id: row for row in rows if row.source_media_id}

    async def _enhance(self, original: MediaFile, prompt: str, semaphore: asyncio.Semaphore) -> _Outcome:
        async with semaphore:
            raw = await self.storage.read(original.storage_path)
            prepared, _, _ = await asyncio.to_thread(to_jpeg, raw, max_side=2048, quality=92)
            if self.provider is None:
                return _Outcome(original, ImageResult("none", "none", prepared, "image/jpeg"), None)

            provider = self.provider

            async def attempt() -> ImageResult:
                return await provider.process_image(ImageInput(prepared, "image/jpeg"), prompt=prompt)

            try:
                result, retries = await with_retry(
                    attempt,
                    max_retries=self.max_retries,
                    operation_name=f"{provider.name}.process_image",
                    retry_on=(RetryableAPIError,),
                )
                await asyncio.to_thread(validate_image, result.data, self.settings.max_image_bytes * 2)
                return _Outcome(original, result, None, retries)
            except RetryExhausted as exc:
                return _Outcome(original, None, str(exc.last_error), exc.attempts - 1)
            except (ExternalAPIError, InvalidImageError) as exc:
                return _Outcome(original, None, str(exc))

    async def _persist(self, job: Job, outcome: _Outcome) -> MediaFile:
        original = outcome.original
        if outcome.result is not None:
            data, mime, provider = outcome.result.data, outcome.result.mime_type, outcome.result.provider
        else:
            raw = await self.storage.read(original.storage_path)
            data, _, _ = await asyncio.to_thread(to_jpeg, raw, max_side=2048, quality=92)
            mime, provider = "image/jpeg", "original-fallback"
        if self.branding is not None and not self.branding.is_empty:
            data = await asyncio.to_thread(apply_branding, data, self.branding)
            mime = "image/jpeg"
        info = await asyncio.to_thread(validate_image, data, self.settings.max_image_bytes * 2)
        thumb_bytes = await asyncio.to_thread(make_thumbnail, data)

        async with self._db_lock:
            processed = await store_media_bytes(
                self.session,
                job_id=job.id,
                job_code=job.code,
                media_type=MediaType.PROCESSED_IMAGE,
                data=data,
                mime_type=mime,
                original_filename=f"processed_{original.position:03d}.{mime.split('/')[-1].replace('jpeg', 'jpg')}",
                position=original.position,
                width=info.width,
                height=info.height,
                source_media_id=original.id,
                provider=provider,
                storage=self.storage,
            )
            thumb = await store_media_bytes(
                self.session,
                job_id=job.id,
                job_code=job.code,
                media_type=MediaType.THUMBNAIL,
                data=thumb_bytes,
                mime_type="image/jpeg",
                original_filename=f"thumb_processed_{original.position:03d}.jpg",
                position=original.position,
                source_media_id=processed.id,
                storage=self.storage,
            )
            processed.thumbnail_id = thumb.id
            if outcome.result is not None and outcome.result.provider not in ("none", "local"):
                await record_usage(
                    self.session,
                    job_id=job.id,
                    provider=outcome.result.provider,
                    model=outcome.result.model,
                    request_type=self.request_type,
                    input_tokens=outcome.result.input_tokens,
                    output_tokens=outcome.result.output_tokens,
                    estimated_cost=round(
                        (
                            estimate_cost(self.settings, outcome.result.input_tokens, 0)
                            + (self.provider.cost_per_image if self.provider else 0.0)
                        )
                        * self.cost_factor,
                        6,
                    ),
                    is_mock=outcome.result.is_mock,
                )
            await self.session.commit()
        return processed

    async def process_batch(
        self,
        job: Job,
        originals: list[MediaFile],
        *,
        prompt: str,
        on_progress: ProgressCallback | None = None,
        force: bool = False,
        prompts: dict[uuid.UUID, str] | None = None,
    ) -> list[MediaFile]:
        """`prompts` overrides `prompt` per original media id."""
        existing = {} if force else await self.existing_processed(job.id)
        todo = [item for item in originals if item.id not in existing]
        total = len(originals)
        done = total - len(todo)
        provider_name = self.provider.name if self.provider else "none"
        await log_event(
            service=SERVICE,
            event="image_processing.started",
            message=f"Image processing started: {len(todo)} image(s) with provider '{provider_name}', concurrency {self.concurrency}",
            job_id=job.id,
            details={"total": total, "skipped_existing": done},
        )
        started = time.monotonic()
        semaphore = asyncio.Semaphore(self.concurrency)
        failures: list[str] = []
        results: dict[uuid.UUID, MediaFile] = dict(existing)

        async def run(original: MediaFile) -> None:
            nonlocal done
            outcome = await self._enhance(original, (prompts or {}).get(original.id, prompt), semaphore)
            await self._log_failure(job, outcome, failures)
            results[original.id] = await self._persist(job, outcome)
            done += 1
            if on_progress:
                async with self._db_lock:
                    await on_progress(done, total)

        await asyncio.gather(*(run(item) for item in todo))

        await self._finish(job, len(todo), total, failures, int((time.monotonic() - started) * 1000))
        return [results[item.id] for item in originals if item.id in results]

    async def apply_results(
        self,
        job: Job,
        originals: list[MediaFile],
        results: dict[uuid.UUID, ImageResult | str],
        *,
        existing: dict[uuid.UUID, MediaFile] | None = None,
    ) -> list[MediaFile]:
        """Persist results that were produced elsewhere (Batch API). A `str` result is that photo's error.

        Originals without a result fall back to the original photo, like failed enhancements do.
        """

        stored: dict[uuid.UUID, MediaFile] = dict(existing or {})
        started = time.monotonic()
        outcomes: list[_Outcome] = []
        for original in (item for item in originals if item.id not in stored):
            result = results.get(original.id, "No result returned for this photo")
            outcome = _Outcome(original, None, result) if isinstance(result, str) else _Outcome(original, result, None)
            if outcome.result is not None:
                try:
                    await asyncio.to_thread(validate_image, outcome.result.data, self.settings.max_image_bytes * 2)
                except InvalidImageError as exc:
                    outcome = _Outcome(original, None, str(exc))
            outcomes.append(outcome)
        errors = [outcome.error for outcome in outcomes if outcome.error]
        # Nothing is stored when every photo failed, so a retry does not mistake fallbacks for finished work.
        if outcomes and len(errors) == len(outcomes) and self.provider is not None:
            raise ExternalAPIError(f"All {len(outcomes)} image enhancements failed. Last error: {errors[-1]}", provider=self.provider.name)
        failures: list[str] = []
        for outcome in outcomes:
            await self._log_failure(job, outcome, failures)
            stored[outcome.original.id] = await self._persist(job, outcome)
        await self._finish(job, len(outcomes), len(originals), failures, int((time.monotonic() - started) * 1000))
        return [stored[item.id] for item in originals if item.id in stored]

    async def _log_failure(self, job: Job, outcome: _Outcome, failures: list[str]) -> None:
        if not outcome.error:
            return
        failures.append(outcome.error)
        await log_event(
            service=SERVICE,
            event="image.enhancement_failed",
            message=f"Image {outcome.original.position + 1} enhancement failed, using original: {outcome.error}",
            level=LogLevel.WARNING,
            job_id=job.id,
        )

    async def _finish(self, job: Job, attempted: int, total: int, failures: list[str], duration_ms: int) -> None:
        if attempted and len(failures) == attempted and self.provider is not None:
            raise ExternalAPIError(
                f"All {attempted} image enhancements failed. Last error: {failures[-1]}",
                provider=self.provider.name,
            )
        await log_event(
            service=SERVICE,
            event="image_processing.completed",
            message=f"Image processing completed: {total - len(failures)}/{total} enhanced"
            + (f", {len(failures)} fell back to original" if failures else ""),
            level=LogLevel.WARNING if failures else LogLevel.SUCCESS,
            job_id=job.id,
            duration_ms=duration_ms,
        )
