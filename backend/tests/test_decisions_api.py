import os
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import DBAPIError

from app.db.models import AuditLog, User
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)

INSTRUMENT_ID = "20000000-0000-0000-0000-000000000001"
PASSWORD = "correct-horse-battery-staple"


def _register_and_login(client: TestClient, email: str) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    verified = client.post(
        "/api/v1/auth/verify-email",
        json={"token": registered.json()["verification_token"]},
    )
    assert verified.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD},
        ).status_code
        == 200
    )


def _headers(
    client: TestClient,
    *,
    version: int | None = None,
    key: str | None = None,
) -> dict[str, str]:
    headers = {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}
    if version is not None:
        headers["If-Match"] = f'"{version}"'
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


def _future(hours: float) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def _plan_payload(
    *,
    trigger_price: str = "100.00",
    valid_until_hours: float = 24,
    change_reason: str | None = None,
) -> dict[str, object]:
    return {
        "action": "BUY",
        "trigger_kind": "PRICE_AT_OR_BELOW",
        "trigger_price": trigger_price,
        "planned_quantity": "100",
        "rationale": "估值进入事先定义的观察区间",
        "preconditions": "核心经营判断没有发生不利变化",
        "risk_controls": "单笔投入不超过账户可承受范围",
        "valid_from": _future(-1),
        "valid_until": _future(valid_until_hours),
        "change_reason": change_reason,
    }


def _cleanup(emails: list[str]) -> None:
    with SessionLocal.begin() as db:
        users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
        for user in users:
            db.execute(select(func.set_config("app.current_user_id", str(user.id), True)))
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))


def _assert_formal_rows_are_immutable(
    email: str,
    judgment_version_id: str,
    plan_version_id: str,
) -> None:
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == email))
        assert user_id is not None
        db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
        with pytest.raises(DBAPIError, match="judgment versions are immutable"):
            db.execute(
                text("UPDATE judgment_versions SET thesis='tampered' WHERE id=:id"),
                {"id": judgment_version_id},
            )
        db.rollback()
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == email))
        assert user_id is not None
        db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
        with pytest.raises(DBAPIError, match="plan version content is immutable"):
            db.execute(
                text("UPDATE action_plan_versions SET rationale='tampered' WHERE id=:id"),
                {"id": plan_version_id},
            )
        db.rollback()


