import pytest

from app.core.errors import ExternalAPIError, RetryableAPIError
from app.core.retry import RetryExhausted, with_retry


def flaky(failures: int, error: Exception, result="ok"):
    calls = {"n": 0}

    async def operation():
        calls["n"] += 1
        if calls["n"] <= failures:
            raise error
        return result

    return operation, calls


async def test_first_try_success_reports_zero_retries(no_sleep):
    operation, calls = flaky(0, RetryableAPIError("x", provider="test"))
    result, retries = await with_retry(operation, max_retries=3, operation_name="op")
    assert (result, retries, calls["n"]) == ("ok", 0, 1)
    assert no_sleep == []


async def test_recovers_after_transient_failures_with_backoff(no_sleep):
    operation, calls = flaky(2, RetryableAPIError("rate limited", provider="test"))
    result, retries = await with_retry(operation, max_retries=3, operation_name="op", retry_on=(RetryableAPIError,))
    assert (result, retries, calls["n"]) == ("ok", 2, 3)
    assert len(no_sleep) == 2
    assert no_sleep[1] > no_sleep[0]


async def test_exhausted_retries_raise_with_last_error(no_sleep):
    error = RetryableAPIError("still down", provider="test")
    operation, calls = flaky(10, error)
    with pytest.raises(RetryExhausted) as info:
        await with_retry(operation, max_retries=2, operation_name="op", retry_on=(RetryableAPIError,))
    assert calls["n"] == 3
    assert info.value.attempts == 3
    assert info.value.last_error is error


async def test_non_retryable_errors_fail_immediately(no_sleep):
    operation, calls = flaky(5, ExternalAPIError("invalid token", provider="test", code="TOKEN_EXPIRED"))
    with pytest.raises(ExternalAPIError):
        await with_retry(operation, max_retries=3, operation_name="op", retry_on=(RetryableAPIError,))
    assert calls["n"] == 1
    assert no_sleep == []
