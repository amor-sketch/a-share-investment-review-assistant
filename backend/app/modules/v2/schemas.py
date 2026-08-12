from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.db.models import (
    DailyTaskStatus,
    OperatingReviewPeriod,
    OpportunityStatus,
    OpportunityTrack,
    PlanAction,
    PortfolioRole,
    PositionPlanLevelStatus,
)


class DecimalModel(BaseModel):
    @field_serializer("*", check_fields=False)
    def decimal_as_string(self, value: object) -> object:
        return format(value, "f") if isinstance(value, Decimal) else value


class InstrumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    canonical_code: str
    name: str
    security_type: str
    board: str
    is_st: bool


class DossierInstrumentSummary(InstrumentSummary):
    exchange: str


class DossierListItem(DecimalModel):
    instrument: DossierInstrumentSummary
    is_held: bool
    quantity: Decimal
    total_cost: Decimal
    market_value: Decimal | None
    unrealized_pnl: Decimal | None
    holding_return: Decimal | None
    latest_price: Decimal | None
    market_date: date | None
    quote_at: datetime | None = None
    quote_status: str = "MISSING"
    quote_fallback: bool = True
    portfolio_role: PortfolioRole | None
    judgment_status: str | None
    valuation_status: str | None
    position_plan_version: int | None
    watchlisted: bool
    opportunity_status: OpportunityStatus | None
    record_types: list[str]
    memory_note_count: int
    last_activity_at: datetime


class DossierListResponse(BaseModel):
    held_count: int
    other_count: int
    items: list[DossierListItem]
    next_cursor: str | None


class OpportunityCreate(BaseModel):
    instrument_id: UUID
    status: OpportunityStatus = OpportunityStatus.INBOX
    track_type: OpportunityTrack = OpportunityTrack.LONG_TERM
    target_buy_price: Decimal | None = Field(default=None, gt=0)
    priority: int = Field(default=3, ge=1, le=5)
    research_reason: str = Field(default="", max_length=5000)
    next_action: str = Field(default="", max_length=2000)
    review_at: datetime | None = None
    tags: list[str] = Field(default_factory=list, max_length=30)


class OpportunityUpdate(BaseModel):
    status: OpportunityStatus
    track_type: OpportunityTrack
    target_buy_price: Decimal | None = Field(default=None, gt=0)
    priority: int = Field(ge=1, le=5)
    research_reason: str = Field(max_length=5000)
    next_action: str = Field(max_length=2000)
    review_at: datetime | None = None
    tags: list[str] = Field(default_factory=list, max_length=30)
    version: int = Field(ge=1)
    change_reason: str | None = Field(default=None, max_length=2000)


class OpportunityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: OpportunityStatus
    track_type: OpportunityTrack
    target_buy_price: Decimal | None
    priority: int
    research_reason: str
    next_action: str
    review_at: datetime | None
    tags: list[str]
    version: int
    created_at: datetime
    updated_at: datetime
    instrument: InstrumentSummary

    @field_serializer("target_buy_price")
    def target_price_as_string(self, value: Decimal | None) -> str | None:
        return format(value, "f") if value is not None else None


class ValuationDraft(BaseModel):
    bear_price: Decimal = Field(gt=0)
    base_price: Decimal = Field(gt=0)
    bull_price: Decimal = Field(gt=0)
    rationale: str = Field(min_length=1, max_length=10000)
    source_note: str = Field(default="", max_length=5000)
    valid_until: datetime

    @model_validator(mode="after")
    def ordered_prices(self) -> "ValuationDraft":
        if not self.bear_price < self.base_price < self.bull_price:
            raise ValueError("估值必须满足 Bear < Base < Bull")
        return self


class PublishRequest(BaseModel):
    change_reason: str | None = Field(default=None, max_length=2000)


