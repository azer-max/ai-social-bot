import pytest
from sqlalchemy import select

from app.core.errors import ExternalAPIError, RetryableAPIError
from app.models.log import SystemLog
from app.services.ai import gemini_service
from app.services.ai.base import AIResult
from app.services.ai.gemini_service import GeminiService


class StubProvider:
    name = "gemini"
    is_mock = False

    def __init__(self, model, failures):
        self.model = model
        self.failures = list(failures)
        self.calls = 0

    async def generate_json(self, prompt, *, images=None, temperature=0.7):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return AIResult(provider="gemini", model=self.model, text="{}", data={"ok": True}, input_tokens=10, output_tokens=5)


def overloaded():
    return RetryableAPIError("Gemini API 503: high demand", provider="gemini", http_status=503)


@pytest.fixture
def providers(monkeypatch):
    registry = {}

    def fake_get_text_provider(settings=None, *, model=None):
        return registry[model]

    monkeypatch.setattr(gemini_service, "get_text_provider", fake_get_text_provider)
    return registry


async def test_falls_back_when_primary_is_overloaded(db, providers, no_sleep):
    primary = StubProvider("gemini-main", [overloaded()] * 3)
    providers["gemini-backup"] = StubProvider("gemini-backup", [])
    service = GeminiService(db, provider=primary, max_retries=2, fallback_models=["gemini-backup"])

    result = await service.test_prompt("hi", {})

    assert result.model == "gemini-backup"
    assert primary.calls == 3
    assert providers["gemini-backup"].calls == 1
    warning = (await db.execute(select(SystemLog).where(SystemLog.event == "prompt_test.fallback"))).scalar_one()
    assert "gemini-main unavailable" in warning.message and "gemini-backup" in warning.message


async def test_fails_when_every_model_is_overloaded(db, providers, no_sleep):
    primary = StubProvider("gemini-main", [overloaded()] * 2)
    providers["gemini-backup"] = StubProvider("gemini-backup", [overloaded()] * 2)
    service = GeminiService(db, provider=primary, max_retries=1, fallback_models=["gemini-backup"])

    with pytest.raises(ExternalAPIError) as info:
        await service.test_prompt("hi", {})

    assert info.value.http_status == 503
    assert primary.calls == 2 and providers["gemini-backup"].calls == 2


async def test_auth_errors_do_not_fall_back(db, providers, no_sleep):
    primary = StubProvider("gemini-main", [ExternalAPIError("API key invalid", provider="gemini", http_status=403)])
    providers["gemini-backup"] = StubProvider("gemini-backup", [])
    service = GeminiService(db, provider=primary, max_retries=2, fallback_models=["gemini-backup"])

    with pytest.raises(ExternalAPIError):
        await service.test_prompt("hi", {})

    assert providers["gemini-backup"].calls == 0
