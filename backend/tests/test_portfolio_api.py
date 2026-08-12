import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db.models import AuditLog, InvestmentCycle, User
from app.db.session import SessionLocal
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="set RUN_DB_TESTS=1 with a migrated PostgreSQL test database",
)

PASSWORD = "correct-horse-battery-staple"
INSTRUMENT_ID = "20000000-0000-0000-0000-000000000002"


def _login(client: TestClient, email: str) -> None:
    registered = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    assert registered.status_code == 201
    assert (
        client.post(
            "/api/v2/auth/verify-email",
            json={"token": registered.json()["verification_token"]},
        ).status_code
        == 200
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


def _trade(side: str, when: str, quantity: str = "100") -> dict[str, object]:
    return {
        "instrument_id": INSTRUMENT_ID,
        "side": side,
        "source": "MANUAL",
        "executed_at": when,
        "price": "10.00" if side == "BUY" else "11.00",
        "quantity": quantity,
        "fee_mode": "AUTO",
        "other_fee": "0",
    }


def _cleanup(emails: list[str]) -> None:
    with SessionLocal.begin() as db:
        users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
        for user in users:
            db.execute(select(func.set_config("app.current_user_id", str(user.id), True)))
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))


def test_account_trade_t_plus_one_reversal_and_isolation() -> None:
    first, second = TestClient(app), TestClient(app)
    emails = [f"portfolio-a-{uuid4()}@example.com", f"portfolio-b-{uuid4()}@example.com"]
    try:
        _login(first, emails[0])
        _login(second, emails[1])
        created = first.post(
            "/api/v2/accounts",
            headers=_headers(first, "account-create-0001"),
            json={
                "name": "长期账户",
                "opening_cash": "100000",
                "commission_rate": "0.0003",
                "minimum_commission": "5",
            },
        )
        assert created.status_code == 201
        account_id = created.json()["id"]
        assert second.get("/api/v2/accounts").json() == []

        bought = first.post(
            f"/api/v2/accounts/{account_id}/trades",
            headers=_headers(first, "trade-buy-0001"),
            json=_trade("BUY", "2026-08-06T10:00:00+08:00", "200"),
        )
        assert bought.status_code == 201
        assert bought.json()["confirmation_id"] is None
        assert bought.json()["commission"] == "5.00"
        assert bought.json()["transfer_fee"] == "0.02"

        same_day = first.post(
            f"/api/v2/accounts/{account_id}/trades",
            headers=_headers(first, "trade-sell-same-day"),
            json=_trade("SELL", "2026-08-06T14:00:00+08:00"),
        )
        assert same_day.status_code == 422
        assert same_day.json()["detail"]["code"] == "T_PLUS_ONE_VIOLATION"

        sold = first.post(
            f"/api/v2/accounts/{account_id}/trades",
            headers=_headers(first, "trade-sell-next-day"),
            json=_trade("SELL", "2026-08-07T10:00:00+08:00"),
        )
        assert sold.status_code == 201
        assert sold.json()["stamp_duty"] == "0.55"
        account = first.get("/api/v2/accounts").json()[0]
        assert account["positions"][0]["quantity"] == "100.000000"

        denied = second.post(
            f"/api/v2/accounts/{account_id}/trades",
            headers=_headers(second, "cross-user-trade"),
            json=_trade("BUY", "2026-08-07T10:00:00+08:00"),
        )
        assert denied.status_code == 404

        reversed_trade = first.post(
            f"/api/v2/trades/{sold.json()['id']}/reversal",
            headers=_headers(first, "trade-reversal-0001"),
            json={"reason": "录入错误，验收冲正"},
        )
        assert reversed_trade.status_code == 200
        assert reversed_trade.json()["reversed"] is True
        restored = first.get("/api/v2/accounts").json()[0]
        assert restored["positions"][0]["quantity"] == "200.000000"

        dividend = first.post(
            f"/api/v2/accounts/{account_id}/company-actions",
            headers=_headers(first, "cash-dividend-0001"),
            json={
                "instrument_id": INSTRUMENT_ID,
                "action_type": "CASH_DIVIDEND",
                "effective_at": "2026-08-07T13:00:00+08:00",
                "cash_amount": "100",
                "share_quantity": "0",
            },
        )
        assert dividend.status_code == 201
        after_dividend = first.get("/api/v2/accounts").json()[0]
        assert after_dividend["positions"][0]["dividend_income"] == "100.000000"
        assert after_dividend["cash_balance"] == "98094.980000"

        facts = first.get("/api/v2/account-facts")
        assert facts.status_code == 200
        payload = facts.json()
        account_fact = next(item for item in payload["accounts"] if item["id"] == account_id)
        assert account_fact["summary"]["cash"] == "98094.980000"
        assert account_fact["summary"]["cumulative_fees"] == "5.020000"
        assert account_fact["summary"]["cumulative_taxes"] == "0.000000"
        assert account_fact["summary"]["net_dividends"] == "100.000000"
        assert len(payload["trades"]) == 2
        assert any(item["reversed"] for item in payload["trades"])
        assert any(item["entry_type"] == "DIVIDEND" for item in payload["ledger_entries"])

        dossiers = first.get("/api/v2/dossiers")
        assert dossiers.status_code == 200
        library = dossiers.json()
        assert library["held_count"] == 1
        assert library["other_count"] == 0
        assert len(library["items"]) == 1
        dossier = library["items"][0]
        assert dossier["instrument"]["id"] == INSTRUMENT_ID
        assert dossier["is_held"] is True
        assert dossier["quantity"] == "200.000000"
        assert dossier["market_value"] is None
        assert dossier["holding_return"] is None
        assert {"POSITION", "TRADE", "COMPANY_ACTION"}.issubset(dossier["record_types"])
        assert first.get("/api/v2/dossiers?scope=other").json()["items"] == []
        assert second.get("/api/v2/dossiers").json()["items"] == []
    finally:
        _cleanup(emails)


