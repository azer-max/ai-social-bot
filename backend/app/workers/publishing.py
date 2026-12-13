"""Publishing task: each platform independently, then a Telegram report."""

import uuid

from app.config import Settings
from app.database import SessionLocal
from app.models.enums import PublishKind, StepName, StepStatus
from app.services.jobs.job_service import get_job, get_step, mark_failed
from app.services.publishing.publish_service import PublishService
from app.services.settings_service import get_runtime_settings
from app.services.storage import StorageBackend
from app.services.telegram.notifier import TelegramNotifier
from app.workers.jobs import step_download


async def publish_job(ctx: dict, job_id: str, platforms: list[str], overrides: dict[str, str] | None = None, kind: str = PublishKind.VIDEO) -> str:
    settings: Settings = ctx["settings"]
    storage: StorageBackend = ctx["storage"]
    async with SessionLocal() as session:
        runtime = await get_runtime_settings(session)
        service = PublishService(session, settings=settings, runtime=runtime, storage=storage)
        try:
            if kind == PublishKind.PHOTOS:
                job = await get_job(session, uuid.UUID(job_id))
                if (await get_step(session, job.id, StepName.DOWNLOAD)).status != StepStatus.COMPLETED:
                    await step_download(session, job, runtime, storage, settings)
                status = await service.publish_photos_job(uuid.UUID(job_id), platforms, overrides)
            else:
                status = await service.publish_job(uuid.UUID(job_id), platforms, overrides)
        except Exception as exc:
            await session.rollback()
            job = await get_job(session, uuid.UUID(job_id))
            await mark_failed(session, job, f"Publishing error: {exc}")
            await TelegramNotifier(session, settings=settings, storage=storage).notify_failed(job)
            return "failed"
        job = await get_job(session, uuid.UUID(job_id))
        await TelegramNotifier(session, settings=settings, storage=storage).notify_published(job)
        return status
