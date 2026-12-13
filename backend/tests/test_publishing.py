import pytest
from sqlalchemy import select

from app.config import get_settings
from app.core.errors import PermissionAPIError, RetryableAPIError
from app.models.caption import Caption
from app.models.enums import JobSource, JobStatus, MediaType, Platform, PublicationStatus
from app.models.social import Publication, PublicationLog
from app.models.video import Video
from app.services.jobs.job_service import create_job
from app.services.media_service import store_media_bytes
from app.services.publishing import publish_service
from app.services.publishing.base import PublishResult, SocialPublisher
from app.services.publishing.publish_service import PublishService, build_post_text, resolve_overall_status
from app.services.settings_service import RuntimeSettings

P = PublicationStatus


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ([P.PUBLISHED, P.PUBLISHED], JobStatus.PUBLISHED),
        ([P.PUBLISHED, P.DRAFT_SENT], JobStatus.PUBLISHED),
        ([P.PUBLISHED], JobStatus.PUBLISHED),
        ([P.PUBLISHED, P.FAILED], JobStatus.PARTIALLY_PUBLISHED),
        ([P.FAILED, P.DRAFT_SENT], JobStatus.PARTIALLY_PUBLISHED),
        ([P.FAILED, P.FAILED], JobStatus.FAILED),
        ([P.PROCESSING], JobStatus.FAILED),
        ([], JobStatus.FAILED),
    ],
)
def test_resolve_overall_status(statuses, expected):
    assert resolve_overall_status(statuses) == expected


def test_build_post_text():
    caption = Caption(
        language="English",
        hook="Hook",
        caption="Body",
        cta="CTA",
        hashtags=["#a", "#b"],
        tiktok_caption="Short",
        facebook_caption="",
    )
    assert build_post_text(caption, Platform.TIKTOK) == "Short\n\n#a #b"
    assert build_post_text(caption, Platform.FACEBOOK) == "Hook\n\nBody\n\nCTA\n\n#a #b"
    assert build_post_text(caption, Platform.FACEBOOK, "  custom text ") == "custom text"
    assert build_post_text(None, Platform.TIKTOK) == ""
    caption.tiktok_caption = "x" * 3000
    assert len(build_post_text(caption, Platform.TIKTOK)) == 2200


class StubPublisher(SocialPublisher):
    """Stands in for a platform API. Marked is_mock so no OAuth account is needed."""

    is_mock = True

    def __init__(self, platform, outcomes):
        self.platform = platform
        self.outcomes = list(outcomes)
        self.calls = 0

    async def publish(self, request, log):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        await log("uploaded", f"{self.platform} accepted the upload")
        return outcome

    async def test_connection(self, credentials):
        return {"ok": True}


async def _ready_job(db, storage):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    media = await store_media_bytes(
        db, job_id=job.id, job_code=job.code, media_type=MediaType.VIDEO, data=b"fake-mp4", mime_type="video/mp4", storage=storage
    )
    db.add(Video(job_id=job.id, media_file_id=media.id, status="READY", is_current=True))
    db.add(Caption(job_id=job.id, language="English", hook="Hook", caption="Body", cta="CTA", hashtags=["#x"]))
    job.status = JobStatus.READY_FOR_REVIEW
    await db.commit()
    return job


def _service(db, storage, *, mock=True):
    settings = get_settings().model_copy(update={"mock_external_apis": mock})
    return PublishService(db, settings=settings, runtime=RuntimeSettings(max_retries=2), storage=storage)


async def test_one_platform_failing_gives_partially_published(db, storage, monkeypatch, no_sleep):
    job = await _ready_job(db, storage)
    tiktok = StubPublisher(Platform.TIKTOK, [PublishResult(status=P.PUBLISHED, post_id="tt-1", response={"ok": True})])
    facebook = StubPublisher(Platform.FACEBOOK, [PermissionAPIError("Missing pages_manage_posts", provider="facebook")])
    monkeypatch.setattr(publish_service, "get_publisher", lambda settings, platform: tiktok if platform == Platform.TIKTOK else facebook)

    final = await _service(db, storage).publish_job(job.id, ["tiktok", "facebook"])

    assert final == JobStatus.PARTIALLY_PUBLISHED
    rows = {p.platform: p for p in (await db.execute(select(Publication).where(Publication.job_id == job.id))).scalars()}
    assert rows[Platform.TIKTOK].status == P.PUBLISHED
    assert rows[Platform.TIKTOK].post_id == "tt-1"
    assert rows[Platform.FACEBOOK].status == P.FAILED
    assert rows[Platform.FACEBOOK].error_code == "PERMISSION_ERROR"
    assert facebook.calls == 1, "permission errors must not be retried"
    await db.refresh(job)
    assert job.status == JobStatus.PARTIALLY_PUBLISHED
    assert "facebook" in job.error_message
    logs = (await db.execute(select(PublicationLog).where(PublicationLog.job_id == job.id))).scalars().all()
    assert any(log.step == "failed" and log.platform == Platform.FACEBOOK for log in logs)


async def test_transient_errors_are_retried_then_succeed(db, storage, monkeypatch, no_sleep):
    job = await _ready_job(db, storage)
    tiktok = StubPublisher(
        Platform.TIKTOK,
        [RetryableAPIError("429", provider="tiktok"), RetryableAPIError("503", provider="tiktok"), PublishResult(status=P.PUBLISHED, post_id="tt-2")],
    )
    monkeypatch.setattr(publish_service, "get_publisher", lambda settings, platform: tiktok)

    final = await _service(db, storage).publish_job(job.id, ["tiktok"])

    assert final == JobStatus.PUBLISHED
    publication = (await db.execute(select(Publication).where(Publication.job_id == job.id))).scalar_one()
    assert publication.attempts == 3
    assert publication.post_id == "tt-2"


async def test_all_platforms_failing_marks_job_failed(db, storage, monkeypatch, no_sleep):
    job = await _ready_job(db, storage)
    monkeypatch.setattr(
        publish_service,
        "get_publisher",
        lambda settings, platform: StubPublisher(platform, [RetryableAPIError("timeout", provider=platform)] * 3),
    )

    final = await _service(db, storage).publish_job(job.id, ["tiktok", "facebook"])

    assert final == JobStatus.FAILED
    statuses = (await db.execute(select(Publication.status).where(Publication.job_id == job.id))).scalars().all()
    assert sorted(statuses) == [P.FAILED, P.FAILED]


async def test_real_mode_without_accounts_never_reports_success(db, storage):
    job = await _ready_job(db, storage)

    final = await _service(db, storage, mock=False).publish_job(job.id, ["tiktok", "facebook"])

    assert final == JobStatus.FAILED
    rows = (await db.execute(select(Publication).where(Publication.job_id == job.id))).scalars().all()
    assert {p.status for p in rows} == {P.FAILED}
    assert all(p.error_code == "NOT_CONFIGURED" for p in rows)
    assert all(p.post_id is None and not p.is_mock for p in rows)


async def test_already_published_platform_is_not_reposted(db, storage, monkeypatch, no_sleep):
    job = await _ready_job(db, storage)
    tiktok = StubPublisher(Platform.TIKTOK, [PublishResult(status=P.PUBLISHED, post_id="tt-3")])
    monkeypatch.setattr(publish_service, "get_publisher", lambda settings, platform: tiktok)
    service = _service(db, storage)

    await service.publish_job(job.id, ["tiktok"])
    await service.publish_job(job.id, ["tiktok"])

    assert tiktok.calls == 1
