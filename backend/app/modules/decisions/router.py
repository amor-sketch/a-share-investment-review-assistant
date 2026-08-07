from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.models import (
    ActionPlan,
    ActionPlanVersion,
    AuditLog,
    ConfirmationDecision,
    Instrument,
    InvestmentCycle,
    InvestmentCycleStatus,
    InvestmentReview,
    Judgment,
    JudgmentVersion,
    PlanStatus,
    PlanTrigger,
    PlanVersionStatus,
    PreActionConfirmation,
    ReviewTask,
    ReviewTaskStatus,
    TriggerKind,
    TriggerSource,
    TriggerStatus,
)
from app.db.session import get_db
from app.modules.decisions.schemas import (
    ConfirmationInput,
    ConfirmationResponse,
    JudgmentDraftInput,
    JudgmentPublishInput,
    JudgmentResponse,
    PlanResponse,
    PlanVersionInput,
    ReviewTaskResponse,
    TodayResponse,
    TriggerInput,
    TriggerResponse,
)
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)

router = APIRouter(tags=["decisions"])


def _version_from_if_match(if_match: str) -> int:
    raw = if_match.strip().removeprefix("W/").strip('"')
    try:
        return int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_VERSION", "message": "If-Match 版本号无效"},
        ) from exc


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


def _get_instrument(db: Session, instrument_id: UUID) -> Instrument:
    instrument = db.get(Instrument, instrument_id)
    if instrument is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    return instrument


def _get_judgment(db: Session, user_id: UUID, instrument_id: UUID) -> Judgment | None:
    return db.scalar(
        select(Judgment)
        .execution_options(populate_existing=True)
        .options(selectinload(Judgment.versions))
        .where(
            Judgment.user_id == user_id,
            Judgment.instrument_id == instrument_id,
        )
    )


def _get_plan(db: Session, user_id: UUID, plan_id: UUID) -> ActionPlan | None:
    return db.scalar(
        select(ActionPlan)
        .execution_options(populate_existing=True)
        .options(
            selectinload(ActionPlan.versions),
            joinedload(ActionPlan.instrument),
        )
        .where(ActionPlan.user_id == user_id, ActionPlan.id == plan_id)
    )


def _plan_response(plan: ActionPlan) -> PlanResponse:
    current = next(
        version for version in plan.versions if version.version_no == plan.current_version
    )
    return PlanResponse(
        id=plan.id,
        instrument_id=plan.instrument_id,
        status=plan.status,
        current_version=plan.current_version,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        current=current,
        versions=list(reversed(plan.versions)),
    )


def _trigger_query(
    user_id: UUID, trigger_id: UUID | None = None
) -> Select[tuple[PlanTrigger]]:
    query = (
        select(PlanTrigger)
        .options(
            joinedload(PlanTrigger.instrument),
            joinedload(PlanTrigger.plan_version),
        )
        .where(PlanTrigger.user_id == user_id)
    )
    return query.where(PlanTrigger.id == trigger_id) if trigger_id else query


@router.get(
    "/stocks/{instrument_id}/judgment",
    response_model=JudgmentResponse | None,
)
def get_judgment(
    instrument_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Judgment | None:
    _get_instrument(db, instrument_id)
    set_user_context(db, context.user.id)
    return _get_judgment(db, context.user.id, instrument_id)


@router.put(
    "/stocks/{instrument_id}/judgment/draft",
    response_model=JudgmentResponse,
    dependencies=[Depends(require_csrf)],
)
def save_judgment_draft(
    instrument_id: UUID,
    payload: JudgmentDraftInput,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Judgment:
    expected_version = _version_from_if_match(if_match)
    _get_instrument(db, instrument_id)
    set_user_context(db, context.user.id)
    judgment = _get_judgment(db, context.user.id, instrument_id)
    if judgment is None:
        if expected_version != 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_CONFLICT", "message": "草稿版本已变化，请刷新"},
            )
        judgment = Judgment(
            user_id=context.user.id,
            instrument_id=instrument_id,
            draft_version=1,
            **payload.model_dump(),
        )
        db.add(judgment)
    else:
        if judgment.draft_version != expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "VERSION_CONFLICT", "message": "草稿已在其他页面更新"},
            )
        for field, value in payload.model_dump().items():
            setattr(judgment, field, value)
        judgment.draft_version += 1
    db.flush()
    _audit(db, context, "judgment.save_draft", "judgment", judgment.id)
    db.commit()
    judgment = _get_judgment(db, context.user.id, instrument_id)
    assert judgment is not None
    response.headers["ETag"] = f'"{judgment.draft_version}"'
    return judgment