class ValuationVersionResponse(DecimalModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_no: int
    bear_price: Decimal
    base_price: Decimal
    bull_price: Decimal
    rationale: str
    source_note: str
    valid_until: datetime
    change_reason: str | None
    created_at: datetime


class ValuationResponse(DecimalModel):
    id: UUID
    instrument_id: UUID
    bear_price: Decimal
    base_price: Decimal
    bull_price: Decimal
    rationale: str
    source_note: str
    valid_until: datetime | None
    draft_version: int
    published_version_count: int
    versions: list[ValuationVersionResponse]


class PositionPlanLevelInput(BaseModel):
    side: PlanAction
    level_no: int = Field(ge=1, le=4)
    price: Decimal | None = Field(default=None, gt=0)
    quantity: Decimal | None = Field(default=None, gt=0)
    status: PositionPlanLevelStatus = PositionPlanLevelStatus.UNTRIGGERED

    @model_validator(mode="after")
    def complete_level(self) -> "PositionPlanLevelInput":
        if (self.price is None) != (self.quantity is None):
            raise ValueError("档位价格和股数必须同时填写或同时留空")
        if self.price is None and self.status is not PositionPlanLevelStatus.UNTRIGGERED:
            raise ValueError("空档位只能设置为未触发")
        if self.quantity is not None and self.quantity != self.quantity.to_integral_value():
            raise ValueError("档位股数必须为整数")
        return self


class PositionPlanUpdate(BaseModel):
    portfolio_role: PortfolioRole
    target_quantity: Decimal = Field(ge=0)
    target_weight: Decimal = Field(ge=0, le=1)
    levels: list[PositionPlanLevelInput] = Field(min_length=8, max_length=8)

    @model_validator(mode="after")
    def complete_grid(self) -> "PositionPlanUpdate":
        if self.target_quantity != self.target_quantity.to_integral_value():
            raise ValueError("目标股数必须为整数")
        keys = {(item.side, item.level_no) for item in self.levels}
        expected = {(side, level) for side in PlanAction for level in range(1, 5)}
        if keys != expected:
            raise ValueError("必须完整提交 B1-B4 和 S1-S4 八个档位")
        return self


class PositionPlanLevelResponse(DecimalModel):
    id: UUID | None = None
    side: PlanAction
    level_no: int
    price: Decimal | None
    quantity: Decimal | None
    status: PositionPlanLevelStatus
    trigger_id: UUID | None = None
    confirmation_status: str | None = None


class PositionPlanResponse(DecimalModel):
    id: UUID | None
    instrument_id: UUID
    version: int
    portfolio_role: PortfolioRole | None
    target_quantity: Decimal
    target_weight: Decimal
    levels: list[PositionPlanLevelResponse]
    updated_at: datetime | None


class DailyTaskCreate(BaseModel):
    instrument_id: UUID | None = None
    title: str = Field(min_length=1, max_length=240)
    detail: str = Field(default="", max_length=5000)
    due_at: datetime


class DailyTaskUpdate(BaseModel):
    status: DailyTaskStatus
    completion_note: str | None = Field(default=None, max_length=5000)
    version: int = Field(ge=1)


class DailyTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    instrument_id: UUID | None
    title: str
    detail: str
    task_type: str
    is_mandatory: bool
    due_at: datetime
    status: DailyTaskStatus
    completion_note: str | None
    version: int
    instrument: InstrumentSummary | None


class OperatingReviewDraft(BaseModel):
    period_type: OperatingReviewPeriod
    period_start: date
    period_end: date
    conclusions: str = Field(default="", max_length=20000)
    priorities: list[str] = Field(default_factory=list, max_length=20)


class OperatingReviewResponse(BaseModel):
    id: UUID
    period_type: OperatingReviewPeriod
    period_start: date
    period_end: date
    conclusions: str
    priorities: list[str]
    metrics_snapshot: dict[str, object]
    draft_version: int
    published_version_count: int
    updated_at: datetime


class OperatingReviewTrendPoint(BaseModel):
    review_id: UUID
    period_start: date
    period_end: date
    version_no: int
    value: str | None
    numerator: int | None = None
    denominator: int | None = None


class OperatingReviewTrendsResponse(BaseModel):
    period_type: OperatingReviewPeriod
    metric: str
    points: list[OperatingReviewTrendPoint]


class ExecutionReviewUpdate(BaseModel):
    conclusion: str = Field(min_length=1, max_length=10000)
    discipline_note: str = Field(default="", max_length=10000)
    next_improvement: str = Field(default="", max_length=10000)
    version: int = Field(default=0, ge=0)


class RiskSettingsUpdate(BaseModel):
    single_position_limit: Decimal | None = Field(default=None, gt=0, le=1)
    top_five_limit: Decimal | None = Field(default=None, gt=0, le=1)
    minimum_cash_ratio: Decimal | None = Field(default=None, ge=0, le=1)
    benchmark_code: str = Field(default="000300.SH", max_length=20)
    version: int = Field(default=0, ge=0)
