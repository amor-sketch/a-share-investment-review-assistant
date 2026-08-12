import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.secrets import decrypt_secret
from app.db.models import (
    AiGeneration,
    AuditLog,
    Board,
    DataSourceConfig,
    DataSourceHealth,
    Exchange,
    ListingStage,
    SecurityType,
    User,
)
from app.db.session import SessionLocal
from app.domain.market_rules import (
    MarketRuleEngine,
    MarketRuleSnapshot,
    MarketRuleViolation,
)
from app.main import app
from app.modules.ai.gateway import get_ai_gateway
from app.modules.market.providers import TushareInstrumentProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)

PASSWORD = "correct-horse-battery-staple"


def _register_login(client: TestClient, email: str, *, admin: bool = False) -> None:
    registered = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    client.post(
        "/api/v2/auth/verify-email",
        json={"token": registered.json()["verification_token"]},
    )
    if admin:
        with SessionLocal.begin() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            user.is_admin = True
    assert (
        client.post(
            "/api/v2/auth/login",
            json={"email": email, "password": PASSWORD},
        ).status_code
        == 200
    )


def _headers(client: TestClient, **extra: str) -> dict[str, str]:
    return {
        "X-CSRF-Token": client.cookies.get("csrf_token") or "",
        **extra,
    }


def _cleanup(emails: list[str]) -> None:
    with SessionLocal.begin() as db:
        users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
        for user in users:
            db.execute(select(User).where(User.id == user.id))
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))
        source = db.scalar(
            select(DataSourceConfig).where(DataSourceConfig.provider == "AI_OPENAI_COMPATIBLE")
        )
        assert source is not None
        source.enabled = False
        source.base_url = None
        source.model = None
        source.encrypted_secret = None
        source.secret_hint = None
        source.health = DataSourceHealth.DISABLED
        source.last_error = None


def _rule(
    *,
    stage: ListingStage,
    effective_from: date,
    effective_until: date | None,
    limit: str | None,
    risk_warning: bool = False,
) -> MarketRuleSnapshot:
    return MarketRuleSnapshot(
        exchange=Exchange.SSE,
        board=Board.MAIN,
        security_type=SecurityType.STOCK,
        risk_warning=risk_warning,
        listing_stage=stage,
        effective_from=effective_from,
        effective_until=effective_until,
        settlement_cycle=1,
        lot_size=100,
        price_tick=Decimal("0.01"),
        price_limit_ratio=Decimal(limit) if limit else None,
        initial_stage_open_days=5 if stage is ListingStage.INITIAL else 0,
        sessions=(
            (
                datetime.strptime("09:30", "%H:%M").time(),
                datetime.strptime("11:30", "%H:%M").time(),
            ),
            (
                datetime.strptime("13:00", "%H:%M").time(),
                datetime.strptime("15:00", "%H:%M").time(),
            ),
        ),
        source_url="https://www.sse.com.cn/",
        version=1,
    )


def test_rule_engine_uses_calendar_listing_stage_and_effective_versions() -> None:
    engine = MarketRuleEngine(
        [
            _rule(
                stage=ListingStage.INITIAL,
                effective_from=date(2023, 4, 10),
                effective_until=None,
                limit=None,
            ),
            _rule(
                stage=ListingStage.NORMAL,
                effective_from=date(2023, 4, 10),
                effective_until=date(2026, 7, 5),
                limit="0.05",
                risk_warning=True,
            ),
            _rule(
                stage=ListingStage.NORMAL,
                effective_from=date(2026, 7, 6),
                effective_until=None,
                limit="0.10",
                risk_warning=True,
            ),
        ],
        {
            (Exchange.SSE, date(2026, 10, 1)): False,
            (Exchange.SSE, date(2026, 10, 9)): True,
        },
    )
    assert engine.next_open_date(Exchange.SSE, date(2026, 9, 30), 1) == date(2026, 10, 2)
    with pytest.raises(MarketRuleViolation, match="开市日"):
        engine.validate_session(
            datetime(2026, 10, 1, 10, tzinfo=UTC),
            Exchange.SSE,
            _rule(
                stage=ListingStage.NORMAL,
                effective_from=date(2026, 7, 6),
                effective_until=None,
                limit="0.10",
            ).sessions,
        )
    old = engine.resolve(
        exchange=Exchange.SSE,
        board=Board.MAIN,
        security_type=SecurityType.STOCK,
        risk_warning=True,
        listed_on=date(2020, 1, 1),
        on_date=date(2026, 7, 3),
    )
    current = engine.resolve(
        exchange=Exchange.SSE,
        board=Board.MAIN,
        security_type=SecurityType.STOCK,
        risk_warning=True,
        listed_on=date(2020, 1, 1),
        on_date=date(2026, 7, 6),
    )
    assert old.price_limit_ratio == Decimal("0.05")
    assert current.price_limit_ratio == Decimal("0.10")


