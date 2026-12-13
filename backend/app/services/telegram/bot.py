"""Telegram bot: image ingestion with album batching, an Arabic options menu, commands and inline buttons."""

import html
import logging
import uuid
from datetime import timezone

from sqlalchemy import select
from telegram import BotCommand, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config import Settings
from app.core.errors import AppError
from app.database import SessionLocal
from app.models.enums import ACTIVE_JOB_STATUSES, ImageMode, JobStatus, JobTarget, LogLevel, Platform, StepName
from app.models.job import Job
from app.models.telegram import TelegramMessage
from app.services.jobs import actions
from app.services.jobs.job_service import get_job, get_job_by_number
from app.services.logging import log_event
from app.services.publishing.publish_service import current_caption, current_video
from app.services.settings_service import RuntimeSettings, get_runtime_settings, update_runtime_settings
from app.services.status_service import system_status
from app.services.storage import get_storage
from app.services.telegram.album_collector import AlbumCollector
from app.services.telegram.ingestion import (
    IncomingImage,
    batch_key,
    create_job_from_batch,
    queue_job,
)
from app.services.telegram.keyboards import (
    confirm_publish_keyboard,
    images_ready_keyboard,
    main_menu_keyboard,
    mode_keyboard,
    no_video_keyboard,
    platform_keyboard,
    publish_menu_keyboard,
    ready_keyboard,
    received_keyboard,
    speed_keyboard,
)
from app.services.telegram.notifier import TelegramNotifier
from app.services.telegram.texts import (
    ACCOUNT_STATUS_AR,
    BATCH_NOTE,
    ENHANCEMENT_OFF_NOTE,
    FAST_NOTE,
    MODE_AR,
    TARGET_AR,
    error_ar,
    images_count,
    job_title,
    menu_text,
    music_line,
    no_music_text,
    platforms_ar,
    status_ar,
)
from app.workers.ai import processed_for

logger = logging.getLogger(__name__)
SERVICE = "TelegramBot"

COMMANDS = [
    ("start", "رسالة الترحيب ومعرّف المحادثة"),
    ("menu", "قائمة الخيارات لآخر طلب [رقم]"),
    ("images", "تعديل صور طلب بالذكاء الاصطناعي [رقم]"),
    ("video", "إنشاء فيديو لطلب [رقم]"),
    ("publish", "نشر فيديو طلب [رقم] مع التأكيد"),
    ("all", "تعديل ← فيديو ← نشر دفعة واحدة [رقم]"),
    ("mode", "ماذا يحدث عند إرسال صور جديدة"),
    ("status", "حالة النظام والحسابات"),
    ("jobs", "آخر طلباتك"),
    ("latest", "آخر طلب مع الأزرار"),
    ("retry", "إعادة محاولة طلب فاشل [رقم]"),
    ("cancel", "إلغاء طلب [رقم]"),
    ("photo", "طريقة إرسال الصور"),
    ("help", "عرض كل الأوامر"),
]

HELP_TEXT = (
    "<b>بوت AI Social Studio</b>\n\n"
    "أرسل صورة واحدة أو ألبوماً أو عدة ألبومات — كل الصور المرسلة معاً تصبح <b>طلباً واحداً</b>.\n"
    "بعد الاستلام أعرض عليك قائمة: 🎬 فيديو فقط، 🎨 تعديل الصور بالذكاء الاصطناعي، 📤 نشر، ✨ الكل (غيّر ذلك بالأمر /mode).\n\n"
    + "\n".join(f"/{name} – {description}" for name, description in COMMANDS if name != "start")
    + "\n\nبدون رقم، تعمل الأوامر على آخر طلب لك."
)

