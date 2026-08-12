"""add versioned stock position plans

Revision ID: 0011_stock_position_plans
Revises: 0010_broker_raw_records
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_stock_position_plans"
down_revision: str | None = "0010_broker_raw_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
    portfolio_role = postgresql.ENUM(
        "FORWARD", "MIDFIELD", "DEFENSE", name="portfolio_role", create_type=False
    )
    level_status = postgresql.ENUM(
        "UNTRIGGERED",
        "TRIGGERED",
        "EXECUTED",
        "IGNORED",
        name="position_plan_level_status",
        create_type=False,
    )
    portfolio_role.create(bind, checkfirst=True)
    level_status.create(bind, checkfirst=True)
    plan_action = postgresql.ENUM("BUY", "SELL", name="plan_action", create_type=False)

    op.create_table(
        "stock_position_plans",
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
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_stock_position_plan_owner_stock"),
    )
    op.create_index("ix_stock_position_plans_user_id", "stock_position_plans", ["user_id"])
    op.create_index(
        "ix_stock_position_plans_instrument_id", "stock_position_plans", ["instrument_id"]
    )

    op.create_table(
        "stock_position_plan_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stock_position_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("portfolio_role", portfolio_role, nullable=False),
        sa.Column("target_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("target_weight", sa.Numeric(12, 8), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("plan_id", "version_no", name="uq_stock_position_plan_version"),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_stock_position_plan_idempotency"
        ),
    )
    op.create_index(
        "ix_stock_position_plan_versions_plan_id", "stock_position_plan_versions", ["plan_id"]
    )
    op.create_index(
        "ix_stock_position_plan_versions_user_id", "stock_position_plan_versions", ["user_id"]
    )
    op.create_index(
        "ix_stock_position_plan_versions_instrument_id",
        "stock_position_plan_versions",
        ["instrument_id"],
    )

    op.create_table(
        "stock_position_plan_level_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "plan_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stock_position_plan_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("side", plan_action, nullable=False),
        sa.Column("level_no", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(20, 6)),
        sa.Column("quantity", sa.Numeric(20, 6)),
        sa.Column("status", level_status, nullable=False),
        sa.Column(
            "legacy_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("action_plans.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "trigger_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plan_triggers.id", ondelete="SET NULL"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("level_no BETWEEN 1 AND 4", name="ck_position_plan_level_no"),
        sa.CheckConstraint(
            "(price IS NULL AND quantity IS NULL) OR (price > 0 AND quantity > 0)",
            name="ck_position_plan_level_values",
        ),
        sa.UniqueConstraint(
            "plan_version_id", "side", "level_no", name="uq_stock_position_plan_level"
        ),
    )
    op.create_index(
        "ix_stock_position_plan_level_versions_plan_version_id",
        "stock_position_plan_level_versions",
        ["plan_version_id"],
    )
    op.create_index(
        "ix_stock_position_plan_level_versions_user_id",
        "stock_position_plan_level_versions",
        ["user_id"],
    )
    op.create_index(
        "ix_stock_position_plan_level_versions_legacy_plan_id",
        "stock_position_plan_level_versions",
        ["legacy_plan_id"],
    )
    op.create_index(
        "ix_stock_position_plan_level_versions_trigger_id",
        "stock_position_plan_level_versions",
        ["trigger_id"],
    )

    for table in (
        "stock_position_plans",
        "stock_position_plan_versions",
        "stock_position_plan_level_versions",
    ):
        _rls(table)
    for table in ("stock_position_plan_versions", "stock_position_plan_level_versions"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_immutable_mutation()"
        )


def downgrade() -> None:
    op.drop_table("stock_position_plan_level_versions")
    op.drop_table("stock_position_plan_versions")
    op.drop_table("stock_position_plans")
    bind = op.get_bind()
    postgresql.ENUM(name="position_plan_level_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="portfolio_role").drop(bind, checkfirst=True)
