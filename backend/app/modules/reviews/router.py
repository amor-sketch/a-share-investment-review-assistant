from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    CycleTradeLink,
    InvestmentCycle,
    InvestmentCycleStatus,
    InvestmentReview,
    InvestmentReviewVersion,
    ReviewStatus,
    TimelineEntry,
)
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.reviews.schemas import (
    CycleResponse,
    CycleTradeResponse,
    ReviewDraftInput,
    ReviewPublishInput,
    ReviewResponse,
    TimelineResponse,
)
from app.modules.reviews.timeline import rebuild_timeline

router = APIRouter(tags=["reviews"])


def _if_match(value: str) -> int:
    try:
        return int(value.strip().removeprefix("W/").strip('"'))
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_VERSION", "message": "If-Match 版本号无效"},
        ) from exc


def _cycle(db: Session, user_id: UUID, cycle_id: UUID) -> InvestmentCycle:
    cycle = db.scalar(
        select(InvestmentCycle)
        .options(joinedload(InvestmentCycle.instrument))
        .where(InvestmentCycle.user_id == user_id, InvestmentCycle.id == cycle_id)
    )
    if cycle is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "INVESTMENT_NOT_FOUND", "message": "投资周期不存在"},
        )
    return cycle


def _review(db: Session, user_id: UUID, cycle_id: UUID) -> InvestmentReview | None:
    return db.scalar(
        select(InvestmentReview)
        .execution_options(populate_existing=True)
        .where(
            InvestmentReview.user_id == user_id,
            InvestmentReview.cycle_id == cycle_id,
        )
    )


def _review_response(
    db: Session,
    review: InvestmentReview,
) -> ReviewResponse:
    versions = list(
        db.scalars(
            select(InvestmentReviewVersion)
            .where(InvestmentReviewVersion.review_id == review.id)
            .order_by(InvestmentReviewVersion.version_no)
        ).all()
    )
    return ReviewResponse.model_validate(review).model_copy(update={"versions": versions})


def _cycle_response(
    db: Session,
    cycle: InvestmentCycle,
) -> CycleResponse:
    links = db.scalars(
        select(CycleTradeLink)
        .where(CycleTradeLink.cycle_id == cycle.id)
        .order_by(CycleTradeLink.executed_at)
    ).all()
    review = _review(db, cycle.user_id, cycle.id)
    return CycleResponse(
        id=cycle.id,
        account_id=cycle.account_id,
        instrument_id=cycle.instrument_id,
        cycle_no=cycle.cycle_no,
        status=cycle.status,
        opened_at=cycle.opened_at,
        closed_at=cycle.closed_at,
        opening_trade_id=cycle.opening_trade_id,
        closing_trade_id=cycle.closing_trade_id,
        invested_cost=cycle.invested_cost,
        realized_pnl=cycle.realized_pnl,
        dividend_income=cycle.dividend_income,
        version=cycle.version,
        instrument=cycle.instrument,
        trades=[
            CycleTradeResponse(trade_id=item.trade_id, executed_at=item.executed_at)
            for item in links
        ],
        review=_review_response(db, review) if review else None,
    )


