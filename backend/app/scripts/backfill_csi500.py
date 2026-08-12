"""Idempotently backfill CSI 500 daily bars through the official Tushare API.

No market data or provider token is committed to the repository. The instance
administrator supplies ``APP_TUSHARE_TOKEN`` when running this command.
"""

import argparse
from datetime import date

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.modules.market.providers import TushareInstrumentProvider
from app.modules.market.sync import sync_benchmark_bars

BENCHMARK_CODE = "000905.SH"


def backfill(start: date, end: date, token: str | None = None) -> int:
    provider_token = (token or get_settings().tushare_token or "").strip()
    if not provider_token:
        raise RuntimeError("请先设置 APP_TUSHARE_TOKEN")
    records = TushareInstrumentProvider(provider_token).fetch_benchmark_bars(
        BENCHMARK_CODE,
        start,
        end,
    )
    if not records:
        raise RuntimeError("Tushare 未返回指定区间的中证500日线数据")
    with SessionLocal() as db:
        written = sync_benchmark_bars(db, records, "TUSHARE")
        db.commit()
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="通过 Tushare 回填中证500正式日线")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end 不能早于 --start")
    print(f"已幂等回填 {backfill(args.start, args.end)} 条中证500日线。")


if __name__ == "__main__":
    main()
