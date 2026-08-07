from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Account,
    CashEntryType,
    CashLedgerEntry,
    EmailOutbox,
    ImportedTradeFingerprint,
    ImportJob,
    ImportRow,
    ImportRowStatus,
    ImportStatus,
    Instrument,
    Notification,
    PositionProjection,
    Trade,
    TradeSide,
    TradeSource,
    User,
)
from app.domain.market_rules import (
    SHANGHAI,
    CalculatedFees,
    MarketRuleViolation,
    calculate_fees,
    money,
    validate_order,
)
from app.modules.market.rules import load_market_rule_engine, previous_close
from app.modules.portfolio.service import effective_fee_rules, rebuild_account

ZERO = Decimal("0")


def _cash_balance(db: Session, user_id: UUID, account_id: UUID) -> Decimal:
    value = db.scalar(
        select(func.coalesce(func.sum(CashLedgerEntry.amount), 0)).where(
            CashLedgerEntry.user_id == user_id,
            CashLedgerEntry.account_id == account_id,
        )
    )
    return value or ZERO


def _actual_fees(data: dict[str, str]) -> CalculatedFees:
    return CalculatedFees(
        commission=money(Decimal(data["commission"])),
        transfer_fee=money(Decimal(data["transfer_fee"])),
        stamp_duty=money(Decimal(data["stamp_duty"])),
        other_fee=money(Decimal(data["other_fee"])),
        snapshot={"mode": "ACTUAL", "entered_by": "CSV"},
    )


def _cash_entries(trade: Trade) -> list[CashLedgerEntry]:
    gross_sign = Decimal("-1") if trade.side is TradeSide.BUY else Decimal("1")
    values = [
        (CashEntryType.TRADE_GROSS, trade.gross_amount * gross_sign, "CSV成交金额"),
        (CashEntryType.COMMISSION, -trade.commission, "CSV券商佣金"),
        (CashEntryType.TRANSFER_FEE, -trade.transfer_fee, "CSV过户费"),
        (CashEntryType.STAMP_DUTY, -trade.stamp_duty, "CSV证券交易印花税"),
        (CashEntryType.OTHER_FEE, -trade.other_fee, "CSV其他费用"),
    ]
    return [
        CashLedgerEntry(
            user_id=trade.user_id,
            account_id=trade.account_id,
            trade_id=trade.id,
            entry_type=entry_type,
            amount=amount,
            occurred_at=trade.executed_at,
            description=description,
            idempotency_key=f"{trade.idempotency_key}:cash:{index}",
        )
        for index, (entry_type, amount, description) in enumerate(values)
        if amount != ZERO
    ]


