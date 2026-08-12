from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_prefix="APP_",
        extra="ignore",
    )

    name: str = "投律"
    environment: str = "development"
    deployment_mode: Literal["local", "server", "demo"] = "local"
    allow_public_registration: bool = False
    secret_key: str = Field(
        default="development-only-change-me-at-least-32-characters",
        min_length=32,
    )
    data_encryption_key: str | None = None
    database_url: str = "postgresql+psycopg://investment:investment@127.0.0.1:5432/investment"
    redis_url: str = "redis://127.0.0.1:6379/0"
    frontend_url: str = "http://localhost:5173"
    access_token_minutes: int = 15
    refresh_token_days: int = 90
    secure_cookies: bool = False
    expose_verification_token: bool = False
    login_attempt_limit: int = 5
    login_attempt_window_seconds: int = 900
    tushare_token: str | None = None
    s3_endpoint_url: str = "http://127.0.0.1:9000"
    s3_access_key: str = "investment"
    s3_secret_key: str = "investment-local-password"
    s3_bucket: str = "investment-imports"
    s3_server_side_encryption: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "no-reply@example.com"
    smtp_use_tls: bool = True

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if not self.is_production:
            return self
        errors: list[str] = []
        if self.secret_key.startswith("development-only"):
            errors.append("APP_SECRET_KEY")
        if not self.data_encryption_key:
            errors.append("APP_DATA_ENCRYPTION_KEY")
        if not self.secure_cookies:
            errors.append("APP_SECURE_COOKIES=true")
        if self.expose_verification_token:
            errors.append("APP_EXPOSE_VERIFICATION_TOKEN=false")
        if not self.frontend_url.startswith("https://"):
            errors.append("APP_FRONTEND_URL=https://…")
        if errors:
            raise ValueError("生产环境安全配置不完整：" + "、".join(errors))
        return self

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
