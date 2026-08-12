import ipaddress
import json
import socket
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol, cast
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.db.models import TradeSide


@dataclass(frozen=True)
class BrokerTradeRecord:
    external_ref: str
    canonical_code: str
    side: TradeSide
    executed_at: datetime
    price: Decimal
    quantity: Decimal
    commission: Decimal
    transfer_fee: Decimal
    stamp_duty: Decimal
    other_fee: Decimal
    note: str | None = None
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class BrokerAccountRecord:
    external_id: str
    name: str
    currency: str
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class BrokerBalanceRecord:
    external_ref: str
    cash_balance: Decimal
    total_assets: Decimal
    as_of: datetime
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class BrokerPositionRecord:
    external_ref: str
    canonical_code: str
    quantity: Decimal
    market_value: Decimal | None
    as_of: datetime
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class BrokerCashMovementRecord:
    external_ref: str
    movement_type: str
    amount: Decimal
    occurred_at: datetime
    note: str | None = None
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class BrokerCorporateActionRecord:
    external_ref: str
    canonical_code: str
    action_type: str
    occurred_at: datetime
    payload: dict[str, object]
    raw_payload: dict[str, object] = field(default_factory=dict, repr=False, compare=False)


class ReadOnlyBrokerAdapter(Protocol):
    """Deliberately has no order, cancel, transfer or mutation operation."""

    def test_connection(self) -> None: ...

    def fetch_trades(self) -> list[BrokerTradeRecord]: ...


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Request | None:
        raise HTTPError(req.full_url, code, "券商只读接口不允许重定向", headers, fp)


def validate_public_https_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("券商连接地址必须是无内嵌凭据的 HTTPS 地址")
    port = parsed.port or 443
    for item in socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM):
        address = ipaddress.ip_address(item[4][0])
        if not address.is_global:
            raise ValueError("券商连接地址不能指向本机或私有网络")
    return value.rstrip("/") + "/"


