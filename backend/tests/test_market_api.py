import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db.models import (
    AuditLog,
    EmailVerificationToken,
    User,
    UserSession,
    WatchlistItem,
)
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)


def _register_and_login(client: TestClient, email: str) -> None:
    password = "correct-horse-battery-staple"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201
    verified = client.post(
        "/api/v1/auth/verify-email",
        json={"token": registered.json()["verification_token"]},
    )
    assert verified.status_code == 200
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def _cleanup(emails: list[str]) -> None:
    with SessionLocal.begin() as db:
        users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
        user_ids = [user.id for user in users]
        for user_id in user_ids:
            db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
            db.execute(delete(WatchlistItem).where(WatchlistItem.user_id == user_id))
        if user_ids:
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
            db.execute(
                delete(EmailVerificationToken).where(
                    EmailVerificationToken.user_id.in_(user_ids)
                )
            )
            db.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
            db.execute(delete(User).where(User.id.in_(user_ids)))


def test_search_watchlist_versioning_and_cross_user_isolation() -> None:
    first = TestClient(app)
    second = TestClient(app)
    emails = [f"market-a-{uuid4()}@example.com", f"market-b-{uuid4()}@example.com"]
    try:
        _register_and_login(first, emails[0])
        _register_and_login(second, emails[1])

        search = first.get("/api/v1/stocks/search", params={"q": "600519"})
        assert search.status_code == 200
        assert search.json()[0]["canonical_code"] == "600519.SH"
        instrument_id = UUID(search.json()[0]["id"])

        created = first.post(
            "/api/v1/watchlist",
            headers=_csrf(first),
            json={"instrument_id": str(instrument_id), "tags": ["消费", "长期"]},
        )
        assert created.status_code == 201
        item = created.json()
        assert item["version"] == 1
        assert item["instrument"]["name"] == "贵州茅台"

        duplicate = first.post(
            "/api/v1/watchlist",
            headers=_csrf(first),
            json={"instrument_id": str(instrument_id)},
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["detail"]["code"] == "WATCHLIST_EXISTS"

        own_list = first.get("/api/v1/watchlist")
        other_list = second.get("/api/v1/watchlist")
        assert len(own_list.json()) == 1
        assert other_list.json() == []

        cross_user = second.patch(
            f"/api/v1/watchlist/{item['id']}",
            headers={**_csrf(second), "If-Match": '"1"'},
            json={"status": "READY"},
        )
        assert cross_user.status_code == 404

        stale = first.patch(
            f"/api/v1/watchlist/{item['id']}",
            headers={**_csrf(first), "If-Match": '"9"'},
            json={"status": "READY"},
        )
        assert stale.status_code == 409
        assert stale.json()["detail"]["code"] == "VERSION_CONFLICT"

        updated = first.patch(
            f"/api/v1/watchlist/{item['id']}",
            headers={**_csrf(first), "If-Match": '"1"'},
            json={"status": "RESEARCHING"},
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "RESEARCHING"
        assert updated.json()["version"] == 2

        detail = first.get(f"/api/v1/stocks/{instrument_id}")
        assert detail.status_code == 200
        assert detail.json()["watchlist"]["version"] == 2

        removed = first.delete(
            f"/api/v1/watchlist/{item['id']}",
            headers={**_csrf(first), "If-Match": '"2"'},
        )
        assert removed.status_code == 204
        assert first.get("/api/v1/watchlist").json() == []
    finally:
        _cleanup(emails)
