import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db.models import (
    AuditLog,
    EmailVerificationToken,
    Exchange,
    TradingCalendarDay,
    User,
    UserSession,
)
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)

INSTRUMENT_ID = "20000000-0000-0000-0000-000000000001"


def _register(client: TestClient, email: str) -> None:
    registered = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    token = registered.json()["verification_token"]
    client.post("/api/v2/auth/verify-email", json={"token": token})
    logged_in = client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert logged_in.status_code == 200


def _headers(client: TestClient, **extra: str) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or "", **extra}


def test_v2_opportunity_valuation_and_cross_user_isolation() -> None:
    owner = TestClient(app)
    other = TestClient(app)
    emails = [f"v2-owner-{uuid4()}@example.com", f"v2-other-{uuid4()}@example.com"]
    try:
        _register(owner, emails[0])
        _register(other, emails[1])

        created = owner.post(
            "/api/v2/opportunities",
            headers=_headers(owner),
            json={
                "instrument_id": INSTRUMENT_ID,
                "status": "WAITING",
                "track_type": "WAITING_PRICE",
                "target_buy_price": "88.50",
                "priority": 2,
                "research_reason": "验证经营现金流改善",
                "next_action": "阅读最新年报",
                "tags": ["测试"],
            },
        )
        assert created.status_code == 201
        assert created.json()["track_type"] == "WAITING_PRICE"
        assert created.json()["target_buy_price"] == "88.500000"
        assert len(owner.get("/api/v2/opportunities").json()) == 1
        assert len(owner.get("/api/v2/opportunities?track=WAITING_PRICE").json()) == 1
        assert owner.get("/api/v2/opportunities?track=LONG_TERM").json() == []
        assert other.get("/api/v2/opportunities").json() == []
        dossiers = owner.get("/api/v2/dossiers").json()
        assert dossiers["held_count"] == 0
        assert dossiers["other_count"] == 1
        assert dossiers["items"][0]["instrument"]["id"] == INSTRUMENT_ID
        assert "OPPORTUNITY" in dossiers["items"][0]["record_types"]
        assert other.get("/api/v2/dossiers").json()["items"] == []

        moved = owner.put(
            f"/api/v2/opportunities/{created.json()['id']}",
            headers=_headers(owner),
            json={
                "status": "RESEARCHING",
                "track_type": "LONG_TERM",
                "target_buy_price": None,
                "priority": 2,
                "research_reason": "继续跟踪现金流",
                "next_action": "等待下一期财报",
                "review_at": None,
                "tags": ["测试"],
                "version": created.json()["version"],
                "change_reason": "暂时没有买入计划",
            },
        )
        assert moved.status_code == 200
        assert moved.json()["track_type"] == "LONG_TERM"
        assert moved.json()["target_buy_price"] is None

        saved = owner.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/valuation",
            headers=_headers(owner, **{"If-Match-Version": "0"}),
            json={
                "bear_price": "80.00",
                "base_price": "100.00",
                "bull_price": "125.00",
                "rationale": "按三档经营情景估值",
                "source_note": "年度报告",
                "valid_until": (datetime.now(UTC) + timedelta(days=90)).isoformat(),
            },
        )
        assert saved.status_code == 200
        assert saved.json()["base_price"] == "100.000000"

        published = owner.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/valuation/publish",
            headers=_headers(owner, **{"Idempotency-Key": "v2-valuation-publish-1"}),
            json={},
        )
        assert published.status_code == 200
        assert published.json()["version_no"] == 1
        assert other.get(f"/api/v2/stocks/{INSTRUMENT_ID}/valuation").status_code == 404
        assert owner.get("/api/v2/war-room").status_code == 200
        snapshot = owner.get(f"/api/v2/stocks/{INSTRUMENT_ID}/snapshot")
        assert snapshot.status_code == 200
        assert snapshot.json()["instrument_id"] == INSTRUMENT_ID
        assert snapshot.json()["quantity"] == "0"
        assert snapshot.json()["portfolio_weight"] in (None, "0")
        assert owner.get("/api/v2/risk").status_code == 200
        assert owner.get("/api/v2/today").status_code == 200
    finally:
        with SessionLocal.begin() as db:
            user_ids = list(db.scalars(select(User.id).where(User.email.in_(emails))).all())
            if user_ids:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
                db.execute(
                    delete(EmailVerificationToken).where(
                        EmailVerificationToken.user_id.in_(user_ids)
                    )
                )
                db.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
                db.execute(delete(User).where(User.id.in_(user_ids)))


