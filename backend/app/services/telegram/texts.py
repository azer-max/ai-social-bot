"""Arabic texts for the Telegram bot. Slash command names stay Latin (a Telegram requirement)."""

import html
import re

from app.models.enums import ImageMode, JobStatus, JobTarget
from app.models.music import MusicTrack
from app.services.music.analysis import describe_ar
from app.services.music.selection import track_notes

STATUS_AR = {
    JobStatus.RECEIVED: "📥 تم الاستلام",
    JobStatus.QUEUED: "⏳ في الانتظار",
    JobStatus.DOWNLOADING: "⬇️ جارٍ تنزيل الصور",
    JobStatus.ANALYZING: "🔍 جارٍ تحليل الصور",
    JobStatus.PROCESSING_IMAGES: "🎨 جارٍ تجهيز الصور",
    JobStatus.WAITING_FOR_AI_BATCH: "🕐 بانتظار الذكاء الاصطناعي (اقتصادي)",
    JobStatus.IMAGES_READY: "🖼 الصور جاهزة",
    JobStatus.GENERATING_COPY: "✍️ جارٍ كتابة الوصف",
    JobStatus.SELECTING_MUSIC: "🎵 جارٍ اختيار الموسيقى",
    JobStatus.RENDERING_VIDEO: "🎬 جارٍ إنشاء الفيديو",
    JobStatus.READY_FOR_REVIEW: "🟢 جاهز للمراجعة",
    JobStatus.PUBLISHING: "📤 جارٍ النشر",
    JobStatus.PUBLISHED: "🚀 تم النشر",
    JobStatus.PARTIALLY_PUBLISHED: "⚠️ نُشر جزئياً",
    JobStatus.FAILED: "❌ فشل",
    JobStatus.CANCELLED: "⛔ أُلغي",
}

PLATFORM_AR = {"tiktok": "تيك توك", "facebook": "فيسبوك"}

TARGET_AR = {
    JobTarget.IMAGES: "تعديل الصور فقط",
    JobTarget.VIDEO: "الصور ← فيديو",
    JobTarget.PUBLISH: "الصور ← فيديو ← نشر",
}

# /mode and the dashboard setting: what new photos do.
MODE_AR = {
    "ask": "❓ اسألني أولاً (قائمة خيارات)",
    "images": "🎨 تعديل الصور فقط",
    "video": "🎬 تعديل + فيديو (النشر يدوي)",
    "publish": "✨ الكل: تعديل + فيديو + نشر",
}

SPEED_AR = {
    ImageMode.FAST: "⚡ سريع",
    ImageMode.BATCH: "💰 اقتصادي",
    ImageMode.ORIGINAL: "بدون ذكاء اصطناعي",
}

ACCOUNT_STATUS_AR = {
    "CONNECTED": "✅ متصل",
    "NOT_CONNECTED": "❌ غير مربوط",
    "NOT_CONFIGURED": "⚙️ غير مُعدّ",
    "EXPIRED": "⌛ منتهي الصلاحية",
    "ERROR": "❌ خطأ",
    "PERMISSION_ERROR": "🚫 صلاحيات ناقصة",
    "MOCK": "🧪 تجريبي",
    "OK": "✅ سليم",
    "DEGRADED": "⚠️ يعمل جزئياً",
}

PUBLISH_ERROR_AR = {
    "NOT_CONFIGURED": "الحساب غير مربوط أو غير مُعدّ. اربط الحساب من صفحة «الحسابات» في لوحة التحكم ثم أعد المحاولة.",
    "NOT_CONNECTED": "الحساب غير مربوط. اربط الحساب من صفحة «الحسابات» في لوحة التحكم ثم أعد المحاولة.",
    "PHOTO_DOMAIN_REQUIRED": (
        "تيك توك لا يقبل نشر الصور إلا بسحبها من رابط عام على دومين مُوثَّق لدى تيك توك، "
        "وهذا غير متاح في الإعداد المحلي الحالي. انشر الصور على فيسبوك، أو انشر فيديو على تيك توك."
    ),
    "TOKEN_EXPIRED": "انتهت صلاحية ربط الحساب. أعد ربطه من صفحة «الحسابات».",
    "PERMISSION_ERROR": "صلاحيات الحساب غير كافية للنشر.",
    "TRANSIENT_ERROR": "خطأ مؤقت من المنصة. جرّب «إعادة المحاولة» بعد قليل.",
    "PROCESSING_TIMEOUT": "المنصة ما زالت تعالج المنشور. تحقّق منه قبل إعادة المحاولة.",
    "NOT_SUPPORTED": "هذه المنصة لا تدعم هذا النوع من النشر.",
    "NO_MEDIA": "لا توجد صور للنشر.",
}

