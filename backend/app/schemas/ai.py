import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import PromptType
from app.schemas.common import ORMModel


class PromptOut(ORMModel):
    id: uuid.UUID
    name: str
    type: str
    prompt: str
    version: int
    active: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PromptCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: PromptType
    prompt: str = Field(min_length=10)
    notes: str | None = None
    activate: bool = False


class PromptUpdate(BaseModel):
    name: str | None = None
    prompt: str | None = None
    notes: str | None = None
    save_as_new_version: bool = True
    activate: bool = False


class PromptTest(BaseModel):
    prompt: str = Field(min_length=5)
    variables: dict[str, Any] = Field(default_factory=dict)
    job_id: uuid.UUID | None = None
    include_images: bool = False


class PromptTestResult(BaseModel):
    provider: str
    model: str
    output: dict[str, Any]
    input_tokens: int
    output_tokens: int
    is_mock: bool
    rendered_prompt: str


class GenerationOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None
    provider: str
    model: str
    request_type: str
    status: str
    prompt_version: int | None
    output: dict[str, Any] | None
    error: str | None
    duration_ms: int | None
    is_mock: bool
    created_at: datetime


class UsageSummary(BaseModel):
    today: dict[str, Any]
    month: dict[str, Any]
    by_provider: list[dict[str, Any]]
    by_job: list[dict[str, Any]]
    by_type: list[dict[str, Any]]
    daily: list[dict[str, Any]]
