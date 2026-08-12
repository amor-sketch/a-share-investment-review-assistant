"""add war room v2 domains

Revision ID: 0009_war_room_v2
Revises: 0008_broker_connections
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_war_room_v2"
down_revision: str | None = "0008_broker_connections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, create_type=False)


def _owner_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
    ]


def _audit_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner_policy ON {table} "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )


def upgrade() -> None:
    bind = op.get_bind()
    opportunity_status = _enum(
        "opportunity_status", "INBOX", "RESEARCHING", "WAITING", "READY", "PAUSED", "REJECTED"
    )
    daily_task_status = _enum("daily_task_status", "PENDING", "IN_PROGRESS", "COMPLETED", "SKIPPED")
    operating_period = _enum("operating_review_period", "WEEKLY", "MONTHLY")
    memory_kind = _enum("memory_kind", "CASE", "LESSON", "MISTAKE", "RULE")
    memory_status = _enum("memory_status", "DRAFT", "PUBLISHED", "RETIRED")
    reconciliation_status = _enum("reconciliation_status", "OPEN", "RESOLVED")
    for item in (
        opportunity_status,
        daily_task_status,
        operating_period,
        memory_kind,
        memory_status,
        reconciliation_status,
    ):
        item.create(bind, checkfirst=True)

    op.create_table(
        "risk_settings",
        *_owner_columns(),
        sa.Column("single_position_limit", sa.Numeric(12, 8)),
        sa.Column("top_five_limit", sa.Numeric(12, 8)),
        sa.Column("minimum_cash_ratio", sa.Numeric(12, 8)),
        sa.Column("benchmark_code", sa.String(20), nullable=False, server_default="000300.SH"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_audit_columns(),
        sa.UniqueConstraint("user_id", name="uq_risk_settings_user"),
    )
    op.create_table(
        "opportunities",
        *_owner_columns(),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", opportunity_status, nullable=False, server_default="INBOX"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("research_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("review_at", sa.DateTime(timezone=True)),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_audit_columns(),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_opportunity_user_instrument"),
    )
    op.create_index(
        "ix_opportunities_user_status_priority", "opportunities", ["user_id", "status", "priority"]
    )
    op.create_index("ix_opportunities_instrument_id", "opportunities", ["instrument_id"])
    op.create_table(
        "opportunity_status_events",
        *_owner_columns(),
        sa.Column(
            "opportunity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_status", opportunity_status),
        sa.Column("to_status", opportunity_status, nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_opportunity_events_opportunity_time",
        "opportunity_status_events",
        ["opportunity_id", "created_at"],
    )

    op.create_table(
        "valuations",
        *_owner_columns(),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("bear_price", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("base_price", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("bull_price", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("valid_until", sa.DateTime(timezone=True)),
        sa.Column("draft_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_version_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_published_draft_version", sa.Integer(), nullable=False, server_default="0"),
        *_audit_columns(),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_valuation_user_instrument"),
    )
    op.create_table(
        "valuation_versions",
        *_owner_columns(),
        sa.Column(
            "valuation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("valuations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("bear_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("base_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("bull_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("source_note", sa.Text(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("valuation_id", "version_no", name="uq_valuation_version_number"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_valuation_version_idempotency"),
    )

    op.create_table(
        "daily_tasks",
        *_owner_columns(),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("task_type", sa.String(60), nullable=False, server_default="MANUAL"),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", daily_task_status, nullable=False, server_default="PENDING"),
        sa.Column("completion_note", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_audit_columns(),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_daily_task_idempotency"),
    )
    op.create_index(
        "ix_daily_tasks_user_due_status", "daily_tasks", ["user_id", "due_at", "status"]
    )

    op.create_table(
        "operating_reviews",
        *_owner_columns(),
        sa.Column("period_type", operating_period, nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("conclusions", sa.Text(), nullable=False, server_default=""),
        sa.Column("priorities", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("metrics_snapshot", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("draft_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_version_count", sa.Integer(), nullable=False, server_default="0"),
        *_audit_columns(),
        sa.UniqueConstraint(
            "user_id", "period_type", "period_start", name="uq_operating_review_period"
        ),
    )
    op.create_index(
        "ix_operating_reviews_user_period", "operating_reviews", ["user_id", "period_start"]
    )
    op.create_table(
        "operating_review_versions",
        *_owner_columns(),
        sa.Column(
            "review_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("operating_reviews.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("conclusions", sa.Text(), nullable=False),
        sa.Column("priorities", postgresql.JSONB(), nullable=False),
        sa.Column("metrics_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("change_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("review_id", "version_no", name="uq_operating_review_version"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_operating_review_idempotency"),
    )

    op.create_table(
        "memory_entries",
        *_owner_columns(),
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
        *_audit_columns(),
    )
    op.create_index(
        "ix_memory_entries_user_status_kind", "memory_entries", ["user_id", "status", "kind"]
    )
    op.create_index("ix_memory_entries_instrument_id", "memory_entries", ["instrument_id"])

    op.create_table(
        "decision_scorecards",
        *_owner_columns(),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("process_score", sa.Integer(), nullable=False),
        sa.Column("components", postgresql.JSONB(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("outcome_metrics", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("note", sa.Text()),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "cycle_id", name="uq_scorecard_cycle"),
    )
    op.create_index("ix_scorecards_user_created", "decision_scorecards", ["user_id", "created_at"])

    op.create_table(
        "broker_balance_snapshots",
        *_owner_columns(),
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
        sa.Column("external_ref", sa.String(240), nullable=False),
        sa.Column("cash_balance", sa.Numeric(24, 6), nullable=False),
        sa.Column("total_assets", sa.Numeric(24, 6), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("connection_id", "external_ref", name="uq_broker_balance_external"),
    )
    op.create_index(
        "ix_broker_balances_user_time", "broker_balance_snapshots", ["user_id", "as_of"]
    )
    op.create_table(
        "broker_position_snapshots",
        *_owner_columns(),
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
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("external_ref", sa.String(240), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("market_value", sa.Numeric(24, 6)),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("connection_id", "external_ref", name="uq_broker_position_external"),
    )
    op.create_index(
        "ix_broker_positions_user_time", "broker_position_snapshots", ["user_id", "as_of"]
    )
    op.create_table(
        "reconciliation_issues",
        *_owner_columns(),
        sa.Column(
            "account_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "connection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("broker_connections.id", ondelete="SET NULL"),
        ),
        sa.Column("issue_type", sa.String(80), nullable=False),
        sa.Column("detail", postgresql.JSONB(), nullable=False),
        sa.Column("status", reconciliation_status, nullable=False, server_default="OPEN"),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolution_note", sa.Text()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_audit_columns(),
    )
    op.create_index(
        "ix_reconciliation_user_status",
        "reconciliation_issues",
        ["user_id", "status", "created_at"],
    )

    tables = (
        "risk_settings",
        "opportunities",
        "opportunity_status_events",
        "valuations",
        "valuation_versions",
        "daily_tasks",
        "operating_reviews",
        "operating_review_versions",
        "memory_entries",
        "decision_scorecards",
        "broker_balance_snapshots",
        "broker_position_snapshots",
        "reconciliation_issues",
    )
    for table in tables:
        _rls(table)
    op.execute(
        """
        CREATE FUNCTION reject_immutable_mutation()
        RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'published versions are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for table in ("valuation_versions", "operating_review_versions"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_immutable_mutation()"
        )


def downgrade() -> None:
    tables = (
        "reconciliation_issues",
        "broker_position_snapshots",
        "broker_balance_snapshots",
        "decision_scorecards",
        "memory_entries",
        "operating_review_versions",
        "operating_reviews",
        "daily_tasks",
        "valuation_versions",
        "valuations",
        "opportunity_status_events",
        "opportunities",
        "risk_settings",
    )
    for table in tables:
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS reject_immutable_mutation")
    bind = op.get_bind()
    for item in (
        _enum("reconciliation_status", "OPEN", "RESOLVED"),
        _enum("memory_status", "DRAFT", "PUBLISHED", "RETIRED"),
        _enum("memory_kind", "CASE", "LESSON", "MISTAKE", "RULE"),
        _enum("operating_review_period", "WEEKLY", "MONTHLY"),
        _enum("daily_task_status", "PENDING", "IN_PROGRESS", "COMPLETED", "SKIPPED"),
        _enum(
            "opportunity_status", "INBOX", "RESEARCHING", "WAITING", "READY", "PAUSED", "REJECTED"
        ),
    ):
        item.drop(bind, checkfirst=True)
