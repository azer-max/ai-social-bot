import io
from types import SimpleNamespace

import pytest
from google.genai import types
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.core.errors import ExternalAPIError
from app.models.ai import APIUsage
from app.models.enums import JobSource, JobStatus, JobTarget, MediaType, StepName, StepStatus
from app.models.media import MediaFile
from app.services.ai.base import ImageInput, ImageResult
from app.services.ai.factory import estimate_cost
from app.services.ai.prompt_service import seed_default_prompts
from app.services.image import batch as batch_module
from app.services.image.batch import BatchRequest, BatchStatus, GeminiBatchClient, ImageBatchClient
from app.services.image.providers.mock import MockImageProvider
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job, get_step
from app.services.media_service import store_media_bytes
from app.services.settings_service import update_runtime_settings
from app.services.telegram.notifier import TelegramNotifier
from app.workers import ai as ai_worker
from app.workers import jobs as jobs_worker
from app.workers.jobs import poll_image_batch, poll_image_batches, run_pipeline


def _jpeg(color, size=(360, 640)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG")
    return out.getvalue()


class FakeBatchClient(ImageBatchClient):
    name = "gemini"

    def __init__(self) -> None:
        self.submitted: list[tuple[str, list[BatchRequest]]] = []
        self.status = BatchStatus("JOB_STATE_PENDING")
        self.cancelled: str | None = None
        self.submit_error: Exception | None = None

    async def submit(self, requests, *, model, display_name):
        if self.submit_error:
            raise self.submit_error
        self.submitted.append((model, requests))
        return "batches/test-1"

    async def get(self, name, *, model, keys):
        return self.status

    async def cancel(self, name):
        self.cancelled = name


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

    monkeypatch.setattr(jobs_worker, "enqueue_pipeline", fake_pipeline)
    monkeypatch.setattr(actions, "enqueue_pipeline", fake_pipeline)
    return calls


@pytest.fixture
def telegram(monkeypatch):
    sent: list[tuple] = []

    async def send_text(self, job, text, keyboard=None):
        sent.append(("text", text))

    async def send_images(self, job, images, caption):
        sent.append(("images", len(images), caption))

    async def notify_images_ready(self, job):
        sent.append(("images_ready",))

    async def notify_ready(self, job, *, send_video, send_caption, publishing=None):
        sent.append(("ready", publishing))

    async def notify_failed(self, job):
        sent.append(("failed", job.error_message))

    for name, fn in [("send_text", send_text), ("send_images", send_images), ("notify_images_ready", notify_images_ready), ("notify_ready", notify_ready), ("notify_failed", notify_failed)]:
        monkeypatch.setattr(TelegramNotifier, name, fn)
    return sent


async def _job(db, storage, target: JobTarget):
    await seed_default_prompts(db)
    await update_runtime_settings(
        db,
        {"image_provider": "gemini", "image_batch_mode": True, "video_width": 360, "video_height": 640, "video_fps": 15, "image_duration": 0.6, "transition_duration": 0.2},
    )
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=2)
    job.target = target
    for position, color in enumerate([(200, 80, 60), (40, 90, 160)]):
        await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
            data=_jpeg(color), mime_type="image/jpeg", original_filename=f"{position}.jpg", position=position, storage=storage,
        )
    await db.commit()
    return job


def _ctx(storage):
    return {"settings": get_settings(), "storage": storage}


async def _reload(db, job_id):
    db.expire_all()
    return await get_job(db, job_id)


async def _processed(db, job_id):
    db.expire_all()
    rows = await db.execute(
        select(MediaFile)
        .where(MediaFile.job_id == job_id, MediaFile.type == MediaType.PROCESSED_IMAGE, MediaFile.is_deleted.is_(False))
        .order_by(MediaFile.position)
    )
    return rows.scalars().all()


async def test_submit_pauses_pipeline_and_notifies(db, storage, fake_batch, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES)
    job_id = job.id

    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "waiting_for_ai_batch"

    job = await _reload(db, job_id)
    assert job.status == JobStatus.WAITING_FOR_AI_BATCH
    assert job.ai_batch["name"] == "batches/test-1"
    assert len(job.ai_batch["keys"]) == 2
    assert (await get_step(db, job_id, StepName.PROCESS_IMAGES)).status == StepStatus.RUNNING
    model, requests = fake_batch.submitted[0]
    assert model == "gemini-3.1-flash-image"
    assert [r.key for r in requests] == job.ai_batch["keys"]
    assert all(r.prompt and r.image.data for r in requests)
    assert await _processed(db, job_id) == []
    assert telegram[0][0] == "text" and "الوضع الاقتصادي" in telegram[0][1]
    assert queued == []


