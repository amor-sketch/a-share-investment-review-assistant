from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    Account,
    AccountCompanyAction,
    AccountOpeningPosition,
    AccountOpeningSnapshot,
    AccountStatus,
    AccountVerification,
    AccountVerificationPosition,
    AccountVerificationStatus,
    CashEntryType,
    CashLedgerEntry,
    CompanyActionType,
    ConfirmationDecision,
    DailyTask,
    DailyTaskStatus,
    Instrument,
    PositionLot,
    PositionProjection,
    PreActionConfirmation,
    ReconciliationIssue,
    ReconciliationStatus,
    Trade,
    TradeReversal,
    TradeSide,
)
from app.db.session import get_db
from app.domain.market_rules import (
    SHANGHAI,
    CalculatedFees,
    MarketRuleViolation,
    calculate_fees,
    money,
    validate_order,
)
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.market.rules import load_market_rule_engine, previous_close
from app.modules.market.schemas import InstrumentResponse
from app.modules.portfolio.schemas import (
    AccountCreate,
    AccountResponse,
    AccountVerificationInput,
    CashEntryCreate,
    CashEntryResponse,
    CompanyActionCreate,
    CompanyActionResponse,
    FeeMode,
    PositionResponse,
    TradeCreate,
    TradeResponse,
    TradeReversalCreate,
)
from app.modules.portfolio.service import (
    current_quantity,
    effective_fee_rules,
    rebuild_account,
)

router = APIRouter(tags=["portfolio"])
ZERO = Decimal("0")


def _error(exc: MarketRuleViolation) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": exc.code, "message": exc.message},
    )


def _account(db: Session, user_id: UUID, account_id: UUID) -> Account:
    account = db.scalar(select(Account).where(Account.user_id == user_id, Account.id == account_id))
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ACCOUNT_NOT_FOUND", "message": "账户不存在"},
        )
    return account


def _cash_balance(db: Session, user_id: UUID, account_id: UUID) -> Decimal:
    value = db.scalar(
        select(func.coalesce(func.sum(CashLedgerEntry.amount), 0)).where(
            CashLedgerEntry.user_id == user_id,
            CashLedgerEntry.account_id == account_id,
        )
    )
    return value or ZERO


