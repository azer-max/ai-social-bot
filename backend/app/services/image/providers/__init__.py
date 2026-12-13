from app.config import Settings
from app.core.errors import NotConfiguredError
from app.services.ai.gemini import GeminiProvider
from app.services.image.providers.base import ImageAIProvider
from app.services.image.providers.fal import FalImageProvider
from app.services.image.providers.gemini import GeminiImageProvider
from app.services.image.providers.local import LocalImageProvider
from app.services.image.providers.mock import MockImageProvider
from app.services.image.providers.replicate import ReplicateImageProvider


def get_image_provider(settings: Settings, name: str, *, gemini_image_model: str | None = None) -> ImageAIProvider:
    if settings.mock_external_apis and name != "local":
        return MockImageProvider()
    if name == "local":
        return LocalImageProvider()
    if name == "fal":
        return FalImageProvider(api_key=settings.fal_api_key, model=settings.fal_model)
    if name == "replicate":
        return ReplicateImageProvider(api_token=settings.replicate_api_token, model=settings.replicate_model)
    if name == "gemini":
        if not settings.gemini_configured():
            raise NotConfiguredError("Gemini is NOT CONFIGURED: set GEMINI_API_KEY in backend/.env")
        model = gemini_image_model or settings.gemini_image_model
        client = GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            image_model=model,
            timeout_seconds=settings.gemini_timeout_seconds,
        )
        return GeminiImageProvider(client, model=model, cost_per_image=settings.gemini_image_output_cost_per_image)
    raise NotConfiguredError(f"Unknown image provider: {name}")


__all__ = ["ImageAIProvider", "get_image_provider"]
