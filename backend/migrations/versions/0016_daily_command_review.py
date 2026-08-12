"""add auditable 30 60 90 day execution reviews

Revision ID: 0016_daily_command_review
Revises: 0015_opportunity_tracking
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_daily_command_review"
down_revision: str | None = "0015_opportunity_tracking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    review_status = postgresql.ENUM(
        "PENDING", "COMPLETED", name="execution_review_status", create_type=False
    )
    review_status.create(op.get_bind())
    op.create_table(
        "plan_execution_reviews",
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
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("status", review_status, nullable=False, server_default="PENDING"),
        sa.Column("conclusion", sa.Text(), nullable=False, server_default=""),
        sa.Column("discipline_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("next_improvement", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_idempotency_key", sa.String(120), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "trade_id", "horizon", name="uq_plan_execution_review"),
        sa.UniqueConstraint(
            "user_id", "last_idempotency_key", name="uq_plan_execution_review_idempotency"
        ),
        sa.CheckConstraint("horizon IN (30, 60, 90)", name="ck_execution_review_horizon"),
    )
    op.create_index("ix_plan_execution_reviews_user_id", "plan_execution_reviews", ["user_id"])
    op.create_index("ix_plan_execution_reviews_trade_id", "plan_execution_reviews", ["trade_id"])
    op.create_index(
        "ix_plan_execution_reviews_user_status",
        "plan_execution_reviews",
        ["user_id", "status", "updated_at"],
    )
    op.execute("ALTER TABLE plan_execution_reviews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE plan_execution_reviews FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY plan_execution_reviews_owner_policy ON plan_execution_reviews "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )


def downgrade() -> None:
    op.drop_table("plan_execution_reviews")
    postgresql.ENUM(name="execution_review_status").drop(op.get_bind())
