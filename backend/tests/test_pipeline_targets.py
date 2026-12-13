import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.models.enums import JobSource, JobStatus, JobTarget, MediaType, StepName, StepStatus
from app.models.media import MediaFile
from app.services.ai.prompt_service import seed_default_prompts
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job, get_step
from app.services.media_service import store_media_bytes
from app.services.settings_service import update_runtime_settings
from app.services.telegram.notifier import TelegramNotifier
from app.workers.jobs import run_pipeline


def _jpeg(color) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (360, 640), color).save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture
def queued(monkeypatch):
    """Capture queue calls instead of talking to Redis."""

    calls: list[tuple] = []

    async def fake_pipeline(job_id, mode="full"):
        calls.append(("pipeline", job_id, mode))

    async def fake_publish(job_id, platforms, overrides=None):
        calls.append(("publish", job_id, platforms))

    monkeypatch.setattr(actions, "enqueue_pipeline", fake_pipeline)
    monkeypatch.setattr(actions, "enqueue_publish", fake_publish)
    return calls


@pytest.fixture
def telegram(monkeypatch):
    """Record what the pipeline would send to Telegram."""

    sent: list[tuple] = []

    async def send_images(self, job, images, caption):
        sent.append(("images", len(images), caption))

    async def notify_images_ready(self, job):
        sent.append(("images_ready",))

    async def notify_ready(self, job, *, send_video, send_caption, publishing=None):
        sent.append(("ready", publishing))

    monkeypatch.setattr(TelegramNotifier, "send_images", send_images)
    monkeypatch.setattr(TelegramNotifier, "notify_images_ready", notify_images_ready)
    monkeypatch.setattr(TelegramNotifier, "notify_ready", notify_ready)
    return sent


async def _job_with_images(db, storage, target: JobTarget):
    await seed_default_prompts(db)
    await update_runtime_settings(db, {"video_width": 360, "video_height": 640, "video_fps": 15, "image_duration": 0.6, "transition_duration": 0.2})
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=2)
    job.target = target
    for position, color in enumerate([(200, 80, 60), (40, 90, 160)]):
        await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
            data=_jpeg(color), mime_type="image/jpeg", original_filename=f"{position}.jpg", position=position, storage=storage,
        )
    await db.commit()
    return job


async def _reload(db, job_id):
    db.expire_all()
    return await get_job(db, job_id)


def _ctx(storage):
    return {"settings": get_settings(), "storage": storage}


async def _processed(db, job_id):
    rows = await db.execute(
        select(MediaFile).where(MediaFile.job_id == job_id, MediaFile.type == MediaType.PROCESSED_IMAGE, MediaFile.is_deleted.is_(False))
    )
    return rows.scalars().all()


async def test_images_target_stops_after_images_and_sends_them(db, storage, telegram, queued):
    job = await _job_with_images(db, storage, JobTarget.IMAGES)
    job_id = job.id

    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "images_ready"

    job = await _reload(db, job_id)
    assert job.status == JobStatus.IMAGES_READY
    assert (await get_step(db, job.id, StepName.RENDER_VIDEO)).status == StepStatus.PENDING
    assert telegram[0][:2] == ("images", 2)
    assert "جارٍ إنشاء الفيديو" not in telegram[0][2]
    assert telegram[-1] == ("images_ready",)


async def test_video_after_images_reuses_images(db, storage, telegram, queued):
    job = await _job_with_images(db, storage, JobTarget.IMAGES)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    job = await _reload(db, job_id)
    first_images = {m.id for m in await _processed(db, job_id)}

    result = await actions.run_target(db, job, JobTarget.VIDEO)
    assert "images → video" in result
    assert queued[-1][2] == "resume"
    telegram.clear()
    assert await run_pipeline(_ctx(storage), str(job_id), "resume") == "ready"

    job = await _reload(db, job_id)
    assert job.status == JobStatus.READY_FOR_REVIEW
    assert {m.id for m in await _processed(db, job_id)} == first_images
    assert telegram == [("ready", None)]


async def test_redo_images_replaces_previous_set(db, storage, telegram, queued):
    job = await _job_with_images(db, storage, JobTarget.IMAGES)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    job = await _reload(db, job_id)
    first_images = {m.id for m in await _processed(db, job_id)}

    await actions.run_target(db, job, JobTarget.IMAGES)
    assert queued[-1][2] == "redo_images"
    await run_pipeline(_ctx(storage), str(job_id), "redo_images")

    db.expire_all()
    current = await _processed(db, job_id)
    assert len(current) == 2
    assert not first_images & {m.id for m in current}


async def test_publish_target_runs_everything_then_queues_publishing(db, storage, telegram, queued):
    job = await _job_with_images(db, storage, JobTarget.PUBLISH)
    job_id = job.id

    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "publishing"

    job = await _reload(db, job_id)
    assert job.status == JobStatus.PUBLISHING
    assert "جارٍ إنشاء الفيديو" in telegram[0][2]
    assert telegram[-1] == ("ready", ["tiktok", "facebook"])
    assert queued[-1] == ("publish", job_id, ["tiktok", "facebook"])


async def test_publish_on_ready_job_publishes_without_reprocessing(db, storage, telegram, queued):
    job = await _job_with_images(db, storage, JobTarget.VIDEO)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    job = await _reload(db, job_id)

    result = await actions.run_target(db, job, JobTarget.PUBLISH, ["facebook"])

    assert result == "Publishing to facebook"
    assert queued == [("publish", job_id, ["facebook"])]


async def test_run_target_refuses_active_jobs(db, storage, queued):
    job = await _job_with_images(db, storage, JobTarget.VIDEO)
    job_id = job.id
    job.status = JobStatus.PROCESSING_IMAGES
    await db.commit()

    with pytest.raises(Exception, match="already PROCESSING_IMAGES"):
        await actions.run_target(db, job, JobTarget.VIDEO)
    assert queued == []
