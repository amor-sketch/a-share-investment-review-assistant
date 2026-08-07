from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.db.models import InvestmentCycleStatus, ReviewStatus
from app.modules.market.schemas import InstrumentResponse


class ReviewDraftInput(BaseModel):
    plan_adherence: int | None = Field(default=None, ge=1, le=5)
    outcome_summary: str = Field(max_length=10000)
    what_worked: str = Field(max_length=10000)
    what_failed: str = Field(max_length=10000)
    lessons: str = Field(max_length=10000)
    next_rules: list[str] = Field(default_factory=list, max_length=20)


class ReviewPublishInput(BaseModel):
    change_reason: str | None = Field(default=None, max_length=2000)


class ReviewVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_no: int
    plan_adherence: int
    outcome_summary: str
    what_worked: str
    what_failed: str
    lessons: str
    next_rules: list[str]
    change_reason: str | None
    created_at: datetime


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    cycle_id: UUID
    status: ReviewStatus
    plan_adherence: int | None
    outcome_summary: str
    what_worked: str
    what_failed: str
    lessons: str
    next_rules: list[str]
    draft_version: int
    published_version_count: int
    last_published_draft_version: int
    updated_at: datetime
    versions: list[ReviewVersionResponse] = Field(default_factory=list)


class CycleTradeResponse(BaseModel):
    trade_id: UUID
    executed_at: datetime


class CycleResponse(BaseModel):
    id: UUID
    account_id: UUID
    instrument_id: UUID
    cycle_no: int
    status: InvestmentCycleStatus
    opened_at: datetime
    closed_at: datetime | None
    opening_trade_id: UUID
    closing_trade_id: UUID | None
    invested_cost: Decimal
    realized_pnl: Decimal
    dividend_income: Decimal
    version: int
    instrument: InstrumentResponse
    trades: list[CycleTradeResponse]
    review: ReviewResponse | None

    @field_serializer("invested_cost", "realized_pnl", "dividend_income")
    def serialize_decimal(self, value: Decimal) -> str:
        return format(value, "f")


class TimelineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID
    cycle_id: UUID | None
    source_type: str
    source_id: UUID
    occurred_at: datetime
    title: str
    summary: str | None