def confirm_import(
    db: Session,
    *,
    user: User,
    account: Account,
    job: ImportJob,
) -> None:
    rows = list(
        db.scalars(
            select(ImportRow)
            .where(
                ImportRow.user_id == user.id,
                ImportRow.job_id == job.id,
                ImportRow.status == ImportRowStatus.VALID,
            )
            .order_by(ImportRow.normalized_data["executed_at"].astext, ImportRow.row_no)
        ).all()
    )
    if not rows:
        raise MarketRuleViolation("NO_VALID_IMPORT_ROWS", "没有可确认入账的有效行")
    quantity_by_instrument = {
        item.instrument_id: item.quantity
        for item in db.scalars(
            select(PositionProjection).where(
                PositionProjection.user_id == user.id,
                PositionProjection.account_id == account.id,
            )
        ).all()
    }
    cash = _cash_balance(db, user.id, account.id)
    engine = load_market_rule_engine(db)
    for row in rows:
        data = row.normalized_data
        instrument = db.get(Instrument, UUID(data["instrument_id"]))
        if instrument is None:
            raise MarketRuleViolation("INSTRUMENT_NOT_FOUND", "证券主数据已发生变化")
        side = TradeSide(data["side"])
        executed_at = datetime.fromisoformat(data["executed_at"])
        price = Decimal(data["price"])
        quantity = Decimal(data["quantity"])
        current = quantity_by_instrument.get(instrument.id, ZERO)
        trade_date = executed_at.astimezone(SHANGHAI).date()
        rule = engine.resolve(
            exchange=instrument.exchange,
            board=instrument.board,
            security_type=instrument.security_type,
            risk_warning=instrument.is_st,
            listed_on=instrument.listed_on,
            on_date=trade_date,
        )
        engine.validate_session(executed_at, instrument.exchange, rule.sessions)
        validate_order(
            side=side,
            price=price,
            quantity=quantity,
            price_tick=rule.price_tick,
            lot_size=rule.lot_size,
            current_quantity=current,
        )
        engine.validate_price_limit(
            price,
            previous_close(db, instrument, trade_date),
            rule,
        )
        gross = money(price * quantity)
        fees = (
            _actual_fees(data)
            if data["fee_mode"] == "ACTUAL"
            else calculate_fees(
                gross=gross,
                commission_rate=account.commission_rate,
                minimum_commission=account.minimum_commission,
                rules=effective_fee_rules(
                    db,
                    security_type=instrument.security_type,
                    side=side,
                    trade_date=trade_date,
                ),
            )
        )
        cash_delta = -gross - fees.total if side is TradeSide.BUY else gross - fees.total
        cash += cash_delta
        if cash < ZERO:
            raise MarketRuleViolation("INSUFFICIENT_CASH", f"第 {row.row_no} 行后现金不足")
        quantity_by_instrument[instrument.id] = (
            current + quantity if side is TradeSide.BUY else current - quantity
        )
        if quantity_by_instrument[instrument.id] < ZERO:
            raise MarketRuleViolation(
                "INSUFFICIENT_POSITION",
                f"第 {row.row_no} 行卖出数量超过持仓",
            )
        trade = Trade(
            id=uuid4(),
            user_id=user.id,
            account_id=account.id,
            instrument_id=instrument.id,
            confirmation_id=None,
            side=side,
            source=TradeSource.CSV,
            trade_date=trade_date,
            executed_at=executed_at,
            price=price,
            quantity=quantity,
            gross_amount=gross,
            commission=fees.commission,
            transfer_fee=fees.transfer_fee,
            stamp_duty=fees.stamp_duty,
            other_fee=fees.other_fee,
            total_fees=fees.total,
            net_cash_amount=cash_delta,
            fees_estimated=data["fee_mode"] == "AUTO",
            fee_rule_snapshot=fees.snapshot,
            external_ref=data.get("external_ref") or None,
            idempotency_key=f"csv:{job.id}:{row.id}",
            note=data.get("note") or None,
            instrument=instrument,
        )
        db.add(trade)
        db.flush()
        db.add_all(_cash_entries(trade))
        assert row.fingerprint is not None
        db.add(
            ImportedTradeFingerprint(
                user_id=user.id,
                account_id=account.id,
                fingerprint=row.fingerprint,
                job_id=job.id,
                row_id=row.id,
                trade_id=trade.id,
            )
        )
        row.trade_id = trade.id
        row.status = ImportRowStatus.IMPORTED
    db.flush()
    rebuild_account(db, user.id, account.id)
    job.status = ImportStatus.COMPLETED
    job.imported_rows = len(rows)
    job.completed_at = datetime.now(UTC)
    notification_key = f"import-completed:{job.id}"
    db.add(
        Notification(
            user_id=user.id,
            kind="IMPORT_COMPLETED",
            title="成交导入已完成",
            body=f"{job.filename} 已成功导入 {len(rows)} 笔成交。",
            link=f"/imports/{job.id}",
            dedupe_key=notification_key,
        )
    )
    db.add(
        EmailOutbox(
            user_id=user.id,
            recipient=user.email,
            subject="成交导入已完成",
            text_body=f"{job.filename} 已成功导入 {len(rows)} 笔成交。",
            dedupe_key=notification_key,
        )
    )
