"""Mock publisher. Only constructed when MOCK_EXTERNAL_APIS=true; results are flagged is_mock."""

import asyncio
import uuid
from typing import Any

from app.models.enums import LogLevel, PublicationStatus
from app.services.publishing.base import (
    AccountCredentials,
    PublishLogger,
    PublishRequest,
    PublishResult,
    SocialPublisher,
)


class MockPublisher(SocialPublisher):
    is_mock = True

    def __init__(self, platform: str) -> None:
        self.platform = platform

    async def publish(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        await log("mock", f"[MOCK] Simulating {self.platform} upload of {request.video_size} bytes", level=LogLevel.WARNING)
        await asyncio.sleep(1.0)
        post_id = f"mock-{uuid.uuid4().hex[:10]}"
        return PublishResult(
            status=PublicationStatus.PUBLISHED,
            post_id=post_id,
            external_id=post_id,
            url=None,
            message="MOCK MODE: nothing was actually published",
            response={"mock": True},
            is_mock=True,
        )

    async def publish_photos(self, request: PublishRequest, log: PublishLogger) -> PublishResult:
        await log("mock", f"[MOCK] Simulating {self.platform} photo post with {len(request.photo_paths)} photo(s)", level=LogLevel.WARNING)
        await asyncio.sleep(0.2)
        post_id = f"mock-{uuid.uuid4().hex[:10]}"
        return PublishResult(
            status=PublicationStatus.PUBLISHED,
            post_id=post_id,
            external_id=post_id,
            message="MOCK MODE: nothing was actually published",
            response={"mock": True, "photos": len(request.photo_paths)},
            is_mock=True,
        )

    async def test_connection(self, credentials: AccountCredentials) -> dict[str, Any]:
        return {"ok": True, "mock": True}
