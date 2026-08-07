from dataclasses import dataclass
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from app.db.models import (
    Board,
    Exchange,
    FeeKind,
    ListingStage,
    SecurityType,
    TradeSide,
)

MONEY = Decimal("0.01")
ZERO = Decimal("0")
SHANGHAI = ZoneInfo("Asia/Shanghai")


class MarketRuleViolation(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class FeeRule:
    kind: FeeKind
    rate: Decimal
    source_name: str
    source_url: str


@dataclass(frozen=True)
class CalculatedFees:
    commission: Decimal
    transfer_fee: Decimal
    stamp_duty: Decimal
    other_fee: Decimal
    snapshot: dict[str, str]

    @property
    def total(self) -> Decimal:
        return self.commission + self.transfer_fee + self.stamp_duty + self.other_fee


@dataclass(frozen=True)
class MarketRuleSnapshot:
    exchange: Exchange
    board: Board
    security_type: SecurityType
    risk_warning: bool
    listing_stage: ListingStage
    effective_from: date
    effective_until: date | None
    settlement_cycle: int
    lot_size: int
    price_tick: Decimal
    price_limit_ratio: Decimal | None
    initial_stage_open_days: int
    sessions: tuple[tuple[time, time], ...]
    source_url: str
    version: int


class MarketRuleEngine:
    """Pure rule resolver; all database and provider concerns stay outside."""

    def __init__(
        self,
        rules: list[MarketRuleSnapshot],
        calendar: dict[tuple[Exchange, date], bool],
    ) -> None:
        self.rules = tuple(rules)
        self.calendar = dict(calendar)

    def is_open_day(self, exchange: Exchange, value: date) -> bool:
        known = self.calendar.get((exchange, value))
        return known if known is not None else value.weekday() < 5

    def next_open_date(
        self,
        exchange: Exchange,
        acquired_on: date,
        settlement_cycle: int,
    ) -> date:
        current = acquired_on
        remaining = max(settlement_cycle, 0)
        while remaining:
            current += timedelta(days=1)
            if self.is_open_day(exchange, current):
                remaining -= 1
        return current

    def listing_stage(
        self,
        exchange: Exchange,
        listed_on: date | None,
        on_date: date,
    ) -> ListingStage:
        if listed_on is None or listed_on > on_date:
            return ListingStage.NORMAL
        open_days = 0
        current = listed_on
        while current <= on_date and open_days <= 5:
            if self.is_open_day(exchange, current):
                open_days += 1
            current += timedelta(days=1)
        return ListingStage.INITIAL if open_days <= 5 else ListingStage.NORMAL

    def resolve(
        self,
        *,
        exchange: Exchange,
        board: Board,
        security_type: SecurityType,
        risk_warning: bool,
        listed_on: date | None,
        on_date: date,
    ) -> MarketRuleSnapshot:
        stage = self.listing_stage(exchange, listed_on, on_date)
        matches = [
            rule
            for rule in self.rules
            if rule.exchange is exchange
            and rule.board is board
            and rule.security_type is security_type
            and rule.listing_stage is stage
            and rule.risk_warning is (
                risk_warning if stage is ListingStage.NORMAL else False
            )
            and rule.effective_from <= on_date
            and (rule.effective_until is None or rule.effective_until >= on_date)
        ]
        if not matches and stage is ListingStage.INITIAL:
            matches = [
                rule
                for rule in self.rules
                if rule.exchange is exchange
                and rule.board is board
                and rule.security_type is security_type
                and rule.listing_stage is ListingStage.NORMAL
                and rule.risk_warning is risk_warning
                and rule.effective_from <= on_date
                and (rule.effective_until is None or rule.effective_until >= on_date)
            ]
        if not matches:
            raise MarketRuleViolation(
                "MARKET_RULE_NOT_AVAILABLE",
                "该成交日期缺少适用的交易规则版本",
            )
        return max(matches, key=lambda item: (item.effective_from, item.version))

    def validate_session(
        self,
        executed_at: object,
        exchange: Exchange,
        sessions: tuple[tuple[time, time], ...],
    ) -> None:
        from datetime import datetime

        if not isinstance(executed_at, datetime) or executed_at.tzinfo is None:
            raise MarketRuleViolation("TIMEZONE_REQUIRED", "成交时间必须包含明确时区")
        local = executed_at.astimezone(SHANGHAI)
        if not self.is_open_day(exchange, local.date()):
            raise MarketRuleViolation("NON_TRADING_DAY", "该日期不是交易所开市日")
        current = local.time().replace(tzinfo=None)
        if not any(start <= current <= end for start, end in sessions):
            raise MarketRuleViolation(
                "OUTSIDE_TRADING_SESSION",
                "成交时间不在适用规则的竞价交易时段内",
            )

    def validate_price_limit(
        self,
        price: Decimal,
        previous_close: Decimal | None,
        rule: MarketRuleSnapshot,
    ) -> None:
        if previous_close is None or rule.price_limit_ratio is None:
            return
        lower = (previous_close * (Decimal("1") - rule.price_limit_ratio)).quantize(
            rule.price_tick,
            rounding=ROUND_HALF_UP,
        )
        upper = (previous_close * (Decimal("1") + rule.price_limit_ratio)).quantize(
            rule.price_tick,
            rounding=ROUND_HALF_UP,
        )
        if price < lower or price > upper:
            raise MarketRuleViolation(
                "PRICE_LIMIT_VIOLATION",
                f"成交价格超出当日涨跌幅范围 {lower}–{upper}",
            )


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def next_sellable_date(acquired_on: date, settlement_cycle: int) -> date:
    current = acquired_on
    remaining = max(settlement_cycle, 0)
    while remaining:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


def validate_trade_session(executed_at: object) -> None:
    from datetime import datetime

    if not isinstance(executed_at, datetime) or executed_at.tzinfo is None:
        raise MarketRuleViolation("TIMEZONE_REQUIRED", "成交时间必须包含明确时区")
    local = executed_at.astimezone(SHANGHAI)
    if local.date().weekday() >= 5:
        raise MarketRuleViolation("NON_TRADING_DAY", "周末不能记录A股成交")
    current = local.time().replace(tzinfo=None)
    in_morning = time(9, 30) <= current <= time(11, 30)
    in_afternoon = time(13) <= current <= time(15)
    if not (in_morning or in_afternoon):
        raise MarketRuleViolation(
            "OUTSIDE_TRADING_SESSION",
            "成交时间须在 09:30–11:30 或 13:00–15:00",
        )


def validate_order(
    *,
    side: TradeSide,
    price: Decimal,
    quantity: Decimal,
    price_tick: Decimal,
    lot_size: int,
    current_quantity: Decimal = ZERO,
) -> None:
    if price <= ZERO or quantity <= ZERO:
        raise MarketRuleViolation("INVALID_ORDER_VALUE", "价格和数量必须大于零")
    if price_tick <= ZERO or price % price_tick != ZERO:
        raise MarketRuleViolation("INVALID_PRICE_TICK", f"价格必须按 {price_tick} 元递增")
    if quantity != quantity.to_integral_value():
        raise MarketRuleViolation("INVALID_QUANTITY", "A股数量必须为整数股")
    lot = Decimal(lot_size)
    if side is TradeSide.BUY and quantity % lot != ZERO:
        raise MarketRuleViolation("INVALID_BUY_LOT", f"买入数量必须为 {lot_size} 股的整数倍")
    if (
        side is TradeSide.SELL
        and quantity % lot != ZERO
        and quantity != current_quantity
    ):
        raise MarketRuleViolation(
            "INVALID_SELL_LOT",
            f"卖出数量须为 {lot_size} 股整数倍；零股仅可一次性全部卖出",
        )


def calculate_fees(
    *,
    gross: Decimal,
    commission_rate: Decimal,
    minimum_commission: Decimal,
    rules: list[FeeRule],
    other_fee: Decimal = ZERO,
) -> CalculatedFees:
    if any(value < ZERO for value in (gross, commission_rate, minimum_commission, other_fee)):
        raise MarketRuleViolation("INVALID_FEE_VALUE", "金额和费率不能为负数")
    commission = ZERO
    if commission_rate > ZERO:
        commission = money(max(gross * commission_rate, minimum_commission))
    amounts = {FeeKind.TRANSFER_FEE: ZERO, FeeKind.STAMP_DUTY: ZERO}
    snapshot: dict[str, str] = {
        "commission_rate": str(commission_rate),
        "minimum_commission": str(minimum_commission),
    }
    for rule in rules:
        amounts[rule.kind] = money(gross * rule.rate)
        snapshot[f"{rule.kind.value.lower()}_rate"] = str(rule.rate)
        snapshot[f"{rule.kind.value.lower()}_source"] = rule.source_url
    return CalculatedFees(
        commission=commission,
        transfer_fee=amounts[FeeKind.TRANSFER_FEE],
        stamp_duty=amounts[FeeKind.STAMP_DUTY],
        other_fee=money(other_fee),
        snapshot=snapshot,
    )


def statutory_rule_required(
    security_type: SecurityType,
    side: TradeSide,
) -> set[FeeKind]:
    if security_type is SecurityType.ETF:
        return set()
    required = {FeeKind.TRANSFER_FEE}
    if side is TradeSide.SELL:
        required.add(FeeKind.STAMP_DUTY)
    return required
