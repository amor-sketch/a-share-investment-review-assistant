import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import Settings, get_settings
from app.db.models import (
    Account,
    AuditLog,
    EmailVerificationToken,
    PositionProjection,
    Trade,
    User,
    UserSession,
)
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)


def register_and_login(client: TestClient, email: str) -> None:
    password = "correct-horse-battery-staple"
    register = client.post("/api/v2/auth/register", json={"email": email, "password": password})
    assert register.status_code == 201
    token = register.json()["verification_token"]
    assert token
    verified = client.post("/api/v2/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    login = client.post("/api/v2/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200


def test_public_registration_can_be_disabled() -> None:
    client = TestClient(app)
    app.dependency_overrides[get_settings] = lambda: Settings(
        allow_public_registration=False,
    )
    try:
        response = client.post(
            "/api/v2/auth/register",
            json={"email": "disabled@example.com", "password": "correct-horse-battery-staple"},
        )
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "REGISTRATION_DISABLED"
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_first_run_setup_creates_one_owner_and_signs_in() -> None:
    email = f"owner-{uuid4()}@example.com"
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            pytest.skip("first-run setup requires an empty isolated database")

    client = TestClient(app)
    before = client.get("/api/v2/auth/status")
    assert before.status_code == 200
    assert before.json()["needs_setup"] is True

    created = client.post(
        "/api/v2/auth/setup",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert created.status_code == 201
    assert created.json()["email"] == email
    assert created.json()["is_admin"] is True
    assert client.get("/api/v2/auth/me").status_code == 200

    repeated = TestClient(app).post(
        "/api/v2/auth/setup",
        json={"email": f"second-{uuid4()}@example.com", "password": "another-safe-password"},
    )
    assert repeated.status_code == 409
    assert repeated.json()["detail"]["code"] == "SETUP_COMPLETE"

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.execute(delete(User).where(User.id == user.id))


def test_first_run_can_load_fictional_demo_account() -> None:
    email = f"demo-owner-{uuid4()}@example.com"
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            pytest.skip("first-run setup requires an empty isolated database")

    client = TestClient(app)
    created = client.post(
        "/api/v2/auth/setup",
        json={
            "email": email,
            "password": "correct-horse-battery-staple",
            "load_demo_data": True,
        },
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    with SessionLocal() as db:
        account = db.scalar(
            select(Account).where(Account.user_id == user_id, Account.name == "演示纪律账户")
        )
        assert account is not None
        assert len(db.scalars(select(Trade).where(Trade.user_id == user_id)).all()) == 12
        projections = db.scalars(
            select(PositionProjection).where(PositionProjection.user_id == user_id)
        ).all()
        assert len(projections) == 3
        assert all(item.quantity > 0 for item in projections)

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.execute(delete(User).where(User.id == user.id))


def test_registration_login_and_session_ownership() -> None:
    first = TestClient(app)
    second = TestClient(app)
    emails = [f"first-{uuid4()}@example.com", f"second-{uuid4()}@example.com"]
    try:
        register_and_login(first, emails[0])
        register_and_login(second, emails[1])

        me = first.get("/api/v2/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == emails[0]

        sessions = first.get("/api/v2/auth/sessions")
        assert sessions.status_code == 200
        target_session = sessions.json()[0]["id"]

        csrf = second.cookies.get("csrf_token")
        cross_user = second.delete(
            f"/api/v2/auth/sessions/{target_session}",
            headers={"X-CSRF-Token": csrf or ""},
        )
        assert cross_user.status_code == 404

        own_csrf = first.cookies.get("csrf_token")
        logout = first.post("/api/v2/auth/logout", headers={"X-CSRF-Token": own_csrf or ""})
        assert logout.status_code == 200
        assert first.get("/api/v2/auth/me").status_code == 401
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
