import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.models import AuditLog, EmailVerificationToken, User, UserSession
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)


def register_and_login(client: TestClient, email: str) -> None:
    password = "correct-horse-battery-staple"
    register = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert register.status_code == 201
    token = register.json()["verification_token"]
    assert token
    verified = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200


def test_registration_login_and_session_ownership() -> None:
    first = TestClient(app)
    second = TestClient(app)
    emails = [f"first-{uuid4()}@example.com", f"second-{uuid4()}@example.com"]
    try:
        register_and_login(first, emails[0])
        register_and_login(second, emails[1])

        me = first.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == emails[0]

        sessions = first.get("/api/v1/auth/sessions")
        assert sessions.status_code == 200
        target_session = sessions.json()[0]["id"]

        csrf = second.cookies.get("csrf_token")
        cross_user = second.delete(
            f"/api/v1/auth/sessions/{target_session}",
            headers={"X-CSRF-Token": csrf or ""},
        )
        assert cross_user.status_code == 404

        own_csrf = first.cookies.get("csrf_token")
        logout = first.post("/api/v1/auth/logout", headers={"X-CSRF-Token": own_csrf or ""})
        assert logout.status_code == 200
        assert first.get("/api/v1/auth/me").status_code == 401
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

