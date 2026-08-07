from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.db.models import AiGenerationStatus


class AiSourceInput(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=500)
    url: HttpUrl | None = None
    published_at: date | None = None
    excerpt: str = Field(default="", max_length=4000)


class AiGenerateInput(BaseModel):
    instrument_id: UUID | None = None
    purpose: Literal["EVIDENCE_REVIEW", "REVIEW_DRAFT", "QUESTION_LIST"]
    prompt: str = Field(min_length=5, max_length=6000)
    source_context: list[AiSourceInput] = Field(default_factory=list, max_length=20)
    as_of: datetime
    knowledge_cutoff: date | None = None


class AiGenerationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    instrument_id: UUID | None
    purpose: str
    provider: str
    model: str
    model_version: str | None
    knowledge_cutoff: date | None
    as_of: datetime
    input_snapshot: dict[str, Any]
    output: dict[str, Any]
    sources: list[dict[str, str]]
    citations: list[dict[str, str]]
    status: AiGenerationStatus
    confirmed_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