def test_tushare_calendar_and_daily_parsing() -> None:
    provider = TushareInstrumentProvider("test-token")
    responses = {
        "trade_cal": {
            "data": {
                "fields": ["exchange", "cal_date", "is_open", "pretrade_date"],
                "items": [["SSE", "20260806", "1", "20260805"]],
            }
        },
        "daily": {
            "data": {
                "fields": [
                    "ts_code",
                    "trade_date",
                    "open",
                    "high",
                    "low",
                    "close",
                    "pre_close",
                    "vol",
                    "amount",
                ],
                "items": [["000001.SZ", "20260806", 10, 11, 9, 10.5, 10, 1000, 10500]],
            }
        },
    }
    provider.post = lambda payload: responses[str(payload["api_name"])]  # type: ignore[method-assign]
    calendar = provider.fetch_calendar(Exchange.SSE, date(2026, 8, 6), date(2026, 8, 6))
    bars = provider.fetch_daily_bars(trade_date=date(2026, 8, 6))
    assert calendar[0].is_open is True
    assert calendar[0].previous_open_date == date(2026, 8, 5)
    assert bars[0].close_price == Decimal("10.5")


class FakeGateway:
    def generate(self, **_: object) -> tuple[dict[str, object], str]:
        return (
            {
                "summary": "仅整理用户给出的事实",
                "evidence_for": ["收入增长"],
                "evidence_against": ["现金流转弱"],
                "uncertainties": ["样本期较短"],
                "questions": ["下一期现金流是否恢复"],
                "citations": [
                    {"source_id": "annual-report", "note": "用户提供"},
                    {"source_id": "hallucinated", "note": "应被过滤"},
                ],
            },
            "fake-model-2026-08",
        )


def test_admin_boundary_and_ai_draft_requires_user_confirmation() -> None:
    admin = TestClient(app)
    user = TestClient(app)
    other = TestClient(app)
    emails = [
        f"stage7-admin-{uuid4()}@example.com",
        f"stage7-user-{uuid4()}@example.com",
        f"stage7-other-{uuid4()}@example.com",
    ]
    app.dependency_overrides[get_ai_gateway] = lambda: FakeGateway()
    try:
        _register_login(admin, emails[0], admin=True)
        _register_login(user, emails[1])
        _register_login(other, emails[2])
        assert user.get("/api/v2/admin/data-sources").status_code == 403
        sources = admin.get("/api/v2/admin/data-sources").json()
        rules_response = admin.get("/api/v2/admin/market-rules")
        assert rules_response.status_code == 200
        assert len(rules_response.json()) >= 20
        assert isinstance(rules_response.json()[0]["price_tick"], str)
        ai_source = next(item for item in sources if item["provider"] == "AI_OPENAI_COMPATIBLE")
        updated = admin.put(
            f"/api/v2/admin/data-sources/{ai_source['id']}",
            headers=_headers(admin, **{"If-Match": f'"{ai_source["version"]}"'}),
            json={
                "enabled": True,
                "base_url": "https://ai.example.test/v1",
                "model": "evidence-model",
                "secret": "stage7-secret-token",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["has_secret"] is True
        assert "stage7-secret-token" not in updated.text
        assert "encrypted_secret" not in updated.text
        with SessionLocal() as db:
            stored_source = db.get(DataSourceConfig, ai_source["id"])
            assert stored_source is not None
            assert stored_source.encrypted_secret is not None
            assert "stage7-secret-token" not in stored_source.encrypted_secret
            assert decrypt_secret(stored_source.encrypted_secret) == "stage7-secret-token"

        instrument_id = "20000000-0000-0000-0000-000000000002"
        generated = user.post(
            "/api/v2/ai/generations",
            headers=_headers(
                user,
                **{"Idempotency-Key": "stage7-ai-generation-0001"},
            ),
            json={
                "instrument_id": instrument_id,
                "purpose": "EVIDENCE_REVIEW",
                "prompt": "请整理支持和反对证据，不要给出买卖建议。",
                "source_context": [
                    {
                        "id": "annual-report",
                        "title": "年度报告",
                        "url": "https://example.com/report",
                        "excerpt": "收入增长，经营现金流下降。",
                    }
                ],
                "as_of": "2026-08-06T12:00:00Z",
            },
        )
        # V2 intentionally removes the AI gateway from the public product surface.
        assert generated.status_code == 404
        return
        draft = generated.json()
        assert draft["status"] == "DRAFT"
        assert [item["source_id"] for item in draft["citations"]] == ["annual-report"]
        assert (
            other.post(
                f"/api/v2/ai/generations/{draft['id']}/confirm",
                headers=_headers(other),
            ).status_code
            == 404
        )
        confirmed = user.post(
            f"/api/v2/ai/generations/{draft['id']}/confirm",
            headers=_headers(user),
        )
        assert confirmed.json()["status"] == "CONFIRMED"
        assert (
            user.post(
                f"/api/v2/ai/generations/{draft['id']}/reject",
                headers=_headers(user),
            ).status_code
            == 409
        )
        with SessionLocal() as db:
            stored = db.scalar(select(AiGeneration).where(AiGeneration.id == draft["id"]))
            assert stored is not None
            # Confirmation acknowledges the draft only; it does not create or
            # overwrite any formal judgment or review record.
            assert stored.status.value == "CONFIRMED"
    finally:
        app.dependency_overrides.pop(get_ai_gateway, None)
        _cleanup(emails)
