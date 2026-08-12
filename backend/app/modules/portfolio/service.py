from datetime import date, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    AccountCompanyAction,
    AccountOpeningPosition,
    AccountOpeningSnapshot,
    CycleTradeLink,
    Instrument,
    InvestmentCycle,
    InvestmentCycleStatus,
    PositionLot,
    PositionProjection,
    SecurityType,
    StatutoryFeeRule,
    Trade,
    TradeReversal,
    TradeSide,
)
from app.domain.cycles import derive_cycles
from app.domain.market_rules import FeeRule, MarketRuleViolation, statutory_rule_required
from app.domain.portfolio import (
    CompanyActionEvent,
    OpeningPositionEvent,
    TradeEvent,
    project_positions,
)
from app.modules.market.rules import load_market_rule_engine


def effective_fee_rules(
    db: Session,
    *,
    security_type: SecurityType,
    side: TradeSide,
    trade_date: date,
) -> list[FeeRule]:
    rows = list(
        db.scalars(
            select(StatutoryFeeRule).where(
                StatutoryFeeRule.security_type == security_type,
                StatutoryFeeRule.side == side,
                StatutoryFeeRule.effective_from <= trade_date,
                (
                    (StatutoryFeeRule.effective_until.is_(None))
                    | (StatutoryFeeRule.effective_until >= trade_date)
                ),
            )
        ).all()
    )
    present = {row.fee_kind for row in rows}
    required = statutory_rule_required(security_type, side)
    if not required.issubset(present):
        raise MarketRuleViolation(
            "FEE_RULE_NOT_AVAILABLE",
            "该成交日期缺少有效法定费用规则，请改用实际费用模式",
        )
    return [
        FeeRule(
            kind=row.fee_kind,
            rate=row.rate,
            source_name=row.source_name,
            source_url=row.source_url,
        )
        for row in rows
    ]


def rebuild_account(db: Session, user_id: UUID, account_id: UUID) -> None:
    reversed_ids = set(
        db.scalars(
            select(TradeReversal.trade_id).where(
                TradeReversal.user_id == user_id,
                TradeReversal.account_id == account_id,
            )
        ).all()
    )
    trades = list(
        db.scalars(
            select(Trade)
            .options(joinedload(Trade.instrument))
            .where(
                Trade.user_id == user_id,
                Trade.account_id == account_id,
                Trade.id.not_in(reversed_ids),
            )
        ).all()
    )
    actions = list(
        db.scalars(
            select(AccountCompanyAction).where(
                AccountCompanyAction.user_id == user_id,
                AccountCompanyAction.account_id == account_id,
            )
        ).all()
    )
    opening = db.scalar(
        select(AccountOpeningSnapshot).where(
            AccountOpeningSnapshot.user_id == user_id,
            AccountOpeningSnapshot.account_id == account_id,
        )
    )
    opening_positions = (
        list(
            db.scalars(
                select(AccountOpeningPosition)
                .options(joinedload(AccountOpeningPosition.instrument))
                .where(
                    AccountOpeningPosition.user_id == user_id,
                    AccountOpeningPosition.account_id == account_id,
                )
            )
        )
        if opening
        else []
    )
    opening_as_of = opening.as_of if opening is not None else datetime.now().astimezone()
    rule_engine = load_market_rule_engine(db)
    events: list[TradeEvent | CompanyActionEvent | OpeningPositionEvent] = [
        OpeningPositionEvent(
            id=position.id,
            instrument_id=position.instrument_id,
            as_of=opening_as_of,
            quantity=position.quantity,
            sellable_quantity=position.sellable_quantity,
            average_cost=position.average_cost,
            next_sellable_on=rule_engine.next_open_date(
                position.instrument.exchange,
                opening_as_of.date(),
                position.instrument.settlement_cycle,
            ),
        )
        for position in opening_positions
    ]
    events.extend(
        TradeEvent(
            id=trade.id,
            instrument_id=trade.instrument_id,
            side=trade.side,
            trade_date=trade.trade_date,
            executed_at=trade.executed_at,
            quantity=trade.quantity,
            gross_amount=trade.gross_amount,
            total_fees=trade.total_fees,
            settlement_cycle=trade.instrument.settlement_cycle,
            exchange=trade.instrument.exchange,
        )
        for trade in trades
    )
    events.extend(
        CompanyActionEvent(
            id=action.id,
            instrument_id=action.instrument_id,
            action_type=action.action_type,
            effective_at=action.effective_at,
            cash_amount=action.cash_amount,
            share_quantity=action.share_quantity,
        )
        for action in actions
    )
    projected = project_positions(events, rule_engine)
    db.execute(
        delete(PositionLot).where(
            PositionLot.user_id == user_id,
            PositionLot.account_id == account_id,
        )
    )
    db.execute(
        delete(PositionProjection).where(
            PositionProjection.user_id == user_id,
            PositionProjection.account_id == account_id,
        )
    )
    instruments = {
        item.id: item
        for item in db.scalars(select(Instrument).where(Instrument.id.in_(projected.keys()))).all()
    }
    for instrument_id, state in projected.items():
        projection = PositionProjection(
            user_id=user_id,
            account_id=account_id,
            instrument_id=instrument_id,
            quantity=state.quantity,
            total_cost=state.total_cost,
            average_cost=state.average_cost,
            realized_pnl=state.realized_pnl,
            dividend_income=state.dividend_income,
            instrument=instruments[instrument_id],
        )
        db.add(projection)
        for lot in state.lots:
            db.add(
                PositionLot(
                    user_id=user_id,
                    account_id=account_id,
                    instrument_id=instrument_id,
                    source_type=lot.source_type,
                    source_id=lot.source_id,
                    acquired_on=lot.acquired_on,
                    sellable_on=lot.sellable_on,
                    original_quantity=lot.original_quantity,
                    remaining_quantity=lot.remaining_quantity,
                )
            )
    _rebuild_cycles(db, user_id, account_id, events)


