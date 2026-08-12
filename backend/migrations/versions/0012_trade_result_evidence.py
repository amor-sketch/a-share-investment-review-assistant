"""replace narrative trade reviews with per-trade result evidence

Revision ID: 0012_trade_result_evidence
Revises: 0011_stock_position_plans
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_trade_result_evidence"
down_revision: str | None = "0011_stock_position_plans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "benchmark_daily_bars",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("benchmark_code", sa.String(20), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("high_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("low_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("close_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("previous_close", sa.Numeric(20, 6), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("benchmark_code", "trade_date", name="uq_benchmark_daily_bar"),
    )
    op.create_index(
        "ix_benchmark_bars_code_date",
        "benchmark_daily_bars",
        ["benchmark_code", "trade_date"],
    )
    op.create_table(
        "trade_result_annotations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "trade_id", name="uq_trade_result_annotation_trade"),
        sa.UniqueConstraint(
            "user_id",
            "last_idempotency_key",
            name="uq_trade_result_annotation_idempotency",
        ),
    )
    op.create_index("ix_trade_result_annotations_user_id", "trade_result_annotations", ["user_id"])
    op.create_index(
        "ix_trade_result_annotations_trade_id", "trade_result_annotations", ["trade_id"]
    )
    op.execute("ALTER TABLE trade_result_annotations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE trade_result_annotations FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY trade_result_annotations_owner_policy ON trade_result_annotations "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )

    op.execute("ALTER TABLE timeline_entries NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memory_entries NO FORCE ROW LEVEL SECURITY")
    op.execute("DELETE FROM timeline_entries WHERE source_type = 'REVIEW_VERSION'")
    op.execute(
        "UPDATE memory_entries SET source_type = NULL, source_id = NULL "
        "WHERE source_id IN ("
        "SELECT id FROM investment_reviews UNION SELECT id FROM investment_review_versions"
        ")"
    )
    op.execute("ALTER TABLE timeline_entries FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memory_entries FORCE ROW LEVEL SECURITY")
    op.execute(
        "DROP TRIGGER IF EXISTS investment_review_versions_immutable ON investment_review_versions"
    )
    op.drop_table("investment_review_versions")
    op.drop_table("investment_reviews")
    postgresql.ENUM(name="investment_review_status").drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    review_status = postgresql.ENUM(
        "DRAFT", "PUBLISHED", name="investment_review_status", create_type=False
    )
    review_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "investment_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cycle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investment_cycles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", review_status, nullable=False),
        sa.Column("plan_adherence", sa.Integer()),
        sa.Column("outcome_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("what_worked", sa.Text(), nullable=False, server_default=""),
        sa.Column("what_failed", sa.Text(), nullable=False, server_default=""),
        sa.Column("lessons", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_rules", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("draft_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_version_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_published_draft_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("cycle_id", name="uq_investment_review_cycle"),
    )
    op.create_table(
        "investment_review_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
    op.create_index("ix_investment_reviews_user_id", "investment_reviews", ["user_id"])
    op.create_index(
        "ix_investment_reviews_user_updated",
        "investment_reviews",
        ["user_id", "updated_at"],
    )
    for name in ("user_id", "review_id", "cycle_id"):
        op.create_index(
            f"ix_investment_review_versions_{name}",
            "investment_review_versions",
            [name],
        )
    for table in ("investment_reviews", "investment_review_versions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_owner_policy ON {table} "
            "USING (user_id::text = current_setting('app.current_user_id', true)) "
            "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
        )
    op.execute(
        "CREATE TRIGGER investment_review_versions_immutable BEFORE UPDATE ON "
        "investment_review_versions FOR EACH ROW EXECUTE FUNCTION block_account_fact_mutation()"
    )
    op.drop_table("trade_result_annotations")
    op.drop_table("benchmark_daily_bars")
