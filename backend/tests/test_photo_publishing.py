"""Photo publishing: service selection, Facebook / TikTok clients (mocked HTTP), not-connected errors."""

import io
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.core.errors import ExternalAPIError
from app.models.enums import JobSource, JobStatus, MediaType, Platform, PublicationStatus, PublishKind
from app.models.social import Publication
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_job
from app.services.media_service import store_media_bytes
from app.services.publishing import facebook as facebook_module
from app.services.publishing import publish_service
from app.services.publishing import tiktok as tiktok_module
from app.services.publishing.base import AccountCredentials, PublishRequest, PublishResult, SocialPublisher
from app.services.publishing.facebook import FacebookPublisher
from app.services.publishing.public_links import public_photo_url, verify_public_photo
from app.services.publishing.publish_service import PublishService, job_photos
from app.services.publishing.tiktok import PHOTO_DOMAIN_CODE, TikTokPublisher
from app.services.settings_service import RuntimeSettings
from app.services.telegram.notifier import TelegramNotifier

P = PublicationStatus


def _jpeg(color) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(out, format="JPEG")
    return out.getvalue()


async def _job_with_photos(db, storage, *, processed: bool = False):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=2)
    originals = []
    for position, color in enumerate([(200, 80, 60), (40, 90, 160)]):
        originals.append(
            await store_media_bytes(
                db, job_id=job.id, job_code=job.code, media_type=MediaType.ORIGINAL_IMAGE,
                data=_jpeg(color), mime_type="image/jpeg", original_filename=f"{position}.jpg", position=position, storage=storage,
            )
        )
    if processed:
        for original in originals:
            await store_media_bytes(
                db, job_id=job.id, job_code=job.code, media_type=MediaType.PROCESSED_IMAGE, data=_jpeg((9, 9, 9)),
                mime_type="image/jpeg", original_filename="p.jpg", position=original.position, source_media_id=original.id, storage=storage,
            )
    job.status = JobStatus.RECEIVED
    await db.commit()
    return job


class PhotoStub(SocialPublisher):
    is_mock = True

    def __init__(self, platform, outcome):
        self.platform = platform
        self.outcome = outcome
        self.requests: list[PublishRequest] = []

    async def publish(self, request, log):
        raise AssertionError("video publish must not be used for photos")

    async def publish_photos(self, request, log):
        self.requests.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        await log("uploaded", f"{self.platform} accepted {len(request.photo_paths)} photos")
        return self.outcome

    async def test_connection(self, credentials):
        return {"ok": True}


def _service(db, storage, *, mock=True, **settings):
    app_settings = get_settings().model_copy(update={"mock_external_apis": mock, **settings})
    return PublishService(db, settings=app_settings, runtime=RuntimeSettings(max_retries=1), storage=storage)


async def test_photos_published_as_is_when_nothing_was_processed(db, storage, monkeypatch, no_sleep):
    job = await _job_with_photos(db, storage)
    stub = PhotoStub(Platform.FACEBOOK, PublishResult(status=P.PUBLISHED, post_id="page_1", url="https://www.facebook.com/page_1"))
    monkeypatch.setattr(publish_service, "get_publisher", lambda settings, platform: stub)

    final = await _service(db, storage).publish_photos_job(job.id, ["facebook"])

    assert final == JobStatus.PUBLISHED
    assert len(stub.requests[0].photo_paths) == 2 and stub.requests[0].video_path is None
    publication = (await db.execute(select(Publication).where(Publication.job_id == job.id))).scalar_one()
    assert publication.kind == PublishKind.PHOTOS
    assert publication.video_id is None and publication.post_id == "page_1"


async def test_latest_processed_photos_are_preferred(db, storage):
    job = await _job_with_photos(db, storage, processed=True)
    photos = await job_photos(db, job.id)
    rows = {m.id: m for m in (await db.execute(select(publish_service.MediaFile).where(publish_service.MediaFile.job_id == job.id))).scalars()}
    assert len(photos) == 2
    assert {rows[p.id].type for p in photos} == {MediaType.PROCESSED_IMAGE}


