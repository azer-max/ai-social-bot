import asyncio
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.api.deps import DB, AppSettings, CurrentUser, Storage
from app.core.errors import AppError
from app.models.ai import AIGeneration, AIPrompt, APIUsage
from app.models.enums import LogLevel, MediaType, PromptType
from app.models.job import Job
from app.models.media import MediaFile
from app.schemas.ai import (
    GenerationOut,
    PromptCreate,
    PromptOut,
    PromptTest,
    PromptTestResult,
    PromptUpdate,
    UsageSummary,
)
from app.services.ai import prompt_service
from app.services.ai.base import ImageInput
from app.services.ai.gemini_service import GeminiService
from app.services.ai.json_utils import render_prompt
from app.services.image.utils import to_jpeg
from app.services.logging import log_event
from app.services.settings_service import get_runtime_settings

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status")
async def ai_status(settings: AppSettings, db: DB, _: CurrentUser) -> dict:
    runtime = await get_runtime_settings(db)
    return {
        "mock_mode": settings.mock_external_apis,
        "gemini_configured": settings.gemini_configured(),
        "text_model": runtime.gemini_model,
        "image_model": runtime.gemini_image_model,
        "image_provider": runtime.image_provider,
        "image_enhancement_enabled": runtime.image_enhancement_enabled,
        "providers": {
            "gemini": settings.gemini_configured(),
            "fal": bool(settings.fal_api_key),
            "replicate": bool(settings.replicate_api_token),
            "local": True,
        },
    }


