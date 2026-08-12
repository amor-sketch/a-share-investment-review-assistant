import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.object_storage import ObjectStorage, get_object_storage
from app.core.rate_limit import get_login_rate_limiter
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)
from app.db.base import Base
from app.db.models import (
    AuditLog,
    EmailVerificationToken,
    ImportJob,
    User,
    UserSession,
    UserStatus,
)
from app.db.session import get_db
from app.modules.identity.demo import seed_fictional_demo
from app.modules.identity.dependencies import AuthContext, get_auth_context, require_csrf
from app.modules.identity.schemas import (
    AuthStatusResponse,
    DeleteAccountRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    SessionResponse,
    SetupRequest,
    UserResponse,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_SETUP_ADVISORY_LOCK = 817_260_001


def _audit(
    db: Session,
    action: str,
    user_id: UUID | None,
    object_type: str,
    object_id: UUID | None,
    result: str = "SUCCESS",
) -> None:
    db.add(
        AuditLog(
            actor_user_id=user_id,
            action=action,
            object_type=object_type,
            object_id=str(object_id) if object_id else None,
            result=result,
        )
    )


def _set_auth_cookies(
    response: Response,
    user: User,
    session: UserSession,
    refresh_token: str,
    settings: Settings,
) -> None:
    access_token = create_access_token(user.id, session.id, settings)
    csrf_token = new_opaque_token()
    response.set_cookie(
        "access_token",
        access_token,
        httponly=True,
        max_age=settings.access_token_minutes * 60,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        max_age=settings.refresh_token_days * 86400,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        "csrf_token",
        csrf_token,
        httponly=False,
        max_age=settings.refresh_token_days * 86400,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    for name in ("access_token", "refresh_token", "csrf_token"):
        response.delete_cookie(
            name,
            path="/",
            secure=settings.secure_cookies,
            samesite="lax",
        )


def _new_session(
    *,
    user: User,
    request: Request,
    db: Session,
    settings: Settings,
) -> tuple[UserSession, str]:
    ip = request.client.host if request.client else ""
    refresh_token = new_opaque_token()
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        user_agent=request.headers.get("user-agent"),
        ip_hash=hashlib.sha256(ip.encode()).hexdigest() if ip else None,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    return session, refresh_token


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthStatusResponse:
    user_count = db.scalar(select(func.count(User.id))) or 0
    return AuthStatusResponse(
        needs_setup=user_count == 0,
        public_registration_enabled=settings.allow_public_registration,
        deployment_mode=settings.deployment_mode,
    )


@router.post("/setup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def setup_owner(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Create the one-time instance owner and sign that owner in.

    The PostgreSQL advisory lock makes the empty-instance check and first-user
    creation atomic even if two browser tabs submit the setup form together.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _SETUP_ADVISORY_LOCK})
    if (db.scalar(select(func.count(User.id))) or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SETUP_COMPLETE", "message": "本实例已经完成初始化"},
        )
    now = datetime.now(UTC)
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        status=UserStatus.ACTIVE,
        email_verified_at=now,
        is_admin=True,
    )
    db.add(user)
    db.flush()
    if payload.load_demo_data:
        seed_fictional_demo(db, user.id)
    session, refresh_token = _new_session(
        user=user,
        request=request,
        db=db,
        settings=settings,
    )
    _audit(db, "identity.setup_owner", user.id, "user", user.id)
    db.commit()
    _set_auth_cookies(response, user, session, refresh_token, settings)
    return user


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    if not settings.allow_public_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "REGISTRATION_DISABLED",
                "message": "本实例未开放公开注册，请联系实例管理员",
            },
        )
    email = payload.email.lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "该邮箱已经注册"},
        )
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    raw_token = new_opaque_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    _audit(db, "identity.register", user.id, "user", user.id)
    db.commit()
    exposed = (
        raw_token if settings.expose_verification_token and not settings.is_production else None
    )
    return MessageResponse(message="注册成功，请验证邮箱", verification_token=exposed)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> MessageResponse:
    token = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == hash_token(payload.token),
            EmailVerificationToken.consumed_at.is_(None),
        )
    )
    now = datetime.now(UTC)
    if token is None or token.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TOKEN_INVALID", "message": "验证链接无效或已过期"},
        )
    user = db.get(User, token.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    token.consumed_at = now
    user.email_verified_at = now
    user.status = UserStatus.ACTIVE
    _audit(db, "identity.verify_email", user.id, "user", user.id)
    db.commit()
    return MessageResponse(message="邮箱验证成功")


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    email = payload.email.lower()
    ip = request.client.host if request.client else ""
    limiter = get_login_rate_limiter()
    if limiter.is_blocked(email, ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "LOGIN_RATE_LIMITED", "message": "尝试次数过多，请稍后再试"},
        )
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        limiter.record_failure(email, ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "邮箱或密码错误"},
        )
    if user.status is not UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EMAIL_NOT_VERIFIED", "message": "请先验证邮箱"},
        )
    session, refresh_token = _new_session(
        user=user,
        request=request,
        db=db,
        settings=settings,
    )
    _audit(db, "identity.login", user.id, "user_session", session.id)
    db.commit()
    limiter.reset(email, ip)
    _set_auth_cookies(response, user, session, refresh_token, settings)
    return user


