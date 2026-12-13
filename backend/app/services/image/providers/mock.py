import asyncio

from app.services.ai.base import ImageInput, ImageResult
from app.services.image.providers.base import ImageAIProvider
from app.services.image.utils import local_enhance


class MockImageProvider(ImageAIProvider):
    """Used only when MOCK_EXTERNAL_APIS=true. Applies local enhancement and labels it mock."""

    name = "mock"
    is_mock = True

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        await asyncio.sleep(0.2)
        data = await asyncio.to_thread(local_enhance, image.data)
        return ImageResult(provider=self.name, model="mock", data=data, mime_type="image/jpeg", is_mock=True)
