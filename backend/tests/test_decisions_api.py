import os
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
        "/api/v2/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    verified = client.post(
        "/api/v2/auth/verify-email",
        json={"token": registered.json()["verification_token"]},
    )
    assert verified.status_code == 200
    assert (
        client.post(
            "/api/v2/auth/login",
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
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/draft",
            headers=_headers(first, version=0),
            json=draft,
        )
        assert saved.status_code == 200
        assert saved.json()["draft_version"] == 1

        published = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-first-0001"),
            json={},
        )
        assert published.status_code == 200
        assert published.json()["published_version_count"] == 1
        first_version = published.json()["versions"][0]

        retry = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-first-0001"),
            json={},
        )
        assert retry.status_code == 200
        assert len(retry.json()["versions"]) == 1

        unchanged = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=1, key="publish-no-change"),
            json={},
        )
        assert unchanged.status_code == 409
        assert unchanged.json()["detail"]["code"] == "NO_DRAFT_CHANGES"

        revised_draft = {**draft, "confidence": 3, "evidence_against": "需求恢复慢于预期。"}
        revised = first.put(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/draft",
            headers=_headers(first, version=1),
            json=revised_draft,
        )
        assert revised.status_code == 200
        assert revised.json()["draft_version"] == 2

        no_reason = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=2, key="publish-second-bad"),
            json={},
        )
        assert no_reason.status_code == 422
        assert no_reason.json()["detail"]["code"] == "CHANGE_REASON_REQUIRED"

        second_publish = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/judgment/publish",
            headers=_headers(first, version=2, key="publish-second-good"),
            json={"change_reason": "下调信心等级并补充需求风险"},
        )
        assert second_publish.status_code == 200
        assert len(second_publish.json()["versions"]) == 2
        assert second_publish.json()["versions"][0] == first_version
        assert second_publish.json()["versions"][1]["confidence"] == 3

        assert second.get(f"/api/v2/stocks/{INSTRUMENT_ID}/judgment").json() is None

        legacy_write = first.post(
            f"/api/v2/stocks/{INSTRUMENT_ID}/plans",
            headers=_headers(first, key="create-plan-0001"),
            json=_plan_payload(),
        )
        assert legacy_write.status_code == 410
        assert legacy_write.json()["detail"]["code"] == "LEGACY_PLAN_READ_ONLY"
        assert second.get("/api/v2/decision-tasks").json() == {
            "review_tasks": [],
            "open_triggers": [],
            "expiring_plans": [],
        }

        tasks = first.get("/api/v2/decision-tasks").json()["review_tasks"]
        assert len(tasks) == 1
        deprecated_completion = first.post(
            f"/api/v2/review-tasks/{tasks[0]['id']}/complete",
            headers=_headers(first),
        )
        assert deprecated_completion.status_code == 404
        assert len(first.get("/api/v2/decision-tasks").json()["review_tasks"]) == 1
    finally:
        _cleanup(emails)
