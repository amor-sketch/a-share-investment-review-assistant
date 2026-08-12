from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, literal, select, union_all
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Account,
    AccountCompanyAction,
    AccountOpeningSnapshot,
    AccountVerification,
    ActionPlan,
    ActionPlanVersion,
    BrokerConnection,
    BrokerSyncJob,
    CashEntryType,
    CashLedgerEntry,
    ConfirmationDecision,
    DailyBar,
    DailyTask,
    DailyTaskStatus,
    Exchange,
    ExecutionReviewStatus,
    Instrument,
    InvestmentCycle,
    InvestmentMemoryNote,
    Judgment,
    JudgmentVersion,
    LatestQuote,
    OperatingReview,
    OperatingReviewPeriod,
    OperatingReviewVersion,
    Opportunity,
    OpportunityStatusEvent,
    PlanAction,
    PlanExecutionReview,
    PlanStatus,
    PlanTrigger,
    PlanVersionStatus,
    PositionLot,
    PositionPlanLevelStatus,
    PositionProjection,
    PreActionConfirmation,
    ReconciliationIssue,
    ReconciliationStatus,
    ReviewTask,
    ReviewTaskStatus,
    RiskSetting,
    StockPositionPlan,
    StockPositionPlanLevelVersion,
    StockPositionPlanVersion,
    TimelineEntry,
    Trade,
    TradeReversal,
    TradeSource,
    TradingCalendarDay,
    TriggerKind,
    TriggerSource,
    TriggerStatus,
    Valuation,
    ValuationVersion,
    WatchlistItem,
)
from app.db.session import get_db
from app.domain.market_rules import SHANGHAI
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.market.realtime import effective_quote_status
from app.modules.reviews.results import (
    build_horizon_evidence,
    build_process_evidence,
    load_process_context,
    load_result_context,
    summarize_trade_results,
)
from app.modules.v2.analytics import account_performance, portfolio_correlation, riskfolio_analysis
from app.modules.v2.schemas import (
    DailyTaskCreate,
    DailyTaskResponse,
    DailyTaskUpdate,
    DossierListResponse,
    ExecutionReviewUpdate,
    OperatingReviewDraft,
    OperatingReviewResponse,
    OperatingReviewTrendsResponse,
    OpportunityCreate,
    OpportunityResponse,
    OpportunityUpdate,
    PositionPlanLevelResponse,
    PositionPlanResponse,
    PositionPlanUpdate,
    PublishRequest,
    RiskSettingsUpdate,
    ValuationDraft,
    ValuationResponse,
    ValuationVersionResponse,
)

router = APIRouter(tags=["war-room-v2"])