async def test_poll_pending_keeps_waiting(db, storage, fake_batch, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES)
    await run_pipeline(_ctx(storage), str(job.id), "full")
    fake_batch.status = BatchStatus("JOB_STATE_RUNNING")

    assert await poll_image_batches(_ctx(storage)) == {str(job.id): "pending"}

    job = await _reload(db, job.id)
    assert job.status == JobStatus.WAITING_FOR_AI_BATCH
    assert job.ai_batch["state"] == "JOB_STATE_RUNNING"
    assert job.ai_batch["polls"] == 1
    assert "running" in job.progress_message
    assert queued == []


async def test_poll_success_persists_images_and_continues(db, storage, fake_batch, telegram, queued, monkeypatch):
    monkeypatch.setattr(MockImageProvider, "cost_per_image", 0.04)
    job = await _job(db, storage, JobTarget.IMAGES)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    job = await _reload(db, job_id)
    first, second = job.ai_batch["keys"]
    fake_batch.status = BatchStatus(
        "JOB_STATE_SUCCEEDED",
        results={
            first: ImageResult("gemini", "gemini-3.1-flash-image", _jpeg((10, 200, 10)), "image/jpeg", input_tokens=1000, output_tokens=1290),
            second: "Gemini returned no image data (finish_reason=SAFETY)",
        },
    )
    telegram.clear()

    assert await poll_image_batch(_ctx(storage), str(job_id)) == "succeeded"

    processed = await _processed(db, job_id)
    assert [m.provider for m in processed] == ["gemini", "original-fallback"]
    assert (await get_step(db, job_id, StepName.PROCESS_IMAGES)).status == StepStatus.COMPLETED
    job = await _reload(db, job_id)
    assert job.status == JobStatus.QUEUED
    assert queued == [("pipeline", job_id, "resume")]
    assert telegram == [("images", 2, f"🖼 <b>طلب #{job.number}</b> · الصور جاهزة (صورتان)")]

    usage = (await db.execute(select(APIUsage).where(APIUsage.job_id == job_id, APIUsage.request_type == "IMAGE_ENHANCEMENT_BATCH"))).scalars().all()
    assert len(usage) == 1
    assert usage[0].estimated_cost == pytest.approx((estimate_cost(get_settings(), 1000, 0) + 0.04) * 0.5)

    # A second poll must not persist the batch again.
    assert await poll_image_batch(_ctx(storage), str(job_id)) == "skipped"

    telegram.clear()
    assert await run_pipeline(_ctx(storage), str(job_id), "resume") == "images_ready"
    assert (await _reload(db, job_id)).status == JobStatus.IMAGES_READY
    assert telegram == [("images_ready",)]
    assert len(await _processed(db, job_id)) == 2


async def test_batch_expired_fails_step_and_notifies(db, storage, fake_batch, telegram, queued):
    job = await _job(db, storage, JobTarget.VIDEO)
    job_id = job.id
    await run_pipeline(_ctx(storage), str(job_id), "full")
    fake_batch.status = BatchStatus("JOB_STATE_EXPIRED", error="expired after 48 hours")

    assert await poll_image_batch(_ctx(storage), str(job_id)) == "failed"

    job = await _reload(db, job_id)
    assert job.status == JobStatus.FAILED
    assert "expired" in job.error_message and "batches/test-1" in job.error_message
    step = await get_step(db, job_id, StepName.PROCESS_IMAGES)
    assert step.status == StepStatus.FAILED and "expired after 48 hours" in step.error
    assert telegram[-1][0] == "failed"
    assert await _processed(db, job_id) == []
    assert queued == []


async def test_all_requests_failed_is_a_failure(db, storage, fake_batch, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES)
    await run_pipeline(_ctx(storage), str(job.id), "full")
    job = await _reload(db, job.id)
    fake_batch.status = BatchStatus("JOB_STATE_SUCCEEDED", results={key: "400: bad request" for key in job.ai_batch["keys"]})

    assert await poll_image_batch(_ctx(storage), str(job.id)) == "failed"

    job = await _reload(db, job.id)
    assert job.status == JobStatus.FAILED
    assert "All 2 image enhancements failed" in job.error_message
    assert await _processed(db, job.id) == []


async def test_submit_error_fails_the_step(db, storage, fake_batch, telegram, queued):
    fake_batch.submit_error = ExternalAPIError("Gemini API 400: model does not support batch", provider="gemini")
    job = await _job(db, storage, JobTarget.IMAGES)

    assert await run_pipeline(_ctx(storage), str(job.id), "full") == "failed"

    job = await _reload(db, job.id)
    assert job.status == JobStatus.FAILED
    assert "does not support batch" in job.error_message
    assert (await get_step(db, job.id, StepName.PROCESS_IMAGES)).status == StepStatus.FAILED


async def test_cancel_cancels_remote_batch(db, storage, fake_batch, telegram, queued):
    job = await _job(db, storage, JobTarget.IMAGES)
    await run_pipeline(_ctx(storage), str(job.id), "full")
    job = await _reload(db, job.id)

    await actions.cancel_job(db, job)

    assert fake_batch.cancelled == "batches/test-1"
    assert (await _reload(db, job.id)).status == JobStatus.CANCELLED
    assert await poll_image_batch(_ctx(storage), str(job.id)) == "skipped"