MODE_ALIASES = {
    "ask": "ask",
    "menu": "ask",
    "images": JobTarget.IMAGES.value,
    "image": JobTarget.IMAGES.value,
    "video": JobTarget.VIDEO.value,
    "all": JobTarget.PUBLISH.value,
    "publish": JobTarget.PUBLISH.value,
}
TARGET_ACTIONS = {"images": JobTarget.IMAGES, "video": JobTarget.VIDEO, "all": JobTarget.PUBLISH}
SPEEDS = {"f": ImageMode.FAST, "b": ImageMode.BATCH}
PLATFORM_CHOICES = {"tt": [Platform.TIKTOK.value], "fb": [Platform.FACEBOOK.value], "all": [Platform.TIKTOK.value, Platform.FACEBOOK.value]}
PHOTO_ACTIONS = {f"ph{key}": value for key, value in PLATFORM_CHOICES.items()}
VIDEO_ACTIONS = {f"vid{key}": value for key, value in PLATFORM_CHOICES.items()}

STATUS_ICON = {
    JobStatus.WAITING_FOR_AI_BATCH: "🕐",
    JobStatus.IMAGES_READY: "🖼",
    JobStatus.READY_FOR_REVIEW: "🟢",
    JobStatus.PUBLISHED: "🚀",
    JobStatus.PARTIALLY_PUBLISHED: "⚠️",
    JobStatus.FAILED: "❌",
    JobStatus.CANCELLED: "⛔",
}


def _running_keyboard(job_id: str) -> InlineKeyboardMarkup:
    return received_keyboard(job_id, choose=False)


