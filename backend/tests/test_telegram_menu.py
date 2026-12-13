"""Arabic Telegram menu: what the bot asks after photos arrive and what each button does."""

import re
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.core.errors import AppError
from app.models.enums import ImageMode, JobSource, JobStatus, JobTarget, PublishKind
from app.services import queue as queue_module
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job
from app.services.settings_service import RuntimeSettings, get_runtime_settings, update_runtime_settings
from app.services.telegram import keyboards
from app.services.telegram.bot import COMMANDS, HELP_TEXT, TelegramBotService
from app.services.telegram.ingestion import IncomingImage
from app.services.telegram.texts import error_ar

LATIN = re.compile(r"[A-Za-z]")


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(message_id=500 + len(self.sent), chat_id=kwargs["chat_id"])


class FakeQuery:
    def __init__(self) -> None:
        self.message = SimpleNamespace(chat_id=77)
        self.edits: list[tuple[str, object]] = []

    async def edit_message_text(self, text, parse_mode=None, reply_markup=None):
        self.edits.append((text, reply_markup))


def _bot() -> TelegramBotService:
    service = object.__new__(TelegramBotService)
    service.settings = get_settings()
    service.application = SimpleNamespace(bot=FakeBot())
    return service


def _callbacks(markup) -> list[str]:
    return [button.callback_data.split(":")[0] for row in markup.inline_keyboard for button in row if button.callback_data]


def _labels(markup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]


@pytest.fixture
def queued(monkeypatch):
    calls: list[tuple] = []

    async def fake_pipeline(job_id, mode="full"):
        calls.append(("pipeline", job_id, mode))

    async def fake_publish(job_id, platforms, overrides=None, kind="video"):
        calls.append(("publish", job_id, platforms, kind))

    monkeypatch.setattr(actions, "enqueue_pipeline", fake_pipeline)
    monkeypatch.setattr(actions, "enqueue_publish", fake_publish)
    monkeypatch.setattr(queue_module, "enqueue_pipeline", fake_pipeline)
    return calls


async def _job(db):
    job = await create_job(db, source=JobSource.TELEGRAM, language="English", image_count=3, telegram_chat_id=77)
    await db.commit()
    return job


def test_every_button_label_is_arabic():
    job_id = "00000000-0000-0000-0000-000000000000"
    markups = [
        keyboards.main_menu_keyboard(job_id),
        keyboards.speed_keyboard(job_id, "aimg"),
        keyboards.publish_menu_keyboard(job_id),
        keyboards.platform_keyboard(job_id, "ph"),
        keyboards.no_video_keyboard(job_id),
        keyboards.received_keyboard(job_id, choose=False),
        keyboards.images_ready_keyboard(job_id, "http://localhost:3000"),
        keyboards.ready_keyboard(job_id, "http://localhost:3000"),
        keyboards.mode_keyboard("ask"),
        keyboards.confirm_publish_keyboard(job_id),
        keyboards.failed_keyboard(job_id, "http://localhost:3000"),
    ]
    for markup in markups:
        for label in _labels(markup):
            assert not LATIN.search(label), f"button label is not Arabic: {label}"
        for row in markup.inline_keyboard:
            for button in row:
                assert len(button.callback_data.encode()) <= 64


def test_main_menu_offers_the_four_choices_and_cancel():
    markup = keyboards.main_menu_keyboard("j")
    assert _labels(markup) == [
        "🎬 فيديو فقط",
        "🎨 تعديل الصور بالذكاء الاصطناعي",
        "📤 نشر",
        "✨ الكل: تعديل + فيديو + نشر",
        "❌ إلغاء",
    ]
    assert _callbacks(markup) == ["vonly", "aimg", "pubmenu", "full", "cancel"]
    assert _labels(keyboards.speed_keyboard("j", "full")) == ["⚡ سريع (١–٢ دقيقة)", "💰 اقتصادي (أرخص ٥٠٪ – أبطأ)", "↩️ رجوع"]
    assert _callbacks(keyboards.speed_keyboard("j", "full", batch_available=False)) == ["fullf", "menu"]


def test_commands_and_help_are_arabic_with_latin_command_names():
    names = [name for name, _ in COMMANDS]
    assert {"images", "video", "all", "mode", "publish", "menu"} <= set(names)
    assert all(re.fullmatch(r"[a-z]+", name) for name in names)
    for _, description in COMMANDS:
        assert not LATIN.search(description), description
    assert "أرسل صورة" in HELP_TEXT


def test_ask_is_the_default_mode():
    assert RuntimeSettings().telegram_default_target == "ask"
    assert get_settings().telegram_default_target == "ask"


def test_errors_are_translated():
    assert "قيد التنفيذ" in error_ar("Job #3 is already PROCESSING_IMAGES")
    assert error_ar("Job has no rendered video yet") == "لا يوجد فيديو لهذا الطلب بعد."


