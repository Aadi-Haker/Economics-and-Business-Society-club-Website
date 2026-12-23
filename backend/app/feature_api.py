import asyncio
import base64
import hashlib
import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from .database import SessionLocal, get_db
from .email_service import send_email
from .file_storage import ALLOWED_FILE_TYPES, MAX_UPLOAD_BYTES, ObjectStorage, detect_content_type, inline_content_disposition
from .observability import MetricsRoute
from .models import (
    AccountVerificationLink,
    ApiTokenSession,
    Booking,
    BookingSlot,
    ChatConversation,
    ChatMessage,
    ChatParticipant,
    ChatSocketTicket,
    MemberProfile,
    Role,
    ShortUrl,
    ShortUrlClick,
    StoredFile,
    User,
)


feature_router = APIRouter(route_class=MetricsRoute)
password_hasher = PasswordHasher()
object_storage = ObjectStorage()
REFRESH_COOKIE = "ccrc_api_refresh"
ACCESS_TOKEN_SECONDS = 15 * 60
REFRESH_TOKEN_DAYS = 30
VERIFY_TOKEN_HOURS = 24
_active_chat_sockets: dict[int, set[WebSocket]] = {}
_socket_user_ids: dict[WebSocket, int] = {}
_socket_lock = asyncio.Lock()


class _UploadRequestTooLarge(Exception):
    pass


class FileUploadLimitMiddleware:
    def __init__(self, app, max_request_bytes: int):
        self.app = app
        self.max_request_bytes = max_request_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") != "/api/v1/files":
            await self.app(scope, receive, send)
            return

        content_lengths = [value for name, value in scope.get("headers", []) if name.lower() == b"content-length"]
        if len(content_lengths) > 1:
            await self._reject(send, 400, "Invalid Content-Length")
            return
        if content_lengths:
            try:
                declared_length = int(content_lengths[0])
            except ValueError:
                await self._reject(send, 400, "Invalid Content-Length")
                return
            if declared_length < 0:
                await self._reject(send, 400, "Invalid Content-Length")
                return
            if declared_length > self.max_request_bytes:
                await self._reject(send, 413, "Upload request exceeds the configured size limit")
                return

        received_bytes = 0

        async def limited_receive():
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_request_bytes:
                    raise _UploadRequestTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _UploadRequestTooLarge:
            await self._reject(send, 413, "Upload request exceeds the configured size limit")

    @staticmethod
    async def _reject(send, status_code: int, detail: str):
        body = json.dumps({"detail": detail}, separators=(",", ":")).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"cache-control", b"no-store"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"content-type", b"application/json"),
                (b"x-content-type-options", b"nosniff"),
            ],
        })
        await send({"type": "http.response.body", "body": body})


class _MainModuleProxy:
    def __getattr__(self, name):
        from . import main

        return getattr(main, name)


main_module = _MainModuleProxy()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _hash_secret(value: str) -> str:
    return hmac.new(main_module.SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _create_access_token(user: User, session_id: str) -> str:
    issued = int(_utc_now().timestamp())
    header = _b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = _b64encode(json.dumps({
        "sub": str(user.id),
        "sid": session_id,
        "iat": issued,
        "exp": issued + ACCESS_TOKEN_SECONDS,
        "jti": secrets.token_urlsafe(16),
    }, separators=(",", ":")).encode())
    signing_input = f"{header}.{claims}"
    signature = hmac.new(main_module.SECRET_KEY.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64encode(signature)}"


def _decode_access_token(token: str) -> dict:
    try:
        header, claims, signature = token.split(".")
        signing_input = f"{header}.{claims}"
        expected = hmac.new(main_module.SECRET_KEY.encode(), signing_input.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64decode(signature)):
            raise ValueError
        parsed_header = json.loads(_b64decode(header))
        payload = json.loads(_b64decode(claims))
        if parsed_header != {"alg": "HS256", "typ": "JWT"}:
            raise ValueError
        if int(payload["exp"]) <= int(_utc_now().timestamp()):
            raise ValueError
        int(payload["sub"])
        if not isinstance(payload["sid"], str):
            raise ValueError
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, base64.binascii.Error):
        raise HTTPException(status_code=401, detail="Access token is invalid or expired") from None


def _issue_api_tokens(db: Session, user: User) -> tuple[str, str, ApiTokenSession]:
    refresh = secrets.token_urlsafe(48)
    session = ApiTokenSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        refresh_token_hash=_hash_secret(refresh),
        expires_at=_utc_now() + timedelta(days=REFRESH_TOKEN_DAYS),
    )
    db.add(session)
    db.flush()
    return _create_access_token(user, session.id), refresh, session


def _set_refresh_cookie(response: Response, token: str, expires_at: datetime) -> None:
    max_age = max(0, int((expires_at - _utc_now()).total_seconds()))
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=main_module.COOKIE_SECURE,
        samesite=main_module.COOKIE_SAMESITE,
        path="/api/v1/identity",
    )