BATCH_NOTE = "💰 الوضع الاقتصادي: أرخص ٥٠٪ لكنه أبطأ، وقد يستغرق ساعة أو أكثر. سأرسل لك النتيجة هنا."
FAST_NOTE = "⚡ الوضع السريع: عادةً ١–٢ دقيقة."
ENHANCEMENT_OFF_NOTE = "⚠️ تعديل الصور بالذكاء الاصطناعي مُعطّل من الإعدادات، لذلك ستُستخدم الصور الأصلية."


def no_music_text(audio_root: str, *, video_made: bool) -> str:
    """Explains an empty music library and where to put the files."""

    head = (
        "🔇 لا توجد ملفات موسيقى في المكتبة، لذلك صُنع الفيديو بدون موسيقى."
        if video_made
        else "🔇 لا توجد ملفات موسيقى في المكتبة، فلا يمكن اختيار موسيقى أخرى."
    )
    return (
        f"{head}\n\n"
        "ضع ملفات الموسيقى (mp3 أو m4a أو wav أو ogg أو aac) داخل مجلد المزاج المناسب هنا:\n"
        f"<code>{html.escape(audio_root)}/Arabic/</code>\n"
        "(أو Energetic أو Cinematic أو Chill… أي مجلد داخل assets/audio)، "
        "أو ارفعها من صفحة «الموسيقى» في لوحة التحكم. سأكتشف الملفات الجديدة تلقائياً في المرة القادمة."
    )


def music_line(track: MusicTrack | None) -> str:
    """e.g. "🎵 الموسيقى: <b>name</b> — هادئة • 96 BPM" from the track's listening notes."""

    if track is None:
        return "🔇 بدون موسيقى"
    notes = describe_ar(track_notes(track))
    return f"🎵 الموسيقى: <b>{html.escape(track.title)}</b>" + (f" — {notes}" if notes else "")


ONE_TRACK_AR = "🎵 توجد أغنية واحدة فقط في المكتبة. أضف ملفات أخرى إلى مجلد assets/audio لأختار موسيقى مختلفة."


def platforms_ar(platforms: list[str]) -> str:
    return "، ".join(PLATFORM_AR.get(p, p) for p in platforms)


def status_ar(status: str) -> str:
    return STATUS_AR.get(status, status)


def job_title(number: int) -> str:
    return f"<b>طلب #{number}</b>"


def images_count(count: int) -> str:
    return "صورة واحدة" if count == 1 else ("صورتان" if count == 2 else f"{count} صور")


def menu_text(number: int, image_count: int) -> str:
    return f"{job_title(number)}\n\n📸 استلمت {images_count(image_count)}.\nماذا تريد أن أفعل بها؟"


def publish_error_ar(code: str | None, raw: str | None) -> str:
    base = PUBLISH_ERROR_AR.get(code or "")
    detail = html.escape((raw or "")[:300])
    if base is None:
        return f"فشل النشر: {detail}" if detail else "فشل النشر."
    if code == "PERMISSION_ERROR" and detail:
        return f"{base}\n<i>{detail}</i>"
    return base


_ERRORS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"is already (\w+)"), "هذا الطلب قيد التنفيذ الآن ({status}). انتظر حتى ينتهي."),
    (re.compile(r"is (\w+); wait for it to finish"), "هذا الطلب قيد التنفيذ الآن ({status}). انتظر حتى ينتهي."),
    (re.compile(r"is (\w+) and cannot be cancelled"), "لا يمكن إلغاء هذا الطلب لأن حالته: {status}."),
    (re.compile(r"Publishing is in progress"), "النشر جارٍ الآن ولا يمكن إلغاؤه بأمان."),
    (re.compile(r"Job is cancelled"), "هذا الطلب ملغى."),
    (re.compile(r"no rendered video"), "لا يوجد فيديو لهذا الطلب بعد."),
    (re.compile(r"Music library is empty"), "لا توجد ملفات موسيقى في المكتبة. أضفها إلى مجلد assets/audio."),
    (re.compile(r"Only one music track"), ONE_TRACK_AR),
    (re.compile(r"has no (images|photos)"), "لا توجد صور في هذا الطلب."),
    (re.compile(r"Select at least one platform"), "اختر منصة واحدة على الأقل."),
]


def error_ar(message: str) -> str:
    """Arabic version of an AppError raised by the shared job actions."""

    for pattern, text in _ERRORS:
        match = pattern.search(message)
        if match:
            return text.format(status=status_ar(match.group(1)) if match.groups() else "")
    return f"حدث خطأ: {message}"
