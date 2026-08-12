from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    Account,
    ActionPlanVersion,
    BenchmarkDailyBar,
    ConfirmationDecision,
    CycleTradeLink,
    DailyBar,
    Exchange,
    JudgmentVersion,
    PlanTrigger,
    PreActionConfirmation,
    Trade,
    TradeResultAnnotation,
    TradeReversal,
    TradingCalendarDay,
    TriggerKind,
    ValuationVersion,
)

BENCHMARK_CODE = "000905.SH"
BENCHMARK_NAME = "中证500"
HORIZONS = (5, 20, 60)


def decimal_string(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


@dataclass
class ResultContext:
    calendar_dates: list[date]
    stock_bars: dict[UUID, dict[date, DailyBar]]
    benchmark_bars: dict[date, BenchmarkDailyBar]
    account_names: dict[UUID, str]
    annotations: dict[UUID, TradeResultAnnotation]
    reversed_at: dict[UUID, datetime]
    cycle_ids: dict[UUID, UUID]


@dataclass
class ProcessContext:
    judgments: dict[UUID, JudgmentVersion]
    valuations: dict[UUID, ValuationVersion]
    confirmations: dict[UUID, PreActionConfirmation]
    triggers: dict[UUID, PlanTrigger]
    plans: dict[UUID, ActionPlanVersion]


def load_process_context(db: Session, user_id: UUID, trades: list[Trade]) -> ProcessContext:
    if not trades:
        return ProcessContext({}, {}, {}, {}, {})
    instrument_ids = list({trade.instrument_id for trade in trades})
    latest_trade_at = max(trade.executed_at for trade in trades)
    judgment_rows = list(
        db.scalars(
            select(JudgmentVersion).where(
                JudgmentVersion.user_id == user_id,
                JudgmentVersion.instrument_id.in_(instrument_ids),
                JudgmentVersion.created_at <= latest_trade_at,
            )
        )
    )
    valuation_rows = list(
        db.scalars(
            select(ValuationVersion).where(
                ValuationVersion.user_id == user_id,
                ValuationVersion.instrument_id.in_(instrument_ids),
                ValuationVersion.created_at <= latest_trade_at,
            )
        )
    )
    confirmation_ids = [trade.confirmation_id for trade in trades if trade.confirmation_id]
    confirmations = (
        {
            item.id: item
            for item in db.scalars(
                select(PreActionConfirmation).where(
                    PreActionConfirmation.user_id == user_id,
                    PreActionConfirmation.id.in_(confirmation_ids),
                )
            )
        }
        if confirmation_ids
        else {}
    )
    trigger_ids = [item.trigger_id for item in confirmations.values()]
    triggers = (
        {
            item.id: item
            for item in db.scalars(
                select(PlanTrigger).where(
                    PlanTrigger.user_id == user_id, PlanTrigger.id.in_(trigger_ids)
                )
            )
        }
        if trigger_ids
        else {}
    )
    plan_ids = [item.plan_version_id for item in triggers.values()]
    plans = (
        {
            item.id: item
            for item in db.scalars(
                select(ActionPlanVersion).where(
                    ActionPlanVersion.user_id == user_id,
                    ActionPlanVersion.id.in_(plan_ids),
                )
            )
        }
        if plan_ids
        else {}
    )

    def latest_before(rows: list[Any], trade: Trade) -> Any | None:
        candidates = [
            row
            for row in rows
            if row.instrument_id == trade.instrument_id and row.created_at <= trade.executed_at
        ]
        return max(candidates, key=lambda row: row.created_at, default=None)

    judgments = {
        trade.id: row
        for trade in trades
        if (row := latest_before(judgment_rows, trade)) is not None
    }
    valuations = {
        trade.id: row
        for trade in trades
        if (row := latest_before(valuation_rows, trade)) is not None
        and row.valid_until >= trade.executed_at
    }
    return ProcessContext(judgments, valuations, confirmations, triggers, plans)


def build_process_evidence(trade: Trade, context: ProcessContext) -> dict[str, Any]:
    judgment = context.judgments.get(trade.id)
    valuation = context.valuations.get(trade.id)
    confirmation = (
        context.confirmations.get(trade.confirmation_id) if trade.confirmation_id else None
    )
    trigger = context.triggers.get(confirmation.trigger_id) if confirmation else None
    plan = context.plans.get(trigger.plan_version_id) if trigger else None
    confirmed = confirmation is not None and confirmation.decision is ConfirmationDecision.PROCEED
    reasons: list[str] = []
    evaluable = confirmed and plan is not None and plan.planned_quantity is not None
    if not confirmed:
        reasons.append("缺少继续行动的投前确认")
    if plan is None:
        reasons.append("无法追溯行动计划")
    elif plan.planned_quantity is None:
        reasons.append("计划数量缺失")
    if evaluable and plan is not None and trigger is not None:
        if plan.action.value != trade.side.value:
            reasons.append("成交方向与计划不一致")
        if plan.planned_quantity is not None and trade.quantity > plan.planned_quantity:
            reasons.append("成交数量超过计划数量")
        if trigger.source.value != "MANUAL":
            price = plan.trigger_price
            if price is None:
                reasons.append("计划价格条件缺失")
            elif plan.trigger_kind is TriggerKind.PRICE_AT_OR_BELOW and trade.price > price:
                reasons.append("成交价格高于计划上限")
            elif plan.trigger_kind is TriggerKind.PRICE_AT_OR_ABOVE and trade.price < price:
                reasons.append("成交价格低于计划下限")
    consistency_status = "NOT_EVALUABLE" if not evaluable else "FAIL" if reasons else "PASS"
    return {
        "judgment": {
            "status": "PRESENT" if judgment else "MISSING",
            "record_id": judgment.id if judgment else None,
            "reason": None if judgment else "成交前没有正式判断",
        },
        "valuation": {
            "status": "PRESENT" if valuation else "MISSING",
            "record_id": valuation.id if valuation else None,
            "reason": None if valuation else "成交时没有有效正式估值",
        },
        "plan": {
            "status": "PRESENT" if plan else "MISSING",
            "record_id": plan.id if plan else None,
            "reason": None if plan else "成交无法沿确认链追溯到计划",
        },
        "confirmation": {
            "status": "PRESENT" if confirmed else "MISSING",
            "record_id": confirmation.id if confirmation else None,
            "reason": None if confirmed else "没有继续行动的投前确认",
        },
        "execution_consistency": {
            "status": consistency_status,
            "record_id": plan.id if plan else None,
            "reason": "；".join(reasons) if reasons else None,
        },
    }


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "ratio": decimal_string(Decimal(numerator) / Decimal(denominator)) if denominator else None,
    }


