"""create immutable account facts and rebuildable position projections

Revision ID: 0004_account_ledger
Revises: 0003_decisions_and_plans
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_account_ledger"
down_revision: str | None = "0003_decisions_and_plans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

account_status = postgresql.ENUM("ACTIVE", "ARCHIVED", name="account_status", create_type=False)
trade_side = postgresql.ENUM("BUY", "SELL", name="trade_side", create_type=False)
trade_source = postgresql.ENUM("MANUAL", "CSV", "BROKER", name="trade_source", create_type=False)
cash_entry_type = postgresql.ENUM(
    "DEPOSIT",
    "WITHDRAWAL",
    "TRADE_GROSS",
    "COMMISSION",
    "TRANSFER_FEE",
    "STAMP_DUTY",
    "OTHER_FEE",
    "DIVIDEND",
    "REVERSAL",
    name="cash_entry_type",
    create_type=False,
)
fee_kind = postgresql.ENUM("STAMP_DUTY", "TRANSFER_FEE", name="fee_kind", create_type=False)
company_action_type = postgresql.ENUM(
    "CASH_DIVIDEND",
    "STOCK_DIVIDEND",
    "SPLIT",
    name="company_action_type",
    create_type=False,
)


def _uuid() -> sa.Column:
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
    for enum in (
        account_status,
        trade_side,
        trade_source,
        cash_entry_type,
        fee_kind,
        company_action_type,
    ):
        enum.create(bind, checkfirst=True)

    op.add_column(
        "instruments",
        sa.Column("settlement_cycle", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "accounts",
        _uuid(),
        _user(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="CNY"),
        sa.Column("status", account_status, nullable=False, server_default="ACTIVE"),
        sa.Column("commission_rate", sa.Numeric(12, 8), nullable=False),
        sa.Column("minimum_commission", sa.Numeric(20, 6), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_accounts_user_name"),
    )
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])
    op.create_index("ix_accounts_user_status", "accounts", ["user_id", "status"])

    op.create_table(
        "statutory_fee_rules",
        _uuid(),
        sa.Column("fee_kind", fee_kind, nullable=False),
        sa.Column(
            "security_type",
            postgresql.ENUM(name="security_type", create_type=False),
            nullable=False,
        ),
        sa.Column("side", trade_side, nullable=False),
        sa.Column("rate", sa.Numeric(16, 10), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date()),
        sa.Column("source_name", sa.String(240), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "fee_kind",
            "security_type",
            "side",
            "effective_from",
            name="uq_fee_rule_effective",
        ),
    )
    op.create_index(
        "ix_fee_rules_lookup",
        "statutory_fee_rules",
        ["fee_kind", "security_type", "side", "effective_from"],
    )

    account_fk = lambda: sa.Column(  # noqa: E731
        "account_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    instrument_fk = lambda: sa.Column(  # noqa: E731
        "instrument_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    op.create_table(
        "trades",
        _uuid(),
        _user(),
        account_fk(),
        instrument_fk(),
        sa.Column(
            "confirmation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pre_action_confirmations.id", ondelete="SET NULL"),
        ),
        sa.Column("side", trade_side, nullable=False),
        sa.Column("source", trade_source, nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Numeric(20, 6), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("gross_amount", sa.Numeric(24, 6), nullable=False),
        sa.Column("commission", sa.Numeric(20, 6), nullable=False),
        sa.Column("transfer_fee", sa.Numeric(20, 6), nullable=False),
        sa.Column("stamp_duty", sa.Numeric(20, 6), nullable=False),
        sa.Column("other_fee", sa.Numeric(20, 6), nullable=False),
        sa.Column("total_fees", sa.Numeric(20, 6), nullable=False),
        sa.Column("net_cash_amount", sa.Numeric(24, 6), nullable=False),
        sa.Column("fees_estimated", sa.Boolean(), nullable=False),
        sa.Column("fee_rule_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("external_ref", sa.String(240)),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_trade_idempotency"),
    )
    for name in ("user_id", "account_id", "instrument_id", "confirmation_id"):
        op.create_index(f"ix_trades_{name}", "trades", [name])
    op.create_index("ix_trades_account_time", "trades", ["account_id", "executed_at", "id"])
    op.create_index(
        "ix_trades_user_instrument_time",
        "trades",
        ["user_id", "instrument_id", "executed_at"],
    )

    op.create_table(
        "trade_reversals",
        _uuid(),
        _user(),
        account_fk(),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("trade_id", name="uq_trade_reversal_trade"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_trade_reversal_idempotency"),
    )
    for name in ("user_id", "account_id"):
        op.create_index(f"ix_trade_reversals_{name}", "trade_reversals", [name])

    op.create_table(
        "account_company_actions",
        _uuid(),
        _user(),
        account_fk(),
        instrument_fk(),
        sa.Column("action_type", company_action_type, nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cash_amount", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("share_quantity", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("source_ref", sa.String(500)),
        sa.Column("note", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_company_action_idempotency"),
    )
    for name in ("user_id", "account_id", "instrument_id"):
        op.create_index(f"ix_account_company_actions_{name}", "account_company_actions", [name])
    op.create_index(
        "ix_company_actions_account_time",
        "account_company_actions",
        ["account_id", "effective_at", "id"],
    )

    op.create_table(
        "cash_ledger_entries",
        _uuid(),
        _user(),
        account_fk(),
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "reversal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("trade_reversals.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "company_action_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("account_company_actions.id", ondelete="CASCADE"),
        ),
        sa.Column("entry_type", cash_entry_type, nullable=False),
        sa.Column("amount", sa.Numeric(24, 6), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_cash_entry_idempotency"),
    )
    for name in ("user_id", "account_id", "trade_id", "reversal_id", "company_action_id"):
        op.create_index(f"ix_cash_ledger_entries_{name}", "cash_ledger_entries", [name])
    op.create_index(
        "ix_cash_entries_account_time",
        "cash_ledger_entries",
        ["account_id", "occurred_at", "id"],
    )

    op.create_table(
        "position_projections",
        _uuid(),
        _user(),
        account_fk(),
        instrument_fk(),
        sa.Column("quantity", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("total_cost", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("average_cost", sa.Numeric(20, 6), nullable=False, server_default="0"),
        sa.Column("realized_pnl", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("dividend_income", sa.Numeric(24, 6), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "instrument_id", name="uq_position_account_instrument"),
    )
    for name in ("user_id", "account_id", "instrument_id"):
        op.create_index(f"ix_position_projections_{name}", "position_projections", [name])
    op.create_index("ix_positions_user_account", "position_projections", ["user_id", "account_id"])

    op.create_table(
        "position_lots",
        _uuid(),
        _user(),
        account_fk(),
        instrument_fk(),
        sa.Column("source_type", sa.String(40), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acquired_on", sa.Date(), nullable=False),
        sa.Column("sellable_on", sa.Date(), nullable=False),
        sa.Column("original_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("remaining_quantity", sa.Numeric(20, 6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_type", "source_id", name="uq_position_lot_source"),
    )
    for name in ("user_id", "account_id", "instrument_id"):
        op.create_index(f"ix_position_lots_{name}", "position_lots", [name])
    op.create_index(
        "ix_position_lots_account_instrument_sellable",
        "position_lots",
        ["account_id", "instrument_id", "sellable_on"],
    )

    for table in (
        "accounts",
        "trades",
        "trade_reversals",
        "account_company_actions",
        "cash_ledger_entries",
        "position_projections",
        "position_lots",
    ):
        _enable_rls(table)

    op.execute(
        """
        CREATE FUNCTION block_account_fact_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'account facts are immutable; create a reversal instead';
        END;
        $$
        """
    )
    for table in ("trades", "trade_reversals", "account_company_actions", "cash_ledger_entries"):
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION block_account_fact_mutation()"
        )

    fee_table = sa.table(
        "statutory_fee_rules",
        sa.column("id"),
        sa.column("fee_kind"),
        sa.column("security_type"),
        sa.column("side"),
        sa.column("rate"),
        sa.column("effective_from"),
        sa.column("effective_until"),
        sa.column("source_name"),
        sa.column("source_url"),
        sa.column("created_at"),
    )
    now = datetime.now(UTC)
    tax_url = "https://fgk.chinatax.gov.cn/zcfgk/c102416/c5211343/content.html"
    transfer_url = (
        "https://www.chinaclear.cn/zdjs/fbzyls/202506/"
        "9d22b74d9f2e40edb67b44d1f6596f18/files/"
        "%E4%B8%8A%E6%B5%B7%E5%B8%82%E5%9C%BA%E8%AF%81%E5%88%B8"
        "%E7%99%BB%E8%AE%B0%E7%BB%93%E7%AE%97%E4%B8%9A%E5%8A%A1"
        "%E6%94%B6%E8%B4%B9%E5%8F%8A%E4%BB%A3%E6%94%B6%E7%A8%8E"
        "%E8%B4%B9%E4%B8%80%E8%A7%88%E8%A1%A8.pdf"
    )
    op.bulk_insert(
        fee_table,
        [
            {
                "id": UUID("40000000-0000-4000-8000-000000000001"),
                "fee_kind": "STAMP_DUTY",
                "security_type": "STOCK",
                "side": "SELL",
                "rate": Decimal("0.0005"),
                "effective_from": date(2023, 8, 28),
                "effective_until": None,
                "source_name": "财政部、税务总局公告",
                "source_url": tax_url,
                "created_at": now,
            },
            {
                "id": UUID("40000000-0000-4000-8000-000000000002"),
                "fee_kind": "TRANSFER_FEE",
                "security_type": "STOCK",
                "side": "BUY",
                "rate": Decimal("0.00001"),
                "effective_from": date(2022, 4, 29),
                "effective_until": None,
                "source_name": "中国结算证券登记结算收费表",
                "source_url": transfer_url,
                "created_at": now,
            },
            {
                "id": UUID("40000000-0000-4000-8000-000000000003"),
                "fee_kind": "TRANSFER_FEE",
                "security_type": "STOCK",
                "side": "SELL",
                "rate": Decimal("0.00001"),
                "effective_from": date(2022, 4, 29),
                "effective_until": None,
                "source_name": "中国结算证券登记结算收费表",
                "source_url": transfer_url,
                "created_at": now,
            },
        ],
    )


def downgrade() -> None:
    for table in ("cash_ledger_entries", "account_company_actions", "trade_reversals", "trades"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS block_account_fact_mutation")
    for table in (
        "position_lots",
        "position_projections",
        "cash_ledger_entries",
        "account_company_actions",
        "trade_reversals",
        "trades",
        "statutory_fee_rules",
        "accounts",
    ):
        op.drop_table(table)
    op.drop_column("instruments", "settlement_cycle")
    for enum in (
        company_action_type,
        fee_kind,
        cash_entry_type,
        trade_source,
        trade_side,
        account_status,
    ):
        enum.drop(op.get_bind(), checkfirst=True)
