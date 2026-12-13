"""Operation log. Every pipeline action writes a row to system_logs.

Logs use their own short-lived session so they survive a rollback of the
operation they describe.
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import LogLevel
from app.models.log import SystemLog
from app.services.events import publish_event

logger = logging.getLogger("studio")

_PY_LEVELS = {
    LogLevel.DEBUG: logging.DEBUG,
    LogLevel.INFO: logging.INFO,
    LogLevel.SUCCESS: logging.INFO,
    LogLevel.WARNING: logging.WARNING,
    LogLevel.ERROR: logging.ERROR,
}


def _default_session_factory() -> Callable[[], AsyncSession]:
    from app.database import SessionLocal

    return SessionLocal


async def log_event(
    *,
    service: str,
    event: str,
    message: str,
    level: LogLevel = LogLevel.INFO,
    job_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    duration_ms: int | None = None,
    session_factory: Callable[[], AsyncSession] | None = None,
) -> None:
    logger.log(
        _PY_LEVELS.get(level, logging.INFO),
        message,
        extra={"job_id": job_id, "service": service, "event": event},
    )
    factory = session_factory or _default_session_factory()
    entry = SystemLog(
        job_id=job_id,
        level=level,
        service=service,
        event=event,
        message=message,
        details=details,
        duration_ms=duration_ms,
    )
    try:
        async with factory() as session:
            session.add(entry)
            await session.commit()
    except Exception as exc:
        logger.error("Failed to persist log entry %s: %s", event, exc)
        return

    await publish_event(
        "log.created",
        id=str(entry.id),
        job_id=str(job_id) if job_id else None,
        level=level,
        service=service,
        event=event,
        message=message,
        created_at=entry.created_at.isoformat() if entry.created_at else None,
    )
