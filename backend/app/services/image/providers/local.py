import asyncio

from app.services.ai.base import ImageInput, ImageResult
from app.services.image.providers.base import ImageAIProvider
from app.services.image.utils import local_enhance


class LocalImageProvider(ImageAIProvider):
    """Offline Pillow enhancement (auto-contrast, color, sharpening). No external API."""

    name = "local"

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        data = await asyncio.to_thread(local_enhance, image.data)
        return ImageResult(provider=self.name, model="pillow", data=data, mime_type="image/jpeg")