DOSSIER_SOURCE_ORDER = (
    "POSITION",
    "TRADE",
    "COMPANY_ACTION",
    "OPPORTUNITY",
    "WATCHLIST",
    "JUDGMENT",
    "VALUATION",
    "POSITION_PLAN",
    "REMINDER",
    "INVESTMENT_CYCLE",
    "MEMORY_NOTE",
    "TIMELINE",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _decimal(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def _cash(db: Session, user_id: UUID, account_id: UUID | None = None) -> Decimal:
    query = select(func.coalesce(func.sum(CashLedgerEntry.amount), 0)).where(
        CashLedgerEntry.user_id == user_id
    )
    if account_id:
        query = query.where(CashLedgerEntry.account_id == account_id)
    return Decimal(db.scalar(query) or 0)


def _latest_bar(db: Session, instrument_id: UUID) -> DailyBar | None:
    return db.scalar(
        select(DailyBar)
        .where(DailyBar.instrument_id == instrument_id)
        .order_by(DailyBar.trade_date.desc())
        .limit(1)
    )


def _latest_market_price(
    db: Session, instrument_id: UUID
) -> tuple[Decimal | None, DailyBar | None, LatestQuote | None, str, bool]:
    bar = _latest_bar(db, instrument_id)
    quote = db.scalar(select(LatestQuote).where(LatestQuote.instrument_id == instrument_id))
    if quote is not None:
        quote_status = effective_quote_status(db, quote, _now()).value
        if quote_status in {"LIVE", "CLOSED"}:
            return quote.latest_price, bar, quote, quote_status, False
        return bar.close_price if bar else None, bar, quote, quote_status, True
    return bar.close_price if bar else None, bar, None, "MISSING", True


def _published_valuation(
    db: Session, user_id: UUID, instrument_id: UUID
) -> ValuationVersion | None:
    return db.scalar(
        select(ValuationVersion)
        .where(
            ValuationVersion.user_id == user_id,
            ValuationVersion.instrument_id == instrument_id,
        )
        .order_by(ValuationVersion.version_no.desc())
        .limit(1)
    )


def _position_rows(db: Session, user_id: UUID) -> list[dict[str, object]]:
    positions = list(
        db.scalars(
            select(PositionProjection)
            .options(selectinload(PositionProjection.instrument))
            .where(PositionProjection.user_id == user_id, PositionProjection.quantity > 0)
            .order_by(PositionProjection.total_cost.desc())
        )
    )
    if not positions:
        return []
    instrument_ids = list({position.instrument_id for position in positions})
    latest_bar_dates = (
        select(DailyBar.instrument_id, func.max(DailyBar.trade_date).label("trade_date"))
        .where(DailyBar.instrument_id.in_(instrument_ids))
        .group_by(DailyBar.instrument_id)
        .subquery()
    )
    bars = {
        item.instrument_id: item
        for item in db.scalars(
            select(DailyBar).join(
                latest_bar_dates,
                (DailyBar.instrument_id == latest_bar_dates.c.instrument_id)
                & (DailyBar.trade_date == latest_bar_dates.c.trade_date),
            )
        )
    }
    latest_valuation_versions = (
        select(
            ValuationVersion.instrument_id,
            func.max(ValuationVersion.version_no).label("version_no"),
        )
        .where(
            ValuationVersion.user_id == user_id,
            ValuationVersion.instrument_id.in_(instrument_ids),
        )
        .group_by(ValuationVersion.instrument_id)
        .subquery()
    )
    valuations = {
        item.instrument_id: item
        for item in db.scalars(
            select(ValuationVersion).join(
                latest_valuation_versions,
                (ValuationVersion.instrument_id == latest_valuation_versions.c.instrument_id)
                & (ValuationVersion.version_no == latest_valuation_versions.c.version_no),
            )
        )
    }
    today = _now().astimezone(SHANGHAI).date()
    sellable_rows = db.execute(
        select(
            PositionLot.account_id,
            PositionLot.instrument_id,
            func.coalesce(func.sum(PositionLot.remaining_quantity), 0),
        )
        .where(
            PositionLot.user_id == user_id,
            PositionLot.instrument_id.in_(instrument_ids),
            PositionLot.sellable_on <= today,
        )
        .group_by(PositionLot.account_id, PositionLot.instrument_id)
    ).all()
    sellable_by_position = {
        (account_id, instrument_id): Decimal(quantity)
        for account_id, instrument_id, quantity in sellable_rows
    }
    rows: list[dict[str, object]] = []
    for position in positions:
        bar = bars.get(position.instrument_id)
        quote = db.scalar(
            select(LatestQuote).where(LatestQuote.instrument_id == position.instrument_id)
        )
        quote_status = effective_quote_status(db, quote, _now()).value if quote else "MISSING"
        price = (
            quote.latest_price
            if quote is not None and quote_status in {"LIVE", "CLOSED"}
            else bar.close_price
            if bar
            else None
        )
        valuation = valuations.get(position.instrument_id)
        sellable = sellable_by_position.get(
            (position.account_id, position.instrument_id), Decimal("0")
        )
        market_value = position.quantity * price if price is not None else None
        unrealized = market_value - position.total_cost if market_value is not None else None
        rows.append(
            {
                "id": str(position.id),
                "account_id": str(position.account_id),
                "instrument_id": str(position.instrument_id),
                "instrument": {
                    "id": str(position.instrument.id),
                    "canonical_code": position.instrument.canonical_code,
                    "name": position.instrument.name,
                    "exchange": position.instrument.exchange.value,
                    "board": position.instrument.board.value,
                    "security_type": position.instrument.security_type.value,
                    "is_st": position.instrument.is_st,
                },
                "quantity": _decimal(position.quantity),
                "sellable_quantity": _decimal(sellable),
                "average_cost": _decimal(position.average_cost),
                "total_cost": _decimal(position.total_cost),
                "latest_close": _decimal(price),
                "market_date": bar.trade_date.isoformat() if bar else None,
                "quote_at": quote.quote_at.isoformat() if quote else None,
                "quote_status": quote_status,
                "quote_fallback": not bool(
                    quote is not None and quote_status in {"LIVE", "CLOSED"}
                ),
                "market_value": _decimal(market_value),
                "unrealized_pnl": _decimal(unrealized),
                "realized_pnl": _decimal(position.realized_pnl),
                "bear_price": _decimal(valuation.bear_price) if valuation else None,
                "base_price": _decimal(valuation.base_price) if valuation else None,
                "bull_price": _decimal(valuation.bull_price) if valuation else None,
                "valuation_valid_until": valuation.valid_until.isoformat() if valuation else None,
            }
        )
    return rows


def _account_fact_freshness(db: Session, user_id: UUID) -> dict[str, object]:
    accounts = list(db.scalars(select(Account).where(Account.user_id == user_id)))
    if not accounts:
        return {
            "status": "PENDING",
            "as_of": None,
            "open_reconciliation_count": 0,
            "unverified_trade_count": 0,
        }
    account_ids = [item.id for item in accounts]
    verification_rows = list(
        db.scalars(
            select(AccountVerification)
            .where(
                AccountVerification.user_id == user_id,
                AccountVerification.account_id.in_(account_ids),
            )
            .order_by(
                AccountVerification.account_id,
                AccountVerification.as_of.desc(),
            )
        )
    )
    latest: dict[UUID, AccountVerification] = {}
    for item in verification_rows:
        latest.setdefault(item.account_id, item)
    open_issues = int(
        db.scalar(
            select(func.count())
            .select_from(ReconciliationIssue)
            .where(
                ReconciliationIssue.user_id == user_id,
                ReconciliationIssue.account_id.in_(account_ids),
                ReconciliationIssue.status == ReconciliationStatus.OPEN,
            )
        )
        or 0
    )
    manual_trades = list(
        db.scalars(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.account_id.in_(account_ids),
                Trade.source == TradeSource.MANUAL,
                Trade.id.not_in(
                    select(TradeReversal.trade_id).where(TradeReversal.user_id == user_id)
                ),
            )
        )
    )
    unverified_trades = sum(
        1
        for trade in manual_trades
        if trade.account_id not in latest
        or trade.created_at > latest[trade.account_id].created_at
    )
    latest_times = [item.as_of for item in latest.values()]
    stale_or_missing = any(
        account.id not in latest
        or latest[account.id].as_of < _now() - timedelta(days=7)
        for account in accounts
    )
    mismatch = open_issues > 0 or any(
        item.status.value == "MISMATCH" for item in latest.values()
    )
    return {
        "status": "MISMATCH"
        if mismatch
        else "PENDING"
        if stale_or_missing or unverified_trades
        else "VERIFIED",
        "as_of": max(latest_times).isoformat() if latest_times else None,
        "open_reconciliation_count": open_issues,
        "unverified_trade_count": unverified_trades,
    }


@router.get("/dossiers", response_model=DossierListResponse)
def list_dossiers(
    query: str = Query(default="", max_length=100),
    scope: str = Query(default="all", pattern="^(all|held|other)$"),
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    """Build the user's stock library from traceable records without creating ghost dossiers."""
    set_user_context(db, context.user.id)
    user_id = context.user.id

    def activity_statement(
        instrument_column: Any, time_column: Any, source: str, model: Any
    ) -> Any:
        return (
            select(
                instrument_column.label("instrument_id"),
                literal(source).label("source_type"),
                func.max(time_column).label("activity_at"),
            )
            .where(model.user_id == user_id, instrument_column.is_not(None))
            .group_by(instrument_column)
        )

    activity = union_all(
        activity_statement(
            PositionProjection.instrument_id,
            PositionProjection.updated_at,
            "POSITION",
            PositionProjection,
        ),
        activity_statement(Trade.instrument_id, Trade.executed_at, "TRADE", Trade),
        activity_statement(
            AccountCompanyAction.instrument_id,
            AccountCompanyAction.effective_at,
            "COMPANY_ACTION",
            AccountCompanyAction,
        ),
        activity_statement(
            Opportunity.instrument_id, Opportunity.updated_at, "OPPORTUNITY", Opportunity
        ),
        activity_statement(
            WatchlistItem.instrument_id, WatchlistItem.updated_at, "WATCHLIST", WatchlistItem
        ),
        activity_statement(Judgment.instrument_id, Judgment.updated_at, "JUDGMENT", Judgment),
        activity_statement(Valuation.instrument_id, Valuation.updated_at, "VALUATION", Valuation),
        activity_statement(
            StockPositionPlan.instrument_id,
            StockPositionPlan.updated_at,
            "POSITION_PLAN",
            StockPositionPlan,
        ),
        activity_statement(DailyTask.instrument_id, DailyTask.updated_at, "REMINDER", DailyTask),
        activity_statement(
            InvestmentCycle.instrument_id,
            InvestmentCycle.updated_at,
            "INVESTMENT_CYCLE",
            InvestmentCycle,
        ),
        activity_statement(
            InvestmentMemoryNote.instrument_id,
            InvestmentMemoryNote.updated_at,
            "MEMORY_NOTE",
            InvestmentMemoryNote,
        ),
        activity_statement(
            TimelineEntry.instrument_id, TimelineEntry.occurred_at, "TIMELINE", TimelineEntry
        ),
    ).subquery()
    activity_rows = db.execute(
        select(activity.c.instrument_id, activity.c.source_type, activity.c.activity_at)
    ).all()
    if not activity_rows:
        return {"held_count": 0, "other_count": 0, "items": [], "next_cursor": None}

    sources: dict[UUID, set[str]] = {}
    latest_activity: dict[UUID, datetime] = {}
    for instrument_id, source_type, activity_at in activity_rows:
        sources.setdefault(instrument_id, set()).add(source_type)
        if instrument_id not in latest_activity or activity_at > latest_activity[instrument_id]:
            latest_activity[instrument_id] = activity_at
    instrument_ids = list(sources)

    instruments = {
        item.id: item
        for item in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
    }
    position_rows = db.execute(
        select(
            PositionProjection.instrument_id,
            func.coalesce(func.sum(PositionProjection.quantity), 0),
            func.coalesce(func.sum(PositionProjection.total_cost), 0),
        )
        .where(
            PositionProjection.user_id == user_id,
            PositionProjection.instrument_id.in_(instrument_ids),
        )
        .group_by(PositionProjection.instrument_id)
    ).all()
    positions = {
        instrument_id: (Decimal(quantity), Decimal(total_cost))
        for instrument_id, quantity, total_cost in position_rows
    }

    latest_dates = (
        select(DailyBar.instrument_id, func.max(DailyBar.trade_date).label("trade_date"))
        .where(DailyBar.instrument_id.in_(instrument_ids))
        .group_by(DailyBar.instrument_id)
        .subquery()
    )
    bars = {
        item.instrument_id: item
        for item in db.scalars(
            select(DailyBar).join(
                latest_dates,
                (DailyBar.instrument_id == latest_dates.c.instrument_id)
                & (DailyBar.trade_date == latest_dates.c.trade_date),
            )
        )
    }
    realtime = {
        item.instrument_id: item
        for item in db.scalars(
            select(LatestQuote).where(LatestQuote.instrument_id.in_(instrument_ids))
        )
    }
    plan_rows = db.execute(
        select(
            StockPositionPlan.instrument_id,
            StockPositionPlan.current_version,
            StockPositionPlanVersion.portfolio_role,
        )
        .join(
            StockPositionPlanVersion,
            (StockPositionPlanVersion.plan_id == StockPositionPlan.id)
            & (StockPositionPlanVersion.version_no == StockPositionPlan.current_version),
        )
        .where(
            StockPositionPlan.user_id == user_id,
            StockPositionPlan.instrument_id.in_(instrument_ids),
        )
    ).all()
    plans = {instrument_id: (version, role) for instrument_id, version, role in plan_rows}
    judgments = {
        item.instrument_id: item
        for item in db.scalars(
            select(Judgment).where(
                Judgment.user_id == user_id, Judgment.instrument_id.in_(instrument_ids)
            )
        )
    }
    valuations = {
        item.instrument_id: item
        for item in db.scalars(
            select(Valuation).where(
                Valuation.user_id == user_id, Valuation.instrument_id.in_(instrument_ids)
            )
        )
    }
    watchlisted = set(
        db.scalars(
            select(WatchlistItem.instrument_id).where(
                WatchlistItem.user_id == user_id,
                WatchlistItem.instrument_id.in_(instrument_ids),
            )
        )
    )
    opportunities = {
        item.instrument_id: item.status
        for item in db.scalars(
            select(Opportunity).where(
                Opportunity.user_id == user_id,
                Opportunity.instrument_id.in_(instrument_ids),
            )
        )
    }
    memory_note_counts = {
        instrument_id: count
        for instrument_id, count in db.execute(
            select(
                InvestmentMemoryNote.instrument_id,
                func.count(InvestmentMemoryNote.id),
            )
            .where(
                InvestmentMemoryNote.user_id == user_id,
                InvestmentMemoryNote.instrument_id.in_(instrument_ids),
            )
            .group_by(InvestmentMemoryNote.instrument_id)
        ).all()
    }

    normalized_query = query.strip().casefold()
    items: list[dict[str, object]] = []
    for instrument_id in instrument_ids:
        instrument = instruments.get(instrument_id)
        if instrument is None:
            continue
        if (
            normalized_query
            and normalized_query not in instrument.name.casefold()
            and normalized_query not in instrument.canonical_code.casefold()
        ):
            continue
        quantity, total_cost = positions.get(instrument_id, (Decimal("0"), Decimal("0")))
        is_held = quantity > 0
        bar = bars.get(instrument_id)
        quote = realtime.get(instrument_id)
        quote_status = effective_quote_status(db, quote, _now()).value if quote else "MISSING"
        price = (
            quote.latest_price
            if quote is not None and quote_status in {"LIVE", "CLOSED"}
            else bar.close_price
            if bar
            else None
        )
        market_value = quantity * price if price is not None and is_held else None
        unrealized_pnl = market_value - total_cost if market_value is not None else None
        holding_return = (
            unrealized_pnl / total_cost if unrealized_pnl is not None and total_cost else None
        )
        judgment = judgments.get(instrument_id)
        valuation = valuations.get(instrument_id)
        plan = plans.get(instrument_id)
        items.append(
            {
                "instrument": {
                    "id": instrument.id,
                    "canonical_code": instrument.canonical_code,
                    "name": instrument.name,
                    "exchange": instrument.exchange.value,
                    "security_type": instrument.security_type.value,
                    "board": instrument.board.value,
                    "is_st": instrument.is_st,
                },
                "is_held": is_held,
                "quantity": quantity,
                "total_cost": total_cost,
                "market_value": market_value,
                "unrealized_pnl": unrealized_pnl,
                "holding_return": holding_return,
                "latest_price": price,
                "market_date": bar.trade_date if bar else None,
                "quote_at": quote.quote_at if quote else None,
                "quote_status": quote_status,
                "quote_fallback": not bool(
                    quote is not None and quote_status in {"LIVE", "CLOSED"}
                ),
                "portfolio_role": plan[1] if plan else None,
                "judgment_status": (
                    "PUBLISHED" if judgment and judgment.published_version_count else "DRAFT"
                )
                if judgment
                else None,
                "valuation_status": (
                    "PUBLISHED" if valuation and valuation.published_version_count else "DRAFT"
                )
                if valuation
                else None,
                "position_plan_version": plan[0] if plan else None,
                "watchlisted": instrument_id in watchlisted,
                "opportunity_status": opportunities.get(instrument_id),
                "record_types": [
                    source for source in DOSSIER_SOURCE_ORDER if source in sources[instrument_id]
                ],
                "memory_note_count": memory_note_counts.get(instrument_id, 0),
                "last_activity_at": latest_activity[instrument_id],
            }
        )

    items.sort(
        key=lambda item: (
            cast(datetime, item["last_activity_at"]),
            str(cast(dict[str, object], item["instrument"])["canonical_code"]),
        ),
        reverse=True,
    )
    held_count = sum(1 for item in items if item["is_held"])
    other_count = len(items) - held_count
    scoped_items = [
        item
        for item in items
        if scope == "all"
        or (scope == "held" and item["is_held"])
        or (scope == "other" and not item["is_held"])
    ]
    page = scoped_items[cursor : cursor + limit]
    next_cursor = str(cursor + limit) if cursor + limit < len(scoped_items) else None
    return {
        "held_count": held_count,
        "other_count": other_count,
        "items": page,
        "next_cursor": next_cursor,
    }


@router.get("/war-room")
def war_room(
    db: Session = Depends(get_db), context: AuthContext = Depends(get_auth_context)
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    rows = _position_rows(db, context.user.id)
    account_facts = _account_fact_freshness(db, context.user.id)
    cash = _cash(db, context.user.id)
    known_market_value = sum(
        (Decimal(str(row["market_value"])) for row in rows if row["market_value"] is not None),
        Decimal("0"),
    )
    unknown_prices = sum(1 for row in rows if row["latest_close"] is None)
    performance = account_performance(db, context.user.id)
    recent = list(
        db.scalars(
            select(JudgmentVersion)
            .where(JudgmentVersion.user_id == context.user.id)
            .order_by(JudgmentVersion.created_at.desc())
            .limit(5)
        )
    )
    instruments = (
        {
            item.id: item
            for item in db.scalars(
                select(Instrument).where(
                    Instrument.id.in_([entry.instrument_id for entry in recent])
                )
            )
        }
        if recent
        else {}
    )
    latest_plans = list(
        db.execute(
            select(StockPositionPlan, StockPositionPlanVersion, Instrument)
            .join(
                StockPositionPlanVersion,
                (StockPositionPlanVersion.plan_id == StockPositionPlan.id)
                & (StockPositionPlanVersion.version_no == StockPositionPlan.current_version),
            )
            .join(Instrument, Instrument.id == StockPositionPlan.instrument_id)
            .where(StockPositionPlan.user_id == context.user.id)
        )
    )
    role_values: dict[str, Decimal] = {
        "FORWARD": Decimal("0"),
        "MIDFIELD": Decimal("0"),
        "DEFENSE": Decimal("0"),
        "UNCLASSIFIED": Decimal("0"),
    }
    rows_by_instrument = {UUID(str(row["instrument_id"])): row for row in rows}
    positioned_instruments: set[UUID] = set()
    for _, version, _ in latest_plans:
        row = rows_by_instrument.get(version.instrument_id)
        if row and row["market_value"] is not None:
            role_values[version.portfolio_role.value] += Decimal(str(row["market_value"]))
            positioned_instruments.add(version.instrument_id)
    role_values["UNCLASSIFIED"] = sum(
        (
            Decimal(str(row["market_value"]))
            for instrument_id, row in rows_by_instrument.items()
            if instrument_id not in positioned_instruments and row["market_value"] is not None
        ),
        Decimal("0"),
    )
    execution = list(
        db.execute(
            select(PlanTrigger, Instrument, PreActionConfirmation)
            .join(Instrument, Instrument.id == PlanTrigger.instrument_id)
            .outerjoin(
                PreActionConfirmation,
                (PreActionConfirmation.trigger_id == PlanTrigger.id)
                & (PreActionConfirmation.user_id == context.user.id),
            )
            .where(PlanTrigger.user_id == context.user.id)
            .order_by(PlanTrigger.triggered_at.desc())
            .limit(8)
        )
    )
    reversed_trade_ids = select(TradeReversal.trade_id).where(
        TradeReversal.user_id == context.user.id
    )
    near_buys: list[dict[str, object]] = []
    plan_version_ids = [version.id for _, version, _ in latest_plans]
    buy_levels_by_version: dict[UUID, list[StockPositionPlanLevelVersion]] = {}
    if plan_version_ids:
        for level in db.scalars(
            select(StockPositionPlanLevelVersion).where(
                StockPositionPlanLevelVersion.plan_version_id.in_(plan_version_ids),
                StockPositionPlanLevelVersion.side == PlanAction.BUY,
                StockPositionPlanLevelVersion.price.is_not(None),
                StockPositionPlanLevelVersion.status == PositionPlanLevelStatus.UNTRIGGERED,
            )
        ):
            buy_levels_by_version.setdefault(level.plan_version_id, []).append(level)
    for _plan, version, instrument in latest_plans:
        row = rows_by_instrument.get(instrument.id)
        latest = Decimal(str(row["latest_close"])) if row and row["latest_close"] else None
        for level in buy_levels_by_version.get(version.id, []):
            assert level.price is not None
            distance = (latest - level.price) / level.price if latest is not None else None
            if distance is None or distance <= Decimal("0.15"):
                near_buys.append(
                    {
                        "instrument_id": str(instrument.id),
                        "name": instrument.name,
                        "code": instrument.canonical_code,
                        "level": f"B{level.level_no}",
                        "target_price": _decimal(level.price),
                        "latest_price": _decimal(latest),
                        "distance": _decimal(distance),
                    }
                )
    total_assets = cash + known_market_value
    role_structure = [
        {
            "role": role,
            "value": _decimal(value),
            "ratio": _decimal(value / total_assets) if total_assets else None,
        }
        for role, value in role_values.items()
    ]
    role_structure.append(
        {
            "role": "CASH",
            "value": _decimal(cash),
            "ratio": _decimal(cash / total_assets) if total_assets else None,
        }
    )
    return {
        "as_of": _now().isoformat(),
        "market_as_of": max(
            (str(row["quote_at"]) for row in rows if row.get("quote_at")),
            default=None,
        ),
        "account_facts": account_facts,
        "performance": performance,
        "portfolio_structure": role_structure,
        "summary": {
            "cash": _decimal(cash),
            "market_value": _decimal(known_market_value),
            "total_assets": _decimal(cash + known_market_value),
            "position_count": len(rows),
            "unknown_price_count": unknown_prices,
        },
        "positions": rows,
        "trade_execution": [
            {
                "trigger_id": str(trigger.id),
                "instrument_id": str(instrument.id),
                "name": instrument.name,
                "code": instrument.canonical_code,
                "status": (
                    confirmation.decision.value
                    if confirmation is not None
                    else trigger.status.value
                ),
                "observed_price": _decimal(trigger.observed_price),
                "triggered_at": trigger.triggered_at.isoformat(),
            }
            for trigger, instrument, confirmation in execution
        ],
        "major_risks": [
            {"kind": "DATA", "label": "持仓行情缺失", "count": unknown_prices},
            {
                "kind": "RECONCILIATION",
                "label": "账户对账差异",
                "count": int(
                    db.scalar(
                        select(func.count())
                        .select_from(ReconciliationIssue)
                        .where(
                            ReconciliationIssue.user_id == context.user.id,
                            ReconciliationIssue.status == ReconciliationStatus.OPEN,
                        )
                    )
                    or 0
                ),
            },
            {
                "kind": "UNPLANNED",
                "label": "无投前确认成交",
                "count": int(
                    db.scalar(
                        select(func.count())
                        .select_from(Trade)
                        .where(
                            Trade.user_id == context.user.id,
                            Trade.confirmation_id.is_(None),
                            Trade.id.not_in(reversed_trade_ids),
                        )
                    )
                    or 0
                ),
            },
        ],
        "near_buy_levels": sorted(
            near_buys,
            key=lambda item: (
                Decimal(str(item["distance"])) if item["distance"] is not None else Decimal("999")
            ),
        )[:8],
        "recent_decisions": [
            {
                "id": str(entry.id),
                "instrument_id": str(entry.instrument_id),
                "instrument_name": instruments[entry.instrument_id].name,
                "version_no": entry.version_no,
                "thesis": entry.thesis,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in recent
        ],
    }


@router.get("/stocks/{instrument_id}/snapshot")
def stock_snapshot(
    instrument_id: UUID,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    """Return the traceable market and holding summary used by the stock workspace."""
    set_user_context(db, context.user.id)
    instrument = db.get(Instrument, instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到股票"},
        )

    all_rows = _position_rows(db, context.user.id)
    rows = [row for row in all_rows if row["instrument_id"] == str(instrument_id)]
    price, bar, quote, quote_status, quote_fallback = _latest_market_price(db, instrument_id)
    quantity = sum((Decimal(str(row["quantity"])) for row in rows), Decimal("0"))
    sellable_quantity = sum((Decimal(str(row["sellable_quantity"])) for row in rows), Decimal("0"))
    total_cost = sum((Decimal(str(row["total_cost"])) for row in rows), Decimal("0"))
    realized_pnl = sum((Decimal(str(row["realized_pnl"])) for row in rows), Decimal("0"))
    average_cost = total_cost / quantity if quantity else Decimal("0")
    market_value = quantity * price if price is not None else None
    unrealized_pnl = market_value - total_cost if market_value is not None else None
    holding_return = (
        unrealized_pnl / total_cost if unrealized_pnl is not None and total_cost else None
    )
    total_assets = _cash(db, context.user.id) + sum(
        (Decimal(str(row["market_value"])) for row in all_rows if row["market_value"] is not None),
        Decimal("0"),
    )
    portfolio_weight = (
        market_value / total_assets if market_value is not None and total_assets else None
    )

    return {
        "instrument_id": str(instrument_id),
        "latest_price": _decimal(price),
        "market_date": bar.trade_date.isoformat() if bar else None,
        "quote_at": quote.quote_at.isoformat() if quote else None,
        "quote_status": quote_status,
        "quote_fallback": quote_fallback,
        "quantity": _decimal(quantity),
        "sellable_quantity": _decimal(sellable_quantity),
        "average_cost": _decimal(average_cost),
        "total_cost": _decimal(total_cost),
        "market_value": _decimal(market_value),
        "unrealized_pnl": _decimal(unrealized_pnl),
        "holding_return": _decimal(holding_return),
        "portfolio_weight": _decimal(portfolio_weight),
        "realized_pnl": _decimal(realized_pnl),
        "account_count": len(rows),
    }


@router.get("/risk")
def risk_overview(
    db: Session = Depends(get_db), context: AuthContext = Depends(get_auth_context)
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    rows = _position_rows(db, context.user.id)
    account_facts = _account_fact_freshness(db, context.user.id)
    cash = _cash(db, context.user.id)
    market_values = [Decimal(str(row["market_value"])) for row in rows if row["market_value"]]
    total_market = sum(market_values, Decimal("0"))
    total_assets = total_market + cash
    for row in rows:
        value = Decimal(str(row["market_value"])) if row["market_value"] else None
        row["weight"] = (
            _decimal(value / total_assets) if value is not None and total_assets else None
        )
        if row["bear_price"] and row["latest_close"]:
            current = Decimal(str(row["latest_close"]))
            bear = Decimal(str(row["bear_price"]))
            row["bear_downside"] = _decimal((bear - current) / current)
        else:
            row["bear_downside"] = None
    sorted_values = sorted(market_values, reverse=True)
    settings = db.scalar(select(RiskSetting).where(RiskSetting.user_id == context.user.id))
    stale_prices = 0
    stale_market_dates: dict[tuple[str, date], int] = {}
    local_today = _now().astimezone(SHANGHAI).date()
    market_date_keys = {
        (
            str(cast(dict[str, object], row["instrument"])["exchange"]),
            date.fromisoformat(str(row["market_date"])),
        )
        for row in rows
        if row["market_date"] and date.fromisoformat(str(row["market_date"])) < local_today
    }
    for exchange, market_date in market_date_keys:
        calendar_rows = list(
            db.execute(
                select(TradingCalendarDay.is_open).where(
                    TradingCalendarDay.exchange == exchange,
                    TradingCalendarDay.calendar_date > market_date,
                    TradingCalendarDay.calendar_date <= local_today,
                )
            )
        )
        stale_market_dates[(exchange, market_date)] = (
            sum(bool(is_open) for (is_open,) in calendar_rows) if calendar_rows else 3
        )
    for row in rows:
        if row.get("quote_status") in {"LIVE", "CLOSED"}:
            continue
        if row.get("quote_status") == "STALE":
            stale_prices += 1
            continue
        if not row["market_date"]:
            stale_prices += 1
            continue
        market_date = date.fromisoformat(str(row["market_date"]))
        if market_date >= local_today:
            continue
        instrument_data = row["instrument"]
        exchange = str(instrument_data["exchange"]) if isinstance(instrument_data, dict) else ""
        if stale_market_dates[(exchange, market_date)] > 2:
            stale_prices += 1
    stale_valuations = sum(
        1
        for row in rows
        if not row["valuation_valid_until"]
        or datetime.fromisoformat(str(row["valuation_valid_until"])) <= _now()
    )
    unplanned = int(
        db.scalar(
            select(func.count())
            .select_from(Trade)
            .where(
                Trade.user_id == context.user.id,
                Trade.confirmation_id.is_(None),
                Trade.id.not_in(
                    select(TradeReversal.trade_id).where(TradeReversal.user_id == context.user.id)
                ),
            )
        )
        or 0
    )
    reconciliation = int(
        db.scalar(
            select(func.count())
            .select_from(ReconciliationIssue)
            .where(
                ReconciliationIssue.user_id == context.user.id,
                ReconciliationIssue.status == ReconciliationStatus.OPEN,
            )
        )
        or 0
    )
    value_map: dict[UUID, Decimal] = {}
    for row in rows:
        if row["market_value"] is None or Decimal(str(row["market_value"])) <= 0:
            continue
        instrument_id = UUID(str(row["instrument_id"]))
        value_map[instrument_id] = value_map.get(instrument_id, Decimal("0")) + Decimal(
            str(row["market_value"])
        )
    quantitative = riskfolio_analysis(db, context.user.id, value_map)
    contribution_map = {
        str(item["instrument_id"]): item["contribution"]
        for item in quantitative.get("risk_contributions", [])
    }
    for row in rows:
        row["risk_contribution"] = contribution_map.get(str(row["instrument_id"]))
    return {
        "as_of": _now().isoformat(),
        "market_as_of": max(
            (str(row["quote_at"]) for row in rows if row.get("quote_at")),
            default=None,
        ),
        "account_facts": account_facts,
        "quantitative": quantitative,
        "metrics": {
            "cash_ratio": _decimal(cash / total_assets) if total_assets else None,
            "largest_position_ratio": _decimal(max(market_values) / total_assets)
            if market_values and total_assets
            else None,
            "top_five_ratio": _decimal(sum(sorted_values[:5], Decimal("0")) / total_assets)
            if total_assets
            else None,
            "t1_locked_quantity": _decimal(
                sum(
                    (
                        Decimal(str(row["quantity"])) - Decimal(str(row["sellable_quantity"]))
                        for row in rows
                    ),
                    Decimal("0"),
                )
            ),
            "stale_price_count": stale_prices,
            "stale_valuation_count": stale_valuations,
            "unplanned_trade_count": unplanned,
            "reconciliation_issue_count": reconciliation,
        },
        "limits": {
            "single_position_limit": _decimal(settings.single_position_limit) if settings else None,
            "top_five_limit": _decimal(settings.top_five_limit) if settings else None,
            "minimum_cash_ratio": _decimal(settings.minimum_cash_ratio) if settings else None,
            "benchmark_code": settings.benchmark_code if settings else "000300.SH",
            "version": settings.version if settings else 0,
        },
        "positions": rows,
    }


@router.get("/risk/correlation")
def risk_correlation(
    window_days: int = Query(default=120),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    if window_days not in {60, 120, 250}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_WINDOW", "message": "相关性周期只支持60、120、250日"},
        )
    set_user_context(db, context.user.id)
    instrument_ids = list(
        dict.fromkeys(
            db.scalars(
                select(PositionProjection.instrument_id).where(
                    PositionProjection.user_id == context.user.id,
                    PositionProjection.quantity > 0,
                )
            )
        )
    )
    result = portfolio_correlation(db, instrument_ids, window_days)
    instruments = {
        str(item.id): item
        for item in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
    }
    result["instruments"] = [
        {
            "id": instrument_id,
            "name": instruments[instrument_id].name,
            "canonical_code": instruments[instrument_id].canonical_code,
        }
        for instrument_id in result["instrument_ids"]
        if instrument_id in instruments
    ]
    return cast(dict[str, object], result)


@router.put("/risk/settings")
def update_risk_settings(
    payload: RiskSettingsUpdate,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    record = db.scalar(select(RiskSetting).where(RiskSetting.user_id == context.user.id))
    if record is None:
        if payload.version != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "风险设置已发生变化",
                    "latest_version": 0,
                },
            )
        record = RiskSetting(user_id=context.user.id)
        db.add(record)
    elif record.version != payload.version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "风险设置已发生变化",
                "latest_version": record.version,
            },
        )
    record.single_position_limit = payload.single_position_limit
    record.top_five_limit = payload.top_five_limit
    record.minimum_cash_ratio = payload.minimum_cash_ratio
    record.benchmark_code = payload.benchmark_code
    record.version = (record.version or 0) + 1
    db.commit()
    return {
        "single_position_limit": _decimal(record.single_position_limit),
        "top_five_limit": _decimal(record.top_five_limit),
        "minimum_cash_ratio": _decimal(record.minimum_cash_ratio),
        "benchmark_code": record.benchmark_code,
        "version": record.version,
    }


@router.get("/opportunities", response_model=list[OpportunityResponse])
def list_opportunities(
    status_filter: str | None = Query(default=None, alias="status"),
    track_filter: str | None = Query(default=None, alias="track"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> list[Opportunity]:
    set_user_context(db, context.user.id)
    query = (
        select(Opportunity)
        .options(selectinload(Opportunity.instrument))
        .where(Opportunity.user_id == context.user.id)
    )
    if status_filter:
        query = query.where(Opportunity.status == status_filter)
    if track_filter:
        query = query.where(Opportunity.track_type == track_filter)
    return list(db.scalars(query.order_by(Opportunity.priority, Opportunity.updated_at.desc())))


@router.post(
    "/opportunities", response_model=OpportunityResponse, status_code=status.HTTP_201_CREATED
)
def create_opportunity(
    payload: OpportunityCreate,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> Opportunity:
    set_user_context(db, context.user.id)
    instrument = db.get(Instrument, payload.instrument_id)
    if instrument is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到证券"},
        )
    existing = db.scalar(
        select(Opportunity).where(
            Opportunity.user_id == context.user.id,
            Opportunity.instrument_id == payload.instrument_id,
        )
    )
    if existing:
        return existing
    record = Opportunity(user_id=context.user.id, **payload.model_dump())
    db.add(record)
    db.flush()
    db.add(
        OpportunityStatusEvent(
            user_id=context.user.id,
            opportunity_id=record.id,
            from_status=None,
            to_status=record.status,
            reason="手工加入机会池",
        )
    )
    db.commit()
    db.refresh(record)
    return record


@router.put("/opportunities/{opportunity_id}", response_model=OpportunityResponse)
def update_opportunity(
    opportunity_id: UUID,
    payload: OpportunityUpdate,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> Opportunity:
    set_user_context(db, context.user.id)
    record = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id, Opportunity.user_id == context.user.id
        )
    )
    if record is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "OPPORTUNITY_NOT_FOUND", "message": "未找到机会"},
        )
    if record.version != payload.version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "机会已被更新",
                "latest_version": record.version,
            },
        )
    old_status = record.status
    old_track = record.track_type
    for key, value in payload.model_dump(exclude={"version", "change_reason"}).items():
        setattr(record, key, value)
    record.version += 1
    if old_status != record.status or old_track != record.track_type:
        db.add(
            OpportunityStatusEvent(
                user_id=context.user.id,
                opportunity_id=record.id,
                from_status=old_status,
                to_status=record.status,
                reason=payload.change_reason or "调整机会跟踪方式",
            )
        )
    db.commit()
    db.refresh(record)
    return record


