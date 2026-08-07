from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.secrets import decrypt_secret, encrypt_secret
from app.db.models import (
    Account,
    AuditLog,
    BrokerConnection,
    BrokerConnectionStatus,
    BrokerSyncJob,
    BrokerSyncStatus,
)
from app.db.session import get_db
from app.modules.brokers.providers import (
    GenericReadOnlyBrokerAdapter,
    ReadOnlyBrokerAdapter,
    validate_public_https_url,
)
from app.modules.brokers.schemas import (
    BrokerConnectionCreate,
    BrokerConnectionResponse,
    BrokerConnectionUpdate,
    BrokerSyncJobResponse,
    ConnectionTestResponse,
)
from app.modules.brokers.service import sync_trades
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)

router = APIRouter(prefix="/broker-connections", tags=["broker-connections"])


def _connection(db: Session, user_id: UUID, connection_id: UUID) -> BrokerConnection:
    item = db.scalar(
        select(BrokerConnection).where(
            BrokerConnection.user_id == user_id,
            BrokerConnection.id == connection_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="券商连接不存在")
    return item


def _adapter(item: BrokerConnection) -> ReadOnlyBrokerAdapter:
    return GenericReadOnlyBrokerAdapter(
        item.base_url,
        decrypt_secret(item.encrypted_credentials),
    )


def _audit(db: Session, user_id: UUID, action: str, object_id: UUID, result: str) -> None:
    db.add(
        AuditLog(
            actor_user_id=user_id,
            action=action,
            object_type="broker_connection",
            object_id=str(object_id),
            result=result,
        )
    )


@router.get("", response_model=list[BrokerConnectionResponse])
def list_connections(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BrokerConnection]:
    set_user_context(db, context.user.id)
    return list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == context.user.id)
            .order_by(BrokerConnection.created_at)
        ).all()
    )


@router.post(
    "",
    response_model=BrokerConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_connection(
    payload: BrokerConnectionCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BrokerConnection:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(BrokerConnection).where(
            BrokerConnection.user_id == context.user.id,
            BrokerConnection.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing
    account = db.scalar(
        select(Account).where(
            Account.user_id == context.user.id,
            Account.id == payload.account_id,
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="账户不存在")
    try:
        base_url = validate_public_https_url(str(payload.base_url))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item = BrokerConnection(
        user_id=context.user.id,
        account_id=account.id,
        provider="GENERIC_READ_ONLY",
        display_name=payload.display_name,
        base_url=base_url,
        encrypted_credentials=encrypt_secret(payload.access_token),
        credential_hint=f"…{payload.access_token[-4:]}",
        idempotency_key=idempotency_key,
    )
    db.add(item)
    db.flush()
    _audit(db, context.user.id, "broker.create", item.id, "SUCCESS")
    db.commit()
    db.refresh(item)
    return item


@router.put(
    "/{connection_id}",
    response_model=BrokerConnectionResponse,
    dependencies=[Depends(require_csrf)],
)
def update_connection(
    connection_id: UUID,
    payload: BrokerConnectionUpdate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BrokerConnection:
    set_user_context(db, context.user.id)
    item = _connection(db, context.user.id, connection_id)
    if item.version != payload.version:
        raise HTTPException(status_code=409, detail="连接已被其他操作更新")
    try:
        item.base_url = validate_public_https_url(str(payload.base_url))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item.display_name = payload.display_name
    if payload.access_token:
        item.encrypted_credentials = encrypt_secret(payload.access_token)
        item.credential_hint = f"…{payload.access_token[-4:]}"
    item.status = BrokerConnectionStatus.DISCONNECTED
    item.version += 1
    _audit(db, context.user.id, "broker.update", item.id, "SUCCESS")
    db.commit()
    db.refresh(item)
    return item


@router.post(
    "/{connection_id}/test",
    response_model=ConnectionTestResponse,
    dependencies=[Depends(require_csrf)],
)
def test_connection(
    connection_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ConnectionTestResponse:
    set_user_context(db, context.user.id)
    item = _connection(db, context.user.id, connection_id)
    try:
        _adapter(item).test_connection()
        item.status = BrokerConnectionStatus.ACTIVE
        item.last_error = None
        result = ConnectionTestResponse(ok=True, message="只读连接验证成功")
    except Exception as exc:
        item.status = BrokerConnectionStatus.ERROR
        item.last_error = str(exc)[:2000]
        result = ConnectionTestResponse(ok=False, message="只读连接验证失败")
    item.last_checked_at = datetime.now(UTC)
    _audit(db, context.user.id, "broker.test", item.id, "SUCCESS" if result.ok else "FAILED")
    db.commit()
    return result


@router.post(
    "/{connection_id}/sync",
    response_model=BrokerSyncJobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def sync_connection(
    connection_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BrokerSyncJob:
    set_user_context(db, context.user.id)
    item = _connection(db, context.user.id, connection_id)
    existing = db.scalar(
        select(BrokerSyncJob).where(
            BrokerSyncJob.user_id == context.user.id,
            BrokerSyncJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing
    if item.status is not BrokerConnectionStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="请先通过只读连接验证")
    job = BrokerSyncJob(
        user_id=context.user.id,
        connection_id=item.id,
        idempotency_key=idempotency_key,
        status=BrokerSyncStatus.RUNNING,
    )
    db.add(job)
    db.flush()
    try:
        sync_trades(db, connection=item, job=job, adapter=_adapter(item))
        job.status = BrokerSyncStatus.SUCCEEDED
        _audit(db, context.user.id, "broker.sync", item.id, "SUCCESS")
        db.commit()
    except Exception as exc:
        db.rollback()
        set_user_context(db, context.user.id)
        item = _connection(db, context.user.id, connection_id)
        item.status = BrokerConnectionStatus.ERROR
        item.last_error = str(exc)[:2000]
        job = BrokerSyncJob(
            user_id=context.user.id,
            connection_id=item.id,
            idempotency_key=idempotency_key,
            status=BrokerSyncStatus.FAILED,
            error_message=str(exc)[:2000],
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
        )
        db.add(job)
        db.flush()
        _audit(db, context.user.id, "broker.sync", item.id, "FAILED")
        db.commit()
    db.refresh(job)
    return job


@router.get("/{connection_id}/sync-jobs", response_model=list[BrokerSyncJobResponse])
def list_sync_jobs(
    connection_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BrokerSyncJob]:
    set_user_context(db, context.user.id)
    item = _connection(db, context.user.id, connection_id)
    return list(
        db.scalars(
            select(BrokerSyncJob)
            .where(
                BrokerSyncJob.user_id == context.user.id,
                BrokerSyncJob.connection_id == item.id,
            )
            .order_by(BrokerSyncJob.created_at.desc())
        ).all()
    )
