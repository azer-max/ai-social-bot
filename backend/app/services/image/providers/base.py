"""Image AI provider interface. Add a provider by subclassing ImageAIProvider."""

from abc import ABC, abstractmethod

from app.services.ai.base import ImageInput, ImageResult


class ImageAIProvider(ABC):
    name: str
    is_mock: bool = False
    cost_per_image: float = 0.0

    @abstractmethod
    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        """Return an enhanced copy of the image. Never mutates the original."""