def _valuation_response(db: Session, valuation: Valuation) -> ValuationResponse:
    versions = list(
        db.scalars(
            select(ValuationVersion)
            .where(ValuationVersion.valuation_id == valuation.id)
            .order_by(ValuationVersion.version_no.desc())
        )
    )
    return ValuationResponse(
        id=valuation.id,
        instrument_id=valuation.instrument_id,
        bear_price=valuation.bear_price,
        base_price=valuation.base_price,
        bull_price=valuation.bull_price,
        rationale=valuation.rationale,
        source_note=valuation.source_note,
        valid_until=valuation.valid_until,
        draft_version=valuation.draft_version,
        published_version_count=valuation.published_version_count,
        versions=[ValuationVersionResponse.model_validate(item) for item in versions],
    )


@router.get("/stocks/{instrument_id}/valuation", response_model=ValuationResponse)
def get_valuation(
    instrument_id: UUID,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> ValuationResponse:
    set_user_context(db, context.user.id)
    valuation = db.scalar(
        select(Valuation).where(
            Valuation.user_id == context.user.id, Valuation.instrument_id == instrument_id
        )
    )
    if valuation is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "VALUATION_NOT_FOUND", "message": "尚未建立估值"},
        )
    return _valuation_response(db, valuation)


@router.put("/stocks/{instrument_id}/valuation", response_model=ValuationResponse)
def save_valuation(
    instrument_id: UUID,
    payload: ValuationDraft,
    expected_version: int = Header(alias="If-Match-Version"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> ValuationResponse:
    set_user_context(db, context.user.id)
    if db.get(Instrument, instrument_id) is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到证券"},
        )
    valuation = db.scalar(
        select(Valuation).where(
            Valuation.user_id == context.user.id, Valuation.instrument_id == instrument_id
        )
    )
    if valuation is None:
        if expected_version != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "估值草稿已发生变化",
                    "latest_version": 0,
                },
            )
        valuation = Valuation(
            user_id=context.user.id, instrument_id=instrument_id, **payload.model_dump()
        )
        db.add(valuation)
    else:
        if valuation.draft_version != expected_version:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "估值草稿已发生变化",
                    "latest_version": valuation.draft_version,
                },
            )
        for key, value in payload.model_dump().items():
            setattr(valuation, key, value)
        valuation.draft_version += 1
    db.commit()
    db.refresh(valuation)
    return _valuation_response(db, valuation)


