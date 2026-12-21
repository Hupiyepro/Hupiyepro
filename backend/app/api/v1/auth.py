import json
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models import AuditLog, AuthSession, RefreshToken, Role, User
from app.schemas import AdminPasswordChangeRequest, LoginRequest, RefreshRequest, TokenResponse
from app.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    token_digest,
    verify_password,
    verify_unknown_user_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]
AppSettings = Annotated[Settings, Depends(get_settings)]
MAX_FAILED_LOGINS = 5
LOCKOUT_DURATION = timedelta(minutes=15)
MAX_LOGIN_FAILURES_PER_IP = 20
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_FAILURE_EVENTS = (
    "auth.login_failed",
    "auth.login_locked",
    "customer.auth.login_failed",
    "customer.auth.login_locked",
)


def unauthorized(message: str = "Invalid username or password") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def add_auth_audit(
    db: Session,
    event_type: str,
    request: Request,
    *,
    actor_user_id: UUID | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            event_type=event_type,
            event_metadata=metadata,
            ip_address=request.client.host if request.client else None,
        )
    )


def enforce_login_ip_rate_limit(db: Session, request: Request) -> None:
    ip_address = request.client.host if request.client else None
    if ip_address is None:
        return

    recent_failures = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.ip_address == ip_address,
            AuditLog.event_type.in_(LOGIN_FAILURE_EVENTS),
            AuditLog.created_at >= datetime.now(UTC) - LOGIN_FAILURE_WINDOW,
        )
    ) or 0
    if recent_failures >= MAX_LOGIN_FAILURES_PER_IP:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(int(LOGIN_FAILURE_WINDOW.total_seconds()))},
        )


def decode_token(token: str, settings: Settings, token_type: str) -> dict:
    audience = (
        f"{settings.jwt_audience}-refresh" if token_type == "refresh" else settings.jwt_audience
    )
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=audience,
            options={"require": ["sub", "sid", "typ", "exp", "iat", "iss", "aud"]},
        )
        if claims["typ"] != token_type:
            raise jwt.InvalidTokenError("Unexpected token type")
        claims["sub"] = UUID(claims["sub"])
        claims["sid"] = UUID(claims["sid"])
        return claims
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise unauthorized("Invalid or expired access token") from None


def issue_refresh_token(
    db: Session,
    user_id: UUID,
    auth_session: AuthSession,
    settings: Settings,
    remember_me: bool = False,
) -> str:
    token, digest = create_refresh_token(
        user_id,
        auth_session.id,
        auth_session.expires_at,
        settings,
        remember_me=remember_me,
    )
    db.add(
        RefreshToken(
            session_id=auth_session.id,
            token_hash=digest,
            expires_at=auth_session.expires_at,
        )
    )
    return token


def issue_token_pair(
    db: Session,
    user: User,
    auth_session: AuthSession,
    settings: Settings,
    remember_me: bool = False,
) -> TokenResponse:
    access_token, expires_in = create_access_token(user.id, auth_session.id, settings)
    refresh_token = issue_refresh_token(
        db,
        user.id,
        auth_session,
        settings,
        remember_me=remember_me,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        must_change_password=user.must_change_password,
    )


