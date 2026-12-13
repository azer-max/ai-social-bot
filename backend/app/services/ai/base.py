"""AI provider interface for text/JSON generation and image editing."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ImageInput:
    data: bytes
    mime_type: str = "image/jpeg"


@dataclass
class AIResult:
    provider: str
    model: str
    text: str
    data: dict[str, Any] = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    is_mock: bool = False

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class ImageResult:
    provider: str
    model: str
    data: bytes
    mime_type: str
    input_tokens: int = 0
    output_tokens: int = 0
    is_mock: bool = False


class TextAIProvider(ABC):
    name: str
    is_mock: bool = False

    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        *,
        images: list[ImageInput] | None = None,
        model: str | None = None,
        temperature: float = 0.7,
    ) -> AIResult:
        """Return a parsed JSON object. Raise ExternalAPIError subclasses on failure."""

    @abstractmethod
    async def health_check(self) -> dict[str, Any]: ...
