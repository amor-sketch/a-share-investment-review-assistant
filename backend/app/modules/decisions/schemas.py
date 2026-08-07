from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.db.models import (
    ConfirmationDecision,
    PlanAction,
    PlanStatus,
    PlanVersionStatus,
    ReviewTaskStatus,
    TriggerKind,
    TriggerSource,
    TriggerStatus,
)
from app.modules.market.schemas import InstrumentResponse


class JudgmentDraftInput(BaseModel):
    thesis: str = Field(max_length=10000)
    evidence_for: str = Field(max_length=10000)
    evidence_against: str = Field(max_length=10000)
    invalidation_conditions: str = Field(max_length=10000)
    confidence: int | None = Field(default=None, ge=1, le=5)
    next_review_at: datetime | None = None


class JudgmentPublishInput(BaseModel):
    change_reason: str | None = Field(default=None, max_length=2000)


class JudgmentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_no: int
    thesis: str
    evidence_for: str
    evidence_against: str
    invalidation_conditions: str
    confidence: int
    next_review_at: datetime
    change_reason: str | None
    created_at: datetime


class JudgmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID
    thesis: str
    evidence_for: str
    evidence_against: str
    invalidation_conditions: str
    confidence: int | None
    next_review_at: datetime | None
    draft_version: int
    published_version_count: int
    last_published_draft_version: int
    updated_at: datetime
    versions: list[JudgmentVersionResponse]


class PlanVersionInput(BaseModel):
    action: PlanAction
    trigger_kind: TriggerKind
    trigger_price: Decimal | None = Field(default=None, gt=0)
    planned_quantity: Decimal | None = Field(default=None, gt=0)
    rationale: str = Field(min_length=1, max_length=10000)
    preconditions: str = Field(min_length=1, max_length=10000)
    risk_controls: str = Field(min_length=1, max_length=10000)
    valid_from: datetime
    valid_until: datetime
    change_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_plan(self) -> "PlanVersionInput":
        if self.valid_until <= self.valid_from:
            raise ValueError("计划失效时间必须晚于生效时间")
        if self.trigger_kind is not TriggerKind.MANUAL and self.trigger_price is None:
            raise ValueError("价格触发计划必须填写触发价格")
        return self


class PlanVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_no: int
    status: PlanVersionStatus
    action: PlanAction
    trigger_kind: TriggerKind
    trigger_price: Decimal | None
    planned_quantity: Decimal | None
    rationale: str
    preconditions: str
    risk_controls: str
    valid_from: datetime
    valid_until: datetime
    change_reason: str | None
    superseded_at: datetime | None
    created_at: datetime

    @field_serializer("trigger_price", "planned_quantity")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return format(value, "f") if value is not None else None


class PlanResponse(BaseModel):
    id: UUID
    instrument_id: UUID
    status: PlanStatus
    current_version: int
    created_at: datetime
    updated_at: datetime
    current: PlanVersionResponse
    versions: list[PlanVersionResponse]


class TriggerInput(BaseModel):
    observed_price: Decimal | None = Field(default=None, gt=0)


class TriggerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID
    plan_id: UUID
    plan_version_id: UUID
    source: TriggerSource
    status: TriggerStatus
    observed_price: Decimal | None
    triggered_at: datetime
    instrument: InstrumentResponse
    plan_version: PlanVersionResponse

    @field_serializer("observed_price")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return format(value, "f") if value is not None else None


class ConfirmationInput(BaseModel):
    decision: ConfirmationDecision
    checklist: dict[str, bool]
    note: str | None = Field(default=None, max_length=2000)


class ConfirmationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trigger_id: UUID
    decision: ConfirmationDecision
    checklist: dict[str, bool]
    note: str | None
    created_at: datetime


class ReviewTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID
    judgment_version_id: UUID
    status: ReviewTaskStatus
    due_at: datetime
    instrument: InstrumentResponse


class PendingInvestmentReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID
    cycle_no: int
    closed_at: datetime
    instrument: InstrumentResponse


class TodayResponse(BaseModel):
    review_tasks: list[ReviewTaskResponse]
    open_triggers: list[TriggerResponse]
    expiring_plans: list[PlanResponse]
    pending_investment_reviews: list[PendingInvestmentReviewResponse]
