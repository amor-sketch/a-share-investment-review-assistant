from datetime import date

from app.db.models import DataSourceConfig, MarketDataUsageMonthly
from app.modules.market.realtime import quota_policy


def test_quota_policy_treats_unsaved_usage_defaults_as_zero() -> None:
    config = DataSourceConfig(
        provider="IFIND_QUANTAPI",
        category="MARKET",
        config={"monthly_quota": 3_000_000, "refresh_seconds": 60},
    )
    usage = MarketDataUsageMonthly(provider="IFIND_QUANTAPI", month=date(2026, 8, 1))

    policy = quota_policy(config, usage)

    assert policy["mode"] == "ALL_DOSSIERS"
    assert policy["ratio"] == 0
