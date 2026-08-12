from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models import (
    Board,
    DataSourceCategory,
    DataSourceHealth,
    Exchange,
    ListingStage,
    MarketSyncKind,
    MarketSyncStatus,
    SecurityType,
)


class DataSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider: str
    category: DataSourceCategory
    enabled: bool
    base_url: str | None
    model: str | None
    has_secret: bool = False
    secret_hint: str | None
    config: dict[str, Any]
    health: DataSourceHealth
    last_checked_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    version: int
    updated_at: datetime


class DataSourceUpdate(BaseModel):
    enabled: bool | None = None
    base_url: str | None = Field(default=None, max_length=1000)
    model: str | None = Field(default=None, max_length=240)
    secret: str | None = Field(default=None, min_length=6, max_length=4000)
    clear_secret: bool = False
    config: dict[str, Any] | None = None


class MarketSyncCreate(BaseModel):
    kind: MarketSyncKind
    start_date: date | None = None
    end_date: date | None = None
    canonical_code: str | None = Field(default=None, pattern=r"^\d{6}\.(SH|SZ)$")
    benchmark_code: str | None = Field(default=None, pattern=r"^\d{6}\.SH$")

    @model_validator(mode="after")
    def validate_dates(self) -> "MarketSyncCreate":
        if self.kind is not MarketSyncKind.INSTRUMENTS:
            if self.start_date is None or self.end_date is None:
                raise ValueError("交易日历和日线同步必须指定起止日期")
            if self.end_date < self.start_date:
                raise ValueError("结束日期不能早于开始日期")
            if (self.end_date - self.start_date).days > 366:
                raise ValueError("单次同步跨度不能超过366天")
        if self.canonical_code and self.benchmark_code:
            raise ValueError("股票和基准指数不能在同一任务中同步")
        return self


class MarketSyncJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requested_by_user_id: UUID | None
    provider: str
    kind: MarketSyncKind
    status: MarketSyncStatus
    start_date: date | None
    end_date: date | None
    requested_params: dict[str, Any]
    result_counts: dict[str, int]
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class MarketRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    exchange: Exchange
    board: Board
    security_type: SecurityType
    risk_warning: bool
    listing_stage: ListingStage
    effective_from: date
    effective_until: date | None
    settlement_cycle: int
    lot_size: int
    price_tick: Decimal
    price_limit_ratio: Decimal | None
    initial_stage_open_days: int
    sessions: list[dict[str, str]]
    source_name: str
    source_url: str
    version: int
