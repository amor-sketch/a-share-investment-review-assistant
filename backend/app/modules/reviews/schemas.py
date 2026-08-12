from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import InvestmentMemoryNoteKind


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
    source_label: str
    note_kind: InvestmentMemoryNoteKind | None = None
    tags: list[str] = Field(default_factory=list)
    editable: bool = False
    version: int | None = None
    archived: bool = False


class TimelineListResponse(BaseModel):
    items: list[TimelineResponse]
    next_cursor: int | None


class MemoryNoteWrite(BaseModel):
    kind: InvestmentMemoryNoteKind
    body: str = Field(min_length=1, max_length=20000)
    tags: list[str] = Field(default_factory=list, max_length=12)
    occurred_at: datetime

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("正文不能为空")
        return value

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw in values:
            value = raw.strip()
            if not value:
                continue
            if len(value) > 20:
                raise ValueError("单个标签不能超过20个字")
            folded = value.casefold()
            if folded not in seen:
                seen.add(folded)
                result.append(value)
        return result


class MemoryNoteVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    note_id: UUID
    version_no: int
    kind: InvestmentMemoryNoteKind
    title: str
    body: str
    tags: list[str]
    occurred_at: datetime
    created_at: datetime


class MemoryNoteResponse(BaseModel):
    id: UUID
    instrument_id: UUID
    status: str
    version: int
    archived_at: datetime | None
    current: MemoryNoteVersionResponse
    created_at: datetime
    updated_at: datetime


class ResultInstrument(BaseModel):
    id: UUID
    name: str
    canonical_code: str


class HorizonResult(BaseModel):
    status: str
    target_date: date | None
    stock_close: str | None
    stock_return: str | None
    benchmark_start_close: str | None
    benchmark_close: str | None
    benchmark_return: str | None
    excess_return: str | None


class BuyDrawdown(BaseModel):
    status: str
    observed_days: int
    low_price: str | None
    low_date: date | None
    drawdown: str | None


class SellPath(BaseModel):
    status: str
    observed_days: int
    high_price: str | None
    high_date: date | None
    max_rise: str | None
    low_price: str | None
    low_date: date | None
    max_decline: str | None


class TradeResultResponse(BaseModel):
    trade_id: UUID
    account_id: UUID
    account_name: str
    instrument: ResultInstrument
    executed_at: datetime
    trade_date: date
    side: str
    price: str
    quantity: str
    total_fees: str
    source: str
    external_ref: str | None
    reversed: bool
    reversed_at: datetime | None
    cycle_id: UUID | None
    horizons: dict[str, HorizonResult]
    buy_drawdown: BuyDrawdown | None
    sell_path: SellPath | None
    system_tags: list[str]
    manual_tags: list[str]
    annotation_version: int
    evidence_status: str


class TradeResultListResponse(BaseModel):
    benchmark: dict[str, str]
    items: list[TradeResultResponse]
    next_cursor: str | None


class RatioMetric(BaseModel):
    numerator: int
    denominator: int
    ratio: str | None


class AverageMetric(BaseModel):
    sample_count: int
    value: str | None


class TagFrequency(BaseModel):
    tag: str
    count: int


class TradeResultSummaryResponse(BaseModel):
    benchmark: dict[str, str]
    period: dict[str, object]
    trade_count: int
    result_metrics: dict[str, object]
    process_metrics: dict[str, RatioMetric]
    evidence_counts: dict[str, int]
    system_tags: list[TagFrequency]
    manual_tags: list[TagFrequency]


class EvidenceLink(BaseModel):
    kind: str
    id: UUID
    label: str
    occurred_at: datetime | None = None


class ProcessEvidenceItem(BaseModel):
    status: str
    record_id: UUID | None = None
    reason: str | None = None


class ProcessEvidence(BaseModel):
    judgment: ProcessEvidenceItem
    valuation: ProcessEvidenceItem
    plan: ProcessEvidenceItem
    confirmation: ProcessEvidenceItem
    execution_consistency: ProcessEvidenceItem


class TradeEvidenceResponse(BaseModel):
    benchmark: dict[str, str]
    result: TradeResultResponse
    formulas: dict[str, str]
    data_sources: dict[str, list[str]]
    links: list[EvidenceLink]
    process_evidence: ProcessEvidence


class TradeTagsUpdate(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for raw in value:
            tag = raw.strip()
            if not tag:
                continue
            if len(tag) > 20:
                raise ValueError("每个标签最多20个字")
            if tag not in result:
                result.append(tag)
        if len(result) > 12:
            raise ValueError("每笔成交最多12个手工标签")
        return result


class TradeTagsResponse(BaseModel):
    trade_id: UUID
    tags: list[str]
    version: int
    updated_at: datetime
