from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models import Notification, NotificationStatus
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    set_user_context,
)
from app.modules.notifications.schemas import (
    NotificationResponse,
    NotificationSummary,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[Notification]:
    set_user_context(db, context.user.id)
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == context.user.id)
            .order_by(Notification.created_at.desc())
            .limit(100)
        ).all()
    )


@router.get("/summary", response_model=NotificationSummary)
def notification_summary(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationSummary:
    set_user_context(db, context.user.id)
    count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == context.user.id,
            Notification.status == NotificationStatus.UNREAD,
        )
    )
    return NotificationSummary(unread_count=count or 0)


@router.post(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    dependencies=[Depends(require_csrf)],
)
def mark_notification_read(
    notification_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Notification:
    set_user_context(db, context.user.id)
    item = db.scalar(
        select(Notification).where(
            Notification.user_id == context.user.id,
            Notification.id == notification_id,
        )
    )
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOTIFICATION_NOT_FOUND", "message": "通知不存在"},
        )
    if item.status is NotificationStatus.UNREAD:
        item.status = NotificationStatus.READ
        item.read_at = datetime.now(UTC)
        db.commit()
    return item


@router.post(
    "/read-all",
    response_model=NotificationSummary,
    dependencies=[Depends(require_csrf)],
)
def mark_all_read(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationSummary:
    set_user_context(db, context.user.id)
    db.execute(
        update(Notification)
        .where(
            Notification.user_id == context.user.id,
            Notification.status == NotificationStatus.UNREAD,
        )
        .values(status=NotificationStatus.READ, read_at=datetime.now(UTC))
    )
    db.commit()
    return NotificationSummary(unread_count=0)