def test_trade_result_evidence_and_rebuy_cycle() -> None:
    client = TestClient(app)
    email = f"review-cycle-{uuid4()}@example.com"
    try:
        _login(client, email)
        account = client.post(
            "/api/v2/accounts",
            headers=_headers(client, "review-account-0001"),
            json={
                "name": "周期账户",
                "opening_cash": "100000",
                "commission_rate": "0.0003",
                "minimum_commission": "5",
            },
        ).json()
        bought = client.post(
            f"/api/v2/accounts/{account['id']}/trades",
            headers=_headers(client, "cycle-buy-0001"),
            json=_trade("BUY", "2026-08-03T10:00:00+08:00"),
        )
        assert bought.status_code == 201
        sold = client.post(
            f"/api/v2/accounts/{account['id']}/trades",
            headers=_headers(client, "cycle-sell-0001"),
            json=_trade("SELL", "2026-08-04T10:00:00+08:00"),
        )
        assert sold.status_code == 201

        assert client.get("/api/v2/investments").status_code == 404
        results = client.get("/api/v2/trade-results")
        assert results.status_code == 200
        assert results.json()["benchmark"] == {"code": "000905.SH", "name": "中证500"}
        assert [item["side"] for item in results.json()["items"]] == ["SELL", "BUY"]
        sell_result = results.json()["items"][0]
        assert sell_result["horizons"]["5"]["status"] in {"PENDING", "MISSING"}
        evidence = client.get(f"/api/v2/trade-results/{sell_result['trade_id']}/evidence")
        assert evidence.status_code == 200
        assert evidence.json()["result"]["trade_id"] == sell_result["trade_id"]

        tagged = client.put(
            f"/api/v2/trade-results/{sell_result['trade_id']}/tags",
            headers={**_headers(client, "trade-tags-0001"), "If-Match": '"0"'},
            json={"tags": ["计划内", "分批执行", "计划内"]},
        )
        assert tagged.status_code == 200
        assert tagged.json()["tags"] == ["计划内", "分批执行"]
        retry = client.put(
            f"/api/v2/trade-results/{sell_result['trade_id']}/tags",
            headers={**_headers(client, "trade-tags-0001"), "If-Match": '"0"'},
            json={"tags": ["不会覆盖"]},
        )
        assert retry.status_code == 200
        assert retry.json()["tags"] == ["计划内", "分批执行"]

        with SessionLocal() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
            assert user_id is not None
            db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
            first_cycle = db.scalar(
                select(InvestmentCycle).where(
                    InvestmentCycle.user_id == user_id,
                    InvestmentCycle.cycle_no == 1,
                )
            )
            assert first_cycle is not None
            assert first_cycle.status.value == "CLOSED"

        timeline = client.get(
            "/api/v2/timeline",
            params={"cycle_id": str(first_cycle.id)},
        )
        assert timeline.status_code == 200
        source_types = {item["source_type"] for item in timeline.json()["items"]}
        assert {"CYCLE_OPEN", "CYCLE_CLOSE", "TRADE"} <= source_types
        assert "REVIEW_VERSION" not in source_types

        rebought = client.post(
            f"/api/v2/accounts/{account['id']}/trades",
            headers=_headers(client, "cycle-buy-0002"),
            json=_trade("BUY", "2026-08-05T10:00:00+08:00"),
        )
        assert rebought.status_code == 201
        with SessionLocal() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
            assert user_id is not None
            db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
            cycles = list(
                db.scalars(
                    select(InvestmentCycle)
                    .where(InvestmentCycle.user_id == user_id)
                    .order_by(InvestmentCycle.cycle_no.desc())
                )
            )
            assert [(item.cycle_no, item.status.value) for item in cycles] == [
                (2, "OPEN"),
                (1, "CLOSED"),
            ]
    finally:
        _cleanup([email])
