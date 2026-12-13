"""Publish a job to each selected platform independently.

One platform failing never blocks the other; the job ends PUBLISHED,
PARTIALLY_PUBLISHED or FAILED based on confirmed API results only.
"""

import time
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import AppError, ExternalAPIError, NotConfiguredError, RetryableAPIError
from app.core.retry import RetryExhausted, with_retry
from app.models.base import utcnow
from app.models.caption import Caption
from app.models.enums import (
    SUCCESSFUL_PUBLICATION_STATUSES,
    JobStatus,
    LogLevel,
    MediaType,
    Platform,
    PublicationStatus,
    PublishKind,
    StepName,
)
from app.models.job import Job
from app.models.media import MediaFile
from app.models.social import Publication, PublicationLog
from app.models.telegram import TelegramMessage
from app.models.video import Video
from app.services.events import publish_event
from app.services.jobs.job_service import get_job, set_status, track_step
from app.services.logging import log_event
from app.services.publishing.accounts import get_credentials, mark_account_error
from app.services.publishing.base import AccountCredentials, PublishRequest, SocialPublisher
from app.services.publishing.facebook import FacebookPublisher
from app.services.publishing.mock import MockPublisher
from app.services.publishing.public_links import public_photo_url
from app.services.publishing.tiktok import PHOTO_DOMAIN_CODE, PHOTO_DOMAIN_MESSAGE, TikTokPublisher
from app.services.settings_service import RuntimeSettings
from app.services.storage import StorageBackend

SERVICE_NAMES = {Platform.TIKTOK: "TikTokPublisher", Platform.FACEBOOK: "FacebookPublisher"}
STEP_FOR = {Platform.TIKTOK: StepName.PUBLISH_TIKTOK, Platform.FACEBOOK: StepName.PUBLISH_FACEBOOK}


def resolve_overall_status(statuses: list[str]) -> JobStatus:
    if not statuses:
        return JobStatus.FAILED
    ok = [s for s in statuses if s in SUCCESSFUL_PUBLICATION_STATUSES]
    if len(ok) == len(statuses):
        return JobStatus.PUBLISHED
    if ok:
        return JobStatus.PARTIALLY_PUBLISHED
    return JobStatus.FAILED


def build_post_text(caption: Caption | None, platform: Platform, override: str | None = None) -> str:
    if override:
        return override.strip()
    if caption is None:
        return ""
    tags = " ".join(caption.hashtags or [])
    if platform == Platform.TIKTOK:
        body = caption.tiktok_caption or caption.hook or caption.caption
        text = f"{body}\n\n{tags}".strip()
        return text[:2200]
    body = caption.facebook_caption or "\n\n".join(p for p in (caption.hook, caption.caption, caption.cta) if p)
    return f"{body}\n\n{tags}".strip()


def get_publisher(settings: Settings, platform: Platform) -> SocialPublisher:
    if settings.mock_external_apis:
        return MockPublisher(platform)
    if platform == Platform.TIKTOK:
        return TikTokPublisher()
    return FacebookPublisher(version=settings.graph_api_version)


async def current_video(session: AsyncSession, job_id: uuid.UUID) -> Video | None:
    return (
        await session.execute(
            select(Video).where(Video.job_id == job_id, Video.is_current.is_(True), Video.status == "READY").limit(1)
        )
    ).scalar_one_or_none()


async def current_caption(session: AsyncSession, job_id: uuid.UUID) -> Caption | None:
    return (
        await session.execute(select(Caption).where(Caption.job_id == job_id, Caption.is_current.is_(True)).limit(1))
    ).scalar_one_or_none()


@dataclass(frozen=True)
class PhotoRef:
    """Plain copy of a photo row: a failed platform rolls the session back and expires ORM objects."""

    id: uuid.UUID
    storage_path: str


