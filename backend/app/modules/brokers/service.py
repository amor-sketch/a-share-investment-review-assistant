from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    BrokerConnection,
    BrokerSyncJob,
    BrokerTradeFingerprint,
    CashEntryType,
    CashLedgerEntry,
    Instrument,
    Trade,
    TradeSide,
    TradeSource,
)
from app.domain.market_rules import SHANGHAI, money
from app.modules.brokers.providers import BrokerTradeRecord, ReadOnlyBrokerAdapter
from app.modules.portfolio.service import rebuild_account

ZERO = Decimal("0")


def _cash_entries(trade: Trade) -> list[CashLedgerEntry]:
    gross_sign = Decimal("-1") if trade.side is TradeSide.BUY else Decimal("1")
    values = [
        (CashEntryType.TRADE_GROSS, trade.gross_amount * gross_sign, "券商只读同步成交金额"),
        (CashEntryType.COMMISSION, -trade.commission, "券商只读同步佣金"),
        (CashEntryType.TRANSFER_FEE, -trade.transfer_fee, "券商只读同步过户费"),
        (CashEntryType.STAMP_DUTY, -trade.stamp_duty, "券商只读同步印花税"),
        (CashEntryType.OTHER_FEE, -trade.other_fee, "券商只读同步其他费用"),
    ]
    return [
        CashLedgerEntry(
            user_id=trade.user_id,
            account_id=trade.account_id,
            trade_id=trade.id,
            entry_type=kind,
            amount=amount,
            occurred_at=trade.executed_at,
            description=description,
            idempotency_key=f"{trade.idempotency_key}:cash:{index}",
        )
        for index, (kind, amount, description) in enumerate(values)
        if amount != ZERO
    ]


def _trade(
    connection: BrokerConnection,
    record: BrokerTradeRecord,
    instrument: Instrument,
) -> Trade:
    fees = (
        record.commission
        + record.transfer_fee
        + record.stamp_duty
        + record.other_fee
    )
    if min(
        record.price,
        record.quantity,
        record.commission,
        record.transfer_fee,
        record.stamp_duty,
        record.other_fee,
    ) < ZERO or record.price == ZERO or record.quantity == ZERO:
        raise ValueError("券商成交中的价格、数量或费用无效")
    gross = money(record.price * record.quantity)
    net = -gross - fees if record.side is TradeSide.BUY else gross - fees
    return Trade(
        id=uuid4(),
        user_id=connection.user_id,
        account_id=connection.account_id,
        instrument_id=instrument.id,
        confirmation_id=None,
        side=record.side,
        source=TradeSource.BROKER,
        trade_date=record.executed_at.astimezone(SHANGHAI).date(),
        executed_at=record.executed_at,
        price=record.price,
        quantity=record.quantity,
        gross_amount=gross,
        commission=record.commission,
        transfer_fee=record.transfer_fee,
        stamp_duty=record.stamp_duty,
        other_fee=record.other_fee,
        total_fees=fees,
        net_cash_amount=net,
        fees_estimated=False,
        fee_rule_snapshot={"mode": "ACTUAL", "entered_by": "BROKER_READ_ONLY"},
        external_ref=record.external_ref,
        idempotency_key=f"broker:{connection.id}:{record.external_ref}",
        note=record.note,
    )


def sync_trades(
    db: Session,
    *,
    connection: BrokerConnection,
    job: BrokerSyncJob,
    adapter: ReadOnlyBrokerAdapter,
) -> None:
    job.started_at = datetime.now(UTC)
    records = sorted(adapter.fetch_trades(), key=lambda item: (item.executed_at, item.external_ref))
    existing = set(
        db.scalars(
            select(BrokerTradeFingerprint.external_ref).where(
                BrokerTradeFingerprint.user_id == connection.user_id,
                BrokerTradeFingerprint.connection_id == connection.id,
            )
        ).all()
    )
    seen: set[str] = set()
    imported = 0
    duplicates = 0
    for record in records:
        if not record.external_ref.strip():
            raise ValueError("券商成交缺少外部流水号")
        if record.external_ref in existing or record.external_ref in seen:
            duplicates += 1
            continue
        instrument = db.scalar(
            select(Instrument).where(
                Instrument.canonical_code == record.canonical_code
            )
        )
        if instrument is None:
            raise ValueError(f"证券代码不在当前主数据中：{record.canonical_code}")
        trade = _trade(connection, record, instrument)
        db.add(trade)
        db.flush()
        db.add_all(_cash_entries(trade))
        db.add(
            BrokerTradeFingerprint(
                user_id=connection.user_id,
                account_id=connection.account_id,
                connection_id=connection.id,
                sync_job_id=job.id,
                trade_id=trade.id,
                external_ref=record.external_ref,
            )
        )
        seen.add(record.external_ref)
        imported += 1
    db.flush()
    if imported:
        rebuild_account(db, connection.user_id, connection.account_id)
    now = datetime.now(UTC)
    connection.last_synced_at = now
    connection.last_error = None
    job.imported_count = imported
    job.duplicate_count = duplicates
    job.completed_at = now
