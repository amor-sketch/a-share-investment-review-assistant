from app.modules.imports.parser import CsvImportError, parse_csv_bytes


def test_standard_chinese_csv_autodetects_and_fingerprints_rows() -> None:
    content = (
        "证券代码,买卖方向,成交时间,成交价格,成交数量,佣金,过户费,印花税,成交编号\n"
        "000001.SZ,买入,2026-08-03 10:00:00,10.00,100,5,0.01,0,T001\n"
        "000001.SZ,卖出,2026-08-04 10:00:00,11.00,100,5,0.01,0.55,T002\n"
    ).encode()
    parsed = parse_csv_bytes(content)
    assert parsed.mapping["code"] == "证券代码"
    assert parsed.rows[0].normalized["side"] == "BUY"
    assert parsed.rows[0].normalized["executed_at"].endswith("+08:00")
    assert parsed.rows[0].fingerprint
    assert parsed.rows[0].fingerprint != parsed.rows[1].fingerprint


def test_gb18030_and_bad_rows_are_supported_without_hiding_errors() -> None:
    content = (
        "股票代码,方向,成交日期,成交价,数量\n"
        "600519,买,2026-08-03,100.00,100\n"
        "600519,未知,2026-08-04,101.00,100\n"
    ).encode("gb18030")
    parsed = parse_csv_bytes(content)
    assert parsed.encoding == "gb18030"
    assert parsed.rows[0].error is None
    assert parsed.rows[1].error == "买卖方向无法识别"


def test_missing_required_mapping_is_rejected() -> None:
    try:
        parse_csv_bytes("代码,价格\n000001,10\n".encode())
    except CsvImportError as exc:
        assert "必填字段" in str(exc)
    else:
        raise AssertionError("missing mapping should fail")