def summarize_trade_results(
    trades: list[Trade], result_context: ResultContext, process_context: ProcessContext
) -> dict[str, Any]:
    results = [build_trade_result(trade, result_context) for trade in trades]
    processes = [build_process_evidence(trade, process_context) for trade in trades]
    complete_20 = [item for item in results if item["horizons"]["20"]["status"] == "COMPLETE"]
    outperformed = sum(
        Decimal(str(item["horizons"]["20"]["excess_return"])) > 0 for item in complete_20
    )
    drawdowns = [
        Decimal(str(item["buy_drawdown"]["drawdown"]))
        for item in results
        if item["buy_drawdown"] and item["buy_drawdown"]["drawdown"] is not None
    ]
    sell_paths = [
        item["sell_path"]
        for item in results
        if item["sell_path"] and item["sell_path"]["max_rise"] is not None
    ]
    sell_rises = sum(Decimal(str(item["max_rise"])) > 0 for item in sell_paths)
    plan_present = sum(item["plan"]["status"] == "PRESENT" for item in processes)
    confirmation_present = sum(item["confirmation"]["status"] == "PRESENT" for item in processes)
    evaluable = [
        item for item in processes if item["execution_consistency"]["status"] != "NOT_EVALUABLE"
    ]
    consistent = sum(item["execution_consistency"]["status"] == "PASS" for item in evaluable)
    evidence_counts = Counter(str(item["evidence_status"]) for item in results)
    system_tags = Counter(tag for item in results for tag in item["system_tags"])
    manual_tags = Counter(tag for item in results for tag in item["manual_tags"])
    return {
        "trade_count": len(trades),
        "result_metrics": {
            "outperformed_20d": _ratio(outperformed, len(complete_20)),
            "average_buy_drawdown": {
                "sample_count": len(drawdowns),
                "value": (
                    decimal_string(sum(drawdowns, Decimal("0")) / len(drawdowns))
                    if drawdowns
                    else None
                ),
            },
            "sell_continued_rise": _ratio(sell_rises, len(sell_paths)),
        },
        "process_metrics": {
            "plan_linked": _ratio(plan_present, len(trades)),
            "pre_action_confirmed": _ratio(confirmation_present, len(trades)),
            "execution_consistent": _ratio(consistent, len(evaluable)),
        },
        "evidence_counts": {
            "complete": evidence_counts["COMPLETE"],
            "pending": evidence_counts["PENDING"],
            "missing": evidence_counts["MISSING"],
        },
        "system_tags": [{"tag": tag, "count": count} for tag, count in system_tags.most_common(8)],
        "manual_tags": [{"tag": tag, "count": count} for tag, count in manual_tags.most_common(8)],
    }


