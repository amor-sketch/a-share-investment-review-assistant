from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.db.models import AuditLog, Instrument, WatchlistItem
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.market.schemas import (
    InstrumentDetailResponse,
    InstrumentResponse,
    WatchlistCreate,
    WatchlistItemResponse,
    WatchlistUpdate,
)

router = APIRouter(tags=["stocks"])


def _version_from_if_match(if_match: str) -> int:
    raw = if_match.strip().removeprefix('W/').strip('"')
    try:
        return int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_VERSION", "message": "If-Match 版本号无效"},
        ) from exc


def _audit(db: Session, context: AuthContext, action: str, item_id: UUID) -> None:
    db.add(
        AuditLog(
            actor_user_id=context.user.id,
            action=action,
            object_type="watchlist_item",
            object_id=str(item_id),
            result="SUCCESS",
        )
    )


@router.get("/stocks/search", response_model=list[InstrumentResponse])
def search_stocks(
    q: str = "",
    limit: int = 12,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[Instrument]:
    del context
    normalized = q.strip().lower()
    bounded_limit = min(max(limit, 1), 30)
    query = select(Instrument)
    if normalized:
        contains = f"%{normalized}%"
        prefix = f"{normalized}%"
        query = query.where(
            or_(
                func.lower(Instrument.symbol).like(contains),
                func.lower(Instrument.canonical_code).like(contains),
                func.lower(Instrument.name).like(contains),
                func.lower(Instrument.pinyin).like(contains),
            )
        ).order_by(
            case(
                (func.lower(Instrument.symbol) == normalized, 0),
                (func.lower(Instrument.canonical_code) == normalized, 0),
                (func.lower(Instrument.symbol).like(prefix), 1),
                (func.lower(Instrument.pinyin).like(prefix), 2),
                else_=3,
            ),
            Instrument.symbol,
        )
    else:
        query = query.order_by(Instrument.symbol)
    return list(db.scalars(query.limit(bounded_limit)).all())


@router.get("/stocks/{instrument_id}", response_model=InstrumentDetailResponse)
def get_stock(
    instrument_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> InstrumentDetailResponse:
    instrument = db.get(Instrument, instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    set_user_context(db, context.user.id)
    item = db.scalar(
        select(WatchlistItem)
        .options(joinedload(WatchlistItem.instrument))
        .where(
            WatchlistItem.user_id == context.user.id,
            WatchlistItem.instrument_id == instrument_id,
        )
    )
    data = InstrumentResponse.model_validate(instrument).model_dump()
    return InstrumentDetailResponse(
        **data,
        watchlist=WatchlistItemResponse.model_validate(item) if item else None,
    )


@router.get("/watchlist", response_model=list[WatchlistItemResponse])
def list_watchlist(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[WatchlistItem]:
    set_user_context(db, context.user.id)
    return list(
        db.scalars(
            select(WatchlistItem)
            .options(joinedload(WatchlistItem.instrument))
            .where(WatchlistItem.user_id == context.user.id)
            .order_by(
                WatchlistItem.sort_order,
                WatchlistItem.updated_at.desc(),
            )
        ).all()
    )


@router.post(
    "/watchlist",
    response_model=WatchlistItemResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def add_to_watchlist(
    payload: WatchlistCreate,
    response: Response,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WatchlistItem:
    instrument = db.get(Instrument, payload.instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    set_user_context(db, context.user.id)
    item = WatchlistItem(
        user_id=context.user.id,
        instrument_id=instrument.id,
        status=payload.status,
        tags=payload.tags,
        note=payload.note,
        instrument=instrument,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "WATCHLIST_EXISTS", "message": "该股票已在自选中"},
        ) from exc
    _audit(db, context, "watchlist.add", item.id)
    db.commit()
    response.headers["ETag"] = f'"{item.version}"'
    return item


@router.patch(
    "/watchlist/{item_id}",
    response_model=WatchlistItemResponse,
    dependencies=[Depends(require_csrf)],
)
def update_watchlist(
    item_id: UUID,
    payload: WatchlistUpdate,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WatchlistItem:
    expected_version = _version_from_if_match(if_match)
    set_user_context(db, context.user.id)
    item = db.scalar(
        select(WatchlistItem)
        .options(joinedload(WatchlistItem.instrument))
        .where(
            WatchlistItem.id == item_id,
            WatchlistItem.user_id == context.user.id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WATCHLIST_NOT_FOUND", "message": "自选记录不存在"},
        )
    if item.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "内容已在其他页面更新，请刷新后重试",
            },
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    item.version += 1
    _audit(db, context, "watchlist.update", item.id)
    db.commit()
    response.headers["ETag"] = f'"{item.version}"'
    return item


@router.delete(
    "/watchlist/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def remove_from_watchlist(
    item_id: UUID,
    if_match: str = Header(alias="If-Match"),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Response:
    expected_version = _version_from_if_match(if_match)
    set_user_context(db, context.user.id)
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.id == item_id,
            WatchlistItem.user_id == context.user.id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WATCHLIST_NOT_FOUND", "message": "自选记录不存在"},
        )
    if item.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "内容已在其他页面更新，请刷新后重试",
            },
        )
    _audit(db, context, "watchlist.remove", item.id)
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
