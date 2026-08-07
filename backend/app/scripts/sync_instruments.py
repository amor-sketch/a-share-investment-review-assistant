import argparse
from pathlib import Path

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.modules.market.providers import (
    StandardCsvInstrumentProvider,
    TushareInstrumentProvider,
)
from app.modules.market.sync import sync_instruments


def main() -> None:
    parser = argparse.ArgumentParser(description="同步沪深证券基础档案")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path, help="标准UTF-8 CSV路径")
    source.add_argument("--tushare", action="store_true", help="使用实例管理员令牌")
    args = parser.parse_args()

    if args.csv:
        records = StandardCsvInstrumentProvider().read(args.csv)
        source_name = "CSV"
    else:
        token = get_settings().tushare_token
        if not token:
            parser.error("请先设置 APP_TUSHARE_TOKEN")
        records = TushareInstrumentProvider(token).fetch()
        source_name = "TUSHARE"

    with SessionLocal() as db:
        count = sync_instruments(db, records, source_name)
    print(f"已同步 {count} 条证券档案（{source_name}）")


if __name__ == "__main__":
    main()
