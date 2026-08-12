import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.object_storage import get_object_storage
from app.db.models import AuditLog, User
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)

PASSWORD = "correct-horse-battery-staple"
CSV_CONTENT = (
    "证券代码,买卖方向,成交时间,成交价格,成交数量,佣金,过户费,印花税,成交编号\n"
    "000001.SZ,买入,2026-08-03 10:00:00,10.00,100,5,0.01,0,T001\n"
    "000001.SZ,卖出,2026-08-04 10:00:00,11.00,100,5,0.01,0.55,T002\n"
).encode()


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_private(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]


def _login(client: TestClient, email: str) -> None:
    registered = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    client.post(
        "/api/v2/auth/verify-email",
        json={"token": registered.json()["verification_token"]},
    )
    assert (
        client.post(
            "/api/v2/auth/login",
            json={"email": email, "password": PASSWORD},
        ).status_code
        == 200
    )


def _headers(client: TestClient, key: str) -> dict[str, str]:
    return {
        "X-CSRF-Token": client.cookies.get("csrf_token") or "",
        "Idempotency-Key": key,
    }


def _cleanup(emails: list[str]) -> None:
    with SessionLocal.begin() as db:
        users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
        for user in users:
            db.execute(select(func.set_config("app.current_user_id", str(user.id), True)))
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))


def test_csv_preview_confirm_notification_and_cross_file_dedupe() -> None:
    first, second = TestClient(app), TestClient(app)
    storage = MemoryStorage()
    app.dependency_overrides[get_object_storage] = lambda: storage
    emails = [f"import-a-{uuid4()}@example.com", f"import-b-{uuid4()}@example.com"]
    try:
        _login(first, emails[0])
        _login(second, emails[1])
        account = first.post(
            "/api/v2/accounts",
            headers=_headers(first, "import-account-0001"),
            json={
                "name": "CSV账户",
                "opening_cash": "100000",
                "commission_rate": "0.0003",
                "minimum_commission": "5",
            },
        ).json()
        uploaded = first.post(
            "/api/v2/imports",
            headers=_headers(first, "upload-csv-0001"),
            data={"account_id": account["id"]},
            files={"file": ("trades.csv", CSV_CONTENT, "text/csv")},
        )
        assert uploaded.status_code == 201
        preview = uploaded.json()
        assert preview["status"] == "PREVIEWED"
        assert preview["valid_rows"] == 2
        assert preview["error_rows"] == 0
        assert len(preview["rows"]) == 2
        assert second.get("/api/v2/imports").json() == []

        confirmed = first.post(
            f"/api/v2/imports/{preview['id']}/confirm",
            headers=_headers(first, "confirm-csv-0001"),
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "COMPLETED"
        assert confirmed.json()["imported_rows"] == 2
        assert first.get("/api/v2/accounts").json()[0]["positions"] == []

        notifications = first.get("/api/v2/notifications")
        assert notifications.status_code == 200
        assert notifications.json()[0]["kind"] == "IMPORT_COMPLETED"
        summary = first.get("/api/v2/notifications/summary")
        assert summary.json()["unread_count"] == 1
        read = first.post(
            f"/api/v2/notifications/{notifications.json()[0]['id']}/read",
            headers=_headers(first, "read-notification"),
        )
        assert read.status_code == 200
        assert read.json()["status"] == "READ"

        duplicate = first.post(
            "/api/v2/imports",
            headers=_headers(first, "upload-csv-0002"),
            data={"account_id": account["id"]},
            files={"file": ("same-trades.csv", CSV_CONTENT, "text/csv")},
        )
        assert duplicate.status_code == 201
        assert duplicate.json()["valid_rows"] == 0
        assert duplicate.json()["duplicate_rows"] == 2
    finally:
        app.dependency_overrides.pop(get_object_storage, None)
        _cleanup(emails)
