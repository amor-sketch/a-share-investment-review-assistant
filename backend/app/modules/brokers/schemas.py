from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.db.models import BrokerConnectionStatus, BrokerSyncStatus


class BrokerConnectionCreate(BaseModel):
    account_id: UUID
    display_name: str = Field(min_length=1, max_length=120)
    base_url: HttpUrl
    access_token: str = Field(min_length=8, max_length=4096)


class BrokerConnectionUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    base_url: HttpUrl
    access_token: str | None = Field(default=None, min_length=8, max_length=4096)
    version: int = Field(ge=1)


class BrokerConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    provider: str
    display_name: str
    base_url: str
    credential_hint: str
    status: BrokerConnectionStatus
    last_checked_at: datetime | None
    last_synced_at: datetime | None
    last_error: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class BrokerSyncJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    connection_id: UUID
    status: BrokerSyncStatus
    imported_count: int
    duplicate_count: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class ConnectionTestResponse(BaseModel):
    ok: bool
    message: str
