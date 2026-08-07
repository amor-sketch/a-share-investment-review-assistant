import hashlib
import re
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.object_storage import ObjectStorage, get_object_storage
from app.db.models import (
    Account,
    ImportedTradeFingerprint,
    ImportJob,
    ImportRow,
    ImportRowStatus,
    ImportStatus,
    Instrument,
)
from app.db.session import get_db
from app.domain.market_rules import MarketRuleViolation
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.imports.parser import (
    CsvImportError,
    ParsedCsv,
    auto_mapping,
    inspect_csv_bytes,
    parse_csv_bytes,
)
from app.modules.imports.schemas import (
    ImportJobResponse,
    ImportMappingInput,
    ImportRowResponse,
)
from app.modules.imports.service import confirm_import

router = APIRouter(prefix="/imports", tags=["imports"])


def _job(db: Session, user_id: UUID, job_id: UUID) -> ImportJob:
    job = db.scalar(
        select(ImportJob).where(ImportJob.user_id == user_id, ImportJob.id == job_id)
    )
    if job is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "IMPORT_NOT_FOUND", "message": "导入任务不存在"},
        )
    return job


def _response(db: Session, job: ImportJob) -> ImportJobResponse:
    rows = db.scalars(
        select(ImportRow)
        .where(ImportRow.job_id == job.id)
        .order_by(ImportRow.row_no)
        .limit(500)
    ).all()
    return ImportJobResponse.model_validate(job).model_copy(
        update={"rows": [ImportRowResponse.model_validate(row) for row in rows]}
    )


def _instrument(
    db: Session,
    code: str,
) -> Instrument | None:
    normalized = code.strip().upper()
    symbol = normalized.split(".")[0]
    return db.scalar(
        select(Instrument).where(
            or_(
                Instrument.canonical_code == normalized,
                Instrument.symbol == symbol,
            )
        )
    )


def _stage_rows(
    db: Session,
    job: ImportJob,
    parsed: ParsedCsv,
) -> None:
    db.execute(delete(ImportRow).where(ImportRow.job_id == job.id))
    existing = set(
        db.scalars(
            select(ImportedTradeFingerprint.fingerprint).where(
                ImportedTradeFingerprint.user_id == job.user_id,
                ImportedTradeFingerprint.account_id == job.account_id,
            )
        ).all()
    )
    seen: set[str] = set()
    counts = {status: 0 for status in ImportRowStatus}
    for parsed_row in parsed.rows:
        normalized = dict(parsed_row.normalized)
        fingerprint = parsed_row.fingerprint
        error = parsed_row.error
        row_status = ImportRowStatus.VALID
        if error:
            row_status = ImportRowStatus.ERROR
        elif fingerprint in existing or fingerprint in seen:
            row_status = ImportRowStatus.DUPLICATE
            error = "该成交已在本账户导入或在本文件中重复"
        else:
            instrument = _instrument(db, normalized["code"])
            if instrument is None:
                row_status = ImportRowStatus.ERROR
                error = "证券代码不在当前A股证券主数据中"
            else:
                normalized["instrument_id"] = str(instrument.id)
                normalized["canonical_code"] = instrument.canonical_code
        if fingerprint:
            seen.add(fingerprint)
        counts[row_status] += 1
        db.add(
            ImportRow(
                user_id=job.user_id,
                job_id=job.id,
                row_no=parsed_row.row_no,
                raw_data=parsed_row.raw,
                normalized_data=normalized,
                fingerprint=fingerprint,
                status=row_status,
                error_message=error,
            )
        )
    job.column_mapping = parsed.mapping
    job.total_rows = len(parsed.rows)
    job.valid_rows = counts[ImportRowStatus.VALID]
    job.duplicate_rows = counts[ImportRowStatus.DUPLICATE]
    job.error_rows = counts[ImportRowStatus.ERROR]
    job.imported_rows = 0
    job.status = ImportStatus.PREVIEWED
    job.error_summary = (
        f"{job.error_rows} 行需要修正" if job.error_rows else None
    )


