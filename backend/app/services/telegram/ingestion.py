"""Turn a collected batch of Telegram images into exactly one job."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.models.enums import JobSource, JobStatus, LogLevel
from app.models.job import Job
from app.models.telegram import TelegramMessage
from app.services.jobs.job_service import create_job, set_status
from app.services.logging import log_event

SERVICE = "TelegramIngestion"


@dataclass
class IncomingImage:
    message_id: int
    chat_id: int
    user_id: int | None
    file_id: str
    message_type: str
    username: str | None = None
    media_group_id: str | None = None
    file_unique_id: str | None = None
    file_name: str | None = None
    mime_type: str | None = None
    caption: str | None = None
    received_at: datetime = field(default_factory=utcnow)


def batch_key(chat_id: int, user_id: int | None) -> str:
    return f"{chat_id}:{user_id or 0}"


async def create_job_from_batch(
    session: AsyncSession,
    items: list[IncomingImage],
    *,
    language: str,
    max_images: int,
) -> tuple[Job, int]:
    """Persist the job + telegram_messages. Returns (job, dropped_count)."""

    items = sorted(items, key=lambda item: item.message_id)
    accepted, dropped = items[:max_images], max(0, len(items) - max_images)
    first = accepted[0]
    group_ids = sorted({item.media_group_id for item in accepted if item.media_group_id})

    job = await create_job(
        session,
        source=JobSource.TELEGRAM,
        language=language,
        telegram_chat_id=first.chat_id,
        telegram_user_id=first.user_id,
        telegram_username=first.username,
        media_group_id=group_ids[0] if group_ids else None,
        image_count=len(accepted),
    )
    for item in items:
        session.add(
            TelegramMessage(
                job_id=job.id,
                telegram_message_id=item.message_id,
                telegram_chat_id=item.chat_id,
                telegram_user_id=item.user_id,
                media_group_id=item.media_group_id,
                direction="IN",
                message_type=item.message_type,
                file_id=item.file_id,
                file_unique_id=item.file_unique_id,
                file_name=item.file_name,
                text=item.caption,
                received_at=item.received_at,
            )
        )
    await session.commit()

    await log_event(
        service=SERVICE,
        event="telegram.messages_received",
        message=f"Telegram batch received: {len(items)} image message(s) from chat {first.chat_id}",
        job_id=job.id,
        details={"message_ids": [i.message_id for i in items]},
    )
    if group_ids:
        await log_event(
            service=SERVICE,
            event="telegram.media_group_detected",
            message=f"Media group(s) detected: {', '.join(group_ids)}",
            job_id=job.id,
        )
    if dropped:
        await log_event(
            service=SERVICE,
            event="telegram.images_dropped",
            message=f"{dropped} image(s) ignored: MAX_IMAGES_PER_JOB is {max_images}",
            level=LogLevel.WARNING,
            job_id=job.id,
        )
    await log_event(
        service=SERVICE,
        event="job.created",
        message=f"Job {job.code} created with {len(accepted)} image(s)",
        level=LogLevel.SUCCESS,
        job_id=job.id,
    )
    return job, dropped


async def queue_job(session: AsyncSession, job: Job) -> None:
    from app.services.queue import enqueue_pipeline

    await set_status(session, job, JobStatus.QUEUED, progress=0, message="Queued")
    await enqueue_pipeline(job.id)
    await log_event(service=SERVICE, event="job.queued", message=f"Job {job.code} queued for processing", job_id=job.id)
