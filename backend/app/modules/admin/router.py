from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.secrets import decrypt_secret, encrypt_secret
from app.db.models import (
    AuditLog,
    DataSourceConfig,
    DataSourceHealth,
    MarketDataUsageMonthly,
    MarketRuleVersion,
    MarketSyncJob,
    MarketSyncStatus,
)
from app.db.session import get_db
from app.modules.admin.schemas import (
    DataSourceResponse,
    DataSourceUpdate,
    MarketRuleResponse,
    MarketSyncCreate,
    MarketSyncJobResponse,
)
from app.modules.identity.dependencies import AuthContext, require_admin, require_csrf
from app.modules.market.providers import IFindRealtimeProvider, TushareInstrumentProvider
from app.modules.market.realtime import DEFAULT_MONTHLY_QUOTA, PROVIDER, _month_start, quota_policy
from app.workers.tasks import run_market_sync_job

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _version(if_match: str) -> int:
    try:
        return int(if_match.strip().removeprefix("W/").strip('"'))
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_VERSION", "message": "If-Match 版本号无效"},
        ) from exc


def _source_response(item: DataSourceConfig) -> DataSourceResponse:
    return DataSourceResponse.model_validate(item).model_copy(
        update={"has_secret": bool(item.encrypted_secret)}
    )


def _audit(
    db: Session,
    context: AuthContext,
    action: str,
    object_type: str,
    object_id: UUID,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=context.user.id,
            action=action,
            object_type=object_type,
            object_id=str(object_id),
            result="SUCCESS",
        )
    )


@router.get("/data-sources", response_model=list[DataSourceResponse])
def list_data_sources(db: Session = Depends(get_db)) -> list[DataSourceResponse]:
    items = db.scalars(
        select(DataSourceConfig).order_by(DataSourceConfig.category, DataSourceConfig.provider)
    ).all()
    return [_source_response(item) for item in items]


@router.put(
    "/data-sources/{source_id}",
    response_model=DataSourceResponse,
    dependencies=[Depends(require_csrf)],
)
def update_data_source(
    source_id: UUID,
    payload: DataSourceUpdate,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    context: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    item = db.get(DataSourceConfig, source_id)
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "DATA_SOURCE_NOT_FOUND", "message": "数据源不存在"},
        )
    if item.version != _version(if_match):
        raise HTTPException(
            status_code=409,
            detail={"code": "VERSION_CONFLICT", "message": "配置已更新，请刷新后重试"},
        )
    changes = payload.model_dump(exclude_unset=True)
    secret = changes.pop("secret", None)
    clear_secret = bool(changes.pop("clear_secret", False))
    for field, value in changes.items():
        setattr(item, field, value)
    if clear_secret:
        item.encrypted_secret = None
        item.secret_hint = None
    elif secret:
        item.encrypted_secret = encrypt_secret(secret)
        item.secret_hint = f"末四位 {secret[-4:]}"
    if item.enabled:
        if not item.encrypted_secret:
            raise HTTPException(
                status_code=422,
                detail={"code": "SECRET_REQUIRED", "message": "启用前必须配置访问密钥"},
            )
        if item.category.value == "AI" and (not item.base_url or not item.model):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "AI_CONFIG_INCOMPLETE",
                    "message": "AI数据源必须配置接口地址和模型",
                },
            )
        item.health = DataSourceHealth.READY
    else:
        item.health = DataSourceHealth.DISABLED
    item.last_error = None
    item.version += 1
    _audit(db, context, "admin.data_source.update", "data_source", item.id)
    db.commit()
    response.headers["ETag"] = f'"{item.version}"'
    return _source_response(item)


@router.post(
    "/data-sources/ifind/test",
    response_model=DataSourceResponse,
    dependencies=[Depends(require_csrf)],
)
def test_ifind_data_source(
    context: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    item = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == PROVIDER))
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "DATA_SOURCE_NOT_FOUND", "message": "iFinD数据源不存在"},
        )
    return test_data_source(item.id, context, db)


