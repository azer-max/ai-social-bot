import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ORMModel


class LogOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None
    level: str
    service: str
    event: str
    message: str
    details: dict[str, Any] | None = Field(default=None, serialization_alias="metadata")
    duration_ms: int | None
    created_at: datetime
    job_number: int | None = None
