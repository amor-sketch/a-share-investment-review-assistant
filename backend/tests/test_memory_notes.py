import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, func, select

from app.db.models import (
    AuditLog,
    EmailVerificationToken,
    InvestmentMemoryNoteKind,
    User,
    UserSession,
)
from app.db.session import SessionLocal
from app.main import app
from app.modules.reviews.router import _memory_title
from app.modules.reviews.schemas import MemoryNoteWrite


def test_memory_title_uses_first_non_empty_line_and_truncates() -> None:
    body = "\n  第一条真实想法" + "很长" * 50 + "\n后续证据"
    title = _memory_title(body)
    assert title.startswith("第一条真实想法")
    assert len(title) == 80


def test_memory_note_normalizes_duplicate_tags() -> None:
    payload = MemoryNoteWrite(
        kind=InvestmentMemoryNoteKind.QUESTION,
        body="为什么利润增长没有带来现金流改善？",
        tags=["现金流", " 现金流 ", "估值", ""],
        occurred_at=datetime(2026, 8, 12, 10, tzinfo=UTC),
    )
    assert payload.tags == ["现金流", "估值"]


def test_memory_note_rejects_blank_body_and_long_tag() -> None:
    with pytest.raises(ValidationError):
        MemoryNoteWrite(
            kind=InvestmentMemoryNoteKind.IDEA,
            body="   ",
            tags=[],
            occurred_at=datetime.now(UTC),
        )


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="requires migrated PostgreSQL")
def test_memory_note_version_archive_timeline_and_isolation() -> None:
    owner, other = TestClient(app), TestClient(app)
    emails = [f"memory-owner-{uuid4()}@example.com", f"memory-other-{uuid4()}@example.com"]
    instrument_id = "20000000-0000-0000-0000-000000000001"

    def login(client: TestClient, email: str) -> None:
        registered = client.post(
            "/api/v2/auth/register",
            json={"email": email, "password": "correct-horse-battery-staple"},
        )
        client.post(
            "/api/v2/auth/verify-email",
            json={"token": registered.json()["verification_token"]},
        )
        assert (
            client.post(
                "/api/v2/auth/login",
                json={"email": email, "password": "correct-horse-battery-staple"},
            ).status_code
            == 200
        )

    def headers(client: TestClient, key: str, version: int | None = None) -> dict[str, str]:
        result = {
            "X-CSRF-Token": client.cookies.get("csrf_token") or "",
            "Idempotency-Key": key,
        }
        if version is not None:
            result["If-Match"] = f'"{version}"'
        return result

    try:
        login(owner, emails[0])
        login(other, emails[1])
        payload = {
            "kind": "IDEA",
            "body": "盈利改善可能来自产品结构变化\n继续核对毛利率",
            "tags": ["盈利", "产品结构", "盈利"],
            "occurred_at": "2026-08-01T09:30:00+08:00",
        }
        created = owner.post(
            f"/api/v2/stocks/{instrument_id}/memory-notes",
            headers=headers(owner, "memory-create-0001"),
            json=payload,
        )
        assert created.status_code == 201
        note = created.json()
        assert note["version"] == 1
        assert note["current"]["title"] == "盈利改善可能来自产品结构变化"
        repeated = owner.post(
            f"/api/v2/stocks/{instrument_id}/memory-notes",
            headers=headers(owner, "memory-create-0001"),
            json=payload,
        )
        assert repeated.status_code == 201
        assert repeated.json()["id"] == note["id"]

        timeline = owner.get(f"/api/v2/timeline?instrument_id={instrument_id}").json()
        memory_item = next(
            item for item in timeline["items"] if item["source_type"] == "MEMORY_NOTE"
        )
        assert memory_item["editable"] is True
        assert memory_item["tags"] == ["盈利", "产品结构"]
        assert other.get(f"/api/v2/timeline?instrument_id={instrument_id}").json()["items"] == []

        changed = owner.put(
            f"/api/v2/memory-notes/{note['id']}",
            headers=headers(owner, "memory-update-0001", 1),
            json={**payload, "kind": "QUESTION", "body": "现金流为什么尚未同步改善？"},
        )
        assert changed.status_code == 200
        assert changed.json()["version"] == 2
        conflict = owner.put(
            f"/api/v2/memory-notes/{note['id']}",
            headers=headers(owner, "memory-update-0002", 1),
            json=payload,
        )
        assert conflict.status_code == 409
        versions = owner.get(f"/api/v2/memory-notes/{note['id']}/versions")
        assert [item["version_no"] for item in versions.json()] == [2, 1]

        archived = owner.post(
            f"/api/v2/memory-notes/{note['id']}/archive",
            headers=headers(owner, "memory-archive-0001", 2),
        )
        assert archived.status_code == 200
        assert archived.json()["status"] == "ARCHIVED"
        visible = owner.get(f"/api/v2/timeline?instrument_id={instrument_id}").json()
        assert not any(item["source_type"] == "MEMORY_NOTE" for item in visible["items"])
        archived_items = owner.get(
            f"/api/v2/timeline?instrument_id={instrument_id}&include_archived=true"
        ).json()
        assert any(item["archived"] for item in archived_items["items"])
        assert other.get(f"/api/v2/memory-notes/{note['id']}/versions").status_code == 404
    finally:
        with SessionLocal.begin() as db:
            users = list(db.scalars(select(User).where(User.email.in_(emails))))
            for user in users:
                db.execute(select(func.set_config("app.current_user_id", str(user.id), True)))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.execute(
                    delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id)
                )
                db.execute(delete(UserSession).where(UserSession.user_id == user.id))
                db.execute(delete(User).where(User.id == user.id))
    with pytest.raises(ValidationError):
        MemoryNoteWrite(
            kind=InvestmentMemoryNoteKind.TO_VERIFY,
            body="等待验证",
            tags=["过长" * 11],
            occurred_at=datetime.now(UTC),
        )