async def test_mock_mode_runs_whole_batch_path(db, storage, telegram, queued):
    """MOCK_EXTERNAL_APIS uses the on-disk mock batch client end to end."""

    job = await _job(db, storage, JobTarget.VIDEO)
    job_id = job.id
    assert await run_pipeline(_ctx(storage), str(job_id), "full") == "waiting_for_ai_batch"
    assert (await _reload(db, job_id)).ai_batch["mock"] is True

    assert await poll_image_batches(_ctx(storage)) == {str(job_id): "succeeded"}
    assert {m.provider for m in await _processed(db, job_id)} == {"mock"}

    assert await run_pipeline(_ctx(storage), str(job_id), "resume") == "ready"
    assert (await _reload(db, job_id)).status == JobStatus.READY_FOR_REVIEW


async def test_regenerate_stays_immediate(db, storage, fake_batch, telegram, queued, captured_events):
    job = await _job(db, storage, JobTarget.IMAGES)
    original = (await db.execute(select(MediaFile).where(MediaFile.job_id == job.id, MediaFile.type == MediaType.ORIGINAL_IMAGE))).scalars().first()

    await ai_worker.regenerate_image(_ctx(storage), str(original.id))

    assert fake_batch.submitted == []
    assert len(await _processed(db, job.id)) == 1
    assert any(e["type"] == "media.updated" for e in captured_events)


class _StubBatches:
    def __init__(self, job=None):
        self.created: dict | None = None
        self.job = job

    async def create(self, *, model, src, config):
        self.created = {"model": model, "src": src, "config": config}
        return types.BatchJob(name="batches/abc", state=types.JobState.JOB_STATE_PENDING)

    async def get(self, *, name):
        return self.job


def _gemini_client(batches) -> GeminiBatchClient:
    client = GeminiBatchClient(api_key="test-key", timeout_seconds=5)
    client._client = SimpleNamespace(aio=SimpleNamespace(batches=batches))
    return client


async def test_gemini_client_submits_inline_requests_with_keys():
    stub = _StubBatches()
    client = _gemini_client(stub)
    name = await client.submit([BatchRequest("k1", ImageInput(b"jpegbytes"), "edit it")], model="gemini-3.1-flash-image", display_name="JOB-1-images")

    assert name == "batches/abc"
    request = stub.created["src"][0]
    assert stub.created["model"] == "gemini-3.1-flash-image"
    assert request.metadata == {"key": "k1"}
    assert request.contents[0].parts[0].inline_data.data == b"jpegbytes"
    assert request.contents[0].parts[1].text == "edit it"
    assert request.config.response_modalities == ["TEXT", "IMAGE"]


async def test_gemini_client_reads_inlined_responses():
    image_part = types.Part.from_bytes(data=b"PNGDATA", mime_type="image/png")
    job = types.BatchJob(
        name="batches/abc",
        state=types.JobState.JOB_STATE_SUCCEEDED,
        dest=types.BatchJobDestination(
            inlined_responses=[
                types.InlinedResponse(
                    response=types.GenerateContentResponse(
                        candidates=[types.Candidate(content=types.Content(parts=[types.Part.from_text(text="done"), image_part]))],
                        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=11, candidates_token_count=22),
                    ),
                    metadata={"key": "a"},
                ),
                types.InlinedResponse(error=types.JobError(code=400, message="bad image"), metadata={"key": "b"}),
            ]
        ),
    )
    status = await _gemini_client(_StubBatches(job)).get("batches/abc", model="gemini-3.1-flash-image", keys=["a", "b"])

    assert status.succeeded
    assert status.results["a"].data == b"PNGDATA" and status.results["a"].input_tokens == 11
    assert status.results["b"] == "400: bad image"


async def test_gemini_client_reports_failed_state():
    job = types.BatchJob(name="batches/abc", state=types.JobState.JOB_STATE_FAILED, error=types.JobError(code=500, message="internal"))
    status = await _gemini_client(_StubBatches(job)).get("batches/abc", model="m", keys=[])
    assert status.failed and status.error == "500: internal"


def test_jsonl_line_round_trips_through_result_parser():
    line = batch_module._jsonl([BatchRequest("k", ImageInput(b"abc"), "prompt")]).decode().strip()
    assert '"key": "k"' in line and '"responseModalities"' in line
    result = batch_module._image_from_dict(
        {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": "UE5H"}}]}}], "usageMetadata": {"promptTokenCount": 5}},
        "m",
    )
    assert result.data == b"PNG" and result.input_tokens == 5
    assert batch_module._image_from_dict({"candidates": [{"finishReason": "SAFETY"}]}, "m") == "Gemini returned no image data (finish_reason=SAFETY)"
