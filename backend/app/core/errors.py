"""Application errors that map to API responses."""


class AppError(Exception):
    def __init__(self, message: str, *, code: str = "error", status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class NotFoundError(AppError):
    def __init__(self, message: str = "Not found") -> None:
        super().__init__(message, code="not_found", status=404)


class AuthError(AppError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message, code="unauthorized", status=401)


class NotConfiguredError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="NOT_CONFIGURED", status=409)


class ExternalAPIError(AppError):
    """A provider returned an error. `code` is safe to show in the dashboard."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        code: str = "FAILED",
        http_status: int | None = None,
        response: dict | None = None,
    ) -> None:
        super().__init__(message, code=code, status=502)
        self.provider = provider
        self.http_status = http_status
        self.response = response


class PermissionAPIError(ExternalAPIError):
    def __init__(self, message: str, *, provider: str, **kwargs) -> None:
        kwargs.setdefault("code", "PERMISSION_ERROR")
        super().__init__(message, provider=provider, **kwargs)


class TokenExpiredError(ExternalAPIError):
    def __init__(self, message: str, *, provider: str, **kwargs) -> None:
        kwargs.setdefault("code", "TOKEN_EXPIRED")
        super().__init__(message, provider=provider, **kwargs)


class RetryableAPIError(ExternalAPIError):
    """Transient failure (rate limit, 5xx, timeout). Safe to retry with backoff."""

    def __init__(self, message: str, *, provider: str, **kwargs) -> None:
        kwargs.setdefault("code", "TRANSIENT_ERROR")
        super().__init__(message, provider=provider, **kwargs)
