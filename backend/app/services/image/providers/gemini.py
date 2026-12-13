from app.services.ai.base import ImageInput, ImageResult
from app.services.ai.gemini import GeminiProvider
from app.services.image.providers.base import ImageAIProvider


class GeminiImageProvider(ImageAIProvider):
    name = "gemini"

    def __init__(self, client: GeminiProvider, *, model: str, cost_per_image: float) -> None:
        self.client = client
        self.model = model
        self.cost_per_image = cost_per_image

    async def process_image(self, image: ImageInput, *, prompt: str) -> ImageResult:
        return await self.client.edit_image(prompt, image, model=self.model)
