"""Job lifecycle: creation, numbering, status transitions and step tracking."""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundError
from app.models.base import utcnow
from app.models.enums import (
    PIPELINE_STEPS,
    JobSource,
    JobStatus,
    LogLevel,
    StepName,
    StepStatus,
)
from app.models.job import Job, JobStep
from app.services.events import publish_event
from app.services.logging import log_event

SERVICE = "JobService"


async def next_job_number(session: AsyncSession) -> int:
    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "postgresql":
        return int((await session.execute(text("SELECT nextval('job_number_seq')"))).scalar_one())
    current = (await session.execute(select(func.max(Job.number)))).scalar()
    return int(current or 1000) + 1


def format_job_code(number: int, created: datetime) -> str:
    return f"JOB-{created.year}-{number:06d}"


async def create_job(
    session: AsyncSession,
    *,
    source: JobSource,
    language: str,
    telegram_chat_id: int | None = None,
    telegram_user_id: int | None = None,
    telegram_username: str | None = None,
    media_group_id: str | None = None,
    image_count: int = 0,
) -> Job:
    number = await next_job_number(session)
    now = utcnow()
    job = Job(
        number=number,
        code=format_job_code(number, now),
        status=JobStatus.RECEIVED,
        source=source,
        language=language,
        telegram_chat_id=telegram_chat_id,
        telegram_user_id=telegram_user_id,
        telegram_username=telegram_username,
        media_group_id=media_group_id,
        image_count=image_count,
        created_at=now,
    )
    session.add(job)
    await session.flush()
    for position, name in enumerate(PIPELINE_STEPS):
        step = JobStep(job_id=job.id, name=name, position=position, status=StepStatus.PENDING)
        if name == StepName.TELEGRAM_RECEIVED:
            step.status = StepStatus.COMPLETED if source == JobSource.TELEGRAM else StepStatus.SKIPPED
            step.started_at = now
            step.completed_at = now
            step.duration_ms = 0
        session.add(step)
    await session.flush()
    return job


async def get_job(session: AsyncSession, job_id: uuid.UUID, *, with_relations: bool = False) -> Job:
    query = select(Job).where(Job.id == job_id)
    if with_relations:
        query = query.options(
            selectinload(Job.steps),
            selectinload(Job.media_files),
            selectinload(Job.telegram_messages),
            selectinload(Job.captions),
            selectinload(Job.videos),
            selectinload(Job.publications),
        )
    job = (await session.execute(query)).scalar_one_or_none()
    if job is None:
        raise NotFoundError(f"Job {job_id} not found")
    return job


async def get_job_by_number(session: AsyncSession, number: int) -> Job | None:
    return (await session.execute(select(Job).where(Job.number == number))).scalar_one_or_none()


async def emit_job_update(job: Job) -> None:
    await publish_event(
        "job.updated",
        job_id=str(job.id),
        number=job.number,
        status=job.status,
        progress=job.progress,
        progress_message=job.progress_message,
        error_message=job.error_message,
    )


async def set_status(
    session: AsyncSession,
    job: Job,
    status: JobStatus,
    *,
    progress: int | None = None,
    message: str | None = None,
) -> None:
    job.status = status
    if progress is not None:
        job.progress = max(0, min(100, progress))
    if message is not None:
        job.progress_message = message
    now = utcnow()
    if status == JobStatus.READY_FOR_REVIEW:
        job.ready_at = now
        if job.started_at:
            # SQLite (tests) returns naive datetimes; they are stored as UTC.
            started = job.started_at if job.started_at.tzinfo else job.started_at.replace(tzinfo=timezone.utc)
            job.processing_seconds = (now - started).total_seconds()
    elif status in (JobStatus.PUBLISHED, JobStatus.PARTIALLY_PUBLISHED):
        job.completed_at = now
        job.published_at = now
    elif status == JobStatus.FAILED:
        job.failed_at = now
    elif status == JobStatus.CANCELLED:
        job.cancelled_at = now
    await session.commit()
    await emit_job_update(job)


async def set_progress(session: AsyncSession, job: Job, progress: int, message: str) -> None:
    job.progress = max(0, min(100, progress))
    job.progress_message = message
    await session.commit()
    await emit_job_update(job)


