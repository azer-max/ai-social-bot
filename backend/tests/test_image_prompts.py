import asyncio
import io

from PIL import Image

from app.config import get_settings
from app.models.enums import JobSource, MediaType, PromptType
from app.services.ai import gemini_service
from app.services.ai.base import AIResult, TextAIProvider
from app.services.ai.prompt_service import create_prompt, seed_default_prompts
from app.services.jobs.job_service import create_job
from app.services.media_service import store_media_bytes
from app.services.settings_service import RuntimeSettings
from app.workers.ai import cached_image_details, format_image_details, image_prompts, spell_out, step_analyze

TEMPLATE = "Edit the photo.\n[THIS PHOTO]\n{{image_details}}\nStyle: {{analysis}}"


class ListProvider(TextAIProvider):
    """Answers like gemini-3-flash-preview did: a bare JSON array, one entry per photo."""

    name = "gemini"
    is_mock = False

    def __init__(self, entries):
        self.entries = entries

    async def generate_json(self, prompt, *, images=None, model=None, temperature=0.7):
        data = {**self.entries[0], "items": self.entries}
        return AIResult(provider="gemini", model="stub", text="", data=data, input_tokens=1, output_tokens=1)

    async def health_check(self):
        return {"ok": True}


def _jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 96), (90, 60, 40)).save(out, format="JPEG")
    return out.getvalue()


async def _originals(db, storage, count):
    await seed_default_prompts(db)
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=count)
    items = [
        await store_media_bytes(
            db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
            data=_jpeg(), mime_type="image/jpeg", original_filename=f"{i}.jpg", position=i, storage=storage,
        )
        for i in range(count)
    ]
    await db.commit()
    return job, items


def test_format_image_details():
    text = format_image_details({"subject": "model", "scene": "man standing", "keep": "rust sweatshirt", "remove": "CRAVT logo top-left"})
    assert "a model wearing the clothes" in text
    assert "Keep exactly as in the photo: rust sweatshirt" in text
    assert "Remove completely: CRAVT logo top-left" in text
    assert "Remove" not in format_image_details({"subject": "clothing", "remove": "nothing"})
    assert format_image_details({}) == ""


async def test_each_photo_gets_its_own_prompt(db, storage, monkeypatch):
    job, originals = await _originals(db, storage, 2)
    entries = [
        {"index": 1, "subject": "model", "scene": "man standing", "keep": "rust sweatshirt", "remove": "CRAVT logo top-left"},
        {"index": 2, "subject": "clothing", "scene": "jeans on floor", "keep": "five pairs of jeans", "remove": "feet"},
    ]
    monkeypatch.setattr(gemini_service, "get_text_provider", lambda settings, model=None: ListProvider(entries))

    shared, prompts = await image_prompts(db, job, originals, TEMPLATE, "gemini", RuntimeSettings(gemini_fallback_models=""), storage, get_settings())

    assert "[THIS PHOTO]\n\nStyle" in shared
    assert "rust sweatshirt" in prompts[originals[0].id] and "CRAVT" in prompts[originals[0].id]
    assert "five pairs of jeans" in prompts[originals[1].id] and "CRAVT" not in prompts[originals[1].id]


async def test_providers_that_ignore_prompts_skip_the_details_call(db, storage, monkeypatch):
    job, originals = await _originals(db, storage, 1)

    def fail(*args, **kwargs):
        raise AssertionError("text model must not be called")

    monkeypatch.setattr(gemini_service, "get_text_provider", fail)
    for name in ("local", "fal"):
        _, prompts = await image_prompts(db, job, originals, TEMPLATE, name, RuntimeSettings(), storage, get_settings())
        assert prompts is None
    _, prompts = await image_prompts(db, job, originals, "No placeholder here", "gemini", RuntimeSettings(), storage, get_settings())
    assert prompts is None


