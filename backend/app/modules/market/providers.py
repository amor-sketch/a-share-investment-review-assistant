import csv
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from app.db.models import Board, Exchange, InstrumentStatus, SecurityType


@dataclass(frozen=True)
class InstrumentRecord:
    exchange: Exchange
    symbol: str
    canonical_code: str
    name: str
    pinyin: str
    security_type: SecurityType
    board: Board
    status: InstrumentStatus
    currency: str
    lot_size: int
    price_tick: str
    is_st: bool
    listed_on: date | None
    delisted_on: date | None


@dataclass(frozen=True)
class CalendarRecord:
    exchange: Exchange
    calendar_date: date
    is_open: bool
    previous_open_date: date | None


@dataclass(frozen=True)
class DailyBarRecord:
    canonical_code: str
    trade_date: date
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    close_price: Decimal
    previous_close: Decimal
    volume_lots: Decimal
    amount_thousand_cny: Decimal


@dataclass(frozen=True)
class BenchmarkBarRecord:
    benchmark_code: str
    trade_date: date
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    close_price: Decimal
    previous_close: Decimal


@dataclass(frozen=True)
class RealtimeQuoteRecord:
    canonical_code: str
    latest_price: Decimal
    open_price: Decimal | None
    high_price: Decimal | None
    low_price: Decimal | None
    quote_at: datetime


def _parse_date(value: str | None) -> date | None:
    raw = (value or "").strip()
    if not raw:
        return None
    compact = raw.replace("-", "")
    if len(compact) != 8 or not compact.isdigit():
        raise ValueError(f"无效日期：{raw}")
    return date(int(compact[:4]), int(compact[4:6]), int(compact[6:]))


def _exchange_from_code(canonical_code: str) -> Exchange:
    suffix = canonical_code.upper().rsplit(".", 1)[-1]
    if suffix == "SH":
        return Exchange.SSE
    if suffix == "SZ":
        return Exchange.SZSE
    raise ValueError(f"仅支持沪深代码：{canonical_code}")


class IFindRealtimeProvider:
    """Official iFinD QuantAPI HTTP adapter for latest A-share quotes."""

    endpoint = "https://quantapi.51ifind.com/api/v1/real_time_quotation"
    indicators = "open,high,low,latest"

    def __init__(
        self,
        access_token: str,
        timeout_seconds: int = 20,
        endpoint: str | None = None,
    ) -> None:
        if not access_token.strip():
            raise ValueError("iFinD访问令牌不能为空")
        self.access_token = access_token.strip()
        self.timeout_seconds = timeout_seconds
        self.endpoint = endpoint or self.endpoint

    def fetch(self, canonical_codes: list[str]) -> tuple[list[RealtimeQuoteRecord], int]:
        if not canonical_codes:
            return [], 0
        payload = {"codes": ",".join(canonical_codes), "indicators": self.indicators}
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "access_token": self.access_token,
                "ifindlang": "cn",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:  # noqa: S310
            result: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        error_code = result.get("errorcode", result.get("code", 0))
        if error_code not in (0, "0", None):
            raise RuntimeError(result.get("errmsg") or result.get("msg") or "iFinD返回错误")
        records = self._convert_response(result)
        data_volume = int(result.get("dataVol") or result.get("data_vol") or 0)
        return records, data_volume or len(canonical_codes) * 4

    def ping(self, canonical_code: str = "300033.SZ") -> None:
        records, _ = self.fetch([canonical_code])
        if not records:
            raise RuntimeError("iFinD连接成功但未返回行情")

    def _convert_response(self, response: dict[str, Any]) -> list[RealtimeQuoteRecord]:
        rows = self._rows(response)
        records: list[RealtimeQuoteRecord] = []
        for row in rows:
            code = str(
                row.get("thscode")
                or row.get("code")
                or row.get("codes")
                or row.get("canonical_code")
                or ""
            ).upper()
            latest = self._decimal(row.get("latest"))
            if not code or latest is None:
                continue
            records.append(
                RealtimeQuoteRecord(
                    canonical_code=code,
                    latest_price=latest,
                    open_price=self._decimal(row.get("open")),
                    high_price=self._decimal(row.get("high")),
                    low_price=self._decimal(row.get("low")),
                    quote_at=self._timestamp(row.get("time") or row.get("quote_time")),
                )
            )
        return records

    @staticmethod
    def _decimal(value: object) -> Decimal | None:
        if value in (None, "", "--"):
            return None
        if isinstance(value, list):
            value = value[-1] if value else None
        return Decimal(str(value)) if value not in (None, "", "--") else None

    @staticmethod
    def _timestamp(value: object) -> datetime:
        if isinstance(value, list):
            value = value[-1] if value else None
        if value:
            raw = str(value).replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(raw)
                return (
                    parsed.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
                    if parsed.tzinfo is None
                    else parsed
                )
            except ValueError:
                pass
        return datetime.now(UTC)

    @staticmethod
    def _rows(response: dict[str, Any]) -> list[dict[str, Any]]:
        payload = response.get("data", response)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        tables = payload.get("tables") if isinstance(payload, dict) else None
        if tables is None:
            tables = response.get("tables")
        rows: list[dict[str, Any]] = []
        if isinstance(tables, list):
            for item in tables:
                if not isinstance(item, dict):
                    continue
                table = item.get("table")
                if isinstance(table, dict):
                    length = max(
                        (len(value) for value in table.values() if isinstance(value, list)),
                        default=1,
                    )
                    for index in range(length):
                        row: dict[str, Any] = {
                            "thscode": item.get("thscode") or item.get("code"),
                            "time": item.get("time"),
                        }
                        for key, value in table.items():
                            row[key] = (
                                value[index]
                                if isinstance(value, list) and index < len(value)
                                else value
                            )
                        rows.append(row)
                else:
                    rows.append(item)
        elif isinstance(payload, dict):
            codes = payload.get("thscode") or payload.get("codes")
            data = payload.get("data")
            if isinstance(codes, list) and isinstance(data, list):
                indicators = payload.get("indicators") or []
                for code, values in zip(codes, data, strict=False):
                    row = {"thscode": code}
                    if isinstance(values, dict):
                        row.update(values)
                    elif isinstance(values, list):
                        row.update(dict(zip(indicators, values, strict=False)))
                    rows.append(row)
        return rows


