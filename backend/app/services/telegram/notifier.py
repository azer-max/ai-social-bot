"""Outbound Telegram messages (results, publish reports). Every sent message is stored."""

import html
import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Bot, InlineKeyboardMarkup, InputMediaPhoto, Message
from telegram.constants import ParseMode
from telegram.error import TelegramError

from app.config import Settings
from app.models.caption import Caption
from app.models.enums import ImageMode, LogLevel, PublicationStatus, PublishKind
from app.models.job import Job
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.models.social import Publication
from app.models.telegram import TelegramMessage
from app.models.video import Video
from app.services.logging import log_event
from app.services.storage import StorageBackend
from app.services.telegram.keyboards import (
    dashboard_keyboard,
    dashboard_link,
    failed_keyboard,
    images_ready_keyboard,
    is_public_url,
    ready_keyboard,
)
from app.services.telegram.texts import PLATFORM_AR, images_count, job_title, music_line, no_music_text, platforms_ar, publish_error_ar

logger = logging.getLogger(__name__)
SERVICE = "TelegramNotifier"
MAX_BOT_UPLOAD = 50 * 1024 * 1024
ALBUM_SIZE = 10


class TelegramNotifier:
    def __init__(self, session: AsyncSession, *, settings: Settings, storage: StorageBackend) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage

    @property
    def enabled(self) -> bool:
        return self.settings.telegram_configured()

    async def _record(self, job_id: uuid.UUID | None, message: Message, message_type: str, text: str | None) -> None:
        self.session.add(
            TelegramMessage(
                job_id=job_id,
                telegram_message_id=message.message_id,
                telegram_chat_id=message.chat_id,
                direction="OUT",
                message_type=message_type,
                text=text,
            )
        )
        await self.session.commit()

    def _link_line(self, job: Job) -> str:
        link = dashboard_link(self.settings.dashboard_public_url, str(job.id))
        return "" if is_public_url(link) else f"\n🖥 لوحة التحكم: {html.escape(link)}"

    async def send_text(self, job: Job, text: str, keyboard: InlineKeyboardMarkup | None = None) -> None:
        if not self.enabled or not job.telegram_chat_id:
            return
        try:
            async with Bot(self.settings.telegram_bot_token) as bot:
                message = await bot.send_message(
                    chat_id=job.telegram_chat_id, text=text, parse_mode=ParseMode.HTML, reply_markup=keyboard
                )
            await self._record(job.id, message, "text", text)
        except TelegramError as exc:
            await log_event(service=SERVICE, event="telegram.send_failed", message=f"Telegram send failed: {exc}", level=LogLevel.WARNING, job_id=job.id)

    async def send_images(self, job: Job, images: list[MediaFile], caption: str) -> None:
        """Send processed images back as albums of up to 10 (Telegram's media group limit)."""

        if not self.enabled or not job.telegram_chat_id or not images:
            return
        try:
            async with Bot(self.settings.telegram_bot_token) as bot:
                for start in range(0, len(images), ALBUM_SIZE):
                    chunk = images[start : start + ALBUM_SIZE]
                    first_caption = caption if start == 0 else None
                    payloads = [await self.storage.read(item.storage_path) for item in chunk]
                    if len(payloads) == 1:
                        sent = [
                            await bot.send_photo(
                                chat_id=job.telegram_chat_id, photo=payloads[0], caption=first_caption, parse_mode=ParseMode.HTML, read_timeout=120, write_timeout=120
                            )
                        ]
                    else:
                        media = [
                            InputMediaPhoto(data, caption=first_caption if index == 0 else None, parse_mode=ParseMode.HTML)
                            for index, data in enumerate(payloads)
                        ]
                        sent = await bot.send_media_group(chat_id=job.telegram_chat_id, media=media, read_timeout=120, write_timeout=120)
                    for message in sent:
                        await self._record(job.id, message, "photo", first_caption if message is sent[0] else None)
            await log_event(service=SERVICE, event="telegram.images_sent", message=f"{len(images)} processed image(s) sent to Telegram", level=LogLevel.SUCCESS, job_id=job.id)
        except (TelegramError, OSError) as exc:
            await log_event(service=SERVICE, event="telegram.images_failed", message=f"Sending images to Telegram failed: {exc}", level=LogLevel.WARNING, job_id=job.id)

    async def notify_images_ready(self, job: Job) -> None:
        text = (
            f"🖼 <b>الصور جاهزة.</b>\n\n{job_title(job.number)} · {images_count(job.image_count)}\n\n"
            f"الخطوة التالية: اعمل الفيديو، أو اعمله وانشره، أو انشر الصور.{self._link_line(job)}"
        )
        await self.send_text(job, text, images_ready_keyboard(str(job.id), self.settings.dashboard_public_url))

    async def notify_ready(self, job: Job, *, send_video: bool, send_caption: bool, publishing: list[str] | None = None) -> None:
        if not self.enabled or not job.telegram_chat_id:
            return
        caption = (
            await self.session.execute(select(Caption).where(Caption.job_id == job.id, Caption.is_current.is_(True)))
        ).scalar_one_or_none()
        video = (
            await self.session.execute(select(Video).where(Video.job_id == job.id, Video.is_current.is_(True), Video.status == "READY"))
        ).scalar_one_or_none()
        text = (
            f"✅ <b>المحتوى جاهز.</b>\n\n{job_title(job.number)}\n\n"
            f"الصور: {job.image_count}\nالفيديو: {'جاهز' if video else 'غير موجود'}\n"
            f"الوصف: {'جاهز' if caption else 'غير موجود'}"
        )
        if job.image_mode == ImageMode.ORIGINAL:
            text += "\n🎬 الفيديو من الصور الأصلية (بدون تعديل بالذكاء الاصطناعي)."
        if publishing:
            text += f"\n\n🚀 جارٍ النشر الآن على {platforms_ar(publishing)}…"
            keyboard = dashboard_keyboard(str(job.id), self.settings.dashboard_public_url)
        else:
            keyboard = ready_keyboard(str(job.id), self.settings.dashboard_public_url)
        await self.send_text(job, text + self._link_line(job), keyboard)
        if send_video and video:
            await self.send_video(job, video, caption if send_caption else None)
        elif send_caption and caption:
            await self.send_text(job, self.caption_text(caption))

    @staticmethod
    def caption_text(caption: Caption, limit: int = 1024) -> str:
        parts = [caption.hook, caption.caption, caption.cta, " ".join(caption.hashtags or [])]
        return html.escape("\n\n".join(p for p in parts if p))[:limit]

    async def notify_rerendered(self, job: Job, track: MusicTrack | None) -> None:
        if not self.enabled or not job.telegram_chat_id:
            return
        video = (
            await self.session.execute(select(Video).where(Video.job_id == job.id, Video.is_current.is_(True), Video.status == "READY"))
        ).scalar_one_or_none()
        if video is None:
            return
        text = f"🎬 {job_title(job.number)} · فيديو جديد\n{music_line(track)}"
        await self.send_video(job, video, None, text=text, keyboard=ready_keyboard(str(job.id), self.settings.dashboard_public_url))

    async def video_text(self, job: Job, video: Video, caption: Caption | None) -> str:
        """Caption (or job title) followed by the chosen music, within Telegram's 1024-character limit."""

        track = await self.session.get(MusicTrack, video.music_track_id) if video.music_track_id else None
        music = music_line(track)
        if caption is None:
            return f"{job_title(job.number)}\n{music}"
        return f"{self.caption_text(caption, 1024 - len(music) - 2)}\n\n{music}"

    async def notify_no_music(self, job: Job) -> None:
        await self.send_text(job, no_music_text(str(self.settings.audio_path), video_made=True))

    async def send_video(
        self,
        job: Job,
        video: Video,
        caption: Caption | None,
        *,
        text: str | None = None,
        keyboard: InlineKeyboardMarkup | None = None,
    ) -> None:
        if not self.enabled or not job.telegram_chat_id or not video.media_file_id:
            return
        media = await self.session.get(MediaFile, video.media_file_id)
        if media is None:
            return
        path: Path = await self.storage.local_path(media.storage_path)
        if path.stat().st_size > MAX_BOT_UPLOAD:
            await self.send_text(job, f"🎬 حجم الفيديو {round(path.stat().st_size / 1_048_576)} ميجابايت، وهو أكبر من حد تيليجرام للبوتات (50 ميجابايت). افتح لوحة التحكم لتنزيله.")
            return
        thumb = None
        if video.thumbnail_file_id:
            thumb_media = await self.session.get(MediaFile, video.thumbnail_file_id)
            if thumb_media:
                thumb = await self.storage.read(thumb_media.storage_path)
        text = text or await self.video_text(job, video, caption)
        try:
            async with Bot(self.settings.telegram_bot_token) as bot:
                with path.open("rb") as handle:
                    message = await bot.send_video(
                        chat_id=job.telegram_chat_id,
                        video=handle,
                        caption=text,
                        parse_mode=ParseMode.HTML,
                        reply_markup=keyboard,
                        width=video.width,
                        height=video.height,
                        duration=int(video.duration or 0) or None,
                        thumbnail=thumb,
                        supports_streaming=True,
                        read_timeout=180,
                        write_timeout=180,
                    )
            await self._record(job.id, message, "video", text)
            await log_event(service=SERVICE, event="telegram.video_sent", message="Generated video sent to Telegram", level=LogLevel.SUCCESS, job_id=job.id)
        except TelegramError as exc:
            await log_event(service=SERVICE, event="telegram.video_failed", message=f"Sending video to Telegram failed: {exc}", level=LogLevel.WARNING, job_id=job.id)

    async def notify_published(self, job: Job) -> None:
        rows = (await self.session.execute(select(Publication).where(Publication.job_id == job.id))).scalars().all()
        latest: dict[str, Publication] = {}
        for row in rows:
            if row.platform not in latest or row.created_at > latest[row.platform].created_at:
                latest[row.platform] = row
        if not latest:
            return
        ok = {p: pub.status in (PublicationStatus.PUBLISHED, PublicationStatus.DRAFT_SENT) for p, pub in latest.items()}

        def line(platform: str, pub: Publication) -> str:
            if pub.status == PublicationStatus.DRAFT_SENT:
                return f"{PLATFORM_AR.get(platform, platform)}: 📥 أُرسل كمسودة — افتح التطبيق لإكمال النشر"
            mark = "✅" if ok[platform] else "❌"
            link = f" — <a href=\"{html.escape(pub.url)}\">رابط المنشور</a>" if ok[platform] and pub.url else ""
            return f"{PLATFORM_AR.get(platform, platform)}: {mark}{link}"

        kinds = {pub.kind for pub in latest.values()}
        what = "الصور" if kinds == {PublishKind.PHOTOS} else "الفيديو"
        if all(ok.values()):
            header = f"🚀 <b>تم نشر {what} بنجاح!</b>"
        elif any(ok.values()):
            header = f"⚠️ <b>تم نشر {what} جزئياً.</b>"
        else:
            header = f"❌ <b>فشل نشر {what}.</b>"
        reasons = [
            f"• {PLATFORM_AR.get(p, p)}: {publish_error_ar(pub.error_code, pub.error)}"
            for p, pub in latest.items()
            if pub.status == PublicationStatus.FAILED
        ]
        mock = any(pub.is_mock for pub in latest.values())
        text = f"{header}\n\n{job_title(job.number)}\n\n" + "\n".join(line(p, pub) for p, pub in latest.items())
        if reasons:
            text += "\n\nالسبب:\n" + "\n".join(reasons)
        if mock:
            text += "\n\n<i>🧪 وضع تجريبي — لم يُنشر أي شيء فعلياً.</i>"
        text += self._link_line(job)
        await self.send_text(job, text, dashboard_keyboard(str(job.id), self.settings.dashboard_public_url))

    async def notify_failed(self, job: Job) -> None:
        text = (
            f"❌ <b>فشل طلب #{job.number}.</b>\n\n"
            f"السبب: {html.escape((job.error_message or 'غير معروف')[:500])}{self._link_line(job)}"
        )
        await self.send_text(job, text, failed_keyboard(str(job.id), self.settings.dashboard_public_url))