async def test_real_mode_without_accounts_fails_cleanly_with_arabic_reasons(db, storage, monkeypatch):
    job = await _job_with_photos(db, storage)

    final = await _service(db, storage, mock=False).publish_photos_job(job.id, ["tiktok", "facebook"])

    assert final == JobStatus.FAILED
    rows = {p.platform: p for p in (await db.execute(select(Publication).where(Publication.job_id == job.id))).scalars()}
    assert rows[Platform.TIKTOK].error_code == PHOTO_DOMAIN_CODE
    assert rows[Platform.FACEBOOK].error_code == "NOT_CONFIGURED"
    assert all(p.status == P.FAILED and p.post_id is None and not p.is_mock for p in rows.values())

    sent = []

    async def send_text(self, job, text, keyboard=None):
        sent.append(text)

    monkeypatch.setattr(TelegramNotifier, "send_text", send_text)
    await TelegramNotifier(db, settings=get_settings(), storage=storage).notify_published(await get_job(db, job.id))
    assert "فشل نشر الصور" in sent[0]
    assert "الحساب غير مربوط" in sent[0]
    assert "دومين" in sent[0]


async def test_request_photo_publish_queues_photos_and_retry_repeats_them(db, storage, monkeypatch):
    calls = []

    async def fake_publish(job_id, platforms, overrides=None, kind="video"):
        calls.append((platforms, kind))

    monkeypatch.setattr(actions, "enqueue_publish", fake_publish)
    job = await _job_with_photos(db, storage)

    await actions.request_photo_publish(db, job, ["facebook", "instagram"])
    assert calls[-1] == (["facebook"], PublishKind.PHOTOS)
    assert job.status == JobStatus.PUBLISHING

    db.add(Publication(job_id=job.id, platform="facebook", kind=PublishKind.PHOTOS, status=P.FAILED))
    job.status = JobStatus.FAILED
    await db.commit()
    assert "photo" in await actions.retry_job(db, job)
    assert calls[-1] == (["facebook"], PublishKind.PHOTOS)


def _patch_client(monkeypatch, module, handler):
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(module.httpx, "AsyncClient", factory)


def _photo_files(tmp_path: Path) -> list[Path]:
    paths = []
    for index in range(2):
        path = tmp_path / f"photo_{index}.jpg"
        path.write_bytes(_jpeg((index * 50, 10, 10)))
        paths.append(path)
    return paths


async def _noop_log(*args, **kwargs):
    return None


CREDS = AccountCredentials(platform="facebook", external_id="123", access_token="page-token")


