"""Per-job image modes: video-only from the originals (no AI) and the fast/batch override."""

import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.models.ai import APIUsage
from app.models.enums import ImageMode, JobSource, JobStatus, JobTarget, MediaType, StepName, StepStatus
from app.models.media import MediaFile
from app.services.ai.prompt_service import seed_default_prompts
from app.services.image import image_processor
from app.services.image.batch import BatchStatus, ImageBatchClient
from app.services.image.branding import Branding
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job, get_step
from app.services.media_service import store_media_bytes
from app.services.settings_service import RuntimeSettings, update_runtime_settings
from app.services.telegram.notifier import TelegramNotifier
from app.workers import ai as ai_worker
from app.workers import jobs as jobs_worker
from app.workers.jobs import run_pipeline

BRANDING = Branding("متجر أمارا", "", "")


def _jpeg(color) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (360, 640), color).save(out, format="JPEG")
    return out.getvalue()


class FakeBatchClient(ImageBatchClient):
    name = "gemini"

    def __init__(self) -> None:
        self.submitted = 0

    async def submit(self, requests, *, model, display_name):
        self.submitted += 1
        return "batches/per-job"

    async def get(self, name, *, model, keys):
        return BatchStatus("JOB_STATE_PENDING")

    async def cancel(self, name):
        pass


@pytest.fixture
def fake_batch(monkeypatch):
    client = FakeBatchClient()
    for module in (ai_worker, jobs_worker, actions):
        monkeypatch.setattr(module, "get_batch_client", lambda settings, storage: client)
    return client


@pytest.fixture
def queued(monkeypatch):
    calls: list[tuple] = []

    async def fake_pipeline(job_id, mode="full"):
        calls.append(("pipeline", job_id, mode))

    monkeypatch.setattr(actions, "enqueue_pipeline", fake_pipeline)
    monkeypatch.setattr(jobs_worker, "enqueue_pipeline", fake_pipeline)
    return calls


@pytest.fixture
def telegram(monkeypatch):
    sent: list[tuple] = []

    async def send_text(self, job, text, keyboard=None):
        sent.append(("text", text))

    async def send_images(self, job, images, caption):
        sent.append(("images", len(images)))

    async def notify_ready(self, job, *, send_video, send_caption, publishing=None):
        sent.append(("ready", publishing))

    async def notify_images_ready(self, job):
        sent.append(("images_ready",))

    for name, fn in [("send_text", send_text), ("send_images", send_images), ("notify_ready", notify_ready), ("notify_images_ready", notify_images_ready)]:
        monkeypatch.setattr(TelegramNotifier, name, fn)
    return sent


async def _job(db, storage, target: JobTarget, image_mode: str | None, **settings):
    await seed_default_prompts(db)
    await update_runtime_settings(
        db,
        {"image_provider": "gemini", "video_width": 360, "video_height": 640, "video_fps": 15, "image_duration": 0.6, "transition_duration": 0.2, **settings},
    )
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=2)
    job.target = target
    job.image_mode = image_mode
    for position, color in enumerate([(200, 80, 60), (40, 90, 160)]):
        await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
            data=_jpeg(color), mime_type="image/jpeg", original_filename=f"{position}.jpg", position=position, storage=storage,
        )
    await db.commit()
    return job


def _ctx(storage):
    return {"settings": get_settings(), "storage": storage}


async def _processed(db, job_id):
    db.expire_all()
    rows = await db.execute(
        select(MediaFile).where(MediaFile.job_id == job_id, MediaFile.type == MediaType.PROCESSED_IMAGE, MediaFile.is_deleted.is_(False))
    )
    return rows.scalars().all()


def test_job_mode_overrides_global_batch_setting():
    batch_on = RuntimeSettings(image_provider="gemini", image_batch_mode=True)
    batch_off = RuntimeSettings(image_provider="gemini", image_batch_mode=False)
    assert batch_on.job_uses_image_batch(None) is True
    assert batch_off.job_uses_image_batch(None) is False
    assert batch_on.job_uses_image_batch(ImageMode.FAST) is False
    assert batch_off.job_uses_image_batch(ImageMode.BATCH) is True
    assert RuntimeSettings(image_provider="fal").job_uses_image_batch(ImageMode.BATCH) is False
    assert RuntimeSettings(image_enhancement_enabled=False).job_uses_image_batch(ImageMode.BATCH) is False


