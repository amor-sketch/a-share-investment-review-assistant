from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.db.models import CompanyActionType, InvestmentCycleStatus, TradeSide
from app.domain.market_rules import MarketRuleViolation
from app.domain.portfolio import CompanyActionEvent, OpeningPositionEvent, TradeEvent

ZERO = Decimal("0")


@dataclass(frozen=True)
class CycleTrade:
    trade_id: UUID
    executed_at: datetime


@dataclass
class CycleState:
    instrument_id: UUID
    cycle_no: int
    status: InvestmentCycleStatus
    opened_at: datetime
    opening_trade_id: UUID | None = None
    opening_position_id: UUID | None = None
    closed_at: datetime | None = None
    closing_trade_id: UUID | None = None
    invested_cost: Decimal = ZERO
    realized_pnl: Decimal = ZERO
    dividend_income: Decimal = ZERO
    trades: list[CycleTrade] = field(default_factory=list)


@dataclass
class _Position:
    quantity: Decimal = ZERO
    total_cost: Decimal = ZERO
    current_cycle: CycleState | None = None
    next_cycle_no: int = 1

    @property
    def average_cost(self) -> Decimal:
        return self.total_cost / self.quantity if self.quantity else ZERO


def derive_cycles(
    events: list[TradeEvent | CompanyActionEvent | OpeningPositionEvent],
) -> list[CycleState]:
    positions: dict[UUID, _Position] = {}
    cycles: list[CycleState] = []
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
        position = positions.setdefault(event.instrument_id, _Position())
        if isinstance(event, OpeningPositionEvent):
            if position.quantity:
                raise MarketRuleViolation("CYCLE_OPENING_CONFLICT", "期初持仓无法归入有效投资周期")
            cycle = CycleState(
                instrument_id=event.instrument_id,
                cycle_no=position.next_cycle_no,
                status=InvestmentCycleStatus.OPEN,
                opened_at=event.as_of,
                opening_position_id=event.id,
                invested_cost=event.quantity * event.average_cost,
            )
            position.next_cycle_no += 1
            position.quantity = event.quantity
            position.total_cost = cycle.invested_cost
            position.current_cycle = cycle
            cycles.append(cycle)
            continue
        if isinstance(event, CompanyActionEvent):
            _apply_action(position, event)
            continue
        if event.side is TradeSide.BUY:
            if position.quantity == ZERO:
                cycle = CycleState(
                    instrument_id=event.instrument_id,
                    cycle_no=position.next_cycle_no,
                    status=InvestmentCycleStatus.OPEN,
                    opened_at=event.executed_at,
                    opening_trade_id=event.id,
                )
                position.next_cycle_no += 1
                position.current_cycle = cycle
                cycles.append(cycle)
            assert position.current_cycle is not None
            cost = event.gross_amount + event.total_fees
            position.quantity += event.quantity
            position.total_cost += cost
            position.current_cycle.invested_cost += cost
            position.current_cycle.trades.append(CycleTrade(event.id, event.executed_at))
            continue
        sell_cycle = position.current_cycle
        if sell_cycle is None or event.quantity > position.quantity:
            raise MarketRuleViolation("CYCLE_POSITION_INVALID", "卖出成交无法归入有效投资周期")
        average_before = position.average_cost
        position.quantity -= event.quantity
        position.total_cost -= average_before * event.quantity
        sell_cycle.realized_pnl += (
            event.gross_amount - event.total_fees - average_before * event.quantity
        )
        sell_cycle.trades.append(CycleTrade(event.id, event.executed_at))
        if position.quantity == ZERO:
            position.total_cost = ZERO
            sell_cycle.status = InvestmentCycleStatus.CLOSED
            sell_cycle.closed_at = event.executed_at
            sell_cycle.closing_trade_id = event.id
            position.current_cycle = None
    return cycles


def _apply_action(position: _Position, event: CompanyActionEvent) -> None:
    cycle = position.current_cycle
    if cycle is None:
        return
    if event.action_type is CompanyActionType.CASH_DIVIDEND:
        cycle.dividend_income += event.cash_amount
    else:
        position.quantity += event.share_quantity