def _rebuild_cycles(
    db: Session,
    user_id: UUID,
    account_id: UUID,
    events: list[TradeEvent | CompanyActionEvent | OpeningPositionEvent],
) -> None:
    derived = derive_cycles(events)
    existing = {
        (cycle.instrument_id, cycle.cycle_no): cycle
        for cycle in db.scalars(
            select(InvestmentCycle).where(
                InvestmentCycle.user_id == user_id,
                InvestmentCycle.account_id == account_id,
            )
        ).all()
    }
    db.execute(
        delete(CycleTradeLink).where(
            CycleTradeLink.user_id == user_id,
            CycleTradeLink.cycle_id.in_([cycle.id for cycle in existing.values()]),
        )
    )
    link_specs: list[tuple[UUID, UUID, datetime]] = []
    derived_keys = {(state.instrument_id, state.cycle_no) for state in derived}
    for key, cycle in existing.items():
        if key in derived_keys:
            continue
        changed = (
            cycle.status is not InvestmentCycleStatus.VOID
            or cycle.closed_at is not None
            or cycle.closing_trade_id is not None
        )
        cycle.status = InvestmentCycleStatus.VOID
        cycle.closed_at = None
        cycle.closing_trade_id = None
        if changed:
            cycle.version += 1
    for state in derived:
        key = (state.instrument_id, state.cycle_no)
        db_cycle = existing.get(key)
        if db_cycle is None:
            db_cycle = InvestmentCycle(
                id=uuid5(
                    NAMESPACE_URL,
                    f"investment-cycle:{account_id}:{state.instrument_id}:{state.cycle_no}",
                ),
                user_id=user_id,
                account_id=account_id,
                instrument_id=state.instrument_id,
                cycle_no=state.cycle_no,
                status=state.status,
                opened_at=state.opened_at,
                opening_trade_id=state.opening_trade_id,
                opening_position_id=state.opening_position_id,
            )
            db.add(db_cycle)
        else:
            changed = any(
                (
                    db_cycle.status is not state.status,
                    db_cycle.opened_at != state.opened_at,
                    db_cycle.opening_trade_id != state.opening_trade_id,
                    db_cycle.opening_position_id != state.opening_position_id,
                    db_cycle.closed_at != state.closed_at,
                    db_cycle.closing_trade_id != state.closing_trade_id,
                    db_cycle.invested_cost != state.invested_cost,
                    db_cycle.realized_pnl != state.realized_pnl,
                    db_cycle.dividend_income != state.dividend_income,
                )
            )
            db_cycle.status = state.status
            db_cycle.opened_at = state.opened_at
            db_cycle.opening_trade_id = state.opening_trade_id
            db_cycle.opening_position_id = state.opening_position_id
            if changed:
                db_cycle.version += 1
        db_cycle.closed_at = state.closed_at
        db_cycle.closing_trade_id = state.closing_trade_id
        db_cycle.invested_cost = state.invested_cost
        db_cycle.realized_pnl = state.realized_pnl
        db_cycle.dividend_income = state.dividend_income
        for trade in state.trades:
            link_specs.append((db_cycle.id, trade.trade_id, trade.executed_at))
    db.flush()
    for cycle_id, trade_id, executed_at in link_specs:
        db.add(
            CycleTradeLink(
                user_id=user_id,
                cycle_id=cycle_id,
                trade_id=trade_id,
                executed_at=executed_at,
            )
        )


def current_quantity(
    db: Session,
    user_id: UUID,
    account_id: UUID,
    instrument_id: UUID,
) -> Decimal:
    row = db.scalar(
        select(PositionProjection).where(
            PositionProjection.user_id == user_id,
            PositionProjection.account_id == account_id,
            PositionProjection.instrument_id == instrument_id,
        )
    )
    return row.quantity if row else Decimal("0")