@router.post("/stocks/{instrument_id}/valuation/publish", response_model=ValuationVersionResponse)
def publish_valuation(
    instrument_id: UUID,
    payload: PublishRequest,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> ValuationVersion:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(ValuationVersion).where(
            ValuationVersion.user_id == context.user.id,
            ValuationVersion.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    valuation = db.scalar(
        select(Valuation).where(
            Valuation.user_id == context.user.id, Valuation.instrument_id == instrument_id
        )
    )
    if valuation is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "VALUATION_NOT_FOUND", "message": "请先保存估值草稿"},
        )
    if valuation.published_version_count and not payload.change_reason:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "CHANGE_REASON_REQUIRED", "message": "修改正式估值必须填写原因"},
        )
    version = ValuationVersion(
        user_id=context.user.id,
        valuation_id=valuation.id,
        instrument_id=instrument_id,
        version_no=valuation.published_version_count + 1,
        bear_price=valuation.bear_price,
        base_price=valuation.base_price,
        bull_price=valuation.bull_price,
        rationale=valuation.rationale,
        source_note=valuation.source_note,
        valid_until=valuation.valid_until,
        change_reason=payload.change_reason,
        idempotency_key=idempotency_key,
    )
    valuation.published_version_count += 1
    valuation.last_published_draft_version = valuation.draft_version
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def _empty_position_plan(instrument_id: UUID) -> PositionPlanResponse:
    return PositionPlanResponse(
        id=None,
        instrument_id=instrument_id,
        version=0,
        portfolio_role=None,
        target_quantity=Decimal("0"),
        target_weight=Decimal("0"),
        levels=[
            PositionPlanLevelResponse(
                side=side,
                level_no=level_no,
                price=None,
                quantity=None,
                status=PositionPlanLevelStatus.UNTRIGGERED,
            )
            for side in PlanAction
            for level_no in range(1, 5)
        ],
        updated_at=None,
    )