def _position_plan_payload(status: str = "TRIGGERED") -> dict[str, object]:
    levels = []
    for side in ("BUY", "SELL"):
        for level_no in range(1, 5):
            configured = side == "BUY" and level_no == 1
            levels.append(
                {
                    "side": side,
                    "level_no": level_no,
                    "price": "88.50" if configured else None,
                    "quantity": "300" if configured else None,
                    "status": status if configured else "UNTRIGGERED",
                }
            )
    return {
        "portfolio_role": "FORWARD",
        "target_quantity": "1200",
        "target_weight": "0.18000000",
        "levels": levels,
    }


def test_position_plan_versions_trigger_confirmation_and_isolation() -> None:
    owner = TestClient(app)
    other = TestClient(app)
    emails = [f"plan-owner-{uuid4()}@example.com", f"plan-other-{uuid4()}@example.com"]
    try:
        _register(owner, emails[0])
        _register(other, emails[1])
        empty = owner.get(f"/api/v2/stocks/{INSTRUMENT_ID}/position-plan")
        assert empty.status_code == 200
        assert empty.json()["version"] == 0
        assert len(empty.json()["levels"]) == 8

        saved = owner.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/position-plan",
            headers=_headers(
                owner,
                **{"If-Match": '"0"', "Idempotency-Key": "position-plan-create-0001"},
            ),
            json=_position_plan_payload(),
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["version"] == 1
        buy_one = next(
            item
            for item in saved.json()["levels"]
            if item["side"] == "BUY" and item["level_no"] == 1
        )
        assert buy_one["trigger_id"]
        assert len(owner.get("/api/v2/decision-tasks").json()["open_triggers"]) == 1
        assert other.get(f"/api/v2/stocks/{INSTRUMENT_ID}/position-plan").json()["version"] == 0

        blocked = owner.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/position-plan",
            headers=_headers(
                owner,
                **{"If-Match": '"1"', "Idempotency-Key": "position-plan-execute-0001"},
            ),
            json=_position_plan_payload("EXECUTED"),
        )
        assert blocked.status_code == 409
        assert blocked.json()["detail"]["code"] == "PRE_ACTION_CONFIRMATION_REQUIRED"

        confirmed = owner.post(
            f"/api/v2/plan-triggers/{buy_one['trigger_id']}/confirm",
            headers=_headers(owner, **{"Idempotency-Key": "position-plan-confirm-0001"}),
            json={
                "decision": "PROCEED",
                "checklist": {
                    "plan_still_valid": True,
                    "no_material_change": True,
                    "risk_within_limit": True,
                    "understands_not_trade": True,
                },
                "note": "测试投前确认",
            },
        )
        assert confirmed.status_code == 201
        executed = owner.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/position-plan",
            headers=_headers(
                owner,
                **{"If-Match": '"1"', "Idempotency-Key": "position-plan-execute-0002"},
            ),
            json=_position_plan_payload("EXECUTED"),
        )
        assert executed.status_code == 200, executed.text
        assert executed.json()["version"] == 2
        assert owner.get(f"/api/v2/stocks/{INSTRUMENT_ID}/snapshot").json()["quantity"] == "0"
        dossier = owner.get("/api/v2/dossiers?scope=other").json()["items"][0]
        assert dossier["portfolio_role"] == "FORWARD"
        assert dossier["position_plan_version"] == 2
        assert dossier["quantity"] == "0"
    finally:
        with SessionLocal.begin() as db:
            user_ids = list(db.scalars(select(User.id).where(User.email.in_(emails))).all())
            if user_ids:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
                db.execute(
                    delete(EmailVerificationToken).where(
                        EmailVerificationToken.user_id.in_(user_ids)
                    )
                )
                db.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
                db.execute(delete(User).where(User.id.in_(user_ids)))