@router.post("/refresh", response_model=UserResponse, dependencies=[Depends(require_csrf)])
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="刷新令牌缺失")
    session = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == hash_token(refresh_token))
    )
    now = datetime.now(UTC)
    if session is None or session.revoked_at is not None or session.expires_at < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="会话已失效")
    user = db.get(User, session.user_id)
    if user is None or user.status is not UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不可用")
    rotated = new_opaque_token()
    session.refresh_token_hash = hash_token(rotated)
    session.last_seen_at = now
    session.expires_at = now + timedelta(days=settings.refresh_token_days)
    _audit(db, "identity.refresh", user.id, "user_session", session.id)
    db.commit()
    _set_auth_cookies(response, user, session, rotated, settings)
    return user


@router.post("/logout", response_model=MessageResponse, dependencies=[Depends(require_csrf)])
def logout(
    response: Response,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    session = db.get(UserSession, context.session_id)
    if session is not None:
        session.revoked_at = datetime.now(UTC)
        _audit(db, "identity.logout", context.user.id, "user_session", session.id)
        db.commit()
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="已退出登录")


@router.get("/me", response_model=UserResponse)
def me(context: AuthContext = Depends(get_auth_context)) -> User:
    return context.user


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[SessionResponse]:
    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == context.user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_seen_at.desc())
    ).all()
    return [
        SessionResponse.model_validate(item).model_copy(
            update={"current": item.id == context.session_id}
        )
        for item in sessions
    ]


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
)
def revoke_session(
    session_id: UUID,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    session = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == context.user.id,
        )
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    session.revoked_at = datetime.now(UTC)
    _audit(db, "identity.revoke_session", context.user.id, "user_session", session.id)
    db.commit()
    return MessageResponse(message="设备会话已退出")


@router.post("/logout-all", response_model=MessageResponse, dependencies=[Depends(require_csrf)])
def logout_all(
    response: Response,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == context.user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    _audit(db, "identity.logout_all", context.user.id, "user", context.user.id)
    db.commit()
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="所有设备均已退出")


@router.get("/export")
def export_my_data(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export user-owned source records without credentials or password material."""
    from app.modules.identity.dependencies import set_user_context

    set_user_context(db, context.user.id)
    datasets: dict[str, object] = {}
    for table in sorted(Base.metadata.tables.values(), key=lambda item: item.name):
        if "user_id" not in table.c or table.name == "users":
            continue
        rows = [
            dict(row)
            for row in db.execute(
                select(table).where(table.c.user_id == context.user.id)
            ).mappings()
        ]
        for row in rows:
            for key in tuple(row):
                if any(
                    marker in key
                    for marker in ("password", "token_hash", "encrypted_", "credential")
                ):
                    row.pop(key, None)
        datasets[table.name] = rows
    datasets["audit_logs"] = [
        dict(row)
        for row in db.execute(
            select(AuditLog.__table__).where(AuditLog.actor_user_id == context.user.id)
        ).mappings()
    ]
    payload = {
        "schema_version": "1",
        "exported_at": datetime.now(UTC),
        "user": {
            "id": context.user.id,
            "email": context.user.email,
            "created_at": context.user.created_at,
        },
        "datasets": datasets,
    }
    content = json.dumps(
        jsonable_encoder(payload),
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    _audit(db, "identity.export", context.user.id, "user", context.user.id)
    db.commit()
    filename = f"investment-data-{datetime.now(UTC).date().isoformat()}.json"
    return StreamingResponse(
        iter([content]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete(
    "/me",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
)
def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: ObjectStorage = Depends(get_object_storage),
) -> MessageResponse:
    from app.modules.identity.dependencies import set_user_context

    if payload.confirmation != "永久删除我的账户":
        raise HTTPException(
            status_code=422,
            detail={"code": "CONFIRMATION_REQUIRED", "message": "请输入完整删除确认语句"},
        )
    if not verify_password(payload.password, context.user.password_hash):
        raise HTTPException(
            status_code=403,
            detail={"code": "PASSWORD_INVALID", "message": "密码错误"},
        )
    set_user_context(db, context.user.id)
    keys = list(
        db.scalars(select(ImportJob.storage_key).where(ImportJob.user_id == context.user.id)).all()
    )
    try:
        for key in keys:
            storage.delete(key)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "OBJECT_DELETE_FAILED", "message": "私有文件清理失败，账户未删除"},
        ) from exc
    _audit(db, "identity.delete", context.user.id, "user", context.user.id)
    db.flush()
    db.execute(
        update(AuditLog).where(AuditLog.actor_user_id == context.user.id).values(actor_user_id=None)
    )
    db.delete(context.user)
    db.commit()
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="账户及个人数据已永久删除")
