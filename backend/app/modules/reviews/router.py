from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    ActionPlanVersion,
    Instrument,
    InvestmentMemoryNote,
    InvestmentMemoryNoteStatus,
    InvestmentMemoryNoteVersion,
    JudgmentVersion,
    PlanTrigger,
    PreActionConfirmation,
    TimelineEntry,
    Trade,
    TradeResultAnnotation,
    TradeReversal,
    TradeSide,
    ValuationVersion,
)
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.reviews.results import (
    BENCHMARK_CODE,
    BENCHMARK_NAME,
    build_process_evidence,
    build_trade_result,
    load_owned_trade,
    load_process_context,
    load_result_context,
    summarize_trade_results,
)
from app.modules.reviews.schemas import (
    EvidenceLink,
    MemoryNoteResponse,
    MemoryNoteVersionResponse,
    MemoryNoteWrite,
    TimelineListResponse,
    TimelineResponse,
    TradeEvidenceResponse,
    TradeResultListResponse,
    TradeResultResponse,
    TradeResultSummaryResponse,
    TradeTagsResponse,
    TradeTagsUpdate,
)
from app.modules.reviews.timeline import rebuild_timeline

router = APIRouter(tags=["trade-result-evidence"])

TIMELINE_SOURCE_LABELS = {
    "JUDGMENT_VERSION": "正式判断",
    "VALUATION_VERSION": "正式估值",
    "PLAN_VERSION": "行动计划",
    "TRIGGER": "计划触发",
    "CONFIRMATION": "投前确认",
    "TRADE": "买卖成交",
    "TRADE_REVERSAL": "成交冲正",
    "COMPANY_ACTION": "公司行动",
    "CYCLE_OPEN": "投资周期开始",
    "CYCLE_CLOSE": "投资周期结束",
    "MEMORY_NOTE": "手写记录",
}

TIMELINE_GROUP_SOURCES = {
    "MEMORY": {"MEMORY_NOTE"},
    "RESEARCH": {"JUDGMENT_VERSION", "VALUATION_VERSION"},
    "PLAN": {"PLAN_VERSION", "TRIGGER", "CONFIRMATION"},
    "TRADE": {"TRADE", "TRADE_REVERSAL", "COMPANY_ACTION"},
    "CYCLE": {"CYCLE_OPEN", "CYCLE_CLOSE"},
}


def _filtered_trades_query(
    user_id: UUID,
    account_id: UUID | None,
    instrument_id: UUID | None,
    side: TradeSide | None,
    date_from: date | None,
    date_to: date | None,
    tag: str | None,
    *,
    include_reversed: bool,
) -> Any:
    query = select(Trade).options(joinedload(Trade.instrument)).where(Trade.user_id == user_id)
    if account_id:
        query = query.where(Trade.account_id == account_id)
    if instrument_id:
        query = query.where(Trade.instrument_id == instrument_id)
    if side:
        query = query.where(Trade.side == side)
    if date_from:
        query = query.where(Trade.trade_date >= date_from)
    if date_to:
        query = query.where(Trade.trade_date <= date_to)
    if tag:
        query = query.join(
            TradeResultAnnotation,
            (TradeResultAnnotation.trade_id == Trade.id)
            & (TradeResultAnnotation.user_id == user_id),
        ).where(TradeResultAnnotation.tags.contains([tag.strip()]))
    if not include_reversed:
        query = query.where(
            ~exists(
                select(TradeReversal.id).where(
                    TradeReversal.user_id == user_id,
                    TradeReversal.trade_id == Trade.id,
                )
            )
        )
    return query


def _version(value: str) -> int:
    try:
        return int(value.strip().removeprefix("W/").strip('"'))
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_VERSION", "message": "If-Match版本号无效"},
        ) from exc


