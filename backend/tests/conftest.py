"""Test setup: isolated SQLite database, temp storage and captured live events.

Environment variables must be set before any `app` module is imported because
settings and the database engine are created at import time.
"""

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="studio-tests-"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite+aiosqlite:///{_TMP / 'test.db'}",
        "REDIS_URL": "redis://127.0.0.1:6390/0",
        "STORAGE_ROOT": str(_TMP / "storage"),
        "AUDIO_ROOT": str(_TMP / "audio"),
        "MOCK_EXTERNAL_APIS": "true",
        # Batch tests opt in through runtime settings; the rest exercise the immediate path.
        "IMAGE_BATCH_MODE": "false",
        "TELEGRAM_BOT_TOKEN": "",
        "GEMINI_API_KEY": "",
        "SECRET_KEY": "test-secret-key-for-unit-tests-only-0123456789",
    }
)

import pytest  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.models import Base  # noqa: E402
from app.services import events  # noqa: E402
from app.services.storage import get_storage  # noqa: E402


@pytest.fixture(autouse=True)
def captured_events(monkeypatch):
    """Record live events instead of publishing them to Redis."""

    published: list[dict] = []

    async def fake_publish(self, event_type, payload):
        published.append({"type": event_type, **payload})

    monkeypatch.setattr(events.EventBus, "publish", fake_publish)
    return published


@pytest.fixture
async def db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def storage():
    return get_storage()


@pytest.fixture
def no_sleep(monkeypatch):
    """Make retry backoff instant while still recording the requested delays."""

    delays: list[float] = []

    async def fake_sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr("app.core.retry.asyncio.sleep", fake_sleep)
    return delays
