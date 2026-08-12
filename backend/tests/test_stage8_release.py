import json
import os
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.object_storage import get_object_storage
from app.db.models import AuditLog, Trade, TradeSide, TradeSource, User
from app.db.session import SessionLocal
from app.main import app
from app.modules.brokers import providers
from app.modules.brokers import router as broker_router
from app.modules.brokers.providers import (
    BrokerTradeRecord,
    GenericReadOnlyBrokerAdapter,
)


class FakeStorage:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    def delete(self, key: str) -> None:
        self.deleted.append(key)


class FakeResponse:
    def __init__(self, payload: object) -> None:
        self.payload = payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


def test_read_only_adapter_has_no_trading_capability(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "validate_public_https_url", lambda value: value)
    seen_methods: list[str] = []

    class FakeOpener:
        def open(self, request: object, timeout: int) -> FakeResponse:
            seen_methods.append(request.method)
            url = request.full_url
            if url.endswith("/v1/ping"):
                return FakeResponse({"read_only": True})
            if url.endswith("/v1/accounts"):
                return FakeResponse(
                    {"accounts": [{"id": "account-1", "name": "人民币账户", "currency": "CNY"}]}
                )
            return FakeResponse(
                {
                    "executions": [
                        {
                            "external_ref": "broker-1",
                            "canonical_code": "600000.SH",
                            "side": "BUY",
                            "executed_at": "2026-08-06T10:00:00+08:00",
                            "price": "10.00",
                            "quantity": "100",
                        }
                    ]
                }
            )

    monkeypatch.setattr(providers, "build_opener", lambda handler: FakeOpener())
    adapter = GenericReadOnlyBrokerAdapter("https://broker.example/", "read-only-token")
    adapter.test_connection()
    records = adapter.fetch_trades()
    assert records[0].external_ref == "broker-1"
    assert seen_methods == ["GET", "GET", "GET"]
    for forbidden in ("place_order", "cancel_order", "transfer_cash"):
        assert not hasattr(adapter, forbidden)


def test_private_broker_urls_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        providers.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("127.0.0.1", 443))],
    )
    with pytest.raises(ValueError, match="私有网络"):
        providers.validate_public_https_url("https://broker.example")
    with pytest.raises(ValueError, match="HTTPS"):
        providers.validate_public_https_url("http://broker.example")


pytestmark_db = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)


@pytestmark_db
def test_export_redacts_secrets_and_account_deletion() -> None:
    client = TestClient(app)
    fake_storage = FakeStorage()
    app.dependency_overrides[get_object_storage] = lambda: fake_storage
    email = f"stage8-{uuid4()}@example.com"
    password = "correct-horse-battery-staple"
    user_id = ""
    audit_ids: list[object] = []
    try:
        registered = client.post(
            "/api/v2/auth/register",
            json={"email": email, "password": password},
        )
        token = registered.json()["verification_token"]
        with SessionLocal() as db:
            user_id = str(db.scalar(select(User.id).where(User.email == email)))
        client.post("/api/v2/auth/verify-email", json={"token": token})
        assert (
            client.post(
                "/api/v2/auth/login",
                json={"email": email, "password": password},
            ).status_code
            == 200
        )

        exported = client.get("/api/v2/auth/export")
        assert exported.status_code == 200
        assert exported.headers["content-disposition"].endswith('.json"')
        assert email in exported.text
        assert password not in exported.text
        assert "refresh_token_hash" not in exported.text

        csrf = client.cookies.get("csrf_token") or ""
        wrong = client.request(
            "DELETE",
            "/api/v2/auth/me",
            headers={"X-CSRF-Token": csrf},
            json={"password": password, "confirmation": "删除"},
        )
        assert wrong.status_code == 422
        with SessionLocal() as db:
            audit_ids = list(
                db.scalars(select(AuditLog.id).where(AuditLog.actor_user_id == UUID(user_id))).all()
            )
        deleted = client.request(
            "DELETE",
            "/api/v2/auth/me",
            headers={"X-CSRF-Token": csrf},
            json={"password": password, "confirmation": "永久删除我的账户"},
        )
        assert deleted.status_code == 200
        assert client.get("/api/v2/auth/me").status_code == 401
        with SessionLocal() as db:
            assert db.scalar(select(User).where(User.email == email)) is None
    finally:
        app.dependency_overrides.pop(get_object_storage, None)
        with SessionLocal.begin() as db:
            if audit_ids:
                db.execute(delete(AuditLog).where(AuditLog.id.in_(audit_ids)))
            if user_id:
                db.execute(delete(AuditLog).where(AuditLog.object_id == user_id))
            user = db.scalar(select(User).where(User.email == email))
            if user:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)


