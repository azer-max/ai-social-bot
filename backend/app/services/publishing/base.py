"""Common publisher interface. Each platform publishes and reports independently."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from app.core.errors import ExternalAPIError
from app.models.enums import LogLevel, PublicationStatus


@dataclass
class AccountCredentials:
    platform: str
    external_id: str
    access_token: str
    name: str | None = None
    username: str | None = None
    refresh_token: str | None = None
    account_id: Any = None


@dataclass
class PublishRequest:
    video_path: Path | None
    video_size: int
    caption: str
    credentials: AccountCredentials | None
    privacy_level: str = "SELF_ONLY"
    mode: str = "direct"
    cover_timestamp_ms: int = 500
    # Photo posts: local files (uploaded by Facebook) and public URLs (pulled by TikTok).
    photo_paths: list[Path] = field(default_factory=list)
    photo_urls: list[str] = field(default_factory=list)


@dataclass
class PublishResult:
    status: PublicationStatus
    post_id: str | None = None
    external_id: str | None = None
    url: str | None = None
    message: str | None = None
    response: dict[str, Any] = field(default_factory=dict)
    is_mock: bool = False


class PublishLogger(Protocol):
    def __call__(
        self,
        step: str,
        message: str,
        *,
        level: LogLevel = LogLevel.INFO,
        http_status: int | None = None,
        response: dict[str, Any] | None = None,
    ) -> Awaitable[None]: ...


class SocialPublisher(ABC):
    platform: str
    is_mock: bool = False

    @abstractmethod
    async def publish(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        """Publish and return only what the API confirmed. Raise ExternalAPIError on failure."""

    async def publish_photos(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        """Photo post with the same contract as `publish`."""

        raise ExternalAPIError(f"{self.platform} photo posts are not supported", provider=self.platform, code="NOT_SUPPORTED")

    @abstractmethod
    async def test_connection(self, credentials: AccountCredentials) -> dict[str, Any]: ...