def login(
    db: DbSession, settings: AppSettings, payload: LoginRequest, request: Request
) -> TokenResponse:
    enforce_login_ip_rate_limit(db, request)
    username = payload.username.strip().lower()
    user = db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.username == username)
        .with_for_update()
    )
    now = datetime.now(UTC)

    if user is None:
        verify_unknown_user_password(payload.password)
        add_auth_audit(
            db,
            "auth.login_failed",
            request,
            metadata={"username": username, "reason": "unknown_user"},
        )
        db.commit()
        raise unauthorized()

    is_locked = user.locked_until is not None and is_datetime_after(user.locked_until, now)
    password_is_valid = verify_password(payload.password, user.password_hash)
    is_government_admin = any(
        role.is_active and role.scope == "GOVERNMENT" for role in user.roles
    )
    if is_locked:
        event_type = "auth.login_locked"
        reason = "account_locked"
    elif not password_is_valid:
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_LOGINS:
            user.locked_until = now + LOCKOUT_DURATION
            event_type = "auth.login_locked"
            reason = "failed_attempt_limit"
        else:
            event_type = "auth.login_failed"
            reason = "invalid_password"
    elif not user.is_active:
        event_type = "auth.login_denied"
        reason = "inactive_account"
    elif not is_government_admin:
        event_type = "auth.login_denied"
        reason = "government_role_required"
    else:
        user.failed_login_attempts = 0
        user.locked_until = None
        auth_session = AuthSession(
            user_id=user.id,
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
        db.add(auth_session)
        db.flush()
        tokens = issue_token_pair(db, user, auth_session, settings)
        add_auth_audit(
            db,
            "auth.login_succeeded",
            request,
            actor_user_id=user.id,
            metadata={"session_id": str(auth_session.id)},
        )
        db.commit()
        return tokens

    add_auth_audit(
        db,
        event_type,
        request,
        actor_user_id=user.id,
        metadata={"username": username, "reason": reason},
    )
    db.commit()
    raise unauthorized()


def is_datetime_after(value: datetime, reference: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value > reference


def revoke_auth_session(db: Session, auth_session: AuthSession, revoked_at: datetime) -> None:
    auth_session.revoked_at = revoked_at
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.session_id == auth_session.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )


def refresh(
    db: DbSession,
    settings: AppSettings,
    payload: RefreshRequest,
    request: Request,
) -> TokenResponse:
    claims = decode_token(payload.refresh_token, settings, "refresh")
    if not claims.get("jti"):
        raise unauthorized("Invalid or expired refresh token")

    stored_token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_digest(payload.refresh_token))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if stored_token is None:
        raise unauthorized("Invalid or expired refresh token")

    auth_session = db.get(AuthSession, stored_token.session_id)
    if auth_session is None:
        raise unauthorized("Invalid or expired refresh token")
    if (
        str(auth_session.id) != str(claims["sid"])
        or str(auth_session.user_id) != str(claims["sub"])
        or stored_token.revoked_at is not None
    ):
        if stored_token.revoked_at is not None and auth_session.revoked_at is None:
            revoke_auth_session(db, auth_session, now)
            add_auth_audit(
                db,
                "auth.refresh_reuse_detected",
                request,
                actor_user_id=auth_session.user_id,
                metadata={"session_id": str(auth_session.id)},
            )
            db.commit()
        raise unauthorized("Invalid or expired refresh token")

    if (
        not is_datetime_after(stored_token.expires_at, now)
        or not is_datetime_after(auth_session.expires_at, now)
    ):
        raise unauthorized("Invalid or expired refresh token")
    user = db.scalar(
        select(User).options(selectinload(User.roles)).where(User.id == auth_session.user_id)
    )
    if (
        user is None
        or not user.is_active
        or not any(role.is_active and role.scope == "GOVERNMENT" for role in user.roles)
    ):
        revoke_auth_session(db, auth_session, now)
        db.commit()
        raise unauthorized("Invalid or expired refresh token")

    stored_token.revoked_at = now
    tokens = issue_token_pair(db, user, auth_session, settings)
    add_auth_audit(
        db,
        "auth.token_refreshed",
        request,
        actor_user_id=user.id,
        metadata={"session_id": str(auth_session.id)},
    )
    db.commit()
    return tokens


def get_current_session_id(credentials: BearerCredentials, settings: AppSettings) -> UUID:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_token(credentials.credentials, settings, "access")["sid"]


