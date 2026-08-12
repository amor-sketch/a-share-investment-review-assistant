"""replace structured memories with stock timeline notes

Revision ID: 0014_investment_memory_timeline
Revises: 0013_merge_decision_quality
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_investment_memory_timeline"
down_revision: str | None = "0013_merge_decision_quality"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _owner_policy(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner_policy ON {table} "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )


def upgrade() -> None:
    note_kind = postgresql.ENUM(
        "IDEA",
        "QUESTION",
        "OBSERVATION",
        "TO_VERIFY",
        name="investment_memory_note_kind",
        create_type=False,
    )
    note_status = postgresql.ENUM(
        "ACTIVE", "ARCHIVED", name="investment_memory_note_status", create_type=False
    )
    note_kind.create(op.get_bind())
    note_status.create(op.get_bind())

    op.create_table(
        "investment_memory_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", note_status, nullable=False, server_default="ACTIVE"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("creation_idempotency_key", sa.String(120), nullable=False),
        sa.Column("last_idempotency_key", sa.String(120), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "creation_idempotency_key", name="uq_memory_note_create_key"
        ),
    )
    op.create_index("ix_investment_memory_notes_user_id", "investment_memory_notes", ["user_id"])
    op.create_index(
        "ix_investment_memory_notes_instrument_id", "investment_memory_notes", ["instrument_id"]
    )
    op.create_index(
        "ix_memory_notes_user_instrument_updated",
        "investment_memory_notes",
        ["user_id", "instrument_id", "updated_at"],
    )

    op.create_table(
        "investment_memory_note_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "note_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_memory_notes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("kind", note_kind, nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("note_id", "version_no", name="uq_memory_note_version"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_memory_note_version_key"),
    )
    op.create_index(
        "ix_memory_note_versions_user_note",
        "investment_memory_note_versions",
        ["user_id", "note_id", "version_no"],
    )
    op.create_index(
        "ix_investment_memory_note_versions_user_id",
        "investment_memory_note_versions",
        ["user_id"],
    )
    op.create_index(
        "ix_investment_memory_note_versions_occurred_at",
        "investment_memory_note_versions",
        ["occurred_at"],
    )
    _owner_policy("investment_memory_notes")
    _owner_policy("investment_memory_note_versions")
    op.execute(
        "CREATE TRIGGER investment_memory_note_versions_immutable "
        "BEFORE UPDATE ON investment_memory_note_versions "
        "FOR EACH ROW EXECUTE FUNCTION reject_immutable_mutation()"
    )

    op.drop_table("memory_entries")
    postgresql.ENUM(name="memory_kind").drop(op.get_bind())
    postgresql.ENUM(name="memory_status").drop(op.get_bind())


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS investment_memory_note_versions_immutable "
        "ON investment_memory_note_versions"
    )
    op.drop_table("investment_memory_note_versions")
    op.drop_table("investment_memory_notes")
    postgresql.ENUM(name="investment_memory_note_kind").drop(op.get_bind())
    postgresql.ENUM(name="investment_memory_note_status").drop(op.get_bind())

    memory_kind = postgresql.ENUM(
        "CASE", "LESSON", "MISTAKE", "RULE", name="memory_kind", create_type=False
    )
    memory_status = postgresql.ENUM(
        "DRAFT", "PUBLISHED", "RETIRED", name="memory_status", create_type=False
    )
    memory_kind.create(op.get_bind())
    memory_status.create(op.get_bind())
    op.create_table(
        "memory_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="SET NULL"),
        ),
        sa.Column("kind", memory_kind, nullable=False),
        sa.Column("status", memory_status, nullable=False, server_default="DRAFT"),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("applicable_when", sa.Text(), nullable=False, server_default=""),
        sa.Column("counterexample", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("source_type", sa.String(80)),
        sa.Column("source_id", postgresql.UUID(as_uuid=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_memory_entries_user_id", "memory_entries", ["user_id"])
    op.create_index("ix_memory_entries_instrument_id", "memory_entries", ["instrument_id"])
    op.create_index(
        "ix_memory_entries_user_status_kind", "memory_entries", ["user_id", "status", "kind"]
    )
    _owner_policy("memory_entries")