def test_daily_command_loop_and_execution_review_isolation() -> None:
    owner = TestClient(app)
    other = TestClient(app)
    emails = [f"daily-owner-{uuid4()}@example.com", f"daily-other-{uuid4()}@example.com"]
    try:
        _register(owner, emails[0])
        _register(other, emails[1])
        next_review_at = datetime.now(UTC) + timedelta(hours=2)
        draft = owner.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/draft",
            headers={**_headers(owner), "If-Match": '"0"'},
            json={
                "thesis": "盈利质量仍需按计划持续验证。",
                "evidence_for": "现金流保持稳定。",
                "evidence_against": "需求恢复速度仍不确定。",
                "invalidation_conditions": "连续两个季度现金流显著恶化。",
                "confidence": 3,
                "next_review_at": next_review_at.isoformat(),
            },
        )
        assert draft.status_code == 200, draft.text
        published = owner.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers={
                **_headers(owner),
                "If-Match": '"1"',
                "Idempotency-Key": "daily-judgment-publish-0001",
            },
            json={},
        )
        assert published.status_code == 200, published.text
        today = owner.get("/api/v2/today")
        assert today.status_code == 200
        assert len(today.json()["review_plan"]) == 1
        assert today.json()["review_plan"][0]["instrument_id"] == INSTRUMENT_ID
        assert other.get("/api/v2/today").json()["review_plan"] == []

        account = owner.post(
            "/api/v2/accounts",
            headers={**_headers(owner), "Idempotency-Key": "daily-account-create-0001"},
            json={
                "name": "日常闭环账户",
                "opening_cash": "500000",
                "commission_rate": "0.0003",
                "minimum_commission": "5",
            },
        )
        assert account.status_code == 201, account.text
        trade = owner.post(
            f"/api/v2/accounts/{account.json()['id']}/trades",
            headers={**_headers(owner), "Idempotency-Key": "daily-trade-create-0001"},
            json={
                "instrument_id": INSTRUMENT_ID,
                "side": "BUY",
                "source": "MANUAL",
                "executed_at": "2026-01-05T10:00:00+08:00",
                "price": "100.00",
                "quantity": "100",
                "fee_mode": "AUTO",
                "other_fee": "0",
            },
        )
        assert trade.status_code == 201, trade.text

        war_room = owner.get("/api/v2/war-room")
        assert war_room.status_code == 200
        assert war_room.json()["performance"]["benchmark"] == {
            "code": "000905.SH",
            "name": "中证500",
        }
        assert war_room.json()["performance"]["metrics"]["available_cash"] is not None
        assert {item["role"] for item in war_room.json()["portfolio_structure"]} == {
            "FORWARD",
            "MIDFIELD",
            "DEFENSE",
            "UNCLASSIFIED",
            "CASH",
        }

        review_day = owner.get("/api/v2/review-day")
        assert review_day.status_code == 200, review_day.text
        checks = review_day.json()["execution_checks"]
        assert [item["horizon"] for item in checks] == [30, 60, 90]
        thirty = checks[0]
        with SessionLocal() as db:
            expected_target = db.scalar(
                select(TradingCalendarDay.calendar_date)
                .where(
                    TradingCalendarDay.exchange == Exchange.SSE,
                    TradingCalendarDay.is_open.is_(True),
                    TradingCalendarDay.calendar_date
                    > date.fromisoformat(trade.json()["trade_date"]),
                )
                .order_by(TradingCalendarDay.calendar_date)
                .offset(29)
                .limit(1)
            )
        assert expected_target is not None
        assert thirty["target_date"] == expected_target.isoformat()
        assert thirty["due"] is True
        assert other.get("/api/v2/review-day").json()["execution_checks"] == []

        saved = owner.put(
            f"/api/v2/review-day/executions/{trade.json()['id']}/30",
            headers={
                **_headers(owner),
                "Idempotency-Key": "daily-execution-review-0001",
            },
            json={
                "conclusion": "30个交易日后结果已核对。",
                "discipline_note": "该成交没有投前确认，证据链不完整。",
                "next_improvement": "下一次必须从四档计划触发进入确认。",
                "version": 0,
            },
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["status"] == "COMPLETED"
        retried = owner.put(
            f"/api/v2/review-day/executions/{trade.json()['id']}/30",
            headers={
                **_headers(owner),
                "Idempotency-Key": "daily-execution-review-0001",
            },
            json={"conclusion": "不应覆盖", "version": 0},
        )
        assert retried.status_code == 200
        assert retried.json()["id"] == saved.json()["id"]
        denied = other.put(
            f"/api/v2/review-day/executions/{trade.json()['id']}/30",
            headers={
                **_headers(other),
                "Idempotency-Key": "daily-execution-review-other",
            },
            json={"conclusion": "越权尝试", "version": 0},
        )
        assert denied.status_code == 404
        refreshed = owner.get("/api/v2/review-day").json()
        assert refreshed["overview"]["due_execution_checks"] == 2
        assert refreshed["overview"]["completed_execution_checks"] == 1
    finally:
        with SessionLocal.begin() as db:
            user_ids = list(db.scalars(select(User.id).where(User.email.in_(emails))).all())
            if user_ids:
                for user_id in user_ids:
                    db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
                    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user_id))
                    db.execute(
                        delete(EmailVerificationToken).where(
                            EmailVerificationToken.user_id == user_id
                        )
                    )
                    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
                    db.execute(delete(User).where(User.id == user_id))
