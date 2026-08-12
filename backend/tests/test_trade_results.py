from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.db.models import TradeSide, TradeSource
from app.modules.reviews.results import (
    ProcessContext,
    ResultContext,
    build_horizon_evidence,
    build_trade_result,
    summarize_trade_results,
)


def _trade(side: TradeSide = TradeSide.BUY) -> SimpleNamespace:
    instrument = SimpleNamespace(id=uuid4(), name="测试股票", canonical_code="600000.SH")
    return SimpleNamespace(
        id=uuid4(),
        account_id=uuid4(),
        instrument_id=instrument.id,
        instrument=instrument,
        executed_at=datetime(2026, 1, 2, 10, tzinfo=UTC),
        trade_date=date(2026, 1, 2),
        side=side,
        price=Decimal("100"),
        quantity=Decimal("100"),
        total_fees=Decimal("5"),
        source=TradeSource.MANUAL,
        external_ref="TEST-001",
        confirmation_id=None,
    )


def _context(trade: SimpleNamespace, missing_date: date | None = None) -> ResultContext:
    dates = [trade.trade_date + timedelta(days=index) for index in range(1, 61)]
    stock_bars = {
        current: SimpleNamespace(
            trade_date=current,
            close_price=Decimal(100 + index),
            low_price=Decimal(98 + index),
            high_price=Decimal(102 + index),
        )
        for index, current in enumerate(dates, start=1)
        if current != missing_date
    }
    benchmark_bars = {
        trade.trade_date: SimpleNamespace(
            trade_date=trade.trade_date,
            close_price=Decimal("1000"),
            source="TEST",
        )
    }
    benchmark_bars.update(
        {
            current: SimpleNamespace(
                trade_date=current,
                close_price=Decimal(1000 + index),
                source="TEST",
            )
            for index, current in enumerate(dates, start=1)
        }
    )
    return ResultContext(
        calendar_dates=dates,
        stock_bars={trade.instrument_id: stock_bars},
        benchmark_bars=benchmark_bars,
        account_names={trade.account_id: "测试账户"},
        annotations={},
        reversed_at={},
        cycle_ids={},
    )


def test_horizons_and_excess_use_exact_future_trading_day() -> None:
    trade = _trade()
    result = build_trade_result(trade, _context(trade))

    assert result["horizons"]["5"]["stock_return"] == "0.05"
    assert result["horizons"]["20"]["stock_return"] == "0.2"
    assert result["horizons"]["60"]["stock_return"] == "0.6"
    assert result["horizons"]["5"]["benchmark_return"] == "0.005"
    assert result["horizons"]["5"]["excess_return"] == "0.045"


def test_execution_review_uses_exact_30_60_90_trading_day_result() -> None:
    trade = _trade()
    context = _context(trade)

    thirty = build_horizon_evidence(trade, context, 30)
    sixty = build_horizon_evidence(trade, context, 60)
    ninety = build_horizon_evidence(trade, context, 90)

    assert thirty["status"] == "COMPLETE"
    assert thirty["stock_return"] == "0.3"
    assert sixty["status"] == "COMPLETE"
    assert sixty["stock_return"] == "0.6"
    assert ninety["status"] == "PENDING"


def test_sell_future_rise_remains_positive_and_path_is_not_inverted() -> None:
    trade = _trade(TradeSide.SELL)
    result = build_trade_result(trade, _context(trade))

    assert result["horizons"]["20"]["stock_return"] == "0.2"
    assert result["sell_path"]["max_rise"] == "0.62"
    assert result["sell_path"]["max_decline"] == "-0.01"
    assert result["buy_drawdown"] is None


def test_exact_target_bar_missing_is_not_replaced_by_nearby_close() -> None:
    trade = _trade()
    fifth_date = trade.trade_date + timedelta(days=5)
    result = build_trade_result(trade, _context(trade, missing_date=fifth_date))

    assert result["horizons"]["5"]["status"] == "MISSING"
    assert result["horizons"]["5"]["stock_return"] is None
    assert "行情缺失" in result["system_tags"]


def test_summary_keeps_result_and_process_denominators_explicit() -> None:
    trade = _trade()
    result_context = _context(trade)
    process_context = ProcessContext({}, {}, {}, {}, {})

    summary = summarize_trade_results([trade], result_context, process_context)

    assert summary["trade_count"] == 1
    assert summary["result_metrics"]["outperformed_20d"] == {
        "numerator": 1,
        "denominator": 1,
        "ratio": "1",
    }
    assert summary["result_metrics"]["average_buy_drawdown"]["sample_count"] == 1
    assert summary["process_metrics"]["plan_linked"]["ratio"] == "0"
    assert summary["process_metrics"]["execution_consistent"]["ratio"] is None
    assert summary["evidence_counts"]["complete"] == 1
