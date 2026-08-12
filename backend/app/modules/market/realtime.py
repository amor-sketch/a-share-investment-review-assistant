import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.secrets import decrypt_secret
from app.db.models import (
    ActionPlan,
    ActionPlanVersion,
    DailyBar,
    DataSourceConfig,
    DataSourceHealth,
    Instrument,
    InvestmentMemoryNote,
    Judgment,
    LatestQuote,
    MarketDataUsageMonthly,
    Notification,
    Opportunity,
    PlanAction,
    PlanStatus,
    PlanTrigger,
    PlanVersionStatus,
    PositionPlanLevelStatus,
    PositionProjection,
    RealtimeQuoteStatus,
    StockPositionPlan,
    StockPositionPlanLevelVersion,
    StockPositionPlanVersion,
    Trade,
    TradingCalendarDay,
    TriggerKind,
    TriggerSource,
    TriggerStatus,
    User,
    Valuation,
    WatchlistItem,
)
from app.domain.market_rules import SHANGHAI
from app.modules.identity.dependencies import set_user_context
from app.modules.market.providers import IFindRealtimeProvider, RealtimeQuoteRecord

PROVIDER = "IFIND_QUANTAPI"
DEFAULT_MONTHLY_QUOTA = 3_000_000


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _is_market_open(db: Session, now: datetime) -> bool:
    local = now.astimezone(SHANGHAI)
    calendar_open = db.scalar(
        select(TradingCalendarDay.is_open).where(
            TradingCalendarDay.calendar_date == local.date(),
        ).limit(1)
    )
    is_open_day = bool(calendar_open) if calendar_open is not None else local.weekday() < 5
    return is_open_day and (
        time(9, 30) <= local.time() <= time(11, 30)
        or time(13, 0) <= local.time() <= time(15, 0)
    )


def _usage(db: Session, now: datetime) -> MarketDataUsageMonthly:
    month = _month_start(now.astimezone(SHANGHAI).date())
    row = db.scalar(
        select(MarketDataUsageMonthly).where(
            MarketDataUsageMonthly.provider == PROVIDER,
            MarketDataUsageMonthly.month == month,
        )
    )
    if row is None:
        row = MarketDataUsageMonthly(provider=PROVIDER, month=month)
        db.add(row)
        db.flush()
    return row


def quota_policy(config: DataSourceConfig, usage: MarketDataUsageMonthly) -> dict[str, object]:
    limit = int(str(config.config.get("monthly_quota", DEFAULT_MONTHLY_QUOTA)))
    ratio = (usage.data_cells or 0) / limit if limit else 1
    if ratio >= 1:
        return {"mode": "STOPPED", "refresh_seconds": None, "ratio": ratio, "limit": limit}
    if ratio >= 0.95:
        return {"mode": "CORE_ONLY", "refresh_seconds": 300, "ratio": ratio, "limit": limit}
    if ratio >= 0.80:
        return {"mode": "SLOW", "refresh_seconds": 300, "ratio": ratio, "limit": limit}
    return {
        "mode": "ALL_DOSSIERS",
        "refresh_seconds": int(str(config.config.get("refresh_seconds", 60))),
        "ratio": ratio,
        "limit": limit,
    }


def _user_dossier_ids(db: Session, user_id: UUID, core_only: bool) -> set[UUID]:
    set_user_context(db, user_id)
    ids = set(
        db.scalars(
            select(PositionProjection.instrument_id).where(
                PositionProjection.user_id == user_id,
                PositionProjection.quantity > 0,
            )
        )
    )
    ids.update(
        db.scalars(
            select(StockPositionPlan.instrument_id).where(StockPositionPlan.user_id == user_id)
        )
    )
    if core_only:
        return ids
    for model in (
        Opportunity,
        WatchlistItem,
        Judgment,
        Valuation,
        Trade,
        InvestmentMemoryNote,
    ):
        ids.update(db.scalars(select(model.instrument_id).where(model.user_id == user_id)))
    return ids


def active_instrument_ids(db: Session, core_only: bool = False) -> set[UUID]:
    result: set[UUID] = set()
    for user_id in db.scalars(select(User.id)):
        result.update(_user_dossier_ids(db, user_id, core_only))
    return result


def _write_redis(records: list[RealtimeQuoteRecord], received_at: datetime) -> None:
    try:
        client = Redis.from_url(get_settings().redis_url, decode_responses=True)
        pipeline = client.pipeline()
        for record in records:
            pipeline.setex(
                f"market:latest:{record.canonical_code}",
                180,
                json.dumps(
                    {
                        "latest": format(record.latest_price, "f"),
                        "open": (
                            format(record.open_price, "f")
                            if record.open_price is not None
                            else None
                        ),
                        "high": (
                            format(record.high_price, "f")
                            if record.high_price is not None
                            else None
                        ),
                        "low": (
                            format(record.low_price, "f")
                            if record.low_price is not None
                            else None
                        ),
                        "quote_at": record.quote_at.isoformat(),
                        "received_at": received_at.isoformat(),
                    }
                ),
            )
        pipeline.execute()
    except Exception:
        # PostgreSQL remains the durable fallback; Redis failure must not discard fresh quotes.
        return