@router.get("/trade-results", response_model=TradeResultListResponse)
def list_trade_results(
    account_id: UUID | None = None,
    instrument_id: UUID | None = None,
    side: TradeSide | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    tag: str | None = Query(default=None, max_length=20),
    include_reversed: bool = False,
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TradeResultListResponse:
    set_user_context(db, context.user.id)
    query = _filtered_trades_query(
        context.user.id,
        account_id,
        instrument_id,
        side,
        date_from,
        date_to,
        tag,
        include_reversed=include_reversed,
    )
    trades = list(
        db.scalars(
            query.order_by(Trade.executed_at.desc(), Trade.id.desc())
            .offset(cursor)
            .limit(limit + 1)
        )
    )
    has_more = len(trades) > limit
    page = trades[:limit]
    result_context = load_result_context(db, context.user.id, page)
    items = [
        TradeResultResponse.model_validate(build_trade_result(item, result_context))
        for item in page
    ]
    return TradeResultListResponse(
        benchmark={"code": BENCHMARK_CODE, "name": BENCHMARK_NAME},
        items=items,
        next_cursor=str(cursor + limit) if has_more else None,
    )


@router.get("/trade-results/summary", response_model=TradeResultSummaryResponse)
def trade_result_summary(
    window_days: int = Query(default=90),
    account_id: UUID | None = None,
    instrument_id: UUID | None = None,
    side: TradeSide | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    tag: str | None = Query(default=None, max_length=20),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TradeResultSummaryResponse:
    if window_days not in (30, 90):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_WINDOW", "message": "统计周期只支持30天或90天"},
        )
    set_user_context(db, context.user.id)
    effective_to = date_to or date.today()
    effective_from = date_from or effective_to - timedelta(days=window_days - 1)
    trades = list(
        db.scalars(
            _filtered_trades_query(
                context.user.id,
                account_id,
                instrument_id,
                side,
                effective_from,
                effective_to,
                tag,
                include_reversed=False,
            ).order_by(Trade.executed_at.desc(), Trade.id.desc())
        )
    )
    result_context = load_result_context(db, context.user.id, trades)
    process_context = load_process_context(db, context.user.id, trades)
    summary = summarize_trade_results(trades, result_context, process_context)
    return TradeResultSummaryResponse.model_validate(
        {
            "benchmark": {"code": BENCHMARK_CODE, "name": BENCHMARK_NAME},
            "period": {
                "mode": "CUSTOM" if date_from or date_to else "WINDOW",
                "window_days": window_days,
                "date_from": effective_from,
                "date_to": effective_to,
            },
            **summary,
        }
    )


@router.get(
    "/trade-results/{trade_id}/evidence",
    response_model=TradeEvidenceResponse,
)
def get_trade_evidence(
    trade_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TradeEvidenceResponse:
    set_user_context(db, context.user.id)
    trade = load_owned_trade(db, context.user.id, trade_id)
    if trade is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "TRADE_NOT_FOUND", "message": "未找到成交记录"},
        )
    result_context = load_result_context(db, context.user.id, [trade])
    process_context = load_process_context(db, context.user.id, [trade])
    process_evidence = build_process_evidence(trade, process_context)
    links: list[EvidenceLink] = []
    if trade.confirmation_id:
        confirmation = db.scalar(
            select(PreActionConfirmation).where(
                PreActionConfirmation.user_id == context.user.id,
                PreActionConfirmation.id == trade.confirmation_id,
            )
        )
        if confirmation:
            links.append(
                EvidenceLink(
                    kind="CONFIRMATION",
                    id=confirmation.id,
                    label=f"投前确认：{confirmation.decision.value}",
                    occurred_at=confirmation.created_at,
                )
            )
            trigger = db.scalar(
                select(PlanTrigger).where(
                    PlanTrigger.user_id == context.user.id,
                    PlanTrigger.id == confirmation.trigger_id,
                )
            )
            if trigger:
                links.append(
                    EvidenceLink(
                        kind="TRIGGER",
                        id=trigger.id,
                        label="行动计划触发",
                        occurred_at=trigger.triggered_at,
                    )
                )
                plan_version = db.scalar(
                    select(ActionPlanVersion).where(
                        ActionPlanVersion.user_id == context.user.id,
                        ActionPlanVersion.id == trigger.plan_version_id,
                    )
                )
                if plan_version:
                    links.append(
                        EvidenceLink(
                            kind="PLAN_VERSION",
                            id=plan_version.id,
                            label=f"{plan_version.action.value}计划 v{plan_version.version_no}",
                            occurred_at=plan_version.created_at,
                        )
                    )
    judgment = db.scalar(
        select(JudgmentVersion)
        .where(
            JudgmentVersion.user_id == context.user.id,
            JudgmentVersion.instrument_id == trade.instrument_id,
            JudgmentVersion.created_at <= trade.executed_at,
        )
        .order_by(JudgmentVersion.created_at.desc())
        .limit(1)
    )
    if judgment:
        links.append(
            EvidenceLink(
                kind="JUDGMENT_VERSION",
                id=judgment.id,
                label=f"判断 v{judgment.version_no}",
                occurred_at=judgment.created_at,
            )
        )
    valuation = db.scalar(
        select(ValuationVersion)
        .where(
            ValuationVersion.user_id == context.user.id,
            ValuationVersion.instrument_id == trade.instrument_id,
            ValuationVersion.created_at <= trade.executed_at,
        )
        .order_by(ValuationVersion.created_at.desc())
        .limit(1)
    )
    if valuation:
        links.append(
            EvidenceLink(
                kind="VALUATION_VERSION",
                id=valuation.id,
                label=f"三档估值 v{valuation.version_no}",
                occurred_at=valuation.created_at,
            )
        )
    cycle_id = result_context.cycle_ids.get(trade.id)
    if cycle_id:
        links.append(EvidenceLink(kind="INVESTMENT_CYCLE", id=cycle_id, label="投资周期"))
    return TradeEvidenceResponse(
        benchmark={"code": BENCHMARK_CODE, "name": BENCHMARK_NAME},
        result=TradeResultResponse.model_validate(build_trade_result(trade, result_context)),
        formulas={
            "horizon_return": "目标交易日收盘价 / 成交价 - 1",
            "benchmark_return": "目标交易日指数收盘价 / 成交日指数收盘价 - 1",
            "excess_return": "股票同期收益 - 中证500同期收益",
            "buy_drawdown": "观察窗口最低价 / 成交价 - 1",
            "sell_path": "观察窗口最高价或最低价 / 成交价 - 1",
        },
        data_sources={
            "stock": sorted(
                {
                    bar.source
                    for bar in result_context.stock_bars.get(trade.instrument_id, {}).values()
                }
            ),
            "benchmark": sorted({bar.source for bar in result_context.benchmark_bars.values()}),
            "trade": [trade.source.value],
        },
        links=links,
        process_evidence=process_evidence,
    )


