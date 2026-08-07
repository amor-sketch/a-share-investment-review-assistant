"""create versioned market data, rule and AI gateway records

Revision ID: 0007_market_rules_and_ai
Revises: 0006_imports_notifications
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_market_rules_and_ai"
down_revision: str | None = "0006_imports_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

data_source_category = postgresql.ENUM(
    "MARKET", "AI", name="data_source_category", create_type=False
)
data_source_health = postgresql.ENUM(
    "DISABLED", "READY", "ERROR", name="data_source_health", create_type=False
)
market_sync_kind = postgresql.ENUM(
    "INSTRUMENTS", "CALENDAR", "DAILY_BARS",
    name="market_sync_kind",
    create_type=False,
)
market_sync_status = postgresql.ENUM(
    "PENDING", "RUNNING", "SUCCEEDED", "FAILED",
    name="market_sync_status",
    create_type=False,
)
listing_stage = postgresql.ENUM(
    "INITIAL", "NORMAL", name="listing_stage", create_type=False
)
ai_generation_status = postgresql.ENUM(
    "DRAFT", "CONFIRMED", "REJECTED",
    name="ai_generation_status",
    create_type=False,
)
exchange = postgresql.ENUM("SSE", "SZSE", name="exchange", create_type=False)
security_type = postgresql.ENUM(
    "STOCK", "ETF", name="security_type", create_type=False
)
instrument_board = postgresql.ENUM(
    "MAIN", "CHINEXT", "STAR", name="instrument_board", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    for item in (
        data_source_category,
        data_source_health,
        market_sync_kind,
        market_sync_status,
        listing_stage,
        ai_generation_status,
    ):
        item.create(bind, checkfirst=True)

    op.create_table(
        "data_source_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("category", data_source_category, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("base_url", sa.String(1000)),
        sa.Column("model", sa.String(240)),
        sa.Column("encrypted_secret", sa.Text()),
        sa.Column("secret_hint", sa.String(32)),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "health",
            data_source_health,
            nullable=False,
            server_default="DISABLED",
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", name="uq_data_source_provider"),
    )
    op.create_index(
        "ix_data_source_category_enabled",
        "data_source_configs",
        ["category", "enabled"],
    )

    op.create_table(
        "market_sync_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("kind", market_sync_kind, nullable=False),
        sa.Column("status", market_sync_status, nullable=False),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column(
            "requested_params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "result_counts",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_market_sync_jobs_requested_by_user_id",
        "market_sync_jobs",
        ["requested_by_user_id"],
    )
    op.create_index(
        "ix_market_sync_jobs_created", "market_sync_jobs", ["created_at"]
    )

    op.create_table(
        "trading_calendar_days",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("exchange", exchange, nullable=False),
        sa.Column("calendar_date", sa.Date(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("previous_open_date", sa.Date()),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "exchange", "calendar_date", name="uq_trading_calendar_day"
        ),
    )
    op.create_index(
        "ix_trading_calendar_open",
        "trading_calendar_days",
        ["exchange", "is_open", "calendar_date"],
    )

    op.create_table(
        "daily_bars",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "instrument_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("instruments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("high_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("low_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("close_price", sa.Numeric(20, 6), nullable=False),
        sa.Column("previous_close", sa.Numeric(20, 6), nullable=False),
        sa.Column("volume_lots", sa.Numeric(24, 4), nullable=False),
        sa.Column("amount_thousand_cny", sa.Numeric(24, 4), nullable=False),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("instrument_id", "trade_date", name="uq_daily_bar"),
    )
    op.create_index("ix_daily_bars_instrument_id", "daily_bars", ["instrument_id"])
    op.create_index(
        "ix_daily_bars_trade_date", "daily_bars", ["trade_date", "instrument_id"]
    )

    op.create_table(
        "market_rule_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("exchange", exchange, nullable=False),
        sa.Column("board", instrument_board, nullable=False),
        sa.Column("security_type", security_type, nullable=False),
        sa.Column("risk_warning", sa.Boolean(), nullable=False),
        sa.Column("listing_stage", listing_stage, nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date()),
        sa.Column("settlement_cycle", sa.Integer(), nullable=False),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("price_tick", sa.Numeric(12, 6), nullable=False),
        sa.Column("price_limit_ratio", sa.Numeric(12, 8)),
        sa.Column(
            "initial_stage_open_days", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "sessions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("source_name", sa.String(240), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "exchange",
            "board",
            "security_type",
            "risk_warning",
            "listing_stage",
            "effective_from",
            name="uq_market_rule_version",
        ),
    )
    op.create_index(
        "ix_market_rule_lookup",
        "market_rule_versions",
        ["exchange", "board", "security_type", "effective_from"],
    )

    op.create_table(
        "ai_generations",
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
            sa.ForeignKey("instruments.id", ondelete="SET NULL"),
        ),
        sa.Column("purpose", sa.String(120), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("model", sa.String(240), nullable=False),
        sa.Column("model_version", sa.String(240)),
        sa.Column("knowledge_cutoff", sa.Date()),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "input_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "output",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "sources",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "citations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("status", ai_generation_status, nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("rejected_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_ai_generation_idempotency"
        ),
    )
    op.create_index("ix_ai_generations_user_id", "ai_generations", ["user_id"])
    op.create_index(
        "ix_ai_generations_instrument_id", "ai_generations", ["instrument_id"]
    )
    op.create_index(
        "ix_ai_generations_user_created",
        "ai_generations",
        ["user_id", "created_at"],
    )
    op.execute("ALTER TABLE ai_generations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_generations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY ai_generation_owner_policy ON ai_generations
        USING (user_id::text = current_setting('app.current_user_id', true))
        WITH CHECK (user_id::text = current_setting('app.current_user_id', true))
        """
    )

    now = datetime.now(UTC)
    sources = sa.table(
        "data_source_configs",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("provider", sa.String()),
        sa.column("category", data_source_category),
        sa.column("enabled", sa.Boolean()),
        sa.column("base_url", sa.String()),
        sa.column("model", sa.String()),
        sa.column("config", postgresql.JSONB()),
        sa.column("health", data_source_health),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        sources,
        [
            {
                "id": "71000000-0000-0000-0000-000000000001",
                "provider": "TUSHARE",
                "category": "MARKET",
                "enabled": False,
                "base_url": "https://api.tushare.pro",
                "model": None,
                "config": {},
                "health": "DISABLED",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "71000000-0000-0000-0000-000000000002",
                "provider": "AI_OPENAI_COMPATIBLE",
                "category": "AI",
                "enabled": False,
                "base_url": None,
                "model": None,
                "config": {"protocol": "openai-compatible"},
                "health": "DISABLED",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )
    source_sse = (
        "https://www.sse.com.cn/lawandrules/sselawsrules2025/"
        "fund/trading/c/c_20260424_10817739.shtml"
    )
    source_szse = (
        "https://docs.static.szse.cn/www/lawrules/rule/trade/current/"
        "W020260424690713155663.pdf"
    )
    sessions = [
        {"start": "09:30", "end": "11:30"},
        {"start": "13:00", "end": "15:00"},
    ]
    rules = sa.table(
        "market_rule_versions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("exchange", exchange),
        sa.column("board", instrument_board),
        sa.column("security_type", security_type),
        sa.column("risk_warning", sa.Boolean()),
        sa.column("listing_stage", listing_stage),
        sa.column("effective_from", sa.Date()),
        sa.column("effective_until", sa.Date()),
        sa.column("settlement_cycle", sa.Integer()),
        sa.column("lot_size", sa.Integer()),
        sa.column("price_tick", sa.Numeric()),
        sa.column("price_limit_ratio", sa.Numeric()),
        sa.column("initial_stage_open_days", sa.Integer()),
        sa.column("sessions", postgresql.JSONB()),
        sa.column("source_name", sa.String()),
        sa.column("source_url", sa.String()),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    rows: list[dict[str, object]] = []
    sequence = 1
    for venue, source in (("SSE", source_sse), ("SZSE", source_szse)):
        for board in ("MAIN", "CHINEXT", "STAR"):
            if board == "CHINEXT" and venue != "SZSE":
                continue
            if board == "STAR" and venue != "SSE":
                continue
            normal_limit = "0.20" if board in {"CHINEXT", "STAR"} else "0.10"
            for risk_warning in (False, True):
                # Before the 2026 rule revision, main-board risk-warning
                # stocks used 5%; ChiNext/STAR remained at 20%.
                previous_limit = (
                    "0.05" if board == "MAIN" and risk_warning else normal_limit
                )
                rows.append(
                    {
                        "id": f"70000000-0000-0000-0000-{sequence:012d}",
                        "exchange": venue,
                        "board": board,
                        "security_type": "STOCK",
                        "risk_warning": risk_warning,
                        "listing_stage": "NORMAL",
                        "effective_from": date(2023, 4, 10),
                        "effective_until": date(2026, 7, 5),
                        "settlement_cycle": 1,
                        "lot_size": 100,
                        "price_tick": "0.01",
                        "price_limit_ratio": previous_limit,
                        "initial_stage_open_days": 0,
                        "sessions": sessions,
                        "source_name": "证券交易所交易规则",
                        "source_url": source,
                        "version": 1,
                        "created_at": now,
                    }
                )
                sequence += 1
                rows.append(
                    {
                        "id": f"70000000-0000-0000-0000-{sequence:012d}",
                        "exchange": venue,
                        "board": board,
                        "security_type": "STOCK",
                        "risk_warning": risk_warning,
                        "listing_stage": "NORMAL",
                        "effective_from": date(2026, 7, 6),
                        "effective_until": None,
                        "settlement_cycle": 1,
                        "lot_size": 100,
                        "price_tick": "0.01",
                        "price_limit_ratio": normal_limit,
                        "initial_stage_open_days": 0,
                        "sessions": sessions,
                        "source_name": "证券交易所交易规则（2026年修订）",
                        "source_url": source,
                        "version": 2,
                        "created_at": now,
                    }
                )
                sequence += 1
            rows.append(
                {
                    "id": f"70000000-0000-0000-0000-{sequence:012d}",
                    "exchange": venue,
                    "board": board,
                    "security_type": "STOCK",
                    "risk_warning": False,
                    "listing_stage": "INITIAL",
                    "effective_from": date(2023, 4, 10),
                    "effective_until": None,
                    "settlement_cycle": 1,
                    "lot_size": 100,
                    "price_tick": "0.01",
                    "price_limit_ratio": None,
                    "initial_stage_open_days": 5,
                    "sessions": sessions,
                    "source_name": "首次公开发行上市初期交易规则",
                    "source_url": source,
                    "version": 1,
                    "created_at": now,
                }
            )
            sequence += 1
            rows.append(
                {
                    "id": f"70000000-0000-0000-0000-{sequence:012d}",
                    "exchange": venue,
                    "board": board,
                    "security_type": "ETF",
                    "risk_warning": False,
                    "listing_stage": "NORMAL",
                    "effective_from": date(2023, 4, 10),
                    "effective_until": None,
                    "settlement_cycle": 1,
                    "lot_size": 100,
                    "price_tick": "0.001",
                    # Individual ETF limits vary with the tracked assets.
                    # Null means the recorder does not invent a limit.
                    "price_limit_ratio": None,
                    "initial_stage_open_days": 0,
                    "sessions": sessions,
                    "source_name": "证券交易所基金交易规则",
                    "source_url": source,
                    "version": 1,
                    "created_at": now,
                }
            )
            sequence += 1
    op.bulk_insert(rules, rows)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS ai_generation_owner_policy ON ai_generations")
    for table in (
        "ai_generations",
        "market_rule_versions",
        "daily_bars",
        "trading_calendar_days",
        "market_sync_jobs",
        "data_source_configs",
    ):
        op.drop_table(table)
    for item in (
        ai_generation_status,
        listing_stage,
        market_sync_status,
        market_sync_kind,
        data_source_health,
        data_source_category,
    ):
        item.drop(op.get_bind(), checkfirst=True)
