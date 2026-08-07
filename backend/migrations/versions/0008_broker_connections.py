"""add read-only broker connections

Revision ID: 0008_broker_connections
Revises: 0007_market_rules_and_ai
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_broker_connections"
down_revision: str | None = "0007_market_rules_and_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

connection_status = postgresql.ENUM(
    "ACTIVE", "DISCONNECTED", "ERROR",
    name="broker_connection_status",
    create_type=False,
)
sync_status = postgresql.ENUM(
    "PENDING", "RUNNING", "SUCCEEDED", "FAILED",
    name="broker_sync_status",
    create_type=False,
)


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner_policy ON {table} "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )


def upgrade() -> None:
    bind = op.get_bind()
    connection_status.create(bind, checkfirst=True)
    sync_status.create(bind, checkfirst=True)
    op.create_table(
        "broker_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("base_url", sa.String(1000), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False),
        sa.Column("credential_hint", sa.String(32), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column(
            "status",
            connection_status,
            nullable=False,
            server_default="DISCONNECTED",
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "display_name", name="uq_broker_connection_user_name"
        ),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_broker_connection_idempotency"
        ),
    )
    op.create_index("ix_broker_connections_user_id", "broker_connections", ["user_id"])
    op.create_index("ix_broker_connections_account_id", "broker_connections", ["account_id"])
    op.create_index(
        "ix_broker_connections_user_status",
        "broker_connections",
        ["user_id", "status"],
    )
    op.create_table(
        "broker_sync_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "connection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("broker_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("status", sync_status, nullable=False, server_default="PENDING"),
        sa.Column("imported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_broker_sync_idempotency"
        ),
    )
    op.create_index("ix_broker_sync_jobs_user_id", "broker_sync_jobs", ["user_id"])
    op.create_index(
        "ix_broker_sync_jobs_connection_id", "broker_sync_jobs", ["connection_id"]
    )
    op.create_index(
        "ix_broker_sync_jobs_user_created",
        "broker_sync_jobs",
        ["user_id", "created_at"],
    )
    op.create_table(
        "broker_trade_fingerprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "connection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("broker_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sync_job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("broker_sync_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("external_ref", sa.String(240), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "connection_id",
            "external_ref",
            name="uq_broker_trade_external_ref",
        ),
    )
    for column in ("user_id", "account_id", "connection_id", "sync_job_id"):
        op.create_index(
            f"ix_broker_trade_fingerprints_{column}",
            "broker_trade_fingerprints",
            [column],
        )
    op.create_index(
        "ix_broker_trade_fingerprints_account",
        "broker_trade_fingerprints",
        ["user_id", "account_id"],
    )
    for table in (
        "broker_connections",
        "broker_sync_jobs",
        "broker_trade_fingerprints",
    ):
        _rls(table)


def downgrade() -> None:
    for table in (
        "broker_trade_fingerprints",
        "broker_sync_jobs",
        "broker_connections",
    ):
        op.drop_table(table)
    bind = op.get_bind()
    sync_status.drop(bind, checkfirst=True)
    connection_status.drop(bind, checkfirst=True)