def _origin_key(value: str) -> tuple[str, str, int] | None:
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return None
        scheme = parsed.scheme.lower()
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError:
        return None
    return scheme, parsed.hostname.lower(), port


def _require_allowed_origin(request: Request) -> None:
    configured_base = os.getenv("PUBLIC_BASE_URL", "").strip()
    expected_origin = configured_base or str(request.base_url)
    supplied_origin = request.headers.get("origin", "")
    allowed_origins = [*main_module.CORS_ORIGINS, expected_origin]
    supplied_key = _origin_key(supplied_origin)
    if not supplied_key or not any(_origin_key(origin) == supplied_key for origin in allowed_origins):
        raise HTTPException(status_code=403, detail="An allowed origin is required")


def _user_payload(user: User) -> dict:
    return {"id": user.id, "name": user.display_name, "email": user.email, "role": user.role}


def current_feature_user(request: Request, db: Session = Depends(get_db)) -> User:
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        claims = _decode_access_token(authorization[7:].strip())
        session = db.get(ApiTokenSession, claims["sid"])
        if not session or session.user_id != int(claims["sub"]) or session.revoked_at or _as_utc(session.expires_at) <= _utc_now():
            raise HTTPException(status_code=401, detail="Access token is invalid or expired")
        user = db.get(User, session.user_id)
        if not user or not user.is_active or user.deleted_at or user.email_verified_at is None:
            raise HTTPException(status_code=401, detail="Account is unavailable or email verification is required")
        request.state.feature_bearer_auth = True
        return user

    user = main_module.require_user(request, db)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        main_module.require_csrf(request, user)
    request.state.feature_bearer_auth = False
    return user


class RegisterPayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value):
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Name must contain at least two characters")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        if not (any(c.islower() for c in value) and any(c.isupper() for c in value)
                and any(c.isdigit() for c in value) and any(not c.isalnum() and not c.isspace() for c in value)):
            raise ValueError("Password must include uppercase and lowercase letters, a number, and a symbol")
        return value