@router.post(
    "/data-sources/{source_id}/test",
    response_model=DataSourceResponse,
    dependencies=[Depends(require_csrf)],
)
def test_data_source(
    source_id: UUID,
    context: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    item = db.get(DataSourceConfig, source_id)
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "DATA_SOURCE_NOT_FOUND", "message": "数据源不存在"},
        )
    now = datetime.now(UTC)
    item.last_checked_at = now
    try:
        if not item.encrypted_secret:
            raise ValueError("访问密钥尚未配置")
        if item.provider == "TUSHARE":
            provider = TushareInstrumentProvider(
                decrypt_secret(item.encrypted_secret),
                endpoint=item.base_url or TushareInstrumentProvider.endpoint,
            )
            provider.post(
                {
                    "api_name": "trade_cal",
                    "token": provider.token,
                    "params": {
                        "exchange": "SSE",
                        "start_date": now.strftime("%Y%m%d"),
                        "end_date": now.strftime("%Y%m%d"),
                    },
                    "fields": "exchange,cal_date,is_open",
                }
            )
        elif item.provider == PROVIDER:
            ifind_provider = IFindRealtimeProvider(
                decrypt_secret(item.encrypted_secret),
                endpoint=item.base_url or IFindRealtimeProvider.endpoint,
            )
            ifind_provider.ping()
        elif not item.base_url or not item.model:
            raise ValueError("AI接口地址或模型尚未配置")
        item.health = DataSourceHealth.READY
        item.last_success_at = now
        item.last_error = None
    except Exception as exc:
        item.health = DataSourceHealth.ERROR
        item.last_error = str(exc)[:2000]
    _audit(db, context, "admin.data_source.test", "data_source", item.id)
    db.commit()
    return _source_response(item)


@router.get("/market-data/usage")
def market_data_usage(db: Session = Depends(get_db)) -> dict[str, object]:
    now = datetime.now(UTC)
    source = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == PROVIDER))
    if source is None:
        return {
            "provider": PROVIDER,
            "month": _month_start(now.date()).isoformat(),
            "data_cells": 0,
            "request_count": 0,
            "monthly_quota": DEFAULT_MONTHLY_QUOTA,
            "usage_ratio": "0",
            "mode": "DISABLED",
        }
    row = db.scalar(
        select(MarketDataUsageMonthly).where(
            MarketDataUsageMonthly.provider == PROVIDER,
            MarketDataUsageMonthly.month == _month_start(now.date()),
        )
    )
    cells = row.data_cells if row else 0
    policy = quota_policy(
        source,
        row or MarketDataUsageMonthly(provider=PROVIDER, month=_month_start(now.date())),
    )
    return {
        "provider": PROVIDER,
        "month": _month_start(now.date()).isoformat(),
        "data_cells": cells,
        "request_count": row.request_count if row else 0,
        "monthly_quota": policy["limit"],
        "usage_ratio": format(Decimal(str(policy["ratio"])), "f"),
        "mode": policy["mode"],
        "last_requested_at": row.last_requested_at.isoformat()
        if row and row.last_requested_at
        else None,
    }


@router.get("/market-sync-jobs", response_model=list[MarketSyncJobResponse])
def list_market_sync_jobs(
    db: Session = Depends(get_db),
) -> list[MarketSyncJob]:
    return list(
        db.scalars(select(MarketSyncJob).order_by(MarketSyncJob.created_at.desc()).limit(50)).all()
    )


@router.post(
    "/market-sync-jobs",
    response_model=MarketSyncJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_csrf)],
)
def create_market_sync_job(
    payload: MarketSyncCreate,
    context: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MarketSyncJob:
    source = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == "TUSHARE"))
    if source is None or not source.enabled or not source.encrypted_secret:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "TUSHARE_NOT_READY",
                "message": "请先启用并配置 Tushare 数据源",
            },
        )
    job = MarketSyncJob(
        id=uuid4(),
        requested_by_user_id=context.user.id,
        provider="TUSHARE",
        kind=payload.kind,
        status=MarketSyncStatus.PENDING,
        start_date=payload.start_date,
        end_date=payload.end_date,
        requested_params=(
            {"canonical_code": payload.canonical_code}
            if payload.canonical_code
            else {"benchmark_code": payload.benchmark_code}
            if payload.benchmark_code
            else {}
        ),
    )
    db.add(job)
    _audit(db, context, "admin.market_sync.create", "market_sync_job", job.id)
    db.commit()
    run_market_sync_job.delay(str(job.id))
    return job


@router.get("/market-rules", response_model=list[MarketRuleResponse])
def list_market_rules(db: Session = Depends(get_db)) -> list[MarketRuleVersion]:
    return list(
        db.scalars(
            select(MarketRuleVersion).order_by(
                MarketRuleVersion.exchange,
                MarketRuleVersion.board,
                MarketRuleVersion.security_type,
                MarketRuleVersion.effective_from.desc(),
            )
        ).all()
    )
