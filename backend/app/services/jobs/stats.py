"""Dashboard home aggregates (computed in Python for database portability)."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import APIUsage
from app.models.enums import ACTIVE_JOB_STATUSES, JobStatus, PublicationStatus
from app.models.job import Job
from app.models.social import Publication
from app.models.telegram import TelegramMessage


def _day(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).date().isoformat()


def _days(n: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


async def dashboard_counts(session: AsyncSession) -> dict[str, int]:
    rows = (await session.execute(select(Job.status, func.count(Job.id)).group_by(Job.status))).all()
    by_status = {status: count for status, count in rows}
    start_today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today = (await session.execute(select(func.count(Job.id)).where(Job.created_at >= start_today))).scalar_one()
    pub_rows = (
        await session.execute(
            select(Publication.platform, func.count(Publication.id))
            .where(Publication.status.in_([PublicationStatus.PUBLISHED, PublicationStatus.DRAFT_SENT]))
            .group_by(Publication.platform)
        )
    ).all()
    pubs = {platform: count for platform, count in pub_rows}
    telegram = (
        await session.execute(select(func.count(TelegramMessage.id)).where(TelegramMessage.direction == "IN"))
    ).scalar_one()
    return {
        "total_jobs": sum(by_status.values()),
        "today_jobs": today,
        "processing": sum(by_status.get(s, 0) for s in ACTIVE_JOB_STATUSES) + by_status.get(JobStatus.RECEIVED, 0),
        "ready_for_review": by_status.get(JobStatus.READY_FOR_REVIEW, 0),
        "published": by_status.get(JobStatus.PUBLISHED, 0),
        "partially_published": by_status.get(JobStatus.PARTIALLY_PUBLISHED, 0),
        "failed": by_status.get(JobStatus.FAILED, 0),
        "tiktok_published": pubs.get("tiktok", 0),
        "facebook_published": pubs.get("facebook", 0),
        "telegram_received": telegram,
    }


async def dashboard_series(session: AsyncSession, days: int = 14) -> dict[str, list[dict[str, Any]]]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    labels = _days(days)

    jobs = (await session.execute(select(Job.created_at, Job.processing_seconds).where(Job.created_at >= since))).all()
    per_day: dict[str, int] = defaultdict(int)
    proc: dict[str, list[float]] = defaultdict(list)
    for created, seconds in jobs:
        per_day[_day(created)] += 1
        if seconds:
            proc[_day(created)].append(seconds)

    pubs = (
        await session.execute(select(Publication.created_at, Publication.status).where(Publication.created_at >= since))
    ).all()
    success: dict[str, int] = defaultdict(int)
    failed: dict[str, int] = defaultdict(int)
    for created, status in pubs:
        if status in (PublicationStatus.PUBLISHED, PublicationStatus.DRAFT_SENT):
            success[_day(created)] += 1
        elif status == PublicationStatus.FAILED:
            failed[_day(created)] += 1

    usage = (
        await session.execute(
            select(APIUsage.created_at, APIUsage.total_tokens, APIUsage.estimated_cost).where(APIUsage.created_at >= since)
        )
    ).all()
    tokens: dict[str, int] = defaultdict(int)
    cost: dict[str, float] = defaultdict(float)
    for created, total, est in usage:
        tokens[_day(created)] += total or 0
        cost[_day(created)] += est or 0.0

    return {
        "jobs_per_day": [{"date": d, "value": per_day[d]} for d in labels],
        "publishing_success": [
            {
                "date": d,
                "success": success[d],
                "failed": failed[d],
                "rate": round(100 * success[d] / (success[d] + failed[d]), 1) if (success[d] + failed[d]) else None,
            }
            for d in labels
        ],
        "ai_usage": [{"date": d, "tokens": tokens[d], "cost": round(cost[d], 4)} for d in labels],
        "processing_time": [
            {"date": d, "value": round(sum(proc[d]) / len(proc[d]), 1) if proc[d] else None} for d in labels
        ],
    }
