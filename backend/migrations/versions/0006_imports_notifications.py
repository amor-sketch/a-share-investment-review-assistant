"""create CSV import staging, dedupe registry and notifications

Revision ID: 0006_imports_notifications
Revises: 0005_cycles_reviews_timeline
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_imports_notifications"
down_revision: str | None = "0005_cycles_reviews_timeline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

import_status = postgresql.ENUM(
    "UPLOADED",
    "PREVIEWED",
    "CONFIRMED",
    "COMPLETED",
    "FAILED",
    name="import_status",
    create_type=False,
)
import_row_status = postgresql.ENUM(
    "VALID",
    "DUPLICATE",
    "ERROR",
    "IMPORTED",
    name="import_row_status",
    create_type=False,
)
notification_status = postgresql.ENUM(
    "UNREAD", "READ", name="notification_status", create_type=False
)
email_delivery_status = postgresql.ENUM(
    "PENDING", "SENT", "FAILED", name="email_delivery_status", create_type=False
)


def _id() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)


def _user() -> sa.Column:
    return sa.Column(
        "user_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner_policy ON {table} "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )


def upgrade() -> None:
    bind = op.get_bind()
    for item in (
        import_status,
        import_row_status,
        notification_status,
        email_delivery_status,
    ):
        item.create(bind, checkfirst=True)
    op.create_table(
        "import_jobs",
        _id(),
        _user(),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(1000), nullable=False),
        sa.Column("status", import_status, nullable=False, server_default="UPLOADED"),
        sa.Column("source_headers", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("column_mapping", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_import_job_idempotency"),
    )
    for name in ("user_id", "account_id", "content_sha256"):
        op.create_index(f"ix_import_jobs_{name}", "import_jobs", [name])
    op.create_index("ix_import_jobs_user_created", "import_jobs", ["user_id", "created_at"])
    op.create_table(
        "import_rows",
        _id(),
        _user(),
        sa.Column(
            "job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("import_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(), nullable=False),
        sa.Column("normalized_data", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("status", import_row_status, nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="SET NULL"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_id", "row_no", name="uq_import_row_number"),
    )
    for name in ("user_id", "job_id", "fingerprint"):
        op.create_index(f"ix_import_rows_{name}", "import_rows", [name])
    op.create_index("ix_import_rows_job_status", "import_rows", ["job_id", "status", "row_no"])
    op.create_table(
        "imported_trade_fingerprints",
        _id(),
        _user(),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("import_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "row_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("import_rows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "account_id",
            "fingerprint",
            name="uq_imported_trade_fingerprint",
        ),
    )
    for name in ("user_id", "account_id", "fingerprint"):
        op.create_index(
            f"ix_imported_trade_fingerprints_{name}",
            "imported_trade_fingerprints",
            [name],
        )
    op.create_table(
        "notifications",
        _id(),
        _user(),
        sa.Column("kind", sa.String(80), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(1000)),
        sa.Column("status", notification_status, nullable=False, server_default="UNREAD"),
        sa.Column("dedupe_key", sa.String(240), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index(
        "ix_notifications_user_status_created",
        "notifications",
        ["user_id", "status", "created_at"],
    )
    op.create_table(
        "email_outbox",
        _id(),
        _user(),
        sa.Column("recipient", sa.String(320), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("text_body", sa.Text(), nullable=False),
        sa.Column("status", email_delivery_status, nullable=False, server_default="PENDING"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text()),
        sa.Column("dedupe_key", sa.String(240), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_email_outbox_dedupe"),
    )
    op.create_index("ix_email_outbox_user_id", "email_outbox", ["user_id"])
    op.create_index("ix_email_outbox_status_created", "email_outbox", ["status", "created_at"])
    for table in (
        "import_jobs",
        "import_rows",
        "imported_trade_fingerprints",
        "notifications",
        "email_outbox",
    ):
        _enable_rls(table)


def downgrade() -> None:
    for table in (
        "email_outbox",
        "notifications",
        "imported_trade_fingerprints",
        "import_rows",
        "import_jobs",
    ):
        op.drop_table(table)
    for item in (
        email_delivery_status,
        notification_status,
        import_row_status,
        import_status,
    ):
        item.drop(op.get_bind(), checkfirst=True)
