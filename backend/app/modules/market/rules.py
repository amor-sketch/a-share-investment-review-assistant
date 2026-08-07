from datetime import date, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DailyBar, Instrument, MarketRuleVersion, TradingCalendarDay
from app.domain.market_rules import MarketRuleEngine, MarketRuleSnapshot


def load_market_rule_engine(db: Session) -> MarketRuleEngine:
    rows = db.scalars(select(MarketRuleVersion)).all()
    rules = [
        MarketRuleSnapshot(
            exchange=row.exchange,
            board=row.board,
            security_type=row.security_type,
            risk_warning=row.risk_warning,
            listing_stage=row.listing_stage,
            effective_from=row.effective_from,
            effective_until=row.effective_until,
            settlement_cycle=row.settlement_cycle,
            lot_size=row.lot_size,
            price_tick=Decimal(row.price_tick),
            price_limit_ratio=(
                Decimal(row.price_limit_ratio)
                if row.price_limit_ratio is not None
                else None
            ),
            initial_stage_open_days=row.initial_stage_open_days,
            sessions=tuple(
                (
                    time.fromisoformat(session["start"]),
                    time.fromisoformat(session["end"]),
                )
                for session in row.sessions
            ),
            source_url=row.source_url,
            version=row.version,
        )
        for row in rows
    ]
    calendar = {
        (row.exchange, row.calendar_date): row.is_open
        for row in db.scalars(select(TradingCalendarDay)).all()
    }
    return MarketRuleEngine(rules, calendar)


def previous_close(
    db: Session,
    instrument: Instrument,
    trade_date: date,
) -> Decimal | None:
    value = db.scalar(
        select(DailyBar.previous_close).where(
            DailyBar.instrument_id == instrument.id,
            DailyBar.trade_date == trade_date,
        )
    )
    return Decimal(value) if value is not None else None
