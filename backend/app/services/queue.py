"""Enqueue background work on the ARQ/Redis queue."""

import uuid
from functools import lru_cache
from typing import Any

from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from app.config import get_settings

QUEUE_NAME = "studio:queue"


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


class QueueClient:
    def __init__(self) -> None:
        self._pool: ArqRedis | None = None

    async def pool(self) -> ArqRedis:
        if self._pool is None:
            self._pool = await create_pool(redis_settings(), default_queue_name=QUEUE_NAME)
        return self._pool

    async def enqueue(self, function: str, *args: Any, defer_by: float | None = None) -> str | None:
        pool = await self.pool()
        job = await pool.enqueue_job(
            function, *args, _job_id=f"{function}:{uuid.uuid4().hex}", _defer_by=defer_by, _queue_name=QUEUE_NAME
        )
        return job.job_id if job else None

    async def queued_count(self) -> int:
        pool = await self.pool()
        return int(await pool.zcard(QUEUE_NAME))

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None


@lru_cache
def get_queue() -> QueueClient:
    return QueueClient()


async def enqueue_pipeline(job_id: uuid.UUID, mode: str = "full") -> str | None:
    return await get_queue().enqueue("run_pipeline", str(job_id), mode)


async def enqueue_rerender(job_id: uuid.UUID, notify: bool = False) -> str | None:
    return await get_queue().enqueue("rerender_video", str(job_id), notify)


async def enqueue_publish(
    job_id: uuid.UUID, platforms: list[str], overrides: dict[str, str] | None = None, kind: str = "video"
) -> str | None:
    return await get_queue().enqueue("publish_job", str(job_id), platforms, overrides or {}, kind)