BRANDED = 'Title "{{branding_title}}" / sub "{{branding_subtitle}}" / phones "{{branding_footer}}"\n{{branding_spelling}}'
BRAND_SETTINGS = {
    "branding_enabled": True,
    "branding_title": "مكتب نسر البرية",
    "branding_subtitle": "شتاء 2026 • جملة فقط",
    "branding_footer": "01033933544 - 01220381472",
}


def test_spell_out_separates_letters_and_words():
    assert spell_out("نسر البرية") == "ن س ر / ا ل ب ر ي ة"


async def test_ai_mode_puts_the_exact_branding_text_into_the_prompt(db, storage):
    job, originals = await _originals(db, storage, 1)

    shared, _ = await image_prompts(db, job, originals, BRANDED, "gemini", RuntimeSettings(**BRAND_SETTINGS, branding_mode="ai"), storage, get_settings())

    assert 'Title "مكتب نسر البرية"' in shared
    assert 'sub "شتاء 2026 • جملة فقط"' in shared
    assert 'phones "01033933544 - 01220381472"' in shared
    assert '"مكتب نسر البرية" = م ك ت ب / ن س ر / ا ل ب ر ي ة' in shared
    assert "{{" not in shared


async def test_overlay_mode_leaves_the_branding_variables_empty(db, storage):
    job, originals = await _originals(db, storage, 1)

    shared, _ = await image_prompts(db, job, originals, BRANDED, "gemini", RuntimeSettings(**BRAND_SETTINGS, branding_mode="overlay"), storage, get_settings())

    assert shared == 'Title "" / sub "" / phones ""\n'


async def test_cached_details_skip_the_text_call(db, storage, monkeypatch):
    job, originals = await _originals(db, storage, 2)

    def fail(*args, **kwargs):
        raise AssertionError("text model must not be called")

    monkeypatch.setattr(gemini_service, "get_text_provider", fail)
    cached = {originals[0].id: {"subject": "model", "keep": "red coat"}, originals[1].id: {"subject": "clothing", "keep": "jeans"}}

    _, prompts = await image_prompts(db, job, originals, TEMPLATE, "gemini", RuntimeSettings(gemini_fallback_models=""), storage, get_settings(), cached)

    assert "red coat" in prompts[originals[0].id] and "jeans" in prompts[originals[1].id]


async def test_analysis_prefetches_per_photo_details_in_parallel(db, storage, monkeypatch):
    job, originals = await _originals(db, storage, 2)
    await create_prompt(db, name="per-image", prompt_type=PromptType.IMAGE_ENHANCEMENT, prompt=TEMPLATE, activate=True)
    await db.commit()
    entries = [
        {"index": 1, "subject": "model", "keep": "rust sweatshirt", "remove": "nothing"},
        {"index": 2, "subject": "clothing", "keep": "five pairs of jeans", "remove": "feet"},
    ]
    calls = []

    class SlowAnalysis(ListProvider):
        # SQLite has one write lock; let the details call finish its writes before the analysis call starts its own.
        async def generate_json(self, prompt, **kwargs):
            calls.append("details" if "editing instructions" in prompt else "analysis")
            if calls[-1] == "analysis":
                await asyncio.sleep(0.3)
            return await super().generate_json(prompt, **kwargs)

    monkeypatch.setattr(gemini_service, "get_text_provider", lambda settings, model=None: SlowAnalysis(entries))
    runtime = RuntimeSettings(gemini_fallback_models="")

    await step_analyze(db, job, runtime, storage, get_settings())
    assert sorted(calls) == ["analysis", "details"]
    cached = await cached_image_details(db, job)

    assert cached[originals[0].id]["keep"] == "rust sweatshirt"
    assert cached[originals[1].id]["remove"] == "feet"

    def fail(*args, **kwargs):
        raise AssertionError("details were prefetched; no second call expected")

    monkeypatch.setattr(gemini_service, "get_text_provider", fail)
    _, prompts = await image_prompts(db, job, originals, TEMPLATE, "gemini", runtime, storage, get_settings(), cached)
    assert "five pairs of jeans" in prompts[originals[1].id]