@router.post(
    "/stocks/{instrument_id}/judgment/publish",
    response_model=JudgmentResponse,
    dependencies=[Depends(require_csrf)],
)
def publish_judgment(
    instrument_id: UUID,
    payload: JudgmentPublishInput,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Judgment:
    expected_version = _version_from_if_match(if_match)
    set_user_context(db, context.user.id)
    judgment = _get_judgment(db, context.user.id, instrument_id)
    if judgment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JUDGMENT_NOT_FOUND", "message": "请先保存判断草稿"},
        )
    existing = db.scalar(
        select(JudgmentVersion).where(
            JudgmentVersion.user_id == context.user.id,
            JudgmentVersion.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        response.headers["ETag"] = f'"{judgment.draft_version}"'
        return judgment
    if judgment.draft_version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "VERSION_CONFLICT", "message": "草稿已变化，请确认后再发布"},
        )
    if judgment.last_published_draft_version == judgment.draft_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "NO_DRAFT_CHANGES", "message": "正式版本发布后尚无新修改"},
        )
    if (
        not judgment.thesis.strip()
        or not judgment.invalidation_conditions.strip()
        or judgment.confidence is None
        or judgment.next_review_at is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "JUDGMENT_INCOMPLETE",
                "message": "发布前请填写核心判断、失效条件、信心等级和复核时间",
            },
        )
    now = datetime.now(UTC)
    if judgment.next_review_at <= now:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "REVIEW_DATE_INVALID", "message": "复核时间必须晚于当前时间"},
        )
    if judgment.published_version_count > 0 and not (payload.change_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "CHANGE_REASON_REQUIRED", "message": "修改正式判断必须填写原因"},
        )

    for task in db.scalars(
        select(ReviewTask).where(
            ReviewTask.user_id == context.user.id,
            ReviewTask.instrument_id == instrument_id,
            ReviewTask.status == ReviewTaskStatus.PENDING,
        )
    ):
        task.status = ReviewTaskStatus.CANCELLED
        task.cancelled_at = now

    version = JudgmentVersion(
        judgment_id=judgment.id,
        user_id=context.user.id,
        instrument_id=instrument_id,
        version_no=judgment.published_version_count + 1,
        thesis=judgment.thesis,
        evidence_for=judgment.evidence_for,
        evidence_against=judgment.evidence_against,
        invalidation_conditions=judgment.invalidation_conditions,
        confidence=judgment.confidence,
        next_review_at=judgment.next_review_at,
        change_reason=(payload.change_reason or "").strip() or None,
        idempotency_key=idempotency_key,
    )
    db.add(version)
    db.flush()
    db.add(
        ReviewTask(
            user_id=context.user.id,
            instrument_id=instrument_id,
            judgment_version_id=version.id,
            due_at=version.next_review_at,
        )
    )
    judgment.published_version_count += 1
    judgment.last_published_draft_version = judgment.draft_version
    _audit(db, context, "judgment.publish", "judgment_version", version.id)
    db.commit()
    judgment = _get_judgment(db, context.user.id, instrument_id)
    assert judgment is not None
    response.headers["ETag"] = f'"{judgment.draft_version}"'
    return judgment