def _account_response(db: Session, account: Account) -> AccountResponse:
    positions = list(
        db.scalars(
            select(PositionProjection)
            .options(joinedload(PositionProjection.instrument))
            .where(
                PositionProjection.user_id == account.user_id,
                PositionProjection.account_id == account.id,
                PositionProjection.quantity != 0,
            )
            .order_by(PositionProjection.instrument_id)
        ).all()
    )
    return AccountResponse(
        id=account.id,
        name=account.name,
        currency=account.currency,
        status=account.status,
        commission_rate=account.commission_rate,
        minimum_commission=account.minimum_commission,
        version=account.version,
        cash_balance=_cash_balance(db, account.user_id, account.id),
        positions=[_position_response(db, position) for position in positions],
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def _position_response(db: Session, position: PositionProjection) -> PositionResponse:
    today = datetime.now(UTC).astimezone(SHANGHAI).date()
    sellable = db.scalar(
        select(func.coalesce(func.sum(PositionLot.remaining_quantity), 0)).where(
            PositionLot.user_id == position.user_id,
            PositionLot.account_id == position.account_id,
            PositionLot.instrument_id == position.instrument_id,
            PositionLot.sellable_on <= today,
        )
    )
    return PositionResponse(
        id=position.id,
        account_id=position.account_id,
        instrument_id=position.instrument_id,
        quantity=position.quantity,
        sellable_quantity=sellable or ZERO,
        total_cost=position.total_cost,
        average_cost=position.average_cost,
        realized_pnl=position.realized_pnl,
        dividend_income=position.dividend_income,
        version=position.version,
        instrument=InstrumentResponse.model_validate(position.instrument),
    )


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[AccountResponse]:
    set_user_context(db, context.user.id)
    accounts = db.scalars(
        select(Account).where(Account.user_id == context.user.id).order_by(Account.created_at)
    ).all()
    return [_account_response(db, account) for account in accounts]


@router.post(
    "/accounts",
    response_model=AccountResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_account(
    payload: AccountCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AccountResponse:
    set_user_context(db, context.user.id)
    existing_entry = db.scalar(
        select(CashLedgerEntry).where(
            CashLedgerEntry.user_id == context.user.id,
            CashLedgerEntry.idempotency_key == f"{idempotency_key}:opening",
        )
    )
    if existing_entry:
        return _account_response(db, _account(db, context.user.id, existing_entry.account_id))
    account = Account(
        user_id=context.user.id,
        name=payload.name.strip(),
        currency="CNY",
        status=AccountStatus.ACTIVE,
        commission_rate=payload.commission_rate,
        minimum_commission=payload.minimum_commission,
    )
    db.add(account)
    db.flush()
    opening_at = payload.opening_as_of or datetime.now(UTC)
    db.add(
        CashLedgerEntry(
            user_id=context.user.id,
            account_id=account.id,
            entry_type=CashEntryType.DEPOSIT,
            amount=money(payload.opening_cash),
            occurred_at=opening_at,
            description="开户资金",
            idempotency_key=f"{idempotency_key}:opening",
        )
    )
    if payload.opening_as_of is not None or payload.opening_positions:
        instrument_ids = [item.instrument_id for item in payload.opening_positions]
        instruments = {
            item.id: item
            for item in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
        }
        missing = [str(item) for item in instrument_ids if item not in instruments]
        if missing:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "INSTRUMENT_NOT_FOUND",
                    "message": "期初持仓包含不存在的股票",
                    "instrument_ids": missing,
                },
            )
        snapshot = AccountOpeningSnapshot(
            user_id=context.user.id,
            account_id=account.id,
            as_of=opening_at,
            cash_balance=money(payload.opening_cash),
            idempotency_key=f"{idempotency_key}:snapshot",
        )
        db.add(snapshot)
        db.flush()
        for position in payload.opening_positions:
            db.add(
                AccountOpeningPosition(
                    user_id=context.user.id,
                    account_id=account.id,
                    snapshot_id=snapshot.id,
                    instrument_id=position.instrument_id,
                    quantity=position.quantity,
                    sellable_quantity=position.sellable_quantity,
                    average_cost=position.average_cost,
                )
            )
        db.flush()
        rebuild_account(db, context.user.id, account.id)
    db.commit()
    return _account_response(db, account)


@router.post(
    "/accounts/{account_id}/cash-entries",
    response_model=CashEntryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_cash_entry(
    account_id: UUID,
    payload: CashEntryCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> CashLedgerEntry:
    set_user_context(db, context.user.id)
    _account(db, context.user.id, account_id)
    existing = db.scalar(
        select(CashLedgerEntry).where(
            CashLedgerEntry.user_id == context.user.id,
            CashLedgerEntry.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    amount = money(payload.amount)
    if payload.entry_type is CashEntryType.WITHDRAWAL:
        amount = -amount
        if _cash_balance(db, context.user.id, account_id) + amount < ZERO:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "INSUFFICIENT_CASH", "message": "可用现金不足"},
            )
    entry = CashLedgerEntry(
        user_id=context.user.id,
        account_id=account_id,
        entry_type=payload.entry_type,
        amount=amount,
        occurred_at=payload.occurred_at,
        description=payload.description,
        idempotency_key=idempotency_key,
    )
    db.add(entry)
    db.commit()
    return entry


def _actual_fees(payload: TradeCreate) -> CalculatedFees:
    assert payload.commission is not None
    assert payload.transfer_fee is not None
    assert payload.stamp_duty is not None
    return CalculatedFees(
        commission=money(payload.commission),
        transfer_fee=money(payload.transfer_fee),
        stamp_duty=money(payload.stamp_duty),
        other_fee=money(payload.other_fee),
        snapshot={"mode": "ACTUAL", "entered_by": "USER"},
    )


def _add_trade_cash_entries(db: Session, trade: Trade) -> None:
    gross_sign = Decimal("-1") if trade.side is TradeSide.BUY else Decimal("1")
    values = [
        (CashEntryType.TRADE_GROSS, trade.gross_amount * gross_sign, "成交金额"),
        (CashEntryType.COMMISSION, -trade.commission, "券商佣金"),
        (CashEntryType.TRANSFER_FEE, -trade.transfer_fee, "过户费"),
        (CashEntryType.STAMP_DUTY, -trade.stamp_duty, "证券交易印花税"),
        (CashEntryType.OTHER_FEE, -trade.other_fee, "其他费用"),
    ]
    for index, (entry_type, amount, description) in enumerate(values):
        if amount == ZERO:
            continue
        db.add(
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
        )


@router.post(
    "/accounts/{account_id}/trades",
    response_model=TradeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_trade(
    account_id: UUID,
    payload: TradeCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Trade:
    set_user_context(db, context.user.id)
    account = _account(db, context.user.id, account_id)
    existing = db.scalar(
        select(Trade)
        .options(joinedload(Trade.instrument))
        .where(
            Trade.user_id == context.user.id,
            Trade.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    instrument = db.get(Instrument, payload.instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    if payload.confirmation_id:
        confirmation = db.scalar(
            select(PreActionConfirmation).where(
                PreActionConfirmation.id == payload.confirmation_id,
                PreActionConfirmation.user_id == context.user.id,
                PreActionConfirmation.decision == ConfirmationDecision.PROCEED,
            )
        )
        if confirmation is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "INVALID_CONFIRMATION", "message": "行动前确认无效"},
            )
    quantity_before = current_quantity(db, context.user.id, account_id, payload.instrument_id)
    try:
        trade_date = payload.executed_at.astimezone(SHANGHAI).date()
        engine = load_market_rule_engine(db)
        rule = engine.resolve(
            exchange=instrument.exchange,
            board=instrument.board,
            security_type=instrument.security_type,
            risk_warning=instrument.is_st,
            listed_on=instrument.listed_on,
            on_date=trade_date,
        )
        engine.validate_session(payload.executed_at, instrument.exchange, rule.sessions)
        validate_order(
            side=payload.side,
            price=payload.price,
            quantity=payload.quantity,
            price_tick=rule.price_tick,
            lot_size=rule.lot_size,
            current_quantity=quantity_before,
        )
        engine.validate_price_limit(
            payload.price,
            previous_close(db, instrument, trade_date),
            rule,
        )
        gross = money(payload.price * payload.quantity)
        fees = (
            _actual_fees(payload)
            if payload.fee_mode is FeeMode.ACTUAL
            else calculate_fees(
                gross=gross,
                commission_rate=account.commission_rate,
                minimum_commission=account.minimum_commission,
                rules=effective_fee_rules(
                    db,
                    security_type=instrument.security_type,
                    side=payload.side,
                    trade_date=trade_date,
                ),
                other_fee=payload.other_fee,
            )
        )
    except MarketRuleViolation as exc:
        raise _error(exc) from exc
    cash_delta = -gross - fees.total if payload.side is TradeSide.BUY else gross - fees.total
    if _cash_balance(db, context.user.id, account_id) + cash_delta < ZERO:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INSUFFICIENT_CASH", "message": "账户现金不足"},
        )
    trade = Trade(
        id=uuid4(),
        user_id=context.user.id,
        account_id=account_id,
        instrument_id=instrument.id,
        confirmation_id=payload.confirmation_id,
        side=payload.side,
        source=payload.source,
        trade_date=trade_date,
        executed_at=payload.executed_at,
        price=payload.price,
        quantity=payload.quantity,
        gross_amount=gross,
        commission=fees.commission,
        transfer_fee=fees.transfer_fee,
        stamp_duty=fees.stamp_duty,
        other_fee=fees.other_fee,
        total_fees=fees.total,
        net_cash_amount=cash_delta,
        fees_estimated=payload.fee_mode is FeeMode.AUTO,
        fee_rule_snapshot=fees.snapshot,
        external_ref=payload.external_ref,
        idempotency_key=idempotency_key,
        note=payload.note,
        instrument=instrument,
    )
    db.add(trade)
    db.flush()
    _add_trade_cash_entries(db, trade)
    try:
        db.flush()
        rebuild_account(db, context.user.id, account_id)
        if payload.source.value == "MANUAL":
            db.add(
                DailyTask(
                    user_id=context.user.id,
                    instrument_id=instrument.id,
                    title=f"核对 {instrument.name} 手工成交",
                    detail=(
                        f"请对照券商确认{payload.side.value} {payload.quantity}股、"
                        f"成交价{payload.price}及账户现金。账户ID：{account_id}"
                    ),
                    task_type="ACCOUNT_VERIFICATION",
                    is_mandatory=True,
                    due_at=datetime.now(UTC),
                    status=DailyTaskStatus.PENDING,
                    idempotency_key=f"verify-trade:{trade.id}",
                )
            )
        db.commit()
    except MarketRuleViolation as exc:
        db.rollback()
        raise _error(exc) from exc
    return trade


def _verification_differences(
    db: Session,
    user_id: UUID,
    account_id: UUID,
    payload: AccountVerificationInput,
) -> list[dict[str, object]]:
    reported = {item.instrument_id: item for item in payload.positions}
    projected = {
        item.instrument_id: item
        for item in db.scalars(
            select(PositionProjection).where(
                PositionProjection.user_id == user_id,
                PositionProjection.account_id == account_id,
                PositionProjection.quantity > 0,
            )
        )
    }
    instrument_ids = set(reported) | set(projected)
    instruments = {
        item.id: item
        for item in db.scalars(select(Instrument).where(Instrument.id.in_(instrument_ids)))
    }
    sellable = {
        instrument_id: Decimal(quantity)
        for instrument_id, quantity in db.execute(
            select(
                PositionLot.instrument_id,
                func.coalesce(func.sum(PositionLot.remaining_quantity), 0),
            )
            .where(
                PositionLot.user_id == user_id,
                PositionLot.account_id == account_id,
                PositionLot.sellable_on <= payload.as_of.astimezone(SHANGHAI).date(),
            )
            .group_by(PositionLot.instrument_id)
        )
    }
    differences: list[dict[str, object]] = []
    system_cash = _cash_balance(db, user_id, account_id)
    if payload.reported_cash != system_cash:
        differences.append(
            {
                "kind": "CASH_MISMATCH",
                "instrument_id": None,
                "instrument_name": None,
                "system_value": format(system_cash, "f"),
                "reported_value": format(payload.reported_cash, "f"),
                "difference": format(payload.reported_cash - system_cash, "f"),
            }
        )
    for instrument_id in sorted(instrument_ids, key=str):
        system = projected.get(instrument_id)
        actual = reported.get(instrument_id)
        system_quantity = system.quantity if system else ZERO
        reported_quantity = actual.quantity if actual else ZERO
        system_sellable = sellable.get(instrument_id, ZERO)
        reported_sellable = actual.sellable_quantity if actual else ZERO
        instrument = instruments.get(instrument_id)
        if system_quantity != reported_quantity:
            differences.append(
                {
                    "kind": "POSITION_QUANTITY_MISMATCH",
                    "instrument_id": str(instrument_id),
                    "instrument_name": instrument.name if instrument else None,
                    "system_value": format(system_quantity, "f"),
                    "reported_value": format(reported_quantity, "f"),
                    "difference": format(reported_quantity - system_quantity, "f"),
                }
            )
        if system_sellable != reported_sellable:
            differences.append(
                {
                    "kind": "SELLABLE_QUANTITY_MISMATCH",
                    "instrument_id": str(instrument_id),
                    "instrument_name": instrument.name if instrument else None,
                    "system_value": format(system_sellable, "f"),
                    "reported_value": format(reported_sellable, "f"),
                    "difference": format(reported_sellable - system_sellable, "f"),
                }
            )
        if actual and actual.average_cost is not None and system:
            if abs(actual.average_cost - system.average_cost) > Decimal("0.000001"):
                differences.append(
                    {
                        "kind": "AVERAGE_COST_MISMATCH",
                        "instrument_id": str(instrument_id),
                        "instrument_name": instrument.name if instrument else None,
                        "system_value": format(system.average_cost, "f"),
                        "reported_value": format(actual.average_cost, "f"),
                        "difference": format(actual.average_cost - system.average_cost, "f"),
                    }
                )
    return differences


@router.post(
    "/accounts/{account_id}/verifications/preview",
    dependencies=[Depends(require_csrf)],
)
def preview_account_verification(
    account_id: UUID,
    payload: AccountVerificationInput,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    _account(db, context.user.id, account_id)
    differences = _verification_differences(db, context.user.id, account_id, payload)
    return {
        "account_id": str(account_id),
        "as_of": payload.as_of.isoformat(),
        "status": "VERIFIED" if not differences else "MISMATCH",
        "difference_count": len(differences),
        "differences": differences,
        "will_overwrite_positions": False,
    }


@router.post(
    "/accounts/{account_id}/verifications",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_account_verification(
    account_id: UUID,
    payload: AccountVerificationInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    set_user_context(db, context.user.id)
    _account(db, context.user.id, account_id)
    existing = db.scalar(
        select(AccountVerification).where(
            AccountVerification.user_id == context.user.id,
            AccountVerification.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return {
            "id": str(existing.id),
            "account_id": str(existing.account_id),
            "as_of": existing.as_of.isoformat(),
            "status": existing.status.value,
            "difference_count": existing.difference_count,
        }
    differences = _verification_differences(db, context.user.id, account_id, payload)
    verification = AccountVerification(
        user_id=context.user.id,
        account_id=account_id,
        as_of=payload.as_of,
        reported_cash=payload.reported_cash,
        status=(
            AccountVerificationStatus.VERIFIED
            if not differences
            else AccountVerificationStatus.MISMATCH
        ),
        difference_count=len(differences),
        idempotency_key=idempotency_key,
    )
    db.add(verification)
    db.flush()
    for position in payload.positions:
        if db.get(Instrument, position.instrument_id) is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "INSTRUMENT_NOT_FOUND", "message": "核对快照包含不存在的股票"},
            )
        db.add(
            AccountVerificationPosition(
                verification_id=verification.id,
                user_id=context.user.id,
                account_id=account_id,
                instrument_id=position.instrument_id,
                reported_quantity=position.quantity,
                reported_sellable_quantity=position.sellable_quantity,
                reported_average_cost=position.average_cost,
            )
        )
    for index, difference in enumerate(differences):
        db.add(
            ReconciliationIssue(
                user_id=context.user.id,
                account_id=account_id,
                connection_id=None,
                issue_type=str(difference["kind"]),
                detail={**difference, "verification_id": str(verification.id), "sequence": index},
                status=ReconciliationStatus.OPEN,
            )
        )
    pending_tasks = list(
        db.scalars(
            select(DailyTask).where(
                DailyTask.user_id == context.user.id,
                DailyTask.task_type == "ACCOUNT_VERIFICATION",
                DailyTask.status.in_([DailyTaskStatus.PENDING, DailyTaskStatus.IN_PROGRESS]),
                DailyTask.detail.contains(str(account_id)),
            )
        )
    )
    for task in pending_tasks:
        task.status = DailyTaskStatus.COMPLETED
        task.completion_note = "已提交账户核对快照"
        task.completed_at = datetime.now(UTC)
        task.version += 1
    db.commit()
    return {
        "id": str(verification.id),
        "account_id": str(account_id),
        "as_of": verification.as_of.isoformat(),
        "status": verification.status.value,
        "difference_count": verification.difference_count,
        "differences": differences,
    }


@router.get("/accounts/{account_id}/trades", response_model=list[TradeResponse])
def list_trades(
    account_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[TradeResponse]:
    set_user_context(db, context.user.id)
    _account(db, context.user.id, account_id)
    reversed_ids = set(
        db.scalars(
            select(TradeReversal.trade_id).where(
                TradeReversal.user_id == context.user.id,
                TradeReversal.account_id == account_id,
            )
        ).all()
    )
    trades = db.scalars(
        select(Trade)
        .options(joinedload(Trade.instrument))
        .where(Trade.user_id == context.user.id, Trade.account_id == account_id)
        .order_by(Trade.executed_at.desc())
    ).all()
    return [
        TradeResponse.model_validate(trade).model_copy(
            update={"reversed": trade.id in reversed_ids}
        )
        for trade in trades
    ]


@router.post(
    "/trades/{trade_id}/reversal",
    response_model=TradeResponse,
    dependencies=[Depends(require_csrf)],
)
def reverse_trade(
    trade_id: UUID,
    payload: TradeReversalCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TradeResponse:
    set_user_context(db, context.user.id)
    trade = db.scalar(
        select(Trade)
        .options(joinedload(Trade.instrument))
        .where(Trade.id == trade_id, Trade.user_id == context.user.id)
    )
    if trade is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "TRADE_NOT_FOUND", "message": "成交不存在"},
        )
    existing = db.scalar(select(TradeReversal).where(TradeReversal.trade_id == trade.id))
    if not existing:
        reversal = TradeReversal(
            user_id=context.user.id,
            account_id=trade.account_id,
            trade_id=trade.id,
            reason=payload.reason,
            idempotency_key=idempotency_key,
        )
        db.add(reversal)
        db.flush()
        db.add(
            CashLedgerEntry(
                user_id=context.user.id,
                account_id=trade.account_id,
                trade_id=trade.id,
                reversal_id=reversal.id,
                entry_type=CashEntryType.REVERSAL,
                amount=-trade.net_cash_amount,
                occurred_at=datetime.now(UTC),
                description=f"冲正成交：{payload.reason}",
                idempotency_key=f"{idempotency_key}:cash",
            )
        )
        rebuild_account(db, context.user.id, trade.account_id)
        db.commit()
    return TradeResponse.model_validate(trade).model_copy(update={"reversed": True})


@router.post(
    "/accounts/{account_id}/company-actions",
    response_model=CompanyActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_company_action(
    account_id: UUID,
    payload: CompanyActionCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AccountCompanyAction:
    set_user_context(db, context.user.id)
    _account(db, context.user.id, account_id)
    instrument = db.get(Instrument, payload.instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    existing = db.scalar(
        select(AccountCompanyAction).where(
            AccountCompanyAction.user_id == context.user.id,
            AccountCompanyAction.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    action = AccountCompanyAction(
        user_id=context.user.id,
        account_id=account_id,
        idempotency_key=idempotency_key,
        **payload.model_dump(),
    )
    db.add(action)
    db.flush()
    if payload.action_type is CompanyActionType.CASH_DIVIDEND:
        db.add(
            CashLedgerEntry(
                user_id=context.user.id,
                account_id=account_id,
                company_action_id=action.id,
                entry_type=CashEntryType.DIVIDEND,
                amount=money(payload.cash_amount),
                occurred_at=payload.effective_at,
                description=f"{instrument.name}现金分红",
                idempotency_key=f"{idempotency_key}:cash",
            )
        )
    rebuild_account(db, context.user.id, account_id)
    db.commit()
    return action


@router.get("/positions", response_model=list[PositionResponse])
def list_positions(
    instrument_id: UUID | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[PositionResponse]:
    set_user_context(db, context.user.id)
    query = (
        select(PositionProjection)
        .options(joinedload(PositionProjection.instrument))
        .where(
            PositionProjection.user_id == context.user.id,
            PositionProjection.quantity != 0,
        )
    )
    if instrument_id:
        query = query.where(PositionProjection.instrument_id == instrument_id)
    positions = db.scalars(query.order_by(PositionProjection.updated_at.desc())).all()
    return [_position_response(db, position) for position in positions]
