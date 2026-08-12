from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class SetupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    load_demo_data: bool = False


class AuthStatusResponse(BaseModel):
    needs_setup: bool
    public_registration_enabled: bool
    deployment_mode: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    is_admin: bool
    created_at: datetime


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    current: bool = False


class MessageResponse(BaseModel):
    message: str
    verification_token: str | None = None


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirmation: str