@router.put(
    "/trade-results/{trade_id}/tags",
    response_model=TradeTagsResponse,
    dependencies=[Depends(require_csrf)],
)
def update_trade_tags(
    trade_id: UUID,
    payload: TradeTagsUpdate,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TradeTagsResponse:
    set_user_context(db, context.user.id)
    if load_owned_trade(db, context.user.id, trade_id) is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "TRADE_NOT_FOUND", "message": "未找到成交记录"},
        )
    retry = db.scalar(
        select(TradeResultAnnotation).where(
            TradeResultAnnotation.user_id == context.user.id,
            TradeResultAnnotation.last_idempotency_key == idempotency_key,
        )
    )
    if retry:
        if retry.trade_id != trade_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={"code": "IDEMPOTENCY_KEY_REUSED", "message": "幂等键已用于其他成交"},
            )
        response.headers["ETag"] = f'"{retry.version}"'
        return TradeTagsResponse(
            trade_id=retry.trade_id,
            tags=retry.tags,
            version=retry.version,
            updated_at=retry.updated_at,
        )
    expected = _version(if_match)
    annotation = db.scalar(
        select(TradeResultAnnotation).where(
            TradeResultAnnotation.user_id == context.user.id,
            TradeResultAnnotation.trade_id == trade_id,
        )
    )
    if annotation is None:
        if expected != 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_CONFLICT", "message": "标签版本已变化"},
            )
        annotation = TradeResultAnnotation(
            user_id=context.user.id,
            trade_id=trade_id,
            tags=payload.tags,
            version=1,
            last_idempotency_key=idempotency_key,
        )
        db.add(annotation)
    else:
        if annotation.version != expected:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "标签已在其他页面更新",
                    "latest_version": annotation.version,
                },
            )
        annotation.tags = payload.tags
        annotation.version += 1
        annotation.last_idempotency_key = idempotency_key
    db.commit()
    db.refresh(annotation)
    response.headers["ETag"] = f'"{annotation.version}"'
    return TradeTagsResponse(
        trade_id=annotation.trade_id,
        tags=annotation.tags,
        version=annotation.version,
        updated_at=annotation.updated_at,
    )


def _memory_title(body: str) -> str:
    first_line = next((line.strip() for line in body.splitlines() if line.strip()), "")
    return first_line[:80]


