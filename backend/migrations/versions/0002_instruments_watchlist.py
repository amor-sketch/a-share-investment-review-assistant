"""create instrument master and isolated watchlists

Revision ID: 0002_instruments_watchlist
Revises: 0001_identity
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_instruments_watchlist"
down_revision: str | None = "0001_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

exchange = postgresql.ENUM("SSE", "SZSE", name="exchange", create_type=False)
security_type = postgresql.ENUM("STOCK", "ETF", name="security_type", create_type=False)
instrument_board = postgresql.ENUM(
    "MAIN", "CHINEXT", "STAR", name="instrument_board", create_type=False
)
instrument_status = postgresql.ENUM(
    "LISTED", "SUSPENDED", "DELISTED", name="instrument_status", create_type=False
)
watch_status = postgresql.ENUM(
    "WATCHING", "RESEARCHING", "READY", "PAUSED", name="watch_status", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    for item in (
        exchange,
        security_type,
        instrument_board,
        instrument_status,
        watch_status,
    ):
        item.create(bind, checkfirst=True)

    op.create_table(
        "instruments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("exchange", exchange, nullable=False),
        sa.Column("symbol", sa.String(12), nullable=False),
        sa.Column("canonical_code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("pinyin", sa.String(240), nullable=False, server_default=""),
        sa.Column("security_type", security_type, nullable=False),
        sa.Column("board", instrument_board, nullable=False),
        sa.Column("status", instrument_status, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="CNY"),
        sa.Column("lot_size", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("price_tick", sa.String(24), nullable=False, server_default="0.01"),
        sa.Column("is_st", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("listed_on", sa.Date()),
        sa.Column("delisted_on", sa.Date()),
        sa.Column("source", sa.String(40), nullable=False, server_default="SYSTEM"),
        sa.Column("source_updated_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "exchange", "symbol", name="uq_instruments_exchange_symbol"
        ),
        sa.UniqueConstraint("canonical_code"),
    )
    op.create_index(
        "ix_instruments_canonical_code",
        "instruments",
        ["canonical_code"],
        unique=True,
    )
    op.create_index("ix_instruments_name", "instruments", ["name"])
    op.create_index("ix_instruments_search", "instruments", ["symbol", "name"])

    op.create_table(
        "watchlist_items",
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
        sa.Column("status", watch_status, nullable=False),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("note", sa.Text()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "instrument_id",
            name="uq_watchlist_user_instrument",
        ),
    )
    op.create_index("ix_watchlist_items_user_id", "watchlist_items", ["user_id"])
    op.create_index(
        "ix_watchlist_items_instrument_id",
        "watchlist_items",
        ["instrument_id"],
    )
    op.create_index(
        "ix_watchlist_user_status_order",
        "watchlist_items",
        ["user_id", "status", "sort_order"],
    )

    # PostgreSQL provides a second isolation boundary in addition to every
    # service query's explicit user_id predicate.
    op.execute("ALTER TABLE watchlist_items ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE watchlist_items FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY watchlist_owner_policy ON watchlist_items
        USING (
          user_id::text = current_setting('app.current_user_id', true)
        )
        WITH CHECK (
          user_id::text = current_setting('app.current_user_id', true)
        )
        """
    )

    now = datetime.now(UTC)
    instruments = sa.table(
        "instruments",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("exchange", exchange),
        sa.column("symbol", sa.String()),
        sa.column("canonical_code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("pinyin", sa.String()),
        sa.column("security_type", security_type),
        sa.column("board", instrument_board),
        sa.column("status", instrument_status),
        sa.column("currency", sa.String()),
        sa.column("lot_size", sa.Integer()),
        sa.column("price_tick", sa.String()),
        sa.column("is_st", sa.Boolean()),
        sa.column("listed_on", sa.Date()),
        sa.column("source", sa.String()),
        sa.column("source_updated_at", sa.DateTime(timezone=True)),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        instruments,
        [
            {
                "id": "20000000-0000-0000-0000-000000000001",
                "exchange": "SSE",
                "symbol": "600519",
                "canonical_code": "600519.SH",
                "name": "贵州茅台",
                "pinyin": "guizhoumaotai gzmt",
                "security_type": "STOCK",
                "board": "MAIN",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.01",
                "is_st": False,
                "listed_on": date(2001, 8, 27),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "20000000-0000-0000-0000-000000000002",
                "exchange": "SZSE",
                "symbol": "000001",
                "canonical_code": "000001.SZ",
                "name": "平安银行",
                "pinyin": "pinganyinhang payh",
                "security_type": "STOCK",
                "board": "MAIN",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.01",
                "is_st": False,
                "listed_on": date(1991, 4, 3),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "20000000-0000-0000-0000-000000000003",
                "exchange": "SZSE",
                "symbol": "300750",
                "canonical_code": "300750.SZ",
                "name": "宁德时代",
                "pinyin": "ningdeshidai ndsd",
                "security_type": "STOCK",
                "board": "CHINEXT",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.01",
                "is_st": False,
                "listed_on": date(2018, 6, 11),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "20000000-0000-0000-0000-000000000004",
                "exchange": "SSE",
                "symbol": "688981",
                "canonical_code": "688981.SH",
                "name": "中芯国际",
                "pinyin": "zhongxinguoji zxgj",
                "security_type": "STOCK",
                "board": "STAR",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.01",
                "is_st": False,
                "listed_on": date(2020, 7, 16),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "20000000-0000-0000-0000-000000000005",
                "exchange": "SSE",
                "symbol": "510300",
                "canonical_code": "510300.SH",
                "name": "沪深300ETF",
                "pinyin": "hushen300etf hs300etf",
                "security_type": "ETF",
                "board": "MAIN",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.001",
                "is_st": False,
                "listed_on": date(2012, 5, 28),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "20000000-0000-0000-0000-000000000006",
                "exchange": "SZSE",
                "symbol": "159915",
                "canonical_code": "159915.SZ",
                "name": "创业板ETF",
                "pinyin": "chuangyebanETF cybetf",
                "security_type": "ETF",
                "board": "CHINEXT",
                "status": "LISTED",
                "currency": "CNY",
                "lot_size": 100,
                "price_tick": "0.001",
                "is_st": False,
                "listed_on": date(2011, 12, 9),
                "source": "BOOTSTRAP",
                "source_updated_at": now,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS watchlist_owner_policy ON watchlist_items")
    op.drop_table("watchlist_items")
    op.drop_table("instruments")
    for item in (
        watch_status,
        instrument_status,
        instrument_board,
        security_type,
        exchange,
    ):
        item.drop(op.get_bind(), checkfirst=True)
