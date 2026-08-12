import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.secrets import encrypt_secret
from app.db.models import (
    AccountCompanyAction,
    BrokerBalanceSnapshot,
    BrokerConnection,
    BrokerPositionSnapshot,
    BrokerRawRecord,
    BrokerSyncJob,
    BrokerTradeFingerprint,
    CashEntryType,
    CashLedgerEntry,
    CompanyActionType,
    Instrument,
    PositionProjection,
    ReconciliationIssue,
    ReconciliationStatus,
    Trade,
    TradeSide,
    TradeSource,
)
from app.domain.market_rules import SHANGHAI, money
from app.modules.brokers.providers import (
    BrokerAccountRecord,
    BrokerBalanceRecord,
    BrokerCashMovementRecord,
    BrokerCorporateActionRecord,
    BrokerPositionRecord,
    BrokerTradeRecord,
    GenericReadOnlyBrokerAdapter,
    ReadOnlyBrokerAdapter,
)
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
    fees = record.commission + record.transfer_fee + record.stamp_duty + record.other_fee
    if (
        min(
            record.price,
            record.quantity,
            record.commission,
            record.transfer_fee,
            record.stamp_duty,
            record.other_fee,
        )
        < ZERO
        or record.price == ZERO
        or record.quantity == ZERO
    ):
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
    balance: BrokerBalanceRecord | None = None
    upstream_account: BrokerAccountRecord | None = None
    broker_positions: list[BrokerPositionRecord] = []
    cash_movements: list[BrokerCashMovementRecord] = []
    corporate_actions: list[BrokerCorporateActionRecord] = []
    if isinstance(adapter, GenericReadOnlyBrokerAdapter):
        (
            upstream_account,
            balance,
            broker_positions,
            fetched_trades,
            cash_movements,
            corporate_actions,
        ) = adapter.fetch_account_bundle()
    else:
        fetched_trades = adapter.fetch_trades()
    records = sorted(fetched_trades, key=lambda item: (item.executed_at, item.external_ref))
    if upstream_account is not None and balance is not None:
        _store_raw_records(
            db,
            connection,
            upstream_account,
            balance,
            broker_positions,
            records,
            cash_movements,
            corporate_actions,
        )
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
            select(Instrument).where(Instrument.canonical_code == record.canonical_code)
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
    imported_cash = _sync_cash_movements(db, connection, cash_movements)
    imported_actions = _sync_corporate_actions(db, connection, corporate_actions)
    if imported or imported_cash or imported_actions:
        rebuild_account(db, connection.user_id, connection.account_id)
    if balance is not None:
        _store_snapshots_and_reconcile(db, connection, balance, broker_positions)
    now = datetime.now(UTC)
    connection.last_synced_at = now
    connection.last_error = None
    job.imported_count = imported + imported_cash + imported_actions
    job.duplicate_count = duplicates
    job.completed_at = now


def _store_raw_records(
    db: Session,
    connection: BrokerConnection,
    account: BrokerAccountRecord,
    balance: BrokerBalanceRecord,
    positions: list[BrokerPositionRecord],
    trades: list[BrokerTradeRecord],
    cash_movements: list[BrokerCashMovementRecord],
    corporate_actions: list[BrokerCorporateActionRecord],
) -> None:
    typed_records: list[tuple[str, str, dict[str, object]]] = [
        ("ACCOUNT", account.external_id, account.raw_payload),
        ("BALANCE", balance.external_ref, balance.raw_payload),
    ]
    typed_records.extend(("POSITION", item.external_ref, item.raw_payload) for item in positions)
    typed_records.extend(("EXECUTION", item.external_ref, item.raw_payload) for item in trades)
    typed_records.extend(
        ("CASH_MOVEMENT", item.external_ref, item.raw_payload) for item in cash_movements
    )
    typed_records.extend(
        ("CORPORATE_ACTION", item.external_ref, item.raw_payload) for item in corporate_actions
    )
    existing = set(
        db.execute(
            select(BrokerRawRecord.record_type, BrokerRawRecord.external_ref).where(
                BrokerRawRecord.user_id == connection.user_id,
                BrokerRawRecord.connection_id == connection.id,
            )
        ).all()
    )
    for record_type, external_ref, payload in typed_records:
        if (record_type, external_ref) in existing:
            continue
        db.add(
            BrokerRawRecord(
                user_id=connection.user_id,
                account_id=connection.account_id,
                connection_id=connection.id,
                record_type=record_type,
                external_ref=external_ref,
                encrypted_payload=encrypt_secret(
                    json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)
                ),
            )
        )


