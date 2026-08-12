from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.secrets import decrypt_secret
from app.db.models import (
    Account,
    BenchmarkDailyBar,
    DailyBar,
    DataSourceConfig,
    DataSourceHealth,
    Exchange,
    Instrument,
    MarketSyncJob,
    MarketSyncKind,
    MarketSyncStatus,
    TradingCalendarDay,
)
from app.modules.market.providers import (
    BenchmarkBarRecord,
    CalendarRecord,
    DailyBarRecord,
    InstrumentRecord,
    TushareInstrumentProvider,
)


def sync_instruments(
    db: Session,
    records: Sequence[InstrumentRecord],
    source: str,
) -> int:
    now = datetime.now(UTC)
    for record in records:
        values = {
            **record.__dict__,
            "source": source,
            "source_updated_at": now,
            "updated_at": now,
        }
        statement = insert(Instrument).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=[Instrument.canonical_code],
            set_={
                key: value
                for key, value in values.items()
                if key not in {"canonical_code", "created_at"}
            }
            | {"version": Instrument.version + 1},
        )
        db.execute(statement)
    db.commit()
    return len(records)


def sync_calendar(
    db: Session,
    records: Sequence[CalendarRecord],
    source: str,
) -> int:
    now = datetime.now(UTC)
    for record in records:
        values = {
            **record.__dict__,
            "source": source,
            "source_updated_at": now,
        }
        statement = insert(TradingCalendarDay).values(**values)
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_trading_calendar_day",
                set_={
                    "is_open": statement.excluded.is_open,
                    "previous_open_date": statement.excluded.previous_open_date,
                    "source": source,
                    "source_updated_at": now,
                },
            )
        )
    return len(records)


def sync_daily_bars(
    db: Session,
    records: Sequence[DailyBarRecord],
    source: str,
) -> tuple[int, int]:
    instruments = {
        item.canonical_code: item.id
        for item in db.scalars(
            select(Instrument).where(
                Instrument.canonical_code.in_([record.canonical_code for record in records])
            )
        ).all()
    }
    now = datetime.now(UTC)
    written = 0
    skipped = 0
    for record in records:
        instrument_id = instruments.get(record.canonical_code)
        if instrument_id is None:
            skipped += 1
            continue
        values = {
            key: value for key, value in record.__dict__.items() if key != "canonical_code"
        } | {
            "instrument_id": instrument_id,
            "source": source,
            "source_updated_at": now,
        }
        statement = insert(DailyBar).values(**values)
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_daily_bar",
                set_={
                    key: value
                    for key, value in values.items()
                    if key not in {"instrument_id", "trade_date"}
                },
            )
        )
        written += 1
    return written, skipped


def sync_benchmark_bars(
    db: Session,
    records: Sequence[BenchmarkBarRecord],
    source: str,
) -> int:
    now = datetime.now(UTC)
    for record in records:
        values = record.__dict__ | {"source": source, "source_updated_at": now}
        statement = insert(BenchmarkDailyBar).values(**values)
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_benchmark_daily_bar",
                set_={
                    key: value
                    for key, value in values.items()
                    if key not in {"benchmark_code", "trade_date"}
                },
            )
        )
    return len(records)


def execute_market_sync(db: Session, job_id: UUID) -> MarketSyncJob:
    job = db.get(MarketSyncJob, job_id)
    if job is None:
        raise ValueError("市场同步任务不存在")
    config = db.scalar(
        select(DataSourceConfig).where(
            DataSourceConfig.provider == job.provider,
            DataSourceConfig.enabled.is_(True),
        )
    )
    if config is None or not config.encrypted_secret:
        job.status = MarketSyncStatus.FAILED
        job.error_message = "数据源未启用或令牌未配置"
        job.completed_at = datetime.now(UTC)
        db.commit()
        return job
    job.status = MarketSyncStatus.RUNNING
    job.started_at = datetime.now(UTC)
    job.error_message = None
    db.commit()
    try:
        provider = TushareInstrumentProvider(
            decrypt_secret(config.encrypted_secret),
            endpoint=config.base_url,
        )
        if job.kind is MarketSyncKind.INSTRUMENTS:
            count = sync_instruments(db, provider.fetch(), "TUSHARE")
            counts = {"instruments": count}
        elif job.kind is MarketSyncKind.CALENDAR:
            if job.start_date is None or job.end_date is None:
                raise ValueError("交易日历同步必须指定起止日期")
            count = 0
            for venue in (Exchange.SSE, Exchange.SZSE):
                count += sync_calendar(
                    db,
                    provider.fetch_calendar(venue, job.start_date, job.end_date),
                    "TUSHARE",
                )
            projection_count = _refresh_account_projections(db)
            counts = {
                "calendar_days": count,
                "account_projections": projection_count,
            }
        else:
            if job.start_date is None or job.end_date is None:
                raise ValueError("日线同步必须指定起止日期")
            benchmark_code = job.requested_params.get("benchmark_code")
            if benchmark_code:
                benchmark_records = provider.fetch_benchmark_bars(
                    str(benchmark_code), job.start_date, job.end_date
                )
                written = sync_benchmark_bars(db, benchmark_records, "TUSHARE")
                counts = {"benchmark_daily_bars": written}
            else:
                records = provider.fetch_daily_bars(
                    start_date=job.start_date,
                    end_date=job.end_date,
                    canonical_code=(
                        str(job.requested_params["canonical_code"])
                        if job.requested_params.get("canonical_code")
                        else None
                    ),
                )
                written, skipped = sync_daily_bars(db, records, "TUSHARE")
                counts = {"daily_bars": written, "unknown_instruments": skipped}
        job.status = MarketSyncStatus.SUCCEEDED
        job.result_counts = counts
        job.completed_at = datetime.now(UTC)
        config.health = DataSourceHealth.READY
        config.last_success_at = job.completed_at
        config.last_checked_at = job.completed_at
        config.last_error = None
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.get(MarketSyncJob, job_id)
        config = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == "TUSHARE"))
        assert job is not None
        job.status = MarketSyncStatus.FAILED
        job.error_message = str(exc)[:2000]
        job.completed_at = datetime.now(UTC)
        if config:
            config.health = DataSourceHealth.ERROR
            config.last_checked_at = job.completed_at
            config.last_error = job.error_message
        db.commit()
    return job


def _refresh_account_projections(db: Session) -> int:
    # Calendar changes can move a lot's T+1 sellable date. Rebuild projections
    # from immutable facts under each account owner's explicit RLS context.
    from app.modules.identity.dependencies import set_user_context
    from app.modules.portfolio.service import rebuild_account

    accounts = db.scalars(select(Account).order_by(Account.user_id, Account.id)).all()
    for account in accounts:
        set_user_context(db, account.user_id)
        rebuild_account(db, account.user_id, account.id)
    return len(accounts)