def _position_plan_response(
    db: Session,
    plan: StockPositionPlan,
    version: StockPositionPlanVersion,
) -> PositionPlanResponse:
    levels = list(
        db.scalars(
            select(StockPositionPlanLevelVersion)
            .where(StockPositionPlanLevelVersion.plan_version_id == version.id)
            .order_by(
                StockPositionPlanLevelVersion.side,
                StockPositionPlanLevelVersion.level_no,
            )
        )
    )
    automatic_triggers = {
        item.position_plan_level_version_id: item
        for item in db.scalars(
            select(PlanTrigger).where(
                PlanTrigger.user_id == plan.user_id,
                PlanTrigger.position_plan_level_version_id.in_([item.id for item in levels]),
            )
        )
        if item.position_plan_level_version_id is not None
    }
    trigger_ids = [
        item.trigger_id or (
            automatic_triggers[item.id].id if item.id in automatic_triggers else None
        )
        for item in levels
    ]
    confirmations = {
        item.trigger_id: item.decision.value
        for item in db.scalars(
            select(PreActionConfirmation).where(
                PreActionConfirmation.user_id == plan.user_id,
                PreActionConfirmation.trigger_id.in_(
                    [item for item in trigger_ids if item is not None]
                ),
            )
        )
    }
    return PositionPlanResponse(
        id=plan.id,
        instrument_id=plan.instrument_id,
        version=version.version_no,
        portfolio_role=version.portfolio_role,
        target_quantity=version.target_quantity,
        target_weight=version.target_weight,
        levels=[
            PositionPlanLevelResponse(
                id=item.id,
                side=item.side,
                level_no=item.level_no,
                price=item.price,
                quantity=item.quantity,
                status=(
                    PositionPlanLevelStatus.TRIGGERED
                    if item.status is PositionPlanLevelStatus.UNTRIGGERED
                    and item.id in automatic_triggers
                    else item.status
                ),
                trigger_id=(
                    item.trigger_id
                    or (automatic_triggers[item.id].id if item.id in automatic_triggers else None)
                ),
                confirmation_status=(
                    confirmations.get(item.trigger_id)
                    if item.trigger_id is not None
                    else confirmations.get(automatic_triggers[item.id].id)
                    if item.id in automatic_triggers
                    else None
                ),
            )
            for item in levels
        ],
        updated_at=plan.updated_at,
    )


@router.get(
    "/stocks/{instrument_id}/position-plan",
    response_model=PositionPlanResponse,
)
def get_position_plan(
    instrument_id: UUID,
    response: Response,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> PositionPlanResponse:
    set_user_context(db, context.user.id)
    if db.get(Instrument, instrument_id) is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到股票"},
        )
    plan = db.scalar(
        select(StockPositionPlan).where(
            StockPositionPlan.user_id == context.user.id,
            StockPositionPlan.instrument_id == instrument_id,
        )
    )
    if plan is None:
        response.headers["ETag"] = '"0"'
        return _empty_position_plan(instrument_id)
    version = db.scalar(
        select(StockPositionPlanVersion).where(
            StockPositionPlanVersion.plan_id == plan.id,
            StockPositionPlanVersion.version_no == plan.current_version,
        )
    )
    assert version is not None
    response.headers["ETag"] = f'"{version.version_no}"'
    return _position_plan_response(db, plan, version)


def _legacy_tier_trigger(
    db: Session,
    user_id: UUID,
    instrument_id: UUID,
    side: PlanAction,
    level_no: int,
    price: Decimal,
    quantity: Decimal,
    version_id: UUID,
) -> tuple[ActionPlan, PlanTrigger]:
    key = f"position-tier-{version_id}-{side.value}-{level_no}"
    now = _now()
    legacy = ActionPlan(
        user_id=user_id,
        instrument_id=instrument_id,
        current_version=1,
        status=PlanStatus.TRIGGERED,
        creation_idempotency_key=key,
    )
    db.add(legacy)
    db.flush()
    legacy_version = ActionPlanVersion(
        plan_id=legacy.id,
        user_id=user_id,
        instrument_id=instrument_id,
        version_no=1,
        status=PlanVersionStatus.TRIGGERED,
        action=side,
        trigger_kind=(
            TriggerKind.PRICE_AT_OR_BELOW
            if side is PlanAction.BUY
            else TriggerKind.PRICE_AT_OR_ABOVE
        ),
        trigger_price=price,
        planned_quantity=quantity,
        rationale=f"四档持仓计划 {side.value[0]}{level_no}",
        preconditions="由个股档案四档持仓计划手工触发",
        risk_controls="行动前确认不代表成交，账户仅由真实成交事实改变",
        valid_from=now,
        valid_until=now + timedelta(days=3650),
        idempotency_key=key,
    )
    db.add(legacy_version)
    db.flush()
    trigger = PlanTrigger(
        user_id=user_id,
        instrument_id=instrument_id,
        plan_id=legacy.id,
        plan_version_id=legacy_version.id,
        source=TriggerSource.MANUAL,
        status=TriggerStatus.OPEN,
        observed_price=price,
        idempotency_key=f"tier-trigger-{version_id}-{side.value}-{level_no}",
    )
    db.add(trigger)
    db.flush()
    return legacy, trigger


@router.put(
    "/stocks/{instrument_id}/position-plan",
    response_model=PositionPlanResponse,
    dependencies=[Depends(require_csrf)],
)
def save_position_plan(
    instrument_id: UUID,
    payload: PositionPlanUpdate,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> PositionPlanResponse:
    set_user_context(db, context.user.id)
    if db.get(Instrument, instrument_id) is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到股票"},
        )
    try:
        expected_version = int(if_match.strip('"'))
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_IF_MATCH", "message": "计划版本号格式不正确"},
        ) from exc

    retry_version = db.scalar(
        select(StockPositionPlanVersion).where(
            StockPositionPlanVersion.user_id == context.user.id,
            StockPositionPlanVersion.idempotency_key == idempotency_key,
        )
    )
    if retry_version is not None:
        retry_plan = db.get(StockPositionPlan, retry_version.plan_id)
        assert retry_plan is not None
        response.headers["ETag"] = f'"{retry_version.version_no}"'
        return _position_plan_response(db, retry_plan, retry_version)

    plan = db.scalar(
        select(StockPositionPlan).where(
            StockPositionPlan.user_id == context.user.id,
            StockPositionPlan.instrument_id == instrument_id,
        )
    )
    if plan is None:
        if expected_version != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "持仓计划已发生变化，请刷新后重试",
                    "latest_version": 0,
                },
            )
        plan = StockPositionPlan(user_id=context.user.id, instrument_id=instrument_id)
        db.add(plan)
        db.flush()
        previous_levels: dict[tuple[PlanAction, int], StockPositionPlanLevelVersion] = {}
    else:
        if plan.current_version != expected_version:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "持仓计划已发生变化，请刷新后重试",
                    "latest_version": plan.current_version,
                },
            )
        previous_version = db.scalar(
            select(StockPositionPlanVersion).where(
                StockPositionPlanVersion.plan_id == plan.id,
                StockPositionPlanVersion.version_no == plan.current_version,
            )
        )
        assert previous_version is not None
        previous_levels = {
            (item.side, item.level_no): item
            for item in db.scalars(
                select(StockPositionPlanLevelVersion).where(
                    StockPositionPlanLevelVersion.plan_version_id == previous_version.id
                )
            )
        }

    next_version = plan.current_version + 1
    version = StockPositionPlanVersion(
        plan_id=plan.id,
        user_id=context.user.id,
        instrument_id=instrument_id,
        version_no=next_version,
        portfolio_role=payload.portfolio_role,
        target_quantity=payload.target_quantity,
        target_weight=payload.target_weight,
        idempotency_key=idempotency_key,
    )
    db.add(version)
    db.flush()

    for requested in payload.levels:
        previous = previous_levels.get((requested.side, requested.level_no))
        changed_values = previous is None or (
            previous.price != requested.price or previous.quantity != requested.quantity
        )
        if (
            previous is not None
            and previous.status
            in {
                PositionPlanLevelStatus.EXECUTED,
                PositionPlanLevelStatus.IGNORED,
            }
            and changed_values
            and requested.status is not PositionPlanLevelStatus.UNTRIGGERED
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "CLOSED_LEVEL_MUST_RESET",
                    "message": "修改已关闭档位时，请先把状态重置为未触发",
                },
            )

        legacy_plan_id = previous.legacy_plan_id if previous and not changed_values else None
        trigger_id = previous.trigger_id if previous and not changed_values else None
        previous_trigger = db.get(PlanTrigger, trigger_id) if trigger_id else None

        if requested.status is PositionPlanLevelStatus.EXECUTED:
            confirmation = (
                db.scalar(
                    select(PreActionConfirmation).where(
                        PreActionConfirmation.user_id == context.user.id,
                        PreActionConfirmation.trigger_id == trigger_id,
                        PreActionConfirmation.decision == ConfirmationDecision.PROCEED,
                    )
                )
                if trigger_id
                else None
            )
            if confirmation is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    detail={
                        "code": "PRE_ACTION_CONFIRMATION_REQUIRED",
                        "message": "标记已执行前必须先完成投前确认",
                    },
                )
        elif requested.status is PositionPlanLevelStatus.IGNORED:
            if previous_trigger and previous_trigger.status is TriggerStatus.OPEN:
                previous_trigger.status = TriggerStatus.DISMISSED
        elif requested.status is PositionPlanLevelStatus.TRIGGERED and (
            previous is None
            or previous.status is not PositionPlanLevelStatus.TRIGGERED
            or changed_values
        ):
            if requested.price is None or requested.quantity is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "EMPTY_LEVEL", "message": "触发前必须填写价格和股数"},
                )
            if previous_trigger and previous_trigger.status is TriggerStatus.OPEN:
                previous_trigger.status = TriggerStatus.DISMISSED
            legacy, trigger = _legacy_tier_trigger(
                db,
                context.user.id,
                instrument_id,
                requested.side,
                requested.level_no,
                requested.price,
                requested.quantity,
                version.id,
            )
            legacy_plan_id = legacy.id
            trigger_id = trigger.id

        db.add(
            StockPositionPlanLevelVersion(
                plan_version_id=version.id,
                user_id=context.user.id,
                side=requested.side,
                level_no=requested.level_no,
                price=requested.price,
                quantity=requested.quantity,
                status=requested.status,
                legacy_plan_id=legacy_plan_id,
                trigger_id=trigger_id,
            )
        )

    plan.current_version = next_version
    plan.updated_at = _now()
    db.add(
        TimelineEntry(
            user_id=context.user.id,
            instrument_id=instrument_id,
            source_type="POSITION_PLAN_VERSION",
            source_id=version.id,
            occurred_at=_now(),
            title=f"持仓计划更新至 v{next_version}",
            summary="标的定位与四档买卖计划已保存",
        )
    )
    db.commit()
    response.headers["ETag"] = f'"{next_version}"'
    return _position_plan_response(db, plan, version)


