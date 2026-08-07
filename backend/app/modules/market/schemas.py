from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import (
    Board,
    Exchange,
    InstrumentStatus,
    SecurityType,
    WatchStatus,
)


class InstrumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    exchange: Exchange
    symbol: str
    canonical_code: str
    name: str
    security_type: SecurityType
    board: Board
    status: InstrumentStatus
    currency: str
    lot_size: int
    price_tick: str
    is_st: bool
    listed_on: date | None
    delisted_on: date | None
    source: str
    source_updated_at: datetime | None


class WatchlistCreate(BaseModel):
    instrument_id: UUID
    status: WatchStatus = WatchStatus.WATCHING
    tags: list[str] = Field(default_factory=list, max_length=10)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, tags: list[str]) -> list[str]:
        cleaned = [tag.strip() for tag in tags if tag.strip()]
        if any(len(tag) > 24 for tag in cleaned):
            raise ValueError("每个标签最多24个字符")
        return list(dict.fromkeys(cleaned))


class WatchlistUpdate(BaseModel):
    status: WatchStatus | None = None
    tags: list[str] | None = Field(default=None, max_length=10)
    note: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=0, le=100000)

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, tags: list[str] | None) -> list[str] | None:
        if tags is None:
            return None
        cleaned = [tag.strip() for tag in tags if tag.strip()]
        if any(len(tag) > 24 for tag in cleaned):
            raise ValueError("每个标签最多24个字符")
        return list(dict.fromkeys(cleaned))


class WatchlistItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: WatchStatus
    tags: list[str]
    note: str | None
    sort_order: int
    version: int
    created_at: datetime
    updated_at: datetime
    instrument: InstrumentResponse


class InstrumentDetailResponse(InstrumentResponse):
    watchlist: WatchlistItemResponse | None = None