def _upsert_quotes(db: Session, records: list[RealtimeQuoteRecord], now: datetime) -> int:
    instruments = {
        item.canonical_code: item.id
        for item in db.scalars(
            select(Instrument).where(
                Instrument.canonical_code.in_([record.canonical_code for record in records])
            )
        )
    }
    written = 0
    for record in records:
        instrument_id = instruments.get(record.canonical_code)
        if instrument_id is None:
            continue
        values = {
            "id": uuid4(),
            "instrument_id": instrument_id,
            "latest_price": record.latest_price,
            "open_price": record.open_price,
            "high_price": record.high_price,
            "low_price": record.low_price,
            "quote_at": record.quote_at,
            "received_at": now,
            "source": PROVIDER,
            "status": RealtimeQuoteStatus.LIVE,
        }
        statement = insert(LatestQuote).values(**values)
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_latest_quote_instrument",
                set_={
                    key: value
                    for key, value in values.items()
                    if key not in {"id", "instrument_id"}
                },
            )
        )
        written += 1
    _write_redis(records, now)
    return written


def _create_market_trigger(
    db: Session,
    level: StockPositionPlanLevelVersion,
    instrument: Instrument,
    observed_price: Decimal,
    now: datetime,
) -> None:
    trigger_key = f"ifind-level-trigger:{level.id}"
    if db.scalar(
        select(PlanTrigger.id).where(
            PlanTrigger.user_id == level.user_id,
            PlanTrigger.idempotency_key == trigger_key,
        )
    ):
        return
    plan_key = f"ifind-level-plan:{level.id}"
    legacy = ActionPlan(
        user_id=level.user_id,
        instrument_id=instrument.id,
        current_version=1,
        status=PlanStatus.TRIGGERED,
        creation_idempotency_key=plan_key,
    )
    db.add(legacy)
    db.flush()
    version = ActionPlanVersion(
        plan_id=legacy.id,
        user_id=level.user_id,
        instrument_id=instrument.id,
        version_no=1,
        status=PlanVersionStatus.TRIGGERED,
        action=level.side,
        trigger_kind=(
            TriggerKind.PRICE_AT_OR_BELOW
            if level.side is PlanAction.BUY
            else TriggerKind.PRICE_AT_OR_ABOVE
        ),
        trigger_price=level.price,
        planned_quantity=level.quantity,
        rationale=f"四档持仓计划 {level.side.value[0]}{level.level_no}",
        preconditions="由同花顺iFinD有效实时行情自动触发",
        risk_controls="行情触发只创建行动前确认，不代表真实成交",
        valid_from=now,
        valid_until=now + timedelta(days=3650),
        idempotency_key=plan_key,
    )
    db.add(version)
    db.flush()
    trigger = PlanTrigger(
        user_id=level.user_id,
        instrument_id=instrument.id,
        plan_id=legacy.id,
        plan_version_id=version.id,
        position_plan_level_version_id=level.id,
        source=TriggerSource.SYSTEM,
        status=TriggerStatus.OPEN,
        observed_price=observed_price,
        idempotency_key=trigger_key,
        triggered_at=now,
    )
    db.add(trigger)
    db.add(
        Notification(
            user_id=level.user_id,
            kind="POSITION_PLAN_PRICE_TRIGGER",
            title=f"{instrument.name} {level.side.value[0]}{level.level_no} 价格已触发",
            body=f"最新价 {observed_price} 已达到计划价 {level.price}，请先完成行动前确认。",
            link=f"/tools/stocks/{instrument.id}?tab=reminders",
            dedupe_key=trigger_key,
        )
    )


