"""Deterministic, clearly fictional starter data for a new local instance.

No network request or third-party market data is used. The reserved 990xxx
codes and every record label make it impossible to mistake this fixture for a
real brokerage account.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Account,
    AccountStatus,
    Board,
    CashEntryType,
    CashLedgerEntry,
    DailyBar,
    Exchange,
    Instrument,
    InstrumentStatus,
    LatestQuote,
    RealtimeQuoteStatus,
    SecurityType,
    Trade,
    TradeSide,
    TradeSource,
    TradingCalendarDay,
)
from app.domain.market_rules import money
from app.modules.identity.dependencies import set_user_context
from app.modules.portfolio.service import rebuild_account

SHANGHAI = ZoneInfo("Asia/Shanghai")
SOURCE = "DEMO_SYNTHETIC"
ZERO = Decimal("0")
OPENING_CASH = Decimal("500000")


@dataclass(frozen=True)
class DemoInstrument:
    name: str
    canonical_code: str
    exchange: Exchange
    board: Board
    base_price: Decimal

    @property
    def symbol(self) -> str:
        return self.canonical_code.split(".", 1)[0]


@dataclass(frozen=True)
class DemoOperation:
    instrument_index: int
    day_index: int
    side: TradeSide
    quantity: Decimal


INSTRUMENTS = (
    DemoInstrument("演示成长A", "990001.SZ", Exchange.SZSE, Board.CHINEXT, Decimal("38")),
    DemoInstrument("演示周期B", "990002.SZ", Exchange.SZSE, Board.MAIN, Decimal("24")),
    DemoInstrument("演示防守C", "990003.SH", Exchange.SSE, Board.MAIN, Decimal("16")),
)

OPERATIONS = (
    DemoOperation(0, 8, TradeSide.BUY, Decimal("1000")),
    DemoOperation(1, 14, TradeSide.BUY, Decimal("2000")),
    DemoOperation(2, 20, TradeSide.BUY, Decimal("3000")),
    DemoOperation(0, 34, TradeSide.BUY, Decimal("500")),
    DemoOperation(1, 48, TradeSide.SELL, Decimal("800")),
    DemoOperation(2, 58, TradeSide.BUY, Decimal("1000")),
    DemoOperation(0, 69, TradeSide.SELL, Decimal("600")),
    DemoOperation(1, 82, TradeSide.BUY, Decimal("500")),
    DemoOperation(2, 94, TradeSide.SELL, Decimal("1500")),
    DemoOperation(0, 108, TradeSide.BUY, Decimal("300")),
    DemoOperation(1, 118, TradeSide.SELL, Decimal("700")),
    DemoOperation(2, 128, TradeSide.SELL, Decimal("500")),
)


def _trading_dates(end: date, count: int = 145) -> list[date]:
    result: list[date] = []
    current = end
    while len(result) < count:
        if current.weekday() < 5:
            result.append(current)
        current -= timedelta(days=1)
    return list(reversed(result))


def _close_price(base: Decimal, index: int, instrument_index: int) -> Decimal:
    trend = Decimal(index) * Decimal("0.045")
    wave_step = (index * (instrument_index + 3)) % 17 - 8
    wave = Decimal(wave_step) * Decimal("0.18")
    return money(base + trend + wave)


def _ensure_instruments(db: Session, now: datetime) -> list[Instrument]:
    result: list[Instrument] = []
    for spec in INSTRUMENTS:
        instrument = db.scalar(
            select(Instrument).where(Instrument.canonical_code == spec.canonical_code)
        )
        if instrument is None:
            instrument = Instrument(
                exchange=spec.exchange,
                symbol=spec.symbol,
                canonical_code=spec.canonical_code,
                name=spec.name,
                pinyin="demo",
                security_type=SecurityType.STOCK,
                board=spec.board,
                status=InstrumentStatus.LISTED,
                currency="CNY",
                lot_size=100,
                price_tick="0.01",
                settlement_cycle=1,
                is_st=False,
                listed_on=date(2020, 1, 1),
                delisted_on=None,
                source=SOURCE,
                source_updated_at=now,
                version=1,
            )
            db.add(instrument)
            db.flush()
        result.append(instrument)
    return result


def _ensure_calendar(db: Session, dates: list[date], now: datetime) -> None:
    start, end = dates[0], dates[-1]
    for exchange in Exchange:
        existing = {
            item.calendar_date
            for item in db.scalars(
                select(TradingCalendarDay).where(
                    TradingCalendarDay.exchange == exchange,
                    TradingCalendarDay.calendar_date.between(start, end),
                )
            )
        }
        previous_open: date | None = None
        current = start
        while current <= end:
            is_open = current.weekday() < 5
            if current not in existing:
                db.add(
                    TradingCalendarDay(
                        exchange=exchange,
                        calendar_date=current,
                        is_open=is_open,
                        previous_open_date=previous_open,
                        source=SOURCE,
                        source_updated_at=now,
                    )
                )
            if is_open:
                previous_open = current
            current += timedelta(days=1)


def _ensure_bars(
    db: Session,
    instruments: list[Instrument],
    dates: list[date],
    now: datetime,
) -> dict[UUID, dict[date, Decimal]]:
    prices: dict[UUID, dict[date, Decimal]] = {}
    for instrument_index, (spec, instrument) in enumerate(
        zip(INSTRUMENTS, instruments, strict=True)
    ):
        existing = {
            item.trade_date
            for item in db.scalars(
                select(DailyBar).where(
                    DailyBar.instrument_id == instrument.id,
                    DailyBar.trade_date.between(dates[0], dates[-1]),
                )
            )
        }
        lookup: dict[date, Decimal] = {}
        previous = _close_price(spec.base_price, 0, instrument_index)
        for index, trade_date in enumerate(dates):
            close = _close_price(spec.base_price, index, instrument_index)
            lookup[trade_date] = close
            if trade_date not in existing:
                db.add(
                    DailyBar(
                        instrument_id=instrument.id,
                        trade_date=trade_date,
                        open_price=money((previous + close) / Decimal("2")),
                        high_price=money(close * Decimal("1.018")),
                        low_price=money(close * Decimal("0.982")),
                        close_price=close,
                        previous_close=previous,
                        volume_lots=Decimal(8000 + index * 13),
                        amount_thousand_cny=money(close * Decimal("800")),
                        source=SOURCE,
                        source_updated_at=now,
                    )
                )
            previous = close
        prices[instrument.id] = lookup

        quote = db.scalar(select(LatestQuote).where(LatestQuote.instrument_id == instrument.id))
        close = lookup[dates[-1]]
        quote_at = datetime.combine(dates[-1], datetime.min.time().replace(hour=15), SHANGHAI)
        if quote is None:
            db.add(
                LatestQuote(
                    instrument_id=instrument.id,
                    latest_price=close,
                    open_price=money(close * Decimal("0.995")),
                    high_price=money(close * Decimal("1.018")),
                    low_price=money(close * Decimal("0.982")),
                    quote_at=quote_at,
                    received_at=now,
                    source=SOURCE,
                    status=RealtimeQuoteStatus.CLOSED,
                )
            )
    return prices


def _fee_parts(price: Decimal, quantity: Decimal, side: TradeSide) -> tuple[Decimal, ...]:
    gross = money(price * quantity)
    commission = money(max(Decimal("5"), gross * Decimal("0.0003")))
    transfer_fee = money(gross * Decimal("0.00001"))
    stamp_duty = money(gross * Decimal("0.0005")) if side is TradeSide.SELL else ZERO
    total_fees = money(commission + transfer_fee + stamp_duty)
    net_cash = -gross - total_fees if side is TradeSide.BUY else gross - total_fees
    return gross, commission, transfer_fee, stamp_duty, total_fees, net_cash


def _add_trade_cash_entries(db: Session, trade: Trade) -> None:
    gross_sign = Decimal("-1") if trade.side is TradeSide.BUY else Decimal("1")
    entries = (
        (CashEntryType.TRADE_GROSS, trade.gross_amount * gross_sign, "演示成交金额"),
        (CashEntryType.COMMISSION, -trade.commission, "演示交易佣金"),
        (CashEntryType.TRANSFER_FEE, -trade.transfer_fee, "演示过户费"),
        (CashEntryType.STAMP_DUTY, -trade.stamp_duty, "演示印花税"),
    )
    for index, (entry_type, amount, description) in enumerate(entries):
        if amount == ZERO:
            continue
        db.add(
            CashLedgerEntry(
                user_id=trade.user_id,
                account_id=trade.account_id,
                trade_id=trade.id,
                reversal_id=None,
                company_action_id=None,
                entry_type=entry_type,
                amount=amount,
                occurred_at=trade.executed_at,
                description=f"{description}；完全虚构，仅用于体验功能",
                idempotency_key=f"{trade.idempotency_key}:cash:{index}",
            )
        )


def seed_fictional_demo(db: Session, user_id: UUID) -> None:
    set_user_context(db, user_id)
    if db.scalar(select(Account).where(Account.user_id == user_id, Account.name == "演示纪律账户")):
        return

    now = datetime.now(UTC)
    end = now.astimezone(SHANGHAI).date()
    while end.weekday() >= 5:
        end -= timedelta(days=1)
    dates = _trading_dates(end)
    instruments = _ensure_instruments(db, now)
    _ensure_calendar(db, dates, now)
    prices = _ensure_bars(db, instruments, dates, now)

    account = Account(
        user_id=user_id,
        name="演示纪律账户",
        currency="CNY",
        status=AccountStatus.ACTIVE,
        commission_rate=Decimal("0.0003"),
        minimum_commission=Decimal("5"),
        version=1,
        created_at=datetime.combine(dates[0], datetime.min.time().replace(hour=9), SHANGHAI),
    )
    db.add(account)
    db.flush()
    db.add(
        CashLedgerEntry(
            user_id=user_id,
            account_id=account.id,
            trade_id=None,
            reversal_id=None,
            company_action_id=None,
            entry_type=CashEntryType.DEPOSIT,
            amount=OPENING_CASH,
            occurred_at=account.created_at,
            description="演示初始资金50万元；完全虚构，仅用于体验功能",
            idempotency_key="fictional-demo:opening-cash",
        )
    )

    for number, operation in enumerate(OPERATIONS, start=1):
        instrument = instruments[operation.instrument_index]
        trade_date = dates[operation.day_index]
        price = prices[instrument.id][trade_date]
        gross, commission, transfer, stamp, fees, net_cash = _fee_parts(
            price, operation.quantity, operation.side
        )
        trade = Trade(
            id=uuid4(),
            user_id=user_id,
            account_id=account.id,
            instrument_id=instrument.id,
            confirmation_id=None,
            side=operation.side,
            source=TradeSource.MANUAL,
            trade_date=trade_date,
            executed_at=datetime.combine(
                trade_date, datetime.min.time().replace(hour=14, minute=50), SHANGHAI
            ),
            price=price,
            quantity=operation.quantity,
            gross_amount=gross,
            commission=commission,
            transfer_fee=transfer,
            stamp_duty=stamp,
            other_fee=ZERO,
            total_fees=fees,
            net_cash_amount=net_cash,
            fees_estimated=False,
            fee_rule_snapshot={"mode": SOURCE, "notice": "完全虚构，仅用于体验功能"},
            external_ref=f"DEMO-{number:03d}",
            idempotency_key=f"fictional-demo:trade:{number:03d}",
            note="演示成交；不是任何真实股票、行情或投资建议",
        )
        db.add(trade)
        db.flush()
        _add_trade_cash_entries(db, trade)

    db.flush()
    rebuild_account(db, user_id, account.id)