@router.post(
    "",
    response_model=ImportJobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_import(
    account_id: UUID = Form(),
    file: UploadFile = File(),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
) -> ImportJobResponse:
    set_user_context(db, context.user.id)
    account = db.scalar(
        select(Account).where(
            Account.user_id == context.user.id,
            Account.id == account_id,
        )
    )
    if account is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "ACCOUNT_NOT_FOUND", "message": "账户不存在"},
        )
    existing = db.scalar(
        select(ImportJob).where(
            ImportJob.user_id == context.user.id,
            ImportJob.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return _response(db, existing)
    filename = re.sub(r"[^0-9A-Za-z._\-\u4e00-\u9fff]", "_", file.filename or "trades.csv")
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=422,
            detail={"code": "CSV_REQUIRED", "message": "请选择CSV文件"},
        )
    content = await file.read(5 * 1024 * 1024 + 1)
    try:
        source_headers, _ = inspect_csv_bytes(content)
    except CsvImportError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "CSV_INVALID", "message": str(exc)},
        ) from exc
    job_id = uuid4()
    digest = hashlib.sha256(content).hexdigest()
    storage_key = f"users/{context.user.id}/imports/{job_id}/{digest}.csv"
    try:
        storage.put_private(storage_key, content, "text/csv")
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "STORAGE_UNAVAILABLE", "message": "文件存储暂时不可用"},
        ) from exc
    job = ImportJob(
        id=job_id,
        user_id=context.user.id,
        account_id=account.id,
        filename=filename,
        content_sha256=digest,
        storage_key=storage_key,
        status=ImportStatus.UPLOADED,
        source_headers=source_headers,
        column_mapping=auto_mapping(source_headers),
        idempotency_key=idempotency_key,
    )
    db.add(job)
    db.flush()
    try:
        parsed = parse_csv_bytes(content)
        _stage_rows(db, job, parsed)
    except CsvImportError as exc:
        job.error_summary = str(exc)
    db.commit()
    return _response(db, job)


@router.post(
    "/{job_id}/preview",
    response_model=ImportJobResponse,
    dependencies=[Depends(require_csrf)],
)
def remap_preview(
    job_id: UUID,
    payload: ImportMappingInput,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_object_storage),
) -> ImportJobResponse:
    set_user_context(db, context.user.id)
    job = _job(db, context.user.id, job_id)
    if job.status in (ImportStatus.CONFIRMED, ImportStatus.COMPLETED):
        raise HTTPException(
            status_code=409,
            detail={"code": "IMPORT_ALREADY_CONFIRMED", "message": "已确认任务不能重新映射"},
        )
    try:
        parsed = parse_csv_bytes(storage.get(job.storage_key), payload.mapping)
    except CsvImportError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "CSV_INVALID", "message": str(exc)},
        ) from exc
    _stage_rows(db, job, parsed)
    db.commit()
    return _response(db, job)


@router.get("", response_model=list[ImportJobResponse])
def list_imports(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[ImportJobResponse]:
    set_user_context(db, context.user.id)
    jobs = db.scalars(
        select(ImportJob)
        .where(ImportJob.user_id == context.user.id)
        .order_by(ImportJob.created_at.desc())
    ).all()
    return [_response(db, job) for job in jobs]


@router.get("/{job_id}", response_model=ImportJobResponse)
def get_import(
    job_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    set_user_context(db, context.user.id)
    return _response(db, _job(db, context.user.id, job_id))


@router.post(
    "/{job_id}/confirm",
    response_model=ImportJobResponse,
    dependencies=[Depends(require_csrf)],
)
def confirm_import_job(
    job_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    del idempotency_key
    set_user_context(db, context.user.id)
    job = _job(db, context.user.id, job_id)
    if job.status is ImportStatus.COMPLETED:
        return _response(db, job)
    if job.status is not ImportStatus.PREVIEWED:
        raise HTTPException(
            status_code=409,
            detail={"code": "IMPORT_NOT_READY", "message": "请先完成预检"},
        )
    account = db.scalar(
        select(Account).where(
            Account.user_id == context.user.id,
            Account.id == job.account_id,
        )
    )
    assert account is not None
    job.status = ImportStatus.CONFIRMED
    try:
        confirm_import(db, user=context.user, account=account, job=job)
        db.commit()
    except MarketRuleViolation as exc:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return _response(db, job)
