import io

import pytest
from PIL import Image, ImageChops

from app.config import get_settings
from app.models.enums import JobSource, MediaType
from app.services.image.branding import Branding, apply_branding
from app.services.image.image_processor import ImageProcessor
from app.services.jobs.job_service import create_job
from app.services.media_service import store_media_bytes
from app.services.settings_service import RuntimeSettings

BRANDING = Branding("مكتب نسر البرية", "شتاء 2026 • جملة فقط", "01033933544 - 01220381472")


def _jpeg(size=(720, 1280), color=(120, 40, 40)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG", quality=95)
    return out.getvalue()


def _diff_box(before: bytes, after: bytes):
    a = Image.open(io.BytesIO(before)).convert("RGB")
    b = Image.open(io.BytesIO(after)).convert("RGB")
    return ImageChops.difference(a, b).point(lambda v: 255 if v > 24 else 0).getbbox()


def _text_box(data: bytes):
    gray = Image.open(io.BytesIO(data)).convert("L")
    return gray.point(lambda v: 255 if v < 40 else 0).getbbox()


@pytest.mark.parametrize("size", [(720, 1280), (1280, 720), (1000, 1000)])
def test_branding_keeps_size_and_draws_only_at_the_bottom(size):
    source = _jpeg(size)
    result = apply_branding(source, BRANDING)

    with Image.open(io.BytesIO(result)) as img:
        assert img.size == size
        assert img.format == "JPEG"
    width, height = size
    changed = _diff_box(source, result)
    assert changed is not None and changed[1] > height * 0.5
    text = _text_box(result)
    assert text is not None
    assert text[3] <= height * 0.93
    assert text[0] > width * 0.05 and text[2] < width * 0.95


def test_partial_branding_renders_only_given_lines():
    source = _jpeg()
    full = _text_box(apply_branding(source, BRANDING))
    footer_only = _text_box(apply_branding(source, Branding(footer="01033933544")))
    assert footer_only is not None
    assert footer_only[1] > full[1]


def test_empty_branding_detection():
    assert Branding().is_empty
    assert Branding(title="  ").is_empty
    assert not Branding(footer="0100").is_empty


def test_runtime_branding_requires_enabled_and_text():
    assert RuntimeSettings(branding_title="X").branding is None
    assert RuntimeSettings(branding_enabled=True).branding is None
    assert RuntimeSettings(branding_enabled=True, branding_title="X").branding == Branding(title="X")


def test_ai_mode_moves_branding_from_the_overlay_to_the_prompt():
    overlay = RuntimeSettings(branding_enabled=True, branding_title="X", branding_mode="overlay")
    ai = RuntimeSettings(branding_enabled=True, branding_title="X", branding_mode="ai")
    assert overlay.branding == Branding(title="X") and overlay.prompt_branding is None
    assert ai.branding is None and ai.prompt_branding == Branding(title="X")
    assert RuntimeSettings(branding_title="X", branding_mode="ai").prompt_branding is None


@pytest.mark.parametrize("mode", ["ai", "overlay"])
async def test_overlay_is_drawn_only_in_overlay_mode(db, storage, monkeypatch, mode):
    from app.services.ai.prompt_service import seed_default_prompts
    from app.services.image import image_processor
    from app.workers.ai import step_process_images

    drawn = []
    monkeypatch.setattr(image_processor, "apply_branding", lambda data, branding: drawn.append(branding) or data)
    await seed_default_prompts(db)
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=1)
    await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
        data=_jpeg(), mime_type="image/jpeg", original_filename="a.jpg", storage=storage,
    )
    await db.commit()
    runtime = RuntimeSettings(
        image_batch_mode=False, branding_enabled=True, branding_mode=mode,
        branding_title=BRANDING.title, branding_subtitle=BRANDING.subtitle, branding_footer=BRANDING.footer,
    )

    processed = await step_process_images(db, job, runtime, storage, get_settings())

    assert len(processed) == 1
    assert drawn == ([] if mode == "ai" else [BRANDING])


async def test_image_processor_brands_processed_copy_but_not_original(db, storage):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=1)
    source = _jpeg()
    original = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
        data=source, mime_type="image/jpeg", original_filename="a.jpg", storage=storage,
    )
    await db.commit()

    processor = ImageProcessor(db, settings=get_settings(), storage=storage, provider=None, concurrency=1, max_retries=0, branding=BRANDING)
    [processed] = await processor.process_batch(job, [original], prompt="")

    assert processed.mime_type == "image/jpeg"
    assert await storage.read(original.storage_path) == source
    assert _diff_box(source, await storage.read(processed.storage_path)) is not None