def evaluate_position_plan_triggers(db: Session, now: datetime) -> int:
    created = 0
    for user_id in db.scalars(select(User.id)):
        set_user_context(db, user_id)
        current_versions = (
            select(
                StockPositionPlan.id.label("plan_id"),
                StockPositionPlan.current_version.label("version_no"),
            )
            .where(StockPositionPlan.user_id == user_id)
            .subquery()
        )
        rows = db.execute(
            select(StockPositionPlanLevelVersion, Instrument, LatestQuote)
            .join(
                StockPositionPlanVersion,
                StockPositionPlanVersion.id == StockPositionPlanLevelVersion.plan_version_id,
            )
            .join(
                current_versions,
                (current_versions.c.plan_id == StockPositionPlanVersion.plan_id)
                & (current_versions.c.version_no == StockPositionPlanVersion.version_no),
            )
            .join(Instrument, Instrument.id == StockPositionPlanVersion.instrument_id)
            .join(LatestQuote, LatestQuote.instrument_id == Instrument.id)
            .where(
                StockPositionPlanLevelVersion.user_id == user_id,
                StockPositionPlanLevelVersion.status == PositionPlanLevelStatus.UNTRIGGERED,
                StockPositionPlanLevelVersion.price.is_not(None),
                LatestQuote.source == PROVIDER,
                LatestQuote.received_at >= now - timedelta(minutes=3),
            )
        ).all()
        for level, instrument, quote in rows:
            matched = (
                level.side is PlanAction.BUY and quote.latest_price <= level.price
            ) or (
                level.side is PlanAction.SELL and quote.latest_price >= level.price
            )
            if not matched:
                continue
            before = db.scalar(
                select(func.count(PlanTrigger.id)).where(
                    PlanTrigger.user_id == user_id,
                    PlanTrigger.idempotency_key == f"ifind-level-trigger:{level.id}",
                )
            )
            _create_market_trigger(db, level, instrument, quote.latest_price, now)
            if not before:
                created += 1
    return created


def refresh_realtime_quotes(db: Session, *, force: bool = False) -> dict[str, object]:
    now = datetime.now(UTC)
    config = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == PROVIDER))
    if config is None or not config.enabled or not config.encrypted_secret:
        return {"status": "DISABLED", "written": 0, "triggered": 0}
    if not force and not _is_market_open(db, now):
        return {"status": "CLOSED", "written": 0, "triggered": 0}
    usage = _usage(db, now)
    policy = quota_policy(config, usage)
    if policy["mode"] == "STOPPED":
        return {"status": "QUOTA_EXHAUSTED", "written": 0, "triggered": 0}
    last_request = usage.last_requested_at
    refresh_seconds = int(str(policy["refresh_seconds"] or 60))
    if not force and last_request and (now - last_request).total_seconds() < refresh_seconds:
        return {"status": "THROTTLED", "written": 0, "triggered": 0}
    ids = active_instrument_ids(db, core_only=policy["mode"] == "CORE_ONLY")
    instruments = list(
        db.scalars(select(Instrument).where(Instrument.id.in_(ids)).order_by(Instrument.canonical_code))
    ) if ids else []
    if not instruments:
        return {"status": "EMPTY", "written": 0, "triggered": 0}
    provider = IFindRealtimeProvider(
        decrypt_secret(config.encrypted_secret),
        endpoint=config.base_url or IFindRealtimeProvider.endpoint,
    )
    records: list[RealtimeQuoteRecord] = []
    consumed = 0
    try:
        for offset in range(0, len(instruments), 100):
            batch, volume = provider.fetch(
                [item.canonical_code for item in instruments[offset : offset + 100]]
            )
            records.extend(batch)
            consumed += volume
        written = _upsert_quotes(db, records, now)
        usage.data_cells += consumed
        usage.request_count += 1
        usage.last_requested_at = now
        config.health = DataSourceHealth.READY
        config.last_checked_at = now
        config.last_success_at = now
        config.last_error = None
        triggered = evaluate_position_plan_triggers(db, now)
        db.commit()
        return {
            "status": "SUCCEEDED",
            "written": written,
            "triggered": triggered,
            "data_cells": consumed,
            "policy": policy["mode"],
        }
    except Exception as exc:
        db.rollback()
        config = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == PROVIDER))
        if config:
            config.health = DataSourceHealth.ERROR
            config.last_checked_at = now
            config.last_error = str(exc)[:2000]
            db.commit()
        raise


def latest_daily_bars(db: Session, instrument_ids: list[UUID]) -> dict[UUID, DailyBar]:
    if not instrument_ids:
        return {}
    dates = (
        select(DailyBar.instrument_id, func.max(DailyBar.trade_date).label("trade_date"))
        .where(DailyBar.instrument_id.in_(instrument_ids))
        .group_by(DailyBar.instrument_id)
        .subquery()
    )
    return {
        item.instrument_id: item
        for item in db.scalars(
            select(DailyBar).join(
                dates,
                (DailyBar.instrument_id == dates.c.instrument_id)
                & (DailyBar.trade_date == dates.c.trade_date),
            )
        )
    }


def effective_quote_status(db: Session, quote: LatestQuote, now: datetime) -> RealtimeQuoteStatus:
    if _is_market_open(db, now):
        if quote.received_at < now - timedelta(minutes=3):
            return RealtimeQuoteStatus.STALE
        return RealtimeQuoteStatus.LIVE
    return RealtimeQuoteStatus.CLOSED