def load_result_context(db: Session, user_id: UUID, trades: list[Trade]) -> ResultContext:
    if not trades:
        return ResultContext([], {}, {}, {}, {}, {}, {})
    trade_ids = [trade.id for trade in trades]
    instrument_ids = list({trade.instrument_id for trade in trades})
    account_ids = list({trade.account_id for trade in trades})
    start = min(trade.trade_date for trade in trades)
    end = date.today() + timedelta(days=150)
    calendar_dates = list(
        db.scalars(
            select(TradingCalendarDay.calendar_date)
            .where(
                TradingCalendarDay.exchange == Exchange.SSE,
                TradingCalendarDay.is_open.is_(True),
                TradingCalendarDay.calendar_date >= start,
                TradingCalendarDay.calendar_date <= end,
            )
            .order_by(TradingCalendarDay.calendar_date)
        )
    )
    stock_bars: dict[UUID, dict[date, DailyBar]] = defaultdict(dict)
    for bar in db.scalars(
        select(DailyBar).where(
            DailyBar.instrument_id.in_(instrument_ids),
            DailyBar.trade_date >= start,
            DailyBar.trade_date <= date.today(),
        )
    ):
        stock_bars[bar.instrument_id][bar.trade_date] = bar
    benchmark_bars = {
        bar.trade_date: bar
        for bar in db.scalars(
            select(BenchmarkDailyBar).where(
                BenchmarkDailyBar.benchmark_code == BENCHMARK_CODE,
                BenchmarkDailyBar.trade_date >= start,
                BenchmarkDailyBar.trade_date <= date.today(),
            )
        )
    }
    account_names: dict[UUID, str] = {
        item.id: item.name
        for item in db.execute(select(Account.id, Account.name).where(Account.id.in_(account_ids)))
    }
    annotations = {
        item.trade_id: item
        for item in db.scalars(
            select(TradeResultAnnotation).where(
                TradeResultAnnotation.user_id == user_id,
                TradeResultAnnotation.trade_id.in_(trade_ids),
            )
        )
    }
    reversed_at: dict[UUID, datetime] = {
        item.trade_id: item.reversed_at
        for item in db.execute(
            select(TradeReversal.trade_id, TradeReversal.reversed_at).where(
                TradeReversal.user_id == user_id,
                TradeReversal.trade_id.in_(trade_ids),
            )
        )
    }
    cycle_ids: dict[UUID, UUID] = {
        item.trade_id: item.cycle_id
        for item in db.execute(
            select(CycleTradeLink.trade_id, CycleTradeLink.cycle_id).where(
                CycleTradeLink.user_id == user_id,
                CycleTradeLink.trade_id.in_(trade_ids),
            )
        )
    }
    return ResultContext(
        calendar_dates,
        dict(stock_bars),
        benchmark_bars,
        account_names,
        annotations,
        reversed_at,
        cycle_ids,
    )


def _horizon_result(
    trade: Trade,
    horizon: int,
    post_dates: list[date],
    stock_bars: dict[date, DailyBar],
    benchmark_bars: dict[date, BenchmarkDailyBar],
) -> dict[str, object]:
    target_date = post_dates[horizon - 1] if len(post_dates) >= horizon else None
    if target_date is None or target_date > date.today():
        return {
            "status": "PENDING",
            "target_date": target_date,
            "stock_close": None,
            "stock_return": None,
            "benchmark_start_close": None,
            "benchmark_close": None,
            "benchmark_return": None,
            "excess_return": None,
        }
    stock_bar = stock_bars.get(target_date)
    benchmark_start = benchmark_bars.get(trade.trade_date)
    benchmark_target = benchmark_bars.get(target_date)
    if stock_bar is None or benchmark_start is None or benchmark_target is None:
        return {
            "status": "MISSING",
            "target_date": target_date,
            "stock_close": decimal_string(stock_bar.close_price) if stock_bar else None,
            "stock_return": None,
            "benchmark_start_close": (
                decimal_string(benchmark_start.close_price) if benchmark_start else None
            ),
            "benchmark_close": (
                decimal_string(benchmark_target.close_price) if benchmark_target else None
            ),
            "benchmark_return": None,
            "excess_return": None,
        }
    stock_return = stock_bar.close_price / trade.price - Decimal("1")
    benchmark_return = benchmark_target.close_price / benchmark_start.close_price - Decimal("1")
    return {
        "status": "COMPLETE",
        "target_date": target_date,
        "stock_close": decimal_string(stock_bar.close_price),
        "stock_return": decimal_string(stock_return),
        "benchmark_start_close": decimal_string(benchmark_start.close_price),
        "benchmark_close": decimal_string(benchmark_target.close_price),
        "benchmark_return": decimal_string(benchmark_return),
        "excess_return": decimal_string(stock_return - benchmark_return),
    }