async def test_video_only_uses_originals_without_any_ai_image_call(db, storage, telegram, queued, fake_batch, monkeypatch):
    def no_ai(*args, **kwargs):
        raise AssertionError("the image AI must not be used for a video-only job")

    monkeypatch.setattr(ai_worker, "get_image_provider", no_ai)
    job = await _job(db, storage, JobTarget.VIDEO, ImageMode.ORIGINAL, image_batch_mode=True)
    job_id = job.id

    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "ready"

    db.expire_all()
    job = await get_job(db, job_id)
    assert job.status == JobStatus.READY_FOR_REVIEW
    assert fake_batch.submitted == 0, "a video-only job must not go to the Batch API"
    processed = await _processed(db, job_id)
    assert {m.provider for m in processed} == {"none"}
    usage = (await db.execute(select(APIUsage.request_type).where(APIUsage.job_id == job_id))).scalars().all()
    assert not [kind for kind in usage if kind.startswith("IMAGE_ENHANCEMENT")]
    assert ("images", 2) not in telegram, "the user's own photos are not echoed back"
    assert telegram[-1] == ("ready", None)


async def test_video_only_draws_branding_even_in_ai_branding_mode(db, storage, telegram, queued, monkeypatch):
    drawn = []
    monkeypatch.setattr(image_processor, "apply_branding", lambda data, branding: drawn.append(branding) or data)
    job = await _job(
        db, storage, JobTarget.IMAGES, ImageMode.ORIGINAL,
        image_batch_mode=False, branding_enabled=True, branding_mode="ai", branding_title=BRANDING.title,
    )

    assert await run_pipeline(_ctx(storage), str(job.id), "full") == "images_ready"
    assert len(drawn) == 2 and all(b.title == BRANDING.title for b in drawn)


async def test_batch_choice_overrides_disabled_global_batch_mode(db, storage, telegram, queued, fake_batch):
    job = await _job(db, storage, JobTarget.IMAGES, ImageMode.BATCH, image_batch_mode=False)
    job_id = job.id

    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "waiting_for_ai_batch"
    assert fake_batch.submitted == 1
    db.expire_all()
    assert (await get_job(db, job_id)).status == JobStatus.WAITING_FOR_AI_BATCH


async def test_fast_choice_overrides_enabled_global_batch_mode(db, storage, telegram, queued, fake_batch):
    job = await _job(db, storage, JobTarget.IMAGES, ImageMode.FAST, image_batch_mode=True)

    assert await run_pipeline(_ctx(storage), str(job.id), "full") == "images_ready"
    assert fake_batch.submitted == 0
    assert {m.provider for m in await _processed(db, job.id)} == {"mock"}


async def test_switching_from_ai_images_to_video_only_redoes_the_images(db, storage, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES, ImageMode.FAST, image_batch_mode=False)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    db.expire_all()
    job = await get_job(db, job_id)

    await actions.run_target(db, job, JobTarget.VIDEO, image_mode=ImageMode.ORIGINAL)

    assert job.image_mode == ImageMode.ORIGINAL
    assert queued[-1][2] == "redo_images"
    assert (await get_step(db, job_id, StepName.PROCESS_IMAGES)).status == StepStatus.PENDING


async def test_same_source_keeps_finished_images(db, storage, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES, ImageMode.FAST, image_batch_mode=False)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    db.expire_all()
    job = await get_job(db, job_id)

    await actions.run_target(db, job, JobTarget.VIDEO, image_mode=ImageMode.BATCH)

    assert queued[-1][2] == "resume"
    assert (await get_step(db, job_id, StepName.PROCESS_IMAGES)).status == StepStatus.COMPLETED
