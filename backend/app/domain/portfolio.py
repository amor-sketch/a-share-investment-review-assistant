from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from app.db.models import CompanyActionType, Exchange, TradeSide
from app.domain.market_rules import (
    MarketRuleEngine,
    MarketRuleViolation,
    next_sellable_date,
)

ZERO = Decimal("0")


@dataclass
class LotState:
    source_type: str
    source_id: UUID
    acquired_on: date
    sellable_on: date
    original_quantity: Decimal
    remaining_quantity: Decimal


@dataclass
class PositionState:
    quantity: Decimal = ZERO
    total_cost: Decimal = ZERO
    realized_pnl: Decimal = ZERO
    dividend_income: Decimal = ZERO
    lots: list[LotState] = field(default_factory=list)

    @property
    def average_cost(self) -> Decimal:
        return self.total_cost / self.quantity if self.quantity else ZERO


@dataclass(frozen=True)
class TradeEvent:
    id: UUID
    instrument_id: UUID
    side: TradeSide
    trade_date: date
    executed_at: datetime
    quantity: Decimal
    gross_amount: Decimal
    total_fees: Decimal
    settlement_cycle: int
    exchange: Exchange | None = None


@dataclass(frozen=True)
class CompanyActionEvent:
    id: UUID
    instrument_id: UUID
    action_type: CompanyActionType
    effective_at: datetime
    cash_amount: Decimal
    share_quantity: Decimal


@dataclass(frozen=True)
class OpeningPositionEvent:
    id: UUID
    instrument_id: UUID
    as_of: datetime
    quantity: Decimal
    sellable_quantity: Decimal
    average_cost: Decimal
    next_sellable_on: date


def project_positions(
    events: list[TradeEvent | CompanyActionEvent | OpeningPositionEvent],
    rule_engine: MarketRuleEngine | None = None,
) -> dict[UUID, PositionState]:
    positions: dict[UUID, PositionState] = {}
    ordered = sorted(
        events,
        key=lambda event: (
            event.executed_at
            if isinstance(event, TradeEvent)
            else event.effective_at
            if isinstance(event, CompanyActionEvent)
            else event.as_of,
            0 if isinstance(event, OpeningPositionEvent) else 1,
            str(event.id),
        ),
    )
    for event in ordered:
        state = positions.setdefault(event.instrument_id, PositionState())
        if isinstance(event, OpeningPositionEvent):
            _apply_opening(state, event)
        elif isinstance(event, CompanyActionEvent):
            _apply_company_action(state, event)
        elif event.side is TradeSide.BUY:
            _apply_buy(state, event, rule_engine)
        else:
            _apply_sell(state, event)
    return positions


def _apply_opening(state: PositionState, event: OpeningPositionEvent) -> None:
    if state.quantity:
        raise MarketRuleViolation("OPENING_POSITION_CONFLICT", "期初持仓必须早于其他持仓事实")
    state.quantity = event.quantity
    state.total_cost = event.quantity * event.average_cost
    acquired = event.as_of.date()
    if event.sellable_quantity:
        state.lots.append(
            LotState(
                source_type="OPENING_SNAPSHOT",
                source_id=uuid5(NAMESPACE_URL, f"opening:{event.id}:sellable"),
                acquired_on=acquired,
                sellable_on=acquired,
                original_quantity=event.sellable_quantity,
                remaining_quantity=event.sellable_quantity,
            )
        )
    locked = event.quantity - event.sellable_quantity
    if locked:
        state.lots.append(
            LotState(
                source_type="OPENING_SNAPSHOT",
                source_id=uuid5(NAMESPACE_URL, f"opening:{event.id}:locked"),
                acquired_on=acquired,
                sellable_on=event.next_sellable_on,
                original_quantity=locked,
                remaining_quantity=locked,
            )
        )


def _apply_buy(
    state: PositionState,
    event: TradeEvent,
    rule_engine: MarketRuleEngine | None,
) -> None:
    state.quantity += event.quantity
    state.total_cost += event.gross_amount + event.total_fees
    state.lots.append(
        LotState(
            source_type="TRADE",
            source_id=event.id,
            acquired_on=event.trade_date,
            sellable_on=(
                rule_engine.next_open_date(
                    event.exchange,
                    event.trade_date,
                    event.settlement_cycle,
                )
                if rule_engine is not None and event.exchange is not None
                else next_sellable_date(event.trade_date, event.settlement_cycle)
            ),
            original_quantity=event.quantity,
            remaining_quantity=event.quantity,
        )
    )


def _apply_sell(state: PositionState, event: TradeEvent) -> None:
    if event.quantity > state.quantity:
        raise MarketRuleViolation("INSUFFICIENT_POSITION", "卖出数量超过当前持仓")
    sellable = sum(
        (lot.remaining_quantity for lot in state.lots if lot.sellable_on <= event.trade_date),
        ZERO,
    )
    if event.quantity > sellable:
        raise MarketRuleViolation("T_PLUS_ONE_VIOLATION", "卖出数量超过当日可卖数量")
    average_before = state.average_cost
    remaining = event.quantity
    for lot in state.lots:
        if lot.sellable_on > event.trade_date or not remaining:
            continue
        consumed = min(lot.remaining_quantity, remaining)
        lot.remaining_quantity -= consumed
        remaining -= consumed
    state.quantity -= event.quantity
    state.total_cost -= average_before * event.quantity
    state.realized_pnl += event.gross_amount - event.total_fees - average_before * event.quantity
    if not state.quantity:
        state.total_cost = ZERO


def _apply_company_action(
    state: PositionState,
    event: CompanyActionEvent,
) -> None:
    if event.action_type is CompanyActionType.CASH_DIVIDEND:
        state.dividend_income += event.cash_amount
        return
    if event.share_quantity <= ZERO:
        raise MarketRuleViolation("INVALID_COMPANY_ACTION", "送股或拆分数量必须大于零")
    state.quantity += event.share_quantity
    acquired = event.effective_at.date()
    state.lots.append(
        LotState(
            source_type="COMPANY_ACTION",
            source_id=event.id,
            acquired_on=acquired,
            sellable_on=acquired,
            original_quantity=event.share_quantity,
            remaining_quantity=event.share_quantity,
        )
    )
