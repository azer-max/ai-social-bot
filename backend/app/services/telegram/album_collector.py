"""Debounced batch collector for Telegram images.

Telegram delivers each photo of an album as a separate update, and caps one
album (media_group_id) at 10 items, so 20 photos arrive as two albums. Items
are grouped per chat+user with a sliding window: every new item restarts the
window, and the batch flushes once no new item arrives for `window` seconds
(or `max_wait` elapses). The result is exactly one job per send.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class _Batch(Generic[T]):
    items: list[T] = field(default_factory=list)
    started: float = field(default_factory=time.monotonic)
    timer: asyncio.Task | None = None


class AlbumCollector(Generic[T]):
    def __init__(
        self,
        on_flush: Callable[[str, list[T]], Awaitable[None]],
        *,
        window: float = 2.5,
        max_wait: float = 60.0,
    ) -> None:
        self._on_flush = on_flush
        self.window = window
        self.max_wait = max_wait
        self._batches: dict[str, _Batch[T]] = {}
        self._lock = asyncio.Lock()

    @property
    def pending_keys(self) -> list[str]:
        return list(self._batches)

    async def add(self, key: str, item: T) -> int:
        async with self._lock:
            batch = self._batches.get(key)
            if batch is None:
                batch = _Batch()
                self._batches[key] = batch
            batch.items.append(item)
            if batch.timer is not None:
                batch.timer.cancel()
            elapsed = time.monotonic() - batch.started
            delay = max(0.0, min(self.window, self.max_wait - elapsed))
            batch.timer = asyncio.create_task(self._flush_later(key, delay))
            return len(batch.items)

    async def _flush_later(self, key: str, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        await self.flush(key)

    async def flush(self, key: str) -> None:
        async with self._lock:
            batch = self._batches.pop(key, None)
        if not batch or not batch.items:
            return
        try:
            await self._on_flush(key, batch.items)
        except Exception:
            logger.exception("Album flush failed for %s", key)

    async def flush_all(self) -> None:
        for key in list(self._batches):
            batch = self._batches.get(key)
            if batch and batch.timer:
                batch.timer.cancel()
            await self.flush(key)