async def get_step(session: AsyncSession, job_id: uuid.UUID, name: StepName) -> JobStep:
    step = (
        await session.execute(select(JobStep).where(JobStep.job_id == job_id, JobStep.name == name))
    ).scalar_one_or_none()
    if step is None:
        step = JobStep(job_id=job_id, name=name, position=PIPELINE_STEPS.index(name))
        session.add(step)
        await session.flush()
    return step


@asynccontextmanager
async def track_step(
    session: AsyncSession, job: Job, name: StepName, *, service: str
) -> AsyncIterator[JobStep]:
    """Mark a step running, then completed or failed with duration and error."""

    step = await start_step(session, job, name)
    started = time.monotonic()
    try:
        yield step
    except Exception as exc:
        await session.rollback()
        await session.refresh(job)
        await fail_step(session, job, name, exc, service=service, duration_ms=int((time.monotonic() - started) * 1000))
        raise
    else:
        await complete_step(session, job, name, duration_ms=int((time.monotonic() - started) * 1000))


async def start_step(session: AsyncSession, job: Job, name: StepName) -> JobStep:
    step = await get_step(session, job.id, name)
    step.status = StepStatus.RUNNING
    step.started_at = utcnow()
    step.completed_at = None
    step.error = None
    step.attempts += 1
    await session.commit()
    await publish_event("step.updated", job_id=str(job.id), step=name, status=step.status)
    return step


def _elapsed_ms(step: JobStep) -> int | None:
    if step.started_at is None:
        return None
    started = step.started_at if step.started_at.tzinfo else step.started_at.replace(tzinfo=timezone.utc)
    return int((utcnow() - started).total_seconds() * 1000)


async def complete_step(session: AsyncSession, job: Job, name: StepName, *, duration_ms: int | None = None) -> None:
    """`duration_ms` defaults to the time since the step started (for steps that span worker runs)."""

    step = await get_step(session, job.id, name)
    step.status = StepStatus.COMPLETED
    step.completed_at = utcnow()
    step.duration_ms = duration_ms if duration_ms is not None else _elapsed_ms(step)
    await session.commit()
    await publish_event("step.updated", job_id=str(job.id), step=name, status=step.status)


async def fail_step(
    session: AsyncSession, job: Job, name: StepName, error: Exception | str, *, service: str, duration_ms: int | None = None
) -> None:
    step = await get_step(session, job.id, name)
    step.status = StepStatus.FAILED
    step.completed_at = utcnow()
    step.duration_ms = duration_ms if duration_ms is not None else _elapsed_ms(step)
    step.error = str(error)[:4000]
    await session.commit()
    await publish_event("step.updated", job_id=str(job.id), step=name, status=step.status)
    await log_event(
        service=service,
        event=f"{name.lower()}.failed",
        message=f"{name} failed: {error}",
        level=LogLevel.ERROR,
        job_id=job.id,
        duration_ms=step.duration_ms,
    )


async def mark_failed(session: AsyncSession, job: Job, error: str) -> None:
    job.error_message = error[:4000]
    await set_status(session, job, JobStatus.FAILED, message="Failed")
    await log_event(
        service=SERVICE,
        event="job.failed",
        message=f"Job {job.code} failed: {error}",
        level=LogLevel.ERROR,
        job_id=job.id,
    )


async def reset_failed_steps(session: AsyncSession, job: Job) -> list[str]:
    steps = (await session.execute(select(JobStep).where(JobStep.job_id == job.id))).scalars().all()
    reset = []
    for step in steps:
        if step.status in (StepStatus.FAILED, StepStatus.RUNNING):
            step.status = StepStatus.PENDING
            step.error = None
            reset.append(step.name)
    await session.flush()
    return reset


async def reset_steps(session: AsyncSession, job: Job, names: list[StepName]) -> None:
    for name in names:
        step = await get_step(session, job.id, name)
        step.status = StepStatus.PENDING
        step.error = None
        step.started_at = None
        step.completed_at = None
        step.duration_ms = None
    await session.flush()