class LoginPayload(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class VerificationResendPayload(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class VerificationPayload(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class ShortUrlCreate(BaseModel):
    target_url: str = Field(min_length=8, max_length=2048)
    alias: str | None = Field(default=None, min_length=3, max_length=40)
    expires_at: datetime | None = None

    @field_validator("target_url")
    @classmethod
    def validate_target(cls, value):
        parsed = urlsplit(value.strip())
        hostname = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme != "https" or not hostname or parsed.username or parsed.password:
            raise ValueError("Target must be a valid HTTPS URL without embedded credentials")
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal", ".test")):
                raise ValueError("Target must not use a local or internal hostname")
        else:
            if not address.is_global:
                raise ValueError("Target must not use a local or internal IP address")
        return value.strip()

    @field_validator("alias")
    @classmethod
    def validate_alias(cls, value):
        if value is not None and (not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", value) or value.lower() in {"api", "admin", "docs", "s"}):
            raise ValueError("Alias must use 3-40 letters, digits, hyphens, or underscores")
        return value

    @field_validator("expires_at")
    @classmethod
    def validate_expiration(cls, value):
        if value is not None:
            if value.tzinfo is None or value <= _utc_now() or value > _utc_now() + timedelta(days=3650):
                raise ValueError("Expiration must be timezone-aware, in the future, and within ten years")
        return value


class ConversationCreate(BaseModel):
    participant_ids: list[int] = Field(min_length=1, max_length=99)
    name: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return " ".join(value.split()) if value else None


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def clean_body(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value


class BookingSlotCreate(BaseModel):
    resource_key: str = Field(min_length=1, max_length=120)
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(ge=1, le=1000)

    @field_validator("resource_key")
    @classmethod
    def clean_resource(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("Resource key cannot be blank")
        return value

    @model_validator(mode="after")
    def validate_interval(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None or self.ends_at <= self.starts_at:
            raise ValueError("Slot start and end must be timezone-aware and end after start")
        return self


class BookingCreate(BaseModel):
    slot_id: int = Field(gt=0)


def _send_verification_link(user: User, token: str) -> bool:
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not public_base or (main_module.ENVIRONMENT == "production" and not public_base.startswith("https://")):
        return False
    link = f"{public_base}/api/v1/identity/verify-email?token={token}"
    safe_link = html.escape(link, quote=True)
    return send_email(
        str(user.email),
        "Verify your CCRC EBS account",
        f'<p>Hello {html.escape(user.display_name or "member")},</p><p><a href="{safe_link}">Verify your email address</a></p>'
        f"<p>This one-use link expires in {VERIFY_TOKEN_HOURS} hours. If you did not request this account, ignore this message.</p>",
        f"Verify your email address: {link}\nThis one-use link expires in {VERIFY_TOKEN_HOURS} hours.",
    )


def _new_verification_link(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(48)
    db.add(AccountVerificationLink(
        user_id=user.id,
        token_hash=_hash_secret(token),
        expires_at=_utc_now() + timedelta(hours=VERIFY_TOKEN_HOURS),
    ))
    return token


@feature_router.post("/api/v1/identity/register", status_code=status.HTTP_201_CREATED, tags=["identity"])
def register_identity(payload: RegisterPayload, request: Request, db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.member_registration_windows, limit=5, window_seconds=3600)
    email = str(payload.email).lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    role = db.scalar(select(Role).where(Role.name == "member"))
    if role is None:
        raise HTTPException(status_code=503, detail="Member role configuration is unavailable")
    user = User(
        display_name=payload.name,
        email=email,
        password_hash=password_hasher.hash(payload.password),
        role="member",
        role_id=role.id,
        is_active=True,
        email_verified_at=None,
    )
    db.add(user)
    try:
        db.flush()
        db.add(MemberProfile(user_id=user.id, display_name=payload.name))
        verification_token = _new_verification_link(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    if not _send_verification_link(user, verification_token):
        raise HTTPException(status_code=503, detail="Account created, but verification email could not be delivered. Request a new link after configuring email delivery.")
    return {"data": {"message": "Check your email to verify the account before signing in."}}


@feature_router.post("/api/v1/identity/verification/resend", status_code=status.HTTP_202_ACCEPTED, tags=["identity"])
def resend_identity_verification(payload: VerificationResendPayload, request: Request, db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.email_registration_windows, limit=5, window_seconds=3600)
    user = db.scalar(select(User).where(func.lower(User.email) == str(payload.email).lower(), User.role == "member"))
    if user and user.is_active and user.deleted_at is None and user.email_verified_at is None:
        db.execute(update(AccountVerificationLink).where(
            AccountVerificationLink.user_id == user.id,
            AccountVerificationLink.used_at.is_(None),
        ).values(used_at=_utc_now()))
        token = _new_verification_link(db, user)
        db.commit()
        if not _send_verification_link(user, token):
            raise HTTPException(status_code=503, detail="Verification email delivery is unavailable")
    return {"data": {"message": "If the account needs verification, a new link has been sent."}}


@feature_router.get("/api/v1/identity/verify-email", response_class=HTMLResponse, tags=["identity"])
def show_email_verification(token: str = Query(min_length=32, max_length=256), db: Session = Depends(get_db)):
    link = db.scalar(select(AccountVerificationLink).where(
        AccountVerificationLink.token_hash == _hash_secret(token),
        AccountVerificationLink.used_at.is_(None),
        AccountVerificationLink.expires_at > _utc_now(),
    ))
    if link is None:
        raise HTTPException(status_code=400, detail="Verification link is invalid or expired")
    safe_token = html.escape(token, quote=True)
    return HTMLResponse(
        "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='referrer' content='no-referrer'>"
        "<title>Verify account</title><body><main><h1>Verify your email</h1>"
        f"<form method='post' action='/api/v1/identity/verify-email/confirm'><input type='hidden' name='token' value='{safe_token}'>"
        "<button type='submit'>Confirm email address</button></form>"
        "</main></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        },
    )


def _consume_verification_link(token: str, db: Session) -> dict:
    token_hash = _hash_secret(token)
    link = db.scalar(select(AccountVerificationLink).where(
        AccountVerificationLink.token_hash == token_hash,
        AccountVerificationLink.used_at.is_(None),
        AccountVerificationLink.expires_at > _utc_now(),
    ).with_for_update())
    if link is None:
        raise HTTPException(status_code=400, detail="Verification link is invalid, expired, or already used")
    user = db.get(User, link.user_id)
    if not user or user.role != "member" or not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="Verification link is invalid or expired")
    result = db.execute(update(AccountVerificationLink).where(
        AccountVerificationLink.id == link.id,
        AccountVerificationLink.used_at.is_(None),
        AccountVerificationLink.expires_at > _utc_now(),
    ).values(used_at=_utc_now()).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Verification link is invalid, expired, or already used")
    user.email_verified_at = _utc_now()
    db.commit()
    return {"data": {"message": "Email verified. You can now sign in."}}


@feature_router.post("/api/v1/identity/verify-email", tags=["identity"])
def verify_identity_email(payload: VerificationPayload, db: Session = Depends(get_db)):
    return _consume_verification_link(payload.token, db)


@feature_router.post("/api/v1/identity/verify-email/confirm", response_class=HTMLResponse, tags=["identity"])
def confirm_identity_email_form(token: str = Form(min_length=32, max_length=256), db: Session = Depends(get_db)):
    _consume_verification_link(token, db)
    return HTMLResponse(
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Email verified</title>"
        "<body><main><h1>Email verified</h1><p>You can now sign in.</p></main></body></html>",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        },
    )


@feature_router.post("/api/v1/identity/login", tags=["identity"])
def login_identity(payload: LoginPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.login_windows, limit=10, window_seconds=900)
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    valid_password = False
    if user:
        try:
            valid_password = password_hasher.verify(user.password_hash, payload.password)
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            valid_password = False
    if not user or not valid_password or user.role != "member" or not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Verify your email before signing in")
    access_token, refresh_token, session = _issue_api_tokens(db, user)
    db.commit()
    _set_refresh_cookie(response, refresh_token, session.expires_at)
    response.headers["Cache-Control"] = "no-store"
    return {"data": {"access_token": access_token, "token_type": "bearer", "expires_in": ACCESS_TOKEN_SECONDS, "user": _user_payload(user)}}


@feature_router.post("/api/v1/identity/refresh", tags=["identity"])
def refresh_identity(request: Request, response: Response, db: Session = Depends(get_db)):
    _require_allowed_origin(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Refresh session is invalid or expired")
    current_hash = _hash_secret(token)
    session = db.scalar(select(ApiTokenSession).where(ApiTokenSession.refresh_token_hash == current_hash).with_for_update())
    if not session or session.revoked_at or _as_utc(session.expires_at) <= _utc_now():
        response.delete_cookie(REFRESH_COOKIE, path="/api/v1/identity", httponly=True, secure=main_module.COOKIE_SECURE, samesite=main_module.COOKIE_SAMESITE)
        raise HTTPException(status_code=401, detail="Refresh session is invalid or expired")
    user = db.get(User, session.user_id)
    if not user or not user.is_active or user.deleted_at or user.role != "member" or user.email_verified_at is None:
        session.revoked_at = _utc_now()
        db.commit()
        raise HTTPException(status_code=401, detail="Account is unavailable")
    rotated = secrets.token_urlsafe(48)
    new_expiration = _utc_now() + timedelta(days=REFRESH_TOKEN_DAYS)
    session_id = session.id
    updated = db.execute(update(ApiTokenSession).where(
        ApiTokenSession.id == session_id,
        ApiTokenSession.refresh_token_hash == current_hash,
        ApiTokenSession.revoked_at.is_(None),
        ApiTokenSession.expires_at > _utc_now(),
    ).values(refresh_token_hash=_hash_secret(rotated), expires_at=new_expiration).execution_options(synchronize_session=False))
    if updated.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Refresh session is invalid or expired")
    access_token = _create_access_token(user, session_id)
    db.commit()
    _set_refresh_cookie(response, rotated, new_expiration)
    response.headers["Cache-Control"] = "no-store"
    return {"data": {"access_token": access_token, "token_type": "bearer", "expires_in": ACCESS_TOKEN_SECONDS}}


@feature_router.post("/api/v1/identity/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["identity"])
def logout_identity(request: Request, response: Response, db: Session = Depends(get_db)):
    _require_allowed_origin(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        session = db.scalar(select(ApiTokenSession).where(ApiTokenSession.refresh_token_hash == _hash_secret(token)))
        if session and session.revoked_at is None:
            session.revoked_at = _utc_now()
            db.commit()
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/identity", httponly=True, secure=main_module.COOKIE_SECURE, samesite=main_module.COOKIE_SAMESITE)
    response.headers["Cache-Control"] = "no-store"
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@feature_router.get("/api/v1/identity/me", tags=["identity"])
def identity_me(user: User = Depends(current_feature_user)):
    return {"data": _user_payload(user)}


@feature_router.post("/api/v1/short-urls", status_code=status.HTTP_201_CREATED, tags=["short URLs"])
def create_short_url(payload: ShortUrlCreate, request: Request, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.request_windows, limit=30, window_seconds=3600)
    for attempt in range(3):
        code = payload.alias or secrets.token_urlsafe(7).replace("=", "")
        if db.get(ShortUrl, code) is not None:
            if payload.alias:
                raise HTTPException(status_code=409, detail="That alias is already in use")
            continue
        short_url = ShortUrl(code=code, owner_user_id=user.id, target_url=payload.target_url, expires_at=payload.expires_at)
        db.add(short_url)
        try:
            db.commit()
            base_url = os.getenv("PUBLIC_BASE_URL", str(request.base_url).rstrip("/"))
            return {"data": {"code": code, "short_url": f"{base_url.rstrip('/')}/s/{code}", "target_url": short_url.target_url, "expires_at": short_url.expires_at}}
        except IntegrityError:
            db.rollback()
            if payload.alias or attempt == 2:
                raise HTTPException(status_code=409, detail="That alias is already in use") from None
    raise HTTPException(status_code=503, detail="Unable to allocate a short URL")


@feature_router.get("/api/v1/short-urls/{code}/analytics", tags=["short URLs"])
def short_url_analytics(code: str, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    short_url = db.get(ShortUrl, code)
    if short_url is None or short_url.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Short URL not found")
    total = db.scalar(select(func.count()).select_from(ShortUrlClick).where(ShortUrlClick.code == code)) or 0
    clicks = db.scalars(select(ShortUrlClick).where(ShortUrlClick.code == code).order_by(ShortUrlClick.created_at.desc()).limit(100)).all()
    return {"data": {"code": code, "total_clicks": total, "clicks": [
        {"timestamp": click.created_at, "referrer": click.referrer, "user_agent": click.user_agent}
        for click in clicks
    ]}}


@feature_router.get("/s/{code}", include_in_schema=False)
def redirect_short_url(code: str, request: Request, db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.short_redirect_windows, limit=300, window_seconds=900)
    short_url = db.get(ShortUrl, code)
    if short_url is None:
        raise HTTPException(status_code=404, detail="Short URL not found")
    if short_url.expires_at is not None and _as_utc(short_url.expires_at) <= _utc_now():
        raise HTTPException(status_code=410, detail="Short URL has expired")
    raw_referrer = request.headers.get("referer", "")
    parsed_referrer = urlsplit(raw_referrer)
    referrer = None
    if parsed_referrer.scheme in {"http", "https"} and parsed_referrer.hostname:
        hostname = parsed_referrer.hostname
        if ":" in hostname:
            hostname = f"[{hostname}]"
        try:
            port = parsed_referrer.port
        except ValueError:
            port = None
        host = f"{hostname}:{port}" if port is not None else hostname
        referrer = f"{parsed_referrer.scheme}://{host}{parsed_referrer.path}"[:512]
    user_agent = re.sub(r"[\r\n\x00-\x1f]", "", request.headers.get("user-agent", ""))[:256] or None
    db.add(ShortUrlClick(code=code, referrer=referrer, user_agent=user_agent))
    db.commit()
    return RedirectResponse(short_url.target_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT, headers={"Cache-Control": "no-store"})


def _conversation_member(db: Session, conversation_id: int, user_id: int) -> bool:
    return db.get(ChatParticipant, (conversation_id, user_id)) is not None


def _message_payload(message: ChatMessage) -> dict:
    return {"id": message.id, "conversation_id": message.conversation_id, "sender_id": message.sender_id,
            "body": message.body, "created_at": message.created_at.isoformat() if message.created_at else None}


@feature_router.post("/api/v1/chat/conversations", status_code=status.HTTP_201_CREATED, tags=["chat"])
def create_conversation(payload: ConversationCreate, request: Request, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.chat_conversation_windows, limit=20, window_seconds=3600)
    participant_ids = set(payload.participant_ids)
    participant_ids.add(user.id)
    if len(participant_ids) < 2:
        raise HTTPException(status_code=422, detail="A conversation requires at least one other participant")
    participants = db.scalars(select(User).where(User.id.in_(participant_ids), User.is_active.is_(True), User.deleted_at.is_(None))).all()
    if {participant.id for participant in participants} != participant_ids:
        raise HTTPException(status_code=404, detail="One or more participants are unavailable")
    conversation = ChatConversation(name=payload.name, is_group=len(participant_ids) > 2, created_by=user.id)
    db.add(conversation)
    db.flush()
    db.add_all([ChatParticipant(conversation_id=conversation.id, user_id=participant_id) for participant_id in sorted(participant_ids)])
    db.commit()
    return {"data": {"id": conversation.id, "name": conversation.name, "is_group": conversation.is_group, "participant_ids": sorted(participant_ids), "created_at": conversation.created_at}}


@feature_router.get("/api/v1/chat/conversations", tags=["chat"])
def list_conversations(user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    conversations = db.scalars(
        select(ChatConversation).join(ChatParticipant, ChatParticipant.conversation_id == ChatConversation.id)
        .where(ChatParticipant.user_id == user.id).order_by(ChatConversation.created_at.desc())
    ).all()
    return {"data": [
        {"id": item.id, "name": item.name, "is_group": item.is_group,
         "participant_ids": list(db.scalars(select(ChatParticipant.user_id).where(ChatParticipant.conversation_id == item.id))),
         "created_at": item.created_at}
        for item in conversations
    ]}


@feature_router.get("/api/v1/chat/conversations/{conversation_id}/messages", tags=["chat"])
def list_messages(conversation_id: int, offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=100), user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    if not _conversation_member(db, conversation_id, user.id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
                          .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).offset(offset).limit(limit)).all()
    return {"data": [_message_payload(message) for message in reversed(messages)], "pagination": {"offset": offset, "limit": limit}}


@feature_router.post("/api/v1/chat/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED, tags=["chat"])
def create_message(conversation_id: int, payload: MessageCreate, request: Request, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.chat_message_windows, limit=120, window_seconds=900)
    if not _conversation_member(db, conversation_id, user.id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    message = ChatMessage(conversation_id=conversation_id, sender_id=user.id, body=payload.body)
    db.add(message)
    db.commit()
    db.refresh(message)
    return {"data": _message_payload(message)}


@feature_router.post("/api/v1/chat/conversations/{conversation_id}/read", tags=["chat"])
def mark_conversation_read(conversation_id: int, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    participant = db.get(ChatParticipant, (conversation_id, user.id))
    if participant is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    participant.last_read_at = _utc_now()
    db.commit()
    return {"data": {"conversation_id": conversation_id, "last_read_at": participant.last_read_at}}


@feature_router.post("/api/v1/chat/socket-ticket", tags=["chat"])
def create_socket_ticket(user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    ticket = secrets.token_urlsafe(32)
    db.add(ChatSocketTicket(token_hash=_hash_secret(ticket), user_id=user.id, expires_at=_utc_now() + timedelta(seconds=30)))
    db.commit()
    return {"data": {"ticket": ticket, "expires_in": 30, "websocket_path": "/api/v1/chat/ws"}}


def _consume_socket_ticket(ticket: str) -> int | None:
    db = SessionLocal()
    try:
        now = _utc_now()
        token_hash = _hash_secret(ticket)
        result = db.execute(update(ChatSocketTicket).where(
            ChatSocketTicket.token_hash == token_hash,
            ChatSocketTicket.used_at.is_(None),
            ChatSocketTicket.expires_at > now,
        ).values(used_at=now))
        if result.rowcount != 1:
            db.rollback()
            return None
        record = db.get(ChatSocketTicket, token_hash)
        user = db.get(User, record.user_id) if record else None
        if not user or not user.is_active or user.deleted_at:
            db.rollback()
            return None
        user_id = user.id
        db.commit()
        return user_id
    except SQLAlchemyError:
        db.rollback()
        return None
    finally:
        db.close()


async def _broadcast(conversation_id: int, payload: dict) -> None:
    async with _socket_lock:
        sockets = tuple(_active_chat_sockets.get(conversation_id, ()))
    for socket in sockets:
        try:
            await socket.send_json(payload)
        except (RuntimeError, WebSocketDisconnect):
            async with _socket_lock:
                _active_chat_sockets.get(conversation_id, set()).discard(socket)


@feature_router.websocket("/api/v1/chat/ws")
async def chat_websocket(websocket: WebSocket, ticket: str = Query(min_length=32, max_length=128)):
    user_id = _consume_socket_ticket(ticket)
    if user_id is None:
        await websocket.close(code=1008, reason="Invalid or expired socket ticket")
        return
    await websocket.accept()
    _socket_user_ids[websocket] = user_id
    joined: set[int] = set()
    await websocket.send_json({"type": "ready", "user_id": user_id})
    try:
        while True:
            message = await websocket.receive_json()
            if not isinstance(message, dict):
                await websocket.send_json({"type": "error", "detail": "Expected a JSON object"})
                continue
            event_type = message.get("type")
            if event_type == "message":
                try:
                    main_module._allow_request(websocket, main_module.chat_message_windows, limit=120, window_seconds=900)
                except HTTPException as exc:
                    await websocket.send_json({"type": "error", "detail": exc.detail})
                    await websocket.close(code=1013, reason="Message rate limit exceeded")
                    return
            try:
                conversation_id = int(message.get("conversation_id"))
            except (TypeError, ValueError):
                await websocket.send_json({"type": "error", "detail": "A valid conversation_id is required"})
                continue
            db = SessionLocal()
            try:
                if not _conversation_member(db, conversation_id, user_id):
                    await websocket.send_json({"type": "error", "detail": "Conversation not found"})
                    continue
                if event_type == "join":
                    joined.add(conversation_id)
                    async with _socket_lock:
                        _active_chat_sockets.setdefault(conversation_id, set()).add(websocket)
                    await _broadcast(conversation_id, {"type": "presence", "conversation_id": conversation_id, "user_id": user_id, "online": True})
                elif event_type == "message":
                    body = message.get("body")
                    if not isinstance(body, str) or not body.strip() or len(body.strip()) > 4000:
                        await websocket.send_json({"type": "error", "detail": "Message must contain 1-4000 characters"})
                        continue
                    saved = ChatMessage(conversation_id=conversation_id, sender_id=user_id, body=body.strip())
                    db.add(saved)
                    db.commit()
                    db.refresh(saved)
                    await _broadcast(conversation_id, {"type": "message", **_message_payload(saved)})
                elif event_type == "read":
                    participant = db.get(ChatParticipant, (conversation_id, user_id))
                    participant.last_read_at = _utc_now()
                    db.commit()
                    await _broadcast(conversation_id, {"type": "read", "conversation_id": conversation_id, "user_id": user_id, "read_at": participant.last_read_at.isoformat()})
                elif event_type == "leave":
                    joined.discard(conversation_id)
                    async with _socket_lock:
                        _active_chat_sockets.get(conversation_id, set()).discard(websocket)
                    await _broadcast(conversation_id, {"type": "presence", "conversation_id": conversation_id, "user_id": user_id, "online": False})
                else:
                    await websocket.send_json({"type": "error", "detail": "Unknown event type"})
            finally:
                db.close()
    except WebSocketDisconnect:
        pass
    finally:
        _socket_user_ids.pop(websocket, None)
        for conversation_id in joined:
            async with _socket_lock:
                sockets = _active_chat_sockets.get(conversation_id, set())
                sockets.discard(websocket)
                if not sockets:
                    _active_chat_sockets.pop(conversation_id, None)
            await _broadcast(conversation_id, {"type": "presence", "conversation_id": conversation_id, "user_id": user_id, "online": False})


def _file_payload(record: StoredFile) -> dict:
    return {"id": record.id, "filename": record.original_name, "content_type": record.content_type, "size_bytes": record.size_bytes, "created_at": record.created_at}


@feature_router.post("/api/v1/files", status_code=status.HTTP_201_CREATED, tags=["files"])
async def upload_file(request: Request, file: UploadFile = File(...), user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    main_module._allow_request(request, main_module.file_upload_windows, limit=10, window_seconds=3600)
    claimed_type = (file.content_type or "").lower().strip()
    if claimed_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(status_code=415, detail="File type is not allowed")
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if not contents or len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is empty or exceeds the configured size limit")
    actual_type = detect_content_type(contents)
    if actual_type != claimed_type:
        raise HTTPException(status_code=415, detail="File content does not match the declared type")
    original_name = (file.filename or "file").replace("\\", "/").split("/")[-1]
    original_name = re.sub(r"[\x00-\x1f\x7f]", "", original_name).strip()[:255] or "file"
    file_id = str(uuid.uuid4())
    suffix = PurePosixPath(original_name).suffix[:20]
    key = f"{file_id}{suffix}"
    try:
        object_storage.put(key, contents, actual_type)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="File storage is temporarily unavailable") from exc
    record = StoredFile(id=file_id, owner_user_id=user.id, object_key=key, original_name=original_name,
                        content_type=actual_type, size_bytes=len(contents))
    db.add(record)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        try:
            object_storage.delete(key)
        except Exception:
            pass
        raise HTTPException(status_code=503, detail="File metadata could not be saved") from None
    db.refresh(record)
    return {"data": _file_payload(record)}


def _owned_file(db: Session, file_id: str, user: User) -> StoredFile:
    record = db.get(StoredFile, file_id)
    if record is None or record.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="File not found")
    return record


@feature_router.get("/api/v1/files", tags=["files"])
def list_files(user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    records = db.scalars(select(StoredFile).where(StoredFile.owner_user_id == user.id).order_by(StoredFile.created_at.desc()).limit(200)).all()
    return {"data": [_file_payload(record) for record in records]}


@feature_router.get("/api/v1/files/{file_id}", tags=["files"])
def preview_file(file_id: str, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    record = _owned_file(db, file_id, user)
    try:
        contents = object_storage.get(record.object_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="File storage is temporarily unavailable") from exc
    return StreamingResponse(iter([contents]), media_type=record.content_type, headers={
        "Content-Disposition": inline_content_disposition(record.original_name),
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, no-store",
    })


@feature_router.delete("/api/v1/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["files"])
def delete_file(file_id: str, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    record = _owned_file(db, file_id, user)
    try:
        object_storage.delete(record.object_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="File storage is temporarily unavailable") from exc
    db.delete(record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _slot_payload(slot: BookingSlot) -> dict:
    return {"id": slot.id, "resource_key": slot.resource_key, "starts_at": _as_utc(slot.starts_at), "ends_at": _as_utc(slot.ends_at),
            "capacity": slot.capacity, "reserved_count": slot.reserved_count,
            "remaining_capacity": max(0, slot.capacity - slot.reserved_count), "is_open": slot.is_open}


def _require_booking_manager(db: Session, user: User) -> None:
    main_module.require_permission(db, user, "events:manage")


@feature_router.post("/api/v1/bookings/slots", status_code=status.HTTP_201_CREATED, tags=["bookings"])
def create_booking_slot(payload: BookingSlotCreate, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    _require_booking_manager(db, user)
    if payload.starts_at <= _utc_now():
        raise HTTPException(status_code=422, detail="Booking slots must start in the future")
    slot = BookingSlot(
        resource_key=payload.resource_key,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        capacity=payload.capacity,
        reserved_count=0,
        is_open=True,
        created_by=user.id,
    )
    db.add(slot)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A slot for this resource and time already exists") from None
    db.refresh(slot)
    return {"data": _slot_payload(slot)}


@feature_router.get("/api/v1/bookings/slots", tags=["bookings"])
def list_booking_slots(
    starts_after: datetime | None = Query(default=None),
    starts_before: datetime | None = Query(default=None),
    user: User = Depends(current_feature_user),
    db: Session = Depends(get_db),
):
    del user
    if (starts_after and starts_after.tzinfo is None) or (starts_before and starts_before.tzinfo is None):
        raise HTTPException(status_code=422, detail="Slot filters must include a timezone")
    if starts_after and starts_before and starts_after >= starts_before:
        raise HTTPException(status_code=422, detail="starts_after must be earlier than starts_before")
    filters = [BookingSlot.is_open.is_(True), BookingSlot.starts_at > _utc_now(), BookingSlot.reserved_count < BookingSlot.capacity]
    if starts_after:
        filters.append(BookingSlot.starts_at >= starts_after)
    if starts_before:
        filters.append(BookingSlot.starts_at < starts_before)
    slots = db.scalars(select(BookingSlot).where(*filters).order_by(BookingSlot.starts_at).limit(200)).all()
    return {"data": [_slot_payload(slot) for slot in slots]}


@feature_router.post("/api/v1/bookings", status_code=status.HTTP_201_CREATED, tags=["bookings"])
def create_booking(payload: BookingCreate, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    slot_id = payload.slot_id
    now = _utc_now()
    try:
        # A no-op row update serializes this member's reservation checks on PostgreSQL
        # and SQLite, including bookings for two different overlapping slots.
        db.execute(update(User).where(User.id == user.id).values(id=User.id))
        slot = db.scalar(select(BookingSlot).where(BookingSlot.id == slot_id).with_for_update())
        if slot is None or not slot.is_open or _as_utc(slot.starts_at) <= now or slot.reserved_count >= slot.capacity:
            db.rollback()
            raise HTTPException(status_code=409, detail="Slot is unavailable or full")

        existing = db.scalar(select(Booking).where(
            Booking.slot_id == slot_id,
            Booking.user_id == user.id,
        ).with_for_update())
        if existing and existing.status == "confirmed":
            db.rollback()
            raise HTTPException(status_code=409, detail="You already have a booking for this slot")

        overlapping = db.scalar(
            select(Booking.id)
            .join(BookingSlot, BookingSlot.id == Booking.slot_id)
            .where(
                Booking.user_id == user.id,
                Booking.status == "confirmed",
                BookingSlot.resource_key == slot.resource_key,
                BookingSlot.starts_at < slot.ends_at,
                BookingSlot.ends_at > slot.starts_at,
            )
            .limit(1)
        )
        if overlapping is not None:
            db.rollback()
            raise HTTPException(status_code=409, detail="You already have an overlapping booking for this resource")

        claimed = db.execute(update(BookingSlot).where(
            BookingSlot.id == slot_id,
            BookingSlot.is_open.is_(True),
            BookingSlot.starts_at > now,
            BookingSlot.reserved_count < BookingSlot.capacity,
        ).values(reserved_count=BookingSlot.reserved_count + 1).execution_options(synchronize_session=False))
        if claimed.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="Slot is unavailable or full")
        if existing:
            existing.status = "confirmed"
            existing.cancelled_at = None
            booking = existing
        else:
            booking = Booking(slot_id=slot_id, user_id=user.id, status="confirmed")
            db.add(booking)
        db.commit()
        db.refresh(booking)
        return {"data": {"id": booking.id, "slot_id": booking.slot_id, "status": booking.status, "created_at": booking.created_at}}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Booking conflicts with an existing reservation") from None
    except OperationalError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slot is being reserved concurrently; retry the request") from None


@feature_router.get("/api/v1/bookings", tags=["bookings"])
def list_bookings(user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Booking, BookingSlot).join(BookingSlot, BookingSlot.id == Booking.slot_id)
                      .where(Booking.user_id == user.id).order_by(Booking.created_at.desc()).limit(200)).all()
    return {"data": [{"id": booking.id, "status": booking.status, "created_at": booking.created_at,
                       "cancelled_at": booking.cancelled_at, "slot": _slot_payload(slot)} for booking, slot in rows]}


@feature_router.delete("/api/v1/bookings/{booking_id}", tags=["bookings"])
def cancel_booking(booking_id: int, user: User = Depends(current_feature_user), db: Session = Depends(get_db)):
    db.execute(update(User).where(User.id == user.id).values(id=User.id))
    booking = db.scalar(select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id, Booking.status == "confirmed").with_for_update())
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    now = _utc_now()
    cancelled = db.execute(update(Booking).where(
        Booking.id == booking_id, Booking.user_id == user.id, Booking.status == "confirmed",
    ).values(status="cancelled", cancelled_at=now).execution_options(synchronize_session=False))
    released = db.execute(update(BookingSlot).where(
        BookingSlot.id == booking.slot_id, BookingSlot.reserved_count > 0,
    ).values(reserved_count=BookingSlot.reserved_count - 1).execution_options(synchronize_session=False))
    if cancelled.rowcount != 1 or released.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Booking could not be cancelled safely")
    db.commit()
    return {"data": {"id": booking_id, "status": "cancelled"}}