def _memory_response(
    note: InvestmentMemoryNote, version: InvestmentMemoryNoteVersion
) -> MemoryNoteResponse:
    return MemoryNoteResponse(
        id=note.id,
        instrument_id=note.instrument_id,
        status=note.status.value,
        version=note.current_version,
        archived_at=note.archived_at,
        current=MemoryNoteVersionResponse.model_validate(version),
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def _current_memory_version(
    db: Session, user_id: UUID, note: InvestmentMemoryNote
) -> InvestmentMemoryNoteVersion:
    version = db.scalar(
        select(InvestmentMemoryNoteVersion).where(
            InvestmentMemoryNoteVersion.user_id == user_id,
            InvestmentMemoryNoteVersion.note_id == note.id,
            InvestmentMemoryNoteVersion.version_no == note.current_version,
        )
    )
    if version is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "MEMORY_VERSION_MISSING", "message": "记录版本不存在"},
        )
    return version


@router.get("/timeline", response_model=TimelineListResponse)
def list_timeline(
    instrument_id: UUID | None = None,
    cycle_id: UUID | None = None,
    source_group: str | None = Query(default=None),
    note_kind: str | None = Query(default=None),
    tag: str | None = Query(default=None, max_length=20),
    q: str | None = Query(default=None, max_length=100),
    include_archived: bool = False,
    sort: str = Query(default="desc", pattern="^(asc|desc)$"),
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TimelineListResponse:
    set_user_context(db, context.user.id)
    rebuild_timeline(db, context.user.id)
    db.commit()
    query = select(TimelineEntry).where(TimelineEntry.user_id == context.user.id)
    if instrument_id:
        query = query.where(TimelineEntry.instrument_id == instrument_id)
    if cycle_id:
        query = query.where(TimelineEntry.cycle_id == cycle_id)
    if source_group and source_group != "ALL":
        sources = TIMELINE_GROUP_SOURCES.get(source_group.upper())
        if sources is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_TIMELINE_GROUP", "message": "时间线分组无效"},
            )
        query = query.where(TimelineEntry.source_type.in_(sources))
    order = TimelineEntry.occurred_at.asc() if sort == "asc" else TimelineEntry.occurred_at.desc()
    rows = list(db.scalars(query.order_by(order, TimelineEntry.id)))
    note_ids = [row.source_id for row in rows if row.source_type == "MEMORY_NOTE"]
    notes = (
        {
            note.id: note
            for note in db.scalars(
                select(InvestmentMemoryNote).where(
                    InvestmentMemoryNote.user_id == context.user.id,
                    InvestmentMemoryNote.id.in_(note_ids),
                )
            )
        }
        if note_ids
        else {}
    )
    versions = (
        {
            (version.note_id, version.version_no): version
            for version in db.scalars(
                select(InvestmentMemoryNoteVersion).where(
                    InvestmentMemoryNoteVersion.user_id == context.user.id,
                    InvestmentMemoryNoteVersion.note_id.in_(note_ids),
                )
            )
        }
        if note_ids
        else {}
    )
    items: list[TimelineResponse] = []
    for row in rows:
        note = notes.get(row.source_id) if row.source_type == "MEMORY_NOTE" else None
        version = versions.get((note.id, note.current_version)) if note else None
        if note:
            if note.status == InvestmentMemoryNoteStatus.ARCHIVED and not include_archived:
                continue
            if note_kind and (version is None or version.kind.value != note_kind.upper()):
                continue
            if tag and (version is None or tag.strip() not in version.tags):
                continue
        elif note_kind or tag:
            continue
        if q:
            searchable = (
                f"{version.title} {version.body}" if version else f"{row.title} {row.summary or ''}"
            )
            if q.strip().casefold() not in searchable.casefold():
                continue
        items.append(
            TimelineResponse(
                id=row.id,
                instrument_id=row.instrument_id,
                cycle_id=row.cycle_id,
                source_type=row.source_type,
                source_id=row.source_id,
                occurred_at=version.occurred_at if version else row.occurred_at,
                title=version.title if version else row.title,
                summary=version.body if version else row.summary,
                source_label=TIMELINE_SOURCE_LABELS.get(row.source_type, "系统记录"),
                note_kind=version.kind if version else None,
                tags=version.tags if version else [],
                editable=note is not None,
                version=note.current_version if note else None,
                archived=note.status == InvestmentMemoryNoteStatus.ARCHIVED if note else False,
            )
        )
    page = items[cursor : cursor + limit]
    next_cursor = cursor + limit if cursor + limit < len(items) else None
    return TimelineListResponse(items=page, next_cursor=next_cursor)


