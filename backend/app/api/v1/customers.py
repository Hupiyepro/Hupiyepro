from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request as UrlRequest
from urllib.request import urlopen
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.v1.auth import (
    add_auth_audit,
    decode_token,
    enforce_login_ip_rate_limit,
    get_current_session_id,
    get_current_user,
    is_datetime_after,
    issue_token_pair,
    revoke_auth_session,
    unauthorized,
)
from app.config import Settings, get_settings
from app.database import get_db
from app.email_service import EmailDeliveryError, send_verification_email
from app.models import (
    AuthSession,
    City,
    CustomerProfile,
    CustomerReport,
    CustomerSavedProduct,
    EmailVerificationChallenge,
    Manufacturer,
    PhoneOtpChallenge,
    Product,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductRecall,
    ProductScan,
    ProductSerial,
    RefreshToken,
    Region,
    Role,
    User,
)
from app.price_service import current_prices_by_product, public_official_prices
from app.qr_codes import resolve_media_path
from app.schemas import (
    CustomerAuthResponse,
    CustomerDashboardResponse,
    CustomerEmailVerificationRequest,
    CustomerEmailVerificationResendRequest,
    CustomerIssueReportRequest,
    CustomerIssueReportResponse,
    CustomerLoginRequest,
    CustomerOtpResponse,
    CustomerPasswordChange,
    CustomerPasswordResetConfirm,
    CustomerPasswordResetRequest,
    CustomerProfileResponse,
    CustomerProfileUpdate,
    CustomerRegisterRequest,
    CustomerSavedProductResponse,
    CustomerSessionResponse,
    EmailOtpStatusResponse,
    PublicCatalogFilters,
    PublicLocation,
    PublicProductBatch,
    PublicProductDetail,
    PublicProductList,
    PublicProductRecall,
    PublicProductSummary,
    PublicRecallNotice,
    RecentScan,
)
from app.security import (
    hash_password,
    token_digest,
    verify_password,
    verify_unknown_user_password,
)
from app.sms_service import SmsError, TextBeeProvider, normalize_phone_number, send_sms

logger = logging.getLogger(__name__)
customer_auth_router = APIRouter(prefix="/auth/customer", tags=["customer authentication"])
public_router = APIRouter(prefix="/public", tags=["public catalog"])
customer_router = APIRouter(prefix="/customer", tags=["customer services"])
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
CurrentUser = Annotated[User, Depends(get_current_user)]
OTP_PURPOSE = "CUSTOMER_REGISTRATION"
CUSTOMER_LOGIN_LOCKOUT = timedelta(minutes=15)
CUSTOMER_REFRESH_COOKIE = "hubiye_customer_refresh"
CUSTOMER_REFRESH_COOKIE_PATH = "/api/v1/auth/customer"
PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,64}$", re.IGNORECASE)
EMAIL_VERIFICATION_MESSAGE = (
    "If this email address is eligible for verification, the system will attempt to send a code. "
    "It expires in 10 minutes. If it does not arrive, request another code after 60 seconds."
)
INVALID_EMAIL_VERIFICATION_MESSAGE = "Invalid or expired verification code"


def _validate_customer_auth_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origins:
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


def _set_customer_refresh_cookie(
    response: Response,
    refresh_token: str,
    settings: Settings,
    *,
    remember_me: bool,
) -> None:
    response.set_cookie(
        key=CUSTOMER_REFRESH_COOKIE,
        value=refresh_token,
        max_age=settings.refresh_token_days * 24 * 60 * 60 if remember_me else None,
        httponly=True,
        secure=settings.app_environment == "production",
        samesite="lax",
        path=CUSTOMER_REFRESH_COOKIE_PATH,
    )


def _clear_customer_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=CUSTOMER_REFRESH_COOKIE,
        path=CUSTOMER_REFRESH_COOKIE_PATH,
        secure=settings.app_environment == "production",
        httponly=True,
        samesite="lax",
    )


def _customer_profile(
    db: Session,
    user: User,
) -> CustomerProfileResponse:
    profile = user.customer_profile
    if profile is None:
        raise HTTPException(status_code=409, detail="A complete customer profile is required")
    city = db.get(City, profile.city_id) if profile.city_id is not None else None
    region = db.get(Region, city.region_id) if city is not None else None
    return CustomerProfileResponse(
        full_name=profile.display_name or "",
        username=user.username,
        phone_number=profile.phone_number,
        email=profile.email,
        city_id=city.id if city is not None else None,
        city=city.name if city is not None else None,
        region=region.name if region is not None else None,
        phone_verified_at=profile.phone_verified_at,
    )


def require_customer(user: CurrentUser) -> User:
    role_names = {role.name for role in user.roles}
    if "CUSTOMER" not in role_names or "ADMIN_GOVERNMENT" in role_names:
        raise HTTPException(status_code=403, detail="Customer access required")
    if user.customer_profile is None:
        raise HTTPException(status_code=403, detail="Customer profile required")
    return user


CustomerUser = Annotated[User, Depends(require_customer)]


def _otp_digest(phone_number: str, otp_code: str, settings: Settings) -> str:
    message = f"{OTP_PURPOSE}:{phone_number}:{otp_code}".encode()
    return hmac.new(
        settings.jwt_secret_key.get_secret_value().encode(),
        message,
        hashlib.sha256,
    ).hexdigest()


def _email_otp_digest(user_id: UUID, otp_code: str, settings: Settings) -> str:
    message = f"CUSTOMER_EMAIL_VERIFICATION:{user_id}:{otp_code}".encode()
    return hmac.new(
        settings.jwt_secret_key.get_secret_value().encode(),
        message,
        hashlib.sha256,
    ).hexdigest()