def build_trade_result(trade: Trade, context: ResultContext) -> dict[str, Any]:
    post_dates = [item for item in context.calendar_dates if item > trade.trade_date]
    stock_bars = context.stock_bars.get(trade.instrument_id, {})
    horizons = {
        str(horizon): _horizon_result(
            trade, horizon, post_dates, stock_bars, context.benchmark_bars
        )
        for horizon in HORIZONS
    }
    observed_dates = [item for item in post_dates if item <= date.today()][:60]
    observed_bars = [stock_bars[item] for item in observed_dates if item in stock_bars]
    path_status = (
        "MISSING"
        if observed_dates and not observed_bars
        else "COMPLETE"
        if len(observed_dates) >= 60
        else "PARTIAL"
    )
    buy_drawdown: dict[str, object] | None = None
    sell_path: dict[str, object] | None = None
    if trade.side.value == "BUY":
        low = min(observed_bars, key=lambda item: item.low_price) if observed_bars else None
        buy_drawdown = {
            "status": path_status,
            "observed_days": len(observed_dates),
            "low_price": decimal_string(low.low_price) if low else None,
            "low_date": low.trade_date if low else None,
            "drawdown": (
                decimal_string(low.low_price / trade.price - Decimal("1")) if low else None
            ),
        }
    else:
        high = max(observed_bars, key=lambda item: item.high_price) if observed_bars else None
        low = min(observed_bars, key=lambda item: item.low_price) if observed_bars else None
        sell_path = {
            "status": path_status,
            "observed_days": len(observed_dates),
            "high_price": decimal_string(high.high_price) if high else None,
            "high_date": high.trade_date if high else None,
            "max_rise": (
                decimal_string(high.high_price / trade.price - Decimal("1")) if high else None
            ),
            "low_price": decimal_string(low.low_price) if low else None,
            "low_date": low.trade_date if low else None,
            "max_decline": (
                decimal_string(low.low_price / trade.price - Decimal("1")) if low else None
            ),
        }
    system_tags: list[str] = []
    has_pending = False
    has_missing = False
    for horizon in HORIZONS:
        result = horizons[str(horizon)]
        if result["status"] == "PENDING":
            has_pending = True
            continue
        if result["status"] == "MISSING":
            has_missing = True
            continue
        stock_return = Decimal(str(result["stock_return"]))
        excess_return = Decimal(str(result["excess_return"]))
        direction = "上涨" if stock_return > 0 else "下跌" if stock_return < 0 else "持平"
        relative = "跑赢" if excess_return > 0 else "跑输" if excess_return < 0 else "持平"
        system_tags.append(f"{horizon}D{direction}")
        system_tags.append(f"{horizon}D{relative}")
    if has_pending:
        system_tags.append("待观察")
    if has_missing:
        system_tags.append("行情缺失")
    annotation = context.annotations.get(trade.id)
    evidence_status = "MISSING" if has_missing else "PENDING" if has_pending else "COMPLETE"
    return {
        "trade_id": trade.id,
        "account_id": trade.account_id,
        "account_name": context.account_names.get(trade.account_id, "人民币账户"),
        "instrument": {
            "id": trade.instrument.id,
            "name": trade.instrument.name,
            "canonical_code": trade.instrument.canonical_code,
        },
        "executed_at": trade.executed_at,
        "trade_date": trade.trade_date,
        "side": trade.side.value,
        "price": decimal_string(trade.price),
        "quantity": decimal_string(trade.quantity),
        "total_fees": decimal_string(trade.total_fees),
        "source": trade.source.value,
        "external_ref": trade.external_ref,
        "reversed": trade.id in context.reversed_at,
        "reversed_at": context.reversed_at.get(trade.id),
        "cycle_id": context.cycle_ids.get(trade.id),
        "horizons": horizons,
        "buy_drawdown": buy_drawdown,
        "sell_path": sell_path,
        "system_tags": system_tags,
        "manual_tags": annotation.tags if annotation else [],
        "annotation_version": annotation.version if annotation else 0,
        "evidence_status": evidence_status,
    }


def build_horizon_evidence(trade: Trade, context: ResultContext, horizon: int) -> dict[str, object]:
    """Calculate one exact post-trade trading-day checkpoint for execution reviews."""
    post_dates = [item for item in context.calendar_dates if item > trade.trade_date]
    return _horizon_result(
        trade,
        horizon,
        post_dates,
        context.stock_bars.get(trade.instrument_id, {}),
        context.benchmark_bars,
    )


def load_owned_trade(db: Session, user_id: UUID, trade_id: UUID) -> Trade | None:
    return db.scalar(
        select(Trade)
        .options(joinedload(Trade.instrument))
        .where(Trade.user_id == user_id, Trade.id == trade_id)
    )