@router.post(
    "/stocks/{instrument_id}/memory-notes",
    response_model=MemoryNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_memory_note(
    instrument_id: UUID,
    payload: MemoryNoteWrite,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> MemoryNoteResponse:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(InvestmentMemoryNote).where(
            InvestmentMemoryNote.user_id == context.user.id,
            InvestmentMemoryNote.creation_idempotency_key == idempotency_key,
        )
    )
    if existing:
        return _memory_response(existing, _current_memory_version(db, context.user.id, existing))
    if db.scalar(select(Instrument.id).where(Instrument.id == instrument_id)) is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "未找到股票"},
        )
    now = datetime.now(UTC)
    note = InvestmentMemoryNote(
        user_id=context.user.id,
        instrument_id=instrument_id,
        creation_idempotency_key=idempotency_key,
        last_idempotency_key=idempotency_key,
        created_at=now,
        updated_at=now,
    )
    db.add(note)
    db.flush()
    version = InvestmentMemoryNoteVersion(
        note_id=note.id,
        user_id=context.user.id,
        version_no=1,
        kind=payload.kind,
        title=_memory_title(payload.body),
        body=payload.body,
        tags=payload.tags,
        occurred_at=payload.occurred_at,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(version)
    db.commit()
    db.refresh(note)
    return _memory_response(note, version)


@router.put("/memory-notes/{note_id}", response_model=MemoryNoteResponse)
def update_memory_note(
    note_id: UUID,
    payload: MemoryNoteWrite,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> MemoryNoteResponse:
    set_user_context(db, context.user.id)
    note = db.scalar(
        select(InvestmentMemoryNote).where(
            InvestmentMemoryNote.id == note_id,
            InvestmentMemoryNote.user_id == context.user.id,
        )
    )
    if note is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMORY_NOTE_NOT_FOUND", "message": "未找到记录"},
        )
    if note.last_idempotency_key == idempotency_key:
        current = _current_memory_version(db, context.user.id, note)
        response.headers["ETag"] = f'"{note.current_version}"'
        return _memory_response(note, current)
    expected = _version(if_match)
    if expected != note.current_version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "记录已在其他位置更新",
                "latest_version": note.current_version,
            },
        )
    now = datetime.now(UTC)
    note.current_version += 1
    note.last_idempotency_key = idempotency_key
    note.updated_at = now
    version = InvestmentMemoryNoteVersion(
        note_id=note.id,
        user_id=context.user.id,
        version_no=note.current_version,
        kind=payload.kind,
        title=_memory_title(payload.body),
        body=payload.body,
        tags=payload.tags,
        occurred_at=payload.occurred_at,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(version)
    db.commit()
    response.headers["ETag"] = f'"{note.current_version}"'
    return _memory_response(note, version)


@router.post("/memory-notes/{note_id}/archive", response_model=MemoryNoteResponse)
def archive_memory_note(
    note_id: UUID,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
) -> MemoryNoteResponse:
    set_user_context(db, context.user.id)
    note = db.scalar(
        select(InvestmentMemoryNote).where(
            InvestmentMemoryNote.id == note_id,
            InvestmentMemoryNote.user_id == context.user.id,
        )
    )
    if note is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMORY_NOTE_NOT_FOUND", "message": "未找到记录"},
        )
    if note.last_idempotency_key != idempotency_key:
        expected = _version(if_match)
        if expected != note.current_version:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail={
                    "code": "VERSION_CONFLICT",
                    "message": "记录已在其他位置更新",
                    "latest_version": note.current_version,
                },
            )
        note.status = InvestmentMemoryNoteStatus.ARCHIVED
        note.archived_at = datetime.now(UTC)
        note.updated_at = note.archived_at
        note.last_idempotency_key = idempotency_key
        db.commit()
    current = _current_memory_version(db, context.user.id, note)
    response.headers["ETag"] = f'"{note.current_version}"'
    return _memory_response(note, current)


@router.get("/memory-notes/{note_id}/versions", response_model=list[MemoryNoteVersionResponse])
def list_memory_note_versions(
    note_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[InvestmentMemoryNoteVersion]:
    set_user_context(db, context.user.id)
    owned = db.scalar(
        select(InvestmentMemoryNote.id).where(
            InvestmentMemoryNote.id == note_id,
            InvestmentMemoryNote.user_id == context.user.id,
        )
    )
    if owned is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "MEMORY_NOTE_NOT_FOUND", "message": "未找到记录"},
        )
    return list(
        db.scalars(
            select(InvestmentMemoryNoteVersion)
            .where(
                InvestmentMemoryNoteVersion.note_id == note_id,
                InvestmentMemoryNoteVersion.user_id == context.user.id,
            )
            .order_by(InvestmentMemoryNoteVersion.version_no.desc())
        )
    )
