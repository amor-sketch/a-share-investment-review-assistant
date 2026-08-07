from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.db.models import CashEntryType, CompanyActionType, TradeSide, TradeSource
from app.modules.market.schemas import InstrumentResponse


class FeeMode(StrEnum):
    AUTO = "AUTO"
    ACTUAL = "ACTUAL"


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    opening_cash: Decimal = Field(default=Decimal("0"), ge=0)
    commission_rate: Decimal = Field(default=Decimal("0.0003"), ge=0, le=1)
    minimum_commission: Decimal = Field(default=Decimal("5"), ge=0)


class CashEntryCreate(BaseModel):
    entry_type: CashEntryType
    amount: Decimal = Field(gt=0)
    occurred_at: datetime
    description: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def public_entry_types_only(self) -> "CashEntryCreate":
        if self.entry_type not in (CashEntryType.DEPOSIT, CashEntryType.WITHDRAWAL):
            raise ValueError("仅允许手工存入或取出资金")
        return self


class TradeCreate(BaseModel):
    instrument_id: UUID
    confirmation_id: UUID | None = None
    side: TradeSide
    source: TradeSource = TradeSource.MANUAL
    executed_at: datetime
    price: Decimal = Field(gt=0)
    quantity: Decimal = Field(gt=0)
    fee_mode: FeeMode = FeeMode.AUTO
    commission: Decimal | None = Field(default=None, ge=0)
    transfer_fee: Decimal | None = Field(default=None, ge=0)
    stamp_duty: Decimal | None = Field(default=None, ge=0)
    other_fee: Decimal = Field(default=Decimal("0"), ge=0)
    external_ref: str | None = Field(default=None, max_length=240)
    note: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def actual_fees_complete(self) -> "TradeCreate":
        if self.fee_mode is FeeMode.ACTUAL and any(
            item is None for item in (self.commission, self.transfer_fee, self.stamp_duty)
        ):
            raise ValueError("按实际费用记账时，请填写佣金、过户费和印花税")
        return self


class TradeReversalCreate(BaseModel):
    reason: str = Field(min_length=2, max_length=2000)


class CompanyActionCreate(BaseModel):
    instrument_id: UUID
    action_type: CompanyActionType
    effective_at: datetime
    cash_amount: Decimal = Field(default=Decimal("0"), ge=0)
    share_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    source_ref: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_amount(self) -> "CompanyActionCreate":
        if self.action_type is CompanyActionType.CASH_DIVIDEND and self.cash_amount <= 0:
            raise ValueError("现金分红金额必须大于零")
        if self.action_type is not CompanyActionType.CASH_DIVIDEND and self.share_quantity <= 0:
            raise ValueError("送股或拆分数量必须大于零")
        return self


class DecimalResponse(BaseModel):
    @field_serializer("*", check_fields=False)
    def serialize_decimal(self, value: object) -> object:
        return format(value, "f") if isinstance(value, Decimal) else value


class PositionResponse(DecimalResponse):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    instrument_id: UUID
    quantity: Decimal
    sellable_quantity: Decimal
    total_cost: Decimal
    average_cost: Decimal
    realized_pnl: Decimal
    dividend_income: Decimal
    version: int
    instrument: InstrumentResponse


class AccountResponse(DecimalResponse):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    currency: str
    status: str
    commission_rate: Decimal
    minimum_commission: Decimal
    version: int
    cash_balance: Decimal
    positions: list[PositionResponse]
    created_at: datetime
    updated_at: datetime


class CashEntryResponse(DecimalResponse):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    entry_type: CashEntryType
    amount: Decimal
    occurred_at: datetime
    description: str
    trade_id: UUID | None
    reversal_id: UUID | None
    company_action_id: UUID | None


class TradeResponse(DecimalResponse):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    instrument_id: UUID
    confirmation_id: UUID | None
    side: TradeSide
    source: TradeSource
    trade_date: date
    executed_at: datetime
    price: Decimal
    quantity: Decimal
    gross_amount: Decimal
    commission: Decimal
    transfer_fee: Decimal
    stamp_duty: Decimal
    other_fee: Decimal
    total_fees: Decimal
    net_cash_amount: Decimal
    fees_estimated: bool
    note: str | None
    instrument: InstrumentResponse
    reversed: bool = False


class CompanyActionResponse(DecimalResponse):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    instrument_id: UUID
    action_type: CompanyActionType
    effective_at: datetime
    cash_amount: Decimal
    share_quantity: Decimal
    source_ref: str | None
    note: str | None
