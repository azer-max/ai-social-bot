"""Persist AI usage and generation records."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AIGeneration, APIUsage
from app.models.enums import GenerationStatus


async def record_usage(
    session: AsyncSession,
    *,
    job_id: uuid.UUID | None,
    provider: str,
    model: str,
    request_type: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    estimated_cost: float = 0.0,
    success: bool = True,
    is_mock: bool = False,
) -> APIUsage:
    usage = APIUsage(
        job_id=job_id,
        provider=provider,
        model=model,
        request_type=request_type,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        estimated_cost=0.0 if is_mock else estimated_cost,
        success=success,
        is_mock=is_mock,
    )
    session.add(usage)
    await session.flush()
    return usage


async def record_generation(
    session: AsyncSession,
    *,
    job_id: uuid.UUID | None,
    provider: str,
    model: str,
    request_type: str,
    success: bool,
    prompt_id: uuid.UUID | None = None,
    prompt_version: int | None = None,
    input_summary: dict[str, Any] | None = None,
    output: dict[str, Any] | None = None,
    error: str | None = None,
    duration_ms: int | None = None,
    is_mock: bool = False,
) -> AIGeneration:
    generation = AIGeneration(
        job_id=job_id,
        provider=provider,
        model=model,
        request_type=request_type,
        status=GenerationStatus.SUCCESS if success else GenerationStatus.FAILED,
        prompt_id=prompt_id,
        prompt_version=prompt_version,
        input_summary=input_summary,
        output=output,
        error=error,
        duration_ms=duration_ms,
        is_mock=is_mock,
    )
    session.add(generation)
    await session.flush()
    return generation
