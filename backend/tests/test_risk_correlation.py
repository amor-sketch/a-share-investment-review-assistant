from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from app.modules.v2.analytics import calculate_return_correlation


def test_return_correlation_uses_requested_common_window() -> None:
    first = UUID("00000000-0000-4000-8000-000000000101")
    second = UUID("00000000-0000-4000-8000-000000000102")
    inverse = UUID("00000000-0000-4000-8000-000000000103")
    prices = {first: Decimal("100"), second: Decimal("50"), inverse: Decimal("80")}
    rows: list[tuple[date, UUID, Decimal]] = []
    for offset in range(81):
        day = date(2026, 1, 1) + timedelta(days=offset)
        if offset:
            change = Decimal("0.02") if offset % 2 else Decimal("-0.01")
            prices[first] *= Decimal("1") + change
            prices[second] *= Decimal("1") + change
            prices[inverse] *= Decimal("1") - change
        rows.extend((day, instrument_id, price) for instrument_id, price in prices.items())

    result = calculate_return_correlation(rows, [first, second, inverse], 60)

    assert result["status"] == "COMPLETE"
    assert result["sample_days"] == 60
    assert Decimal(result["matrix"][0][1]) > Decimal("0.999")
    assert Decimal(result["matrix"][0][2]) < Decimal("-0.999")
    assert result["pairs"][0]["left_instrument_id"] == str(first)


def test_return_correlation_reports_partial_and_insufficient_samples() -> None:
    first = UUID("00000000-0000-4000-8000-000000000111")
    second = UUID("00000000-0000-4000-8000-000000000112")
    rows = [
        (date(2026, 1, 1) + timedelta(days=offset), instrument_id, Decimal(100 + offset))
        for offset in range(41)
        for instrument_id in (first, second)
    ]
    partial = calculate_return_correlation(rows, [first, second], 120)
    insufficient = calculate_return_correlation(rows[:40], [first, second], 60)

    assert partial["status"] == "PARTIAL"
    assert partial["sample_days"] == 40
    assert insufficient["status"] == "INSUFFICIENT_DATA"
