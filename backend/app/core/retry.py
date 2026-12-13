"""Bounded retries with exponential backoff. Never retries forever."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)


class RetryExhausted(Exception):
    def __init__(self, message: str, *, attempts: int, last_error: Exception) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.last_error = last_error


async def with_retry(
    operation: Callable[[], Awaitable],
    *,
    max_retries: int,
    base_delay: float = 0.8,
    operation_name: str = "operation",
    retry_on: tuple[type[Exception], ...] = (Exception,),
) -> tuple[object, int]:
    """Return (result, retries_used); retries_used is 0 when the first try succeeds."""

    attempt = 0
    while True:
        try:
            result = await operation()
            return result, attempt
        except retry_on as exc:
            if attempt >= max_retries:
                raise RetryExhausted(
                    f"{operation_name} failed after {attempt + 1} attempts: {exc}",
                    attempts=attempt + 1,
                    last_error=exc,
                ) from exc
            delay = base_delay * (2**attempt)
            logger.warning(
                "%s failed (attempt %s/%s): %s. Retrying in %.1fs",
                operation_name,
                attempt + 1,
                max_retries + 1,
                exc,
                delay,
            )
            attempt += 1
            await asyncio.sleep(delay)
