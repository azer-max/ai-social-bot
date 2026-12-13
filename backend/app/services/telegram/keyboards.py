"""Inline keyboards (Arabic labels). URL buttons are only added for public (non-localhost) dashboards.

Callback data is `action:job_id` (Telegram allows 64 bytes; a UUID plus a short action fits).
"""

from urllib.parse import urlparse

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from app.services.telegram.texts import MODE_AR

BACK = "↩️ رجوع"


def dashboard_link(base_url: str, job_id: str | None = None) -> str:
    base = base_url.rstrip("/")
    return f"{base}/jobs/{job_id}" if job_id else base


def is_public_url(url: str) -> bool:
    host = urlparse(url).hostname or ""
    return url.startswith("https://") and host not in ("localhost", "127.0.0.1", "0.0.0.0")


def _dashboard_button(base_url: str, job_id: str) -> list[InlineKeyboardButton]:
    link = dashboard_link(base_url, job_id)
    return [InlineKeyboardButton("🖥 لوحة التحكم", url=link)] if is_public_url(link) else []


def _button(label: str, action: str, job_id: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(label, callback_data=f"{action}:{job_id}")


def main_menu_keyboard(job_id: str) -> InlineKeyboardMarkup:
    """The 'what should I do with these photos?' menu shown before anything runs."""

    return InlineKeyboardMarkup(
        [
            [_button("🎬 فيديو فقط", "vonly", job_id)],
            [_button("🎨 تعديل الصور بالذكاء الاصطناعي", "aimg", job_id)],
            [_button("📤 نشر", "pubmenu", job_id)],
            [_button("✨ الكل: تعديل + فيديو + نشر", "full", job_id)],
            [_button("❌ إلغاء", "cancel", job_id)],
        ]
    )


def speed_keyboard(job_id: str, then: str, *, batch_available: bool = True) -> InlineKeyboardMarkup:
    """`then` is the chosen option (aimg | full); the speed is appended as f (fast) or b (batch)."""

    rows = [[_button("⚡ سريع (١–٢ دقيقة)", f"{then}f", job_id)]]
    if batch_available:
        rows.append([_button("💰 اقتصادي (أرخص ٥٠٪ – أبطأ)", f"{then}b", job_id)])
    rows.append([_button(BACK, "menu", job_id)])
    return InlineKeyboardMarkup(rows)


def publish_menu_keyboard(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("🖼 نشر الصور", "pubph", job_id), _button("🎬 نشر الفيديو", "pubvid", job_id)],
            [_button(BACK, "menu", job_id)],
        ]
    )


def platform_keyboard(job_id: str, kind: str) -> InlineKeyboardMarkup:
    """`kind` is ph (photos) or vid (video); the platform is appended as tt / fb / all."""

    return InlineKeyboardMarkup(
        [
            [_button("تيك توك", f"{kind}tt", job_id), _button("فيسبوك", f"{kind}fb", job_id), _button("الكل", f"{kind}all", job_id)],
            [_button(BACK, "pubmenu", job_id)],
        ]
    )


def no_video_keyboard(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("🎬 فيديو فقط", "vonly", job_id)],
            [_button("✨ تعديل + فيديو + نشر", "full", job_id)],
            [_button(BACK, "pubmenu", job_id)],
        ]
    )


def received_keyboard(job_id: str, *, choose: bool = True) -> InlineKeyboardMarkup:
    """`choose` shows the full options menu (job not running yet); otherwise preview / cancel."""

    if choose:
        return main_menu_keyboard(job_id)
    return InlineKeyboardMarkup([[_button("👁 معاينة", "preview", job_id), _button("✖️ إلغاء", "cancel", job_id)]])


def images_ready_keyboard(job_id: str, base_url: str) -> InlineKeyboardMarkup:
    rows = [
        [_button("🎬 اعمل الفيديو", "video", job_id), _button("🚀 فيديو + نشر", "all", job_id)],
        [_button("🖼 أرسل الصور", "sendimages", job_id), _button("🔄 أعد تعديل الصور", "images", job_id)],
        [_button("📤 نشر الصور", "pubph", job_id), _button("📋 كل الخيارات", "menu", job_id)],
    ]
    dash = _dashboard_button(base_url, job_id)
    if dash:
        rows.insert(0, dash)
    return InlineKeyboardMarkup(rows)


def mode_keyboard(current: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(("✅ " if value == current else "") + label, callback_data=f"mode:{value}")] for value, label in MODE_AR.items()]
    )


def ready_keyboard(job_id: str, base_url: str) -> InlineKeyboardMarkup:
    rows = [
        [_button("🎬 أرسل الفيديو", "sendvideo", job_id), _button("🖼 أرسل الصور", "sendimages", job_id)],
        [_button("📤 نشر", "pubmenu", job_id), _button("🔄 فيديو جديد", "video", job_id)],
        [_button("🎵 موسيقى أخرى", "remusic", job_id), _button("📋 كل الخيارات", "menu", job_id)],
    ]
    dash = _dashboard_button(base_url, job_id)
    if dash:
        rows.insert(0, dash)
    return InlineKeyboardMarkup(rows)


def confirm_publish_keyboard(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[_button("✅ تأكيد النشر", "pubok", job_id), _button("✖️ ليس الآن", "pubno", job_id)]])


def dashboard_keyboard(job_id: str, base_url: str) -> InlineKeyboardMarkup | None:
    dash = _dashboard_button(base_url, job_id)
    return InlineKeyboardMarkup([dash]) if dash else None


def failed_keyboard(job_id: str, base_url: str) -> InlineKeyboardMarkup:
    rows = [[_button("🔁 إعادة المحاولة", "retry", job_id), _button("📋 كل الخيارات", "menu", job_id)]]
    dash = _dashboard_button(base_url, job_id)
    if dash:
        rows.append(dash)
    return InlineKeyboardMarkup(rows)
