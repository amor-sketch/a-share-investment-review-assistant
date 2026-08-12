from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AccountCompanyAction,
    BenchmarkDailyBar,
    CashEntryType,
    CashLedgerEntry,
    DailyBar,
    PositionProjection,
    Trade,
    TradeReversal,
    TradeSide,
)

BENCHMARK_CODE = "000905.SH"
BENCHMARK_NAME = "中证500"
ZERO = Decimal("0")


def decimal_string(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def account_performance(db: Session, user_id: UUID) -> dict[str, Any]:
    cash_entries = list(
        db.scalars(
            select(CashLedgerEntry)
            .where(CashLedgerEntry.user_id == user_id)
            .order_by(CashLedgerEntry.occurred_at, CashLedgerEntry.id)
        )
    )
    trades = list(
        db.scalars(
            select(Trade).where(Trade.user_id == user_id).order_by(Trade.executed_at, Trade.id)
        )
    )
    reversed_ids = set(
        db.scalars(select(TradeReversal.trade_id).where(TradeReversal.user_id == user_id))
    )
    trades = [trade for trade in trades if trade.id not in reversed_ids]
    positions = list(
        db.scalars(select(PositionProjection).where(PositionProjection.user_id == user_id))
    )
    company_actions = list(
        db.scalars(
            select(AccountCompanyAction)
            .where(AccountCompanyAction.user_id == user_id)
            .order_by(AccountCompanyAction.effective_at, AccountCompanyAction.id)
        )
    )
    cash = sum((entry.amount for entry in cash_entries), ZERO)
    start_candidates = [entry.occurred_at.date() for entry in cash_entries]
    start_candidates.extend(trade.trade_date for trade in trades)
    start_candidates.extend(item.effective_at.date() for item in company_actions)
    if not start_candidates:
        return {
            "benchmark": {"code": BENCHMARK_CODE, "name": BENCHMARK_NAME},
            "series": [],
            "data_status": "NO_ACCOUNT_FACTS",
            "metrics": {
                "position_value": "0",
                "available_cash": "0",
                "unrealized_pnl": "0",
                "realized_pnl": "0",
                "after_tax_dividend": "0",
            },
        }
    start = min(start_candidates)
    end = date.today()
    instrument_ids = list(
        {trade.instrument_id for trade in trades}
        | {item.instrument_id for item in company_actions}
        | {item.instrument_id for item in positions if item.quantity > ZERO}
    )
    bars_by_date: dict[date, dict[UUID, Decimal]] = defaultdict(dict)
    if instrument_ids:
        for bar in db.scalars(
            select(DailyBar).where(
                DailyBar.instrument_id.in_(instrument_ids),
                DailyBar.trade_date >= start,
                DailyBar.trade_date <= end,
            )
        ):
            bars_by_date[bar.trade_date][bar.instrument_id] = bar.close_price
    benchmark = {
        bar.trade_date: bar.close_price
        for bar in db.scalars(
            select(BenchmarkDailyBar).where(
                BenchmarkDailyBar.benchmark_code == BENCHMARK_CODE,
                BenchmarkDailyBar.trade_date >= start,
                BenchmarkDailyBar.trade_date <= end,
            )
        )
    }
    cash_by_date: dict[date, Decimal] = defaultdict(lambda: ZERO)
    external_by_date: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for entry in cash_entries:
        day = entry.occurred_at.date()
        cash_by_date[day] += entry.amount
        if entry.entry_type in {CashEntryType.DEPOSIT, CashEntryType.WITHDRAWAL}:
            external_by_date[day] += entry.amount
    trades_by_date: dict[date, list[Trade]] = defaultdict(list)
    for trade in trades:
        trades_by_date[trade.trade_date].append(trade)
    actions_by_date: dict[date, list[AccountCompanyAction]] = defaultdict(list)
    for item in company_actions:
        actions_by_date[item.effective_at.date()].append(item)
    dates = sorted(
        set(bars_by_date)
        | set(benchmark)
        | set(cash_by_date)
        | set(trades_by_date)
        | set(actions_by_date)
    )
    if not dates:
        dates = sorted(set(start_candidates))
    quantities: dict[UUID, Decimal] = defaultdict(lambda: ZERO)
    latest_prices: dict[UUID, Decimal] = {}
    running_cash = ZERO
    units = ZERO
    unit_value = Decimal("1")
    benchmark_start: Decimal | None = None
    points: list[dict[str, str | None]] = []
    for day in dates:
        flow = external_by_date[day]
        if flow:
            units += flow / unit_value if unit_value else flow
        running_cash += cash_by_date[day]
        for trade in trades_by_date[day]:
            quantities[trade.instrument_id] += (
                trade.quantity if trade.side is TradeSide.BUY else -trade.quantity
            )
        for item in actions_by_date[day]:
            quantities[item.instrument_id] += item.share_quantity
        latest_prices.update(bars_by_date.get(day, {}))
        missing = [
            instrument_id
            for instrument_id, quantity in quantities.items()
            if quantity and instrument_id not in latest_prices
        ]
        market_value = sum(
            (
                quantity * latest_prices.get(instrument_id, ZERO)
                for instrument_id, quantity in quantities.items()
            ),
            ZERO,
        )
        total_assets = running_cash + market_value
        if units > ZERO and not missing:
            unit_value = total_assets / units
        benchmark_close = benchmark.get(day)
        if benchmark_start is None and benchmark_close is not None:
            benchmark_start = benchmark_close
        points.append(
            {
                "date": day.isoformat(),
                "account_nav": decimal_string(unit_value if not missing else None),
                "benchmark_nav": decimal_string(
                    benchmark_close / benchmark_start
                    if benchmark_close is not None and benchmark_start is not None
                    else None
                ),
                "total_assets": decimal_string(total_assets if not missing else None),
            }
        )
    realized = sum((item.realized_pnl for item in positions), ZERO)
    dividends = sum(
        (entry.amount for entry in cash_entries if entry.entry_type is CashEntryType.DIVIDEND), ZERO
    )
    total_cost = sum((item.total_cost for item in positions if item.quantity > ZERO), ZERO)
    current_value = sum(
        (
            item.quantity * latest_prices[item.instrument_id]
            for item in positions
            if item.quantity > ZERO and item.instrument_id in latest_prices
        ),
        ZERO,
    )
    complete = all(
        item.instrument_id in latest_prices for item in positions if item.quantity > ZERO
    )
    return {
        "benchmark": {"code": BENCHMARK_CODE, "name": BENCHMARK_NAME},
        "series": points,
        "data_status": "COMPLETE" if complete and points else "INCOMPLETE",
        "metrics": {
            "position_value": decimal_string(current_value if complete else None),
            "available_cash": decimal_string(cash),
            "unrealized_pnl": decimal_string(current_value - total_cost if complete else None),
            "realized_pnl": decimal_string(realized),
            "after_tax_dividend": decimal_string(dividends),
        },
    }


def riskfolio_analysis(db: Session, user_id: UUID, values: dict[UUID, Decimal]) -> dict[str, Any]:
    instrument_ids = list(values)
    if len(instrument_ids) < 2:
        return {"status": "INSUFFICIENT_DATA", "required_days": 60, "sample_days": 0}
    start = date.today() - timedelta(days=550)
    rows = list(
        db.execute(
            select(DailyBar.trade_date, DailyBar.instrument_id, DailyBar.close_price).where(
                DailyBar.instrument_id.in_(instrument_ids), DailyBar.trade_date >= start
            )
        )
    )
    by_asset: dict[UUID, dict[date, Decimal]] = defaultdict(dict)
    for trade_date, instrument_id, close_price in rows:
        by_asset[instrument_id][trade_date] = close_price
    union_dates = sorted(set().union(*(set(by_asset[item]) for item in instrument_ids)))
    if not union_dates:
        return {
            "status": "INSUFFICIENT_DATA",
            "required_days": 60,
            "sample_days": 0,
        }
    try:
        import numpy as np
        import pandas as pd
        import riskfolio as rp
    except ImportError:
        return {
            "status": "ENGINE_UNAVAILABLE",
            "required_days": 60,
            "sample_days": max(0, len(union_dates) - 1),
        }
    prices = pd.DataFrame(
        {
            str(instrument_id): {
                day: float(close_price) for day, close_price in by_asset[instrument_id].items()
            }
            for instrument_id in instrument_ids
        },
        index=union_dates,
    ).ffill()
    active_assets = prices.notna().any(axis=1).cumsum() > 0
    prices = prices.loc[active_assets].dropna()
    returns = prices.pct_change(fill_method=None).dropna()
    if len(returns) < 60:
        return {
            "status": "INSUFFICIENT_DATA",
            "required_days": 60,
            "sample_days": len(returns),
        }
    total = sum(values.values(), ZERO)
    weights = np.array([[float(values[item] / total)] for item in instrument_ids])
    portfolio_returns = returns.to_numpy() @ weights
    contributions = rp.Risk_Contribution(weights, returns, rm="MV")
    contribution_total = float(np.sum(contributions))
    return {
        "status": "COMPLETE",
        "engine": "Riskfolio-Lib 7.3.0",
        "sample_days": len(returns),
        "required_days": 60,
        "annualized_volatility": decimal_string(
            Decimal(str(float(np.std(portfolio_returns, ddof=1) * np.sqrt(252))))
        ),
        "cvar_95_daily": decimal_string(
            Decimal(str(float(rp.CVaR_Hist(portfolio_returns, alpha=0.05))))
        ),
        "maximum_drawdown": decimal_string(Decimal(str(float(rp.MDD_Rel(portfolio_returns))))),
        "risk_contributions": [
            {
                "instrument_id": str(instrument_id),
                "contribution": decimal_string(
                    Decimal(str(float(contributions[index] / contribution_total)))
                    if contribution_total
                    else ZERO
                ),
            }
            for index, instrument_id in enumerate(instrument_ids)
        ],
    }


def calculate_return_correlation(
    rows: list[tuple[date, UUID, Decimal]],
    instrument_ids: list[UUID],
    window_days: int,
) -> dict[str, Any]:
    """Calculate a common-trading-day return correlation matrix from official closes."""
    if len(instrument_ids) < 2:
        return {
            "status": "INSUFFICIENT_DATA",
            "requested_days": window_days,
            "sample_days": 0,
            "minimum_days": 30,
            "date_start": None,
            "date_end": None,
            "instrument_ids": [str(item) for item in instrument_ids],
            "matrix": [],
            "pairs": [],
        }
    try:
        import pandas as pd
    except ImportError:
        return {
            "status": "ENGINE_UNAVAILABLE",
            "requested_days": window_days,
            "sample_days": 0,
            "minimum_days": 30,
            "date_start": None,
            "date_end": None,
            "instrument_ids": [str(item) for item in instrument_ids],
            "matrix": [],
            "pairs": [],
        }
    by_asset: dict[UUID, dict[date, float]] = defaultdict(dict)
    for trade_date, instrument_id, close_price in rows:
        if instrument_id in instrument_ids:
            by_asset[instrument_id][trade_date] = float(close_price)
    union_dates = sorted(set().union(*(set(by_asset[item]) for item in instrument_ids)))
    prices = pd.DataFrame(
        {
            str(instrument_id): by_asset[instrument_id]
            for instrument_id in instrument_ids
        },
        index=union_dates,
        dtype=float,
    ).ffill()
    returns = prices.dropna().pct_change(fill_method=None).dropna().tail(window_days)
    sample_days = len(returns)
    if sample_days < 30:
        return {
            "status": "INSUFFICIENT_DATA",
            "requested_days": window_days,
            "sample_days": sample_days,
            "minimum_days": 30,
            "date_start": returns.index[0].isoformat() if sample_days else None,
            "date_end": returns.index[-1].isoformat() if sample_days else None,
            "instrument_ids": [str(item) for item in instrument_ids],
            "matrix": [],
            "pairs": [],
        }
    correlation = returns.corr()
    ids = [str(item) for item in instrument_ids]
    matrix: list[list[str | None]] = []
    for left in ids:
        matrix.append(
            [
                decimal_string(Decimal(str(value))) if pd.notna(value) else None
                for value in (correlation.loc[left, right] for right in ids)
            ]
        )
    pairs = [
        {
            "left_instrument_id": left,
            "right_instrument_id": right,
            "correlation": decimal_string(Decimal(str(correlation.loc[left, right]))),
        }
        for left_index, left in enumerate(ids)
        for right in ids[left_index + 1 :]
        if pd.notna(correlation.loc[left, right])
    ]
    pairs.sort(key=lambda item: abs(Decimal(str(item["correlation"]))), reverse=True)
    return {
        "status": "COMPLETE" if sample_days >= window_days else "PARTIAL",
        "requested_days": window_days,
        "sample_days": sample_days,
        "minimum_days": 30,
        "date_start": returns.index[0].isoformat(),
        "date_end": returns.index[-1].isoformat(),
        "instrument_ids": ids,
        "matrix": matrix,
        "pairs": pairs,
    }


def portfolio_correlation(
    db: Session,
    instrument_ids: list[UUID],
    window_days: int,
) -> dict[str, Any]:
    start = date.today() - timedelta(days=max(550, window_days * 3))
    rows = [
        (trade_date, instrument_id, close_price)
        for trade_date, instrument_id, close_price in db.execute(
            select(DailyBar.trade_date, DailyBar.instrument_id, DailyBar.close_price).where(
                DailyBar.instrument_id.in_(instrument_ids),
                DailyBar.trade_date >= start,
            )
        )
    ]
    return calculate_return_correlation(rows, instrument_ids, window_days)