def test_judgment_versions_plan_chain_trigger_and_confirmation() -> None:
    first = TestClient(app)
    second = TestClient(app)
    emails = [f"decision-a-{uuid4()}@example.com", f"decision-b-{uuid4()}@example.com"]
    try:
        _register_and_login(first, emails[0])
        _register_and_login(second, emails[1])

        draft = {
            "thesis": "竞争优势仍然成立，但买入必须等待安全边际。",
            "evidence_for": "品牌、渠道和现金流保持稳定。",
            "evidence_against": "需求波动与估值偏高。",
            "invalidation_conditions": "核心产品量价同时持续恶化。",
            "confidence": 4,
            "next_review_at": _future(12),
        }
        saved = first.put(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/draft",
            headers=_headers(first, version=0),
            json=draft,
        )
        assert saved.status_code == 200
        assert saved.json()["draft_version"] == 1

        published = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-first-0001"),
            json={},
        )
        assert published.status_code == 200
        assert published.json()["published_version_count"] == 1
        first_version = published.json()["versions"][0]

        retry = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-first-0001"),
            json={},
        )
        assert retry.status_code == 200
        assert len(retry.json()["versions"]) == 1

        unchanged = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-no-change"),
            json={},
        )
        assert unchanged.status_code == 409
        assert unchanged.json()["detail"]["code"] == "NO_DRAFT_CHANGES"

        revised_draft = {**draft, "confidence": 3, "evidence_against": "需求恢复慢于预期。"}
        revised = first.put(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/draft",
            headers=_headers(first, version=1),
            json=revised_draft,
        )
        assert revised.status_code == 200
        assert revised.json()["draft_version"] == 2

        no_reason = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=2, key="publish-second-bad"),
            json={},
        )
        assert no_reason.status_code == 422
        assert no_reason.json()["detail"]["code"] == "CHANGE_REASON_REQUIRED"

        second_publish = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=2, key="publish-second-good"),
            json={"change_reason": "下调信心等级并补充需求风险"},
        )
        assert second_publish.status_code == 200
        assert len(second_publish.json()["versions"]) == 2
        assert second_publish.json()["versions"][0] == first_version
        assert second_publish.json()["versions"][1]["confidence"] == 3

        assert (
            second.get(f"/api/v1/stocks/{INSTRUMENT_ID}/judgment").json() is None
        )

        created = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/plans",
            headers=_headers(first, key="create-plan-0001"),
            json=_plan_payload(),
        )
        assert created.status_code == 201
        plan_id = created.json()["id"]
        assert created.json()["current_version"] == 1

        create_retry = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/plans",
            headers=_headers(first, key="create-plan-0001"),
            json=_plan_payload(),
        )
        assert create_retry.status_code == 201
        assert create_retry.json()["id"] == plan_id

        changed = first.put(
            f"/api/v1/plans/{plan_id}",
            headers=_headers(first, version=1, key="revise-plan-0001"),
            json=_plan_payload(
                trigger_price="90.00",
                change_reason="估值要求提高，降低触发价格",
            ),
        )
        assert changed.status_code == 200
        assert changed.json()["current_version"] == 2
        assert changed.json()["versions"][0]["version_no"] == 2
        assert changed.json()["versions"][1]["status"] == "SUPERSEDED"
        _assert_formal_rows_are_immutable(
            emails[0],
            first_version["id"],
            changed.json()["versions"][0]["id"],
        )

        not_met = first.post(
            f"/api/v1/plans/{plan_id}/trigger",
            headers=_headers(first, key="trigger-not-met"),
            json={"observed_price": "95.00"},
        )
        assert not_met.status_code == 409
        assert not_met.json()["detail"]["code"] == "TRIGGER_CONDITION_NOT_MET"

        triggered = first.post(
            f"/api/v1/plans/{plan_id}/trigger",
            headers=_headers(first, key="trigger-plan-0001"),
            json={"observed_price": "89.00"},
        )
        assert triggered.status_code == 201
        trigger_id = triggered.json()["id"]

        trigger_retry = first.post(
            f"/api/v1/plans/{plan_id}/trigger",
            headers=_headers(first, key="trigger-plan-0001"),
            json={"observed_price": "89.00"},
        )
        assert trigger_retry.status_code == 201
        assert trigger_retry.json()["id"] == trigger_id

        duplicate_trigger = first.post(
            f"/api/v1/plans/{plan_id}/trigger",
            headers=_headers(first, key="trigger-plan-other"),
            json={"observed_price": "88.00"},
        )
        assert duplicate_trigger.status_code == 409
        assert duplicate_trigger.json()["detail"]["code"] == "PLAN_ALREADY_TRIGGERED"

        assert len(first.get("/api/v1/today").json()["open_triggers"]) == 1
        assert second.get("/api/v1/today").json() == {
            "review_tasks": [],
            "open_triggers": [],
            "expiring_plans": [],
            "pending_investment_reviews": [],
        }

        incomplete = first.post(
            f"/api/v1/plan-triggers/{trigger_id}/confirm",
            headers=_headers(first, key="confirm-incomplete"),
            json={
                "decision": "PROCEED",
                "checklist": {"plan_still_valid": True},
            },
        )
        assert incomplete.status_code == 422
        assert incomplete.json()["detail"]["code"] == "CHECKLIST_INCOMPLETE"

        confirmation_payload = {
            "decision": "PROCEED",
            "checklist": {
                "plan_still_valid": True,
                "no_material_change": True,
                "risk_within_limit": True,
                "understands_not_trade": True,
            },
            "note": "确认只是行动许可，不代表已经成交。",
        }
        confirmed = first.post(
            f"/api/v1/plan-triggers/{trigger_id}/confirm",
            headers=_headers(first, key="confirm-plan-0001"),
            json=confirmation_payload,
        )
        assert confirmed.status_code == 201
        confirmation_id = confirmed.json()["id"]

        confirm_retry = first.post(
            f"/api/v1/plan-triggers/{trigger_id}/confirm",
            headers=_headers(first, key="confirm-plan-0001"),
            json=confirmation_payload,
        )
        assert confirm_retry.status_code == 201
        assert confirm_retry.json()["id"] == confirmation_id
        assert first.get("/api/v1/today").json()["open_triggers"] == []

        other_user_trigger = second.post(
            f"/api/v1/plans/{plan_id}/trigger",
            headers=_headers(second, key="cross-user-trigger"),
            json={"observed_price": "80.00"},
        )
        assert other_user_trigger.status_code == 404

        tasks = first.get("/api/v1/today").json()["review_tasks"]
        assert len(tasks) == 1
        completed = first.post(
            f"/api/v1/review-tasks/{tasks[0]['id']}/complete",
            headers=_headers(first),
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "COMPLETED"
        assert first.get("/api/v1/today").json()["review_tasks"] == []

        expiring = first.post(
            f"/api/v1/stocks/{INSTRUMENT_ID}/plans",
            headers=_headers(first, key="create-expiring-plan"),
            json=_plan_payload(valid_until_hours=0.0002),
        )
        assert expiring.status_code == 201
        time.sleep(0.8)
        expired_trigger = first.post(
            f"/api/v1/plans/{expiring.json()['id']}/trigger",
            headers=_headers(first, key="trigger-expired-plan"),
            json={"observed_price": "80.00"},
        )
        assert expired_trigger.status_code == 409
        assert expired_trigger.json()["detail"]["code"] == "PLAN_EXPIRED"
    finally:
        _cleanup(emails)