@router.get("/today")
def today_overview(
    db: Session = Depends(get_db), context: AuthContext = Depends(get_auth_context)
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    now = _now()
    review_rows = list(
        db.execute(
            select(ReviewTask, Instrument, JudgmentVersion)
            .join(Instrument, Instrument.id == ReviewTask.instrument_id)
            .join(JudgmentVersion, JudgmentVersion.id == ReviewTask.judgment_version_id)
            .where(
                ReviewTask.user_id == context.user.id,
                ReviewTask.status == ReviewTaskStatus.PENDING,
                ReviewTask.due_at <= now + timedelta(days=7),
            )
            .order_by(ReviewTask.due_at)
        )
    )
    manual = list(
        db.scalars(
            select(DailyTask)
            .options(selectinload(DailyTask.instrument))
            .where(
                DailyTask.user_id == context.user.id,
                DailyTask.status.in_([DailyTaskStatus.PENDING, DailyTaskStatus.IN_PROGRESS]),
            )
            .order_by(DailyTask.is_mandatory.desc(), DailyTask.due_at)
        )
    )
    expired_plans = int(
        db.scalar(
            select(func.count())
            .select_from(ActionPlanVersion)
            .where(
                ActionPlanVersion.user_id == context.user.id, ActionPlanVersion.valid_until <= now
            )
        )
        or 0
    )
    triggered = int(
        db.scalar(
            select(func.count(PlanTrigger.id))
            .select_from(PlanTrigger)
            .where(
                PlanTrigger.user_id == context.user.id,
                PlanTrigger.status == TriggerStatus.OPEN,
            )
        )
        or 0
    )
    mandatory = [
        DailyTaskResponse.model_validate(item).model_dump(mode="json")
        for item in manual
        if item.is_mandatory or item.due_at <= now
    ]
    regular = [
        DailyTaskResponse.model_validate(item).model_dump(mode="json")
        for item in manual
        if item not in [x for x in manual if x.is_mandatory or x.due_at <= now]
    ]
    return {
        "as_of": now.isoformat(),
        "review_plan": [
            {
                "id": str(task.id),
                "instrument_id": str(instrument.id),
                "instrument": {
                    "name": instrument.name,
                    "canonical_code": instrument.canonical_code,
                },
                "due_at": task.due_at.isoformat(),
                "overdue": task.due_at <= now,
                "judgment_version": judgment.version_no,
                "thesis": judgment.thesis,
                "invalidation_conditions": judgment.invalidation_conditions,
            }
            for task, instrument, judgment in review_rows
        ],
        "must_handle": mandatory,
        "today_plan": regular[:5],
        "backlog_count": max(0, len(regular) - 5),
        "system_counts": {
            "expired_plans": expired_plans,
            "unconfirmed_triggers": triggered,
        },
    }


@router.post("/today/tasks", response_model=DailyTaskResponse, status_code=status.HTTP_201_CREATED)
def create_daily_task(
    payload: DailyTaskCreate,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> DailyTask:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(DailyTask).where(
            DailyTask.user_id == context.user.id, DailyTask.idempotency_key == idempotency_key
        )
    )
    if existing:
        return existing
    task = DailyTask(
        user_id=context.user.id,
        task_type="MANUAL",
        is_mandatory=False,
        idempotency_key=idempotency_key,
        **payload.model_dump(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _operating_metrics(db: Session, user_id: UUID, start: date, end: date) -> dict[str, object]:
    start_at = datetime.combine(start, datetime.min.time(), tzinfo=UTC)
    end_at = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    task_total = int(
        db.scalar(
            select(func.count())
            .select_from(DailyTask)
            .where(
                DailyTask.user_id == user_id,
                DailyTask.due_at >= start_at,
                DailyTask.due_at < end_at,
            )
        )
        or 0
    )
    task_done = int(
        db.scalar(
            select(func.count())
            .select_from(DailyTask)
            .where(
                DailyTask.user_id == user_id,
                DailyTask.due_at >= start_at,
                DailyTask.due_at < end_at,
                DailyTask.status == DailyTaskStatus.COMPLETED,
            )
        )
        or 0
    )
    trades = int(
        db.scalar(
            select(func.count())
            .select_from(Trade)
            .where(
                Trade.user_id == user_id, Trade.executed_at >= start_at, Trade.executed_at < end_at
            )
        )
        or 0
    )
    unplanned = int(
        db.scalar(
            select(func.count())
            .select_from(Trade)
            .where(
                Trade.user_id == user_id,
                Trade.executed_at >= start_at,
                Trade.executed_at < end_at,
                Trade.confirmation_id.is_(None),
            )
        )
        or 0
    )
    period_trades = list(
        db.scalars(
            select(Trade)
            .options(selectinload(Trade.instrument))
            .where(
                Trade.user_id == user_id,
                Trade.executed_at >= start_at,
                Trade.executed_at < end_at,
            )
        )
    )
    result_context = load_result_context(db, user_id, period_trades)
    result_summary = summarize_trade_results(
        period_trades, result_context, load_process_context(db, user_id, period_trades)
    )
    verification_tasks = int(
        db.scalar(
            select(func.count())
            .select_from(DailyTask)
            .where(
                DailyTask.user_id == user_id,
                DailyTask.task_type == "ACCOUNT_VERIFICATION",
                DailyTask.due_at >= start_at,
                DailyTask.due_at < end_at,
            )
        )
        or 0
    )
    completed_verifications = int(
        db.scalar(
            select(func.count())
            .select_from(DailyTask)
            .where(
                DailyTask.user_id == user_id,
                DailyTask.task_type == "ACCOUNT_VERIFICATION",
                DailyTask.due_at >= start_at,
                DailyTask.due_at < end_at,
                DailyTask.status == DailyTaskStatus.COMPLETED,
            )
        )
        or 0
    )
    account_facts = _account_fact_freshness(db, user_id)
    return {
        "task_total": task_total,
        "task_completed": task_done,
        "task_completion_ratio": _decimal(Decimal(task_done) / Decimal(task_total))
        if task_total
        else None,
        "trade_count": trades,
        "unplanned_trade_count": unplanned,
        "trade_result_complete_count": result_summary["evidence_counts"]["complete"],
        "trade_result_pending_count": result_summary["evidence_counts"]["pending"],
        "trade_result_missing_count": result_summary["evidence_counts"]["missing"],
        "trade_result_summary": result_summary,
        "account_verification": {
            "task_count": verification_tasks,
            "completed_count": completed_verifications,
            "timely_ratio": _decimal(
                Decimal(completed_verifications) / Decimal(verification_tasks)
            )
            if verification_tasks
            else None,
            "unverified_trade_count": account_facts["unverified_trade_count"],
            "open_reconciliation_count": account_facts["open_reconciliation_count"],
        },
    }


@router.get("/review-day")
def review_day_overview(
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    now = _now()
    account_facts = _account_fact_freshness(db, context.user.id)
    trades = list(
        db.scalars(
            select(Trade)
            .options(selectinload(Trade.instrument))
            .where(Trade.user_id == context.user.id)
            .order_by(Trade.executed_at.desc())
        )
    )
    reversed_ids = set(
        db.scalars(select(TradeReversal.trade_id).where(TradeReversal.user_id == context.user.id))
    )
    trades = [trade for trade in trades if trade.id not in reversed_ids]
    result_context = load_result_context(db, context.user.id, trades)
    process_context = load_process_context(db, context.user.id, trades)
    stored = {
        (item.trade_id, item.horizon): item
        for item in db.scalars(
            select(PlanExecutionReview).where(PlanExecutionReview.user_id == context.user.id)
        )
    }
    checks: list[dict[str, object]] = []
    due_count = 0
    completed_count = 0
    for trade in trades:
        process = build_process_evidence(trade, process_context)
        future_open_dates = [
            open_date for open_date in result_context.calendar_dates if open_date > trade.trade_date
        ]
        for horizon in (30, 60, 90):
            target_date = (
                future_open_dates[horizon - 1] if len(future_open_dates) >= horizon else None
            )
            due = target_date is not None and target_date <= date.today()
            review = stored.get((trade.id, horizon))
            if due and (review is None or review.status != ExecutionReviewStatus.COMPLETED):
                due_count += 1
            if review and review.status == ExecutionReviewStatus.COMPLETED:
                completed_count += 1
            checks.append(
                {
                    "trade_id": str(trade.id),
                    "instrument_id": str(trade.instrument_id),
                    "instrument": {
                        "name": trade.instrument.name,
                        "canonical_code": trade.instrument.canonical_code,
                    },
                    "trade_date": trade.trade_date.isoformat(),
                    "side": trade.side.value,
                    "price": _decimal(trade.price),
                    "quantity": _decimal(trade.quantity),
                    "horizon": horizon,
                    "target_date": target_date.isoformat() if target_date else None,
                    "due": due,
                    "status": review.status.value if review else "PENDING",
                    "version": review.version if review else 0,
                    "conclusion": review.conclusion if review else "",
                    "discipline_note": review.discipline_note if review else "",
                    "next_improvement": review.next_improvement if review else "",
                    "process_evidence": process,
                    "market_evidence": build_horizon_evidence(trade, result_context, horizon),
                }
            )
    due_review_tasks = int(
        db.scalar(
            select(func.count())
            .select_from(ReviewTask)
            .where(
                ReviewTask.user_id == context.user.id,
                ReviewTask.status == ReviewTaskStatus.PENDING,
                ReviewTask.due_at <= now,
            )
        )
        or 0
    )
    open_triggers = int(
        db.scalar(
            select(func.count())
            .select_from(PlanTrigger)
            .where(PlanTrigger.user_id == context.user.id, PlanTrigger.status == TriggerStatus.OPEN)
        )
        or 0
    )
    return {
        "as_of": now.isoformat(),
        "overview": {
            "due_judgment_reviews": due_review_tasks,
            "open_confirmations": open_triggers,
            "due_execution_checks": due_count,
            "completed_execution_checks": completed_count,
            "unplanned_trades": sum(trade.confirmation_id is None for trade in trades),
            "unverified_trades": account_facts["unverified_trade_count"],
            "reconciliation_issues": account_facts["open_reconciliation_count"],
        },
        "account_facts": account_facts,
        "execution_checks": checks,
    }


@router.put("/review-day/executions/{trade_id}/{horizon}", dependencies=[Depends(require_csrf)])
def save_execution_review(
    trade_id: UUID,
    horizon: int,
    payload: ExecutionReviewUpdate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    if horizon not in {30, 60, 90}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_HORIZON", "message": "复盘周期只支持30、60、90天"},
        )
    set_user_context(db, context.user.id)
    trade = db.scalar(select(Trade).where(Trade.id == trade_id, Trade.user_id == context.user.id))
    if trade is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail={"code": "TRADE_NOT_FOUND", "message": "成交不存在"}
        )
    target_date = db.scalar(
        select(TradingCalendarDay.calendar_date)
        .where(
            TradingCalendarDay.exchange == Exchange.SSE,
            TradingCalendarDay.is_open.is_(True),
            TradingCalendarDay.calendar_date > trade.trade_date,
        )
        .order_by(TradingCalendarDay.calendar_date)
        .offset(horizon - 1)
        .limit(1)
    )
    if target_date is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "TRADING_CALENDAR_MISSING",
                "message": "交易日历不足，暂不能完成该周期复盘",
            },
        )
    if target_date > date.today():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "REVIEW_NOT_DUE", "message": "该复盘周期尚未到期"},
        )
    existing_key = db.scalar(
        select(PlanExecutionReview).where(
            PlanExecutionReview.user_id == context.user.id,
            PlanExecutionReview.last_idempotency_key == idempotency_key,
        )
    )
    if existing_key:
        return {
            "id": str(existing_key.id),
            "status": existing_key.status.value,
            "version": existing_key.version,
        }
    review = db.scalar(
        select(PlanExecutionReview).where(
            PlanExecutionReview.user_id == context.user.id,
            PlanExecutionReview.trade_id == trade_id,
            PlanExecutionReview.horizon == horizon,
        )
    )
    if review is None:
        if payload.version != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_CONFLICT", "message": "复盘记录版本已变化"},
            )
        review = PlanExecutionReview(
            user_id=context.user.id,
            trade_id=trade_id,
            horizon=horizon,
            last_idempotency_key=idempotency_key,
        )
        db.add(review)
    elif review.version != payload.version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "VERSION_CONFLICT", "message": "复盘记录版本已变化"},
        )
    review.conclusion = payload.conclusion.strip()
    review.discipline_note = payload.discipline_note.strip()
    review.next_improvement = payload.next_improvement.strip()
    review.status = ExecutionReviewStatus.COMPLETED
    review.completed_at = _now()
    review.last_idempotency_key = idempotency_key
    review.version = (review.version or 0) + 1
    db.commit()
    db.refresh(review)
    return {"id": str(review.id), "status": review.status.value, "version": review.version}