class StandardCsvInstrumentProvider:
    """Vendor-neutral UTF-8 CSV fallback for stock and ETF master data."""

    required_columns = {
        "canonical_code",
        "name",
        "security_type",
        "board",
        "status",
        "listed_on",
        "delisted_on",
        "pinyin",
        "lot_size",
        "price_tick",
        "is_st",
    }

    def read(self, path: Path) -> list[InstrumentRecord]:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = self.required_columns - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"CSV缺少字段：{', '.join(sorted(missing))}")
            return [self._convert(row) for row in reader]

    def _convert(self, row: dict[str, str]) -> InstrumentRecord:
        code = row["canonical_code"].strip().upper()
        exchange = _exchange_from_code(code)
        symbol = code.split(".", 1)[0]
        return InstrumentRecord(
            exchange=exchange,
            symbol=symbol,
            canonical_code=code,
            name=row["name"].strip(),
            pinyin=row["pinyin"].strip().lower(),
            security_type=SecurityType(row["security_type"].strip().upper()),
            board=Board(row["board"].strip().upper()),
            status=InstrumentStatus(row["status"].strip().upper()),
            currency="CNY",
            lot_size=int(row["lot_size"]),
            price_tick=row["price_tick"].strip(),
            is_st=row["is_st"].strip().lower() in {"1", "true", "yes", "是"},
            listed_on=_parse_date(row["listed_on"]),
            delisted_on=_parse_date(row["delisted_on"]),
        )


class StandardCsvBenchmarkProvider:
    """Vendor-neutral UTF-8 CSV fallback for benchmark daily bars."""

    required_columns = {
        "benchmark_code",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "previous_close",
    }

    def read(self, path: Path) -> list[BenchmarkBarRecord]:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = self.required_columns - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"CSV缺少字段：{', '.join(sorted(missing))}")
            records: list[BenchmarkBarRecord] = []
            for row in reader:
                trade_date = _parse_date(row["trade_date"])
                if trade_date is None:
                    raise ValueError("基准行情交易日期不能为空")
                records.append(
                    BenchmarkBarRecord(
                        benchmark_code=row["benchmark_code"].strip().upper(),
                        trade_date=trade_date,
                        open_price=Decimal(row["open"]),
                        high_price=Decimal(row["high"]),
                        low_price=Decimal(row["low"]),
                        close_price=Decimal(row["close"]),
                        previous_close=Decimal(row["previous_close"]),
                    )
                )
            return records


