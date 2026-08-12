"""add encrypted broker raw records

Revision ID: 0010_broker_raw_records
Revises: 0009_war_room_v2
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_broker_raw_records"
down_revision: str | None = "0009_war_room_v2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "broker_raw_records",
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
        sa.Column("record_type", sa.String(40), nullable=False),
        sa.Column("external_ref", sa.String(240), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "connection_id", "record_type", "external_ref", name="uq_broker_raw_record"
        ),
    )
    op.create_index("ix_broker_raw_user_received", "broker_raw_records", ["user_id", "received_at"])
    op.execute("ALTER TABLE broker_raw_records ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE broker_raw_records FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY broker_raw_records_owner ON broker_raw_records "
        "USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid) "
        "WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"
    )


def downgrade() -> None:
    op.drop_table("broker_raw_records")
