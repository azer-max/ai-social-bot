"""Expiring, HMAC-signed public links to job photos (TikTok PULL_FROM_URL fetches them without a login)."""

import hashlib
import hmac
import time
import uuid

from app.config import Settings


def _signature(settings: Settings, media_id: uuid.UUID, expires: int) -> str:
    message = f"public-photo:{media_id}:{expires}".encode()
    return hmac.new(settings.secret_key.encode(), message, hashlib.sha256).hexdigest()[:40]


def public_photo_url(settings: Settings, media_id: uuid.UUID, *, now: float | None = None) -> str | None:
    prefix = settings.tiktok_photo_url_prefix.strip().rstrip("/")
    if not prefix.startswith("https://"):
        return None
    expires = int((now or time.time()) + settings.public_media_link_hours * 3600)
    return f"{prefix}/api/v1/public/photos/{media_id}.jpg?exp={expires}&sig={_signature(settings, media_id, expires)}"


def verify_public_photo(settings: Settings, media_id: uuid.UUID, expires: int, signature: str, *, now: float | None = None) -> bool:
    if expires < (now or time.time()):
        return False
    return hmac.compare_digest(_signature(settings, media_id, expires), signature)