@router.get("/operating-reviews", response_model=list[OperatingReviewResponse])
def list_operating_reviews(
    db: Session = Depends(get_db), context: AuthContext = Depends(get_auth_context)
) -> list[OperatingReview]:
    set_user_context(db, context.user.id)
    return list(
        db.scalars(
            select(OperatingReview)
            .where(OperatingReview.user_id == context.user.id)
            .order_by(OperatingReview.period_start.desc())
        )
    )


@router.get("/operating-reviews/trends", response_model=OperatingReviewTrendsResponse)
def operating_review_trends(
    period_type: OperatingReviewPeriod = Query(default=OperatingReviewPeriod.WEEKLY),
    metric: str = Query(default="plan_linked"),
    limit: int = Query(default=12, ge=1, le=12),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    metric_paths = {
        "plan_linked": ("process_metrics", "plan_linked"),
        "pre_action_confirmed": ("process_metrics", "pre_action_confirmed"),
        "execution_consistent": ("process_metrics", "execution_consistent"),
        "outperformed_20d": ("result_metrics", "outperformed_20d"),
    }
    if metric not in metric_paths:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_TREND_FILTER", "message": "复盘趋势筛选条件无效"},
        )
    set_user_context(db, context.user.id)
    reviews = list(
        db.scalars(
            select(OperatingReview)
            .where(
                OperatingReview.user_id == context.user.id,
                OperatingReview.period_type == period_type,
                OperatingReview.published_version_count > 0,
            )
            .order_by(OperatingReview.period_start.desc())
            .limit(limit)
        )
    )
    points: list[dict[str, object]] = []
    for review in reversed(reviews):
        version = db.scalar(
            select(OperatingReviewVersion).where(
                OperatingReviewVersion.user_id == context.user.id,
                OperatingReviewVersion.review_id == review.id,
                OperatingReviewVersion.version_no == review.published_version_count,
            )
        )
        if version is None:
            continue
        summary = version.metrics_snapshot.get("trade_result_summary", {})
        group, name = metric_paths[metric]
        value = summary.get(group, {}).get(name, {}) if isinstance(summary, dict) else {}
        points.append(
            {
                "review_id": review.id,
                "period_start": review.period_start,
                "period_end": review.period_end,
                "version_no": version.version_no,
                "value": value.get("ratio") if isinstance(value, dict) else None,
                "numerator": value.get("numerator") if isinstance(value, dict) else None,
                "denominator": value.get("denominator") if isinstance(value, dict) else None,
            }
        )
    return {"period_type": period_type, "metric": metric, "points": points}


@router.put("/operating-reviews", response_model=OperatingReviewResponse)
def save_operating_review(
    payload: OperatingReviewDraft,
    expected_version: int = Header(alias="If-Match-Version"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> OperatingReview:
    set_user_context(db, context.user.id)
    if payload.period_end < payload.period_start:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_PERIOD", "message": "周期结束日期不能早于开始日期"},
        )
    review = db.scalar(
        select(OperatingReview).where(
            OperatingReview.user_id == context.user.id,
            OperatingReview.period_type == payload.period_type,
            OperatingReview.period_start == payload.period_start,
        )
    )
    if review is None:
        if expected_version != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "复盘草稿已发生变化",
                    "latest_version": 0,
                },
            )
        review = OperatingReview(
            user_id=context.user.id, metrics_snapshot={}, **payload.model_dump()
        )
        db.add(review)
    else:
        if review.draft_version != expected_version:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "复盘草稿已发生变化",
                    "latest_version": review.draft_version,
                },
            )
        for key, value in payload.model_dump().items():
            setattr(review, key, value)
        review.draft_version += 1
    review.metrics_snapshot = _operating_metrics(
        db, context.user.id, payload.period_start, payload.period_end
    )
    db.commit()
    db.refresh(review)
    return review


@router.post("/operating-reviews/{review_id}/publish")
def publish_operating_review(
    review_id: UUID,
    payload: PublishRequest,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(OperatingReviewVersion).where(
            OperatingReviewVersion.user_id == context.user.id,
            OperatingReviewVersion.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return {
            "id": str(existing.id),
            "version_no": existing.version_no,
            "created_at": existing.created_at.isoformat(),
        }
    review = db.scalar(
        select(OperatingReview).where(
            OperatingReview.id == review_id, OperatingReview.user_id == context.user.id
        )
    )
    if review is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_NOT_FOUND", "message": "未找到运营复盘"},
        )
    if review.published_version_count and not payload.change_reason:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "CHANGE_REASON_REQUIRED", "message": "修改正式复盘必须填写原因"},
        )
    version = OperatingReviewVersion(
        user_id=context.user.id,
        review_id=review.id,
        version_no=review.published_version_count + 1,
        conclusions=review.conclusions,
        priorities=review.priorities,
        metrics_snapshot=review.metrics_snapshot,
        change_reason=payload.change_reason,
        idempotency_key=idempotency_key,
    )
    review.published_version_count += 1
    db.add(version)
    db.commit()
    db.refresh(version)
    return {
        "id": str(version.id),
        "version_no": version.version_no,
        "created_at": version.created_at.isoformat(),
    }