def _sync_cash_movements(
    db: Session,
    connection: BrokerConnection,
    records: list[BrokerCashMovementRecord],
) -> int:
    imported = 0
    allowed = {CashEntryType.DEPOSIT, CashEntryType.WITHDRAWAL, CashEntryType.DIVIDEND}
    for record in records:
        try:
            entry_type = CashEntryType(record.movement_type)
        except ValueError as exc:
            raise ValueError(f"不支持的券商资金类型：{record.movement_type}") from exc
        if entry_type not in allowed or record.amount == ZERO:
            raise ValueError(f"券商资金流水类型或金额无效：{record.external_ref}")
        key = f"broker:{connection.id}:cash:{record.external_ref}"
        exists = db.scalar(
            select(CashLedgerEntry.id).where(
                CashLedgerEntry.user_id == connection.user_id,
                CashLedgerEntry.idempotency_key == key,
            )
        )
        if exists is not None:
            continue
        amount = record.amount
        if entry_type is CashEntryType.WITHDRAWAL and amount > ZERO:
            amount = -amount
        if entry_type in (CashEntryType.DEPOSIT, CashEntryType.DIVIDEND) and amount < ZERO:
            raise ValueError(f"券商资金流水方向无效：{record.external_ref}")
        db.add(
            CashLedgerEntry(
                user_id=connection.user_id,
                account_id=connection.account_id,
                entry_type=entry_type,
                amount=amount,
                occurred_at=record.occurred_at,
                description=record.note or "券商只读同步资金流水",
                idempotency_key=key,
            )
        )
        imported += 1
    return imported


def _sync_corporate_actions(
    db: Session,
    connection: BrokerConnection,
    records: list[BrokerCorporateActionRecord],
) -> int:
    imported = 0
    for record in records:
        key = f"broker:{connection.id}:action:{record.external_ref}"
        exists = db.scalar(
            select(AccountCompanyAction.id).where(
                AccountCompanyAction.user_id == connection.user_id,
                AccountCompanyAction.idempotency_key == key,
            )
        )
        if exists is not None:
            continue
        instrument = db.scalar(
            select(Instrument).where(Instrument.canonical_code == record.canonical_code)
        )
        if instrument is None:
            raise ValueError(f"公司行动证券代码不在当前主数据中：{record.canonical_code}")
        try:
            action_type = CompanyActionType(record.action_type)
        except ValueError as exc:
            raise ValueError(f"不支持的公司行动类型：{record.action_type}") from exc
        cash_amount = Decimal(str(record.payload.get("cash_amount", "0")))
        share_quantity = Decimal(str(record.payload.get("share_quantity", "0")))
        action = AccountCompanyAction(
            user_id=connection.user_id,
            account_id=connection.account_id,
            instrument_id=instrument.id,
            action_type=action_type,
            effective_at=record.occurred_at,
            cash_amount=cash_amount,
            share_quantity=share_quantity,
            source_ref=record.external_ref,
            note="券商只读同步公司行动",
            idempotency_key=key,
        )
        db.add(action)
        db.flush()
        if cash_amount:
            db.add(
                CashLedgerEntry(
                    user_id=connection.user_id,
                    account_id=connection.account_id,
                    company_action_id=action.id,
                    entry_type=CashEntryType.DIVIDEND,
                    amount=cash_amount,
                    occurred_at=record.occurred_at,
                    description="券商只读同步现金分红",
                    idempotency_key=f"{key}:cash",
                )
            )
        imported += 1
    return imported


