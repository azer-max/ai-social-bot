"""Versioned AI prompts stored in the database."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotConfiguredError, NotFoundError
from app.models.ai import AIPrompt
from app.models.enums import PromptType
from app.prompts.defaults import DEFAULT_PROMPTS


async def seed_default_prompts(session: AsyncSession) -> int:
    created = 0
    for item in DEFAULT_PROMPTS:
        exists = (
            await session.execute(select(AIPrompt.id).where(AIPrompt.type == item["type"]).limit(1))
        ).scalar_one_or_none()
        if exists:
            continue
        session.add(
            AIPrompt(name=item["name"], type=item["type"], prompt=item["prompt"], version=1, active=True)
        )
        created += 1
    await session.flush()
    return created


async def get_active_prompt(session: AsyncSession, prompt_type: PromptType) -> AIPrompt:
    prompt = (
        await session.execute(
            select(AIPrompt)
            .where(AIPrompt.type == prompt_type, AIPrompt.active.is_(True))
            .order_by(AIPrompt.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if prompt is None:
        raise NotConfiguredError(f"No active prompt for {prompt_type}. Activate one in Prompts.")
    return prompt


async def get_prompt(session: AsyncSession, prompt_id: uuid.UUID) -> AIPrompt:
    prompt = await session.get(AIPrompt, prompt_id)
    if prompt is None:
        raise NotFoundError("Prompt not found")
    return prompt


async def _next_version(session: AsyncSession, prompt_type: str) -> int:
    current = (
        await session.execute(select(func.max(AIPrompt.version)).where(AIPrompt.type == prompt_type))
    ).scalar()
    return int(current or 0) + 1


async def create_prompt(
    session: AsyncSession,
    *,
    name: str,
    prompt_type: PromptType,
    prompt: str,
    notes: str | None = None,
    activate: bool = False,
) -> AIPrompt:
    item = AIPrompt(
        name=name,
        type=prompt_type,
        prompt=prompt,
        version=await _next_version(session, prompt_type),
        active=False,
        notes=notes,
    )
    session.add(item)
    await session.flush()
    if activate:
        await activate_prompt(session, item.id)
    return item


async def duplicate_prompt(session: AsyncSession, prompt_id: uuid.UUID) -> AIPrompt:
    source = await get_prompt(session, prompt_id)
    return await create_prompt(
        session,
        name=f"{source.name} (copy)",
        prompt_type=PromptType(source.type),
        prompt=source.prompt,
        notes=f"Duplicated from v{source.version}",
    )


async def activate_prompt(session: AsyncSession, prompt_id: uuid.UUID) -> AIPrompt:
    prompt = await get_prompt(session, prompt_id)
    await session.execute(
        update(AIPrompt).where(AIPrompt.type == prompt.type).values(active=False)
    )
    prompt.active = True
    await session.flush()
    await session.refresh(prompt)
    return prompt
