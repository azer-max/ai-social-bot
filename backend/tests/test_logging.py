from sqlalchemy import select

from app.models.enums import JobSource, LogLevel
from app.models.log import SystemLog
from app.services.jobs.job_service import create_job
from app.services.logging import log_event


async def test_log_event_persists_row_and_broadcasts(db, captured_events):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    await db.commit()

    await log_event(
        service="FFmpegService",
        event="video.render_failed",
        message="Render failed: no frames",
        level=LogLevel.ERROR,
        job_id=job.id,
        details={"frames": 0},
        duration_ms=42,
    )

    row = (await db.execute(select(SystemLog).where(SystemLog.event == "video.render_failed"))).scalar_one()
    assert row.service == "FFmpegService"
    assert row.level == LogLevel.ERROR
    assert row.job_id == job.id
    assert row.duration_ms == 42
    assert row.message == "Render failed: no frames"

    live = [e for e in captured_events if e["type"] == "log.created"]
    assert live and live[-1]["message"] == "Render failed: no frames"


async def test_log_survives_rollback_of_caller_session(db):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    await db.commit()

    await log_event(service="Test", event="op.started", message="started", job_id=job.id)
    await db.rollback()

    count = len((await db.execute(select(SystemLog).where(SystemLog.event == "op.started"))).scalars().all())
    assert count == 1


async def test_log_event_never_raises_when_database_fails(captured_events):
    class BrokenSession:
        async def __aenter__(self):
            raise RuntimeError("database unavailable")

        async def __aexit__(self, *exc):
            return False

    await log_event(service="Test", event="x", message="still fine", session_factory=lambda: BrokenSession())