class GenericReadOnlyBrokerAdapter:
    """Vendor-neutral GET-only account contract. It exposes no mutation method."""

    def __init__(self, base_url: str, token: str, timeout_seconds: int = 20) -> None:
        self.base_url = validate_public_https_url(base_url)
        self.token = token
        self.timeout_seconds = timeout_seconds

    def _get(self, path: str) -> object:
        request = Request(
            urljoin(self.base_url, path),
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            method="GET",
        )
        opener = build_opener(NoRedirectHandler())
        with opener.open(request, timeout=self.timeout_seconds) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8"))

    def test_connection(self) -> None:
        result = self._get("v1/ping")
        if not isinstance(result, dict) or result.get("read_only") is not True:
            raise RuntimeError("上游未声明只读能力，已拒绝连接")

    @staticmethod
    def _aware_datetime(value: object, field: str) -> datetime:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            raise RuntimeError(f"上游{field}必须包含时区")
        return parsed

    @staticmethod
    def _items(result: object, key: str) -> list[dict[str, object]]:
        if not isinstance(result, dict) or not isinstance(result.get(key), list):
            raise RuntimeError(f"上游 {key} 响应格式无效")
        raw_items = result[key]
        if not all(isinstance(item, dict) for item in raw_items):
            raise RuntimeError(f"上游 {key} 记录格式无效")
        return [cast(dict[str, object], item) for item in raw_items]

    def fetch_accounts(self) -> list[BrokerAccountRecord]:
        items = self._items(self._get("v1/accounts"), "accounts")
        records = [
            BrokerAccountRecord(
                external_id=str(item["id"]),
                name=str(item.get("name") or item["id"]),
                currency=str(item.get("currency") or "CNY").upper(),
                raw_payload=item,
            )
            for item in items
        ]
        if not records:
            raise RuntimeError("上游没有可读取账户")
        if any(item.currency != "CNY" for item in records):
            raise RuntimeError("首版只允许人民币账户")
        return records

    def fetch_balance(self, account_id: str) -> BrokerBalanceRecord:
        result = self._get(f"v1/accounts/{account_id}/balances")
        if not isinstance(result, dict):
            raise RuntimeError("上游余额响应格式无效")
        return BrokerBalanceRecord(
            external_ref=str(result["external_ref"]),
            cash_balance=Decimal(str(result["cash_balance"])),
            total_assets=Decimal(str(result["total_assets"])),
            as_of=self._aware_datetime(result["as_of"], "余额时间"),
            raw_payload=cast(dict[str, object], result),
        )

    def fetch_positions(self, account_id: str) -> list[BrokerPositionRecord]:
        items = self._items(self._get(f"v1/accounts/{account_id}/positions"), "positions")
        return [
            BrokerPositionRecord(
                external_ref=str(item["external_ref"]),
                canonical_code=str(item["canonical_code"]).upper(),
                quantity=Decimal(str(item["quantity"])),
                market_value=(
                    Decimal(str(item["market_value"]))
                    if item.get("market_value") is not None
                    else None
                ),
                as_of=self._aware_datetime(item["as_of"], "持仓时间"),
                raw_payload=item,
            )
            for item in items
        ]

    def _fetch_executions(self, account_id: str) -> list[BrokerTradeRecord]:
        items = self._cursor_items(f"v1/accounts/{account_id}/executions", "executions")
        records: list[BrokerTradeRecord] = []
        for item in items:
            records.append(self._trade_record(item))
        return records

    def _cursor_items(self, path: str, key: str) -> list[dict[str, object]]:
        cursor = ""
        collected: list[dict[str, object]] = []
        seen: set[str] = set()
        for _ in range(100):
            result = self._get(f"{path}?cursor={quote(cursor, safe='')}")
            collected.extend(self._items(result, key))
            next_cursor = result.get("next_cursor") if isinstance(result, dict) else None
            if not next_cursor:
                return collected
            cursor = str(next_cursor)
            if cursor in seen:
                raise RuntimeError("上游游标发生循环，已中止同步")
            seen.add(cursor)
        raise RuntimeError("上游分页超过安全上限，已中止同步")

    def fetch_trades(self) -> list[BrokerTradeRecord]:
        account = self.fetch_accounts()[0]
        return self._fetch_executions(account.external_id)

    def _trade_record(self, item: dict[str, object]) -> BrokerTradeRecord:
        executed_at = self._aware_datetime(item["executed_at"], "成交时间")
        return BrokerTradeRecord(
            external_ref=str(item["external_ref"]),
            canonical_code=str(item["canonical_code"]).upper(),
            side=TradeSide(str(item["side"]).upper()),
            executed_at=executed_at,
            price=Decimal(str(item["price"])),
            quantity=Decimal(str(item["quantity"])),
            commission=Decimal(str(item.get("commission", "0"))),
            transfer_fee=Decimal(str(item.get("transfer_fee", "0"))),
            stamp_duty=Decimal(str(item.get("stamp_duty", "0"))),
            other_fee=Decimal(str(item.get("other_fee", "0"))),
            note=str(item["note"]) if item.get("note") else None,
            raw_payload=item,
        )

    def fetch_cash_movements(self, account_id: str) -> list[BrokerCashMovementRecord]:
        items = self._cursor_items(f"v1/accounts/{account_id}/cash-movements", "cash_movements")
        return [
            BrokerCashMovementRecord(
                external_ref=str(item["external_ref"]),
                movement_type=str(item["movement_type"]).upper(),
                amount=Decimal(str(item["amount"])),
                occurred_at=self._aware_datetime(item["occurred_at"], "资金时间"),
                note=str(item["note"]) if item.get("note") else None,
                raw_payload=item,
            )
            for item in items
        ]

    def fetch_corporate_actions(self, account_id: str) -> list[BrokerCorporateActionRecord]:
        path = f"v1/accounts/{account_id}/corporate-actions"
        try:
            result = self._get(f"{path}?cursor=")
        except HTTPError as exc:
            if exc.code == 404:
                return []
            raise
        if isinstance(result, dict) and result.get("unsupported") is True:
            return []
        items = self._items(result, "corporate_actions")
        cursor = result.get("next_cursor") if isinstance(result, dict) else None
        seen: set[str] = set()
        while cursor:
            cursor_text = str(cursor)
            if cursor_text in seen or len(seen) >= 99:
                raise RuntimeError("上游公司行动游标无效，已中止同步")
            seen.add(cursor_text)
            result = self._get(f"{path}?cursor={quote(cursor_text, safe='')}")
            items.extend(self._items(result, "corporate_actions"))
            cursor = result.get("next_cursor") if isinstance(result, dict) else None
        return [
            BrokerCorporateActionRecord(
                external_ref=str(item["external_ref"]),
                canonical_code=str(item["canonical_code"]).upper(),
                action_type=str(item["action_type"]).upper(),
                occurred_at=self._aware_datetime(item["occurred_at"], "公司行动时间"),
                payload=(
                    cast(dict[str, object], item["payload"])
                    if isinstance(item.get("payload"), dict)
                    else {}
                ),
                raw_payload=item,
            )
            for item in items
        ]

    def fetch_account_bundle(
        self,
    ) -> tuple[
        BrokerAccountRecord,
        BrokerBalanceRecord,
        list[BrokerPositionRecord],
        list[BrokerTradeRecord],
        list[BrokerCashMovementRecord],
        list[BrokerCorporateActionRecord],
    ]:
        account = self.fetch_accounts()[0]
        return (
            account,
            self.fetch_balance(account.external_id),
            self.fetch_positions(account.external_id),
            self._fetch_executions(account.external_id),
            self.fetch_cash_movements(account.external_id),
            self.fetch_corporate_actions(account.external_id),
        )
