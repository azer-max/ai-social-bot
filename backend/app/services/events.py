"""Real-time event bus over Redis pub/sub. Workers publish, the API streams to browsers."""

import json
import logging
from functools import lru_cache
from typing import Any

from redis.asyncio import Redis

from app.config import get_settings

logger = logging.getLogger(__name__)

EVENTS_CHANNEL = "studio:events"


class EventBus:
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: Redis | None = None

    def client(self) -> Redis:
        if self._client is None:
            self._client = Redis.from_url(self._redis_url, decode_responses=True)
        return self._client

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        message = json.dumps({"type": event_type, **payload}, default=str, ensure_ascii=False)
        try:
            await self.client().publish(EVENTS_CHANNEL, message)
        except Exception as exc:  # live updates are best-effort; DB stays the source of truth
            logger.warning("Event publish failed: %s", exc)


@lru_cache
def get_event_bus() -> EventBus:
    return EventBus(get_settings().redis_url)


async def publish_event(event_type: str, **payload: Any) -> None:
    await get_event_bus().publish(event_type, payload)
