"""Mock AI provider. Only constructed when MOCK_EXTERNAL_APIS=true."""

from typing import Any

from app.services.ai.base import AIResult, ImageInput, TextAIProvider


class MockAIProvider(TextAIProvider):
    name = "mock"
    is_mock = True

    async def generate_json(
        self,
        prompt: str,
        *,
        images: list[ImageInput] | None = None,
        model: str | None = None,
        temperature: float = 0.7,
    ) -> AIResult:
        lowered = prompt.lower()
        data: dict[str, Any]
        if "photo-editing instructions" in lowered:
            data = {
                "images": [
                    {"index": i + 1, "subject": "model", "scene": "[MOCK] person standing", "keep": "[MOCK] same outfit", "remove": "nothing"}
                    for i in range(len(images or []))
                ]
            }
        elif "music" in lowered and "track_id" in lowered:
            data = {"mood": "Cinematic", "track_id": None, "reason": "[MOCK] cinematic fits travel imagery"}
        elif "hashtag" in lowered and "hook" not in lowered:
            data = {"hashtags": ["#mock", "#fyp", "#اكسبلور", "#travel"]}
        elif "hook" in lowered and "caption" not in lowered:
            data = {"hook": "[MOCK] مش هتصدق المكان ده موجود في مصر!"}
        elif "caption" in lowered or "hook" in lowered:
            data = {
                "hook": "[MOCK] مش هتصدق المكان ده موجود في مصر!",
                "caption": "[MOCK] رحلة سريعة لأحلى مكان ممكن تزوره السنة دي.",
                "cta": "[MOCK] احفظ الفيديو وشاركه مع صحابك",
                "hashtags": ["#mock", "#fyp", "#اكسبلور", "#travel"],
                "tiktok_caption": "[MOCK] مكان لازم تزوره 🔥",
                "facebook_caption": "[MOCK] رحلة سريعة لأحلى مكان ممكن تزوره السنة دي.",
            }
        else:
            data = {
                "theme": "[MOCK] luxury travel",
                "subject": "scenic destination",
                "style": "bright, cinematic",
                "colors": ["turquoise", "sand", "white"],
                "location": "coastal resort",
                "product": None,
                "audience": "young travelers",
                "content_angle": "hidden destination",
                "tone": "exciting",
                "music_mood": "Cinematic",
            }
        return AIResult(
            provider=self.name,
            model="mock",
            text=str(data),
            data=data,
            input_tokens=len(prompt) // 4 + 258 * len(images or []),
            output_tokens=120,
            is_mock=True,
        )

    async def health_check(self) -> dict[str, Any]:
        return {"ok": True, "status": "MOCK", "model": "mock"}