async def test_new_photos_get_the_menu_and_nothing_starts(db, queued):
    bot = _bot()
    items = [IncomingImage(message_id=i, chat_id=77, user_id=5, file_id=f"f{i}", message_type="photo") for i in (1, 2)]

    await bot._on_batch("77:5", items)

    message = bot.application.bot.sent[0]
    assert "ماذا تريد أن أفعل" in message["text"]
    assert _callbacks(message["reply_markup"]) == ["vonly", "aimg", "pubmenu", "full", "cancel"]
    assert queued == []
    job_id = message["reply_markup"].inline_keyboard[0][0].callback_data.split(":")[1]
    db.expire_all()
    from uuid import UUID

    assert (await get_job(db, UUID(job_id))).status == JobStatus.RECEIVED


async def test_automatic_mode_still_starts_immediately(db, queued):
    await update_runtime_settings(db, {"telegram_default_target": "video"})
    await db.commit()
    bot = _bot()

    await bot._on_batch("77:5", [IncomingImage(message_id=9, chat_id=77, user_id=5, file_id="f9", message_type="photo")])

    assert queued and queued[0][0] == "pipeline"
    assert "بدأ التنفيذ" in bot.application.bot.sent[0]["text"]


async def test_video_only_button_skips_ai(db, queued):
    job = await _job(db)
    query = FakeQuery()

    notice = await _bot()._handle_callback(db, query, "vonly", job)

    assert notice == "تم البدء"
    assert job.image_mode == ImageMode.ORIGINAL and job.target == JobTarget.VIDEO
    assert queued[-1][0] == "pipeline"
    assert "بدون تعديل بالذكاء الاصطناعي" in query.edits[-1][0]


async def test_ai_edit_asks_for_speed_then_runs_batch(db, queued):
    await update_runtime_settings(db, {"image_provider": "gemini"})
    job = await _job(db)
    bot = _bot()
    query = FakeQuery()

    await bot._handle_callback(db, query, "aimg", job)
    assert "اختر سرعة" in query.edits[-1][0]
    assert _callbacks(query.edits[-1][1]) == ["aimgf", "aimgb", "menu"]
    assert queued == []

    await bot._handle_callback(db, query, "aimgb", job)
    assert job.image_mode == ImageMode.BATCH and job.target == JobTarget.IMAGES
    assert "أرخص ٥٠٪" in query.edits[-1][0]
    assert queued[-1][0] == "pipeline"


async def test_full_pipeline_fast_publishes_to_default_platforms(db, queued):
    job = await _job(db)
    query = FakeQuery()

    await _bot()._handle_callback(db, query, "fullf", job)

    assert job.image_mode == ImageMode.FAST and job.target == JobTarget.PUBLISH
    assert "تيك توك" in query.edits[-1][0] and "فيسبوك" in query.edits[-1][0]


async def test_publish_menu_photos_then_platform(db, queued):
    job = await _job(db)
    bot = _bot()
    query = FakeQuery()

    await bot._handle_callback(db, query, "pubmenu", job)
    assert _callbacks(query.edits[-1][1]) == ["pubph", "pubvid", "menu"]
    await bot._handle_callback(db, query, "pubph", job)
    assert _callbacks(query.edits[-1][1]) == ["phtt", "phfb", "phall", "pubmenu"]
    await bot._handle_callback(db, query, "phfb", job)

    assert queued[-1][2:] == (["facebook"], PublishKind.PHOTOS)
    assert job.status == JobStatus.PUBLISHING
    assert "جارٍ نشر الصور على فيسبوك" in query.edits[-1][0]


async def test_publish_video_without_video_offers_to_make_one(db, queued):
    job = await _job(db)
    query = FakeQuery()

    await _bot()._handle_callback(db, query, "pubvid", job)

    assert "لا يوجد فيديو" in query.edits[-1][0]
    assert _callbacks(query.edits[-1][1]) == ["vonly", "full", "pubmenu"]
    assert queued == []


async def test_cancel_button(db, queued):
    job = await _job(db)
    query = FakeQuery()

    await _bot()._handle_callback(db, query, "cancel", job)

    assert job.status == JobStatus.CANCELLED
    assert "تم إلغاء" in query.edits[-1][0]


async def test_busy_job_raises_for_arabic_alert(db, queued):
    job = await _job(db)
    job.status = JobStatus.RENDERING_VIDEO
    await db.commit()

    with pytest.raises(AppError) as info:
        await _bot()._handle_callback(db, FakeQuery(), "vonly", job)
    assert "قيد التنفيذ" in error_ar(info.value.message)


async def test_mode_ask_can_be_selected(db):
    runtime = await update_runtime_settings(db, {"telegram_default_target": "ask"})
    assert runtime.telegram_default_target == "ask"
    assert (await get_runtime_settings(db)).telegram_default_target == "ask"
    assert _callbacks(keyboards.mode_keyboard("ask")) == ["mode", "mode", "mode", "mode"]
