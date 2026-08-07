from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ImportRowStatus, ImportStatus


class ImportMappingInput(BaseModel):
    mapping: dict[str, str]


class ImportRowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    row_no: int
    raw_data: dict[str, str]
    normalized_data: dict[str, str]
    status: ImportRowStatus
    error_message: str | None
    trade_id: UUID | None


class ImportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    filename: str
    status: ImportStatus
    source_headers: list[str]
    column_mapping: dict[str, str]
    total_rows: int
    valid_rows: int
    duplicate_rows: int
    error_rows: int
    imported_rows: int
    error_summary: str | None
    created_at: datetime
    updated_at: datetime
    rows: list[ImportRowResponse] = Field(default_factory=list)
