import re

from sqlalchemy import func, select

from app.models.enums import PIPELINE_STEPS, JobSource, JobStatus, StepName, StepStatus
from app.models.job import JobStep
from app.models.log import SystemLog
from app.models.telegram import TelegramMessage
from app.services.jobs.job_service import create_job, format_job_code, set_status
from app.services.telegram.ingestion import IncomingImage, create_job_from_batch


async def test_job_numbers_and_codes(db):
    first = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=3)
    second = await create_job(db, source=JobSource.DASHBOARD, language="English")
    await db.commit()

    assert first.number == 1001
    assert second.number == 1002
    year = first.created_at.year
    assert first.code == f"JOB-{year}-001001"
    assert re.fullmatch(r"JOB-\d{4}-\d{6}", second.code)
    assert first.status == JobStatus.RECEIVED
    assert first.image_count == 3


def test_format_job_code_pads_number():
    from datetime import datetime

    assert format_job_code(7, datetime(2026, 1, 1)) == "JOB-2026-000007"


async def test_job_gets_every_pipeline_step(db):
    telegram_job = await create_job(db, source=JobSource.TELEGRAM, language="English")
    dashboard_job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    await db.commit()

    steps = (await db.execute(select(JobStep).where(JobStep.job_id == telegram_job.id).order_by(JobStep.position))).scalars().all()
    assert [s.name for s in steps] == list(PIPELINE_STEPS)
    received = {s.name: s.status for s in steps}[StepName.TELEGRAM_RECEIVED]
    assert received == StepStatus.COMPLETED

    dash_received = (
        await db.execute(select(JobStep).where(JobStep.job_id == dashboard_job.id, JobStep.name == StepName.TELEGRAM_RECEIVED))
    ).scalar_one()
    assert dash_received.status == StepStatus.SKIPPED


async def test_set_status_emits_live_update(db, captured_events):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    await db.commit()
    await set_status(db, job, JobStatus.QUEUED, progress=0, message="Queued")

    updates = [e for e in captured_events if e["type"] == "job.updated"]
    assert updates and updates[-1]["status"] == JobStatus.QUEUED
    assert updates[-1]["progress_message"] == "Queued"


def _image(message_id: int, group: str | None) -> IncomingImage:
    return IncomingImage(
        message_id=message_id,
        chat_id=555,
        user_id=42,
        username="seller",
        file_id=f"file-{message_id}",
        message_type="photo",
        media_group_id=group,
    )


async def test_twenty_photos_in_two_albums_create_one_job(db):
    items = [_image(i, "album-a" if i < 10 else "album-b") for i in range(20)]
    job, dropped = await create_job_from_batch(db, list(reversed(items)), language="English", max_images=20)

    assert dropped == 0
    assert job.image_count == 20
    assert job.source == JobSource.TELEGRAM
    assert job.telegram_chat_id == 555
    stored = (await db.execute(select(TelegramMessage).where(TelegramMessage.job_id == job.id))).scalars().all()
    assert len(stored) == 20
    created_logs = (await db.execute(select(func.count()).select_from(SystemLog).where(SystemLog.event == "job.created"))).scalar_one()
    assert created_logs == 1


async def test_batch_over_limit_reports_dropped_images(db):
    items = [_image(i, None) for i in range(25)]
    job, dropped = await create_job_from_batch(db, items, language="English", max_images=20)

    assert dropped == 5
    assert job.image_count == 20
    warning = (await db.execute(select(SystemLog).where(SystemLog.event == "telegram.images_dropped"))).scalar_one()
    assert "5 image(s) ignored" in warning.message
