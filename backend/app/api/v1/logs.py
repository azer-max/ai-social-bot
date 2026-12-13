import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Query
from sqlalchemy import distinct, func, or_, select

from app.api.deps import DB, CurrentUser
from app.models.job import Job
from app.models.log import SystemLog
from app.models.social import Publication, PublicationLog
from app.schemas.common import Page
from app.schemas.job import PublicationHistoryOut, PublicationLogOut
from app.schemas.log import LogOut

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get("", response_model=Page[LogOut])
async def list_logs(
    db: DB,
    _: CurrentUser,
    job_id: uuid.UUID | None = None,
    job_number: int | None = None,
    service: str | None = None,
    level: str | None = None,
    status: str | None = Query(None, description="Job status filter"),
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
) -> Page[LogOut]:
    query = select(SystemLog, Job.number).outerjoin(Job, Job.id == SystemLog.job_id)
    count = select(func.count(SystemLog.id)).outerjoin(Job, Job.id == SystemLog.job_id)
    conditions = []
    if job_id:
        conditions.append(SystemLog.job_id == job_id)
    if job_number:
        conditions.append(Job.number == job_number)
    if service:
        conditions.append(SystemLog.service == service)
    if level:
        conditions.append(SystemLog.level.in_(level.split(",")))
    if status:
        conditions.append(Job.status == status)
    if date_from:
        conditions.append(SystemLog.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        conditions.append(SystemLog.created_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc))
    if search:
        conditions.append(or_(SystemLog.message.ilike(f"%{search}%"), SystemLog.event.ilike(f"%{search}%")))
    for condition in conditions:
        query, count = query.where(condition), count.where(condition)
    total = (await db.execute(count)).scalar_one()
    rows = (await db.execute(query.order_by(SystemLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    items = []
    for log, number in rows:
        item = LogOut.model_validate(log)
        item.job_number = number
        items.append(item)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/services")
async def services(db: DB, _: CurrentUser) -> list[str]:
    return sorted((await db.execute(select(distinct(SystemLog.service)))).scalars().all())


@router.get("/publications", response_model=list[PublicationLogOut])
async def publication_logs(
    db: DB,
    _: CurrentUser,
    job_id: uuid.UUID | None = None,
    platform: str | None = None,
    limit: int = Query(200, le=1000),
) -> list[PublicationLog]:
    query = select(PublicationLog).order_by(PublicationLog.created_at.desc()).limit(limit)
    if job_id:
        query = query.where(PublicationLog.job_id == job_id)
    if platform:
        query = query.where(PublicationLog.platform == platform)
    return list((await db.execute(query)).scalars())


@router.get("/publication-history", response_model=Page[PublicationHistoryOut])
async def publication_history(
    db: DB,
    _: CurrentUser,
    platform: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> Page[PublicationHistoryOut]:
    query = select(Publication, Job.number).join(Job, Job.id == Publication.job_id)
    count = select(func.count(Publication.id))
    if platform:
        query, count = query.where(Publication.platform == platform), count.where(Publication.platform == platform)
    if status:
        statuses = status.split(",")
        query, count = query.where(Publication.status.in_(statuses)), count.where(Publication.status.in_(statuses))
    total = (await db.execute(count)).scalar_one()
    rows = (await db.execute(query.order_by(Publication.created_at.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    items = []
    for publication, number in rows:
        item = PublicationHistoryOut.model_validate(publication)
        item.job_number = number
        items.append(item)
    return Page(items=items, total=total, page=page, page_size=page_size)
