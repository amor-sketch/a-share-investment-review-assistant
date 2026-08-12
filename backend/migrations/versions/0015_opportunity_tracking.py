"""split opportunities into price-waiting and long-term tracking

Revision ID: 0015_opportunity_tracking
Revises: 0014_investment_memory_timeline
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015_opportunity_tracking"
down_revision: str | None = "0014_investment_memory_timeline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    track = postgresql.ENUM(
        "WAITING_PRICE", "LONG_TERM", name="opportunity_track", create_type=False
    )
    track.create(op.get_bind())
    op.add_column(
        "opportunities",
        sa.Column("track_type", track, nullable=False, server_default="LONG_TERM"),
    )
    op.add_column("opportunities", sa.Column("target_buy_price", sa.Numeric(20, 6), nullable=True))
    op.execute(
        "UPDATE opportunities SET track_type = 'WAITING_PRICE' WHERE status IN ('WAITING', 'READY')"
    )
    op.create_index(
        "ix_opportunities_user_track_priority",
        "opportunities",
        ["user_id", "track_type", "priority"],
    )


def downgrade() -> None:
    op.drop_index("ix_opportunities_user_track_priority", table_name="opportunities")
    op.drop_column("opportunities", "target_buy_price")
    op.drop_column("opportunities", "track_type")
    postgresql.ENUM(name="opportunity_track").drop(op.get_bind())
