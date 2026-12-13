import hmac
import uuid

from fastapi import APIRouter, Header, Query, Request
from sqlalchemy import func, select

from app.api.deps import DB, AppSettings, CurrentUser
from app.core.errors import AppError, AuthError
from app.models.job import Job
from app.models.telegram import TelegramMessage
from app.schemas.common import Page
from app.schemas.job import TelegramMessageOut

router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.get("/messages", response_model=Page[TelegramMessageOut])
async def messages(
    db: DB,
    _: CurrentUser,
    job_id: uuid.UUID | None = None,
    direction: str | None = None,
    chat_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> Page[TelegramMessageOut]:
    query = select(TelegramMessage)
    count = select(func.count(TelegramMessage.id))
    for condition in (
        TelegramMessage.job_id == job_id if job_id else None,
        TelegramMessage.direction == direction if direction else None,
        TelegramMessage.telegram_chat_id == chat_id if chat_id else None,
    ):
        if condition is not None:
            query, count = query.where(condition), count.where(condition)
    total = (await db.execute(count)).scalar_one()
    rows = (await db.execute(query.order_by(TelegramMessage.received_at.desc()).offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return Page(items=[TelegramMessageOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/summary")
async def summary(db: DB, settings: AppSettings, request: Request, _: CurrentUser) -> dict:
    incoming = (await db.execute(select(func.count(TelegramMessage.id)).where(TelegramMessage.direction == "IN"))).scalar_one()
    outgoing = (await db.execute(select(func.count(TelegramMessage.id)).where(TelegramMessage.direction == "OUT"))).scalar_one()
    groups = (await db.execute(select(func.count(func.distinct(TelegramMessage.media_group_id))))).scalar_one()
    chats = (await db.execute(select(func.count(func.distinct(TelegramMessage.telegram_chat_id))))).scalar_one()
    jobs = (await db.execute(select(func.count(Job.id)).where(Job.source == "TELEGRAM"))).scalar_one()
    bot = getattr(request.app.state, "telegram_bot", None)
    return {
        "configured": settings.telegram_configured(),
        "running": bot is not None,
        "mode": settings.telegram_mode,
        "album_window_seconds": settings.album_window_seconds,
        "allowed_users": sorted(settings.allowed_telegram_users),
        "incoming_messages": incoming,
        "outgoing_messages": outgoing,
        "media_groups": groups,
        "chats": chats,
        "jobs": jobs,
        "pending_batches": len(bot.collector.pending_keys) if bot else 0,
    }


@router.post("/webhook")
async def webhook(
    request: Request,
    settings: AppSettings,
    x_telegram_bot_api_secret_token: str | None = Header(None),
) -> dict:
    if settings.telegram_mode != "webhook":
        raise AppError("Webhook mode is disabled (TELEGRAM_MODE=polling)")
    if settings.telegram_webhook_secret and not hmac.compare_digest(
        x_telegram_bot_api_secret_token or "", settings.telegram_webhook_secret
    ):
        raise AuthError("Invalid Telegram webhook secret")
    bot = getattr(request.app.state, "telegram_bot", None)
    if bot is None:
        raise AppError("Telegram bot is not running")
    await bot.process_webhook(await request.json())
    return {"ok": True}
