import csv
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.db.models import TradeSide
from app.domain.market_rules import SHANGHAI

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000

ALIASES: dict[str, tuple[str, ...]] = {
    "code": ("证券代码", "股票代码", "代码", "code", "symbol", "ts_code"),
    "side": ("买卖方向", "方向", "side", "action"),
    "executed_at": ("成交时间", "成交日期时间", "executed_at", "datetime"),
    "trade_date": ("成交日期", "交易日期", "trade_date", "date"),
    "trade_time": ("成交时刻", "交易时间", "trade_time", "time"),
    "price": ("成交价格", "成交价", "price"),
    "quantity": ("成交数量", "数量", "quantity", "qty"),
    "commission": ("佣金", "手续费", "commission"),
    "transfer_fee": ("过户费", "transfer_fee"),
    "stamp_duty": ("印花税", "stamp_duty"),
    "other_fee": ("其他费用", "other_fee"),
    "external_ref": ("成交编号", "委托编号", "external_ref", "trade_id"),
    "note": ("备注", "note"),
}
REQUIRED = {"code", "side", "price", "quantity"}


class CsvImportError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedRow:
    row_no: int
    raw: dict[str, str]
    normalized: dict[str, str]
    fingerprint: str | None
    error: str | None


@dataclass(frozen=True)
class ParsedCsv:
    headers: list[str]
    mapping: dict[str, str]
    rows: list[ParsedRow]
    encoding: str


def inspect_csv_bytes(content: bytes) -> tuple[list[str], str]:
    text, encoding = decode_csv(content)
    reader = csv.DictReader(io.StringIO(text))
    headers = [str(item).strip() for item in (reader.fieldnames or []) if item]
    if not headers:
        raise CsvImportError("CSV缺少表头")
    return headers, encoding


def decode_csv(content: bytes) -> tuple[str, str]:
    if len(content) > MAX_FILE_BYTES:
        raise CsvImportError("CSV文件不能超过5MB")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise CsvImportError("文件编码无法识别，请使用UTF-8或GB18030")


def auto_mapping(headers: list[str]) -> dict[str, str]:
    normalized_headers = {header.strip().lower(): header for header in headers}
    result: dict[str, str] = {}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            matched = normalized_headers.get(alias.lower())
            if matched:
                result[field] = matched
                break
    return result


def parse_csv_bytes(
    content: bytes,
    supplied_mapping: dict[str, str] | None = None,
) -> ParsedCsv:
    text, encoding = decode_csv(content)
    reader = csv.DictReader(io.StringIO(text))
    headers = [str(item).strip() for item in (reader.fieldnames or []) if item]
    if not headers:
        raise CsvImportError("CSV缺少表头")
    mapping = supplied_mapping or auto_mapping(headers)
    missing = REQUIRED - mapping.keys()
    has_time = "executed_at" in mapping or "trade_date" in mapping
    if missing or not has_time:
        names = "、".join(sorted(missing | (set() if has_time else {"executed_at"})))
        raise CsvImportError(f"请映射必填字段：{names}")
    unknown_headers = set(mapping.values()) - set(headers)
    if unknown_headers:
        raise CsvImportError("字段映射引用了不存在的表头")
    rows: list[ParsedRow] = []
    for row_no, raw_row in enumerate(reader, start=2):
        if row_no - 1 > MAX_ROWS:
            raise CsvImportError("单次最多导入10000行")
        raw = {str(key).strip(): (value or "").strip() for key, value in raw_row.items()}
        rows.append(_normalize_row(row_no, raw, mapping))
    if not rows:
        raise CsvImportError("CSV没有数据行")
    return ParsedCsv(headers=headers, mapping=mapping, rows=rows, encoding=encoding)


def _normalize_row(
    row_no: int,
    raw: dict[str, str],
    mapping: dict[str, str],
) -> ParsedRow:
    try:

        def value(field: str) -> str:
            return raw.get(mapping.get(field, ""), "").strip()

        code = value("code").upper()
        if not code:
            raise CsvImportError("证券代码为空")
        side_raw = value("side").upper()
        side_map = {
            "买": TradeSide.BUY.value,
            "买入": TradeSide.BUY.value,
            "BUY": TradeSide.BUY.value,
            "卖": TradeSide.SELL.value,
            "卖出": TradeSide.SELL.value,
            "SELL": TradeSide.SELL.value,
        }
        if side_raw not in side_map:
            raise CsvImportError("买卖方向无法识别")
        executed_at = _parse_datetime(
            value("executed_at"),
            value("trade_date"),
            value("trade_time"),
        )
        normalized = {
            "code": code,
            "side": side_map[side_raw],
            "executed_at": executed_at.isoformat(),
            "price": _decimal(value("price"), "成交价格"),
            "quantity": _decimal(value("quantity"), "成交数量"),
            "commission": _decimal(value("commission") or "0", "佣金", allow_zero=True),
            "transfer_fee": _decimal(value("transfer_fee") or "0", "过户费", allow_zero=True),
            "stamp_duty": _decimal(value("stamp_duty") or "0", "印花税", allow_zero=True),
            "other_fee": _decimal(value("other_fee") or "0", "其他费用", allow_zero=True),
            "external_ref": value("external_ref"),
            "note": value("note"),
            "fee_mode": (
                "ACTUAL"
                if any(
                    field in mapping
                    for field in ("commission", "transfer_fee", "stamp_duty", "other_fee")
                )
                else "AUTO"
            ),
        }
        fingerprint_source = {
            key: normalized[key]
            for key in (
                "code",
                "side",
                "executed_at",
                "price",
                "quantity",
                "commission",
                "transfer_fee",
                "stamp_duty",
                "other_fee",
                "external_ref",
            )
        }
        fingerprint = hashlib.sha256(
            json.dumps(
                fingerprint_source,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        return ParsedRow(row_no, raw, normalized, fingerprint, None)
    except (CsvImportError, InvalidOperation, ValueError) as exc:
        return ParsedRow(row_no, raw, {}, None, str(exc))


def _decimal(raw: str, label: str, *, allow_zero: bool = False) -> str:
    value = Decimal(raw.replace(",", ""))
    if value < 0 or (not allow_zero and value == 0):
        raise CsvImportError(f"{label}必须大于零")
    return format(value, "f")


def _parse_datetime(combined: str, day: str, clock: str) -> datetime:
    raw = combined or f"{day} {clock or '15:00:00'}"
    cleaned = raw.strip().replace("/", "-")
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=SHANGHAI)
    return parsed.astimezone(SHANGHAI)