@router.get("/investments", response_model=list[CycleResponse])
def list_investments(
    cycle_status: InvestmentCycleStatus | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[CycleResponse]:
    set_user_context(db, context.user.id)
    query = (
        select(InvestmentCycle)
        .options(joinedload(InvestmentCycle.instrument))
        .where(InvestmentCycle.user_id == context.user.id)
    )
    if cycle_status:
        query = query.where(InvestmentCycle.status == cycle_status)
    else:
        query = query.where(InvestmentCycle.status != InvestmentCycleStatus.VOID)
    cycles = db.scalars(query.order_by(InvestmentCycle.opened_at.desc())).all()
    return [_cycle_response(db, cycle) for cycle in cycles]


@router.get("/investments/{cycle_id}", response_model=CycleResponse)
def get_investment(
    cycle_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> CycleResponse:
    set_user_context(db, context.user.id)
    return _cycle_response(db, _cycle(db, context.user.id, cycle_id))


@router.get(
    "/investments/{cycle_id}/review",
    response_model=ReviewResponse | None,
)
def get_review(
    cycle_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ReviewResponse | None:
    set_user_context(db, context.user.id)
    _cycle(db, context.user.id, cycle_id)
    review = _review(db, context.user.id, cycle_id)
    return _review_response(db, review) if review else None


@router.put(
    "/investments/{cycle_id}/review/draft",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def save_review_draft(
    cycle_id: UUID,
    payload: ReviewDraftInput,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    set_user_context(db, context.user.id)
    cycle = _cycle(db, context.user.id, cycle_id)
    if cycle.status is not InvestmentCycleStatus.CLOSED:
        raise HTTPException(
            status_code=409,
            detail={"code": "CYCLE_NOT_CLOSED", "message": "清仓后才能填写复盘"},
        )
    expected = _if_match(if_match)
    review = _review(db, context.user.id, cycle_id)
    if review is None:
        if expected != 0:
            raise HTTPException(
                status_code=409,
                detail={"code": "VERSION_CONFLICT", "message": "复盘草稿版本已变化"},
            )
        review = InvestmentReview(
            user_id=context.user.id,
            cycle_id=cycle.id,
            **payload.model_dump(),
        )
        db.add(review)
    else:
        if review.draft_version != expected:
            raise HTTPException(
                status_code=409,
                detail={"code": "VERSION_CONFLICT", "message": "复盘草稿已在其他页面更新"},
            )
        for field, value in payload.model_dump().items():
            setattr(review, field, value)
        review.draft_version += 1
        review.status = ReviewStatus.DRAFT
    db.commit()
    response.headers["ETag"] = f'"{review.draft_version}"'
    return _review_response(db, review)


@router.post(
    "/investments/{cycle_id}/review/publish",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def publish_review(
    cycle_id: UUID,
    payload: ReviewPublishInput,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    set_user_context(db, context.user.id)
    _cycle(db, context.user.id, cycle_id)
    review = _review(db, context.user.id, cycle_id)
    if review is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "REVIEW_NOT_FOUND", "message": "请先保存复盘草稿"},
        )
    existing = db.scalar(
        select(InvestmentReviewVersion).where(
            InvestmentReviewVersion.user_id == context.user.id,
            InvestmentReviewVersion.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return _review_response(db, review)
    if review.draft_version != _if_match(if_match):
        raise HTTPException(
            status_code=409,
            detail={"code": "VERSION_CONFLICT", "message": "复盘草稿已变化"},
        )
    if review.last_published_draft_version == review.draft_version:
        raise HTTPException(
            status_code=409,
            detail={"code": "NO_DRAFT_CHANGES", "message": "正式复盘后尚无新修改"},
        )
    if review.published_version_count and not payload.change_reason:
        raise HTTPException(
            status_code=422,
            detail={"code": "CHANGE_REASON_REQUIRED", "message": "修改正式复盘必须填写原因"},
        )
    if (
        review.plan_adherence is None
        or not review.outcome_summary.strip()
        or not review.lessons.strip()
    ):
        raise HTTPException(
            status_code=422,
            detail={"code": "REVIEW_INCOMPLETE", "message": "请填写执行评分、结果和经验"},
        )
    version = InvestmentReviewVersion(
        user_id=context.user.id,
        review_id=review.id,
        cycle_id=cycle_id,
        version_no=review.published_version_count + 1,
        plan_adherence=review.plan_adherence,
        outcome_summary=review.outcome_summary,
        what_worked=review.what_worked,
        what_failed=review.what_failed,
        lessons=review.lessons,
        next_rules=review.next_rules,
        change_reason=payload.change_reason,
        idempotency_key=idempotency_key,
    )
    db.add(version)
    review.published_version_count += 1
    review.last_published_draft_version = review.draft_version
    review.status = ReviewStatus.PUBLISHED
    db.flush()
    rebuild_timeline(db, context.user.id)
    db.commit()
    response.headers["ETag"] = f'"{review.draft_version}"'
    return _review_response(db, review)


@router.get("/timeline", response_model=list[TimelineResponse])
def list_timeline(
    instrument_id: UUID | None = None,
    cycle_id: UUID | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[TimelineEntry]:
    set_user_context(db, context.user.id)
    rebuild_timeline(db, context.user.id)
    db.commit()
    query = select(TimelineEntry).where(TimelineEntry.user_id == context.user.id)
    if instrument_id:
        query = query.where(TimelineEntry.instrument_id == instrument_id)
    if cycle_id:
        query = query.where(TimelineEntry.cycle_id == cycle_id)
    return list(db.scalars(query.order_by(TimelineEntry.occurred_at.desc())).all())
