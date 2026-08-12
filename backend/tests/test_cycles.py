from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from app.db.models import CompanyActionType, InvestmentCycleStatus, TradeSide
from app.domain.cycles import derive_cycles
from app.domain.portfolio import CompanyActionEvent, OpeningPositionEvent, TradeEvent

INSTRUMENT = UUID("00000000-0000-4000-8000-000000000010")


def _trade(
    number: int,
    side: TradeSide,
    day: int,
    quantity: str,
    gross: str,
    fees: str,
) -> TradeEvent:
    return TradeEvent(
        id=UUID(f"00000000-0000-4000-8000-{number:012d}"),
        instrument_id=INSTRUMENT,
        side=side,
        trade_date=date(2026, 8, day),
        executed_at=datetime(2026, 8, day, 2, tzinfo=UTC),
        quantity=Decimal(quantity),
        gross_amount=Decimal(gross),
        total_fees=Decimal(fees),
        settlement_cycle=1,
    )


def test_clear_and_rebuy_creates_two_cycles() -> None:
    cycles = derive_cycles(
        [
            _trade(1, TradeSide.BUY, 3, "200", "2000", "5"),
            CompanyActionEvent(
                id=UUID("00000000-0000-4000-8000-000000000020"),
                instrument_id=INSTRUMENT,
                action_type=CompanyActionType.CASH_DIVIDEND,
                effective_at=datetime(2026, 8, 4, 2, tzinfo=UTC),
                cash_amount=Decimal("100"),
                share_quantity=Decimal("0"),
            ),
            _trade(2, TradeSide.SELL, 4, "100", "1100", "6"),
            _trade(3, TradeSide.SELL, 5, "100", "1200", "6"),
            _trade(4, TradeSide.BUY, 6, "100", "900", "5"),
        ]
    )
    assert len(cycles) == 2
    first, second = cycles
    assert first.status is InvestmentCycleStatus.CLOSED
    assert first.closing_trade_id == UUID("00000000-0000-4000-8000-000000000003")
    assert first.realized_pnl == Decimal("283")
    assert first.dividend_income == Decimal("100")
    assert [item.trade_id for item in first.trades] == [
        UUID("00000000-0000-4000-8000-000000000001"),
        UUID("00000000-0000-4000-8000-000000000002"),
        UUID("00000000-0000-4000-8000-000000000003"),
    ]
    assert second.status is InvestmentCycleStatus.OPEN
    assert second.cycle_no == 2
    assert second.invested_cost == Decimal("905")


def test_opening_position_is_cycle_source_without_fake_trade() -> None:
    opening_id = UUID("00000000-0000-4000-8000-000000000099")
    cycles = derive_cycles(
        [
            OpeningPositionEvent(
                id=opening_id,
                instrument_id=INSTRUMENT,
                as_of=datetime(2026, 8, 1, 2, tzinfo=UTC),
                quantity=Decimal("300"),
                sellable_quantity=Decimal("200"),
                average_cost=Decimal("10"),
                next_sellable_on=date(2026, 8, 3),
            ),
            _trade(9, TradeSide.SELL, 3, "300", "3300", "6"),
        ]
    )
    assert len(cycles) == 1
    assert cycles[0].opening_position_id == opening_id
    assert cycles[0].opening_trade_id is None
    assert cycles[0].status is InvestmentCycleStatus.CLOSED
    assert cycles[0].realized_pnl == Decimal("294")
