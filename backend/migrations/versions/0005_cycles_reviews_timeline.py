"""create investment cycles, review versions and unified timeline

Revision ID: 0005_cycles_reviews_timeline
Revises: 0004_account_ledger
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_cycles_reviews_timeline"
down_revision: str | None = "0004_account_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

cycle_status = postgresql.ENUM(
    "OPEN", "CLOSED", "VOID", name="investment_cycle_status", create_type=False
)
review_status = postgresql.ENUM(
    "DRAFT", "PUBLISHED", name="investment_review_status", create_type=False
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
    cycle_status.create(bind, checkfirst=True)
    review_status.create(bind, checkfirst=True)
    account = lambda: sa.Column(  # noqa: E731
        "account_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    instrument = lambda: sa.Column(  # noqa: E731
        "instrument_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    op.create_table(
        "investment_cycles",
        _id(),
        _user(),
        account(),
        instrument(),
        sa.Column("cycle_no", sa.Integer(), nullable=False),
        sa.Column("status", cycle_status, nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "opening_trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "closing_trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
        ),
        sa.Column("invested_cost", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("realized_pnl", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("dividend_income", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "account_id",
            "instrument_id",
            "cycle_no",
            name="uq_investment_cycle_number",
        ),
    )
    for name in ("user_id", "account_id", "instrument_id"):
        op.create_index(f"ix_investment_cycles_{name}", "investment_cycles", [name])
    op.create_index(
        "ix_investment_cycles_user_status",
        "investment_cycles",
        ["user_id", "status", "closed_at"],
    )
    op.create_table(
        "cycle_trade_links",
        _id(),
        _user(),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("trade_id", name="uq_cycle_trade_link_trade"),
    )
    for name in ("user_id", "cycle_id"):
        op.create_index(f"ix_cycle_trade_links_{name}", "cycle_trade_links", [name])
    op.create_index(
        "ix_cycle_trade_links_cycle_time",
        "cycle_trade_links",
        ["cycle_id", "executed_at"],
    )
    op.create_table(
        "investment_reviews",
        _id(),
        _user(),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", review_status, nullable=False, server_default="DRAFT"),
        sa.Column("plan_adherence", sa.Integer()),
        sa.Column("outcome_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("what_worked", sa.Text(), nullable=False, server_default=""),
        sa.Column("what_failed", sa.Text(), nullable=False, server_default=""),
        sa.Column("lessons", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_rules", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("draft_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_version_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "last_published_draft_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("cycle_id", name="uq_investment_review_cycle"),
    )
    op.create_index("ix_investment_reviews_user_id", "investment_reviews", ["user_id"])
    op.create_index(
        "ix_investment_reviews_user_updated",
        "investment_reviews",
        ["user_id", "updated_at"],
    )
    op.create_table(
        "investment_review_versions",
        _id(),
        _user(),
        sa.Column(
            "review_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_reviews.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("plan_adherence", sa.Integer(), nullable=False),
        sa.Column("outcome_summary", sa.Text(), nullable=False),
        sa.Column("what_worked", sa.Text(), nullable=False),
        sa.Column("what_failed", sa.Text(), nullable=False),
        sa.Column("lessons", sa.Text(), nullable=False),
        sa.Column("next_rules", postgresql.JSONB(), nullable=False),
        sa.Column("change_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("review_id", "version_no", name="uq_review_version_number"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_review_version_idempotency"),
    )
    for name in ("user_id", "review_id", "cycle_id"):
        op.create_index(
            f"ix_investment_review_versions_{name}",
            "investment_review_versions",
            [name],
        )
    op.create_table(
        "timeline_entries",
        _id(),
        _user(),
        instrument(),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
        ),
        sa.Column("source_type", sa.String(60), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "source_type", "source_id", name="uq_timeline_source"),
    )
    for name in ("user_id", "instrument_id", "cycle_id"):
        op.create_index(f"ix_timeline_entries_{name}", "timeline_entries", [name])
    op.create_index(
        "ix_timeline_user_instrument_time",
        "timeline_entries",
        ["user_id", "instrument_id", "occurred_at"],
    )
    for table in (
        "investment_cycles",
        "cycle_trade_links",
        "investment_reviews",
        "investment_review_versions",
        "timeline_entries",
    ):
        _enable_rls(table)
    op.execute(
        """
        CREATE TRIGGER investment_review_versions_immutable
        BEFORE UPDATE ON investment_review_versions
        FOR EACH ROW EXECUTE FUNCTION block_account_fact_mutation()
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS investment_review_versions_immutable ON investment_review_versions"
    )
    for table in (
        "timeline_entries",
        "investment_review_versions",
        "investment_reviews",
        "cycle_trade_links",
        "investment_cycles",
    ):
        op.drop_table(table)
    review_status.drop(op.get_bind(), checkfirst=True)
    cycle_status.drop(op.get_bind(), checkfirst=True)
