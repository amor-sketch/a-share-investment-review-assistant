import ipaddress
import json
import socket
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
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
    """Vendor-neutral GET-only contract: GET /v1/ping and GET /v1/trades."""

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

    def fetch_trades(self) -> list[BrokerTradeRecord]:
        result = self._get("v1/trades")
        if not isinstance(result, dict) or not isinstance(result.get("trades"), list):
            raise RuntimeError("上游成交响应格式无效")
        records: list[BrokerTradeRecord] = []
        for item in result["trades"]:
            if not isinstance(item, dict):
                raise RuntimeError("上游成交记录格式无效")
            executed_at = datetime.fromisoformat(str(item["executed_at"]))
            if executed_at.tzinfo is None:
                raise RuntimeError("上游成交时间必须包含时区")
            records.append(
                BrokerTradeRecord(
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
                )
            )
        return records