def get_current_user(
    request: Request,
    credentials: BearerCredentials,
    db: DbSession,
    settings: AppSettings,
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_token(credentials.credentials, settings, "access")
    user = db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(
            User.id == claims["sub"],
            AuthSession.id == claims["sid"],
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive session",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.must_change_password and request.url.path not in {
        "/api/v1/auth/change-password",
        "/api/v1/auth/logout",
        "/api/v1/admin/me",
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password change required before accessing this resource",
        )
    return user


def _is_super_admin(user: User) -> bool:
    return any(
        role.is_active and role.scope == "GOVERNMENT" and role.is_super_admin
        for role in user.roles
    )


async def _required_permission(request: Request) -> str | None:
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path).removeprefix("/api/v1")
    method = request.method.upper()

    if path == "/admin/me":
        return "dashboard.view"
    if path == "/admin/dashboard":
        return "dashboard.view"
    if path.startswith("/admin/roles"):
        return "role_management.manage"
    if path.startswith("/admin/batch-submitters"):
        return "batch_management.create"
    if path.startswith("/admin/users"):
        if path.startswith("/admin/users/customers"):
            return "customer_management.view" if method == "GET" else "customer_management.manage"
        return "user_management.manage" if method != "GET" else "user_management.view"
    if path.startswith("/admin/customer-reports"):
        return "reports.view" if method == "GET" else "reports.manage"
    if path.startswith(("/admin/audit-logs", "/admin/scans")):
        return "audit_logs.view"
    if path.startswith("/admin/locations"):
        return "system_settings.view" if method == "GET" else "system_settings.edit"
    if path.startswith("/admin/officers"):
        return "reports.view"
    if path.startswith("/admin/product-registration-batches"):
        if path.endswith("/qr-labels.pdf"):
            return "printing.print"
        if path.endswith(("/approve-selected", "/approve")):
            return "product_approval.approve"
        if path.endswith("/reject"):
            return "product_approval.reject"
        if path.endswith("/generate"):
            return "product_management.create"
        if method == "GET":
            return "batch_management.view"
        if method == "POST":
            return "batch_management.create"
        if method in {"PATCH", "PUT"}:
            return "batch_management.edit"
    if path.startswith("/admin/qr-labels"):
        return "printing.print"
    if path.startswith(("/admin/product-qrs", "/admin/serials")):
        if method == "GET":
            return "qr_code_management.view"
        if "revoke" in path:
            return "qr_code_management.suspend"
        return "qr_code_management.manage"
    if path.startswith("/admin/products"):
        if "/approval" in path:
            body = await request.body()
            action = json.loads(body).get("action", "").upper() if body else ""
            return {
                "APPROVE": "product_approval.approve",
                "REJECT": "product_approval.reject",
                "SUSPEND": "product_approval.suspend",
                "SUBMIT": "product_management.create",
            }.get(action, "product_approval.manage")
        if "product-qr-printing/records" in path:
            return "printing.view"
        if "printing" in path or "label" in path or path.endswith(".pdf"):
            return "printing.print"
        if any(segment in path for segment in ("/qr", "/serials", "/product-qrs")):
            if method == "GET":
                return "qr_code_management.view"
            if "revoke" in path:
                return "qr_code_management.suspend"
            return "qr_code_management.manage"
        if "archive" in path:
            return "product_management.delete"
        if path.endswith("/image"):
            return "product_management.edit"
        if "/batches" in path:
            return "batch_management.view" if method == "GET" else (
                "batch_management.create" if method == "POST" else "batch_management.edit"
            )
        if method == "GET":
            return "product_management.view"
        if method == "POST":
            return "product_management.create"
        if method in {"PATCH", "PUT"}:
            return "product_management.edit"
        if method == "DELETE":
            return "product_management.delete"
    if path.startswith(("/admin/price-reports", "/admin/price-analytics")):
        return "reports.view" if method == "GET" else "reports.manage"
    if path.startswith(("/admin/prices", "/admin/price-products")):
        return "product_management.view" if method == "GET" else "product_management.edit"
    return None


async def require_government_admin(
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    government_roles = [
        role for role in user.roles if role.is_active and role.scope == "GOVERNMENT"
    ]
    if not government_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Government staff access required",
        )
    if _is_super_admin(user):
        return user
    required = await _required_permission(request)
    if required is None or required not in {
        permission.key
        for role in government_roles
        for permission in role.permissions
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action",
        )
    return user


def require_super_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if not _is_super_admin(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super administrator access required",
        )
    return user


def logout(
    db: DbSession,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    session_id: Annotated[UUID, Depends(get_current_session_id)],
) -> Response:
    auth_session = db.scalar(
        select(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.user_id == user.id)
        .with_for_update()
    )
    if auth_session is None:
        raise unauthorized("Invalid or expired session")
    now = datetime.now(UTC)
    revoke_auth_session(db, auth_session, now)
    add_auth_audit(
        db,
        "auth.logout",
        request,
        actor_user_id=user.id,
        metadata={"session_id": str(session_id)},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def change_admin_password(
    payload: AdminPasswordChangeRequest,
    request: Request,
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
) -> Response:
    if not any(role.is_active and role.scope == "GOVERNMENT" for role in user.roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Government staff access required",
        )
    if not user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No first-login password change is required",
        )

    current_password = payload.current_password.get_secret_value()
    new_password = payload.new_password.get_secret_value()
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if new_password == current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Choose a new password different from the temporary password",
        )

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    add_auth_audit(
        db,
        "auth.bootstrap_admin_password_changed",
        request,
        actor_user_id=user.id,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


router.add_api_route("/login", login, methods=["POST"], response_model=TokenResponse)
router.add_api_route("/refresh", refresh, methods=["POST"], response_model=TokenResponse)
router.add_api_route("/logout", logout, methods=["POST"], status_code=status.HTTP_204_NO_CONTENT)
router.add_api_route(
    "/change-password",
    change_admin_password,
    methods=["POST"],
    status_code=status.HTTP_204_NO_CONTENT,
)