@router.get("/account-facts")
def account_facts(
    db: Session = Depends(get_db), context: AuthContext = Depends(get_auth_context)
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    accounts = list(
        db.scalars(
            select(Account).where(Account.user_id == context.user.id).order_by(Account.created_at)
        )
    )
    connections = list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == context.user.id)
            .order_by(BrokerConnection.created_at.desc())
        )
    )
    sync_jobs = list(
        db.scalars(
            select(BrokerSyncJob)
            .where(BrokerSyncJob.user_id == context.user.id)
            .order_by(BrokerSyncJob.created_at.desc())
            .limit(20)
        )
    )
    issues = list(
        db.scalars(
            select(ReconciliationIssue)
            .where(ReconciliationIssue.user_id == context.user.id)
            .order_by(ReconciliationIssue.created_at.desc())
        )
    )
    reversed_trade_ids = set(
        db.scalars(
            select(TradeReversal.trade_id).where(TradeReversal.user_id == context.user.id)
        ).all()
    )
    trades = list(
        db.scalars(
            select(Trade)
            .options(selectinload(Trade.instrument))
            .where(Trade.user_id == context.user.id)
            .order_by(Trade.executed_at.desc(), Trade.id.desc())
        )
    )
    actions = list(
        db.scalars(
            select(AccountCompanyAction)
            .options(selectinload(AccountCompanyAction.instrument))
            .where(AccountCompanyAction.user_id == context.user.id)
        )
    )
    ledger_entries = list(
        db.scalars(
            select(CashLedgerEntry)
            .where(CashLedgerEntry.user_id == context.user.id)
            .order_by(CashLedgerEntry.occurred_at.desc(), CashLedgerEntry.id.desc())
            .limit(2000)
        )
    )
    trades_by_id = {item.id: item for item in trades}
    trades_by_key = {item.idempotency_key: item for item in trades}
    actions_by_id = {item.id: item for item in actions}
    positions = list(
        db.scalars(
            select(PositionProjection).where(
                PositionProjection.user_id == context.user.id,
                PositionProjection.quantity > 0,
            )
        )
    )
    current_instrument_ids = list({item.instrument_id for item in positions})
    realtime_quotes = {
        item.instrument_id: item
        for item in db.scalars(
            select(LatestQuote).where(LatestQuote.instrument_id.in_(current_instrument_ids))
        )
    }
    latest_position_bars: dict[UUID, DailyBar] = {}
    if current_instrument_ids:
        latest_dates = (
            select(DailyBar.instrument_id, func.max(DailyBar.trade_date).label("trade_date"))
            .where(DailyBar.instrument_id.in_(current_instrument_ids))
            .group_by(DailyBar.instrument_id)
            .subquery()
        )
        latest_position_bars = {
            item.instrument_id: item
            for item in db.scalars(
                select(DailyBar).join(
                    latest_dates,
                    (DailyBar.instrument_id == latest_dates.c.instrument_id)
                    & (DailyBar.trade_date == latest_dates.c.trade_date),
                )
            )
        }
    cash_by_account = {
        account_id: Decimal(amount)
        for account_id, amount in db.execute(
            select(
                CashLedgerEntry.account_id,
                func.coalesce(func.sum(CashLedgerEntry.amount), 0),
            )
            .where(CashLedgerEntry.user_id == context.user.id)
            .group_by(CashLedgerEntry.account_id)
        )
    }
    summaries: dict[UUID, dict[str, object]] = {}
    latest_verifications = {
        account_id: verification
        for account_id, verification in (
            (
                account.id,
                db.scalar(
                    select(AccountVerification)
                    .where(
                        AccountVerification.user_id == context.user.id,
                        AccountVerification.account_id == account.id,
                    )
                    .order_by(AccountVerification.as_of.desc())
                    .limit(1)
                ),
            )
            for account in accounts
        )
        if verification is not None
    }
    opening_snapshots = {
        item.account_id: item
        for item in db.scalars(
            select(AccountOpeningSnapshot).where(
                AccountOpeningSnapshot.user_id == context.user.id
            )
        )
    }
    sellable_by_position = {
        (account_id, instrument_id): Decimal(quantity)
        for account_id, instrument_id, quantity in db.execute(
            select(
                PositionLot.account_id,
                PositionLot.instrument_id,
                func.coalesce(func.sum(PositionLot.remaining_quantity), 0),
            )
            .where(
                PositionLot.user_id == context.user.id,
                PositionLot.sellable_on <= _now().astimezone(SHANGHAI).date(),
            )
            .group_by(PositionLot.account_id, PositionLot.instrument_id)
        )
    }
    now = _now()
    position_rows_by_account: dict[UUID, list[dict[str, object]]] = {}
    for account in accounts:
        account_positions = [item for item in positions if item.account_id == account.id]
        market_value = Decimal("0")
        market_times: list[datetime] = []
        unknown_price_count = 0
        for position in account_positions:
            quote = realtime_quotes.get(position.instrument_id)
            bar = latest_position_bars.get(position.instrument_id)
            quote_status = effective_quote_status(db, quote, now) if quote else None
            price = (
                quote.latest_price
                if quote is not None and quote_status and quote_status.value in {"LIVE", "CLOSED"}
                else bar.close_price
                if bar
                else None
            )
            if price is None:
                unknown_price_count += 1
                continue
            position_value = position.quantity * price
            market_value += position_value
            if quote is not None and quote_status and quote_status.value in {"LIVE", "CLOSED"}:
                market_times.append(quote.quote_at)
            position_rows_by_account.setdefault(account.id, []).append(
                {
                    "instrument": {
                        "id": str(position.instrument_id),
                        "name": position.instrument.name,
                        "canonical_code": position.instrument.canonical_code,
                    },
                    "quantity": _decimal(position.quantity),
                    "sellable_quantity": _decimal(
                        sellable_by_position.get((account.id, position.instrument_id), Decimal("0"))
                    ),
                    "average_cost": _decimal(position.average_cost),
                    "total_cost": _decimal(position.total_cost),
                    "latest_price": _decimal(price),
                    "market_value": _decimal(position_value),
                    "unrealized_pnl": _decimal(position_value - position.total_cost),
                    "quote_status": quote_status.value if quote_status else "MISSING",
                    "quote_at": quote.quote_at.isoformat() if quote else None,
                    "fallback": not bool(
                        quote is not None
                        and quote_status
                        and quote_status.value in {"LIVE", "CLOSED"}
                    ),
                }
            )
        cash = cash_by_account.get(account.id, Decimal("0"))
        account_trades = [
            item
            for item in trades
            if item.account_id == account.id and item.id not in reversed_trade_ids
        ]
        cumulative_fees = sum(
            (item.commission + item.transfer_fee + item.other_fee for item in account_trades),
            Decimal("0"),
        )
        cumulative_taxes = sum(
            (item.stamp_duty for item in account_trades),
            Decimal("0"),
        )
        net_dividends = sum(
            (
                item.amount
                for item in ledger_entries
                if item.account_id == account.id and item.entry_type == CashEntryType.DIVIDEND
            ),
            Decimal("0"),
        )
        verification = latest_verifications.get(account.id)
        open_issue_count = sum(
            1
            for issue in issues
            if issue.account_id == account.id and issue.status == ReconciliationStatus.OPEN
        )
        has_newer_manual_trade = any(
            item.account_id == account.id
            and item.source.value == "MANUAL"
            and (verification is None or item.created_at > verification.created_at)
            and item.id not in reversed_trade_ids
            for item in trades
        )
        if open_issue_count or (verification and verification.status.value == "MISMATCH"):
            facts_status = "MISMATCH"
        elif (
            verification is None
            or verification.as_of < now - timedelta(days=7)
            or has_newer_manual_trade
        ):
            facts_status = "PENDING"
        else:
            facts_status = "VERIFIED"
        summaries[account.id] = {
            "cash": _decimal(cash),
            "market_value": _decimal(market_value),
            "total_assets": _decimal(cash + market_value),
            "cumulative_fees": _decimal(cumulative_fees),
            "cumulative_taxes": _decimal(cumulative_taxes),
            "net_dividends": _decimal(net_dividends),
            "position_count": len(account_positions),
            "unknown_price_count": unknown_price_count,
            "market_as_of": max(market_times).isoformat() if market_times else None,
            "facts_status": facts_status,
            "facts_as_of": verification.as_of.isoformat() if verification else None,
            "open_reconciliation_count": open_issue_count,
        }

    def ledger_trade(entry: CashLedgerEntry) -> Trade | None:
        if entry.trade_id:
            return trades_by_id.get(entry.trade_id)
        trade_key = entry.idempotency_key.partition(":cash:")[0]
        return trades_by_key.get(trade_key)

    def ledger_instrument(entry: CashLedgerEntry) -> Instrument | None:
        if trade := ledger_trade(entry):
            return trade.instrument
        if entry.company_action_id and entry.company_action_id in actions_by_id:
            return actions_by_id[entry.company_action_id].instrument
        return None

    return {
        "accounts": [
            {
                "id": str(item.id),
                "name": item.name,
                "currency": item.currency,
                "status": item.status.value,
                "cash": _decimal(_cash(db, context.user.id, item.id)),
                "summary": summaries[item.id],
                "opening_snapshot": (
                    {
                        "id": str(opening_snapshots[item.id].id),
                        "as_of": opening_snapshots[item.id].as_of.isoformat(),
                    }
                    if item.id in opening_snapshots
                    else None
                ),
                "positions": position_rows_by_account.get(item.id, []),
            }
            for item in accounts
        ],
        "ledger_entries": [
            {
                "id": str(item.id),
                "account_id": str(item.account_id),
                "trade_id": (str(trade.id) if (trade := ledger_trade(item)) is not None else None),
                "company_action_id": str(item.company_action_id)
                if item.company_action_id
                else None,
                "entry_type": item.entry_type.value,
                "amount": _decimal(item.amount),
                "occurred_at": item.occurred_at.isoformat(),
                "description": item.description,
                "reversed": bool(item.reversal_id)
                or bool(
                    (trade := ledger_trade(item)) is not None and trade.id in reversed_trade_ids
                ),
                "instrument": (
                    {
                        "id": str(instrument.id),
                        "name": instrument.name,
                        "canonical_code": instrument.canonical_code,
                    }
                    if (instrument := ledger_instrument(item))
                    else None
                ),
            }
            for item in ledger_entries
        ],
        "trades": [
            {
                "id": str(item.id),
                "account_id": str(item.account_id),
                "trade_date": item.trade_date.isoformat(),
                "executed_at": item.executed_at.isoformat(),
                "side": item.side.value,
                "source": item.source.value,
                "price": _decimal(item.price),
                "quantity": _decimal(item.quantity),
                "gross_amount": _decimal(item.gross_amount),
                "commission": _decimal(item.commission),
                "transfer_fee": _decimal(item.transfer_fee),
                "stamp_duty": _decimal(item.stamp_duty),
                "other_fee": _decimal(item.other_fee),
                "total_fees": _decimal(item.total_fees),
                "net_cash_amount": _decimal(item.net_cash_amount),
                "reversed": item.id in reversed_trade_ids,
                "instrument": {
                    "id": str(item.instrument.id),
                    "name": item.instrument.name,
                    "canonical_code": item.instrument.canonical_code,
                },
            }
            for item in trades
        ],
        "connections": [
            {
                "id": str(item.id),
                "account_id": str(item.account_id),
                "provider_name": item.provider,
                "display_name": item.display_name,
                "status": item.status.value,
                "last_synced_at": item.last_synced_at.isoformat() if item.last_synced_at else None,
            }
            for item in connections
        ],
        "sync_jobs": [
            {
                "id": str(item.id),
                "connection_id": str(item.connection_id),
                "status": item.status.value,
                "started_at": item.started_at.isoformat() if item.started_at else None,
                "finished_at": item.completed_at.isoformat() if item.completed_at else None,
                "imported_count": item.imported_count,
                "duplicate_count": item.duplicate_count,
                "error_message": item.error_message,
            }
            for item in sync_jobs
        ],
        "reconciliations": [
            {
                "id": str(item.id),
                "account_id": str(item.account_id),
                "issue_type": item.issue_type,
                "detail": item.detail,
                "status": item.status.value,
                "version": item.version,
                "created_at": item.created_at.isoformat(),
            }
            for item in issues
        ],
    }


@router.post("/reconciliations/{issue_id}/resolve")
def resolve_reconciliation(
    issue_id: UUID,
    note: str,
    expected_version: int = Header(alias="If-Match-Version"),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    issue = db.scalar(
        select(ReconciliationIssue).where(
            ReconciliationIssue.id == issue_id, ReconciliationIssue.user_id == context.user.id
        )
    )
    if issue is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "RECONCILIATION_NOT_FOUND", "message": "未找到对账差异"},
        )
    if issue.version != expected_version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "对账差异已发生变化",
                "latest_version": issue.version,
            },
        )
    issue.status = ReconciliationStatus.RESOLVED
    issue.resolution_note = note
    issue.resolved_at = _now()
    issue.version += 1
    db.commit()
    return {"id": str(issue.id), "status": issue.status.value, "version": issue.version}


@router.patch("/today/tasks/{task_id}", response_model=DailyTaskResponse)
def update_daily_task(
    task_id: UUID,
    payload: DailyTaskUpdate,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
    _: None = Depends(require_csrf),
) -> DailyTask:
    set_user_context(db, context.user.id)
    task = db.scalar(
        select(DailyTask).where(DailyTask.id == task_id, DailyTask.user_id == context.user.id)
    )
    if task is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail={"code": "TASK_NOT_FOUND", "message": "未找到任务"}
        )
    if task.version != payload.version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "任务已被更新",
                "latest_version": task.version,
            },
        )
    task.status = payload.status
    task.completion_note = payload.completion_note
    task.completed_at = (
        _now() if payload.status in (DailyTaskStatus.COMPLETED, DailyTaskStatus.SKIPPED) else None
    )
    task.version += 1
    db.commit()
    db.refresh(task)
    return task
