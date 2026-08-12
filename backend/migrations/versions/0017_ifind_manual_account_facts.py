"""add iFinD realtime quotes and manual account verification facts

Revision ID: 0017_ifind_manual_facts
Revises: 0016_daily_command_review
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_ifind_manual_facts"
down_revision: str | None = "0016_daily_command_review"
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
    quote_status = postgresql.ENUM(
        "LIVE", "CLOSED", "STALE", "MISSING", name="realtime_quote_status", create_type=False
    )
    verification_status = postgresql.ENUM(
        "VERIFIED", "MISMATCH", name="account_verification_status", create_type=False
    )
    quote_status.create(bind, checkfirst=True)
    verification_status.create(bind, checkfirst=True)

    op.create_table(
        "latest_quotes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("latest_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("open_price", sa.Numeric(20, 6)),
        sa.Column("high_price", sa.Numeric(20, 6)),
        sa.Column("low_price", sa.Numeric(20, 6)),
        sa.Column("quote_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("status", quote_status, nullable=False),
        sa.UniqueConstraint("instrument_id", name="uq_latest_quote_instrument"),
    )
    op.create_index("ix_latest_quotes_instrument_id", "latest_quotes", ["instrument_id"])
    op.create_index("ix_latest_quotes_status_time", "latest_quotes", ["status", "quote_at"])

    op.create_table(
        "market_data_usage_monthly",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("data_cells", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_requested_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "month", name="uq_market_data_usage_provider_month"),
    )
    op.create_index(
        "ix_market_data_usage_monthly_provider", "market_data_usage_monthly", ["provider"]
    )

    op.create_table(
        "account_opening_snapshots",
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
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cash_balance", sa.Numeric(24, 6), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", name="uq_account_opening_snapshot_account"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_account_opening_snapshot_key"),
    )
    op.create_index(
        "ix_account_opening_snapshots_user_id", "account_opening_snapshots", ["user_id"]
    )
    op.create_index(
        "ix_account_opening_snapshots_account_id",
        "account_opening_snapshots",
        ["account_id"],
        unique=True,
    )

    op.create_table(
        "account_opening_positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "snapshot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("account_opening_snapshots.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("sellable_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("average_cost", sa.Numeric(20, 6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "quantity > 0 AND sellable_quantity >= 0 AND sellable_quantity <= quantity "
            "AND average_cost >= 0",
            name="ck_account_opening_position_values",
        ),
        sa.UniqueConstraint(
            "snapshot_id", "instrument_id", name="uq_account_opening_position_instrument"
        ),
    )
    for column in ("snapshot_id", "user_id", "account_id", "instrument_id"):
        op.create_index(
            f"ix_account_opening_positions_{column}", "account_opening_positions", [column]
        )

    op.create_table(
        "account_verifications",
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
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reported_cash", sa.Numeric(24, 6), nullable=False),
        sa.Column("status", verification_status, nullable=False),
        sa.Column("difference_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_account_verification_key"),
    )
    op.create_index("ix_account_verifications_user_id", "account_verifications", ["user_id"])
    op.create_index(
        "ix_account_verifications_account_id", "account_verifications", ["account_id"]
    )
    op.create_index(
        "ix_account_verifications_account_time", "account_verifications", ["account_id", "as_of"]
    )

    op.create_table(
        "account_verification_positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "verification_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("account_verifications.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reported_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("reported_sellable_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("reported_average_cost", sa.Numeric(20, 6)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reported_quantity >= 0 AND reported_sellable_quantity >= 0 "
            "AND reported_sellable_quantity <= reported_quantity",
            name="ck_account_verification_position_values",
        ),
        sa.UniqueConstraint(
            "verification_id", "instrument_id", name="uq_account_verification_position"
        ),
    )
    for column in ("verification_id", "user_id", "account_id", "instrument_id"):
        op.create_index(
            f"ix_account_verification_positions_{column}",
            "account_verification_positions",
            [column],
        )

    for table in (
        "account_opening_snapshots",
        "account_opening_positions",
        "account_verifications",
        "account_verification_positions",
    ):
        _rls(table)

    op.add_column(
        "investment_cycles",
        sa.Column(
            "opening_position_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("account_opening_positions.id", ondelete="RESTRICT"),
        ),
    )
    op.create_index(
        "ix_investment_cycles_opening_position_id",
        "investment_cycles",
        ["opening_position_id"],
    )
    op.alter_column("investment_cycles", "opening_trade_id", nullable=True)
    op.create_check_constraint(
        "ck_investment_cycle_opening_source",
        "investment_cycles",
        "(opening_trade_id IS NOT NULL) <> (opening_position_id IS NOT NULL)",
    )

    op.add_column(
        "plan_triggers",
        sa.Column(
            "position_plan_level_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stock_position_plan_level_versions.id", ondelete="SET NULL"),
        ),
    )
    op.create_index(
        "ix_plan_triggers_position_plan_level_version_id",
        "plan_triggers",
        ["position_plan_level_version_id"],
    )

    now = datetime.now(UTC)
    sources = sa.table(
        "data_source_configs",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("provider", sa.String()),
        sa.column(
            "category",
            postgresql.ENUM(name="data_source_category", create_type=False),
        ),
        sa.column("enabled", sa.Boolean()),
        sa.column("base_url", sa.String()),
        sa.column("model", sa.String()),
        sa.column("config", postgresql.JSONB()),
        sa.column(
            "health",
            postgresql.ENUM(name="data_source_health", create_type=False),
        ),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        sources,
        [
            {
                "id": "71000000-0000-0000-0000-000000000003",
                "provider": "IFIND_QUANTAPI",
                "category": "MARKET",
                "enabled": False,
                "base_url": "https://quantapi.51ifind.com/api/v1/real_time_quotation",
                "model": None,
                "config": {"monthly_quota": 3000000, "refresh_seconds": 60},
                "health": "DISABLED",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM data_source_configs WHERE provider = 'IFIND_QUANTAPI'")
    op.drop_index("ix_plan_triggers_position_plan_level_version_id", table_name="plan_triggers")
    op.drop_column("plan_triggers", "position_plan_level_version_id")
    op.drop_constraint("ck_investment_cycle_opening_source", "investment_cycles", type_="check")
    op.alter_column("investment_cycles", "opening_trade_id", nullable=False)
    op.drop_index("ix_investment_cycles_opening_position_id", table_name="investment_cycles")
    op.drop_column("investment_cycles", "opening_position_id")
    op.drop_table("account_verification_positions")
    op.drop_table("account_verifications")
    op.drop_table("account_opening_positions")
    op.drop_table("account_opening_snapshots")
    op.drop_table("market_data_usage_monthly")
    op.drop_table("latest_quotes")
    postgresql.ENUM(name="account_verification_status").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="realtime_quote_status").drop(op.get_bind(), checkfirst=True)