def _generic_email_verification_response(
    settings: Settings,
    *,
    verification_required: bool = True,
) -> CustomerOtpResponse:
    if not verification_required:
        return CustomerOtpResponse(
            message="If this email or phone is already registered, try signing in.",
            expires_in_seconds=0,
            resend_after_seconds=0,
            verification_required=False,
        )
    return CustomerOtpResponse(
        message=EMAIL_VERIFICATION_MESSAGE,
        expires_in_seconds=settings.email_verification_expiration_seconds,
        resend_after_seconds=settings.email_verification_resend_seconds,
        verification_required=True,
    )


def _request_email_verification_code(
    db: Session,
    user: User,
    request: Request,
    settings: Settings,
) -> bool:
    if not settings.email_otp_enabled:
        return False
    locked_user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if locked_user is None or locked_user.customer_profile is None:
        return False
    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=1)
    requests_last_hour = db.scalar(
        select(func.count(EmailVerificationChallenge.id)).where(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.created_at >= cutoff,
        )
    ) or 0
    if requests_last_hour >= settings.email_verification_max_requests_per_hour:
        return False

    latest = db.scalar(
        select(EmailVerificationChallenge)
        .where(EmailVerificationChallenge.user_id == user.id)
        .order_by(EmailVerificationChallenge.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if latest is not None:
        latest_created_at = latest.created_at
        if latest_created_at.tzinfo is None:
            latest_created_at = latest_created_at.replace(tzinfo=UTC)
        if now - latest_created_at < timedelta(
            seconds=settings.email_verification_resend_seconds
        ):
            return False

    active = db.scalar(
        select(EmailVerificationChallenge)
        .where(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.consumed_at.is_(None),
        )
        .with_for_update()
    )
    if active is not None:
        active.consumed_at = now

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = EmailVerificationChallenge(
        user_id=user.id,
        otp_hash=_email_otp_digest(user.id, otp_code, settings),
        created_at=now,
        expires_at=now + timedelta(seconds=settings.email_verification_expiration_seconds),
        ip_address=request.client.host if request.client else None,
    )
    db.add(challenge)
    db.commit()

    try:
        send_verification_email(locked_user.customer_profile.email or "", otp_code, settings)
    except EmailDeliveryError:
        logger.warning("Customer email verification could not be delivered")
        challenge.consumed_at = datetime.now(UTC)
        db.commit()
        return False
    return True


@customer_auth_router.get(
    "/email-verification/status",
    response_model=EmailOtpStatusResponse,
)
def customer_email_verification_status(settings: AppSettings) -> EmailOtpStatusResponse:
    return EmailOtpStatusResponse(enabled=settings.email_otp_enabled)


def _send_sms(phone_number: str, otp_code: str, settings: Settings) -> bool:
    if settings.sms_provider == "mock":
        return settings.app_environment in {"development", "test"}
    if settings.sms_provider == "textbee":
        if not settings.sms_enabled:
            return False
        try:
            normalized = normalize_phone_number(phone_number, settings)
            TextBeeProvider(settings).send_sms(
                normalized,
                f"Your HUBIYE verification code is {otp_code}. It expires shortly.",
            )
            return True
        except SmsError:
            logger.warning("Configured TextBee provider did not accept the OTP request")
            return False
    if settings.sms_provider != "twilio":
        return False

    account_sid = settings.twilio_account_sid
    auth_token = settings.twilio_auth_token
    sender = settings.twilio_from_number
    if not account_sid or not auth_token or not sender:
        return False

    credentials = f"{account_sid}:{auth_token.get_secret_value()}".encode()
    authorization = base64.b64encode(credentials).decode("ascii")
    request = UrlRequest(
        f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
        data=urlencode(
            {
                "To": phone_number,
                "From": sender,
                "Body": f"Your HUBIYE verification code is {otp_code}. It expires shortly.",
            }
        ).encode("utf-8"),
        headers={
            "Authorization": f"Basic {authorization}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status not in {200, 201}:
                return False
            result = json.loads(response.read())
            return isinstance(result.get("sid"), str) and bool(result["sid"])
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        logger.warning("Configured SMS provider did not accept the OTP request")
        return False


def _consume_password_reset_otp(
    db: Session,
    phone_number: str,
    otp_code: str,
    settings: Settings,
) -> None:
    challenge = db.scalar(
        select(PhoneOtpChallenge)
        .where(
            PhoneOtpChallenge.phone_number == phone_number,
            PhoneOtpChallenge.purpose == OTP_PURPOSE,
            PhoneOtpChallenge.consumed_at.is_(None),
        )
        .order_by(PhoneOtpChallenge.created_at.desc())
        .with_for_update()
    )
    now = datetime.now(UTC)
    if challenge is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    if not is_datetime_after(challenge.expires_at, now):
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    if challenge.attempt_count >= settings.otp_max_verification_attempts:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=429, detail="Verification attempt limit reached")

    challenge.attempt_count += 1
    is_valid = hmac.compare_digest(
        challenge.otp_hash,
        _otp_digest(phone_number, otp_code, settings),
    )
    if not is_valid:
        if challenge.attempt_count >= settings.otp_max_verification_attempts:
            challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    challenge.consumed_at = now
    db.commit()


@customer_auth_router.post(
    "/register",
    response_model=CustomerAuthResponse | CustomerOtpResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def register_customer(
    payload: CustomerRegisterRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> CustomerAuthResponse | CustomerOtpResponse:
    _validate_customer_auth_origin(request, settings)
    phone_number = payload.phone_number.strip()
    email = payload.email.strip().lower()
    if not PHONE_RE.fullmatch(phone_number):
        raise HTTPException(status_code=422, detail="Phone number must use international E.164 format")
    if not EMAIL_RE.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    existing_phone = (
        db.scalar(
            select(User.id)
            .join(CustomerProfile, CustomerProfile.user_id == User.id)
            .where(CustomerProfile.phone_number == phone_number)
        )
    )
    existing_email = (
        db.scalar(
            select(CustomerProfile.user_id).where(func.lower(CustomerProfile.email) == email)
        )
    )
    if existing_phone or existing_email:
        return _generic_email_verification_response(
            settings,
            verification_required=settings.email_otp_enabled,
        )

    username_base = re.sub(r"[^a-z0-9._-]", "-", email.split("@", 1)[0]).strip(".-_")[:52]
    if len(username_base) < 3:
        username_base = "customer"
    for _ in range(5):
        username = f"{username_base}-{uuid4().hex[:8]}"
        if db.scalar(select(User.id).where(User.username == username)) is None:
            break
    else:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to create the account right now. Please try again.",
        )
    customer_role = db.scalar(select(Role).where(Role.name == "CUSTOMER"))
    if customer_role is None:
        customer_role = Role(name="CUSTOMER")
        db.add(customer_role)
        db.flush()

    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        roles=[customer_role],
        customer_profile=CustomerProfile(
            display_name=payload.full_name,
            phone_number=phone_number,
            email=email,
            email_verified_at=None,
            sms_enabled=payload.sms_notifications,
            preferred_language=payload.preferred_language,
            phone_verified_at=None,
        ),
    )
    db.add(user)
    tokens = None
    try:
        db.flush()
        add_auth_audit(
            db,
            "customer.auth.registered",
            request,
            actor_user_id=user.id,
            metadata={
                "terms_accepted": payload.terms_accepted,
                "privacy_accepted": payload.privacy_accepted,
            },
        )
        if not settings.email_otp_enabled:
            auth_session = AuthSession(
                user_id=user.id,
                expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
            )
            db.add(auth_session)
            db.flush()
            tokens = issue_token_pair(
                db,
                user,
                auth_session,
                settings,
                remember_me=payload.remember_me,
            )
            add_auth_audit(
                db,
                "customer.auth.login_succeeded",
                request,
                actor_user_id=user.id,
                metadata={"session_id": str(auth_session.id), "registration": True},
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        return _generic_email_verification_response(
            settings,
            verification_required=settings.email_otp_enabled,
        )

    if tokens is not None:
        _set_customer_refresh_cookie(
            response,
            tokens.refresh_token,
            settings,
            remember_me=payload.remember_me,
        )
        return CustomerAuthResponse(
            access_token=tokens.access_token,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
            profile=_customer_profile(db, user),
        )

    _request_email_verification_code(db, user, request, settings)

    if user.customer_profile and user.customer_profile.sms_enabled and settings.sms_enabled:
        welcome = (
            "Ku soo dhawoow Hubiye Pro. Akoonkaaga si guul leh ayaa loo sameeyay."
            if user.customer_profile.preferred_language == "so"
            else "Welcome to Hubiye Pro. Your account has been successfully created."
        )
        try:
            send_sms(
                db,
                settings,
                recipient=phone_number,
                message=welcome,
                message_type="WELCOME",
                language=user.customer_profile.preferred_language,
                user_id=user.id,
            )
        except SmsError:
            logger.warning("Customer registration succeeded but welcome SMS was not accepted")

    return _generic_email_verification_response(settings, verification_required=True)


@customer_auth_router.post(
    "/email-verification/resend",
    response_model=CustomerOtpResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def resend_customer_email_verification(
    payload: CustomerEmailVerificationResendRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
) -> CustomerOtpResponse:
    _validate_customer_auth_origin(request, settings)
    email = payload.email.strip().lower()
    user = db.scalar(
        select(User)
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .options(joinedload(User.customer_profile))
        .where(func.lower(CustomerProfile.email) == email, User.is_active.is_(True))
        .with_for_update(of=User)
    )
    if (
        settings.email_otp_enabled
        and user is not None
        and user.customer_profile is not None
        and user.customer_profile.email_verified_at is None
    ):
        _request_email_verification_code(db, user, request, settings)
    return _generic_email_verification_response(
        settings,
        verification_required=settings.email_otp_enabled,
    )


@customer_auth_router.post(
    "/email-verification/verify",
    response_model=CustomerOtpResponse,
)
def verify_customer_email(
    payload: CustomerEmailVerificationRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
) -> CustomerOtpResponse:
    _validate_customer_auth_origin(request, settings)
    email = payload.email.strip().lower()
    user = db.scalar(
        select(User)
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .options(joinedload(User.customer_profile))
        .where(func.lower(CustomerProfile.email) == email, User.is_active.is_(True))
        .with_for_update(of=User)
    )
    if (
        user is None
        or user.customer_profile is None
        or user.customer_profile.email_verified_at is not None
    ):
        raise HTTPException(status_code=400, detail=INVALID_EMAIL_VERIFICATION_MESSAGE)

    challenge = db.scalar(
        select(EmailVerificationChallenge)
        .where(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.consumed_at.is_(None),
        )
        .order_by(EmailVerificationChallenge.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    now = datetime.now(UTC)
    if challenge is None:
        raise HTTPException(status_code=400, detail=INVALID_EMAIL_VERIFICATION_MESSAGE)
    if not is_datetime_after(challenge.expires_at, now):
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail=INVALID_EMAIL_VERIFICATION_MESSAGE)
    if challenge.attempt_count >= settings.otp_max_verification_attempts:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail=INVALID_EMAIL_VERIFICATION_MESSAGE)

    challenge.attempt_count += 1
    is_valid = hmac.compare_digest(
        challenge.otp_hash,
        _email_otp_digest(user.id, payload.otp_code, settings),
    )
    if not is_valid:
        if challenge.attempt_count >= settings.otp_max_verification_attempts:
            challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail=INVALID_EMAIL_VERIFICATION_MESSAGE)

    challenge.consumed_at = now
    user.customer_profile.email_verified_at = now
    add_auth_audit(
        db,
        "customer.auth.email_verified",
        request,
        actor_user_id=user.id,
        metadata={"verification_method": "resend_email_otp"},
    )
    db.commit()
    return CustomerOtpResponse(
        message="Email verified successfully. You can now sign in.",
        expires_in_seconds=0,
        resend_after_seconds=0,
    )


@customer_auth_router.post("/login", response_model=CustomerAuthResponse)
def customer_login(
    payload: CustomerLoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> CustomerAuthResponse:
    _validate_customer_auth_origin(request, settings)
    enforce_login_ip_rate_limit(db, request)
    identifier = payload.identifier or payload.phone_number or ""
    if PHONE_RE.fullmatch(identifier):
        identifier_kind = "phone"
        normalized_identifier = identifier
        account_filter = CustomerProfile.phone_number == normalized_identifier
    elif EMAIL_RE.fullmatch(identifier):
        identifier_kind = "email"
        normalized_identifier = identifier.lower()
        account_filter = func.lower(CustomerProfile.email) == normalized_identifier
    elif USERNAME_RE.fullmatch(identifier):
        identifier_kind = "username"
        normalized_identifier = identifier.lower()
        account_filter = User.username == normalized_identifier
    else:
        raise HTTPException(
            status_code=422,
            detail="Enter a username, valid email address, or E.164 phone number",
        )
    user = db.scalar(
        select(User)
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .options(joinedload(User.roles), joinedload(User.customer_profile))
        .where(account_filter)
        .with_for_update(of=User)
    )
    now = datetime.now(UTC)
    if user is None:
        verify_unknown_user_password(payload.password)
        add_auth_audit(
            db,
            "customer.auth.login_failed",
            request,
            metadata={"identifier_type": identifier_kind, "reason": "unknown_user"},
        )
        db.commit()
        raise unauthorized()

    role_names = {role.name for role in user.roles}
    is_locked = user.locked_until is not None and is_datetime_after(user.locked_until, now)
    password_is_valid = verify_password(payload.password, user.password_hash)
    if is_locked:
        event_type, reason = "customer.auth.login_locked", "account_locked"
    elif not password_is_valid:
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = now + CUSTOMER_LOGIN_LOCKOUT
            event_type, reason = "customer.auth.login_locked", "failed_attempt_limit"
        else:
            event_type, reason = "customer.auth.login_failed", "invalid_password"
    elif not user.is_active or role_names != {"CUSTOMER"} or user.customer_profile is None:
        event_type, reason = "customer.auth.login_denied", "customer_account_required"
    elif (
        settings.email_otp_enabled
        and user.customer_profile.email
        and user.customer_profile.email_verified_at is None
    ):
        event_type, reason = "customer.auth.login_denied", "email_verification_required"
    else:
        user.failed_login_attempts = 0
        user.locked_until = None
        auth_session = AuthSession(
            user_id=user.id,
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
        db.add(auth_session)
        db.flush()
        tokens = issue_token_pair(
            db,
            user,
            auth_session,
            settings,
            remember_me=payload.remember_me,
        )
        add_auth_audit(
            db,
            "customer.auth.login_succeeded",
            request,
            actor_user_id=user.id,
            metadata={"session_id": str(auth_session.id)},
        )
        db.commit()
        _set_customer_refresh_cookie(
            response,
            tokens.refresh_token,
            settings,
            remember_me=payload.remember_me,
        )
        return CustomerAuthResponse(
            access_token=tokens.access_token,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
            profile=_customer_profile(db, user),
        )

    add_auth_audit(
        db,
        event_type,
        request,
        actor_user_id=user.id,
        metadata={"identifier_type": identifier_kind, "reason": reason},
    )
    db.commit()
    if reason == "email_verification_required":
        raise HTTPException(
            status_code=403,
            detail="Email verification is required before you can sign in.",
        )
    raise unauthorized()


@customer_auth_router.post("/refresh", response_model=CustomerAuthResponse)
def refresh_customer(
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> CustomerAuthResponse:
    _validate_customer_auth_origin(request, settings)
    refresh_token = request.cookies.get(CUSTOMER_REFRESH_COOKIE)
    if refresh_token is None:
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")
    try:
        claims = decode_token(refresh_token, settings, "refresh")
    except HTTPException:
        _clear_customer_refresh_cookie(response, settings)
        raise
    if not claims.get("jti"):
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")
    stored_token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_digest(refresh_token))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if stored_token is None:
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")
    auth_session = db.get(AuthSession, stored_token.session_id)
    if auth_session is None:
        _clear_customer_refresh_cookie(response, settings)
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
                "customer.auth.refresh_reuse_detected",
                request,
                actor_user_id=auth_session.user_id,
                metadata={"session_id": str(auth_session.id)},
            )
            db.commit()
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")
    if (
        not is_datetime_after(stored_token.expires_at, now)
        or not is_datetime_after(auth_session.expires_at, now)
    ):
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")

    user = db.scalar(
        select(User).options(joinedload(User.roles), joinedload(User.customer_profile)).where(
            User.id == auth_session.user_id
        )
    )
    if (
        user is None
        or not user.is_active
        or {role.name for role in user.roles} != {"CUSTOMER"}
        or user.customer_profile is None
    ):
        revoke_auth_session(db, auth_session, now)
        db.commit()
        _clear_customer_refresh_cookie(response, settings)
        raise unauthorized("Invalid or expired refresh token")

    stored_token.revoked_at = now
    remember_me = bool(claims.get("remember_me", False))
    tokens = issue_token_pair(
        db,
        user,
        auth_session,
        settings,
        remember_me=remember_me,
    )
    add_auth_audit(
        db,
        "customer.auth.token_refreshed",
        request,
        actor_user_id=user.id,
        metadata={"session_id": str(auth_session.id)},
    )
    db.commit()
    _set_customer_refresh_cookie(
        response,
        tokens.refresh_token,
        settings,
        remember_me=remember_me,
    )
    return CustomerAuthResponse(
        access_token=tokens.access_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
        profile=_customer_profile(db, user),
    )


@customer_auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def customer_logout(
    db: DbSession,
    request: Request,
    response: Response,
    settings: AppSettings,
    user: CustomerUser,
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
        "customer.auth.logout",
        request,
        actor_user_id=user.id,
        metadata={"session_id": str(session_id)},
    )
    db.commit()
    _clear_customer_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


def _password_reset_phone(
    db: Session,
    identifier: str,
) -> str | None:
    identifier = identifier.strip()
    if PHONE_RE.fullmatch(identifier):
        profile = db.scalar(
            select(CustomerProfile)
            .where(CustomerProfile.phone_number == identifier)
            .limit(1)
        )
    elif EMAIL_RE.fullmatch(identifier):
        profile = db.scalar(
            select(CustomerProfile)
            .where(func.lower(CustomerProfile.email) == identifier.lower())
            .limit(1)
        )
    else:
        return None
    return profile.phone_number if profile is not None else None


@customer_auth_router.post("/password-reset/request", response_model=CustomerOtpResponse)
def request_customer_password_reset(
    payload: CustomerPasswordResetRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
) -> CustomerOtpResponse:
    identifier = payload.identifier.strip()
    if not (PHONE_RE.fullmatch(identifier) or EMAIL_RE.fullmatch(identifier)):
        raise HTTPException(
            status_code=422,
            detail="Enter a valid email address or E.164 phone number",
        )

    phone_number = _password_reset_phone(db, identifier)
    generic_message = "If an eligible account exists, follow the verification instructions."
    if phone_number is None:
        add_auth_audit(
            db,
            "customer.auth.password_reset_requested",
            request,
            metadata={"eligible": False},
        )
        db.commit()
        return CustomerOtpResponse(
            message=generic_message,
            expires_in_seconds=settings.otp_expiration_seconds,
            resend_after_seconds=settings.otp_resend_interval_seconds,
        )

    if settings.sms_provider == "disabled":
        add_auth_audit(
            db,
            "customer.auth.password_reset_unavailable",
            request,
            metadata={"provider": settings.sms_provider},
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Phone verification is not configured",
        )

    now = datetime.now(UTC)
    recent_since = now - timedelta(hours=1)
    ip_address = request.client.host if request.client else None
    phone_requests = db.scalar(
        select(func.count())
        .select_from(PhoneOtpChallenge)
        .where(PhoneOtpChallenge.phone_number == phone_number)
        .where(PhoneOtpChallenge.created_at >= recent_since)
    ) or 0
    ip_requests = db.scalar(
        select(func.count())
        .select_from(PhoneOtpChallenge)
        .where(PhoneOtpChallenge.ip_address == ip_address)
        .where(PhoneOtpChallenge.created_at >= recent_since)
    ) or 0
    latest = db.scalar(
        select(PhoneOtpChallenge)
        .where(PhoneOtpChallenge.phone_number == phone_number)
        .order_by(PhoneOtpChallenge.created_at.desc())
        .limit(1)
    )
    if (
        phone_requests >= settings.otp_max_requests_per_hour
        or ip_requests >= settings.otp_max_requests_per_hour * 3
        or (
            latest is not None
            and is_datetime_after(
                latest.created_at + timedelta(seconds=settings.otp_resend_interval_seconds),
                now,
            )
        )
    ):
        add_auth_audit(
            db,
            "customer.auth.password_reset_rate_limited",
            request,
            metadata={"phone_suffix": phone_number[-4:]},
        )
        db.commit()
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = PhoneOtpChallenge(
        phone_number=phone_number,
        purpose=OTP_PURPOSE,
        otp_hash=_otp_digest(phone_number, otp_code, settings),
        expires_at=now + timedelta(seconds=settings.otp_expiration_seconds),
        ip_address=ip_address,
    )
    if not _send_sms(phone_number, otp_code, settings):
        add_auth_audit(
            db,
            "customer.auth.password_reset_delivery_failed",
            request,
            metadata={"provider": settings.sms_provider},
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Phone verification is not configured",
        )

    db.execute(
        update(PhoneOtpChallenge)
        .where(
            PhoneOtpChallenge.phone_number == phone_number,
            PhoneOtpChallenge.purpose == OTP_PURPOSE,
            PhoneOtpChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    db.add(challenge)
    db.flush()
    add_auth_audit(
        db,
        "customer.auth.password_reset_requested",
        request,
        metadata={"eligible": True},
    )
    db.commit()
    return CustomerOtpResponse(
        message=generic_message,
        expires_in_seconds=settings.otp_expiration_seconds,
        resend_after_seconds=settings.otp_resend_interval_seconds,
    )


@customer_auth_router.post("/password-reset/confirm")
def confirm_customer_password_reset(
    payload: CustomerPasswordResetConfirm,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> dict[str, str]:
    identifier = payload.identifier.strip()
    phone_number = _password_reset_phone(db, identifier)
    if phone_number is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    _consume_password_reset_otp(db, phone_number, payload.otp_code, settings)
    user = db.scalar(
        select(User)
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .options(joinedload(User.roles), joinedload(User.customer_profile))
        .where(CustomerProfile.phone_number == phone_number)
    )
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    now = datetime.now(UTC)
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.session_id.in_(
                select(AuthSession.id).where(AuthSession.user_id == user.id)
            ),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    add_auth_audit(
        db,
        "customer.auth.password_reset",
        request,
        actor_user_id=user.id,
    )
    db.commit()
    _clear_customer_refresh_cookie(response, settings)
    return {"message": "Password reset successfully. Sign in again."}


def _current_price(
    db: Session,
    product_ids: list[UUID],
) -> dict[UUID, list[ProductPrice]]:
    return current_prices_by_product(db, product_ids)


def _public_product(
    product: Product,
    prices: list[ProductPrice] | None,
) -> PublicProductSummary:
    official_prices = prices or []
    mrp = next(
        (price for price in official_prices if price.price_type == "MAXIMUM_RETAIL"),
        None,
    )
    return PublicProductSummary(
        id=product.id,
        name=product.name,
        product_code=product.product_code,
        brand=product.brand,
        category=product.category.name,
        manufacturer=product.manufacturer.name,
        public_status=product.approval_status,
        importer=product.importer.name if product.importer else None,
        country_of_origin=product.country_of_origin,
        qr_verification_available=bool(product.qr_code and product.qr_code.qr_active),
        image_url=f"/api/v1/public/products/{product.id}/image" if product.image_path else None,
        official_mrp=mrp.official_mrp if mrp else None,
        currency=mrp.currency if mrp else None,
        official_prices=public_official_prices(official_prices),
        registered_at=product.created_at,
    )


def _public_filters(
    *,
    query: str | None,
    category: str | None,
    category_id: UUID | None,
    manufacturer: str | None,
    manufacturer_id: UUID | None,
    brand: str | None,
    city_id: UUID | None,
    region_id: UUID | None,
) -> list:
    filters = [
        Product.approval_status == "APPROVED",
        Product.is_active.is_(True),
    ]
    if query:
        search = f"%{query.strip()}%"
        filters.append(
            or_(
                Product.name.ilike(search),
                Product.product_code.ilike(search),
                Product.brand.ilike(search),
                Product.manufacturer.has(Manufacturer.name.ilike(search)),
            )
        )
    if category_id:
        filters.append(Product.category_id == category_id)
    if category:
        filters.append(
            Product.category.has(
                func.lower(ProductCategory.name) == category.strip().lower()
            )
        )
    if manufacturer:
        filters.append(
            Product.manufacturer.has(Manufacturer.name.ilike(f"%{manufacturer.strip()}%"))
        )
    if manufacturer_id:
        filters.append(Product.manufacturer_id == manufacturer_id)
    if brand:
        filters.append(Product.brand.ilike(f"%{brand.strip()}%"))
    if city_id:
        filters.append(Product.available_cities.any(City.id == city_id))
    if region_id:
        filters.append(Product.available_cities.any(City.region_id == region_id))
    return filters


def _public_product_list(
    db: Session,
    *,
    query: str | None,
    category: str | None,
    category_id: UUID | None,
    manufacturer: str | None,
    manufacturer_id: UUID | None,
    brand: str | None,
    city_id: UUID | None,
    region_id: UUID | None,
    page: int,
    page_size: int,
) -> PublicProductList:
    filters = _public_filters(
        query=query,
        category=category,
        category_id=category_id,
        manufacturer=manufacturer,
        manufacturer_id=manufacturer_id,
        brand=brand,
        city_id=city_id,
        region_id=region_id,
    )
    total = db.scalar(select(func.count(Product.id)).where(*filters)) or 0
    products = db.scalars(
        select(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            joinedload(Product.importer),
            joinedload(Product.qr_code),
        )
        .where(*filters)
        .order_by(Product.created_at.desc(), Product.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    prices = _current_price(db, [product.id for product in products])
    return PublicProductList(
        items=[_public_product(product, prices.get(product.id)) for product in products],
        page=page,
        page_size=page_size,
        total=total,
    )


@public_router.get("/locations", response_model=list[PublicLocation])
def list_public_locations(db: DbSession) -> list[PublicLocation]:
    rows = db.execute(
        select(City, Region)
        .join(Region, Region.id == City.region_id)
        .order_by(Region.name, City.name)
    )
    return [
        PublicLocation(id=city.id, name=city.name, region_id=region.id, region=region.name)
        for city, region in rows
    ]


@public_router.get("/recalls", response_model=list[PublicRecallNotice])
def list_public_recalls(db: DbSession) -> list[PublicRecallNotice]:
    rows = db.execute(
        select(Product.name, Product.brand, ProductRecall.reason, ProductRecall.created_at)
        .join(Product, Product.id == ProductRecall.product_id)
        .where(
            ProductRecall.status == "ACTIVE",
            ProductRecall.announced_by_user_id.is_not(None),
            Product.approval_status == "RECALLED",
        )
        .order_by(ProductRecall.created_at.desc(), Product.name)
        .limit(50)
    )
    return [
        PublicRecallNotice(
            product_name=product_name,
            brand=brand,
            reason=reason,
            recorded_at=created_at,
        )
        for product_name, brand, reason, created_at in rows
    ]


@public_router.get("/filters", response_model=PublicCatalogFilters)
def public_catalog_filters(db: DbSession) -> PublicCatalogFilters:
    published = (Product.approval_status == "APPROVED", Product.is_active.is_(True))
    categories = db.scalars(
        select(ProductCategory.name)
        .join(Product, Product.category_id == ProductCategory.id)
        .where(*published)
        .distinct()
        .order_by(ProductCategory.name)
    ).all()
    brands = db.scalars(
        select(Product.brand)
        .where(*published, Product.brand.is_not(None))
        .distinct()
        .order_by(Product.brand)
    ).all()
    manufacturers = db.scalars(
        select(Manufacturer.name)
        .join(Product, Product.manufacturer_id == Manufacturer.id)
        .where(*published)
        .distinct()
        .order_by(Manufacturer.name)
    ).all()
    return PublicCatalogFilters(
        categories=categories,
        brands=brands,
        manufacturers=manufacturers,
    )


@public_router.get("/products", response_model=PublicProductList)
def search_public_products(
    db: DbSession,
    query: Annotated[str | None, Query(max_length=180)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    category_id: UUID | None = None,
    manufacturer: Annotated[str | None, Query(max_length=180)] = None,
    manufacturer_id: UUID | None = None,
    brand: Annotated[str | None, Query(max_length=120)] = None,
    city_id: UUID | None = None,
    region_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 12,
) -> PublicProductList:
    return _public_product_list(
        db,
        query=query,
        category=category,
        category_id=category_id,
        manufacturer=manufacturer,
        manufacturer_id=manufacturer_id,
        brand=brand,
        city_id=city_id,
        region_id=region_id,
        page=page,
        page_size=page_size,
    )


@public_router.get("/products/latest", response_model=PublicProductList)
def latest_public_products(
    db: DbSession,
    city_id: UUID | None = None,
    region_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 8,
) -> PublicProductList:
    return _public_product_list(
        db,
        query=None,
        category=None,
        category_id=None,
        manufacturer=None,
        manufacturer_id=None,
        brand=None,
        city_id=city_id,
        region_id=region_id,
        page=page,
        page_size=page_size,
    )


@public_router.get("/products/{product_id}", response_model=PublicProductDetail)
def get_public_product(product_id: UUID, db: DbSession) -> PublicProductDetail:
    product = db.scalar(
        select(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            joinedload(Product.importer),
            joinedload(Product.qr_code),
        )
        .where(
            Product.id == product_id,
            Product.approval_status.in_(("APPROVED", "SUSPENDED", "RECALLED")),
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    is_approved = product.approval_status == "APPROVED"
    prices = _current_price(db, [product.id]).get(product.id) if is_approved else None
    batches = (
        db.scalars(
            select(ProductBatch)
            .where(
                ProductBatch.product_id == product.id,
                ProductBatch.quality_status == "PASSED",
                ProductBatch.inspection_status == "PASSED",
            )
            .order_by(ProductBatch.expiry_date, ProductBatch.batch_code)
        ).all()
        if is_approved
        else []
    )
    recall_notices = (
        db.execute(
            select(ProductRecall.reason, ProductRecall.created_at)
            .where(
                ProductRecall.product_id == product.id,
                ProductRecall.status == "ACTIVE",
                ProductRecall.announced_by_user_id.is_not(None),
            )
            .order_by(ProductRecall.created_at.desc())
        )
        if product.approval_status == "RECALLED"
        else []
    )
    return PublicProductDetail(
        **_public_product(product, prices).model_dump(),
        description=product.description,
        batches=[
            PublicProductBatch(
                batch_code=batch.batch_code,
                manufacture_date=batch.manufacture_date,
                expiry_date=batch.expiry_date,
            )
            for batch in batches
        ],
        recall_notices=[
            PublicProductRecall(reason=reason, recorded_at=created_at)
            for reason, created_at in recall_notices
        ],
    )


@public_router.get("/products/{product_id}/image")
def get_public_product_image(
    product_id: UUID,
    db: DbSession,
    settings: AppSettings,
) -> FileResponse:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.approval_status.in_(("APPROVED", "SUSPENDED", "RECALLED")),
            Product.is_active.is_(True),
        )
    )
    if product is None or not product.image_path:
        raise HTTPException(status_code=404, detail="Product image not found")
    path = resolve_media_path(product.image_path, settings)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Product image not found")
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


@customer_router.get("/me", response_model=CustomerProfileResponse)
@customer_router.get("/profile", response_model=CustomerProfileResponse)
def get_customer_profile(db: DbSession, user: CustomerUser) -> CustomerProfileResponse:
    return _customer_profile(db, user)


@customer_router.patch("/profile", response_model=CustomerProfileResponse)
def update_customer_profile(
    payload: CustomerProfileUpdate,
    request: Request,
    db: DbSession,
    user: CustomerUser,
) -> CustomerProfileResponse:
    profile = user.customer_profile
    if profile is None:
        raise HTTPException(status_code=409, detail="A customer profile is required")
    changed_fields = []
    if payload.city_id is not None:
        city = db.get(City, payload.city_id)
        if city is None:
            raise HTTPException(status_code=422, detail="Select a valid city")
        profile.city_id = city.id
        changed_fields.append("city_id")
    if payload.full_name is not None:
        profile.display_name = payload.full_name
        changed_fields.append("full_name")
    add_auth_audit(
        db,
        "customer.profile.updated",
        request,
        actor_user_id=user.id,
        metadata={"fields": changed_fields},
    )
    db.commit()
    return _customer_profile(db, user)


@customer_router.get("/sessions", response_model=list[CustomerSessionResponse])
def list_customer_sessions(
    db: DbSession,
    user: CustomerUser,
    current_session_id: Annotated[UUID, Depends(get_current_session_id)],
) -> list[CustomerSessionResponse]:
    now = datetime.now(UTC)
    sessions = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .order_by(AuthSession.created_at.desc())
    ).all()
    return [
        CustomerSessionResponse(
            id=session.id,
            created_at=session.created_at,
            expires_at=session.expires_at,
            is_current=session.id == current_session_id,
        )
        for session in sessions
    ]


@customer_router.post("/sessions/revoke-all", status_code=status.HTTP_204_NO_CONTENT)
def revoke_all_customer_sessions(
    db: DbSession,
    request: Request,
    response: Response,
    settings: AppSettings,
    user: CustomerUser,
) -> Response:
    now = datetime.now(UTC)
    revoked = db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.session_id.in_(
                select(AuthSession.id).where(AuthSession.user_id == user.id)
            ),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    add_auth_audit(
        db,
        "customer.auth.sessions_revoked",
        request,
        actor_user_id=user.id,
        metadata={"session_count": revoked.rowcount or 0},
    )
    db.commit()
    _clear_customer_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@customer_router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_customer_password(
    payload: CustomerPasswordChange,
    request: Request,
    db: DbSession,
    user: CustomerUser,
    session_id: Annotated[UUID, Depends(get_current_session_id)],
) -> Response:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(UTC)
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.id != session_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.session_id.in_(
                select(AuthSession.id).where(
                    AuthSession.user_id == user.id,
                    AuthSession.id != session_id,
                )
            ),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    add_auth_audit(
        db,
        "customer.auth.password_changed",
        request,
        actor_user_id=user.id,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _saved_products(db: Session, user_id: UUID) -> list[CustomerSavedProductResponse]:
    rows = db.execute(
        select(CustomerSavedProduct, Product)
        .join(Product, Product.id == CustomerSavedProduct.product_id)
        .options(joinedload(Product.category), joinedload(Product.manufacturer))
        .where(
            CustomerSavedProduct.user_id == user_id,
            Product.approval_status == "APPROVED",
            Product.is_active.is_(True),
        )
        .order_by(CustomerSavedProduct.created_at.desc())
    ).all()
    prices = _current_price(db, [product.id for _, product in rows])
    return [
        CustomerSavedProductResponse(
            saved_at=saved.created_at,
            product=_public_product(product, prices.get(product.id)),
        )
        for saved, product in rows
    ]


@customer_router.get("/dashboard", response_model=CustomerDashboardResponse)
def customer_dashboard(db: DbSession, user: CustomerUser) -> CustomerDashboardResponse:
    rows = db.execute(
        select(ProductScan, Product.name, City.name)
        .outerjoin(ProductSerial, ProductSerial.id == ProductScan.product_serial_id)
        .outerjoin(
            ProductBatch,
            ProductBatch.id == func.coalesce(ProductScan.batch_id, ProductSerial.batch_id),
        )
        .outerjoin(
            Product,
            Product.id == func.coalesce(ProductScan.product_id, ProductBatch.product_id),
        )
        .outerjoin(City, City.id == ProductScan.city_id)
        .where(ProductScan.scanned_by_user_id == user.id)
        .order_by(ProductScan.scanned_at.desc())
        .limit(8)
    )
    scans = [
        RecentScan(
            id=str(scan.id),
            product=product_name or "Product unavailable",
            result=scan.result,
            scanned_at=scan.scanned_at.isoformat(),
            city=city_name,
        )
        for scan, product_name, city_name in rows
    ]
    return CustomerDashboardResponse(
        profile=_customer_profile(db, user),
        recent_scans=scans,
        saved_products=_saved_products(db, user.id),
        notifications=[],
    )


@customer_router.get(
    "/saved-products",
    response_model=list[CustomerSavedProductResponse],
)
def list_saved_products(db: DbSession, user: CustomerUser) -> list[CustomerSavedProductResponse]:
    return _saved_products(db, user.id)


@customer_router.post(
    "/saved-products/{product_id}",
    response_model=CustomerSavedProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_public_product(
    product_id: UUID,
    db: DbSession,
    user: CustomerUser,
) -> CustomerSavedProductResponse:
    product = db.scalar(
        select(Product)
        .options(joinedload(Product.category), joinedload(Product.manufacturer))
        .where(
            Product.id == product_id,
            Product.approval_status == "APPROVED",
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    saved = db.scalar(
        select(CustomerSavedProduct).where(
            CustomerSavedProduct.user_id == user.id,
            CustomerSavedProduct.product_id == product.id,
        )
    )
    if saved is None:
        saved = CustomerSavedProduct(user_id=user.id, product_id=product.id)
        db.add(saved)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="Product was already saved") from None
    price = _current_price(db, [product.id]).get(product.id)
    db.commit()
    return CustomerSavedProductResponse(
        saved_at=saved.created_at,
        product=_public_product(product, price),
    )


@customer_router.delete(
    "/saved-products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_saved_product(
    product_id: UUID,
    db: DbSession,
    user: CustomerUser,
) -> Response:
    saved = db.scalar(
        select(CustomerSavedProduct).where(
            CustomerSavedProduct.user_id == user.id,
            CustomerSavedProduct.product_id == product_id,
        )
    )
    if saved is not None:
        db.delete(saved)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@customer_router.post(
    "/reports",
    response_model=CustomerIssueReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer_report(
    payload: CustomerIssueReportRequest,
    request: Request,
    db: DbSession,
    user: CustomerUser,
) -> CustomerIssueReportResponse:
    product_name = None
    if payload.product_id is not None:
        product_name = db.scalar(
            select(Product.name).where(
                Product.id == payload.product_id,
                Product.approval_status == "APPROVED",
                Product.is_active.is_(True),
            )
        )
        if product_name is None:
            raise HTTPException(status_code=404, detail="Product not found")
    report = CustomerReport(
        product_id=payload.product_id,
        reporter_user_id=user.id,
        report_type=payload.report_type,
        description=payload.description,
    )
    db.add(report)
    db.flush()
    add_auth_audit(
        db,
        "customer.report.created",
        request,
        actor_user_id=user.id,
        metadata={"report_id": str(report.id)},
    )
    db.commit()
    return CustomerIssueReportResponse(
        id=report.id,
        status=report.status,
        created_at=report.created_at,
        report_type=report.report_type,
        description=report.description,
        product_name=product_name,
    )


@customer_router.get("/reports", response_model=list[CustomerIssueReportResponse])
def list_customer_reports(db: DbSession, user: CustomerUser) -> list[CustomerIssueReportResponse]:
    reports = db.execute(
        select(CustomerReport, Product.name)
        .outerjoin(Product, Product.id == CustomerReport.product_id)
        .where(CustomerReport.reporter_user_id == user.id)
        .order_by(CustomerReport.created_at.desc())
    ).all()
    return [
        CustomerIssueReportResponse(
            id=report.id,
            status=report.status,
            created_at=report.created_at,
            report_type=report.report_type,
            description=report.description,
            product_name=product_name,
        )
        for report, product_name in reports
    ]
