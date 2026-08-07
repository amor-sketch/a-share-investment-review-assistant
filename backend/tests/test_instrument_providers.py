from pathlib import Path

import pytest

from app.db.models import Board, Exchange, SecurityType
from app.modules.market.providers import StandardCsvInstrumentProvider


def test_standard_csv_provider_parses_stock_and_etf(tmp_path: Path) -> None:
    path = tmp_path / "instruments.csv"
    path.write_text(
        "canonical_code,name,security_type,board,status,listed_on,delisted_on,"
        "pinyin,lot_size,price_tick,is_st\n"
        "600519.SH,贵州茅台,STOCK,MAIN,LISTED,20010827,,gzmt,100,0.01,false\n"
        "159915.SZ,创业板ETF,ETF,CHINEXT,LISTED,20111209,,cybetf,100,0.001,false\n",
        encoding="utf-8",
    )

    records = StandardCsvInstrumentProvider().read(path)

    assert len(records) == 2
    assert records[0].exchange is Exchange.SSE
    assert records[0].board is Board.MAIN
    assert records[1].security_type is SecurityType.ETF
    assert records[1].canonical_code == "159915.SZ"


def test_standard_csv_provider_rejects_incomplete_schema(tmp_path: Path) -> None:
    path = tmp_path / "invalid.csv"
    path.write_text("canonical_code,name\n600519.SH,贵州茅台\n", encoding="utf-8")

    with pytest.raises(ValueError, match="CSV缺少字段"):
        StandardCsvInstrumentProvider().read(path)