class TushareInstrumentProvider:
    """Tushare stock_basic adapter. Tokens are supplied by the instance admin."""

    endpoint = "https://api.tushare.pro"

    def __init__(
        self,
        token: str,
        timeout_seconds: int = 30,
        endpoint: str | None = None,
    ) -> None:
        if not token.strip():
            raise ValueError("Tushare令牌不能为空")
        self.token = token
        self.timeout_seconds = timeout_seconds
        self.endpoint = endpoint or self.endpoint

    def fetch(self) -> list[InstrumentRecord]:
        records: list[InstrumentRecord] = []
        for list_status in ("L", "P", "D"):
            payload = {
                "api_name": "stock_basic",
                "token": self.token,
                "params": {"exchange": "", "list_status": list_status},
                "fields": (
                    "ts_code,symbol,name,cnspell,market,exchange,curr_type,"
                    "list_status,list_date,delist_date"
                ),
            }
            response = self.post(payload)
            records.extend(self._convert_response(response))
        return records

    def post(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:  # noqa: S310
            result: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        if result.get("code") not in (0, None):
            raise RuntimeError(result.get("msg") or "Tushare返回错误")
        return result

    def _convert_response(self, response: dict[str, Any]) -> Iterable[InstrumentRecord]:
        data = response.get("data") or {}
        fields = data.get("fields") or []
        for raw in data.get("items") or []:
            row = dict(zip(fields, raw, strict=False))
            code = str(row["ts_code"]).upper()
            exchange = _exchange_from_code(code)
            board = {
                "主板": Board.MAIN,
                "创业板": Board.CHINEXT,
                "科创板": Board.STAR,
            }.get(str(row.get("market")))
            if board is None or exchange not in {Exchange.SSE, Exchange.SZSE}:
                continue
            status = {
                "L": InstrumentStatus.LISTED,
                "P": InstrumentStatus.SUSPENDED,
                "D": InstrumentStatus.DELISTED,
            }[str(row["list_status"])]
            name = str(row["name"]).strip()
            yield InstrumentRecord(
                exchange=exchange,
                symbol=str(row["symbol"]).strip(),
                canonical_code=code,
                name=name,
                pinyin=str(row.get("cnspell") or "").lower(),
                security_type=SecurityType.STOCK,
                board=board,
                status=status,
                currency="CNY",
                lot_size=100,
                price_tick="0.01",
                is_st=name.lstrip("*").upper().startswith("ST"),
                listed_on=_parse_date(str(row.get("list_date") or "")),
                delisted_on=_parse_date(str(row.get("delist_date") or "")),
            )

    def fetch_calendar(
        self,
        exchange: Exchange,
        start_date: date,
        end_date: date,
    ) -> list[CalendarRecord]:
        response = self.post(
            {
                "api_name": "trade_cal",
                "token": self.token,
                "params": {
                    "exchange": exchange.value,
                    "start_date": start_date.strftime("%Y%m%d"),
                    "end_date": end_date.strftime("%Y%m%d"),
                },
                "fields": "exchange,cal_date,is_open,pretrade_date",
            }
        )
        data = response.get("data") or {}
        fields = data.get("fields") or []
        rows: list[CalendarRecord] = []
        for raw in data.get("items") or []:
            row = dict(zip(fields, raw, strict=False))
            rows.append(
                CalendarRecord(
                    exchange=Exchange(str(row.get("exchange") or exchange.value)),
                    calendar_date=_parse_date(str(row["cal_date"])) or start_date,
                    is_open=str(row["is_open"]) == "1",
                    previous_open_date=_parse_date(str(row.get("pretrade_date") or "")),
                )
            )
        return rows

    def fetch_daily_bars(
        self,
        *,
        trade_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        canonical_code: str | None = None,
    ) -> list[DailyBarRecord]:
        params = {
            key: value
            for key, value in {
                "trade_date": trade_date.strftime("%Y%m%d") if trade_date else None,
                "start_date": start_date.strftime("%Y%m%d") if start_date else None,
                "end_date": end_date.strftime("%Y%m%d") if end_date else None,
                "ts_code": canonical_code,
            }.items()
            if value
        }
        response = self.post(
            {
                "api_name": "daily",
                "token": self.token,
                "params": params,
                "fields": ("ts_code,trade_date,open,high,low,close,pre_close,vol,amount"),
            }
        )
        data = response.get("data") or {}
        fields = data.get("fields") or []
        rows: list[DailyBarRecord] = []
        for raw in data.get("items") or []:
            row = dict(zip(fields, raw, strict=False))
            parsed_date = _parse_date(str(row["trade_date"]))
            if parsed_date is None:
                continue
            rows.append(
                DailyBarRecord(
                    canonical_code=str(row["ts_code"]).upper(),
                    trade_date=parsed_date,
                    open_price=Decimal(str(row["open"])),
                    high_price=Decimal(str(row["high"])),
                    low_price=Decimal(str(row["low"])),
                    close_price=Decimal(str(row["close"])),
                    previous_close=Decimal(str(row["pre_close"])),
                    volume_lots=Decimal(str(row["vol"])),
                    amount_thousand_cny=Decimal(str(row["amount"])),
                )
            )
        return rows

    def fetch_benchmark_bars(
        self,
        benchmark_code: str,
        start_date: date,
        end_date: date,
    ) -> list[BenchmarkBarRecord]:
        response = self.post(
            {
                "api_name": "index_daily",
                "token": self.token,
                "params": {
                    "ts_code": benchmark_code,
                    "start_date": start_date.strftime("%Y%m%d"),
                    "end_date": end_date.strftime("%Y%m%d"),
                },
                "fields": "ts_code,trade_date,open,high,low,close,pre_close",
            }
        )
        data = response.get("data") or {}
        fields = data.get("fields") or []
        records: list[BenchmarkBarRecord] = []
        for raw in data.get("items") or []:
            row = dict(zip(fields, raw, strict=False))
            trade_date = _parse_date(str(row["trade_date"]))
            if trade_date is None:
                continue
            records.append(
                BenchmarkBarRecord(
                    benchmark_code=str(row["ts_code"]).upper(),
                    trade_date=trade_date,
                    open_price=Decimal(str(row["open"])),
                    high_price=Decimal(str(row["high"])),
                    low_price=Decimal(str(row["low"])),
                    close_price=Decimal(str(row["close"])),
                    previous_close=Decimal(str(row["pre_close"])),
                )
            )
        return records