@router.get("/usage", response_model=UsageSummary)
async def usage(db: DB, _: CurrentUser, days: int = Query(30, ge=1, le=365)) -> UsageSummary:
    now = datetime.now(timezone.utc)
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_month = start_today.replace(day=1)
    since = min(now - timedelta(days=days), start_month)
    rows = (await db.execute(select(APIUsage).where(APIUsage.created_at >= since))).scalars().all()

    def bucket(items):
        return {
            "requests": len(items),
            "input_tokens": sum(i.input_tokens for i in items),
            "output_tokens": sum(i.output_tokens for i in items),
            "total_tokens": sum(i.total_tokens for i in items),
            "cost": round(sum(i.estimated_cost for i in items), 4),
            "failed": sum(1 for i in items if not i.success),
        }

    def aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    today = [r for r in rows if aware(r.created_at) >= start_today]
    month = [r for r in rows if aware(r.created_at) >= start_month]
    by_provider: dict = defaultdict(list)
    by_type: dict = defaultdict(list)
    by_job: dict = defaultdict(list)
    daily: dict = defaultdict(list)
    for r in month:
        by_provider[(r.provider, r.model)].append(r)
        by_type[r.request_type].append(r)
        if r.job_id:
            by_job[r.job_id].append(r)
    for r in rows:
        if aware(r.created_at) >= now - timedelta(days=days):
            daily[aware(r.created_at).date().isoformat()].append(r)
    numbers = {}
    if by_job:
        numbers = {j.id: j.number for j in (await db.execute(select(Job).where(Job.id.in_(list(by_job))))).scalars()}
    labels = [(now.date() - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    return UsageSummary(
        today=bucket(today),
        month=bucket(month),
        by_provider=[{"provider": p, "model": m, **bucket(v)} for (p, m), v in by_provider.items()],
        by_type=[{"request_type": t, **bucket(v)} for t, v in by_type.items()],
        by_job=sorted(
            [{"job_id": str(j), "job_number": numbers.get(j), **bucket(v)} for j, v in by_job.items()],
            key=lambda x: x["cost"],
            reverse=True,
        )[:20],
        daily=[{"date": d, **bucket(daily.get(d, []))} for d in labels],
    )


@router.get("/generations", response_model=list[GenerationOut])
async def generations(db: DB, _: CurrentUser, job_id: uuid.UUID | None = None, limit: int = Query(50, le=500)) -> list[AIGeneration]:
    query = select(AIGeneration).order_by(AIGeneration.created_at.desc()).limit(limit)
    if job_id:
        query = query.where(AIGeneration.job_id == job_id)
    return list((await db.execute(query)).scalars())


@router.get("/prompts", response_model=list[PromptOut])
async def list_prompts(db: DB, _: CurrentUser, prompt_type: str | None = Query(None, alias="type")) -> list[AIPrompt]:
    query = select(AIPrompt).order_by(AIPrompt.type, AIPrompt.version.desc())
    if prompt_type:
        query = query.where(AIPrompt.type == prompt_type)
    return list((await db.execute(query)).scalars())


@router.get("/prompts/types")
async def prompt_types(_: CurrentUser) -> list[str]:
    return [t.value for t in PromptType]


@router.post("/prompts", response_model=PromptOut, status_code=status.HTTP_201_CREATED)
async def create_prompt(body: PromptCreate, db: DB, user: CurrentUser) -> AIPrompt:
    prompt = await prompt_service.create_prompt(db, name=body.name, prompt_type=body.type, prompt=body.prompt, notes=body.notes, activate=body.activate)
    await log_event(service="Prompts", event="prompt.created", message=f"Prompt {body.type} v{prompt.version} created by {user.email}")
    return prompt


@router.get("/prompts/{prompt_id}", response_model=PromptOut)
async def get_prompt(prompt_id: uuid.UUID, db: DB, _: CurrentUser) -> AIPrompt:
    return await prompt_service.get_prompt(db, prompt_id)


@router.put("/prompts/{prompt_id}", response_model=PromptOut)
async def update_prompt(prompt_id: uuid.UUID, body: PromptUpdate, db: DB, user: CurrentUser) -> AIPrompt:
    current = await prompt_service.get_prompt(db, prompt_id)
    if body.save_as_new_version:
        prompt = await prompt_service.create_prompt(
            db,
            name=body.name or current.name,
            prompt_type=PromptType(current.type),
            prompt=body.prompt or current.prompt,
            notes=body.notes if body.notes is not None else f"Edited from v{current.version}",
            activate=body.activate,
        )
    else:
        current.name = body.name or current.name
        current.prompt = body.prompt or current.prompt
        current.notes = body.notes if body.notes is not None else current.notes
        prompt = current
        if body.activate:
            prompt = await prompt_service.activate_prompt(db, current.id)
    await db.flush()
    await db.refresh(prompt)
    await log_event(service="Prompts", event="prompt.saved", message=f"Prompt {prompt.type} v{prompt.version} saved by {user.email}")
    return prompt


@router.post("/prompts/{prompt_id}/duplicate", response_model=PromptOut, status_code=status.HTTP_201_CREATED)
async def duplicate_prompt(prompt_id: uuid.UUID, db: DB, _: CurrentUser) -> AIPrompt:
    prompt = await prompt_service.duplicate_prompt(db, prompt_id)
    await log_event(service="Prompts", event="prompt.duplicated", message=f"Prompt {prompt.type} duplicated as v{prompt.version}")
    return prompt


@router.post("/prompts/{prompt_id}/activate", response_model=PromptOut)
async def activate_prompt(prompt_id: uuid.UUID, db: DB, user: CurrentUser) -> AIPrompt:
    prompt = await prompt_service.activate_prompt(db, prompt_id)
    await log_event(service="Prompts", event="prompt.activated", message=f"Prompt {prompt.type} v{prompt.version} activated by {user.email}", level=LogLevel.SUCCESS)
    return prompt


@router.delete("/prompts/{prompt_id}")
async def delete_prompt(prompt_id: uuid.UUID, db: DB, _: CurrentUser) -> dict:
    prompt = await prompt_service.get_prompt(db, prompt_id)
    if prompt.active:
        raise AppError("Activate another version before deleting the active prompt")
    await db.delete(prompt)
    return {"message": "Deleted"}


@router.post("/prompts/test", response_model=PromptTestResult)
async def test_prompt(body: PromptTest, db: DB, storage: Storage, settings: AppSettings, _: CurrentUser) -> PromptTestResult:
    variables = dict(body.variables)
    images: list[ImageInput] = []
    if body.job_id:
        job = await db.get(Job, body.job_id)
        if job:
            variables.setdefault("analysis", job.analysis or {})
            variables.setdefault("language", job.language)
            variables.setdefault("image_count", job.image_count)
            if body.include_images:
                media = (
                    await db.execute(
                        select(MediaFile)
                        .where(MediaFile.job_id == job.id, MediaFile.type == MediaType.ORIGINAL_IMAGE, MediaFile.is_deleted.is_(False))
                        .order_by(MediaFile.position)
                        .limit(6)
                    )
                ).scalars().all()
                for item in media:
                    jpeg, _, _ = await asyncio.to_thread(to_jpeg, await storage.read(item.storage_path), max_side=768, quality=80)
                    images.append(ImageInput(jpeg, "image/jpeg"))
    runtime = await get_runtime_settings(db)
    result = await GeminiService(db, settings=settings, max_retries=0, model=runtime.gemini_model, fallback_models=runtime.fallback_model_list).test_prompt(body.prompt, variables, images or None)
    return PromptTestResult(
        provider=result.provider,
        model=result.model,
        output=result.data,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        is_mock=result.is_mock,
        rendered_prompt=render_prompt(body.prompt, variables),
    )
