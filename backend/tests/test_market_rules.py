from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from app.db.models import CompanyActionType, FeeKind, TradeSide
from app.domain.market_rules import (
    FeeRule,
    MarketRuleViolation,
    calculate_fees,
    next_sellable_date,
    validate_order,
    validate_trade_session,
)
from app.domain.portfolio import (
    CompanyActionEvent,
    OpeningPositionEvent,
    TradeEvent,
    project_positions,
)


def test_a_share_order_lot_tick_and_full_odd_lot_sell() -> None:
    validate_order(
        side=TradeSide.BUY,
        price=Decimal("10.01"),
        quantity=Decimal("200"),
        price_tick=Decimal("0.01"),
        lot_size=100,
    )
    with pytest.raises(MarketRuleViolation, match="100 股"):
        validate_order(
            side=TradeSide.BUY,
            price=Decimal("10"),
            quantity=Decimal("50"),
            price_tick=Decimal("0.01"),
            lot_size=100,
        )
    validate_order(
        side=TradeSide.SELL,
        price=Decimal("10"),
        quantity=Decimal("150"),
        price_tick=Decimal("0.01"),
        lot_size=100,
        current_quantity=Decimal("150"),
    )


def test_current_stock_fees_are_rounded_to_cents() -> None:
    fees = calculate_fees(
        gross=Decimal("10000"),
        commission_rate=Decimal("0.0003"),
        minimum_commission=Decimal("5"),
        rules=[
            FeeRule(FeeKind.TRANSFER_FEE, Decimal("0.00001"), "中国结算", "https://a"),
            FeeRule(FeeKind.STAMP_DUTY, Decimal("0.0005"), "税务总局", "https://b"),
        ],
    )
    assert fees.commission == Decimal("5.00")
    assert fees.transfer_fee == Decimal("0.10")
    assert fees.stamp_duty == Decimal("5.00")
    assert fees.total == Decimal("10.10")


def test_trade_session_uses_china_market_hours() -> None:
    validate_trade_session(datetime(2026, 8, 6, 2, tzinfo=UTC))
    with pytest.raises(MarketRuleViolation) as caught:
        validate_trade_session(datetime(2026, 8, 6, 16, tzinfo=UTC))
    assert caught.value.code == "OUTSIDE_TRADING_SESSION"


def test_t_plus_one_partial_sell_and_company_action() -> None:
    instrument_id = UUID("00000000-0000-4000-8000-000000000001")
    buy_id = UUID("00000000-0000-4000-8000-000000000002")
    sell_id = UUID("00000000-0000-4000-8000-000000000003")
    action_id = UUID("00000000-0000-4000-8000-000000000004")
    friday = date(2026, 8, 7)
    assert next_sellable_date(friday, 1) == date(2026, 8, 10)
    buy = TradeEvent(
        id=buy_id,
        instrument_id=instrument_id,
        side=TradeSide.BUY,
        trade_date=friday,
        executed_at=datetime(2026, 8, 7, 6, tzinfo=UTC),
        quantity=Decimal("200"),
        gross_amount=Decimal("2000"),
        total_fees=Decimal("5"),
        settlement_cycle=1,
    )
    with pytest.raises(MarketRuleViolation) as caught:
        project_positions(
            [
                buy,
                TradeEvent(
                    id=sell_id,
                    instrument_id=instrument_id,
                    side=TradeSide.SELL,
                    trade_date=friday,
                    executed_at=datetime(2026, 8, 7, 7, tzinfo=UTC),
                    quantity=Decimal("100"),
                    gross_amount=Decimal("1100"),
                    total_fees=Decimal("6"),
                    settlement_cycle=1,
                ),
            ]
        )
    assert caught.value.code == "T_PLUS_ONE_VIOLATION"
    state = project_positions(
        [
            buy,
            TradeEvent(
                id=sell_id,
                instrument_id=instrument_id,
                side=TradeSide.SELL,
                trade_date=date(2026, 8, 10),
                executed_at=datetime(2026, 8, 10, 6, tzinfo=UTC),
                quantity=Decimal("100"),
                gross_amount=Decimal("1100"),
                total_fees=Decimal("6"),
                settlement_cycle=1,
            ),
            CompanyActionEvent(
                id=action_id,
                instrument_id=instrument_id,
                action_type=CompanyActionType.STOCK_DIVIDEND,
                effective_at=datetime(2026, 8, 11, 6, tzinfo=UTC),
                cash_amount=Decimal("0"),
                share_quantity=Decimal("50"),
            ),
        ]
    )[instrument_id]
    assert state.quantity == Decimal("150")
    assert state.average_cost == Decimal("6.683333333333333333333333333")
    assert state.realized_pnl == Decimal("91.5")


def test_opening_snapshot_respects_user_supplied_sellable_quantity() -> None:
    instrument_id = UUID("00000000-0000-4000-8000-000000000011")
    opening = OpeningPositionEvent(
        id=UUID("00000000-0000-4000-8000-000000000012"),
        instrument_id=instrument_id,
        as_of=datetime(2026, 8, 7, 6, tzinfo=UTC),
        quantity=Decimal("300"),
        sellable_quantity=Decimal("200"),
        average_cost=Decimal("12.50"),
        next_sellable_on=date(2026, 8, 10),
    )
    friday = project_positions([opening])[instrument_id]
    assert friday.total_cost == Decimal("3750.00")
    assert (
        sum(
            lot.remaining_quantity
            for lot in friday.lots
            if lot.sellable_on <= date(2026, 8, 7)
        )
        == Decimal("200")
    )
    monday = project_positions(
        [
            opening,
            TradeEvent(
                id=UUID("00000000-0000-4000-8000-000000000013"),
                instrument_id=instrument_id,
                side=TradeSide.SELL,
                trade_date=date(2026, 8, 10),
                executed_at=datetime(2026, 8, 10, 6, tzinfo=UTC),
                quantity=Decimal("300"),
                gross_amount=Decimal("3900"),
                total_fees=Decimal("6"),
                settlement_cycle=1,
            ),
        ]
    )[instrument_id]
    assert monday.quantity == 0
    assert monday.realized_pnl == Decimal("144")
