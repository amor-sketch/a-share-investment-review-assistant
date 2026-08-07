from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.db.models import NotificationStatus


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: str
    title: str
    body: str
    link: str | None
    status: NotificationStatus
    read_at: datetime | None
    created_at: datetime


class NotificationSummary(BaseModel):
    unread_count: int
