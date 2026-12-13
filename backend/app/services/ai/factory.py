"""Select the configured text AI provider."""

from app.config import Settings, get_settings
from app.core.errors import NotConfiguredError
from app.services.ai.base import TextAIProvider
from app.services.ai.gemini import GeminiProvider
from app.services.ai.mock import MockAIProvider


def get_text_provider(settings: Settings | None = None, *, model: str | None = None) -> TextAIProvider:
    settings = settings or get_settings()
    if settings.mock_external_apis:
        return MockAIProvider()
    if not settings.gemini_configured():
        raise NotConfiguredError("Gemini is NOT CONFIGURED: set GEMINI_API_KEY in backend/.env")
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=model or settings.gemini_model,
        image_model=settings.gemini_image_model,
        timeout_seconds=settings.gemini_timeout_seconds,
    )


def estimate_cost(settings: Settings, input_tokens: int, output_tokens: int, images_out: int = 0) -> float:
    return round(
        input_tokens / 1_000_000 * settings.gemini_input_cost_per_million
        + output_tokens / 1_000_000 * settings.gemini_output_cost_per_million
        + images_out * settings.gemini_image_output_cost_per_image,
        6,
    )