async def job_photos(session: AsyncSession, job_id: uuid.UUID) -> list[PhotoRef]:
    """The newest processed photo per original when the job has processed photos, else the originals."""

    processed = (
        await session.execute(
            select(MediaFile)
            .where(MediaFile.job_id == job_id, MediaFile.type == MediaType.PROCESSED_IMAGE, MediaFile.is_deleted.is_(False))
            .order_by(MediaFile.position, MediaFile.created_at.desc())
        )
    ).scalars().all()
    if processed:
        newest: dict[uuid.UUID | None, MediaFile] = {}
        for item in processed:
            newest.setdefault(item.source_media_id or item.id, item)
        return [PhotoRef(m.id, m.storage_path) for m in sorted(newest.values(), key=lambda m: m.position)]
    originals = (
        await session.execute(
            select(MediaFile)
            .where(MediaFile.job_id == job_id, MediaFile.type == MediaType.ORIGINAL_IMAGE, MediaFile.is_deleted.is_(False))
            .order_by(MediaFile.position)
        )
    ).scalars().all()
    return [PhotoRef(m.id, m.storage_path) for m in originals]


async def telegram_caption(session: AsyncSession, job_id: uuid.UUID) -> str:
    text = (
        await session.execute(
            select(TelegramMessage.text)
            .where(TelegramMessage.job_id == job_id, TelegramMessage.direction == "IN", TelegramMessage.text.is_not(None))
            .order_by(TelegramMessage.telegram_message_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return (text or "").strip()


class PublishService:
    def __init__(self, session: AsyncSession, *, settings: Settings, runtime: RuntimeSettings, storage: StorageBackend) -> None:
        self.session = session
        self.settings = settings
        self.runtime = runtime
        self.storage = storage

    async def _publication(self, job: Job, platform: Platform, kind: PublishKind, video: Video | None) -> Publication:
        existing = (
            await self.session.execute(
                select(Publication)
                .where(Publication.job_id == job.id, Publication.platform == platform, Publication.kind == kind)
                .order_by(Publication.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        video_id = video.id if video else None
        if kind == PublishKind.VIDEO and existing and existing.status in SUCCESSFUL_PUBLICATION_STATUSES and existing.video_id == video_id:
            return existing
        if existing and existing.status not in SUCCESSFUL_PUBLICATION_STATUSES:
            existing.video_id = video_id
            return existing
        publication = Publication(job_id=job.id, platform=platform, kind=kind, video_id=video_id, status=PublicationStatus.PENDING)
        self.session.add(publication)
        await self.session.flush()
        return publication

    async def publish_platform(self, job: Job, platform: Platform, video: Video, text: str) -> Publication:
        return await self._publish(job, platform, PublishKind.VIDEO, text, video=video)

    async def publish_photos_platform(self, job: Job, platform: Platform, photos: list[PhotoRef], text: str) -> Publication:
        return await self._publish(job, platform, PublishKind.PHOTOS, text, photos=photos)

    async def _build_request(
        self, platform: Platform, kind: PublishKind, text: str, credentials: AccountCredentials | None, video: Video | None, photos: list[PhotoRef]
    ) -> PublishRequest:
        common = {
            "caption": text,
            "credentials": credentials,
            "privacy_level": self.runtime.tiktok_privacy_level,
            "mode": self.runtime.tiktok_post_mode if platform == Platform.TIKTOK else self.runtime.facebook_publish_mode,
        }
        if kind == PublishKind.VIDEO:
            video_media = await self.session.get(MediaFile, video.media_file_id) if video else None
            if video_media is None:
                raise AppError("Rendered video file record is missing")
            path = await self.storage.local_path(video_media.storage_path)
            return PublishRequest(video_path=path, video_size=path.stat().st_size, **common)
        if not photos:
            raise AppError("Job has no photos to publish")
        paths = [await self.storage.local_path(photo.storage_path) for photo in photos]
        urls: list[str] = []
        if platform == Platform.TIKTOK:
            urls = [url for photo in photos if (url := public_photo_url(self.settings, photo.id))]
        return PublishRequest(video_path=None, video_size=0, photo_paths=paths, photo_urls=urls, **common)

    async def _publish(
        self, job: Job, platform: Platform, kind: PublishKind, text: str, *, video: Video | None = None, photos: list[PhotoRef] | None = None
    ) -> Publication:
        publication = await self._publication(job, platform, kind, video)
        if publication.status in SUCCESSFUL_PUBLICATION_STATUSES:
            return publication

        service = SERVICE_NAMES[platform]
        publication_id = publication.id
        label = "photos" if kind == PublishKind.PHOTOS else "video"

        async def plog(step: str, message: str, *, level: LogLevel = LogLevel.INFO, http_status: int | None = None, response: dict[str, Any] | None = None) -> None:
            self.session.add(
                PublicationLog(
                    publication_id=publication_id,
                    job_id=job.id,
                    platform=platform,
                    step=step,
                    level=level,
                    message=message,
                    http_status=http_status,
                    response=response,
                )
            )
            await self.session.commit()
            await log_event(service=service, event=f"publish.{step}", message=message, level=level, job_id=job.id)

        publication.status = PublicationStatus.PUBLISHING
        publication.started_at = utcnow()
        publication.error = None
        publication.error_code = None
        publication.caption_used = text
        await self.session.commit()
        await publish_event("publication.updated", job_id=str(job.id), platform=platform, status=publication.status)
        await log_event(service=service, event="publish.started", message=f"Publishing {label} to {platform}", job_id=job.id)
        started = time.monotonic()
        account = None
        try:
            async with track_step(self.session, job, STEP_FOR[platform], service=service):
                publisher = get_publisher(self.settings, platform)
                credentials = None
                if not publisher.is_mock:
                    if kind == PublishKind.PHOTOS and platform == Platform.TIKTOK and not public_photo_url(self.settings, publication_id):
                        raise ExternalAPIError(PHOTO_DOMAIN_MESSAGE, provider=platform, code=PHOTO_DOMAIN_CODE)
                    credentials, account = await get_credentials(self.session, self.settings, platform)
                    configured = self.settings.tiktok_configured() if platform == Platform.TIKTOK else self.settings.facebook_configured()
                    if not configured:
                        raise NotConfiguredError(f"{platform} is NOT CONFIGURED: missing app credentials in backend/.env")
                    if credentials is None:
                        raise NotConfiguredError(f"{platform} account is not connected. Connect it in Social Accounts.")
                    publication.social_account_id = account.id if account else None
                request = await self._build_request(platform, kind, text, credentials, video, photos or [])
                send = publisher.publish_photos if kind == PublishKind.PHOTOS else publisher.publish

                async def attempt():
                    publication.attempts += 1
                    await self.session.commit()
                    return await send(request, plog)

                result, _ = await with_retry(
                    attempt,
                    max_retries=self.runtime.max_retries,
                    operation_name=f"{platform}.publish_{label}",
                    retry_on=(RetryableAPIError,),
                )
        except Exception as exc:  # one platform must never take down the other
            error = exc.last_error if isinstance(exc, RetryExhausted) else exc
            await self.session.refresh(publication)
            publication.status = PublicationStatus.FAILED
            publication.error = str(getattr(error, "message", None) or error)[:4000]
            publication.error_code = getattr(error, "code", "FAILED")
            if isinstance(error, ExternalAPIError):
                publication.response = error.response
                await mark_account_error(self.session, account, error)
            await self.session.commit()
            await plog("failed", f"{platform} {label} publishing failed: {publication.error}", level=LogLevel.ERROR)
            await publish_event("publication.updated", job_id=str(job.id), platform=platform, status=publication.status)
            return publication

        publication.status = result.status
        publication.post_id = result.post_id
        publication.external_id = result.external_id
        publication.url = result.url
        publication.is_mock = result.is_mock
        publication.response = result.response
        publication.error = result.message if result.is_mock else None
        publication.published_at = utcnow()
        await self.session.commit()
        await log_event(
            service=service,
            event="publish.completed",
            message=f"{platform} {label} {result.status.lower()}" + (f" (post {result.post_id})" if result.post_id else "") + (" [MOCK]" if result.is_mock else ""),
            level=LogLevel.SUCCESS,
            job_id=job.id,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        await publish_event("publication.updated", job_id=str(job.id), platform=platform, status=publication.status)
        return publication

    async def publish_job(self, job_id: uuid.UUID, platforms: list[str], overrides: dict[str, str] | None = None) -> JobStatus:
        overrides = overrides or {}
        job = await get_job(self.session, job_id)
        video = await current_video(self.session, job.id)
        if video is None:
            raise AppError("Job has no rendered video to publish")
        caption = await current_caption(self.session, job.id)
        texts = {name: build_post_text(caption, Platform(name), overrides.get(name)) for name in platforms}
        video_id = video.id
        started = time.monotonic()
        await set_status(self.session, job, JobStatus.PUBLISHING, message=f"Publishing to {', '.join(platforms)}")

        for name in platforms:
            # A failed platform rolls the session back, which expires loaded objects.
            await self.session.refresh(video)
            await self.publish_platform(job, Platform(name), video, texts[name])

        rows = (
            await self.session.execute(select(Publication).where(Publication.job_id == job.id, Publication.video_id == video_id))
        ).scalars().all()
        return await self._finish(job, rows, started)

    async def publish_photos_job(self, job_id: uuid.UUID, platforms: list[str], overrides: dict[str, str] | None = None) -> JobStatus:
        overrides = overrides or {}
        job = await get_job(self.session, job_id)
        photos = await job_photos(self.session, job.id)
        if not photos:
            raise AppError("Job has no photos to publish")
        caption = await current_caption(self.session, job.id)
        fallback = await telegram_caption(self.session, job.id)
        texts = {name: build_post_text(caption, Platform(name), overrides.get(name)) or fallback for name in platforms}
        started = time.monotonic()
        await set_status(self.session, job, JobStatus.PUBLISHING, message=f"Publishing {len(photos)} photo(s) to {', '.join(platforms)}")

        for name in platforms:
            await self.publish_photos_platform(job, Platform(name), photos, texts[name])

        rows = (
            await self.session.execute(
                select(Publication).where(Publication.job_id == job.id, Publication.kind == PublishKind.PHOTOS, Publication.platform.in_(platforms))
            )
        ).scalars().all()
        return await self._finish(job, rows, started)

    async def _finish(self, job: Job, rows: list[Publication], started: float) -> JobStatus:
        latest: dict[str, Publication] = {}
        for row in rows:
            if row.platform not in latest or row.created_at > latest[row.platform].created_at:
                latest[row.platform] = row
        overall = resolve_overall_status([p.status for p in latest.values()])
        await self.session.refresh(job)
        job.publishing_seconds = round(time.monotonic() - started, 2)
        failures = [f"{p.platform}: {p.error}" for p in latest.values() if p.status == PublicationStatus.FAILED]
        job.error_message = "; ".join(failures) or None
        await set_status(self.session, job, overall, progress=100, message={
            JobStatus.PUBLISHED: "Published",
            JobStatus.PARTIALLY_PUBLISHED: "Partially published",
            JobStatus.FAILED: "Publishing failed",
        }[overall])
        await log_event(
            service="PublishService",
            event="publish.finished",
            message=f"Publishing finished: {overall}",
            level=LogLevel.SUCCESS if overall == JobStatus.PUBLISHED else LogLevel.WARNING if overall == JobStatus.PARTIALLY_PUBLISHED else LogLevel.ERROR,
            job_id=job.id,
            details={p.platform: p.status for p in latest.values()},
        )
        return overall