@router.get("/stocks/{instrument_id}/plans", response_model=list[PlanResponse])
def list_plans(
    instrument_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[PlanResponse]:
    _get_instrument(db, instrument_id)
    set_user_context(db, context.user.id)
    plans = db.scalars(
        select(ActionPlan)
        .options(selectinload(ActionPlan.versions))
        .where(
            ActionPlan.user_id == context.user.id,
            ActionPlan.instrument_id == instrument_id,
        )
        .order_by(ActionPlan.updated_at.desc())
    ).all()
    return [_plan_response(plan) for plan in plans]


@router.post(
    "/stocks/{instrument_id}/plans",
    response_model=PlanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_plan(
    instrument_id: UUID,
    payload: PlanVersionInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PlanResponse:
    _get_instrument(db, instrument_id)
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(ActionPlan).where(
            ActionPlan.user_id == context.user.id,
            ActionPlan.creation_idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        plan = _get_plan(db, context.user.id, existing.id)
        assert plan is not None
        return _plan_response(plan)
    now = datetime.now(UTC)
    if payload.valid_until <= now:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "PLAN_ALREADY_EXPIRED", "message": "计划失效时间必须晚于当前时间"},
        )
    plan = ActionPlan(
        user_id=context.user.id,
        instrument_id=instrument_id,
        creation_idempotency_key=idempotency_key,
    )
    db.add(plan)
    db.flush()
    version_values = payload.model_dump()
    version_values["change_reason"] = None
    version = ActionPlanVersion(
        plan_id=plan.id,
        user_id=context.user.id,
        instrument_id=instrument_id,
        version_no=1,
        status=PlanVersionStatus.ACTIVE,
        idempotency_key=idempotency_key,
        **version_values,
    )
    db.add(version)
    _audit(db, context, "plan.create", "action_plan", plan.id)
    db.commit()
    plan = _get_plan(db, context.user.id, plan.id)
    assert plan is not None
    return _plan_response(plan)


@router.put(
    "/plans/{plan_id}",
    response_model=PlanResponse,
    dependencies=[Depends(require_csrf)],
)
def revise_plan(
    plan_id: UUID,
    payload: PlanVersionInput,
    response: Response,
    if_match: str = Header(alias="If-Match"),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PlanResponse:
    expected_version = _version_from_if_match(if_match)
    set_user_context(db, context.user.id)
    existing_version = db.scalar(
        select(ActionPlanVersion).where(
            ActionPlanVersion.user_id == context.user.id,
            ActionPlanVersion.idempotency_key == idempotency_key,
        )
    )
    if existing_version is not None:
        existing_plan = _get_plan(db, context.user.id, existing_version.plan_id)
        assert existing_plan is not None
        response.headers["ETag"] = f'"{existing_plan.current_version}"'
        return _plan_response(existing_plan)
    plan = _get_plan(db, context.user.id, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PLAN_NOT_FOUND", "message": "行动计划不存在"},
        )
    if plan.status is not PlanStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PLAN_NOT_EDITABLE", "message": "只有生效中的计划可以修改"},
        )
    if plan.current_version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "VERSION_CONFLICT", "message": "计划已更新，请刷新后重试"},
        )
    if not (payload.change_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "CHANGE_REASON_REQUIRED", "message": "修改计划必须填写原因"},
        )
    now = datetime.now(UTC)
    current = next(item for item in plan.versions if item.version_no == plan.current_version)
    current.status = PlanVersionStatus.SUPERSEDED
    current.superseded_at = now
    new_version_number = plan.current_version + 1
    db.add(
        ActionPlanVersion(
            plan_id=plan.id,
            user_id=context.user.id,
            instrument_id=plan.instrument_id,
            version_no=new_version_number,
            status=PlanVersionStatus.ACTIVE,
            idempotency_key=idempotency_key,
            **payload.model_dump(),
        )
    )
    plan.current_version = new_version_number
    _audit(db, context, "plan.revise", "action_plan", plan.id)
    db.commit()
    plan = _get_plan(db, context.user.id, plan.id)
    assert plan is not None
    response.headers["ETag"] = f'"{plan.current_version}"'
    return _plan_response(plan)


