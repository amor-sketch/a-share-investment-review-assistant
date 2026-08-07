from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.secrets import decrypt_secret
from app.db.models import (
    AiGeneration,
    AiGenerationStatus,
    DataSourceCategory,
    DataSourceConfig,
    Instrument,
)
from app.db.session import get_db
from app.modules.ai.gateway import (
    AiGatewayError,
    OpenAiCompatibleGateway,
    get_ai_gateway,
)
from app.modules.ai.schemas import AiGenerateInput, AiGenerationResponse
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)

router = APIRouter(prefix="/ai", tags=["ai"])


def _owned_generation(
    db: Session,
    user_id: UUID,
    generation_id: UUID,
) -> AiGeneration:
    item = db.scalar(
        select(AiGeneration).where(
            AiGeneration.id == generation_id,
            AiGeneration.user_id == user_id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "AI_DRAFT_NOT_FOUND", "message": "AI草稿不存在"},
        )
    return item


@router.get("/generations", response_model=list[AiGenerationResponse])
def list_generations(
    instrument_id: UUID | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[AiGeneration]:
    set_user_context(db, context.user.id)
    query = select(AiGeneration).where(AiGeneration.user_id == context.user.id)
    if instrument_id:
        query = query.where(AiGeneration.instrument_id == instrument_id)
    return list(
        db.scalars(query.order_by(AiGeneration.created_at.desc()).limit(50)).all()
    )


@router.post(
    "/generations",
    response_model=AiGenerationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_generation(
    payload: AiGenerateInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=120),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    gateway: OpenAiCompatibleGateway = Depends(get_ai_gateway),
) -> AiGeneration:
    set_user_context(db, context.user.id)
    existing = db.scalar(
        select(AiGeneration).where(
            AiGeneration.user_id == context.user.id,
            AiGeneration.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    if payload.instrument_id and db.get(Instrument, payload.instrument_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "INSTRUMENT_NOT_FOUND", "message": "股票不存在"},
        )
    config = db.scalar(
        select(DataSourceConfig).where(
            DataSourceConfig.category == DataSourceCategory.AI,
            DataSourceConfig.enabled.is_(True),
        )
    )
    if config is None or not config.encrypted_secret or not config.model:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "AI_DISABLED",
                "message": "实例管理员尚未启用AI辅助",
            },
        )
    sources = [
        {
            key: str(value)
            for key, value in source.model_dump(exclude_none=True).items()
        }
        for source in payload.source_context
    ]
    try:
        output, model_version = gateway.generate(
            config=config,
            secret=decrypt_secret(config.encrypted_secret),
            purpose=payload.purpose,
            prompt=payload.prompt,
            source_context=sources,
        )
    except AiGatewayError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "AI_PROVIDER_ERROR", "message": str(exc)},
        ) from exc
    allowed_source_ids = {source["id"] for source in sources}
    raw_citations = output.get("citations")
    citations = (
        [
            {key: str(value) for key, value in citation.items()}
            for citation in raw_citations
            if isinstance(citation, dict)
            and str(citation.get("source_id", "")) in allowed_source_ids
        ]
        if isinstance(raw_citations, list)
        else []
    )
    item = AiGeneration(
        user_id=context.user.id,
        instrument_id=payload.instrument_id,
        purpose=payload.purpose,
        provider=config.provider,
        model=config.model,
        model_version=model_version,
        knowledge_cutoff=payload.knowledge_cutoff,
        as_of=payload.as_of,
        input_snapshot={"prompt": payload.prompt},
        output=output,
        sources=sources,
        citations=citations,
        status=AiGenerationStatus.DRAFT,
        idempotency_key=idempotency_key,
    )
    db.add(item)
    db.commit()
    return item


@router.post(
    "/generations/{generation_id}/confirm",
    response_model=AiGenerationResponse,
    dependencies=[Depends(require_csrf)],
)
def confirm_generation(
    generation_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AiGeneration:
    set_user_context(db, context.user.id)
    item = _owned_generation(db, context.user.id, generation_id)
    if item.status is AiGenerationStatus.REJECTED:
        raise HTTPException(
            status_code=409,
            detail={"code": "AI_DRAFT_REJECTED", "message": "已拒绝的草稿不能再确认"},
        )
    if item.status is AiGenerationStatus.DRAFT:
        item.status = AiGenerationStatus.CONFIRMED
        item.confirmed_at = datetime.now(UTC)
        db.commit()
    return item


@router.post(
    "/generations/{generation_id}/reject",
    response_model=AiGenerationResponse,
    dependencies=[Depends(require_csrf)],
)
def reject_generation(
    generation_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AiGeneration:
    set_user_context(db, context.user.id)
    item = _owned_generation(db, context.user.id, generation_id)
    if item.status is AiGenerationStatus.CONFIRMED:
        raise HTTPException(
            status_code=409,
            detail={"code": "AI_DRAFT_CONFIRMED", "message": "已确认的草稿不能再拒绝"},
        )
    if item.status is AiGenerationStatus.DRAFT:
        item.status = AiGenerationStatus.REJECTED
        item.rejected_at = datetime.now(UTC)
        db.commit()
    return item
