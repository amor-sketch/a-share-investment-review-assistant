"""merge decision quality into trade result evidence

Revision ID: 0013_merge_decision_quality
Revises: 0012_trade_result_evidence
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_merge_decision_quality"
down_revision: str | None = "0012_trade_result_evidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("decision_scorecards")


def downgrade() -> None:
    op.create_table(
        "decision_scorecards",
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
    op.execute("ALTER TABLE decision_scorecards ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE decision_scorecards FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY decision_scorecards_owner_policy ON decision_scorecards "
        "USING (user_id::text = current_setting('app.current_user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.current_user_id', true))"
    )