@router.post(
    "/plans/{plan_id}/trigger",
    response_model=TriggerResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def trigger_plan(
    plan_id: UUID,
    payload: TriggerInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PlanTrigger:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        _trigger_query(context.user.id).where(
            PlanTrigger.idempotency_key == idempotency_key
        )
    )
    if existing is not None:
        return existing
    plan = _get_plan(db, context.user.id, plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PLAN_NOT_FOUND", "message": "行动计划不存在"},
        )
    if plan.status is not PlanStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PLAN_ALREADY_TRIGGERED", "message": "计划已触发或不再生效"},
        )
    current = next(item for item in plan.versions if item.version_no == plan.current_version)
    now = datetime.now(UTC)
    if now < current.valid_from:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PLAN_NOT_STARTED", "message": "计划尚未进入生效时间"},
        )
    if now >= current.valid_until:
        current.status = PlanVersionStatus.EXPIRED
        plan.status = PlanStatus.EXPIRED
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PLAN_EXPIRED", "message": "计划已经失效"},
        )
    _validate_trigger_price(current.trigger_kind, current.trigger_price, payload.observed_price)
    trigger = PlanTrigger(
        user_id=context.user.id,
        instrument_id=plan.instrument_id,
        plan_id=plan.id,
        plan_version_id=current.id,
        source=TriggerSource.MANUAL,
        observed_price=payload.observed_price,
        idempotency_key=idempotency_key,
        instrument=plan.instrument,
        plan_version=current,
    )
    db.add(trigger)
    plan.status = PlanStatus.TRIGGERED
    current.status = PlanVersionStatus.TRIGGERED
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PLAN_ALREADY_TRIGGERED", "message": "该计划已产生待确认触发"},
        ) from exc
    _audit(db, context, "plan.trigger", "plan_trigger", trigger.id)
    db.commit()
    loaded_trigger = db.scalar(_trigger_query(context.user.id, trigger.id))
    assert loaded_trigger is not None
    return loaded_trigger


def _validate_trigger_price(
    kind: TriggerKind,
    target: Decimal | None,
    observed: Decimal | None,
) -> None:
    if kind is TriggerKind.MANUAL:
        return
    if target is None or observed is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "OBSERVED_PRICE_REQUIRED", "message": "价格计划触发时必须填写观察价格"},
        )
    if kind is TriggerKind.PRICE_AT_OR_BELOW and observed > target:
        message = "观察价格尚未达到计划的买入条件"
    elif kind is TriggerKind.PRICE_AT_OR_ABOVE and observed < target:
        message = "观察价格尚未达到计划的卖出条件"
    else:
        return
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": "TRIGGER_CONDITION_NOT_MET", "message": message},
    )


@router.post(
    "/plan-triggers/{trigger_id}/confirm",
    response_model=ConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def confirm_trigger(
    trigger_id: UUID,
    payload: ConfirmationInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PreActionConfirmation:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(PreActionConfirmation).where(
            PreActionConfirmation.user_id == context.user.id,
            PreActionConfirmation.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing
    trigger = db.scalar(_trigger_query(context.user.id, trigger_id))
    if trigger is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TRIGGER_NOT_FOUND", "message": "触发记录不存在"},
        )
    if trigger.status is not TriggerStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "TRIGGER_ALREADY_HANDLED", "message": "该触发已经处理"},
        )
    required_checks = {
        "plan_still_valid",
        "no_material_change",
        "risk_within_limit",
        "understands_not_trade",
    }
    if payload.decision is ConfirmationDecision.PROCEED and (
        not required_checks.issubset(payload.checklist)
        or not all(payload.checklist[key] for key in required_checks)
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "CHECKLIST_INCOMPLETE", "message": "继续行动前必须逐项确认检查清单"},
        )
    confirmation = PreActionConfirmation(
        user_id=context.user.id,
        trigger_id=trigger.id,
        decision=payload.decision,
        checklist=payload.checklist,
        note=payload.note,
        idempotency_key=idempotency_key,
    )
    db.add(confirmation)
    trigger.status = (
        TriggerStatus.CONFIRMED
        if payload.decision is ConfirmationDecision.PROCEED
        else TriggerStatus.DISMISSED
    )
    if payload.decision is ConfirmationDecision.SKIP:
        plan = db.get(ActionPlan, trigger.plan_id)
        version = db.get(ActionPlanVersion, trigger.plan_version_id)
        if plan is not None:
            plan.status = PlanStatus.CANCELLED
        if version is not None:
            version.status = PlanVersionStatus.CANCELLED
    db.flush()
    _audit(db, context, "plan.confirm", "pre_action_confirmation", confirmation.id)
    db.commit()
    return confirmation