def _store_snapshots_and_reconcile(
    db: Session,
    connection: BrokerConnection,
    balance: BrokerBalanceRecord,
    broker_positions: list[BrokerPositionRecord],
) -> None:
    existing_balance = db.scalar(
        select(BrokerBalanceSnapshot.id).where(
            BrokerBalanceSnapshot.connection_id == connection.id,
            BrokerBalanceSnapshot.external_ref == balance.external_ref,
        )
    )
    if existing_balance is None:
        db.add(
            BrokerBalanceSnapshot(
                user_id=connection.user_id,
                account_id=connection.account_id,
                connection_id=connection.id,
                external_ref=balance.external_ref,
                cash_balance=balance.cash_balance,
                total_assets=balance.total_assets,
                as_of=balance.as_of,
            )
        )
    projected_cash = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(CashLedgerEntry.amount), 0)).where(
                CashLedgerEntry.user_id == connection.user_id,
                CashLedgerEntry.account_id == connection.account_id,
            )
        )
        or 0
    )
    projected = {
        item.instrument_id: item.quantity
        for item in db.scalars(
            select(PositionProjection).where(
                PositionProjection.user_id == connection.user_id,
                PositionProjection.account_id == connection.account_id,
            )
        )
    }
    differences: list[dict[str, str]] = []
    for record in broker_positions:
        instrument = db.scalar(
            select(Instrument).where(Instrument.canonical_code == record.canonical_code)
        )
        if instrument is None:
            differences.append(
                {"canonical_code": record.canonical_code, "reason": "UNKNOWN_INSTRUMENT"}
            )
            continue
        exists = db.scalar(
            select(BrokerPositionSnapshot.id).where(
                BrokerPositionSnapshot.connection_id == connection.id,
                BrokerPositionSnapshot.external_ref == record.external_ref,
            )
        )
        if exists is None:
            db.add(
                BrokerPositionSnapshot(
                    user_id=connection.user_id,
                    account_id=connection.account_id,
                    connection_id=connection.id,
                    instrument_id=instrument.id,
                    external_ref=record.external_ref,
                    quantity=record.quantity,
                    market_value=record.market_value,
                    as_of=record.as_of,
                )
            )
        system_quantity = projected.pop(instrument.id, ZERO)
        if system_quantity != record.quantity:
            differences.append(
                {
                    "canonical_code": record.canonical_code,
                    "broker_quantity": format(record.quantity, "f"),
                    "system_quantity": format(system_quantity, "f"),
                }
            )
    for instrument_id, quantity in projected.items():
        if quantity != ZERO:
            differences.append(
                {
                    "instrument_id": str(instrument_id),
                    "broker_quantity": "0",
                    "system_quantity": format(quantity, "f"),
                }
            )
    detail: dict[str, object] = {
        "balance_external_ref": balance.external_ref,
        "broker_cash": format(balance.cash_balance, "f"),
        "system_cash": format(projected_cash, "f"),
        "position_differences": differences,
    }
    has_difference = projected_cash != balance.cash_balance or bool(differences)
    issue = db.scalar(
        select(ReconciliationIssue).where(
            ReconciliationIssue.user_id == connection.user_id,
            ReconciliationIssue.account_id == connection.account_id,
            ReconciliationIssue.issue_type == "BROKER_SNAPSHOT_MISMATCH",
            ReconciliationIssue.status == ReconciliationStatus.OPEN,
        )
    )
    if has_difference:
        if issue is None:
            db.add(
                ReconciliationIssue(
                    user_id=connection.user_id,
                    account_id=connection.account_id,
                    connection_id=connection.id,
                    issue_type="BROKER_SNAPSHOT_MISMATCH",
                    detail=detail,
                )
            )
        else:
            issue.detail = detail
            issue.version += 1
    elif issue is not None:
        issue.status = ReconciliationStatus.RESOLVED
        issue.resolved_at = datetime.now(UTC)
        issue.resolution_note = "最新券商快照已与系统投影一致"
        issue.version += 1
