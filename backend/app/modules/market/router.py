from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    AuditLog,
    DataSourceConfig,
    Instrument,
    LatestQuote,
    MarketDataUsageMonthly,
    RealtimeQuoteStatus,
    WatchlistItem,
)
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.market.realtime import (
    DEFAULT_MONTHLY_QUOTA,
    PROVIDER,
    _month_start,
    _user_dossier_ids,
    effective_quote_status,
    latest_daily_bars,
    quota_policy,
)
from app.modules.market.schemas import (
    InstrumentDetailResponse,
    InstrumentResponse,
    MarketDataStatusResponse,
    RealtimeQuoteResponse,
    WatchlistCreate,
    WatchlistItemResponse,
    WatchlistUpdate,
)

router = APIRouter(tags=["stocks"])


@router.get("/market-data/quotes", response_model=list[RealtimeQuoteResponse])
def market_quotes(
    instrument_ids: str = "",
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[RealtimeQuoteResponse]:
    set_user_context(db, context.user.id)
    if instrument_ids.strip():
        try:
            requested = list(
                dict.fromkeys(UUID(value.strip()) for value in instrument_ids.split(","))
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_INSTRUMENT_IDS", "message": "股票ID格式无效"},
            ) from exc
        if len(requested) > 100:
            raise HTTPException(
                status_code=422,
                detail={"code": "TOO_MANY_INSTRUMENTS", "message": "单次最多查询100只股票"},
            )
    else:
        requested = list(_user_dossier_ids(db, context.user.id, False))
    instruments = {
        item.id: item
        for item in db.scalars(select(Instrument).where(Instrument.id.in_(requested)))
    }
    quotes = {
        item.instrument_id: item
        for item in db.scalars(select(LatestQuote).where(LatestQuote.instrument_id.in_(requested)))
    }
    bars = latest_daily_bars(db, requested)
    now = datetime.now(UTC)
    responses: list[RealtimeQuoteResponse] = []
    for instrument_id in requested:
        instrument = instruments.get(instrument_id)
        if instrument is None:
            continue
        quote = quotes.get(instrument_id)
        bar = bars.get(instrument_id)
        status_value = (
            effective_quote_status(db, quote, now) if quote else RealtimeQuoteStatus.MISSING
        )
        use_realtime = quote is not None and status_value in {
            RealtimeQuoteStatus.LIVE,
            RealtimeQuoteStatus.CLOSED,
        }
        active_quote = quote if use_realtime else None
        latest_price = (
            active_quote.latest_price if active_quote else bar.close_price if bar else None
        )
        previous_close = bar.close_price if bar else None
        change_ratio = (
            (latest_price / previous_close) - Decimal("1")
            if latest_price is not None and previous_close
            else None
        )
        responses.append(
            RealtimeQuoteResponse(
                instrument_id=instrument.id,
                canonical_code=instrument.canonical_code,
                latest_price=latest_price,
                previous_close=previous_close,
                open_price=(
                    active_quote.open_price if active_quote else bar.open_price if bar else None
                ),
                high_price=(
                    active_quote.high_price if active_quote else bar.high_price if bar else None
                ),
                low_price=(
                    active_quote.low_price if active_quote else bar.low_price if bar else None
                ),
                change_ratio=change_ratio,
                quote_at=quote.quote_at if quote else None,
                received_at=quote.received_at if quote else None,
                market_date=bar.trade_date if bar else None,
                source=active_quote.source if active_quote else bar.source if bar else "NONE",
                status=status_value.value if quote else RealtimeQuoteStatus.MISSING.value,
                fallback=not use_realtime,
            )
        )
    return responses


@router.get("/market-data/status", response_model=MarketDataStatusResponse)
def market_data_status(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MarketDataStatusResponse:
    del context
    now = datetime.now(UTC)
    config = db.scalar(select(DataSourceConfig).where(DataSourceConfig.provider == PROVIDER))
    if config is None:
        return MarketDataStatusResponse(
            provider=PROVIDER,
            enabled=False,
            health="DISABLED",
            mode="DISABLED",
            refresh_seconds=None,
            monthly_data_cells=0,
            monthly_quota=DEFAULT_MONTHLY_QUOTA,
            usage_ratio="0",
            last_success_at=None,
            last_error=None,
        )
    usage = db.scalar(
        select(MarketDataUsageMonthly).where(
            MarketDataUsageMonthly.provider == PROVIDER,
            MarketDataUsageMonthly.month == _month_start(now.date()),
        )
    )
    cells = usage.data_cells if usage else 0
    policy = quota_policy(
        config,
        usage or MarketDataUsageMonthly(provider=PROVIDER, month=_month_start(now.date())),
    )
    return MarketDataStatusResponse(
        provider=PROVIDER,
        enabled=config.enabled,
        health=config.health.value,
        mode=str(policy["mode"]),
        refresh_seconds=policy["refresh_seconds"],
        monthly_data_cells=cells,
        monthly_quota=int(str(policy["limit"])),
        usage_ratio=format(Decimal(str(policy["ratio"])), "f"),
        last_success_at=config.last_success_at,
        last_error=config.last_error,
    )


def _version_from_if_match(if_match: str) -> int:
    raw = if_match.strip().removeprefix("W/").strip('"')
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
