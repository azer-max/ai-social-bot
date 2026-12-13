import asyncio
import io

from PIL import Image

from app.config import get_settings
from app.core.errors import ExternalAPIError
from app.models.enums import JobSource, MediaType
from app.services.ai.base import ImageInput, ImageResult
from app.services.image.image_processor import ImageProcessor
from app.services.image.providers.base import ImageAIProvider
from app.services.jobs.job_service import create_job
from app.services.media_service import store_media_bytes


def _jpeg(color) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (256, 384), color).save(out, format="JPEG")
    return out.getvalue()


class SlowProvider(ImageAIProvider):
    """Records how many edits run at once; fails every prompt containing 'fail'."""

    name = "gemini"

    def __init__(self) -> None:
        self.in_flight = 0
        self.peak = 0

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            await asyncio.sleep(0.05)
            if "fail" in prompt:
                raise ExternalAPIError("blocked", provider=self.name)
            return ImageResult("gemini", "stub", _jpeg((10, 200, 10)), "image/jpeg")
        finally:
            self.in_flight -= 1


async def test_edits_run_concurrently_up_to_the_limit_and_failures_fall_back(db, storage):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=6)
    originals = [
        await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
            data=_jpeg((200, 10, 10)), mime_type="image/jpeg", original_filename=f"{i}.jpg", position=i, storage=storage,
        )
        for i in range(6)
    ]
    await db.commit()
    provider = SlowProvider()
    processor = ImageProcessor(db, settings=get_settings(), storage=storage, provider=provider, concurrency=3, max_retries=0)

    prompts = {originals[2].id: "please fail"}
    results = await processor.process_batch(job, originals, prompt="edit", prompts=prompts)

    assert provider.peak == 3
    assert [item.position for item in results] == list(range(6))
    assert results[2].provider == "original-fallback"
    assert {item.provider for i, item in enumerate(results) if i != 2} == {"gemini"}