async def test_facebook_multi_photo_post(monkeypatch, tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/123/photos"):
            assert b'name="published"\r\n\r\nfalse' in request.content
            return httpx.Response(200, json={"id": f"photo{len(seen)}"})
        if request.url.path.endswith("/123/feed"):
            form = parse_qs(request.content.decode())
            assert json.loads(form["attached_media[0]"][0]) == {"media_fbid": "photo1"}
            assert json.loads(form["attached_media[1]"][0]) == {"media_fbid": "photo2"}
            assert form["message"] == ["hello"]
            return httpx.Response(200, json={"id": "123_999"})
        return httpx.Response(404, json={"error": {"message": "unexpected"}})

    _patch_client(monkeypatch, facebook_module, handler)
    request = PublishRequest(video_path=None, video_size=0, caption="hello", credentials=CREDS, photo_paths=_photo_files(tmp_path))

    result = await FacebookPublisher(version="v21.0").publish_photos(request, _noop_log)

    assert result.status == P.PUBLISHED and result.post_id == "123_999"
    assert result.url == "https://www.facebook.com/123_999"
    assert len(seen) == 3


async def test_facebook_photo_post_without_confirmation_is_not_success(monkeypatch, tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/photos"):
            return httpx.Response(200, json={"id": "p"})
        return httpx.Response(200, json={})

    _patch_client(monkeypatch, facebook_module, handler)
    request = PublishRequest(video_path=None, video_size=0, caption="", credentials=CREDS, photo_paths=_photo_files(tmp_path))
    with pytest.raises(ExternalAPIError, match="not confirmed"):
        await FacebookPublisher(version="v21.0").publish_photos(request, _noop_log)


async def test_facebook_photos_need_a_connected_page(tmp_path):
    request = PublishRequest(video_path=None, video_size=0, caption="", credentials=None, photo_paths=_photo_files(tmp_path))
    with pytest.raises(ExternalAPIError) as info:
        await FacebookPublisher(version="v21.0").publish_photos(request, _noop_log)
    assert info.value.code == "NOT_CONNECTED"


async def test_tiktok_photos_without_verified_urls_never_call_the_api(monkeypatch):
    def handler(request):
        raise AssertionError("no HTTP call expected")

    _patch_client(monkeypatch, tiktok_module, handler)
    creds = AccountCredentials(platform="tiktok", external_id="open-id", access_token="tok", username="me")
    request = PublishRequest(video_path=None, video_size=0, caption="hi", credentials=creds, photo_paths=[Path("a.jpg")])
    with pytest.raises(ExternalAPIError) as info:
        await TikTokPublisher().publish_photos(request, _noop_log)
    assert info.value.code == PHOTO_DOMAIN_CODE


async def test_tiktok_photo_post_pulls_from_urls(monkeypatch):
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/creator_info/query/"):
            return httpx.Response(200, json={"data": {"creator_username": "me", "privacy_level_options": ["SELF_ONLY"]}, "error": {"code": "ok"}})
        if path.endswith("/content/init/"):
            bodies.append(json.loads(request.content))
            return httpx.Response(200, json={"data": {"publish_id": "p_pub_1"}, "error": {"code": "ok"}})
        if path.endswith("/status/fetch/"):
            return httpx.Response(200, json={"data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [42]}, "error": {"code": "ok"}})
        return httpx.Response(404)

    _patch_client(monkeypatch, tiktok_module, handler)
    creds = AccountCredentials(platform="tiktok", external_id="open-id", access_token="tok", username="me")
    urls = ["https://media.example.com/a.jpg", "https://media.example.com/b.jpg"]
    request = PublishRequest(video_path=None, video_size=0, caption="title line\nmore", credentials=creds, photo_urls=urls)

    result = await TikTokPublisher(poll_interval=0).publish_photos(request, _noop_log)

    body = bodies[0]
    assert body["media_type"] == "PHOTO" and body["post_mode"] == "DIRECT_POST"
    assert body["source_info"] == {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": urls}
    assert body["post_info"]["title"] == "title line" and body["post_info"]["privacy_level"] == "SELF_ONLY"
    assert result.status == P.PUBLISHED and result.url == "https://www.tiktok.com/@me/photo/42"


def test_public_photo_links_are_signed_and_expire():
    import uuid

    settings = get_settings().model_copy(update={"tiktok_photo_url_prefix": "https://media.example.com/"})
    media_id = uuid.uuid4()
    url = public_photo_url(settings, media_id, now=1000)
    query = parse_qs(urlparse(url).query)
    expires, sig = int(query["exp"][0]), query["sig"][0]
    assert url.startswith(f"https://media.example.com/api/v1/public/photos/{media_id}.jpg?")
    assert verify_public_photo(settings, media_id, expires, sig, now=1000)
    assert not verify_public_photo(settings, uuid.uuid4(), expires, sig, now=1000)
    assert not verify_public_photo(settings, media_id, expires, sig, now=expires + 1)
    assert public_photo_url(get_settings().model_copy(update={"tiktok_photo_url_prefix": ""}), media_id) is None
    assert public_photo_url(get_settings().model_copy(update={"tiktok_photo_url_prefix": "http://insecure"}), media_id) is None


async def test_worker_downloads_then_publishes_photos(db, storage, monkeypatch, no_sleep):
    from app.workers.publishing import publish_job

    job = await _job_with_photos(db, storage)
    stub = PhotoStub(Platform.FACEBOOK, PublishResult(status=P.PUBLISHED, post_id="ok"))
    monkeypatch.setattr(publish_service, "get_publisher", lambda settings, platform: stub)
    reports = []

    async def notify_published(self, job):
        reports.append(job.status)

    monkeypatch.setattr(TelegramNotifier, "notify_published", notify_published)

    assert await publish_job({"settings": get_settings(), "storage": storage}, str(job.id), ["facebook"], {}, "photos") == JobStatus.PUBLISHED
    assert reports == [JobStatus.PUBLISHED]