class TelegramBotService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.collector: AlbumCollector[IncomingImage] = AlbumCollector(
            self._on_batch, window=settings.album_window_seconds
        )
        self.application: Application = self._build()

    def _build(self) -> Application:
        builder = ApplicationBuilder().token(self.settings.telegram_bot_token)
        if self.settings.telegram_mode == "webhook":
            builder = builder.updater(None)
        application = builder.build()
        application.add_handler(CommandHandler(["start"], self.cmd_start))
        application.add_handler(CommandHandler(["help"], self.cmd_help))
        application.add_handler(CommandHandler(["photo"], self.cmd_photo))
        application.add_handler(CommandHandler(["status"], self.cmd_status))
        application.add_handler(CommandHandler(["jobs"], self.cmd_jobs))
        application.add_handler(CommandHandler(["latest"], self.cmd_latest))
        application.add_handler(CommandHandler(["menu"], self.cmd_menu))
        application.add_handler(CommandHandler(["retry"], self.cmd_retry))
        application.add_handler(CommandHandler(["publish"], self.cmd_publish))
        application.add_handler(CommandHandler(["cancel"], self.cmd_cancel))
        application.add_handler(CommandHandler(["images"], self.cmd_images))
        application.add_handler(CommandHandler(["video"], self.cmd_video))
        application.add_handler(CommandHandler(["all"], self.cmd_all))
        application.add_handler(CommandHandler(["mode"], self.cmd_mode))
        application.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, self.on_image))
        application.add_handler(CallbackQueryHandler(self.on_callback))
        application.add_error_handler(self.on_error)
        return application

    # lifecycle -------------------------------------------------------------

    async def start(self) -> None:
        await self.application.initialize()
        await self.application.start()
        if self.settings.telegram_mode == "webhook":
            if not self.settings.telegram_webhook_url:
                raise AppError("TELEGRAM_MODE=webhook requires TELEGRAM_WEBHOOK_URL")
            await self.application.bot.set_webhook(
                url=self.settings.telegram_webhook_url,
                secret_token=self.settings.telegram_webhook_secret or None,
                allowed_updates=Update.ALL_TYPES,
                drop_pending_updates=False,
            )
            mode = f"webhook {self.settings.telegram_webhook_url}"
        else:
            await self.application.bot.delete_webhook(drop_pending_updates=False)
            await self.application.updater.start_polling(allowed_updates=Update.ALL_TYPES)
            mode = "polling"
        try:
            await self.application.bot.set_my_commands([BotCommand(name, description) for name, description in COMMANDS])
            logger.info("Telegram command menu registered (%s commands)", len(COMMANDS))
        except TelegramError as exc:
            logger.warning("Could not register the Telegram command menu: %s", exc)
        me = await self.application.bot.get_me()
        await log_event(service=SERVICE, event="telegram.started", message=f"Telegram bot @{me.username} started ({mode})", level=LogLevel.SUCCESS)

    async def stop(self) -> None:
        await self.collector.flush_all()
        if self.application.updater and self.application.updater.running:
            await self.application.updater.stop()
        if self.application.running:
            await self.application.stop()
        await self.application.shutdown()

    async def process_webhook(self, data: dict) -> None:
        update = Update.de_json(data, self.application.bot)
        await self.application.process_update(update)

    # helpers ---------------------------------------------------------------

    def _allowed(self, update: Update) -> bool:
        allowed = self.settings.allowed_telegram_users
        user = update.effective_user
        return not allowed or (user is not None and user.id in allowed)

    async def _reject(self, update: Update) -> None:
        if update.effective_message:
            await update.effective_message.reply_text(
                f"⛔ غير مسموح لك باستخدام هذا البوت. رقم المستخدم الخاص بك: {update.effective_user.id if update.effective_user else '?'}"
            )

    async def _resolve_job(self, session, update: Update, args: list[str], statuses: set[str] | None = None) -> Job | None:
        if args and args[0].lstrip("#").isdigit():
            return await get_job_by_number(session, int(args[0].lstrip("#")))
        query = select(Job).where(Job.telegram_chat_id == update.effective_chat.id).order_by(Job.created_at.desc()).limit(1)
        if statuses:
            query = select(Job).where(Job.telegram_chat_id == update.effective_chat.id, Job.status.in_(statuses)).order_by(Job.created_at.desc()).limit(1)
        return (await session.execute(query)).scalar_one_or_none()

    @staticmethod
    def _job_line(job: Job) -> str:
        icon = STATUS_ICON.get(job.status, "⏳")
        created = job.created_at.astimezone(timezone.utc).strftime("%m-%d %H:%M")
        return f"{icon} <b>#{job.number}</b> · {images_count(job.image_count)} · {status_ar(job.status)} · {created} UTC"

    def _job_detail(self, job: Job) -> str:
        bar_len = 20
        filled = round(job.progress / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        text = (
            f"{job_title(job.number)} ({job.code})\n"
            f"الحالة: <b>{status_ar(job.status)}</b>\n"
            f"الصور: {job.image_count}\n"
            f"{bar} {job.progress}%\n"
        )
        if job.error_message:
            text += f"\n❗ السبب: {html.escape(job.error_message[:400])}"
        return text

    def _job_keyboard(self, job: Job):
        job_id = str(job.id)
        if job.status in (JobStatus.READY_FOR_REVIEW, JobStatus.PARTIALLY_PUBLISHED, JobStatus.PUBLISHED):
            return ready_keyboard(job_id, self.settings.dashboard_public_url)
        if job.status == JobStatus.IMAGES_READY:
            return images_ready_keyboard(job_id, self.settings.dashboard_public_url)
        return received_keyboard(job_id, choose=job.status not in ACTIVE_JOB_STATUSES)

    @staticmethod
    def _speed_note(runtime: RuntimeSettings, image_mode: ImageMode) -> str:
        if not runtime.image_enhancement_enabled:
            return ENHANCEMENT_OFF_NOTE
        return BATCH_NOTE if runtime.job_uses_image_batch(image_mode) else FAST_NOTE

    @staticmethod
    def _started_text(job: Job, target: JobTarget, platforms: list[str] | None = None) -> str:
        if job.status == JobStatus.PUBLISHING:
            return f"📤 {job_title(job.number)}: جارٍ نشر الفيديو على {platforms_ar(platforms or [])}…"
        return f"⏳ {job_title(job.number)}: بدأ التنفيذ — {TARGET_AR[target]}"

    @staticmethod
    async def _edit(query, text: str, keyboard: InlineKeyboardMarkup | None = None) -> None:
        if not query.message:
            return
        try:
            await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise

    # ingestion -------------------------------------------------------------

    async def on_image(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.effective_message
        if message is None:
            return
        if not self._allowed(update):
            await self._reject(update)
            return
        if message.photo:
            photo = message.photo[-1]
            item = IncomingImage(
                message_id=message.message_id,
                chat_id=message.chat_id,
                user_id=update.effective_user.id if update.effective_user else None,
                username=update.effective_user.username if update.effective_user else None,
                file_id=photo.file_id,
                file_unique_id=photo.file_unique_id,
                message_type="photo",
                media_group_id=message.media_group_id,
                mime_type="image/jpeg",
                caption=message.caption,
                received_at=message.date,
            )
        else:
            document = message.document
            item = IncomingImage(
                message_id=message.message_id,
                chat_id=message.chat_id,
                user_id=update.effective_user.id if update.effective_user else None,
                username=update.effective_user.username if update.effective_user else None,
                file_id=document.file_id,
                file_unique_id=document.file_unique_id,
                file_name=document.file_name,
                message_type="document",
                media_group_id=message.media_group_id,
                mime_type=document.mime_type,
                caption=message.caption,
                received_at=message.date,
            )
        count = await self.collector.add(batch_key(item.chat_id, item.user_id), item)
        logger.info("Collected image %s for chat %s (batch size %s)", item.message_id, item.chat_id, count)

    async def _on_batch(self, key: str, items: list[IncomingImage]) -> None:
        first = items[0]
        async with SessionLocal() as session:
            runtime = await get_runtime_settings(session)
            job, dropped = await create_job_from_batch(
                session, items, language=runtime.caption_language, max_images=runtime.max_images_per_job
            )
            auto = runtime.telegram_auto_process and runtime.telegram_default_target != "ask"
            text = menu_text(job.number, job.image_count) if not auto else f"{job_title(job.number)}\n\n📸 استلمت {images_count(job.image_count)}."
            if dropped:
                text += f"\n⚠️ تم تجاهل {dropped} صورة إضافية (الحد {runtime.max_images_per_job})."
            if auto:
                job.target = runtime.telegram_default_target
                await queue_job(session, job)
                text += f"\n⏳ بدأ التنفيذ: {TARGET_AR[JobTarget(job.target)]}"
            bot = self.application.bot
            sent = await bot.send_message(
                chat_id=first.chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=received_keyboard(str(job.id), choose=not auto),
                reply_to_message_id=first.message_id,
            )
            session.add(
                TelegramMessage(
                    job_id=job.id,
                    telegram_message_id=sent.message_id,
                    telegram_chat_id=sent.chat_id,
                    direction="OUT",
                    message_type="text",
                    text=text,
                )
            )
            await session.commit()

    # commands --------------------------------------------------------------

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        await update.effective_message.reply_text(
            f"👋 أهلاً بك في <b>AI Social Studio</b>.\n\nرقم المستخدم في تيليجرام: <code>{user.id if user else '?'}</code>\n"
            f"رقم المحادثة: <code>{update.effective_chat.id}</code>\n\n{HELP_TEXT}",
            parse_mode=ParseMode.HTML,
        )

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)

    async def cmd_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(
            "📸 أرسل صورة واحدة لإنشاء طلب، أو اختر عدة صور وأرسلها معاً "
            "(الألبومات المكوّنة من ١٠ صور تُدمج تلقائياً، فحتى ٢٠ أو ٣٠ صورة تصبح طلباً واحداً).\n"
            "نصيحة: أرسلها كـ <i>ملف</i> للحفاظ على الجودة الكاملة.",
            parse_mode=ParseMode.HTML,
        )

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        async with SessionLocal() as session:
            status = await system_status(session, self.settings)
            active = (await session.execute(select(Job).where(Job.status.in_([s.value for s in actions.ACTIVE_JOB_STATUSES])))).scalars().all()

        def label(value) -> str:
            return ACCOUNT_STATUS_AR.get(str(value), str(value))

        system = status["system"]
        lines = [
            "<b>حالة النظام</b>" + ("  🧪 وضع تجريبي" if status["mock_mode"] else ""),
            f"النظام: {label(system['status'])} (قاعدة البيانات {'✅' if system['database'] else '❌'}، Redis {'✅' if system['redis'] else '❌'}، FFmpeg {'✅' if system['ffmpeg'] else '❌'})",
            f"Gemini: {label(status['gemini']['status'])}",
            f"تيك توك: {label(status['tiktok']['status'])}",
            f"فيسبوك: {label(status['facebook']['status'])}",
            f"الطلبات الجارية: {len(active)}",
        ]
        await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

    async def cmd_jobs(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        async with SessionLocal() as session:
            jobs = (
                await session.execute(
                    select(Job).where(Job.telegram_chat_id == update.effective_chat.id).order_by(Job.created_at.desc()).limit(10)
                )
            ).scalars().all()
        if not jobs:
            await update.effective_message.reply_text("لا توجد طلبات بعد. أرسل بعض الصور للبدء.")
            return
        await update.effective_message.reply_text(
            "<b>آخر الطلبات</b>\n\n" + "\n".join(self._job_line(j) for j in jobs), parse_mode=ParseMode.HTML
        )

    async def cmd_latest(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        async with SessionLocal() as session:
            job = await self._resolve_job(session, update, [])
        if job is None:
            await update.effective_message.reply_text("لا توجد طلبات بعد.")
            return
        await update.effective_message.reply_text(self._job_detail(job), parse_mode=ParseMode.HTML, reply_markup=self._job_keyboard(job))

    async def cmd_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        async with SessionLocal() as session:
            job = await self._resolve_job(session, update, context.args or [])
        if job is None:
            await update.effective_message.reply_text("لم أجد طلباً. أرسل بعض الصور أولاً.")
            return
        if job.status in ACTIVE_JOB_STATUSES:
            await update.effective_message.reply_text(self._job_detail(job), parse_mode=ParseMode.HTML, reply_markup=_running_keyboard(str(job.id)))
            return
        await update.effective_message.reply_text(
            menu_text(job.number, job.image_count), parse_mode=ParseMode.HTML, reply_markup=main_menu_keyboard(str(job.id))
        )

    async def _run_target_command(self, update: Update, args: list[str], target: JobTarget) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        async with SessionLocal() as session:
            job = await self._resolve_job(session, update, args)
            if job is None:
                await update.effective_message.reply_text("لم أجد طلباً. أرسل بعض الصور أولاً.")
                return
            runtime = await get_runtime_settings(session)
            try:
                await actions.run_target(session, job, target, runtime.default_platforms)
                await session.commit()
            except AppError as exc:
                await update.effective_message.reply_text(f"⚠️ {error_ar(exc.message)}")
                return
            text = self._started_text(job, target, runtime.default_platforms)
        await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML)

    async def cmd_images(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_target_command(update, context.args or [], JobTarget.IMAGES)

    async def cmd_video(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_target_command(update, context.args or [], JobTarget.VIDEO)

    async def cmd_all(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_target_command(update, context.args or [], JobTarget.PUBLISH)

    @staticmethod
    def _mode_text(current: str) -> str:
        return f"عند إرسال صور جديدة: <b>{MODE_AR.get(current, current)}</b>\n\nاضغط للتغيير:"

    async def cmd_mode(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        choice = MODE_ALIASES.get((context.args or [""])[0].lower())
        async with SessionLocal() as session:
            if choice:
                runtime = await update_runtime_settings(session, {"telegram_default_target": choice})
                await session.commit()
            else:
                runtime = await get_runtime_settings(session)
        current = runtime.telegram_default_target
        await update.effective_message.reply_text(self._mode_text(current), parse_mode=ParseMode.HTML, reply_markup=mode_keyboard(current))

    async def _run_action(self, update: Update, args: list[str], action: str) -> None:
        if not self._allowed(update):
            return await self._reject(update)
        statuses = {
            "retry": {JobStatus.FAILED, JobStatus.PARTIALLY_PUBLISHED, JobStatus.CANCELLED},
            "publish": {JobStatus.READY_FOR_REVIEW, JobStatus.IMAGES_READY, JobStatus.RECEIVED},
            "cancel": None,
        }[action]
        verb = {"retry": "لإعادة المحاولة", "publish": "للنشر", "cancel": "للإلغاء"}[action]
        async with SessionLocal() as session:
            job = await self._resolve_job(session, update, args, statuses)
            if job is None:
                await update.effective_message.reply_text(f"لم أجد طلباً {verb}.")
                return
            if action == "publish":
                await update.effective_message.reply_text(
                    await self._publish_question(session, job), parse_mode=ParseMode.HTML, reply_markup=confirm_publish_keyboard(str(job.id))
                )
                return
            try:
                if action == "retry":
                    await actions.retry_job(session, job)
                    result = "🔁 بدأت إعادة المحاولة"
                else:
                    await actions.cancel_job(session, job)
                    result = "⛔ تم الإلغاء"
                await session.commit()
            except AppError as exc:
                await update.effective_message.reply_text(f"⚠️ {error_ar(exc.message)}")
                return
        await update.effective_message.reply_text(f"{job_title(job.number)}: {result}", parse_mode=ParseMode.HTML)

    async def cmd_retry(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, context.args or [], "retry")

    async def cmd_publish(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, context.args or [], "publish")

    async def cmd_cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._run_action(update, context.args or [], "cancel")

    # inline buttons --------------------------------------------------------

    async def _publish_question(self, session, job: Job) -> str:
        runtime = await get_runtime_settings(session)
        text = f"نشر فيديو {job_title(job.number)} على {platforms_ar(runtime.default_platforms)}؟"
        if not await actions.step_completed(session, job, StepName.RENDER_VIDEO):
            text += "\nسيتم تعديل الصور وإنشاء الفيديو أولاً."
        return text

    async def _set_mode(self, query, value: str) -> None:
        target = MODE_ALIASES.get(value)
        if target is None:
            await query.answer("وضع غير معروف")
            return
        async with SessionLocal() as session:
            await update_runtime_settings(session, {"telegram_default_target": target})
            await session.commit()
        await self._edit(query, self._mode_text(target), mode_keyboard(target))
        await query.answer("تم الحفظ")

    async def on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None or not query.data or ":" not in query.data:
            return
        if not self._allowed(update):
            await query.answer("غير مسموح", show_alert=True)
            return
        action, raw_id = query.data.split(":", 1)
        if action == "mode":
            await self._set_mode(query, raw_id)
            return
        try:
            job_id = uuid.UUID(raw_id)
        except ValueError:
            await query.answer("طلب غير صالح")
            return
        async with SessionLocal() as session:
            try:
                job = await get_job(session, job_id)
                notice = await self._handle_callback(session, query, action, job)
                await session.commit()
            except AppError as exc:
                await query.answer(error_ar(exc.message)[:190], show_alert=True)
                return
        await query.answer(notice[:190] if notice else None)

    async def _handle_callback(self, session, query, action: str, job: Job) -> str | None:
        chat_id = query.message.chat_id if query.message else job.telegram_chat_id
        job_id = str(job.id)
        runtime = await get_runtime_settings(session)

        # options menu navigation (edits the menu message in place)
        if action == "menu":
            if job.status in ACTIVE_JOB_STATUSES:
                await self._edit(query, self._job_detail(job), _running_keyboard(job_id))
            else:
                await self._edit(query, menu_text(job.number, job.image_count), main_menu_keyboard(job_id))
            return None
        if action in ("aimg", "full"):
            question = "🎨 تعديل الصور بالذكاء الاصطناعي" if action == "aimg" else "✨ الكل: تعديل + فيديو + نشر"
            await self._edit(
                query,
                f"{job_title(job.number)} · {question}\n\nاختر سرعة تعديل الصور:",
                speed_keyboard(job_id, action, batch_available=runtime.image_provider == "gemini"),
            )
            return None
        if action == "pubmenu":
            await self._edit(
                query,
                f"{job_title(job.number)} · 📤 نشر\n\nماذا تريد أن تنشر؟\n🖼 الصور: المعدّلة إن وُجدت، وإلا الأصلية كما هي.",
                publish_menu_keyboard(job_id),
            )
            return None
        if action == "pubph":
            await self._edit(query, f"{job_title(job.number)} · 🖼 نشر الصور\n\nاختر المنصة:", platform_keyboard(job_id, "ph"))
            return None
        if action == "pubvid":
            if await current_video(session, job.id) is None:
                await self._edit(
                    query,
                    f"{job_title(job.number)}\n\n🎬 لا يوجد فيديو لهذا الطلب بعد. هل تريد أن أصنع واحداً؟",
                    no_video_keyboard(job_id),
                )
                return None
            await self._edit(query, f"{job_title(job.number)} · 🎬 نشر الفيديو\n\nاختر المنصة:", platform_keyboard(job_id, "vid"))
            return None

        # menu choices that start work
        if action == "vonly":
            await actions.run_target(session, job, JobTarget.VIDEO, image_mode=ImageMode.ORIGINAL)
            await self._edit(
                query,
                f"🎬 {job_title(job.number)}: جارٍ إنشاء الفيديو من الصور الأصلية بدون تعديل بالذكاء الاصطناعي…",
                _running_keyboard(job_id),
            )
            return "تم البدء"
        if action[:-1] in ("aimg", "full") and action[-1] in SPEEDS:
            image_mode = SPEEDS[action[-1]]
            if action.startswith("aimg"):
                await actions.run_target(session, job, JobTarget.IMAGES, image_mode=image_mode)
                text = f"🎨 {job_title(job.number)}: جارٍ تعديل الصور بالذكاء الاصطناعي ({TARGET_AR[JobTarget.IMAGES]})."
            else:
                await actions.run_target(session, job, JobTarget.PUBLISH, runtime.default_platforms, image_mode=image_mode)
                text = f"✨ {job_title(job.number)}: تعديل ← فيديو ← نشر على {platforms_ar(runtime.default_platforms)}."
            await self._edit(query, f"{text}\n{self._speed_note(runtime, image_mode)}", _running_keyboard(job_id))
            return "تم البدء"
        if action in PHOTO_ACTIONS:
            platforms = PHOTO_ACTIONS[action]
            await actions.request_photo_publish(session, job, platforms)
            await self._edit(query, f"📤 {job_title(job.number)}: جارٍ نشر الصور على {platforms_ar(platforms)}… سأخبرك بالنتيجة.")
            return "تم البدء"
        if action in VIDEO_ACTIONS:
            platforms = VIDEO_ACTIONS[action]
            await actions.request_publish(session, job, platforms)
            await self._edit(query, f"📤 {job_title(job.number)}: جارٍ نشر الفيديو على {platforms_ar(platforms)}… سأخبرك بالنتيجة.")
            return "تم البدء"

        # result keyboards and slash-command buttons
        if action in TARGET_ACTIONS or action == "process":
            default = runtime.telegram_default_target
            if action == "process" and default == "ask":
                await self._edit(query, menu_text(job.number, job.image_count), main_menu_keyboard(job_id))
                return None
            target = TARGET_ACTIONS.get(action) or JobTarget(default)
            await actions.run_target(session, job, target, runtime.default_platforms)
            await self.application.bot.send_message(
                chat_id=chat_id, text=self._started_text(job, target, runtime.default_platforms), parse_mode=ParseMode.HTML
            )
            return "تم البدء"
        if action == "sendimages":
            images = await processed_for(session, job.id)
            if not images:
                return "الصور ليست جاهزة بعد"
            latest = list({item.source_media_id: item for item in reversed(images)}.values())
            latest.sort(key=lambda item: item.position)
            notifier = TelegramNotifier(session, settings=self.settings, storage=get_storage())
            await notifier.send_images(job, latest, f"🖼 {job_title(job.number)} · {images_count(len(latest))}")
            return None
        if action == "remusic":
            return await self._change_music(session, chat_id, job, runtime)
        if action == "retry":
            await actions.retry_job(session, job)
            return "بدأت إعادة المحاولة"
        if action == "cancel":
            await actions.cancel_job(session, job)
            await self._edit(query, f"⛔ تم إلغاء {job_title(job.number)}.")
            return "تم الإلغاء"
        if action == "publish":
            await self.application.bot.send_message(
                chat_id=chat_id,
                text=await self._publish_question(session, job),
                parse_mode=ParseMode.HTML,
                reply_markup=confirm_publish_keyboard(job_id),
            )
            return None
        if action == "pubok":
            await actions.run_target(session, job, JobTarget.PUBLISH, runtime.default_platforms)
            await self._edit(query, self._started_text(job, JobTarget.PUBLISH, runtime.default_platforms))
            return "تم البدء"
        if action == "pubno":
            await self._edit(query, f"تم تخطي نشر {job_title(job.number)}.")
            return None
        if action in ("sendvideo", "preview"):
            video = await current_video(session, job.id)
            if video:
                notifier = TelegramNotifier(session, settings=self.settings, storage=get_storage())
                await notifier.send_video(job, video, await current_caption(session, job.id))
                return None
            if action == "sendvideo":
                return "الفيديو ليس جاهزاً بعد"
            await self.application.bot.send_message(chat_id=chat_id, text=self._job_detail(job), parse_mode=ParseMode.HTML)
            photos = (
                await session.execute(
                    select(TelegramMessage)
                    .where(TelegramMessage.job_id == job.id, TelegramMessage.message_type == "photo", TelegramMessage.direction == "IN")
                    .order_by(TelegramMessage.telegram_message_id)
                    .limit(10)
                )
            ).scalars().all()
            if len(photos) >= 2:
                await self.application.bot.send_media_group(chat_id=chat_id, media=[InputMediaPhoto(p.file_id) for p in photos])
            return None
        return "إجراء غير معروف"

    async def _change_music(self, session, chat_id: int, job: Job, runtime: RuntimeSettings) -> str:
        """Re-render with another suitable track; images and AI results are reused as they are."""

        try:
            track = await actions.change_music(session, job, runtime)
        except AppError as exc:
            if "Music library is empty" not in exc.message:
                raise
            await session.commit()
            await self.application.bot.send_message(
                chat_id=chat_id, text=no_music_text(str(self.settings.audio_path), video_made=False), parse_mode=ParseMode.HTML
            )
            return "لا توجد موسيقى"
        await self.application.bot.send_message(
            chat_id=chat_id,
            text=f"🎵 {job_title(job.number)}: جارٍ إعادة إنشاء الفيديو بموسيقى أخرى مناسبة…\n{music_line(track)}\nالصور كما هي، بدون أي استخدام للذكاء الاصطناعي.",
            parse_mode=ParseMode.HTML,
        )
        return "تم البدء"

    async def on_error(self, update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        logger.error("Telegram handler error: %s", context.error, exc_info=context.error)
        await log_event(service=SERVICE, event="telegram.handler_error", message=f"Telegram handler error: {context.error}", level=LogLevel.ERROR)
