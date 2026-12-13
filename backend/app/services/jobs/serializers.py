"""Build API response objects for jobs."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.caption import Caption
from app.models.enums import MediaType
from app.models.job import Job
from app.models.media import MediaFile
from app.models.music import MusicTrack
from app.schemas.job import (
    CaptionOut,
    JobDetail,
    JobSummary,
    PublicationOut,
    StepOut,
    TelegramMessageOut,
    VideoOut,
)


def _latest_publications(job: Job) -> dict:
    latest: dict = {}
    for pub in job.publications:
        if pub.platform not in latest or pub.created_at > latest[pub.platform].created_at:
            latest[pub.platform] = pub
    return latest


async def thumbnails_for(session: AsyncSession, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    if not job_ids:
        return {}
    rows = (
        await session.execute(
            select(MediaFile.job_id, MediaFile.thumbnail_id, MediaFile.type)
            .where(
                MediaFile.job_id.in_(job_ids),
                MediaFile.type.in_([MediaType.PROCESSED_IMAGE, MediaType.ORIGINAL_IMAGE]),
                MediaFile.thumbnail_id.is_not(None),
                MediaFile.is_deleted.is_(False),
            )
            .order_by(MediaFile.position, MediaFile.type.desc(), MediaFile.created_at.desc())
        )
    ).all()
    result: dict[uuid.UUID, uuid.UUID] = {}
    for job_id, thumb_id, _ in rows:
        result.setdefault(job_id, thumb_id)
    return result


def summarize(job: Job, thumbnail_id: uuid.UUID | None = None) -> JobSummary:
    summary = JobSummary.model_validate(job, from_attributes=True)
    summary.thumbnail_id = thumbnail_id
    summary.publication_status = {p: pub.status for p, pub in _latest_publications(job).items()}
    summary.step_status = {step.name: step.status for step in job.steps}
    return summary


async def job_detail(session: AsyncSession, job: Job) -> JobDetail:
    thumbs = await thumbnails_for(session, [job.id])
    base = summarize(job, thumbs.get(job.id))
    current_caption = next((c for c in job.captions if c.is_current), None)
    current_video = next((v for v in sorted(job.videos, key=lambda v: v.created_at, reverse=True) if v.is_current), None)
    versions = (await session.execute(select(func.count(Caption.id)).where(Caption.job_id == job.id))).scalar_one()
    track = await session.get(MusicTrack, job.music_track_id) if job.music_track_id else None

    publications = []
    for pub in sorted(job.publications, key=lambda p: p.created_at, reverse=True):
        await session.refresh(pub, ["logs"])
        publications.append(PublicationOut.model_validate(pub, from_attributes=True))

    return JobDetail(
        **base.model_dump(),
        telegram_chat_id=job.telegram_chat_id,
        telegram_user_id=job.telegram_user_id,
        media_group_id=job.media_group_id,
        analysis=job.analysis,
        music_track_id=job.music_track_id,
        music_track={"id": str(track.id), "title": track.title, "artist": track.artist, "mood": track.mood} if track else None,
        published_at=job.published_at,
        cancelled_at=job.cancelled_at,
        step_list=[StepOut.model_validate(s, from_attributes=True) for s in job.steps],
        caption=CaptionOut.model_validate(current_caption, from_attributes=True) if current_caption else None,
        caption_versions=versions,
        video=VideoOut.model_validate(current_video, from_attributes=True) if current_video else None,
        publication_list=publications,
        telegram_messages=[
            TelegramMessageOut.model_validate(m, from_attributes=True)
            for m in sorted(job.telegram_messages, key=lambda m: m.received_at)
        ],
    )
