from dataclasses import dataclass
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.db.models import User, UserSession, UserStatus
from app.db.session import get_db


@dataclass(frozen=True)
class AuthContext:
    user: User
    session_id: UUID


def get_auth_context(
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "AUTH_REQUIRED", "message": "请先登录"},
    )
    if not access_token:
        raise unauthorized
    try:
        user_id, session_id = decode_access_token(access_token, settings)
    except Exception as exc:
        raise unauthorized from exc
    user = db.get(User, user_id)
    session = db.get(UserSession, session_id)
    if (
        user is None
        or user.status is not UserStatus.ACTIVE
        or session is None
        or session.user_id != user_id
        or session.revoked_at is not None
    ):
        raise unauthorized
    return AuthContext(user=user, session_id=session_id)


def require_csrf(
    csrf_cookie: str | None = Cookie(default=None, alias="csrf_token"),
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    if not csrf_cookie or not csrf_header or csrf_cookie != csrf_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "CSRF_FAILED", "message": "安全校验失败，请刷新页面后重试"},
        )


def require_admin(context: AuthContext = Depends(get_auth_context)) -> AuthContext:
    if not context.user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "message": "需要管理员权限"},
        )
    return context


def set_user_context(db: Session, user_id: UUID) -> None:
    """Set the transaction-local PostgreSQL RLS owner context."""
    db.execute(select(func.set_config("app.current_user_id", str(user_id), True)))