@pytestmark_db
def test_broker_connection_is_cross_user_isolated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        broker_router,
        "validate_public_https_url",
        lambda value: value.rstrip("/") + "/",
    )

    class FakeAdapter:
        def test_connection(self) -> None:
            return None

        def fetch_trades(self) -> list[BrokerTradeRecord]:
            return [
                BrokerTradeRecord(
                    external_ref="readonly-transaction-1",
                    canonical_code="600519.SH",
                    side=TradeSide.BUY,
                    executed_at=datetime.fromisoformat("2026-08-06T10:00:00+08:00"),
                    price=Decimal("10"),
                    quantity=Decimal("100"),
                    commission=Decimal("5"),
                    transfer_fee=Decimal("0.01"),
                    stamp_duty=Decimal("0"),
                    other_fee=Decimal("0"),
                )
            ]

    monkeypatch.setattr(broker_router, "_adapter", lambda item: FakeAdapter())
    clients = [TestClient(app), TestClient(app)]
    emails = [f"broker-owner-{uuid4()}@example.com", f"broker-other-{uuid4()}@example.com"]
    password = "correct-horse-battery-staple"
    try:
        for client, email in zip(clients, emails, strict=True):
            registered = client.post(
                "/api/v2/auth/register",
                json={"email": email, "password": password},
            )
            client.post(
                "/api/v2/auth/verify-email",
                json={"token": registered.json()["verification_token"]},
            )
            client.post(
                "/api/v2/auth/login",
                json={"email": email, "password": password},
            )
        csrf = clients[0].cookies.get("csrf_token") or ""
        account = clients[0].post(
            "/api/v2/accounts",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())},
            json={
                "name": "券商事实账户",
                "opening_cash": "10000",
                "commission_rate": "0.0003",
                "minimum_commission": "5",
            },
        )
        assert account.status_code == 201
        connection = clients[0].post(
            "/api/v2/broker-connections",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())},
            json={
                "account_id": account.json()["id"],
                "display_name": "只读连接",
                "base_url": "https://broker.example/",
                "access_token": "readonly-token",
            },
        )
        assert connection.status_code == 201
        assert "encrypted_credentials" not in connection.text
        tested = clients[0].post(
            f"/api/v2/broker-connections/{connection.json()['id']}/test",
            headers={"X-CSRF-Token": csrf},
        )
        assert tested.status_code == 200
        first_sync = clients[0].post(
            f"/api/v2/broker-connections/{connection.json()['id']}/sync",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())},
        )
        second_sync = clients[0].post(
            f"/api/v2/broker-connections/{connection.json()['id']}/sync",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())},
        )
        assert first_sync.json()["imported_count"] == 1
        assert second_sync.json()["imported_count"] == 0
        assert second_sync.json()["duplicate_count"] == 1
        with SessionLocal() as db:
            assert db.scalar(
                select(Trade).where(
                    Trade.external_ref == "readonly-transaction-1",
                    Trade.source == TradeSource.BROKER,
                )
            )
        assert clients[1].get("/api/v2/broker-connections").json() == []
        other_csrf = clients[1].cookies.get("csrf_token") or ""
        cross_user = clients[1].post(
            f"/api/v2/broker-connections/{connection.json()['id']}/test",
            headers={"X-CSRF-Token": other_csrf},
        )
        assert cross_user.status_code == 404
    finally:
        with SessionLocal.begin() as db:
            users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
            for user in users:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