@router.post(
    "/review-tasks/{task_id}/complete",
    response_model=ReviewTaskResponse,
    dependencies=[Depends(require_csrf)],
)
def complete_review_task(
    task_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ReviewTask:
    set_user_context(db, context.user.id)
    task = db.scalar(
        select(ReviewTask)
        .options(joinedload(ReviewTask.instrument))
        .where(ReviewTask.user_id == context.user.id, ReviewTask.id == task_id)
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REVIEW_TASK_NOT_FOUND", "message": "复核任务不存在"},
        )
    if task.status is ReviewTaskStatus.PENDING:
        task.status = ReviewTaskStatus.COMPLETED
        task.completed_at = datetime.now(UTC)
        _audit(db, context, "review.complete", "review_task", task.id)
        db.commit()
    return task


@router.get("/today", response_model=TodayResponse)
def get_today(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TodayResponse:
    set_user_context(db, context.user.id)
    now = datetime.now(UTC)
    attention_window = now + timedelta(hours=24)
    review_tasks = list(
        db.scalars(
            select(ReviewTask)
            .options(joinedload(ReviewTask.instrument))
            .where(
                ReviewTask.user_id == context.user.id,
                ReviewTask.status == ReviewTaskStatus.PENDING,
                ReviewTask.due_at <= attention_window,
            )
            .order_by(ReviewTask.due_at)
            .limit(20)
        ).all()
    )
    open_triggers = list(
        db.scalars(
            _trigger_query(context.user.id)
            .where(PlanTrigger.status == TriggerStatus.OPEN)
            .order_by(PlanTrigger.triggered_at)
            .limit(20)
        ).all()
    )
    expiring = db.scalars(
        select(ActionPlan)
        .options(selectinload(ActionPlan.versions))
        .join(
            ActionPlanVersion,
            (ActionPlanVersion.plan_id == ActionPlan.id)
            & (ActionPlanVersion.version_no == ActionPlan.current_version),
        )
        .where(
            ActionPlan.user_id == context.user.id,
            ActionPlan.status == PlanStatus.ACTIVE,
            ActionPlanVersion.valid_until <= attention_window,
        )
        .order_by(ActionPlanVersion.valid_until)
        .limit(20)
    ).all()
    pending_investment_reviews = list(
        db.scalars(
            select(InvestmentCycle)
            .options(joinedload(InvestmentCycle.instrument))
            .outerjoin(
                InvestmentReview,
                InvestmentReview.cycle_id == InvestmentCycle.id,
            )
            .where(
                InvestmentCycle.user_id == context.user.id,
                InvestmentCycle.status == InvestmentCycleStatus.CLOSED,
                (
                    InvestmentReview.id.is_(None)
                    | (
                        InvestmentReview.last_published_draft_version
                        < InvestmentReview.draft_version
                    )
                ),
            )
            .order_by(InvestmentCycle.closed_at)
            .limit(20)
        ).all()
    )
    return TodayResponse(
        review_tasks=review_tasks,
        open_triggers=open_triggers,
        expiring_plans=[_plan_response(plan) for plan in expiring],
        pending_investment_reviews=pending_investment_reviews,
    )
