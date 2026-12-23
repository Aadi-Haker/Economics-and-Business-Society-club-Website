import hashlib
import hmac
import csv
from contextlib import asynccontextmanager
from html import escape as xml_escape
import io
import json
import math
import os
import re
import secrets
import time
import warnings
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path
from typing import BinaryIO, Literal
from urllib.parse import urlparse
from uuid import uuid4

import anyio
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import InvalidToken
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import String, and_, cast, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from . import models
from .authorization import (
    get_role,
    has_event_assignment,
    has_permission,
    is_bod_reviewer,
    list_user_permissions,
    require_any_permission,
    require_event_assignment,
    require_permission,
    set_user_role,
)
from .database import Base, engine, get_db
from .email_service import notify_application_status, notify_contact_message, notify_contact_reply, notify_event_registration, notify_new_application, notify_password_reset
from .email_validation import EmailDomainError, validate_contact_email
from .homepage_defaults import DEFAULT_HOMEPAGE_SECTIONS
from .member_ordering import member_ordering
from .models import (
    AdminMfaCredential,
    Announcement,
    ActivityLog,
    AdminSession,
    AnnouncementApproval,
    ApplicationStatusHistory,
    ContactMessage,
    ContactReply,
    Event,
    EventApproval,
    EventAssignment,
    EventTask,
    MemberProfile,
    EventRegistration,
    GalleryCategory,
    GalleryItem,
    Member,
    MemberYear,
    MfaLoginChallenge,
    MfaRecoveryCode,
    MembershipApplication,
    Notification,
    SupportTicket,
    SupportTicketMessage,
    BackgroundJob,
    PasswordResetToken,
    Role,
    RolePermission,
    SiteContent,
    SystemSetting,
    User,
)
from .observability import MetricsRoute, RequestMetrics, RequestMetricsMiddleware
from .reporting import build_report, render_csv, render_pdf, render_xlsx
from .rbac_catalog import CUSTOM_ROLE_FORBIDDEN_PERMISSIONS, PERMISSION_DESCRIPTIONS, ROLE_LABELS
from .worker import WORKER_HEARTBEAT_KEY
from .mfa import (
    DEVELOPMENT_MFA_ENCRYPTION_KEY,
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    make_totp_code,
    provisioning_uri,
    qr_code_data_uri,
    recovery_code_digest,
    validate_encryption_key,
    verify_totp,
)
from .schemas import (
    ApplicationCreate,
    ApplicationStatusUpdate,
    ApprovalDecision,
    AnnouncementCreate,
    AdminUserCreate,
    AdminUserPasswordChange,
    AdminUserUpdate,
    ContactCreate,
    ContactReplyCreate,
    ContactStatusUpdate,
    CustomRoleCreate,
    CustomRoleUpdate,
    EventCreate,
    EventAssignmentCreate,
    EventRegistrationCreate,
    EventRegistrationStatusUpdate,
    EventTaskCreate,
    EventTaskStatusUpdate,
    GalleryCategoryCreate,
    GalleryCreate,
    LoginRequest,
    MfaLoginVerify,
    MemberCreate,
    MemberYearCreate,
    MemberProfileUpdate,
    MemberRegistrationCreate,
    PasswordChange,
    PasswordResetComplete,
    PasswordResetRequest,
    SupportTicketCreate,
    SupportTicketReplyCreate,
    SupportTicketUpdate,
    HomepageUpdate,
    SiteContentCreate,
    SiteSettingsUpdate,
)


APP_VERSION = "1.9.0"
PROTECTED_AUDIT_ACTIONS = ("delete_audit_record", "clear_audit_log")
DEFAULT_SITE_SETTINGS = {
    "site_name": "Economics And Business Society",
    "site_tagline": "Learn practical skills, share ideas and build confidence alongside your peers. Join a friendly community of students learning, debating and growing together.",
    "primary_color": "#10234e",
    "accent_color": "#d5a53e",
    "navigation_items": [
        {"label": "Home", "url": "/", "visible": True},
        {"label": "About", "url": "/about", "visible": True},
        {"label": "Events", "url": "/events", "visible": True},
        {"label": "Members", "url": "/committee", "visible": True},
        {"label": "Gallery", "url": "/gallery", "visible": True},
        {"label": "Contact", "url": "/contact", "visible": True},
        {"label": "Join Us", "url": "/join", "visible": True},
    ],
    "contact_email": "ccrcebs25@gmail.com",
    "contact_phone": "+977 984-9319082",
    "contact_address": "CCRC, Balkumari, Lalitpur, Nepal",
    "logo_url": "/assets/logo.jpeg",
    "footer_description": "Official website of CCRC Economics And Business Society club. Learn practical skills, share ideas and build confidence alongside your peers.",
    "footer_copyright": "© {year} Economics And Business Society. All rights reserved.",
    "footer_navigation_heading": "Navigation",
    "footer_contact_heading": "Get in touch",
    "footer_credit_text": "Designed and developed by Aaditya Kumar Pandey",
    "footer_credit_url": "https://www.instagram.com/aadi_32121/",
    "footer_links": [
        {"label": "Home", "url": "/", "visible": True},
        {"label": "Events", "url": "/events", "visible": True},
        {"label": "Our Team", "url": "/committee", "visible": True},
        {"label": "Join Club", "url": "/join", "visible": True},
    ],
    "facebook_url": "https://www.facebook.com/share/195ZUF37Gx/",
    "instagram_url": "https://www.instagram.com/ccrc_ebs/",
    "college_url": "https://ccrc.edu.np/",
    "college_logo_url": "/assets/CCRCLogo.webp",
}
SITE_SETTING_DESCRIPTIONS = {
    "site_name": "Public name used in the website header and browser title",
    "site_tagline": "Main homepage introduction shown beneath the hero heading",
    "primary_color": "Primary brand color used by public website components",
    "accent_color": "Accent brand color used by public website components",
    "navigation_items": "Ordered public header links; external links must use HTTPS",
    "contact_email": "Public contact email displayed on the homepage contact section",
    "contact_phone": "Public contact phone displayed on the homepage contact section",
    "contact_address": "Public office address displayed on the homepage contact section",
    "logo_url": "Public header and footer logo image URL or site path",
    "footer_description": "Public footer description",
    "footer_copyright": "Public footer copyright text; {year} is replaced with the current year",
    "footer_navigation_heading": "Public footer navigation heading",
    "footer_contact_heading": "Public footer contact heading",
    "footer_credit_text": "Public footer designer credit text",
    "footer_credit_url": "Public footer designer credit destination",
    "footer_links": "Ordered public footer navigation links",
    "facebook_url": "Public Facebook profile URL",
    "instagram_url": "Public Instagram profile URL",
    "college_url": "Public college website URL",
    "college_logo_url": "Public college footer logo image URL or site path",
}
HOMEPAGE_DRAFT_SETTING = "public_homepage_draft"
HOMEPAGE_PUBLISHED_SETTING = "public_homepage_published"
SESSION_COOKIE = "ccrc_session"
try:
    SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
except ValueError as exc:
    raise RuntimeError("SESSION_HOURS must be between 1 and 24") from exc
secure_cookie_setting = os.getenv("COOKIE_SECURE", "false").strip().lower()
if secure_cookie_setting not in {"true", "false"}:
    raise RuntimeError("COOKIE_SECURE must be either true or false")
COOKIE_SECURE = secure_cookie_setting == "true"
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "strict").strip().lower()
if COOKIE_SAMESITE not in {"strict", "lax", "none"}:
    raise RuntimeError("COOKIE_SAMESITE must be strict, lax, or none")
try:
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
except ValueError as exc:
    raise RuntimeError("SMTP_PORT must be an integer between 1 and 65535") from exc
if not 1 <= SMTP_PORT <= 65535:
    raise RuntimeError("SMTP_PORT must be an integer between 1 and 65535")
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
EMAIL_FROM = os.getenv("SMTP_FROM_EMAIL", "").strip() or os.getenv("EMAIL_FROM", "").strip()
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
REDIS_URL = os.getenv("REDIS_URL", "").strip()
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
MFA_ENCRYPTION_KEY = os.getenv("MFA_ENCRYPTION_KEY", "").strip()
if ENVIRONMENT == "production":
    if not MFA_ENCRYPTION_KEY:
        raise RuntimeError("Production requires MFA_ENCRYPTION_KEY to protect administrator TOTP credentials")
    try:
        validate_encryption_key(MFA_ENCRYPTION_KEY)
    except (ValueError, UnicodeError):
        raise RuntimeError("MFA_ENCRYPTION_KEY must be a valid Fernet key; keep it stable across deployments") from None
else:
    MFA_ENCRYPTION_KEY = MFA_ENCRYPTION_KEY or DEVELOPMENT_MFA_ENCRYPTION_KEY
ALLOWED_HOSTS = [host.strip().lower() for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if host.strip()]
CORS_ORIGINS = [origin.strip().rstrip("/") for origin in os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
).split(",") if origin.strip()]
for cors_origin in CORS_ORIGINS:
    parsed_origin = urlparse(cors_origin)
    if (
        parsed_origin.scheme not in {"http", "https"}
        or not parsed_origin.netloc
        or parsed_origin.path
        or parsed_origin.query
        or parsed_origin.fragment
        or parsed_origin.username
        or parsed_origin.password
    ):
        raise RuntimeError("CORS_ORIGINS must contain comma-separated origins without paths or credentials")
if ENVIRONMENT not in {"development", "production"}:
    raise RuntimeError("ENVIRONMENT must be either development or production")
if not 1 <= SESSION_HOURS <= 24:
    raise RuntimeError("SESSION_HOURS must be between 1 and 24")
_configured_secret = os.getenv("SECRET_KEY")
if ENVIRONMENT == "production":
    production_secret = _configured_secret.strip() if _configured_secret else ""
    invalid_secret_markers = ("replace", "change-me", "changeme", "development", "placeholder", "example")
    if not production_secret or production_secret != _configured_secret or len(production_secret) < 32 or any(
        marker in production_secret.lower() for marker in invalid_secret_markers
    ):
        raise RuntimeError("Production requires an explicit, unique SECRET_KEY of at least 32 characters")
    database_url = os.getenv("DATABASE_URL", "").lower()
    if not database_url.startswith(("postgresql://", "postgresql+")):
        raise RuntimeError("Production requires PostgreSQL through DATABASE_URL")
    if not REDIS_URL:
        raise RuntimeError("Production requires REDIS_URL for distributed rate limiting")
    if not os.getenv("ALLOWED_HOSTS") or not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS or "testserver" in ALLOWED_HOSTS:
        raise RuntimeError("Production requires explicit ALLOWED_HOSTS; wildcard and test hosts are not allowed")
    public_url = urlparse(os.getenv("PUBLIC_BASE_URL", ""))
    public_host = (public_url.hostname or "").lower()
    if (
        public_url.scheme != "https"
        or not public_host
        or public_host in {"localhost", "127.0.0.1"}
        or any(marker in public_host for marker in ("example", "replace", "placeholder", "change-me", "changeme"))
        or public_host not in ALLOWED_HOSTS
    ):
        raise RuntimeError("Production requires an HTTPS PUBLIC_BASE_URL whose hostname is listed in ALLOWED_HOSTS")
    configured_sender = EMAIL_FROM
    email_sender = parseaddr(configured_sender)[1]
    placeholder_markers = ("example", "placeholder", "replace", "change-me", "changeme")
    if (
        not SMTP_HOST
        or not configured_sender
        or not email_sender
        or "@" not in email_sender
        or email_sender.startswith("@")
        or email_sender.endswith("@")
        or any(marker in f"{SMTP_HOST} {configured_sender}".lower() for marker in placeholder_markers)
    ):
        raise RuntimeError("Production requires a real SMTP_HOST and valid EMAIL_FROM for verification and recovery mail")
    if bool(SMTP_USERNAME) != bool(SMTP_PASSWORD):
        raise RuntimeError("SMTP_USERNAME and SMTP_PASSWORD must be configured together")
    if not COOKIE_SECURE:
        raise RuntimeError("Production requires COOKIE_SECURE=true and HTTPS termination")
    if not os.getenv("CORS_ORIGINS") or not CORS_ORIGINS or "*" in CORS_ORIGINS:
        raise RuntimeError("Production requires explicit CORS_ORIGINS; wildcard origins are not allowed")
    if any(urlparse(origin).scheme != "https" for origin in CORS_ORIGINS):
        raise RuntimeError("Production CORS_ORIGINS must use HTTPS")
    if any(marker in origin.lower() for origin in CORS_ORIGINS for marker in ("example", "replace", "placeholder", "change-me", "changeme")):
        raise RuntimeError("Production CORS_ORIGINS must contain real frontend origins")
    if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
        raise RuntimeError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
    SECRET_KEY = production_secret
else:
    SECRET_KEY = _configured_secret or secrets.token_urlsafe(48)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
password_hasher = PasswordHasher()
request_windows: dict[str, deque[float]] = defaultdict(deque)
member_registration_windows: dict[str, deque[float]] = defaultdict(deque)
email_registration_windows: dict[str, deque[float]] = defaultdict(deque)
support_ticket_email_windows: dict[str, deque[float]] = defaultdict(deque)
application_status_windows: dict[str, deque[float]] = defaultdict(deque)
login_windows: dict[str, deque[float]] = defaultdict(deque)
password_reset_windows: dict[str, deque[float]] = defaultdict(deque)
password_reset_completion_windows: dict[str, deque[float]] = defaultdict(deque)
file_upload_windows: dict[str, deque[float]] = defaultdict(deque)
short_redirect_windows: dict[str, deque[float]] = defaultdict(deque)
chat_conversation_windows: dict[str, deque[float]] = defaultdict(deque)
chat_message_windows: dict[str, deque[float]] = defaultdict(deque)
mfa_windows: dict[str, deque[float]] = defaultdict(deque)
rate_limit_redis = Redis.from_url(REDIS_URL, socket_connect_timeout=1, socket_timeout=1, decode_responses=True) if REDIS_URL else None
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = 250 * 1024 * 1024
try:
    MAX_MEDIA_STORAGE_BYTES = int(os.getenv("MEDIA_MAX_STORAGE_BYTES", str(10 * 1024 * 1024 * 1024)))
except ValueError as exc:
    raise RuntimeError("MEDIA_MAX_STORAGE_BYTES must be a positive integer") from exc
if MAX_MEDIA_STORAGE_BYTES <= 0:
    raise RuntimeError("MEDIA_MAX_STORAGE_BYTES must be a positive integer")
MEDIA_DIRECTORY = Path(os.getenv("MEDIA_DIRECTORY", PROJECT_ROOT.parent / "ccrc-media")).resolve()
IMAGE_MIME_TYPES = {
    "image/jpeg": ("JPEG", "jpg"),
    "image/png": ("PNG", "png"),
    "image/webp": ("WEBP", "webp"),
}
VIDEO_MIME_TYPES = {
    "video/mp4": "mp4",
    "video/webm": "webm",
    "video/ogg": "ogg",
}
MEDIA_MIME_TYPES = {**IMAGE_MIME_TYPES, **VIDEO_MIME_TYPES}
MEDIA_UPLOAD_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {
            mime_type: {"schema": {"type": "string", "format": "binary"}}
            for mime_type in MEDIA_MIME_TYPES
        },
    }
}
def _digest(value: str) -> str:
    return hmac.new(SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def _make_contact_challenge(issued_at: int | None = None) -> str:
    issued_at = int(time.time()) if issued_at is None else int(issued_at)
    nonce = secrets.token_urlsafe(16)
    signature = _digest(f"contact-challenge:{issued_at}:{nonce}")
    return f"{issued_at}.{nonce}.{signature}"


def _check_contact_challenge(token: str) -> None:
    try:
        issued_at_text, nonce, signature = token.split(".", 2)
        issued_at = int(issued_at_text)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Please refresh the page and try again.") from None
    expected = _digest(f"contact-challenge:{issued_at}:{nonce}")
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=400, detail="Please refresh the page and try again.")
    age = time.time() - issued_at
    if age < 3:
        raise HTTPException(status_code=400, detail="Please take a moment to review your message before sending.")
    if age > 8 * 60 * 60:
        raise HTTPException(status_code=400, detail="This form has expired. Refresh the page and try again.")


def _rate_limit_error(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(max(1, retry_after))},
    )


def _allow_request(request: Request, bucket: dict[str, deque[float]], limit: int, window_seconds: int) -> None:
    address = request.client.host if request.client else "unknown"
    if rate_limit_redis is not None:
        bucket_names = {
            id(request_windows): "public-submissions",
            id(member_registration_windows): "member-registration",
            id(email_registration_windows): "email-registration",
            id(support_ticket_email_windows): "support-ticket-email",
            id(application_status_windows): "application-status",
            id(login_windows): "login",
            id(password_reset_windows): "password-reset",
            id(password_reset_completion_windows): "password-reset-completion",
            id(file_upload_windows): "file-upload",
            id(short_redirect_windows): "short-redirect",
            id(chat_conversation_windows): "chat-conversation",
            id(chat_message_windows): "chat-message",
            id(mfa_windows): "mfa-login",
        }
        bucket_name = bucket_names.get(id(bucket), "requests")
        key = f"ccrc:rate:{_digest(bucket_name + ':' + address)}"
        script = "local count=redis.call('INCR',KEYS[1]); if count == 1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return count"
        try:
            count = int(rate_limit_redis.eval(script, 1, key, window_seconds))
            if count > limit:
                retry_after = int(rate_limit_redis.ttl(key))
                raise _rate_limit_error(retry_after if retry_after > 0 else window_seconds)
            return
        except HTTPException:
            raise
        except RedisError:
            if ENVIRONMENT == "production":
                raise HTTPException(status_code=503, detail="Request protection is temporarily unavailable") from None
    now = time.monotonic()
    attempts = bucket[address]
    while attempts and now - attempts[0] > window_seconds:
        attempts.popleft()
    if len(attempts) >= limit:
        retry_after = math.ceil(window_seconds - (now - attempts[0]))
        raise _rate_limit_error(retry_after)
    attempts.append(now)
    if len(bucket) > 10000:
        expired_keys = [key for key, values in bucket.items() if not values or now - values[-1] > window_seconds]
        for key in expired_keys:
            bucket.pop(key, None)


def _allow_email_action(email: str, action: str, limit: int, window_seconds: int) -> None:
    key = f"ccrc:rate:{_digest('email-' + action + ':' + email)}"
    if rate_limit_redis is not None:
        script = "local count=redis.call('INCR',KEYS[1]); if count == 1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return count"
        try:
            if int(rate_limit_redis.eval(script, 1, key, window_seconds)) > limit:
                raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
            return
        except HTTPException:
            raise
        except RedisError:
            if ENVIRONMENT == "production":
                raise HTTPException(status_code=503, detail="Request protection is temporarily unavailable") from None
    bucket = support_ticket_email_windows
    now = time.monotonic()
    attempts = bucket[email]
    while attempts and now - attempts[0] > window_seconds:
        attempts.popleft()
    if len(attempts) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
    attempts.append(now)

def _require_super_administrator(user: User) -> None:
    if user.role != "super_administrator":
        raise HTTPException(status_code=403, detail="Only a Super Administrator can manage privileged accounts")

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _audit_timestamp_text(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _session_expired(expires_at: datetime) -> bool:
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= _utc_now()


def _record_activity(
    db: Session,
    user_id: int,
    action: str,
    entity_type: str,
    reference: str | None = None,
    metadata: dict | None = None,
) -> None:
    audit_metadata = dict(metadata or {})
    actor = db.get(User, user_id) if user_id is not None else None
    if actor:
        audit_metadata.setdefault("actor_email", actor.email)
        audit_metadata.setdefault("actor_name", actor.display_name)
        audit_metadata.setdefault("actor_login_id", actor.login_id)
    db.flush()
    previous = db.execute(
        select(ActivityLog.entry_hash)
        .where(ActivityLog.entry_hash.is_not(None))
        .order_by(ActivityLog.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    now = _utc_now()
    payload = {
        "prev": previous or "",
        "user_id": user_id,
        "action": action,
        "entity_type": entity_type,
        "entity_reference": reference,
        "metadata": audit_metadata,
        "created_at": _audit_timestamp_text(now),
    }
    entry_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    db.add(ActivityLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_reference=reference,
        metadata_json=audit_metadata,
        prev_hash=previous,
        entry_hash=entry_hash,
        created_at=now,
    ))


def _record_notification_attempts(db: Session, notification_type: str, reference_id: str | None, attempts) -> None:
    if not attempts:
        return
    now = _utc_now()
    try:
        db.add_all([
            Notification(
                recipient=recipient,
                notification_type=notification_type,
                reference_id=reference_id,
                delivery_status="sent" if sent else "failed",
                error_message=None if sent else "Email delivery is unavailable or failed.",
                sent_at=now if sent else None,
            )
            for recipient, sent in attempts
        ])
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        warnings.warn("Notification delivery status could not be recorded.", RuntimeWarning, stacklevel=2)


def _auth_user_payload(db: Session, user: User) -> dict:
    role = db.get(Role, user.role_id) if user.role_id else None
    return {
        "id": user.id,
        "name": user.display_name,
        "email": user.email,
        "login_id": user.login_id,
        "role": user.role,
        "role_label": role.label if role else user.role.replace("_", " ").title(),
        "role_is_system": bool(role.is_system) if role else True,
        "permissions": list_user_permissions(db, user),
        "must_change_password": False,
    }


def _site_settings_payload(db: Session) -> dict:
    records = {
        setting.key: setting.value
        for setting in db.scalars(
            select(SystemSetting).where(
                SystemSetting.key.in_(DEFAULT_SITE_SETTINGS),
                SystemSetting.is_sensitive.is_(False),
            )
        ).all()
    }
    payload = {}
    for key, default in DEFAULT_SITE_SETTINGS.items():
        if key not in records:
            payload[key] = default
        elif key in {"navigation_items", "footer_links"}:
            try:
                value = json.loads(records[key] or "null")
            except (TypeError, json.JSONDecodeError):
                value = default
            payload[key] = value if isinstance(value, list) else default
        else:
            payload[key] = records[key]
    return payload


def _admin_site_settings_payload(db: Session) -> dict:
    payload = _site_settings_payload(db)
    payload["stored_keys"] = sorted(db.scalars(
        select(SystemSetting.key).where(
            SystemSetting.key.in_(DEFAULT_SITE_SETTINGS),
            SystemSetting.is_sensitive.is_(False),
        )
    ).all())
    return payload


def _homepage_default_config(db: Session | None = None) -> dict:
    sections = json.loads(json.dumps(DEFAULT_HOMEPAGE_SECTIONS))
    if db is not None:
        legacy_hero = db.scalar(
            select(SiteContent).where(
                SiteContent.section == "home",
                SiteContent.content_type == "hero",
                SiteContent.is_published.is_(True),
                SiteContent.deleted_at.is_(None),
            ).order_by(SiteContent.updated_at.desc())
        )
        if legacy_hero:
            hero = next(section for section in sections if section["key"] == "hero")
            hero.update(title=legacy_hero.title, body=legacy_hero.body, image_url=legacy_hero.image_url)
    return HomepageUpdate.model_validate({"sections": sections}).model_dump(mode="json")


def _without_removed_homepage_sections(config: dict) -> dict:
    removed_sections = {"intro", "join"}
    return {**config, "sections": [section for section in config["sections"] if section["key"] not in removed_sections]}


def _homepage_config(db: Session, key: str) -> tuple[dict, bool]:
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == key, SystemSetting.is_sensitive.is_(False)))
    if not setting or not setting.value:
        return _homepage_default_config(db), False
    try:
        config = HomepageUpdate.model_validate(json.loads(setting.value)).model_dump(mode="json")
        return _without_removed_homepage_sections(config), True
    except (TypeError, ValueError, json.JSONDecodeError):
        warnings.warn("Stored public homepage content is invalid; using safe defaults.", RuntimeWarning, stacklevel=2)
        return _homepage_default_config(db), False


def _save_homepage_setting(db: Session, key: str, config: dict, user: User) -> None:
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    if setting is None:
        setting = SystemSetting(key=key, description="Draft or published public homepage sections", is_sensitive=False)
        db.add(setting)
    setting.value = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    setting.is_sensitive = False
    setting.updated_by = user.id


def _homepage_change_summary(previous: dict, current: dict) -> tuple[list[str], dict[str, list[str]]]:
    previous_sections = {section["key"]: section for section in previous["sections"]}
    current_sections = {section["key"] for section in current["sections"]}
    changed_fields = {}
    for key in previous_sections.keys() - current_sections:
        changed_fields[key] = ["deleted"]
    for section in current["sections"]:
        before = previous_sections.get(section["key"], {})
        fields = sorted(
            name for name, value in section.items()
            if before.get(name) != value
        )
        if fields:
            changed_fields[section["key"]] = fields
    return sorted(changed_fields), changed_fields


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    session_and_user = db.execute(
        select(AdminSession, User)
        .join(User, User.id == AdminSession.user_id)
        .where(AdminSession.token_hash == _digest(token))
    ).one_or_none()
    if not session_and_user:
        raise HTTPException(status_code=401, detail="Session is invalid or expired")
    session, user = session_and_user
    if _session_expired(session.expires_at) or not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=401, detail="Session is invalid or expired")
    if user.role != "member" and session.mfa_verified_at is None:
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=401, detail="Staff session must be reauthenticated with MFA")
    request.state.admin_session = session
    return user


def require_csrf(request: Request, user: User = Depends(require_user)) -> User:
    csrf_token = request.headers.get("X-CSRF-Token", "")
    session = request.state.admin_session
    if not csrf_token or not hmac.compare_digest(_digest(csrf_token), session.csrf_hash):
        raise HTTPException(status_code=403, detail="CSRF token is missing or invalid")
    return user


def _create_admin_session(
    db: Session,
    user: User,
    response: Response,
    action: str = "login",
    mfa_verified_at: datetime | None = None,
) -> dict:
    token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    db.add(AdminSession(
        token_hash=_digest(token),
        csrf_hash=_digest(csrf_token),
        user_id=user.id,
        mfa_verified_at=mfa_verified_at,
        expires_at=_utc_now() + timedelta(hours=SESSION_HOURS),
    ))
    _record_activity(db, user.id, action, "user", str(user.id))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
    )
    return {"data": {"user": _auth_user_payload(db, user), "csrf_token": csrf_token}}


def _create_mfa_login_challenge(db: Session, user: User) -> dict:
    now = _utc_now()
    db.execute(delete(MfaLoginChallenge).where(MfaLoginChallenge.expires_at <= now))
    db.execute(delete(MfaLoginChallenge).where(MfaLoginChallenge.user_id == user.id))
    credential = db.scalar(select(AdminMfaCredential).where(AdminMfaCredential.user_id == user.id))
    challenge_token = secrets.token_urlsafe(48)
    setup_secret = None
    setup_ciphertext = None
    if credential is None:
        setup_secret = generate_totp_secret()
        setup_ciphertext = encrypt_secret(setup_secret, MFA_ENCRYPTION_KEY)
    db.add(MfaLoginChallenge(
        token_hash=_digest(challenge_token),
        user_id=user.id,
        setup_secret_ciphertext=setup_ciphertext,
        expires_at=now + timedelta(minutes=5),
    ))
    db.commit()
    result = {
        "data": {
            "mfa_required": True,
            "setup_required": credential is None,
            "challenge_token": challenge_token,
        }
    }
    if setup_secret is not None:
        account = user.login_id or user.email or f"staff-{user.id}"
        uri = provisioning_uri(setup_secret, account)
        result["data"].update({
            "secret": setup_secret,
            "provisioning_uri": uri,
            "qr_code_data_uri": qr_code_data_uri(uri),
        })
    return result


def _reject_mfa_attempt(db: Session, challenge: MfaLoginChallenge, detail: str = "Invalid authentication code") -> None:
    challenge.attempts += 1
    if challenge.attempts >= 5:
        db.delete(challenge)
    db.commit()
    raise HTTPException(status_code=401, detail=detail)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:140] or secrets.token_hex(8)


def _unique_slug(db: Session, model, value: str) -> str:
    base = _slugify(value)
    slug = base
    while db.scalar(select(model.id).where(model.slug == slug)) is not None:
        slug = f"{base[:125]}-{secrets.token_hex(4)}"
    return slug


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _member_payload(member: Member, public: bool = False) -> dict:
    can_show_contact = not public or member.public_contact
    payload = {
        "slug": member.slug,
        "bs_year": member.bs_year,
        "full_name": member.full_name,
        "position": member.position,
        "biography": member.biography,
        "academic_program": member.academic_program,
        "semester": member.semester,
        "photo_url": member.photo_url,
        "email": str(member.email) if can_show_contact and member.email and (not public or member.email_verified_at is not None) else None,
        "phone": member.phone if can_show_contact else None,
        "social_links": member.social_links or {},
        "is_active": member.is_active,
        "sort_order": member.sort_order,
        "created_at": member.created_at,
        "updated_at": member.updated_at,
    }
    if not public:
        payload["public_contact"] = member.public_contact
        payload["email_verified_at"] = member.email_verified_at
    return payload


DEFAULT_MEMBER_BS_YEAR = 2083


def _active_member_year(db: Session) -> int:
    return db.scalar(select(MemberYear.bs_year).where(MemberYear.is_active.is_(True))) or DEFAULT_MEMBER_BS_YEAR


def _member_year_exists(db: Session, bs_year: int) -> bool:
    return db.get(MemberYear, bs_year) is not None


def _member_years_payload(db: Session) -> dict:
    years = db.scalars(select(MemberYear).order_by(MemberYear.bs_year.desc())).all()
    return {
        "years": [year.bs_year for year in years],
        "active_year": _active_member_year(db),
    }


def _validate_member_year(db: Session, bs_year: int) -> None:
    if not _member_year_exists(db, bs_year):
        raise HTTPException(status_code=404, detail=f"BS year {bs_year} has not been created")


def _event_payload(db: Session, event: Event) -> dict:
    registered_count = db.scalar(
        select(func.count()).select_from(EventRegistration).where(
            EventRegistration.event_id == event.id,
            EventRegistration.status == "registered",
        )
    ) or 0
    now = _utc_now()
    scheduled_for_publication = (
        event.status == "scheduled"
        and event.approval_status == "approved"
        and event.scheduled_at is not None
        and _as_utc(event.scheduled_at) <= now
    )
    event_start = _as_utc(event.starts_at)
    event_end = _as_utc(event.ends_at or event.starts_at)
    event_category = "past" if event_end < now else "ongoing" if event_start <= now else "upcoming"
    return {
        "slug": event.slug,
        "title": event.title,
        "description": event.description,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "event_category": event.event_category,
        "scheduled_at": event.scheduled_at,
        "time_label": event.time_label,
        "location": event.location,
        "image_url": event.image_url,
        "capacity": event.capacity,
        "registration_open": event.registration_open,
        "registered_count": registered_count,
        "remaining_capacity": max(event.capacity - registered_count, 0) if event.capacity is not None else None,
        "status": "published" if scheduled_for_publication else event.status,
        "approval_status": event.approval_status,
        "category": event_category,
        "created_at": event.created_at,
        "updated_at": event.updated_at,
    }


def _event_task_payload(task: EventTask) -> dict:
    return {
        "id": task.id,
        "event_id": task.event_id,
        "assignee_id": task.assignee_id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "due_at": task.due_at,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


def _event_has_no_confirmed_registrations():
    return ~select(EventRegistration.id).where(
        EventRegistration.event_id == Event.id,
        EventRegistration.status == "registered",
    ).exists()


def _announcement_payload(announcement: Announcement) -> dict:
    return {
        "slug": announcement.slug,
        "title": announcement.title,
        "summary": announcement.summary,
        "body": announcement.body,
        "category": announcement.category,
        "cover_image_url": announcement.cover_image_url,
        "status": announcement.status,
        "approval_status": announcement.approval_status,
        "is_featured": announcement.is_featured,
        "scheduled_at": announcement.scheduled_at,
        "published_at": announcement.published_at,
        "created_at": announcement.created_at,
        "updated_at": announcement.updated_at,
    }


def _gallery_payload(item: GalleryItem) -> dict:
    return {
        "slug": item.slug,
        "type": item.media_type,
        "title": item.title,
        "description": item.description,
        "media_url": item.media_url,
        "thumbnail_url": item.thumbnail_url,
        "category": item.category.name if item.category else None,
        "is_featured": item.is_featured,
        "is_published": item.is_published,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _site_content_payload(item: SiteContent) -> dict:
    return {
        "slug": item.slug,
        "section": item.section,
        "content_type": item.content_type,
        "title": item.title,
        "body": item.body,
        "image_url": item.image_url,
        "sort_order": item.sort_order,
        "is_published": item.is_published,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _acquire_media_storage_lock() -> BinaryIO:
    lock_file = (MEDIA_DIRECTORY / ".media-storage.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_RLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        return lock_file
    except BaseException:
        lock_file.close()
        raise


def _release_media_storage_lock(lock_file: BinaryIO) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    finally:
        lock_file.close()


@asynccontextmanager
async def _locked_media_storage():
    lock_file = await anyio.to_thread.run_sync(_acquire_media_storage_lock)
    try:
        yield
    finally:
        await anyio.to_thread.run_sync(_release_media_storage_lock, lock_file)


def _media_storage_size() -> int:
    lock_path = MEDIA_DIRECTORY / ".media-storage.lock"
    return sum(
        path.stat().st_size
        for path in MEDIA_DIRECTORY.rglob("*")
        if path != lock_path and not path.is_symlink() and path.is_file()
    )


async def _stream_gallery_upload(request: Request) -> tuple[Path, str]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in MEDIA_MIME_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, WebP, MP4, WebM, or Ogg media file")
    max_bytes = MAX_IMAGE_UPLOAD_BYTES if content_type in IMAGE_MIME_TYPES else MAX_VIDEO_UPLOAD_BYTES
    content_length = request.headers.get("content-length")
    if content_length is not None:
        if not content_length.isdecimal():
            raise HTTPException(status_code=400, detail="The upload size is invalid")
        if int(content_length) > max_bytes:
            raise HTTPException(status_code=413, detail="The uploaded file exceeds the allowed size")

    MEDIA_DIRECTORY.mkdir(parents=True, exist_ok=True)
    async with _locked_media_storage():
        used_bytes = await anyio.to_thread.run_sync(_media_storage_size)
        available_bytes = MAX_MEDIA_STORAGE_BYTES - used_bytes
        if available_bytes <= 0 or (content_length is not None and int(content_length) > available_bytes):
            raise HTTPException(status_code=507, detail="Media storage capacity has been reached")

        temporary_path = MEDIA_DIRECTORY / f".{uuid4().hex}.upload"
        size = 0
        try:
            async with await anyio.open_file(temporary_path, "xb") as upload_file:
                async for chunk in request.stream():
                    if chunk:
                        size += len(chunk)
                        if size > max_bytes:
                            raise HTTPException(status_code=413, detail="The uploaded file exceeds the allowed size")
                        if size > available_bytes:
                            raise HTTPException(status_code=507, detail="Media storage capacity has been reached")
                        await upload_file.write(chunk)
            if not size:
                raise HTTPException(status_code=422, detail="The uploaded file is empty")
            return temporary_path, content_type
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise


def _validate_gallery_upload(path: Path, content_type: str) -> str:
    if content_type in IMAGE_MIME_TYPES:
        expected_format, extension = IMAGE_MIME_TYPES[content_type]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(path) as image:
                    if image.format != expected_format:
                        raise ValueError("The image signature does not match its content type")
                    if image.width < 1 or image.height < 1 or image.width * image.height > MAX_IMAGE_PIXELS:
                        raise ValueError("The image dimensions exceed the allowed limit")
                    image.verify()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="The uploaded file is not a valid supported image") from exc
        return extension

    with path.open("rb") as media_file:
        header = media_file.read(16)
    if content_type == "video/mp4" and len(header) >= 8 and header[4:8] == b"ftyp":
        return VIDEO_MIME_TYPES[content_type]
    if content_type == "video/webm" and header.startswith(b"\x1aE\xdf\xa3"):
        return VIDEO_MIME_TYPES[content_type]
    if content_type == "video/ogg" and header.startswith(b"OggS"):
        return VIDEO_MIME_TYPES[content_type]
    raise HTTPException(status_code=422, detail="The uploaded file does not match a supported media format")


def _commit_gallery_upload(
    db: Session,
    user: User,
    item: GalleryItem,
    temporary_path: Path,
    extension: str,
    media_type: str,
) -> dict:
    stored_path = None
    try:
        filename = f"{uuid4().hex}.{extension}"
        stored_path = MEDIA_DIRECTORY / filename
        temporary_path.rename(stored_path)
        item.media_url = f"/media/{filename}"
        item.media_type = media_type
        db.add(item)
        db.flush()
        _record_activity(
            db,
            user.id,
            "upload",
            "gallery_item",
            item.slug,
            {"media_type": item.media_type, "is_featured": item.is_featured, "is_published": item.is_published},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if stored_path:
            stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="The gallery item conflicts with an existing record") from exc
    except Exception:
        db.rollback()
        if stored_path:
            stored_path.unlink(missing_ok=True)
        raise
    return _gallery_payload(item)


def _iter_media_range(path: Path, start: int, end: int):
    with path.open("rb") as media_file:
        media_file.seek(start)
        remaining = end - start + 1
        while remaining:
            chunk = media_file.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _get_or_create_gallery_category(db: Session, name: str | None) -> GalleryCategory | None:
    if not name:
        return None
    category = db.scalar(select(GalleryCategory).where(func.lower(GalleryCategory.name) == name.lower()))
    if category:
        return category
    category = GalleryCategory(slug=_unique_slug(db, GalleryCategory, name), name=name)
    db.add(category)
    db.flush()
    return category


app = FastAPI(
    title="CCRC Economics and Business Society API",
    version=APP_VERSION,
    description="Versioned API for CCRC EBS public content, submissions, and protected administration.",
    docs_url="/docs" if ENVIRONMENT == "development" else None,
    redoc_url="/redoc" if ENVIRONMENT == "development" else None,
    openapi_url="/openapi.json" if ENVIRONMENT == "development" else None,
)
request_metrics = RequestMetrics()
app.router.route_class = MetricsRoute
app.add_middleware(RequestMetricsMiddleware, metrics=request_metrics)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    health_paths = {"/api/v1/health", "/api/v1/health/live", "/api/v1/health/ready"}
    if ENVIRONMENT == "production" and request.url.scheme != "https" and request.url.path not in health_paths:
        return JSONResponse(
            status_code=426,
            content={"detail": "HTTPS is required"},
            headers={"Cache-Control": "no-store"},
        )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if ENVIRONMENT == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if (
        ENVIRONMENT == "production"
        and response.headers.get("content-type", "").partition(";")[0].strip().lower() == "text/html"
    ):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
            "form-action 'self'; script-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "img-src 'self' https: blob:; connect-src 'self'; "
            "font-src 'self' data: https://fonts.gstatic.com; media-src 'self' blob: https:",
        )
    request_path = request.url.path
    if (
        request_path.startswith(("/api/v1/admin/", "/api/v1/auth/"))
        or (request_path.startswith("/api/v1/applications/") and request_path.endswith("/status"))
    ):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Pragma", "no-cache")
    return response


@app.get("/api/v1/health/ready", tags=["system"], include_in_schema=False)
@app.get("/api/v1/health", tags=["system"])
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(select(1))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    cache_status = "not_configured"
    worker_status = "not_configured"
    if rate_limit_redis is not None:
        try:
            rate_limit_redis.ping()
            cache_status = "ok"
            worker_status = "ok" if rate_limit_redis.ttl(WORKER_HEARTBEAT_KEY) > 0 else "unavailable"
        except RedisError:
            raise HTTPException(status_code=503, detail="Cache service is unavailable") from None
    if ENVIRONMENT == "production" and worker_status != "ok":
        raise HTTPException(status_code=503, detail="Background worker is unavailable")
    dead_letters = db.scalar(
        select(func.count()).select_from(BackgroundJob).where(BackgroundJob.status == "dead_letter")
    ) or 0
    return {
        "data": {
            "status": "ok",
            "database": "ok",
            "cache": cache_status,
            "worker": {"status": worker_status, "dead_letters": dead_letters},
            "version": APP_VERSION,
        }
    }


@app.get("/api/v1/health/live", tags=["system"], include_in_schema=False)
def liveness_check():
    return {"data": {"status": "ok"}}


@app.get("/metrics", tags=["system"], include_in_schema=False)
def metrics_endpoint(request: Request):
    if ENVIRONMENT == "production":
        configured_token = os.getenv("METRICS_TOKEN", "")
        scheme, separator, supplied_token = request.headers.get("authorization", "").partition(" ")
        if (
            not configured_token
            or not separator
            or scheme.lower() != "bearer"
            or not supplied_token
            or not hmac.compare_digest(supplied_token, configured_token)
        ):
            raise HTTPException(status_code=404, detail="Not found")
    return Response(
        content=request_metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    base_url = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    body = f"User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /api/\nSitemap: {base_url}/sitemap.xml\n"
    return Response(content=body, media_type="text/plain; charset=utf-8")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(db: Session = Depends(get_db)):
    base_url = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    static_routes = ("/", "/about", "/committee", "/events", "/gallery", "/news", "/contact", "/join", "/technology")
    entries = [f"<url><loc>{xml_escape(base_url + path)}</loc></url>" for path in static_routes]
    events = db.scalars(
        select(Event).where(
            or_(
                Event.status == "published",
                and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= _utc_now()),
            ),
            Event.approval_status == "approved",
            Event.deleted_at.is_(None),
            _event_has_no_confirmed_registrations(),
        ).order_by(Event.starts_at.desc())
    ).all()
    for event in events:
        lastmod = event.updated_at.isoformat() if event.updated_at else ""
        modified = f"<lastmod>{xml_escape(lastmod)}</lastmod>" if lastmod else ""
        entries.append(f"<url><loc>{xml_escape(base_url + '/events/' + event.slug)}</loc>{modified}</url>")
    announcements = db.scalars(
        select(Announcement).where(
            Announcement.status == "published",
            Announcement.approval_status == "approved",
            Announcement.deleted_at.is_(None),
            or_(Announcement.scheduled_at.is_(None), Announcement.scheduled_at <= _utc_now()),
        ).order_by(Announcement.published_at.desc())
    ).all()
    for announcement in announcements:
        lastmod = announcement.updated_at.isoformat() if announcement.updated_at else ""
        modified = f"<lastmod>{xml_escape(lastmod)}</lastmod>" if lastmod else ""
        entries.append(f"<url><loc>{xml_escape(base_url + '/news/' + announcement.slug)}</loc>{modified}</url>")
    body = '<?xml version="1.0" encoding="UTF-8"?>' + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(entries) + "</urlset>"
    return Response(content=body, media_type="application/xml; charset=utf-8")


@app.get("/api/v1/admin/reports/{report_type}", tags=["administration", "reports"])
def export_admin_report(
    report_type: Literal["members", "applications", "events", "registrations", "messages", "monthly_summary", "yearly_summary"],
    format: Literal["xlsx", "pdf", "csv"] = "xlsx",
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "reports:export")
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=422, detail="The start date must be on or before the end date")
    is_bod = is_bod_reviewer(db, user)
    if is_bod and report_type not in {"members", "events", "monthly_summary", "yearly_summary"}:
        raise HTTPException(status_code=403, detail="This report contains information outside your access scope")
    title, headers, rows = build_report(
        db,
        report_type,
        public_directory=is_bod and report_type == "members",
        from_date=from_date,
        to_date=to_date,
    )
    _record_activity(db, user.id, "export_report", "report", report_type, {
        "format": format,
        "from_date": from_date.isoformat() if from_date else None,
        "to_date": to_date.isoformat() if to_date else None,
    })
    db.commit()
    if format == "xlsx":
        content = render_xlsx(title, headers, rows)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif format == "pdf":
        content = render_pdf(title, headers, rows)
        media_type = "application/pdf"
    else:
        content = render_csv(headers, rows)
        media_type = "text/csv; charset=utf-8"
    filename = f"ccrc-{report_type.replace('_', '-')}-{_utc_now():%Y%m%d}.{format}"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@app.get("/api/v1/admin/dashboard", tags=["administration"])
def get_admin_dashboard(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "dashboard:view")
    now = _utc_now()
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    publicly_published = and_(
        Event.approval_status == "approved",
        or_(
            Event.status == "published",
            and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
        ),
    )
    counts = {
        "total_users": db.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None))) or 0,
        "active_users": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True), User.deleted_at.is_(None))) or 0,
        "inactive_users": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(False), User.deleted_at.is_(None))) or 0,
        "registered_members": db.scalar(select(func.count()).select_from(User).where(User.role == "member", User.deleted_at.is_(None))) or 0,
        "new_accounts_this_month": db.scalar(select(func.count()).select_from(User).where(User.created_at >= month_start, User.deleted_at.is_(None))) or 0,
        "total_applications": db.scalar(select(func.count()).select_from(MembershipApplication)) or 0,
        "total_members": db.scalar(select(func.count()).select_from(Member).where(Member.deleted_at.is_(None))) or 0,
        "active_members": db.scalar(select(func.count()).select_from(Member).where(Member.is_active.is_(True), Member.deleted_at.is_(None))) or 0,
        "total_administrators": db.scalar(select(func.count()).select_from(User).where(User.role.in_(("administrator", "super_administrator")), User.deleted_at.is_(None))) or 0,
        "active_administrators": db.scalar(select(func.count()).select_from(User).where(User.role.in_(("administrator", "super_administrator")), User.is_active.is_(True), User.deleted_at.is_(None))) or 0,
        "pending_applications": db.scalar(select(func.count()).select_from(MembershipApplication).where(MembershipApplication.status == "pending")) or 0,
        "approved_applications": db.scalar(select(func.count()).select_from(MembershipApplication).where(MembershipApplication.status == "approved")) or 0,
        "rejected_applications": db.scalar(select(func.count()).select_from(MembershipApplication).where(MembershipApplication.status == "rejected")) or 0,
        "new_applications_this_month": db.scalar(select(func.count()).select_from(MembershipApplication).where(MembershipApplication.created_at >= month_start)) or 0,
        "total_messages": db.scalar(select(func.count()).select_from(ContactMessage)) or 0,
        "total_events": db.scalar(select(func.count()).select_from(Event).where(Event.deleted_at.is_(None))) or 0,
        "published_events": db.scalar(select(func.count()).select_from(Event).where(publicly_published, Event.deleted_at.is_(None))) or 0,
        "draft_events": db.scalar(select(func.count()).select_from(Event).where(Event.status == "draft", Event.deleted_at.is_(None))) or 0,
        "scheduled_events": db.scalar(select(func.count()).select_from(Event).where(Event.status == "scheduled", Event.scheduled_at > now, Event.deleted_at.is_(None))) or 0,
        "archived_events": db.scalar(select(func.count()).select_from(Event).where(Event.status == "archived", Event.deleted_at.is_(None))) or 0,
        "upcoming_events": db.scalar(select(func.count()).select_from(Event).where(publicly_published, Event.starts_at >= now, Event.deleted_at.is_(None))) or 0,
        "ongoing_events": db.scalar(select(func.count()).select_from(Event).where(publicly_published, Event.starts_at <= now, Event.ends_at.is_not(None), Event.ends_at >= now, Event.deleted_at.is_(None))) or 0,
        "past_events": db.scalar(select(func.count()).select_from(Event).where(publicly_published, func.coalesce(Event.ends_at, Event.starts_at) < now, Event.deleted_at.is_(None))) or 0,
        "event_registrations": db.scalar(select(func.count()).select_from(EventRegistration).where(EventRegistration.status == "registered")) or 0,
        "unread_messages": db.scalar(select(func.count()).select_from(ContactMessage).where(ContactMessage.status == "unread")) or 0,
        "gallery_items": db.scalar(select(func.count()).select_from(GalleryItem).where(GalleryItem.deleted_at.is_(None))) or 0,
        "announcements": db.scalar(select(func.count()).select_from(Announcement).where(Announcement.deleted_at.is_(None))) or 0,
        "site_content_items": db.scalar(select(func.count()).select_from(SiteContent).where(SiteContent.deleted_at.is_(None))) or 0,
        "published_site_content": db.scalar(select(func.count()).select_from(SiteContent).where(SiteContent.is_published.is_(True), SiteContent.deleted_at.is_(None))) or 0,
        "draft_site_content": db.scalar(select(func.count()).select_from(SiteContent).where(SiteContent.is_published.is_(False), SiteContent.deleted_at.is_(None))) or 0,
    }
    counts["total_records"] = sum(counts[key] for key in (
        "total_users", "total_applications", "total_messages", "total_members", "total_events",
        "event_registrations", "gallery_items", "announcements", "site_content_items",
    ))
    monthly_activity = []
    for offset in range(5, -1, -1):
        year = month_start.year
        month = month_start.month - offset
        while month <= 0:
            year -= 1
            month += 12
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1, tzinfo=timezone.utc)
        monthly_activity.append({
            "month": start.strftime("%b"),
            "applications": db.scalar(select(func.count()).select_from(MembershipApplication).where(MembershipApplication.created_at >= start, MembershipApplication.created_at < end)) or 0,
            "registrations": db.scalar(select(func.count()).select_from(EventRegistration).where(EventRegistration.created_at >= start, EventRegistration.created_at < end)) or 0,
        })
    recent_activity = []
    if has_permission(db, user, "audit:read"):
        recent_rows = db.execute(
            select(
                ActivityLog.action,
                ActivityLog.entity_type,
                ActivityLog.created_at,
                func.coalesce(User.display_name, User.login_id, User.email),
            )
            .outerjoin(User, User.id == ActivityLog.user_id)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
            .limit(8)
        ).all()
        recent_activity = [
            {"action": action, "entity_type": entity_type, "created_at": created_at, "actor": actor or "Removed account"}
            for action, entity_type, created_at, actor in recent_rows
        ]
    return {"data": {**counts, "monthly_activity": monthly_activity, "recent_activity": recent_activity}}


@app.get("/api/v1/admin/audit", tags=["administration", "audit"])
def list_admin_audit(
    offset: int = 0,
    limit: int = 50,
    actor: str | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    search: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "audit:read")
    limit = min(max(limit, 1), 100)
    filters = []
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=422, detail="The start date must not be after the end date")
    if actor and actor.strip():
        term = f"%{actor.strip().lower()}%"
        filters.append(or_(
            func.lower(User.email).like(term),
            func.lower(User.login_id).like(term),
            func.lower(User.display_name).like(term),
            cast(ActivityLog.metadata_json, String).ilike(term),
        ))
    if action and action.strip():
        filters.append(ActivityLog.action == action.strip()[:100])
    if entity_type and entity_type.strip():
        filters.append(ActivityLog.entity_type == entity_type.strip()[:80])
    if from_date:
        filters.append(ActivityLog.created_at >= datetime(from_date.year, from_date.month, from_date.day, tzinfo=timezone.utc))
    if to_date:
        day_after = to_date + timedelta(days=1)
        filters.append(ActivityLog.created_at < datetime(day_after.year, day_after.month, day_after.day, tzinfo=timezone.utc))
    if search and search.strip():
        term = f"%{search.strip()[:100].lower()}%"
        filters.append(or_(
            func.lower(User.email).like(term),
            func.lower(User.login_id).like(term),
            func.lower(User.display_name).like(term),
            func.lower(ActivityLog.action).like(term),
            func.lower(ActivityLog.entity_type).like(term),
            func.lower(ActivityLog.entity_reference).like(term),
            cast(ActivityLog.metadata_json, String).ilike(term),
        ))
    offset = max(offset, 0)
    rows = db.execute(
        select(ActivityLog, func.coalesce(User.display_name, User.login_id, User.email))
        .outerjoin(User, User.id == ActivityLog.user_id)
        .where(*filters)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    total = db.scalar(
        select(func.count()).select_from(ActivityLog).outerjoin(User, User.id == ActivityLog.user_id).where(*filters)
    ) or 0
    deletable_total = db.scalar(
        select(func.count()).select_from(ActivityLog).where(ActivityLog.action.notin_(PROTECTED_AUDIT_ACTIONS))
    ) or 0
    return {
        "data": [
            {
                "id": record.id,
                "action": record.action,
                "entity_type": record.entity_type,
                "entity_reference": record.entity_reference,
                "created_at": record.created_at,
                "actor": (
                    email
                    or (record.metadata_json or {}).get("actor_name")
                    or (record.metadata_json or {}).get("actor_login_id")
                    or (record.metadata_json or {}).get("actor_email")
                    or "Removed account"
                ),
                "metadata": record.metadata_json or {},
                "can_delete": record.action not in PROTECTED_AUDIT_ACTIONS,
            }
            for record, email in rows
        ],
        "pagination": {"offset": offset, "limit": limit, "total": total, "deletable_total": deletable_total},
    }


@app.get("/api/v1/admin/audit/verify", tags=["administration", "audit"])
def verify_admin_audit(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "audit:read")
    previous = ""
    checked = 0
    invalid_ids: list[int] = []
    rows = db.execute(
        select(ActivityLog).order_by(ActivityLog.id.asc())
    ).scalars().all()
    for record in rows:
        created_at = record.created_at
        created_at_text = _audit_timestamp_text(created_at) if hasattr(created_at, "isoformat") else str(created_at)
        payload = {
            "prev": previous,
            "user_id": record.user_id,
            "action": record.action,
            "entity_type": record.entity_type,
            "entity_reference": record.entity_reference,
            "metadata": record.metadata_json or {},
            "created_at": created_at_text,
        }
        expected_prev = previous or None
        expected_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        if record.prev_hash != expected_prev or record.entry_hash != expected_hash:
            invalid_ids.append(record.id)
            break
        checked += 1
        previous = record.entry_hash or ""
    valid = not invalid_ids
    _record_activity(db, user.id, "verify_audit_chain", "audit_log", "chain", {"valid": valid, "checked": checked})
    db.commit()
    return {"data": {"valid": valid, "checked": checked, "invalid_ids": invalid_ids}}


@app.delete("/api/v1/admin/audit/{audit_id}", tags=["administration", "audit"])
def delete_admin_audit_record(
    audit_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "audit:read")
    require_permission(db, user, "accounts:manage")
    record = db.get(ActivityLog, audit_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Audit record not found")
    if record.action in PROTECTED_AUDIT_ACTIONS:
        raise HTTPException(status_code=409, detail="Audit cleanup records cannot be deleted")
    deleted_action = record.action
    deleted_entity_type = record.entity_type
    db.delete(record)
    _record_activity(db, user.id, "delete_audit_record", "audit", str(audit_id), {
        "deleted_action": deleted_action,
        "deleted_entity_type": deleted_entity_type,
    })
    db.commit()
    return {"data": {"id": audit_id, "deleted": True}}


@app.delete("/api/v1/admin/audit", tags=["administration", "audit"])
def clear_admin_audit_log(
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "audit:read")
    require_permission(db, user, "accounts:manage")
    result = db.execute(
        delete(ActivityLog).where(ActivityLog.action.notin_(PROTECTED_AUDIT_ACTIONS))
    )
    deleted_count = max(result.rowcount or 0, 0)
    if deleted_count:
        _record_activity(db, user.id, "clear_audit_log", "audit_log", "all", {"deleted_count": deleted_count})
        db.commit()
    return {"data": {"deleted_count": deleted_count}}


@app.get("/api/v1/notifications", tags=["notifications"])
def list_notifications(
    offset: int = 0,
    limit: int = 50,
    unread_only: bool = False,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    offset = max(offset, 0)
    limit = min(max(limit, 1), 100)
    filters = [Notification.recipient_user_id == user.id]
    if unread_only:
        filters.append(Notification.read_at.is_(None))
    rows = db.execute(
        select(Notification)
        .where(*filters)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    total = db.scalar(select(func.count()).select_from(Notification).where(*filters)) or 0
    return {
        "data": [
            {
                "id": row.id,
                "type": row.notification_type,
                "reference_id": row.reference_id,
                "title": row.title,
                "body": row.body,
                "read": row.read_at is not None,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "pagination": {"offset": offset, "limit": limit, "total": total},
    }


@app.post("/api/v1/notifications/{notification_id}/read", tags=["notifications"])
def mark_notification_read(
    notification_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    row = db.get(Notification, notification_id)
    if row is None or row.recipient_user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    if row.read_at is None:
        row.read_at = _utc_now()
        db.commit()
    return {"data": {"id": notification_id, "read": True}}


@app.post("/api/v1/support/tickets", status_code=status.HTTP_201_CREATED, tags=["support"])
def create_support_ticket(payload: SupportTicketCreate, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, request_windows, limit=10, window_seconds=3600)
    if len(payload.message) < 10:
        raise HTTPException(status_code=422, detail="Please provide a detailed message")
    owner = None
    try:
        owner = require_user(request, db)
    except HTTPException:
        owner = None
    ticket_email = None
    if payload.email:
        ticket_email = str(payload.email)
        _allow_email_action(ticket_email, "support_ticket", limit=5, window_seconds=3600)
    elif owner and owner.email and owner.email_verified_at is not None:
        ticket_email = owner.email
    ticket = SupportTicket(
        reference_id=f"TKT-{uuid4().hex[:10].upper()}",
        owner_user_id=owner.id if owner else None,
        owner_email=ticket_email,
        subject=payload.subject,
        category=payload.category,
        priority=payload.priority,
        status="open",
    )
    db.add(ticket)
    db.flush()
    db.add(SupportTicketMessage(
        ticket_id=ticket.id,
        author_user_id=owner.id if owner else None,
        body=payload.message,
        is_internal=False,
    ))
    _record_activity(db, owner.id if owner else None, "create_support_ticket", "support_ticket", ticket.reference_id, {"category": payload.category})
    db.commit()
    return {"data": {"reference_id": ticket.reference_id, "status": ticket.status}}


@app.get("/api/v1/support/tickets", tags=["support"])
def list_support_tickets(
    offset: int = 0,
    limit: int = 50,
    status_filter: str | None = Query(default=None, alias="status"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    offset = max(offset, 0)
    limit = min(max(limit, 1), 100)
    if has_permission(db, user, "accounts:manage"):
        filters = []
    else:
        filters = [SupportTicket.owner_user_id == user.id]
    if status_filter in {"open", "in_progress", "waiting", "resolved", "closed"}:
        filters.append(SupportTicket.status == status_filter)
    rows = db.execute(
        select(SupportTicket)
        .where(*filters)
        .order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
        .offset(offset).limit(limit)
    ).scalars().all()
    total = db.scalar(select(func.count()).select_from(SupportTicket).where(*filters)) or 0
    return {"data": [
        {"reference_id": t.reference_id, "subject": t.subject, "category": t.category,
         "priority": t.priority, "status": t.status, "assigned_to": t.assigned_to,
         "owner_user_id": t.owner_user_id, "owner_email": t.owner_email,
         "created_at": t.created_at, "updated_at": t.updated_at}
        for t in rows
    ], "pagination": {"offset": offset, "limit": limit, "total": total}}


@app.get("/api/v1/support/tickets/{reference_id}", tags=["support"])
def get_support_ticket(
    reference_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.reference_id == reference_id))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.owner_user_id != user.id and not has_permission(db, user, "accounts:manage"):
        raise HTTPException(status_code=404, detail="Ticket not found")
    messages = db.execute(
        select(SupportTicketMessage)
        .where(SupportTicketMessage.ticket_id == ticket.id)
        .where(or_(SupportTicketMessage.is_internal.is_(False), has_permission(db, user, "accounts:manage")))
        .order_by(SupportTicketMessage.created_at.asc(), SupportTicketMessage.id.asc())
    ).scalars().all()
    return {"data": {
        "reference_id": ticket.reference_id,
        "subject": ticket.subject,
        "category": ticket.category,
        "priority": ticket.priority,
        "status": ticket.status,
        "assigned_to": ticket.assigned_to,
        "owner_user_id": ticket.owner_user_id,
        "owner_email": ticket.owner_email,
        "messages": [
            {"id": m.id, "body": m.body, "internal": m.is_internal, "created_at": m.created_at}
            for m in messages
        ],
    }}


@app.post("/api/v1/support/tickets/{reference_id}/messages", tags=["support"])
def reply_support_ticket(
    reference_id: str,
    payload: SupportTicketReplyCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.reference_id == reference_id))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    staff = has_permission(db, user, "accounts:manage")
    if ticket.owner_user_id != user.id and not staff:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if payload.internal and not staff:
        raise HTTPException(status_code=403, detail="Only staff can add internal notes")
    db.add(SupportTicketMessage(
        ticket_id=ticket.id,
        author_user_id=user.id,
        body=payload.body,
        is_internal=payload.internal,
    ))
    ticket.updated_at = _utc_now()
    _record_activity(db, user.id, "reply_support_ticket", "support_ticket", ticket.reference_id, {"internal": payload.internal})
    db.commit()
    return {"data": {"reference_id": ticket.reference_id, "reply_added": True}}


@app.patch("/api/v1/support/tickets/{reference_id}", tags=["support"])
def update_support_ticket(
    reference_id: str,
    payload: SupportTicketUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if not has_permission(db, user, "accounts:manage"):
        raise HTTPException(status_code=403, detail="Staff permission required")
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.reference_id == reference_id))
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if payload.status is not None:
        ticket.status = payload.status
    if payload.priority is not None:
        ticket.priority = payload.priority
    if payload.assigned_to is not None:
        assignee = db.get(User, payload.assigned_to)
        if assignee is None or not assignee.is_active:
            raise HTTPException(status_code=422, detail="Invalid assignee")
        ticket.assigned_to = assignee.id
    ticket.updated_at = _utc_now()
    _record_activity(db, user.id, "update_support_ticket", "support_ticket", ticket.reference_id, {
        "status": ticket.status,
        "priority": ticket.priority,
        "assigned_to": ticket.assigned_to,
    })
    db.commit()
    return {"data": {
        "reference_id": ticket.reference_id,
        "status": ticket.status,
        "priority": ticket.priority,
        "assigned_to": ticket.assigned_to,
    }}


@app.post("/api/v1/applications", status_code=status.HTTP_201_CREATED, tags=["applications"])
def create_application(payload: ApplicationCreate, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, request_windows, limit=8, window_seconds=3600)
    email = str(payload.email).lower()
    _allow_email_action(email, "register", limit=5, window_seconds=3600)
    reference = f"CCRC-{secrets.token_hex(16).upper()}"
    application = MembershipApplication(
        application_id=reference,
        full_name=payload.full_name,
        email=email,
        phone=payload.phone,
        academic_program=payload.academic_program,
        semester=payload.semester,
        interest=payload.interest,
        motivation=payload.motivation,
        experience=payload.experience,
        status="pending",
    )
    db.add(application)
    db.flush()
    db.add(ApplicationStatusHistory(application_id=application.id, old_status=None, new_status="pending"))
    db.commit()
    attempts = notify_new_application(application.email, application.full_name, reference)
    _record_notification_attempts(db, "membership_application", reference, attempts)
    return {"data": {"application_id": reference, "status": "pending"}}


@app.get("/api/v1/applications/{application_id}/status", tags=["applications"])
def get_application_status(application_id: str, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, application_status_windows, limit=10, window_seconds=900)
    if len(application_id) > 40:
        raise HTTPException(status_code=404, detail="Application not found")
    application = db.scalar(select(MembershipApplication).where(MembershipApplication.application_id == application_id))
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"data": {"application_id": application.application_id, "status": application.status}}


@app.get("/api/v1/contact/challenge", tags=["contact"])
def get_contact_challenge():
    return {"data": {"submit_token": _make_contact_challenge()}}


@app.post("/api/v1/contact", status_code=status.HTTP_201_CREATED, tags=["contact"])
def create_contact_message(payload: ContactCreate, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, request_windows, limit=8, window_seconds=3600)
    if payload.website:
        raise HTTPException(status_code=400, detail="Unable to submit this message.")
    _check_contact_challenge(payload.submit_token)
    try:
        email = validate_contact_email(str(payload.email))
    except EmailDomainError:
        raise HTTPException(
            status_code=422,
            detail={"field": "email", "message": "Please enter a valid email address."},
        ) from None
    reference = f"MSG-{secrets.token_hex(6).upper()}"
    contact = ContactMessage(
        reference_id=reference,
        full_name=payload.full_name,
        email=email,
        subject=payload.subject,
        message=payload.message,
    )
    db.add(contact)
    db.commit()
    attempts = notify_contact_message(contact.full_name, reference, contact.subject)
    _record_notification_attempts(db, "contact_message", reference, attempts)
    return {"data": {"reference_id": reference, "status": "stored"}}


@app.post("/api/v1/auth/forgot-password", status_code=status.HTTP_202_ACCEPTED, tags=["authentication"])
def request_password_reset(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, password_reset_windows, limit=5, window_seconds=3600)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at <= _utc_now()))
    user = db.scalar(select(User).where(
        User.email == str(payload.email).lower(),
        User.role == "super_administrator",
        User.is_active.is_(True),
        User.deleted_at.is_(None),
    ))
    if user:
        now = _utc_now()
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        token = secrets.token_urlsafe(48)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_digest(token),
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.commit()
        sent = notify_password_reset(user.email, token)
        _record_notification_attempts(db, "password_reset", None, [(user.email, sent)])
    return {"data": {"message": "If an active account matches that email, password reset instructions will be sent."}}


@app.post("/api/v1/auth/reset-password", tags=["authentication"])
def reset_password(payload: PasswordResetComplete, request: Request, db: Session = Depends(get_db)):
    _allow_request(request, password_reset_completion_windows, limit=5, window_seconds=900)
    reset_token = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == _digest(payload.token))
        .with_for_update()
    )
    if not reset_token or reset_token.used_at is not None or _session_expired(reset_token.expires_at):
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
    user = db.get(User, reset_token.user_id)
    if not user or not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
    if user.role != "super_administrator":
        reset_token.used_at = _utc_now()
        db.commit()
        raise HTTPException(status_code=403, detail="Only a Super Administrator can update account passwords")

    now = _utc_now()
    claimed = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == reset_token.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
    user.password_hash = password_hasher.hash(payload.new_password)
    user.must_change_password = False
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    db.execute(delete(AdminSession).where(AdminSession.user_id == user.id))
    _record_activity(
        db,
        user.id,
        "password_change",
        "user",
        str(user.id),
        {"target_user_id": user.id, "login_id": user.login_id, "name": user.display_name},
    )
    db.commit()
    return {"data": {"status": "password_updated"}}


@app.post("/api/v1/auth/login", tags=["authentication"])
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _allow_request(request, login_windows, limit=20, window_seconds=900)
    identifier = payload.login_id.lower()
    user = db.scalar(select(User).where(or_(
        func.lower(User.login_id) == identifier,
        and_(User.role == "member", User.login_id.is_(None), func.lower(User.email) == identifier),
    )))
    valid_password = False
    if user and user.is_active and user.deleted_at is None:
        try:
            valid_password = password_hasher.verify(user.password_hash, payload.password)
        except (InvalidHashError, VerifyMismatchError, VerificationError):
            valid_password = False
    if not valid_password:
        raise HTTPException(status_code=401, detail="Invalid User ID or password")

    if user.role != "member":
        return _create_mfa_login_challenge(db, user)
    return _create_admin_session(db, user, response)


@app.post("/api/v1/auth/mfa/verify", tags=["authentication"])
def verify_mfa_login(
    payload: MfaLoginVerify,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _allow_request(request, mfa_windows, limit=20, window_seconds=900)
    challenge = db.scalar(
        select(MfaLoginChallenge)
        .where(MfaLoginChallenge.token_hash == _digest(payload.challenge_token))
        .with_for_update()
    )
    if challenge is None:
        raise HTTPException(status_code=401, detail="Authentication challenge is invalid or expired")
    if _session_expired(challenge.expires_at) or challenge.attempts >= 5:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=401, detail="Authentication challenge is invalid or expired")

    user = db.get(User, challenge.user_id)
    if user is None or not user.is_active or user.deleted_at is not None or user.role == "member":
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=401, detail="Authentication challenge is invalid or expired")

    now = _utc_now()
    recovery_codes = None
    if challenge.setup_secret_ciphertext:
        try:
            secret = decrypt_secret(challenge.setup_secret_ciphertext, MFA_ENCRYPTION_KEY)
        except (InvalidToken, ValueError, UnicodeError):
            _reject_mfa_attempt(db, challenge)
        counter = verify_totp(secret, payload.code)
        if counter is None:
            _reject_mfa_attempt(db, challenge)
        credential = db.scalar(
            select(AdminMfaCredential)
            .where(AdminMfaCredential.user_id == user.id)
            .with_for_update()
        )
        if credential is not None:
            db.delete(challenge)
            db.commit()
            raise HTTPException(status_code=409, detail="Administrator MFA was enrolled in another sign-in attempt")
        db.add(AdminMfaCredential(
            user_id=user.id,
            secret_ciphertext=encrypt_secret(secret, MFA_ENCRYPTION_KEY),
            enabled_at=now,
            last_counter=counter,
        ))
        recovery_codes = generate_recovery_codes()
        db.add_all([
            MfaRecoveryCode(user_id=user.id, code_hash=recovery_code_digest(code, SECRET_KEY))
            for code in recovery_codes
        ])
        _record_activity(db, user.id, "mfa_enrolled", "user", str(user.id))
    else:
        credential = db.scalar(
            select(AdminMfaCredential)
            .where(AdminMfaCredential.user_id == user.id)
            .with_for_update()
        )
        if credential is None:
            db.delete(challenge)
            db.commit()
            raise HTTPException(status_code=401, detail="Authentication challenge is invalid or expired")
        recovery_hash = recovery_code_digest(payload.code, SECRET_KEY)
        recovery_record = db.scalar(
            select(MfaRecoveryCode)
            .where(
                MfaRecoveryCode.user_id == user.id,
                MfaRecoveryCode.code_hash == recovery_hash,
                MfaRecoveryCode.used_at.is_(None),
            )
            .with_for_update()
        )
        if recovery_record is not None:
            recovery_record.used_at = now
            _record_activity(db, user.id, "mfa_recovery_code_used", "user", str(user.id))
        else:
            try:
                secret = decrypt_secret(credential.secret_ciphertext, MFA_ENCRYPTION_KEY)
            except (InvalidToken, ValueError, UnicodeError):
                _reject_mfa_attempt(db, challenge)
            counter = verify_totp(secret, payload.code, last_counter=credential.last_counter)
            if counter is None:
                _reject_mfa_attempt(db, challenge)
            credential.last_counter = counter

    db.delete(challenge)
    result = _create_admin_session(db, user, response, mfa_verified_at=now)
    if recovery_codes is not None:
        result["data"]["recovery_codes"] = recovery_codes
    return result


@app.get("/api/v1/auth/me", tags=["authentication"])
def current_user(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return {"data": _auth_user_payload(db, user)}


@app.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED, tags=["authentication", "members"])
def register_member(payload: MemberRegistrationCreate, request: Request, db: Session = Depends(get_db)):
    raise HTTPException(status_code=403, detail="Member accounts are created by a Super Administrator")


@app.post("/api/v1/auth/change-password", tags=["authentication"])
def change_password(
    payload: PasswordChange,
    request: Request,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if user.role != "super_administrator":
        raise HTTPException(status_code=403, detail="Only a Super Administrator can update account passwords")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=422, detail="The new password must be different from the current password")
    try:
        valid_password = password_hasher.verify(user.password_hash, payload.current_password)
    except (InvalidHashError, VerifyMismatchError, VerificationError):
        valid_password = False
    if not valid_password:
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    session = request.state.admin_session
    user.password_hash = password_hasher.hash(payload.new_password)
    user.must_change_password = False
    now = _utc_now()
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    db.execute(delete(AdminSession).where(AdminSession.user_id == user.id, AdminSession.id != session.id))
    _record_activity(
        db,
        user.id,
        "password_change",
        "user",
        str(user.id),
        {"target_user_id": user.id, "login_id": user.login_id, "name": user.display_name},
    )
    db.commit()
    return {"data": {"status": "password_updated", "must_change_password": False}}


@app.get("/api/v1/auth/profile", tags=["authentication", "members"])
def get_member_profile(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "profile:manage")
    profile = db.get(MemberProfile, user.id)
    if not profile:
        return {"data": None}
    return {
        "data": {
            "display_name": profile.display_name,
            "phone": profile.phone,
            "academic_program": profile.academic_program,
            "semester": profile.semester,
        }
    }


@app.put("/api/v1/auth/profile", tags=["authentication", "members"])
def update_member_profile(
    payload: MemberProfileUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "profile:manage")
    profile = db.get(MemberProfile, user.id)
    values = payload.model_dump()
    if profile is None:
        profile = MemberProfile(user_id=user.id, **values)
        db.add(profile)
        changed_fields = list(values)
    else:
        changed_fields = [key for key, value in values.items() if getattr(profile, key) != value]
        for key, value in values.items():
            setattr(profile, key, value)
    user.display_name = payload.display_name
    _record_activity(db, user.id, "update_profile", "member_profile", str(user.id), {"changed_fields": sorted(changed_fields)})
    db.commit()
    return {
        "data": {
            "display_name": profile.display_name,
            "phone": profile.phone,
            "academic_program": profile.academic_program,
            "semester": profile.semester,
        }
    }


@app.get("/api/v1/auth/csrf", tags=["authentication"])
def refresh_csrf_token(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    session = request.state.admin_session
    csrf_token = secrets.token_urlsafe(32)
    session.csrf_hash = _digest(csrf_token)
    db.commit()
    return {"data": {"csrf_token": csrf_token}}


@app.get("/api/v1/auth/sessions", tags=["authentication"])
def list_own_sessions(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """List session metadata for the signed-in account without exposing token material."""
    current_session = request.state.admin_session
    rows = db.scalars(
        select(AdminSession)
        .where(AdminSession.user_id == user.id, AdminSession.expires_at > _utc_now())
        .order_by(AdminSession.created_at.desc(), AdminSession.id.desc())
    ).all()
    return {"data": [
        {
            "id": row.id,
            "created_at": row.created_at,
            "expires_at": row.expires_at,
            "is_current": row.id == current_session.id,
        }
        for row in rows
    ]}


@app.post("/api/v1/auth/sessions/revoke-others", tags=["authentication"])
def revoke_other_sessions(
    request: Request,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    current_session = request.state.admin_session
    removed = db.execute(
        delete(AdminSession).where(
            AdminSession.user_id == user.id,
            AdminSession.id != current_session.id,
        )
    ).rowcount or 0
    _record_activity(db, user.id, "sessions_revoke_others", "user", str(user.id), {"count": removed})
    db.commit()
    return {"data": {"revoked": removed}}


@app.delete("/api/v1/auth/sessions/{session_id}", tags=["authentication"])
def revoke_own_session(
    session_id: int,
    request: Request,
    response: Response,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    target = db.scalar(
        select(AdminSession).where(AdminSession.id == session_id, AdminSession.user_id == user.id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Session not found")
    current_session = request.state.admin_session
    is_current = target.id == current_session.id
    db.delete(target)
    _record_activity(db, user.id, "session_revoke", "user", str(user.id), {"session_id": session_id})
    db.commit()
    if is_current:
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE)
    return {"data": {"revoked": True, "current_session": is_current}}


@app.post("/api/v1/auth/logout", tags=["authentication"])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    session_and_user = None
    if token:
        session_and_user = db.execute(
            select(AdminSession, User)
            .join(User, User.id == AdminSession.user_id)
            .where(AdminSession.token_hash == _digest(token))
        ).one_or_none()

    if session_and_user:
        session, user = session_and_user
        if not _session_expired(session.expires_at) and user.is_active and user.deleted_at is None:
            csrf_token = request.headers.get("X-CSRF-Token", "")
            if not csrf_token or not hmac.compare_digest(_digest(csrf_token), session.csrf_hash):
                raise HTTPException(status_code=403, detail="CSRF token is missing or invalid")
            _record_activity(db, user.id, "logout", "user", str(user.id))
        db.delete(session)
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE)
    return {"data": {"status": "logged_out"}}


@app.get("/api/v1/admin/users", tags=["administration", "authentication"])
def list_admin_users(
    offset: int = 0,
    limit: int = 50,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    limit = min(max(limit, 1), 100)
    query = select(User).where(User.deleted_at.is_(None))
    count_query = select(func.count()).select_from(User).where(User.deleted_at.is_(None))
    if search:
        term = f"%{search.strip().lower()}%"
        account_filter = or_(
            func.lower(User.email).like(term),
            func.lower(User.login_id).like(term),
            func.lower(User.display_name).like(term),
            func.lower(User.role).like(term),
        )
        query = query.where(account_filter)
        count_query = count_query.where(account_filter)
    users = db.scalars(
        query.order_by(func.lower(func.coalesce(User.display_name, User.login_id, User.email)))
        .offset(max(offset, 0))
        .limit(limit)
    ).all()
    mfa_user_ids = set(db.scalars(
        select(AdminMfaCredential.user_id).where(AdminMfaCredential.user_id.in_([account.id for account in users]))
    ).all()) if users else set()
    total = db.scalar(count_query) or 0
    return {
        "data": [
            {
                "id": account.id,
                "name": account.display_name or account.login_id or account.email or f"Account {account.id}",
                "email": account.email,
                "login_id": account.login_id,
                "role": account.role,
                "role_label": account.role_record.label if account.role_record else account.role.replace("_", " ").title(),
                "role_is_system": bool(account.role_record.is_system) if account.role_record else True,
                "is_active": account.is_active,
                "mfa_enabled": account.id in mfa_user_ids,
                "must_change_password": False,
                "deleted_at": account.deleted_at,
                "created_at": account.created_at,
            }
            for account in users
        ],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.post("/api/v1/admin/users/{user_id}/mfa/reset", tags=["administration", "authentication"])
def reset_user_mfa(
    user_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    if user.id == user_id:
        raise HTTPException(status_code=409, detail="A Super Administrator cannot reset their own MFA")
    target = db.get(User, user_id)
    if target is None or target.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Account not found")
    if target.role == "member":
        raise HTTPException(status_code=409, detail="Member accounts do not use administrator MFA")
    credential = db.scalar(
        select(AdminMfaCredential)
        .where(AdminMfaCredential.user_id == target.id)
        .with_for_update()
    )
    if credential is None:
        raise HTTPException(status_code=409, detail="This account has no enrolled MFA factor")
    db.delete(credential)
    db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == target.id))
    db.execute(delete(MfaLoginChallenge).where(MfaLoginChallenge.user_id == target.id))
    revoked_sessions = db.execute(delete(AdminSession).where(AdminSession.user_id == target.id)).rowcount or 0
    _record_activity(db, user.id, "reset_user_mfa", "user", f"{target.id}:{target.role}")
    db.commit()
    return {"data": {"user_id": target.id, "mfa_reset": True, "sessions_revoked": revoked_sessions}}


def _replace_role_permissions(db: Session, role: Role, permission_names: list[str]) -> None:
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    if not permission_names:
        return
    permission_rows = db.scalars(select(models.Permission).where(models.Permission.name.in_(permission_names))).all()
    if len(permission_rows) != len(permission_names):
        raise HTTPException(status_code=422, detail="One or more permissions are unavailable")
    db.add_all(RolePermission(role_id=role.id, permission_id=permission.id) for permission in permission_rows)


def _custom_role_payload(db: Session, role: Role) -> dict:
    permissions = list(db.scalars(
        select(models.Permission.name)
        .join(RolePermission, RolePermission.permission_id == models.Permission.id)
        .where(RolePermission.role_id == role.id)
        .order_by(models.Permission.name)
    ).all())
    users_count = db.scalar(select(func.count()).select_from(User).where(User.role_id == role.id)) or 0
    return {
        "id": role.id,
        "name": role.name,
        "label": role.label,
        "is_system": role.is_system,
        "permissions": permissions,
        "user_count": users_count,
    }


def _role_permission_names(db: Session, role_id: int) -> list[str]:
    return list(db.scalars(
        select(models.Permission.name)
        .join(RolePermission, RolePermission.permission_id == models.Permission.id)
        .where(RolePermission.role_id == role_id)
        .order_by(models.Permission.name)
    ).all())


@app.get("/api/v1/admin/roles", tags=["administration", "authorization"])
def list_roles(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "roles:manage")
    roles = db.scalars(select(Role).order_by(Role.is_system.desc(), Role.label, Role.id)).all()
    catalog = [
        {
            "name": name,
            "description": description,
            "assignable_to_custom_role": name not in CUSTOM_ROLE_FORBIDDEN_PERMISSIONS,
        }
        for name, description in sorted(PERMISSION_DESCRIPTIONS.items())
    ]
    managed_permissions = db.execute(
        select(
            models.Permission.id,
            models.Permission.name,
            models.Permission.description,
            func.count(RolePermission.role_id).label("role_count"),
        )
        .outerjoin(RolePermission, RolePermission.permission_id == models.Permission.id)
        .where(~models.Permission.name.in_(tuple(PERMISSION_DESCRIPTIONS)))
        .group_by(models.Permission.id, models.Permission.name, models.Permission.description)
        .order_by(models.Permission.name, models.Permission.id)
    ).mappings().all()
    return {"data": {
        "roles": [_custom_role_payload(db, role) for role in roles],
        "permissions": catalog,
        "managed_permissions": [dict(permission) for permission in managed_permissions],
    }}


@app.delete("/api/v1/admin/permissions/{permission_id}", tags=["administration", "authorization"])
def delete_custom_permission(
    permission_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "roles:manage")
    permission = db.scalar(select(models.Permission).where(models.Permission.id == permission_id).with_for_update())
    if permission is None:
        raise HTTPException(status_code=404, detail="Permission record not found")
    if permission.name in PERMISSION_DESCRIPTIONS:
        raise HTTPException(status_code=409, detail="Built-in permissions cannot be deleted")
    role_count = db.scalar(
        select(func.count()).select_from(RolePermission).where(RolePermission.permission_id == permission.id)
    ) or 0
    if role_count:
        raise HTTPException(status_code=409, detail="Remove this permission from all roles before deleting it")

    permission_id = permission.id
    permission_name = permission.name
    _record_activity(db, user.id, "delete_permission", "permission", permission_name, {"role_count": 0})
    db.delete(permission)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Permission is in use and cannot be deleted") from None
    return {"data": {"id": permission_id, "name": permission_name, "deleted": True}}


@app.post("/api/v1/admin/roles", status_code=status.HTTP_201_CREATED, tags=["administration", "authorization"])
def create_custom_role(
    payload: CustomRoleCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "roles:manage")
    slug = _slugify(payload.label)
    if not slug:
        raise HTTPException(status_code=422, detail="Role name must include letters or numbers")
    role_name = f"custom_{slug[:23].replace('-', '_')}"
    if db.scalar(select(Role.id).where(Role.name == role_name)) is not None:
        raise HTTPException(status_code=409, detail="A role with this name already exists")
    role = Role(name=role_name, label=payload.label, is_system=False)
    db.add(role)
    try:
        db.flush()
        _replace_role_permissions(db, role, payload.permissions)
        _record_activity(db, user.id, "create_role", "role", role.name, {"label": role.label, "permissions": sorted(payload.permissions)})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A role with this name already exists") from None
    return {"data": _custom_role_payload(db, role)}


@app.put("/api/v1/admin/roles/{role_id}", tags=["administration", "authorization"])
def update_custom_role(
    role_id: int,
    payload: CustomRoleUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "roles:manage")
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=409, detail="Built-in roles cannot be edited")
    previous = _role_permission_names(db, role.id)
    previous_label = role.label
    role.label = payload.label
    _replace_role_permissions(db, role, payload.permissions)
    # Permission snapshots are returned at sign-in. Revoke sessions for users
    # on this role so changed grants cannot leave stale access in their browser.
    affected_user_ids = select(User.id).where(User.role_id == role.id)
    db.execute(delete(AdminSession).where(AdminSession.user_id.in_(affected_user_ids)))
    _record_activity(db, user.id, "update_role", "role", role.name, {
        "label": role.label,
        "label_from": previous_label,
        "permissions_from": previous,
        "permissions_to": sorted(payload.permissions),
    })
    db.commit()
    return {"data": _custom_role_payload(db, role)}


@app.delete("/api/v1/admin/roles/{role_id}", tags=["administration", "authorization"])
def delete_custom_role(
    role_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "roles:manage")
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=409, detail="Built-in roles cannot be deleted")
    users_count = db.scalar(select(func.count()).select_from(User).where(User.role_id == role.id)) or 0
    if users_count:
        raise HTTPException(status_code=409, detail="Reassign or deactivate users before deleting this role")
    deleted_name = role.name
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    _record_activity(db, user.id, "delete_role", "role", role.name, {"label": role.label})
    db.delete(role)
    db.commit()
    return {"data": {"deleted": True, "name": deleted_name}}


@app.post("/api/v1/admin/users", status_code=status.HTTP_201_CREATED, tags=["administration", "authentication"])
def create_admin_user(
    payload: AdminUserCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    email = str(payload.email) if payload.email else None
    if email and db.scalar(select(User.id).where(func.lower(User.email) == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with that email already exists")
    if db.scalar(
        select(User.id).where(func.lower(User.login_id) == payload.login_id)
    ) is not None:
        raise HTTPException(status_code=409, detail="An account with that User ID already exists")
    role = get_role(db, payload.role)
    account = User(
        display_name=payload.name,
        email=email,
        login_id=payload.login_id,
        password_hash=password_hasher.hash(payload.permanent_password),
        role=role.name,
        role_id=role.id,
        role_record=role,
        is_active=True,
        must_change_password=False,
        email_verified_at=None,
    )
    db.add(account)
    try:
        db.flush()
        if account.role == "member":
            db.add(MemberProfile(user_id=account.id, display_name=payload.name))
        _record_activity(
            db,
            user.id,
            "create_account",
            "user",
            str(account.id),
            {
                "target_user_id": account.id,
                "name": account.display_name,
                "login_id": account.login_id,
                "email": account.email,
                "role": account.role,
            },
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with that email or User ID already exists") from None

    return {
        "data": {
            "id": account.id,
            "name": account.display_name,
            "email": account.email,
            "login_id": account.login_id,
            "role": account.role,
            "is_active": account.is_active,
            "must_change_password": account.must_change_password,
        }
    }


@app.put("/api/v1/admin/users/{user_id}", tags=["administration", "authentication"])
def update_admin_user(
    user_id: int,
    payload: AdminUserUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    account = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.deleted_at is not None:
        raise HTTPException(status_code=409, detail="Deleted accounts cannot be changed or reactivated")
    target_role = get_role(db, payload.role)
    if target_role.is_system:
        if target_role.name not in ROLE_LABELS:
            raise HTTPException(status_code=422, detail="This system role cannot be assigned to an account")
    elif not target_role.name.startswith("custom_"):
        raise HTTPException(status_code=422, detail="Only managed custom roles can be assigned")
    current_role_id = account.role_id or db.scalar(select(Role.id).where(Role.name == account.role))
    super_administrator_role_id = get_role(db, "super_administrator").id
    if account.id == user.id and (target_role.id != current_role_id or payload.is_active != user.is_active):
        raise HTTPException(status_code=409, detail="You cannot change your own role or activation status")
    if account.is_active and current_role_id == super_administrator_role_id and (
        target_role.id != super_administrator_role_id or not payload.is_active
    ):
        active_super_administrators = db.scalar(
            select(func.count()).select_from(User).where(
                User.role_id == super_administrator_role_id,
                User.is_active.is_(True),
            )
        ) or 0
        if active_super_administrators <= 1:
            raise HTTPException(status_code=409, detail="At least one active super administrator must remain")

    previous_role = account.role
    previous_active = account.is_active
    changed = current_role_id != target_role.id or account.is_active != payload.is_active
    if changed:
        role_changed = current_role_id != target_role.id
        status_changed = account.is_active != payload.is_active
        if role_changed:
            set_user_role(db, account, payload.role)
            if account.role != "member":
                account.must_change_password = False
        account.is_active = payload.is_active
        executive_role_id = get_role(db, "executive_member").id
        if not payload.is_active or target_role.id != executive_role_id:
            assignments = db.execute(
                select(EventAssignment, Event.slug)
                .join(Event, Event.id == EventAssignment.event_id)
                .where(EventAssignment.user_id == account.id)
            ).all()
            for assignment, event_slug in assignments:
                db.execute(
                    delete(EventTask).where(
                        EventTask.event_id == assignment.event_id,
                        EventTask.assignee_id == account.id,
                    )
                )
                db.delete(assignment)
                _record_activity(db, user.id, "revoke_executive", "event", f"{event_slug}:{account.id}")
        db.execute(delete(AdminSession).where(AdminSession.user_id == account.id))
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == account.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=_utc_now())
        )
        if role_changed:
            _record_activity(
                db,
                user.id,
                "change_role",
                "user",
                str(account.id),
                {
                    "target_user_id": account.id,
                    "login_id": account.login_id,
                    "name": account.display_name,
                    "email": account.email,
                    "from_role": previous_role,
                    "to_role": account.role,
                },
            )
        if status_changed:
            _record_activity(
                db,
                user.id,
                "change_status",
                "user",
                str(account.id),
                {
                    "target_user_id": account.id,
                    "login_id": account.login_id,
                    "name": account.display_name,
                    "email": account.email,
                    "from_active": previous_active,
                    "to_active": account.is_active,
                },
            )
        db.commit()
    return {
        "data": {
            "id": account.id,
            "name": account.display_name,
            "email": account.email,
            "role": account.role,
            "is_active": account.is_active,
            "must_change_password": account.must_change_password if account.role == "member" else False,
            "created_at": account.created_at,
        }
    }


@app.delete("/api/v1/admin/users/{user_id}", tags=["administration", "authentication"])
def delete_admin_user(
    user_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if user.role != "super_administrator":
        raise HTTPException(status_code=403, detail="Only a Super Administrator can delete accounts")
    require_permission(db, user, "accounts:manage")
    if user_id == user.id:
        raise HTTPException(status_code=409, detail="You cannot delete your own account")

    account = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.role not in {"administrator", "bod_member", "executive_member", "member"}:
        raise HTTPException(status_code=409, detail="This system account cannot be deleted here")

    account_id = account.id
    account_role = account.role

    # Preserve historical records while removing references to the deleted user.
    db.execute(update(SystemSetting).where(SystemSetting.updated_by == account_id).values(updated_by=None))
    db.execute(update(ApplicationStatusHistory).where(ApplicationStatusHistory.changed_by == account_id).values(changed_by=None))
    db.execute(update(ContactReply).where(ContactReply.user_id == account_id).values(user_id=None))
    db.execute(update(ActivityLog).where(ActivityLog.user_id == account_id).values(user_id=None))
    db.execute(update(EventAssignment).where(EventAssignment.assigned_by == account_id).values(assigned_by=None))
    db.execute(update(EventTask).where(EventTask.created_by == account_id).values(created_by=None))
    db.execute(update(EventApproval).where(EventApproval.submitted_by == account_id).values(submitted_by=None))
    db.execute(update(EventApproval).where(EventApproval.reviewed_by == account_id).values(reviewed_by=None))
    db.execute(update(AnnouncementApproval).where(AnnouncementApproval.submitted_by == account_id).values(submitted_by=None))
    db.execute(update(AnnouncementApproval).where(AnnouncementApproval.reviewed_by == account_id).values(reviewed_by=None))

    # Event tasks depend on an active user/event assignment and cannot remain assigned after deletion.
    db.execute(delete(EventTask).where(EventTask.assignee_id == account_id))
    db.execute(delete(EventAssignment).where(EventAssignment.user_id == account_id))
    db.execute(delete(MemberProfile).where(MemberProfile.user_id == account_id))
    db.execute(delete(AdminSession).where(AdminSession.user_id == account.id))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == account_id))
    _record_activity(
        db,
        user.id,
        "delete_account",
        "user",
        f"{account_id}:{account_role}",
        {
            "target_user_id": account_id,
            "name": account.display_name,
            "login_id": account.login_id,
            "email": account.email,
            "role": account_role,
        },
    )
    db.delete(account)
    db.commit()
    return {"data": {"id": account_id, "role": account_role, "deleted": True}}


@app.put("/api/v1/admin/users/{user_id}/password", tags=["administration", "authentication"])
def change_admin_user_password(
    user_id: int,
    payload: AdminUserPasswordChange,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    account = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.id == user.id:
        raise HTTPException(status_code=409, detail="Use your own account security controls to change your password")
    if account.deleted_at is not None:
        raise HTTPException(status_code=409, detail="Deleted accounts cannot have their password changed")

    now = _utc_now()
    account.password_hash = password_hasher.hash(payload.new_password)
    account.must_change_password = False
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == account.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    if payload.revoke_sessions:
        revoked_sessions = db.execute(delete(AdminSession).where(AdminSession.user_id == account.id)).rowcount or 0
    else:
        revoked_sessions = 0
    _record_activity(
        db,
        user.id,
        "change_password",
        "user",
        str(account.id),
        {
            "target_user_id": account.id,
            "name": account.display_name,
            "login_id": account.login_id,
            "role": account.role,
            "sessions_revoked": bool(payload.revoke_sessions),
        },
    )
    db.commit()
    return {
        "data": {
            "id": account.id,
            "name": account.display_name,
            "login_id": account.login_id,
            "sessions_revoked": payload.revoke_sessions,
            "revoked_session_count": revoked_sessions,
        }
    }


@app.post("/api/v1/admin/users/{user_id}/send-password-link", tags=["administration", "authentication"])
def send_admin_user_password_link(
    user_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_super_administrator(user)
    require_permission(db, user, "accounts:manage")
    raise HTTPException(status_code=410, detail="Password changes are managed directly by a Super Administrator")


@app.get("/api/v1/admin/applications", tags=["administration"])
def list_applications(
    offset: int = 0,
    limit: int = 25,
    status_filter: str | None = None,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "applications:manage")
    limit = min(max(limit, 1), 100)
    filters = []
    if status_filter:
        filters.append(MembershipApplication.status == status_filter)
    if search and search.strip():
        term = f"%{search.strip()[:100]}%"
        filters.append(or_(
            MembershipApplication.application_id.ilike(term),
            MembershipApplication.full_name.ilike(term),
            MembershipApplication.email.ilike(term),
        ))
    query = select(MembershipApplication).where(*filters)
    applications = db.scalars(query.order_by(MembershipApplication.created_at.desc()).offset(max(offset, 0)).limit(limit)).all()
    total = db.scalar(select(func.count()).select_from(MembershipApplication).where(*filters)) or 0
    data = [
        {
            "application_id": item.application_id,
            "full_name": item.full_name,
            "email": item.email,
            "phone": item.phone,
            "academic_program": item.academic_program,
            "semester": item.semester,
            "interest": item.interest,
            "motivation": item.motivation,
            "experience": item.experience,
            "status": item.status,
            "internal_note": item.internal_note,
            "created_at": item.created_at,
        }
        for item in applications
    ]
    return {"data": data, "pagination": {"offset": max(offset, 0), "limit": limit, "total": total}}


RECYCLE_BIN_TYPES = {
    "member": (Member, Member.slug, Member.full_name, "members:manage"),
    "event": (Event, Event.slug, Event.title, "events:manage"),
    "announcement": (Announcement, Announcement.slug, Announcement.title, "announcements:manage"),
    "gallery_item": (GalleryItem, GalleryItem.slug, GalleryItem.title, "gallery:manage"),
    "site_content": (SiteContent, SiteContent.slug, SiteContent.title, "site_content:manage"),
}


@app.get("/api/v1/admin/recycle-bin", tags=["administration"])
def list_recycle_bin(
    offset: int = Query(default=0, ge=0, le=10000),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, *(config[3] for config in RECYCLE_BIN_TYPES.values()))
    records = []
    total = 0
    page_size = offset + limit
    for kind, (model, reference_column, title_column, permission) in RECYCLE_BIN_TYPES.items():
        if not has_permission(db, user, permission):
            continue
        total += db.scalar(select(func.count()).select_from(model).where(model.deleted_at.is_not(None))) or 0
        deleted = db.execute(
            select(reference_column, title_column, model.deleted_at)
            .where(model.deleted_at.is_not(None))
            .order_by(model.deleted_at.desc())
            .limit(page_size)
        ).all()
        records.extend({
            "type": kind,
            "reference": reference,
            "title": title,
            "deleted_at": deleted_at,
        } for reference, title, deleted_at in deleted)
    records.sort(key=lambda item: (item["deleted_at"], item["type"], item["reference"]), reverse=True)
    return {
        "data": records[offset:offset + limit],
        "pagination": {"offset": offset, "limit": limit, "total": total},
    }


def _gallery_upload_urls(item: GalleryItem) -> set[str]:
    return {
        value for value in (item.media_url, item.thumbnail_url)
        if isinstance(value, str) and value.startswith("/media/")
    }


def _remove_unreferenced_gallery_uploads(db: Session, media_urls: set[str]) -> None:
    for media_url in media_urls:
        match = re.fullmatch(r"/media/([a-f0-9]{32}\.(?:jpg|png|webp|mp4|webm|ogg))", media_url)
        if not match:
            continue
        referenced = db.scalar(
            select(GalleryItem.id)
            .where(or_(GalleryItem.media_url == media_url, GalleryItem.thumbnail_url == media_url))
            .limit(1)
        )
        if referenced is not None:
            continue
        try:
            (MEDIA_DIRECTORY / match.group(1)).unlink(missing_ok=True)
        except OSError:
            warnings.warn("An unused gallery upload could not be removed from media storage.", RuntimeWarning, stacklevel=2)


def _permanently_delete_recycle_item(db: Session, user: User, entity_type: str, item) -> set[str]:
    model, reference_column, title_column, _ = RECYCLE_BIN_TYPES[entity_type]
    reference = getattr(item, reference_column.key)
    title = getattr(item, title_column.key)
    deleted_at = item.deleted_at.isoformat() if item.deleted_at else None
    media_urls = _gallery_upload_urls(item) if entity_type == "gallery_item" else set()
    audit_metadata = {"title": title, "deleted_at": deleted_at}
    audit_reference = reference
    if len(reference) > 80:
        audit_reference = reference[:80]
        audit_metadata["full_reference"] = reference

    if entity_type == "event":
        db.execute(delete(EventApproval).where(EventApproval.event_id == item.id))
    elif entity_type == "announcement":
        db.execute(delete(AnnouncementApproval).where(AnnouncementApproval.announcement_id == item.id))

    db.delete(item)
    _record_activity(
        db,
        user.id,
        "permanent_delete",
        entity_type,
        audit_reference,
        audit_metadata,
    )
    return media_urls


@app.post("/api/v1/admin/recycle-bin/{entity_type}/{reference}/restore", tags=["administration"])
def restore_recycle_bin_item(
    entity_type: Literal["member", "event", "announcement", "gallery_item", "site_content"],
    reference: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    model, reference_column, _, permission = RECYCLE_BIN_TYPES[entity_type]
    require_permission(db, user, permission)
    item = db.scalar(
        select(model)
        .where(reference_column == reference, model.deleted_at.is_not(None))
        .with_for_update()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Deleted item not found")

    item.deleted_at = None
    if entity_type == "member":
        item.is_active = False
    elif entity_type == "event":
        item.status = "draft"
        item.approval_status = "not_required"
        item.registration_open = False
    elif entity_type == "announcement":
        item.status = "draft"
        item.approval_status = "not_required"
        item.published_at = None
    elif entity_type == "gallery_item":
        item.is_published = False
    else:
        item.is_published = False

    _record_activity(db, user.id, "restore", entity_type, reference)
    db.commit()
    return {"data": {"type": entity_type, "reference": reference, "restored": True}}


@app.delete("/api/v1/admin/recycle-bin/{entity_type}/{reference}", tags=["administration"])
def permanently_delete_recycle_bin_item(
    entity_type: Literal["member", "event", "announcement", "gallery_item", "site_content"],
    reference: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    model, reference_column, _, permission = RECYCLE_BIN_TYPES[entity_type]
    require_permission(db, user, permission)
    item = db.scalar(
        select(model)
        .where(reference_column == reference, model.deleted_at.is_not(None))
        .with_for_update()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Deleted item not found")

    media_urls = _permanently_delete_recycle_item(db, user, entity_type, item)
    db.commit()
    _remove_unreferenced_gallery_uploads(db, media_urls)
    return {"data": {"type": entity_type, "reference": reference, "deleted": True}}


@app.delete("/api/v1/admin/recycle-bin", tags=["administration"])
def empty_recycle_bin(user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    for _, (_, _, _, permission) in RECYCLE_BIN_TYPES.items():
        require_permission(db, user, permission)

    deleted_by_type = {entity_type: 0 for entity_type in RECYCLE_BIN_TYPES}
    media_urls = set()
    for entity_type, (model, reference_column, _, _) in RECYCLE_BIN_TYPES.items():
        items = db.scalars(
            select(model)
            .where(model.deleted_at.is_not(None))
            .with_for_update()
        ).all()
        deleted_by_type[entity_type] = len(items)
        for item in items:
            media_urls.update(_permanently_delete_recycle_item(db, user, entity_type, item))

    deleted_count = sum(deleted_by_type.values())
    _record_activity(db, user.id, "empty", "recycle_bin", metadata={
        "deleted_count": deleted_count,
        "deleted_by_type": deleted_by_type,
    })
    db.commit()
    _remove_unreferenced_gallery_uploads(db, media_urls)
    return {"data": {"deleted_count": deleted_count, "deleted_by_type": deleted_by_type}}


@app.put("/api/v1/admin/applications/{application_id}/status", tags=["administration"])
def update_application_status(
    application_id: str,
    payload: ApplicationStatusUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "applications:manage")
    application = db.scalar(select(MembershipApplication).where(MembershipApplication.application_id == application_id))
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    old_status = application.status
    application.status = payload.status
    application.internal_note = payload.internal_note
    db.add(
        ApplicationStatusHistory(
            application_id=application.id,
            old_status=old_status,
            new_status=payload.status,
            note=payload.internal_note,
            changed_by=user.id,
        )
    )
    _record_activity(
        db,
        user.id,
        "update_status",
        "membership_application",
        application_id,
        {"from_status": old_status, "to_status": application.status},
    )
    db.commit()
    if old_status != application.status and application.status in {"approved", "rejected", "information_requested"}:
        attempts = notify_application_status(application.email, application.full_name, application_id, application.status)
        _record_notification_attempts(db, "application_status", application_id, attempts)
    return {"data": {"application_id": application_id, "status": application.status}}


@app.delete("/api/v1/admin/applications/{application_id}", tags=["administration"])
def delete_application(
    application_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "applications:manage")
    application = db.scalar(
        select(MembershipApplication)
        .where(MembershipApplication.application_id == application_id)
        .with_for_update()
    )
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    db.execute(delete(ApplicationStatusHistory).where(ApplicationStatusHistory.application_id == application.id))
    _record_activity(db, user.id, "delete_application", "membership_application", application_id)
    db.delete(application)
    db.commit()
    return {"data": {"application_id": application_id, "deleted": True}}


@app.get("/api/v1/admin/messages", tags=["administration"])
def list_contact_messages(
    offset: int = 0,
    limit: int = 25,
    status_filter: str | None = None,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "contacts:manage")
    limit = min(max(limit, 1), 100)
    filters = []
    if status_filter:
        filters.append(ContactMessage.status == status_filter)
    if search and search.strip():
        term = f"%{search.strip()[:100]}%"
        filters.append(or_(
            ContactMessage.reference_id.ilike(term),
            ContactMessage.full_name.ilike(term),
            ContactMessage.email.ilike(term),
            ContactMessage.subject.ilike(term),
            ContactMessage.message.ilike(term),
        ))
    total = db.scalar(select(func.count()).select_from(ContactMessage).where(*filters)) or 0
    messages = db.scalars(
        select(ContactMessage).where(*filters).order_by(ContactMessage.created_at.desc()).offset(max(offset, 0)).limit(limit)
    ).all()
    replies_by_message = {item.id: [] for item in messages}
    if messages:
        reply_rows = db.execute(
            select(ContactReply, User.email)
            .outerjoin(User, User.id == ContactReply.user_id)
            .where(ContactReply.message_id.in_(replies_by_message))
            .order_by(ContactReply.created_at, ContactReply.id)
        ).all()
        for reply, responder in reply_rows:
            replies_by_message[reply.message_id].append({
                "body": reply.body,
                "created_at": reply.created_at,
                "responder": responder or "Former administrator",
            })
    return {
        "data": [
            {
                "reference_id": item.reference_id,
                "full_name": item.full_name,
                "email": item.email,
                "subject": item.subject,
                "message": item.message,
                "status": item.status,
                "created_at": item.created_at,
                "replies": replies_by_message[item.id],
            }
            for item in messages
        ],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.post("/api/v1/admin/messages/{reference_id}/replies", status_code=status.HTTP_201_CREATED, tags=["administration"])
def reply_to_contact_message(
    reference_id: str,
    payload: ContactReplyCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "contacts:manage")
    contact = db.scalar(select(ContactMessage).where(ContactMessage.reference_id == reference_id))
    if not contact:
        raise HTTPException(status_code=404, detail="Message not found")
    attempts = notify_contact_reply(contact.email, reference_id, contact.subject, payload.body)
    _record_notification_attempts(db, "contact_reply", reference_id, attempts)
    if not attempts or any(not sent for _, sent in attempts):
        raise HTTPException(status_code=503, detail="Reply could not be sent. Check the email configuration and try again.")
    reply = ContactReply(message_id=contact.id, user_id=user.id, body=payload.body)
    db.add(reply)
    contact.status = "replied"
    _record_activity(db, user.id, "reply", "contact_message", reference_id, {"status": "replied"})
    db.flush()
    db.commit()
    return {"data": {"reference_id": reference_id, "status": contact.status, "reply": {"body": reply.body, "created_at": reply.created_at}}}


@app.put("/api/v1/admin/messages/{reference_id}", tags=["administration"])
def update_contact_status(
    reference_id: str,
    payload: ContactStatusUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "contacts:manage")
    contact = db.scalar(select(ContactMessage).where(ContactMessage.reference_id == reference_id))
    if not contact:
        raise HTTPException(status_code=404, detail="Message not found")
    previous_status = contact.status
    contact.status = payload.status
    _record_activity(
        db,
        user.id,
        "update_status",
        "contact_message",
        reference_id,
        {"from_status": previous_status, "to_status": contact.status},
    )
    db.commit()
    return {"data": {"reference_id": reference_id, "status": contact.status}}


@app.delete("/api/v1/admin/messages/{reference_id}", tags=["administration"])
def delete_contact_message(
    reference_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "contacts:manage")
    contact = db.scalar(
        select(ContactMessage)
        .where(ContactMessage.reference_id == reference_id)
        .with_for_update()
    )
    if not contact:
        raise HTTPException(status_code=404, detail="Message not found")

    db.execute(delete(ContactReply).where(ContactReply.message_id == contact.id))
    _record_activity(db, user.id, "delete_contact_message", "contact_message", reference_id)
    db.delete(contact)
    db.commit()
    return {"data": {"reference_id": reference_id, "deleted": True}}


@app.get("/api/v1/site-settings", tags=["settings"])
def get_public_site_settings(db: Session = Depends(get_db)):
    payload = _site_settings_payload(db)
    homepage, configured = _homepage_config(db, HOMEPAGE_PUBLISHED_SETTING)
    payload["home_page"] = homepage
    payload["home_page_configured"] = configured
    return {"data": payload}


@app.get("/api/v1/admin/settings", tags=["administration", "settings"])
def get_admin_site_settings(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "settings:manage", "site_content:manage")
    return {"data": _admin_site_settings_payload(db)}


@app.put("/api/v1/admin/settings", tags=["administration", "settings"])
def update_admin_site_settings(
    payload: SiteSettingsUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    # This endpoint only edits the public, allowlisted website settings; secret
    # and platform-level configuration remains outside this route.
    require_any_permission(db, user, "settings:manage", "site_content:manage")
    settings_values = payload.model_dump(exclude_unset=True)
    current_settings = _site_settings_payload(db)
    changed_fields = []
    for key, value in settings_values.items():
        if key in {"navigation_items", "footer_links"} and value is None:
            continue
        setting = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
        if not setting:
            setting = SystemSetting(key=key, description=SITE_SETTING_DESCRIPTIONS[key], is_sensitive=False)
            db.add(setting)
            previous_value = current_settings.get(key)
        else:
            previous_value = current_settings.get(key)
        setting.value = json.dumps(value, separators=(",", ":")) if key in {"navigation_items", "footer_links"} else str(value) if value is not None else None
        if previous_value != value:
            changed_fields.append(key)
        setting.updated_by = user.id
    _record_activity(db, user.id, "update", "site_settings", "public", {"changed_fields": changed_fields})
    db.commit()
    return {"data": _admin_site_settings_payload(db)}


@app.delete("/api/v1/admin/settings/{key}", tags=["administration", "settings"])
def delete_admin_site_setting(
    key: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "settings:manage", "site_content:manage")
    if key not in DEFAULT_SITE_SETTINGS:
        raise HTTPException(status_code=409, detail="This setting is protected from deletion")
    setting = db.scalar(select(SystemSetting).where(SystemSetting.key == key).with_for_update())
    if setting is None:
        raise HTTPException(status_code=404, detail="Saved setting override not found")
    if setting.is_sensitive:
        raise HTTPException(status_code=409, detail="Sensitive settings cannot be deleted here")
    db.delete(setting)
    _record_activity(db, user.id, "delete_setting_override", "site_settings", key, {"reset_to_default": True})
    db.commit()
    return {"data": {"key": key, "deleted": True}}


@app.get("/api/v1/admin/public-homepage", tags=["administration", "site content"])
def get_admin_public_homepage(response: Response, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "site_content:manage")
    response.headers["Cache-Control"] = "private, no-store"
    published, is_published = _homepage_config(db, HOMEPAGE_PUBLISHED_SETTING)
    draft, has_draft = _homepage_config(db, HOMEPAGE_DRAFT_SETTING)
    if not has_draft:
        draft = published if is_published else _homepage_default_config(db)
    return {"data": {"draft": draft, "published": published, "is_published": is_published}}


@app.put("/api/v1/admin/public-homepage/draft", tags=["administration", "site content"])
def save_public_homepage_draft(
    payload: HomepageUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "site_content:manage")
    previous, _ = _homepage_config(db, HOMEPAGE_DRAFT_SETTING)
    config = _without_removed_homepage_sections(payload.model_dump(mode="json"))
    changed_sections, changed_fields = _homepage_change_summary(previous, config)
    _save_homepage_setting(db, HOMEPAGE_DRAFT_SETTING, config, user)
    _record_activity(db, user.id, "save_draft", "site_homepage", "home", {"changed_sections": changed_sections, "changed_fields": changed_fields})
    db.commit()
    return {"data": config}


@app.post("/api/v1/admin/public-homepage/publish", tags=["administration", "site content"])
def publish_public_homepage(user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "site_content:manage")
    draft_setting = db.scalar(
        select(SystemSetting).where(SystemSetting.key == HOMEPAGE_DRAFT_SETTING, SystemSetting.is_sensitive.is_(False))
    )
    if not draft_setting or not draft_setting.value:
        raise HTTPException(status_code=409, detail="Save a homepage draft before publishing")
    try:
        config = _without_removed_homepage_sections(HomepageUpdate.model_validate(json.loads(draft_setting.value)).model_dump(mode="json"))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=409, detail="The saved homepage draft is invalid; save it again before publishing") from exc
    previous, _ = _homepage_config(db, HOMEPAGE_PUBLISHED_SETTING)
    changed_sections, changed_fields = _homepage_change_summary(previous, config)
    _save_homepage_setting(db, HOMEPAGE_PUBLISHED_SETTING, config, user)
    _record_activity(db, user.id, "publish", "site_homepage", "home", {"changed_sections": changed_sections, "changed_fields": changed_fields})
    db.commit()
    return {"data": {"published": True, "homepage": config}}


@app.get("/api/v1/admin/public-homepage/preview", tags=["administration", "site content"])
def preview_public_homepage(response: Response, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "site_content:manage")
    response.headers["Cache-Control"] = "private, no-store"
    draft, has_draft = _homepage_config(db, HOMEPAGE_DRAFT_SETTING)
    published, _ = _homepage_config(db, HOMEPAGE_PUBLISHED_SETTING)
    config = draft if has_draft else published
    return {
        "data": {
            **_site_settings_payload(db),
            "home_page": config,
            "home_page_configured": True,
            "preview_mode": True,
        }
    }


@app.post(
    "/api/v1/admin/public-homepage/media",
    status_code=status.HTTP_201_CREATED,
    tags=["administration", "site content"],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {mime_type: {"schema": {"type": "string", "format": "binary"}} for mime_type in IMAGE_MIME_TYPES},
        }
    },
)
async def upload_public_homepage_image(request: Request, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "site_content:manage")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in IMAGE_MIME_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP image")
    temporary_path, streamed_type = await _stream_gallery_upload(request)
    stored_path = None
    try:
        extension = _validate_gallery_upload(temporary_path, streamed_type)
        filename = f"{uuid4().hex}.{extension}"
        stored_path = MEDIA_DIRECTORY / filename
        temporary_path.rename(stored_path)
        _record_activity(db, user.id, "upload", "homepage_media", filename, {"media_type": streamed_type})
        db.commit()
        return {"data": {"media_url": f"/media/{filename}"}}
    except Exception:
        db.rollback()
        temporary_path.unlink(missing_ok=True)
        if stored_path:
            stored_path.unlink(missing_ok=True)
        raise


@app.get("/api/v1/member-years", tags=["members"])
def list_public_member_years(db: Session = Depends(get_db)):
    return {"data": _member_years_payload(db)}


@app.get("/api/v1/members", tags=["members"])
def list_public_members(
    offset: int = 0,
    limit: int = 50,
    search: str | None = None,
    position: str | None = None,
    bs_year: int | None = Query(default=None, ge=2000, le=2200),
    db: Session = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    selected_year = bs_year if bs_year is not None else _active_member_year(db)
    filters = [Member.bs_year == selected_year, Member.is_active.is_(True), Member.deleted_at.is_(None)]
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(Member.full_name.ilike(term), Member.position.ilike(term)))
    if position:
        filters.append(Member.position == position[:120])
    total = db.scalar(select(func.count()).select_from(Member).where(*filters)) or 0
    members = db.scalars(
        select(Member).where(*filters).order_by(*member_ordering()).offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_member_payload(member, public=True) for member in members],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total, "total_label": f"{total}+"},
    }


@app.get("/api/v1/members/{slug}", tags=["members"])
def get_public_member(slug: str, db: Session = Depends(get_db)):
    member = db.scalar(
        select(Member).where(Member.slug == slug, Member.is_active.is_(True), Member.deleted_at.is_(None))
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    return {"data": _member_payload(member, public=True)}


@app.get("/api/v1/announcements", tags=["announcements"])
def list_public_announcements(
    offset: int = 0,
    limit: int = 25,
    search: str | None = None,
    category: str | None = None,
    featured: bool | None = None,
    db: Session = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    filters = [
        Announcement.status == "published",
        Announcement.approval_status == "approved",
        Announcement.deleted_at.is_(None),
        or_(Announcement.scheduled_at.is_(None), Announcement.scheduled_at <= _utc_now()),
    ]
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(Announcement.title.ilike(term), Announcement.summary.ilike(term), Announcement.body.ilike(term)))
    if category:
        filters.append(Announcement.category == category[:100])
    if featured is not None:
        filters.append(Announcement.is_featured.is_(featured))
    total = db.scalar(select(func.count()).select_from(Announcement).where(*filters)) or 0
    records = db.scalars(
        select(Announcement).where(*filters)
        .order_by(Announcement.is_featured.desc(), Announcement.published_at.desc(), Announcement.created_at.desc())
        .offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_announcement_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/api/v1/announcements/categories", tags=["announcements"])
def list_public_announcement_categories(db: Session = Depends(get_db)):
    filters = [
        Announcement.status == "published",
        Announcement.approval_status == "approved",
        Announcement.deleted_at.is_(None),
        or_(Announcement.scheduled_at.is_(None), Announcement.scheduled_at <= _utc_now()),
    ]
    categories = db.scalars(
        select(Announcement.category).where(*filters).distinct().order_by(Announcement.category)
    ).all()
    return {"data": categories}


@app.get("/api/v1/announcements/{slug}", tags=["announcements"])
def get_public_announcement(slug: str, db: Session = Depends(get_db)):
    announcement = db.scalar(
        select(Announcement).where(
            Announcement.slug == slug,
            Announcement.status == "published",
            Announcement.approval_status == "approved",
            Announcement.deleted_at.is_(None),
            or_(Announcement.scheduled_at.is_(None), Announcement.scheduled_at <= _utc_now()),
        )
    )
    if not announcement:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return {"data": _announcement_payload(announcement)}


@app.get("/api/v1/site-content", tags=["site content"])
def list_public_site_content(
    section: Literal["home", "about", "events", "members", "gallery", "news", "contact", "join", "technology"] | None = None,
    offset: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    filters = [SiteContent.is_published.is_(True), SiteContent.deleted_at.is_(None)]
    if section:
        filters.append(SiteContent.section == section)
    total = db.scalar(select(func.count()).select_from(SiteContent).where(*filters)) or 0
    records = db.scalars(
        select(SiteContent).where(*filters)
        .order_by(SiteContent.section, SiteContent.sort_order, SiteContent.created_at.desc())
        .offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_site_content_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/api/v1/gallery", tags=["gallery"])
def list_public_gallery(
    offset: int = 0,
    limit: int = 30,
    search: str | None = None,
    category: str | None = None,
    type: Literal["photo", "video"] | None = None,
    db: Session = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    filters = [GalleryItem.is_published.is_(True), GalleryItem.deleted_at.is_(None)]
    if type:
        filters.append(GalleryItem.media_type == type)
    if category:
        filters.append(GalleryCategory.name == category[:100])
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(GalleryItem.title.ilike(term), GalleryItem.description.ilike(term)))
    query = select(GalleryItem).outerjoin(GalleryCategory, GalleryItem.category_id == GalleryCategory.id).where(*filters)
    total = db.scalar(
        select(func.count()).select_from(GalleryItem)
        .outerjoin(GalleryCategory, GalleryItem.category_id == GalleryCategory.id).where(*filters)
    ) or 0
    records = db.scalars(
        query.order_by(GalleryItem.is_featured.desc(), GalleryItem.created_at.desc())
        .offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_gallery_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/api/v1/gallery/categories", tags=["gallery"])
def list_public_gallery_categories(db: Session = Depends(get_db)):
    categories = db.scalars(
        select(GalleryCategory.name)
        .join(GalleryItem, GalleryItem.category_id == GalleryCategory.id)
        .where(GalleryItem.is_published.is_(True))
        .where(GalleryItem.deleted_at.is_(None))
        .distinct()
        .order_by(GalleryCategory.name)
    ).all()
    return {"data": categories}


@app.get("/api/v1/gallery/{slug}", tags=["gallery"])
def get_public_gallery_item(slug: str, db: Session = Depends(get_db)):
    item = db.scalar(
        select(GalleryItem).where(
            GalleryItem.slug == slug,
            GalleryItem.is_published.is_(True),
            GalleryItem.deleted_at.is_(None),
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Gallery item not found")
    return {"data": _gallery_payload(item)}


@app.get("/api/v1/admin/member-years", tags=["administration", "members"])
def list_admin_member_years(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "members:read", "members:manage")
    counts = dict(db.execute(
        select(Member.bs_year, func.count(Member.id))
        .where(Member.deleted_at.is_(None))
        .group_by(Member.bs_year)
    ).all())
    years = db.scalars(select(MemberYear).order_by(MemberYear.bs_year.desc())).all()
    return {"data": {
        "years": [
            {"bs_year": year.bs_year, "is_active": year.is_active, "member_count": counts.get(year.bs_year, 0)}
            for year in years
        ],
        "active_year": _active_member_year(db),
    }}


@app.post("/api/v1/admin/member-years", status_code=status.HTTP_201_CREATED, tags=["administration", "members"])
def create_member_year(payload: MemberYearCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    if _member_year_exists(db, payload.bs_year):
        raise HTTPException(status_code=409, detail=f"BS year {payload.bs_year} already exists")
    if payload.make_active:
        db.execute(update(MemberYear).values(is_active=False))
    year = MemberYear(bs_year=payload.bs_year, is_active=payload.make_active)
    db.add(year)
    _record_activity(db, user.id, "create", "member_year", str(year.bs_year), {"is_active": year.is_active})
    db.commit()
    return {"data": {"bs_year": year.bs_year, "is_active": year.is_active, "member_count": 0}}


@app.put("/api/v1/admin/member-years/{bs_year}/activate", tags=["administration", "members"])
def activate_member_year(bs_year: int, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    year = db.get(MemberYear, bs_year)
    if year is None:
        raise HTTPException(status_code=404, detail=f"BS year {bs_year} has not been created")
    db.execute(update(MemberYear).values(is_active=False))
    year.is_active = True
    _record_activity(db, user.id, "activate", "member_year", str(bs_year), {})
    db.commit()
    return {"data": {"bs_year": year.bs_year, "is_active": True}}


@app.get("/api/v1/admin/member-years/{bs_year}/export.csv", tags=["administration", "members"])
def export_member_year_csv(bs_year: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    _validate_member_year(db, bs_year)
    members = db.scalars(
        select(Member).where(Member.bs_year == bs_year, Member.deleted_at.is_(None))
        .order_by(*member_ordering())
    ).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    headers = [
        "bs_year", "slug", "full_name", "position", "biography", "academic_program", "semester",
        "photo_url", "email", "phone", "public_contact", "social_links", "is_active", "sort_order",
    ]
    writer.writerow(headers)
    for member in members:
        row = _member_payload(member)
        values = []
        for key in headers:
            value = json.dumps(row.get(key), separators=(",", ":"), ensure_ascii=False) if key == "social_links" else row.get(key)
            text_value = "" if value is None else str(value)
            if text_value.startswith(("=", "+", "-", "@", "\t", "\r")):
                text_value = "'" + text_value
            values.append(text_value)
        writer.writerow(values)
    _record_activity(db, user.id, "export", "member_year", str(bs_year), {"format": "csv", "count": len(members)})
    db.commit()
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="members-{bs_year}.csv"',
            "Cache-Control": "private, no-store",
        },
    )


@app.post("/api/v1/admin/member-years/{bs_year}/import", status_code=status.HTTP_201_CREATED, tags=["administration", "members"])
async def import_member_year_csv(bs_year: int, request: Request, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    _validate_member_year(db, bs_year)
    content = await request.body()
    if not content or len(content) > 1_000_000:
        raise HTTPException(status_code=413 if content else 400, detail="CSV file must be non-empty and no larger than 1 MB")
    try:
        text_content = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text_content))
        required_columns = {"full_name", "position"}
        if not reader.fieldnames or not required_columns.issubset({name.strip() for name in reader.fieldnames if name}):
            raise HTTPException(status_code=422, detail="CSV must include full_name and position columns")
        current_keys = {
            member.full_name.casefold()
            for member in db.scalars(select(Member).where(Member.bs_year == bs_year, Member.deleted_at.is_(None))).all()
        }
        parsed_members = []
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise HTTPException(status_code=422, detail=f"CSV row {row_number} contains more columns than the header")
            if not any((value or "").strip() for value in row.values() if value is not None):
                continue
            if len(parsed_members) >= 500:
                raise HTTPException(status_code=413, detail="CSV imports are limited to 500 member records")
            row = {(key or "").strip(): (value or "").strip() for key, value in row.items()}
            def parse_bool(field: str, default: bool) -> bool:
                value = row.get(field, "").casefold()
                if not value:
                    return default
                if value in {"true", "1", "yes"}:
                    return True
                if value in {"false", "0", "no"}:
                    return False
                raise ValueError(f"{field} must be true or false")

            try:
                social_links = json.loads(row.get("social_links") or "{}")
                sort_order = int(row.get("sort_order") or 0)
                payload = MemberCreate.model_validate({
                    "bs_year": bs_year,
                    "full_name": row.get("full_name", ""),
                    "position": row.get("position", ""),
                    "biography": row.get("biography") or None,
                    "academic_program": row.get("academic_program") or None,
                    "semester": row.get("semester") or None,
                    "photo_url": row.get("photo_url") or None,
                    "email": row.get("email") or None,
                    "phone": row.get("phone") or None,
                    "public_contact": parse_bool("public_contact", False),
                    "social_links": social_links,
                    "is_active": parse_bool("is_active", True),
                    "sort_order": sort_order,
                })
            except (ValueError, TypeError) as exc:
                raise HTTPException(status_code=422, detail=f"Invalid CSV row {row_number}: {exc}") from exc
            duplicate_key = payload.full_name.casefold()
            if duplicate_key in current_keys:
                raise HTTPException(status_code=409, detail=f"CSV row {row_number} duplicates a member and position already in BS year {bs_year}")
            current_keys.add(duplicate_key)
            values = payload.model_dump()
            values["email_verified_at"] = None
            parsed_members.append(Member(slug=_unique_slug(db, Member, f"{payload.full_name}-{bs_year}"), **values))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV file must use UTF-8 encoding") from exc
    except csv.Error as exc:
        raise HTTPException(status_code=422, detail="CSV file could not be parsed") from exc
    db.add_all(parsed_members)
    _record_activity(db, user.id, "import", "member_year", str(bs_year), {"format": "csv", "count": len(parsed_members)})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Import conflicts with an existing member record") from exc
    return {"data": {"bs_year": bs_year, "imported": len(parsed_members)}}


@app.get("/api/v1/admin/members", tags=["administration", "members"])
def list_admin_members(
    offset: int = 0,
    limit: int = 50,
    search: str | None = None,
    position: str | None = None,
    bs_year: int | None = Query(default=None, ge=2000, le=2200),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "members:read", "members:manage")
    limit = min(max(limit, 1), 100)
    selected_year = bs_year if bs_year is not None else _active_member_year(db)
    filters = [Member.bs_year == selected_year, Member.deleted_at.is_(None)]
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(Member.full_name.ilike(term), Member.position.ilike(term)))
    if position:
        filters.append(Member.position == position[:120])
    total = db.scalar(select(func.count()).select_from(Member).where(*filters)) or 0
    members = db.scalars(
        select(Member).where(*filters).order_by(*member_ordering()).offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_member_payload(member, public=not has_permission(db, user, "members:manage")) for member in members],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.post("/api/v1/admin/members", status_code=status.HTTP_201_CREATED, tags=["administration", "members"])
def create_member(payload: MemberCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    bs_year = payload.bs_year if payload.bs_year is not None else _active_member_year(db)
    _validate_member_year(db, bs_year)
    values = payload.model_dump()
    values["bs_year"] = bs_year
    if values["email"]:
        values["email_verified_at"] = None
    else:
        values["email"] = None
    member = Member(slug=_unique_slug(db, Member, f"{payload.full_name}-{bs_year}"), **values)
    db.add(member)
    db.flush()
    _record_activity(db, user.id, "create", "member", member.slug, {"bs_year": member.bs_year, "changed_fields": sorted(values)})
    db.commit()
    return {"data": _member_payload(member)}


@app.put("/api/v1/admin/members/{slug}", tags=["administration", "members"])
def update_member(slug: str, payload: MemberCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    member = db.scalar(select(Member).where(Member.slug == slug, Member.deleted_at.is_(None)))
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    previous_bs_year = member.bs_year
    bs_year = payload.bs_year if payload.bs_year is not None else previous_bs_year
    moving_year = bs_year != previous_bs_year
    if moving_year:
        _validate_member_year(db, bs_year)
        duplicate = db.scalar(select(Member.id).where(
            Member.id != member.id,
            Member.bs_year == bs_year,
            func.lower(func.trim(Member.full_name)) == payload.full_name.casefold(),
            Member.deleted_at.is_(None),
        ))
        if duplicate is not None:
            raise HTTPException(
                status_code=409,
                detail=f"{payload.full_name} already has a record in BS year {payload.bs_year}; the record was not moved.",
            )
    values = payload.model_dump()
    values["bs_year"] = bs_year
    requested_email = str(values["email"]) if values["email"] else None
    if requested_email is None:
        values["email"] = None
        values["email_verified_at"] = None
    elif requested_email != member.email:
        values["email"] = requested_email
        values["email_verified_at"] = None
    else:
        values["email"] = requested_email
        values["email_verified_at"] = member.email_verified_at
    changed_fields = [key for key, value in values.items() if getattr(member, key) != value]
    for key, value in values.items():
        setattr(member, key, value)
    activity = {"bs_year": member.bs_year, "changed_fields": sorted(changed_fields)}
    if moving_year:
        activity.update({"from_bs_year": previous_bs_year, "to_bs_year": member.bs_year})
    _record_activity(db, user.id, "update", "member", member.slug, activity)
    db.commit()
    return {"data": _member_payload(member)}


@app.post("/api/v1/admin/members/{slug}/clone", status_code=status.HTTP_201_CREATED, tags=["administration", "members"])
def clone_member_to_year(
    slug: str,
    target_year: int = Query(ge=2000, le=2200),
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "members:manage")
    member = db.scalar(select(Member).where(Member.slug == slug, Member.deleted_at.is_(None)))
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")
    _validate_member_year(db, target_year)
    if target_year == member.bs_year:
        raise HTTPException(status_code=422, detail="Choose a different BS year to clone this member")
    duplicate = db.scalar(select(Member.id).where(
        Member.bs_year == target_year,
        Member.full_name == member.full_name,
        Member.deleted_at.is_(None),
    ))
    if duplicate is not None:
        raise HTTPException(status_code=409, detail=f"{member.full_name} already has a record in BS year {target_year}")
    values = {
        "bs_year": target_year,
        "full_name": member.full_name,
        "position": member.position,
        "biography": member.biography,
        "academic_program": member.academic_program,
        "semester": member.semester,
        "photo_url": member.photo_url,
        "email": member.email,
        "email_verified_at": member.email_verified_at,
        "phone": member.phone,
        "public_contact": member.public_contact,
        "social_links": member.social_links or {},
        "is_active": member.is_active,
        "sort_order": member.sort_order,
    }
    clone = Member(slug=_unique_slug(db, Member, f"{member.slug}-{target_year}"), **values)
    db.add(clone)
    db.flush()
    _record_activity(db, user.id, "clone", "member", clone.slug, {"source_slug": member.slug, "source_year": member.bs_year, "bs_year": target_year})
    db.commit()
    return {"data": _member_payload(clone)}


@app.delete("/api/v1/admin/members/{slug}", tags=["administration", "members"])
def deactivate_member(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "members:manage")
    member = db.scalar(select(Member).where(Member.slug == slug, Member.deleted_at.is_(None)))
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    previous_active = member.is_active
    member.is_active = False
    member.deleted_at = _utc_now()
    _record_activity(db, user.id, "delete", "member", member.slug, {"bs_year": member.bs_year, "was_active": previous_active})
    db.commit()
    return {"data": {"slug": member.slug, "deleted": True}}


@app.get("/api/v1/admin/announcements", tags=["administration", "announcements"])
def list_admin_announcements(
    offset: int = 0,
    limit: int = 50,
    status_filter: Literal["draft", "published"] | None = None,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "announcements:manage", "announcements:read")
    limit = min(max(limit, 1), 100)
    filters = [Announcement.deleted_at.is_(None)]
    if is_bod_reviewer(db, user):
        filters.append(
            or_(
                Announcement.approval_status == "pending",
                (Announcement.status == "published") & (Announcement.approval_status == "approved"),
            )
        )
    elif not has_permission(db, user, "announcements:manage"):
        filters.extend((Announcement.status == "published", Announcement.approval_status == "approved"))
    if status_filter:
        filters.append(Announcement.status == status_filter)
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(Announcement.title.ilike(term), Announcement.body.ilike(term)))
    query = select(Announcement).where(*filters)
    total = db.scalar(select(func.count()).select_from(Announcement).where(*filters)) or 0
    records = db.scalars(
        query.order_by(Announcement.created_at.desc()).offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_announcement_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.post("/api/v1/admin/announcements", status_code=status.HTTP_201_CREATED, tags=["administration", "announcements"])
def create_announcement(payload: AnnouncementCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "announcements:manage")
    values = payload.model_dump()
    requested_publication = values["status"] == "published"
    values["status"] = "draft"
    approval_status = "pending" if requested_publication else "not_required"
    announcement = Announcement(
        slug=_unique_slug(db, Announcement, payload.title),
        approval_status=approval_status,
        published_at=None,
        **values,
    )
    db.add(announcement)
    try:
        db.flush()
        if requested_publication:
            db.add(AnnouncementApproval(announcement_id=announcement.id, submitted_by=user.id))
        _record_activity(
            db,
            user.id,
            "submit" if requested_publication else "create",
            "announcement",
            announcement.slug,
            {"changed_fields": sorted(payload.model_dump()), "requested_status": "published" if requested_publication else "draft"},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The announcement conflicts with existing content") from None
    return {"data": _announcement_payload(announcement)}


@app.put("/api/v1/admin/announcements/{slug}", tags=["administration", "announcements"])
def update_announcement(
    slug: str,
    payload: AnnouncementCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "announcements:manage")
    announcement = db.scalar(select(Announcement).where(Announcement.slug == slug, Announcement.deleted_at.is_(None)))
    if not announcement:
        raise HTTPException(status_code=404, detail="Announcement not found")
    if announcement.approval_status == "pending":
        raise HTTPException(status_code=409, detail="This announcement is awaiting a review decision")
    values = payload.model_dump()
    requested_publication = values["status"] == "published"
    values["status"] = "draft"
    changed_fields = [key for key, value in values.items() if getattr(announcement, key) != value]
    for key, value in values.items():
        setattr(announcement, key, value)
    announcement.approval_status = "pending" if requested_publication else "not_required"
    announcement.published_at = None
    if requested_publication:
        db.add(AnnouncementApproval(announcement_id=announcement.id, submitted_by=user.id))
    _record_activity(
        db,
        user.id,
        "submit" if requested_publication else "update",
        "announcement",
        announcement.slug,
        {"changed_fields": sorted(changed_fields), "requested_status": "published" if requested_publication else "draft"},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The announcement conflicts with an existing review") from None
    return {"data": _announcement_payload(announcement)}


@app.post("/api/v1/admin/announcements/{slug}/approval", tags=["administration", "announcements"])
def decide_announcement_approval(
    slug: str,
    payload: ApprovalDecision,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "announcements:approve")
    announcement = db.scalar(
        select(Announcement).where(Announcement.slug == slug, Announcement.deleted_at.is_(None)).with_for_update()
    )
    if not announcement or announcement.approval_status != "pending":
        raise HTTPException(status_code=409, detail="No pending announcement review exists")
    review = db.scalar(
        select(AnnouncementApproval)
        .where(AnnouncementApproval.announcement_id == announcement.id, AnnouncementApproval.decision.is_(None))
        .order_by(AnnouncementApproval.id.desc())
        .with_for_update()
    )
    if not review:
        raise HTTPException(status_code=409, detail="No pending announcement review exists")
    now = _utc_now()
    published_at = (
        now
        if payload.decision == "approved" and (announcement.scheduled_at is None or _as_utc(announcement.scheduled_at) <= now)
        else None
    )
    content_update = db.execute(
        update(Announcement)
        .where(Announcement.id == announcement.id, Announcement.approval_status == "pending")
        .values(
            approval_status=payload.decision,
            status="published" if payload.decision == "approved" else "draft",
            published_at=published_at,
        )
    )
    if content_update.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="The announcement review has already been decided")
    review_update = db.execute(
        update(AnnouncementApproval)
        .where(AnnouncementApproval.id == review.id, AnnouncementApproval.decision.is_(None))
        .values(decision=payload.decision, note=payload.note, reviewed_by=user.id, reviewed_at=now)
    )
    if review_update.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="The announcement review has already been decided")
    _record_activity(
        db,
        user.id,
        f"{payload.decision}_announcement",
        "announcement",
        announcement.slug,
        {"decision": payload.decision},
    )
    db.commit()
    announcement = db.get(Announcement, announcement.id)
    return {"data": _announcement_payload(announcement)}


@app.delete("/api/v1/admin/announcements/{slug}", tags=["administration", "announcements"])
def delete_announcement(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "announcements:manage")
    announcement = db.scalar(select(Announcement).where(Announcement.slug == slug, Announcement.deleted_at.is_(None)))
    if not announcement:
        raise HTTPException(status_code=404, detail="Announcement not found")
    previous_status = announcement.status
    announcement.status = "draft"
    announcement.published_at = None
    announcement.deleted_at = _utc_now()
    _record_activity(db, user.id, "delete", "announcement", announcement.slug, {"from_status": previous_status})
    db.commit()
    return {"data": {"slug": announcement.slug, "status": announcement.status, "deleted": True}}


@app.get("/api/v1/admin/site-content", tags=["administration", "site content"])
def list_admin_site_content(
    offset: int = 0,
    limit: int = 50,
    section: Literal["home", "about", "events", "members", "gallery", "news", "contact", "join", "technology"] | None = None,
    is_published: bool | None = None,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "site_content:manage", "site_content:read")
    limit = min(max(limit, 1), 100)
    filters = [SiteContent.deleted_at.is_(None)]
    if not has_permission(db, user, "site_content:manage"):
        filters.append(SiteContent.is_published.is_(True))
    if section:
        filters.append(SiteContent.section == section)
    if is_published is not None:
        filters.append(SiteContent.is_published.is_(is_published))
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(SiteContent.title.ilike(term), SiteContent.body.ilike(term)))
    total = db.scalar(select(func.count()).select_from(SiteContent).where(*filters)) or 0
    records = db.scalars(
        select(SiteContent).where(*filters)
        .order_by(SiteContent.section, SiteContent.sort_order, SiteContent.created_at.desc())
        .offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_site_content_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.post("/api/v1/admin/site-content", status_code=status.HTTP_201_CREATED, tags=["administration", "site content"])
def create_site_content(
    payload: SiteContentCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "site_content:manage")
    record = SiteContent(slug=_unique_slug(db, SiteContent, payload.title), **payload.model_dump())
    db.add(record)
    db.flush()
    _record_activity(db, user.id, "create", "site_content", record.slug, {"section": record.section})
    db.commit()
    return {"data": _site_content_payload(record)}


@app.put("/api/v1/admin/site-content/{slug}", tags=["administration", "site content"])
def update_site_content(
    slug: str,
    payload: SiteContentCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "site_content:manage")
    record = db.scalar(select(SiteContent).where(SiteContent.slug == slug, SiteContent.deleted_at.is_(None)))
    if not record:
        raise HTTPException(status_code=404, detail="Website content not found")
    values = payload.model_dump()
    changed_fields = [key for key, value in values.items() if getattr(record, key) != value]
    for key, value in values.items():
        setattr(record, key, value)
    _record_activity(db, user.id, "update", "site_content", record.slug, {"changed_fields": sorted(changed_fields)})
    db.commit()
    return {"data": _site_content_payload(record)}


@app.delete("/api/v1/admin/site-content/{slug}", tags=["administration", "site content"])
def delete_site_content(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "site_content:manage")
    record = db.scalar(select(SiteContent).where(SiteContent.slug == slug, SiteContent.deleted_at.is_(None)))
    if not record:
        raise HTTPException(status_code=404, detail="Website content not found")
    was_published = record.is_published
    record.is_published = False
    record.deleted_at = _utc_now()
    _record_activity(db, user.id, "delete", "site_content", record.slug, {"was_published": was_published})
    db.commit()
    return {"data": {"slug": record.slug, "deleted": True}}


@app.get("/api/v1/admin/gallery/categories", tags=["administration", "gallery"])
def list_gallery_categories(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "gallery:manage", "gallery:read")
    categories = db.scalars(select(GalleryCategory).order_by(GalleryCategory.name)).all()
    return {"data": [{"slug": item.slug, "name": item.name} for item in categories]}


@app.post("/api/v1/admin/gallery/categories", status_code=status.HTTP_201_CREATED, tags=["administration", "gallery"])
def create_gallery_category(
    payload: GalleryCategoryCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "gallery:manage")
    if db.scalar(select(GalleryCategory.id).where(func.lower(GalleryCategory.name) == payload.name.lower())) is not None:
        raise HTTPException(status_code=409, detail="A gallery category with this name already exists")
    category = GalleryCategory(slug=_unique_slug(db, GalleryCategory, payload.name), name=payload.name)
    db.add(category)
    db.flush()
    _record_activity(db, user.id, "create", "gallery_category", category.slug, {"name": category.name})
    db.commit()
    return {"data": {"slug": category.slug, "name": category.name}}


@app.put("/api/v1/admin/gallery/categories/{slug}", tags=["administration", "gallery"])
def update_gallery_category(
    slug: str,
    payload: GalleryCategoryCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "gallery:manage")
    category = db.scalar(select(GalleryCategory).where(GalleryCategory.slug == slug))
    if not category:
        raise HTTPException(status_code=404, detail="Gallery category not found")
    duplicate = db.scalar(
        select(GalleryCategory.id).where(
            func.lower(GalleryCategory.name) == payload.name.lower(),
            GalleryCategory.id != category.id,
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="A gallery category with this name already exists")
    previous_name = category.name
    category.name = payload.name
    _record_activity(
        db,
        user.id,
        "update",
        "gallery_category",
        category.slug,
        {"from_name": previous_name, "to_name": category.name},
    )
    db.commit()
    return {"data": {"slug": category.slug, "name": category.name}}


@app.delete("/api/v1/admin/gallery/categories/{slug}", tags=["administration", "gallery"])
def delete_gallery_category(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "gallery:manage")
    category = db.scalar(select(GalleryCategory).where(GalleryCategory.slug == slug))
    if not category:
        raise HTTPException(status_code=404, detail="Gallery category not found")
    db.query(GalleryItem).filter(GalleryItem.category_id == category.id).update({GalleryItem.category_id: None})
    _record_activity(db, user.id, "delete", "gallery_category", category.slug, {"name": category.name})
    db.delete(category)
    db.commit()
    return {"data": {"slug": slug, "deleted": True}}


@app.get("/api/v1/admin/gallery", tags=["administration", "gallery"])
def list_admin_gallery(
    offset: int = 0,
    limit: int = 50,
    type: Literal["photo", "video"] | None = None,
    category: str | None = None,
    is_published: bool | None = None,
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "gallery:manage", "gallery:read")
    limit = min(max(limit, 1), 100)
    filters = [GalleryItem.deleted_at.is_(None)]
    if not has_permission(db, user, "gallery:manage"):
        filters.append(GalleryItem.is_published.is_(True))
    if type:
        filters.append(GalleryItem.media_type == type)
    if category:
        filters.append(GalleryItem.category.has(GalleryCategory.slug == category))
    if is_published is not None:
        filters.append(GalleryItem.is_published.is_(is_published))
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(GalleryItem.title.ilike(term), GalleryItem.description.ilike(term)))
    total = db.scalar(select(func.count()).select_from(GalleryItem).where(*filters)) or 0
    records = db.scalars(
        select(GalleryItem).where(*filters).order_by(GalleryItem.created_at.desc())
        .offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_gallery_payload(item) for item in records],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/media/{filename}", include_in_schema=False)
def get_uploaded_gallery_media(filename: str, request: Request):
    if not re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp|mp4|webm|ogg)", filename):
        raise HTTPException(status_code=404, detail="Media not found")
    media_path = MEDIA_DIRECTORY / filename
    if not media_path.is_file():
        raise HTTPException(status_code=404, detail="Media not found")

    extension = media_path.suffix[1:]
    media_type = {
        "jpg": "image/jpeg", "png": "image/png", "webp": "image/webp",
        "mp4": "video/mp4", "webm": "video/webm", "ogg": "video/ogg",
    }[extension]
    common_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    }
    range_header = request.headers.get("range")
    if not range_header:
        response = FileResponse(media_path, media_type=media_type, headers=common_headers)
        return response

    file_size = media_path.stat().st_size
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip()) if len(range_header) <= 128 else None
    if not match or file_size == 0:
        return Response(status_code=416, headers={**common_headers, "Content-Range": f"bytes */{file_size}"})
    first, last = match.groups()
    try:
        if not first:
            suffix_length = int(last or 0)
            if suffix_length <= 0:
                return Response(status_code=416, headers={**common_headers, "Content-Range": f"bytes */{file_size}"})
            start = max(file_size - suffix_length, 0)
            end = file_size - 1
        else:
            start = int(first)
            end = int(last) if last else file_size - 1
            if start >= file_size or end < start:
                return Response(status_code=416, headers={**common_headers, "Content-Range": f"bytes */{file_size}"})
            end = min(end, file_size - 1)
    except (ValueError, OverflowError):
        return Response(status_code=416, headers={**common_headers, "Content-Range": f"bytes */{file_size}"})

    headers = {
        **common_headers,
        "Content-Length": str(end - start + 1),
        "Content-Range": f"bytes {start}-{end}/{file_size}",
    }
    return StreamingResponse(
        _iter_media_range(media_path, start, end),
        status_code=206,
        media_type=media_type,
        headers=headers,
    )


@app.post("/api/v1/admin/gallery", status_code=status.HTTP_201_CREATED, tags=["administration", "gallery"])
def create_gallery_item(payload: GalleryCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "gallery:manage")
    values = payload.model_dump(exclude={"category"})
    media_type = values.pop("type")
    category = _get_or_create_gallery_category(db, payload.category)
    item = GalleryItem(
        slug=_unique_slug(db, GalleryItem, payload.title),
        media_type=media_type,
        category=category,
        **values,
    )
    db.add(item)
    db.flush()
    _record_activity(
        db,
        user.id,
        "create",
        "gallery_item",
        item.slug,
        {"media_type": item.media_type, "is_featured": item.is_featured, "is_published": item.is_published},
    )
    db.commit()
    return {"data": _gallery_payload(item)}


@app.post(
    "/api/v1/admin/gallery/uploads",
    status_code=status.HTTP_201_CREATED,
    tags=["administration", "gallery"],
    openapi_extra=MEDIA_UPLOAD_OPENAPI,
)
async def upload_gallery_media(
    request: Request,
    title: str = Query(min_length=2, max_length=180),
    description: str | None = Query(default=None, max_length=3000),
    category: str | None = Query(default=None, max_length=100),
    is_featured: bool = False,
    is_published: bool = False,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "gallery:manage")
    title = title.strip()
    if len(title) < 2:
        raise HTTPException(status_code=422, detail="Title must contain at least two non-space characters")
    category_name = category.strip() if category else None
    if category is not None and not category_name:
        raise HTTPException(status_code=422, detail="Category cannot contain only whitespace")
    temporary_path, content_type = await _stream_gallery_upload(request)
    try:
        extension = _validate_gallery_upload(temporary_path, content_type)
        category_record = _get_or_create_gallery_category(db, category_name)
        item = GalleryItem(
            slug=_unique_slug(db, GalleryItem, title),
            media_type="photo" if content_type in IMAGE_MIME_TYPES else "video",
            title=title,
            description=description.strip() if description and description.strip() else None,
            category=category_record,
            is_featured=is_featured,
            is_published=is_published,
        )
        return {"data": _commit_gallery_upload(
            db, user, item, temporary_path, extension, item.media_type
        )}
    finally:
        temporary_path.unlink(missing_ok=True)


@app.put(
    "/api/v1/admin/gallery/{slug}/image",
    tags=["administration", "gallery"],
    openapi_extra=MEDIA_UPLOAD_OPENAPI,
)
@app.put(
    "/api/v1/admin/gallery/{slug}/media",
    tags=["administration", "gallery"],
    openapi_extra=MEDIA_UPLOAD_OPENAPI,
)
async def replace_gallery_media(
    slug: str,
    request: Request,
    title: str = Query(min_length=2, max_length=180),
    description: str | None = Query(default=None, max_length=3000),
    category: str | None = Query(default=None, max_length=100),
    is_featured: bool = False,
    is_published: bool = False,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "gallery:manage")
    item = db.scalar(select(GalleryItem).where(GalleryItem.slug == slug, GalleryItem.deleted_at.is_(None)))
    if not item:
        raise HTTPException(status_code=404, detail="Gallery item not found")
    title = title.strip()
    if len(title) < 2:
        raise HTTPException(status_code=422, detail="Title must contain at least two non-space characters")
    category_name = category.strip() if category else None
    if category is not None and not category_name:
        raise HTTPException(status_code=422, detail="Category cannot contain only whitespace")
    temporary_path, content_type = await _stream_gallery_upload(request)
    try:
        extension = _validate_gallery_upload(temporary_path, content_type)
        item.media_type = "photo" if content_type in IMAGE_MIME_TYPES else "video"
        item.title = title
        item.description = description.strip() if description and description.strip() else None
        item.category = _get_or_create_gallery_category(db, category_name)
        item.is_featured = is_featured
        item.is_published = is_published
        return {"data": _commit_gallery_upload(
            db, user, item, temporary_path, extension, item.media_type
        )}
    finally:
        temporary_path.unlink(missing_ok=True)


@app.put("/api/v1/admin/gallery/{slug}", tags=["administration", "gallery"])
def update_gallery_item(
    slug: str,
    payload: GalleryCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "gallery:manage")
    item = db.scalar(select(GalleryItem).where(GalleryItem.slug == slug, GalleryItem.deleted_at.is_(None)))
    if not item:
        raise HTTPException(status_code=404, detail="Gallery item not found")
    values = payload.model_dump(exclude={"category"})
    changed_fields = [key for key, value in values.items() if getattr(item, "media_type" if key == "type" else key) != value]
    item.media_type = values.pop("type")
    previous_category = item.category.slug if item.category else None
    item.category = _get_or_create_gallery_category(db, payload.category)
    if previous_category != (item.category.slug if item.category else None):
        changed_fields.append("category")
    for key, value in values.items():
        setattr(item, key, value)
    _record_activity(db, user.id, "update", "gallery_item", item.slug, {"changed_fields": sorted(changed_fields)})
    db.commit()
    return {"data": _gallery_payload(item)}


@app.delete("/api/v1/admin/gallery/{slug}", tags=["administration", "gallery"])
def delete_gallery_item(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "gallery:manage")
    item = db.scalar(select(GalleryItem).where(GalleryItem.slug == slug, GalleryItem.deleted_at.is_(None)))
    if not item:
        raise HTTPException(status_code=404, detail="Gallery item not found")
    was_published = item.is_published
    item.is_published = False
    item.deleted_at = _utc_now()
    _record_activity(db, user.id, "delete", "gallery_item", item.slug, {"was_published": was_published})
    db.commit()
    return {"data": {"slug": item.slug, "deleted": True}}


@app.get("/api/v1/events", tags=["events"])
def list_public_events(
    period: Literal["all", "upcoming", "ongoing", "past"] = "all",
    offset: int = 0,
    limit: int = 25,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    now = _utc_now()
    filters = [
        or_(
            Event.status == "published",
            and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
        ),
        Event.approval_status == "approved",
        Event.deleted_at.is_(None),
        _event_has_no_confirmed_registrations(),
    ]
    if period == "upcoming":
        filters.append(Event.starts_at >= now)
    elif period == "past":
        filters.append(func.coalesce(Event.ends_at, Event.starts_at) < now)
    elif period == "ongoing":
        filters.extend((Event.starts_at <= now, Event.ends_at.is_not(None), Event.ends_at >= now))
    if search:
        term = f"%{search[:100]}%"
        filters.append(or_(Event.title.ilike(term), Event.description.ilike(term), Event.location.ilike(term)))
    total = db.scalar(select(func.count()).select_from(Event).where(*filters)) or 0
    ordering = Event.starts_at.desc() if period == "past" else Event.starts_at.asc()
    events = db.scalars(
        select(Event).where(*filters).order_by(ordering).offset(max(offset, 0)).limit(limit)
    ).all()
    return {
        "data": [_event_payload(db, event) for event in events],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/api/v1/events/{slug}", tags=["events"])
def get_public_event(slug: str, db: Session = Depends(get_db)):
    now = _utc_now()
    event = db.scalar(
        select(Event).where(
            Event.slug == slug,
            or_(
                Event.status == "published",
                and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
            ),
            Event.approval_status == "approved",
            Event.deleted_at.is_(None),
            _event_has_no_confirmed_registrations(),
        )
    )
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"data": _event_payload(db, event)}


@app.post("/api/v1/events/{slug}/register", status_code=status.HTTP_201_CREATED, tags=["events"])
def register_for_event(
    slug: str,
    payload: EventRegistrationCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    _allow_request(request, request_windows, limit=8, window_seconds=3600)
    now = _utc_now()
    event = db.scalar(
        select(Event).where(
            Event.slug == slug,
            or_(
                Event.status == "published",
                and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
            ),
            Event.approval_status == "approved",
            Event.deleted_at.is_(None),
        ).with_for_update()
    )
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    registered_attendee = db.scalar(
        select(EventRegistration.id).where(
            EventRegistration.event_id == event.id,
            EventRegistration.status == "registered",
        ).limit(1)
    )
    if registered_attendee is not None:
        raise HTTPException(status_code=404, detail="Event not found")
    event_end = _as_utc(event.ends_at or event.starts_at)
    if not event.registration_open or event_end < now:
        raise HTTPException(status_code=409, detail="Registration is not open for this event")

    email = str(payload.email).lower()
    registration = db.scalar(
        select(EventRegistration).where(EventRegistration.event_id == event.id, EventRegistration.email == email)
    )
    if registration and registration.status == "registered":
        raise HTTPException(status_code=409, detail="This email is already registered for the event")
    registered_count = db.scalar(
        select(func.count()).select_from(EventRegistration).where(
            EventRegistration.event_id == event.id,
            EventRegistration.status == "registered",
        )
    ) or 0
    if event.capacity is not None and registered_count >= event.capacity:
        raise HTTPException(status_code=409, detail="Event registration is full")

    if registration:
        registration.full_name = payload.full_name
        registration.class_name = payload.class_name
        registration.section = payload.section
        registration.stream = payload.stream
        registration.phone = payload.phone
        registration.status = "registered"
        reference = registration.reference_id
    else:
        reference = f"EVT-{secrets.token_hex(6).upper()}"
        registration = EventRegistration(
            reference_id=reference,
            event_id=event.id,
            full_name=payload.full_name,
            email=email,
            class_name=payload.class_name,
            section=payload.section,
            stream=payload.stream,
            phone=payload.phone,
        )
        db.add(registration)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This email is already registered for the event") from None
    attempts = notify_event_registration(email, payload.full_name, event.title, reference)
    _record_notification_attempts(db, "event_registration", reference, attempts)
    return {"data": {"reference_id": reference, "event_slug": event.slug, "status": "registered"}}


@app.get("/api/v1/admin/events", tags=["administration", "events"])
def list_admin_events(
    offset: int = 0,
    limit: int = 50,
    status_filter: Literal["draft", "published", "scheduled", "archived"] | None = None,
    approval_status: Literal["pending", "approved", "rejected", "not_required"] | None = None,
    period: Literal["all", "upcoming", "ongoing", "past"] = "all",
    search: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "events:manage", "events:read", "events:assigned_read")
    limit = min(max(limit, 1), 100)
    filters = [Event.deleted_at.is_(None)]
    if approval_status:
        filters.append(Event.approval_status == approval_status)
    now = _utc_now()
    publicly_published = and_(
        Event.approval_status == "approved",
        or_(
            Event.status == "published",
            and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
        ),
    )
    if is_bod_reviewer(db, user):
        filters.append(
            or_(
                Event.approval_status == "pending",
                publicly_published,
            )
        )
    elif has_permission(db, user, "events:assigned_read") and not has_permission(db, user, "events:read"):
        filters.append(Event.id.in_(
            select(EventAssignment.event_id).where(EventAssignment.user_id == user.id)
        ))
    elif not has_permission(db, user, "events:manage"):
        filters.append(publicly_published)
    if status_filter == "published":
        now = _utc_now()
        filters.append(publicly_published)
    elif status_filter == "scheduled":
        filters.extend((Event.status == "scheduled", Event.scheduled_at > _utc_now()))
    elif status_filter:
        filters.append(Event.status == status_filter)
    if period == "upcoming":
        filters.append(Event.starts_at >= _utc_now())
    elif period == "ongoing":
        now = _utc_now()
        filters.extend((
            Event.starts_at <= now,
            Event.ends_at.is_not(None),
            Event.ends_at >= now,
            Event.approval_status == "approved",
            or_(
                Event.status == "published",
                and_(Event.status == "scheduled", Event.scheduled_at.is_not(None), Event.scheduled_at <= now),
            ),
        ))
    elif period == "past":
        filters.append(func.coalesce(Event.ends_at, Event.starts_at) < _utc_now())
    if search and search.strip():
        term = f"%{search.strip()[:100]}%"
        filters.append(or_(Event.title.ilike(term), Event.description.ilike(term), Event.location.ilike(term)))
    ordering = Event.starts_at.asc() if period in {"upcoming", "ongoing"} else Event.starts_at.desc()
    events = db.scalars(
        select(Event).where(*filters).order_by(ordering).offset(max(offset, 0)).limit(limit)
    ).all()
    total = db.scalar(select(func.count()).select_from(Event).where(*filters)) or 0
    return {
        "data": [_event_payload(db, event) for event in events],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.get("/api/v1/admin/events/{slug}", tags=["administration", "events"])
def get_admin_event(slug: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "events:manage", "events:read", "events:assigned_read")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if has_permission(db, user, "events:assigned_read") and not has_permission(db, user, "events:read"):
        require_event_assignment(db, user, event.id)
    elif is_bod_reviewer(db, user):
        if event.approval_status != "pending" and not (
            event.approval_status == "approved"
            and (event.status == "published" or (event.status == "scheduled" and event.scheduled_at and _as_utc(event.scheduled_at) <= _utc_now()))
        ):
            raise HTTPException(status_code=404, detail="Event not found")
    elif not has_permission(db, user, "events:manage") and (
        event.approval_status != "approved"
        or not (event.status == "published" or (event.status == "scheduled" and event.scheduled_at and _as_utc(event.scheduled_at) <= _utc_now()))
    ):
        raise HTTPException(status_code=404, detail="Event not found")
    return {"data": _event_payload(db, event)}


@app.get("/api/v1/admin/events/{slug}/assignments", tags=["administration", "events"])
def list_event_assignments(slug: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "assignments:read", "assignments:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    assignments = db.execute(
        select(EventAssignment, User.email)
        .join(User, User.id == EventAssignment.user_id)
        .where(EventAssignment.event_id == event.id)
        .order_by(EventAssignment.created_at, EventAssignment.id)
    ).all()
    return {
        "data": [
            {"user_id": assignment.user_id, "email": email, "created_at": assignment.created_at}
            for assignment, email in assignments
        ]
    }


@app.get("/api/v1/admin/executives", tags=["administration", "events"])
def list_assignable_executives(user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_permission(db, user, "assignments:manage")
    executive_role_id = get_role(db, "executive_member").id
    executives = db.scalars(
        select(User)
        .where(
            User.role_id == executive_role_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
        .order_by(User.email)
    ).all()
    return {"data": [{"id": executive.id, "email": executive.email} for executive in executives]}


@app.post("/api/v1/admin/events/{slug}/assignments", status_code=status.HTTP_201_CREATED, tags=["administration", "events"])
def assign_event_executive(
    slug: str,
    payload: EventAssignmentCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "assignments:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    executive_role_id = get_role(db, "executive_member").id
    executive = db.scalar(
        select(User).where(
            User.id == payload.user_id,
            User.role_id == executive_role_id,
            User.is_active.is_(True),
        )
    )
    if not executive:
        raise HTTPException(status_code=422, detail="Only active Executive Members can be assigned")
    assignment = EventAssignment(user_id=executive.id, event_id=event.id, assigned_by=user.id)
    db.add(assignment)
    try:
        db.flush()
        _record_activity(
            db,
            user.id,
            "assign_executive",
            "event",
            f"{event.slug}:{executive.id}",
            {"executive_user_id": executive.id},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This Executive Member is already assigned to the event") from None
    return {"data": {"event_slug": event.slug, "user_id": executive.id, "email": executive.email}}


@app.delete("/api/v1/admin/events/{slug}/assignments/{user_id}", tags=["administration", "events"])
def revoke_event_executive(
    slug: str,
    user_id: int,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "assignments:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    assignment = db.scalar(
        select(EventAssignment).where(EventAssignment.event_id == event.id, EventAssignment.user_id == user_id)
    )
    if not assignment:
        raise HTTPException(status_code=404, detail="Event assignment not found")
    db.execute(delete(EventTask).where(EventTask.event_id == event.id, EventTask.assignee_id == user_id))
    db.delete(assignment)
    _record_activity(
        db,
        user.id,
        "revoke_executive",
        "event",
        f"{event.slug}:{user_id}",
        {"executive_user_id": user_id, "removed_tasks": True},
    )
    db.commit()
    return {"data": {"event_slug": event.slug, "user_id": user_id, "assigned": False}}


@app.get("/api/v1/admin/events/{slug}/tasks", tags=["administration", "events"])
def list_event_tasks(slug: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    require_any_permission(db, user, "tasks:manage", "tasks:assigned_manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    query = select(EventTask).where(EventTask.event_id == event.id)
    if not has_permission(db, user, "tasks:manage"):
        require_event_assignment(db, user, event.id)
        query = query.where(EventTask.assignee_id == user.id)
    tasks = db.scalars(query.order_by(EventTask.due_at, EventTask.id)).all()
    return {"data": [_event_task_payload(task) for task in tasks]}


@app.post("/api/v1/admin/events/{slug}/tasks", status_code=status.HTTP_201_CREATED, tags=["administration", "events"])
def create_event_task(
    slug: str,
    payload: EventTaskCreate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "tasks:manage", "tasks:assigned_manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    is_task_manager = has_permission(db, user, "tasks:manage")
    if not is_task_manager:
        require_event_assignment(db, user, event.id)
        if payload.assignee_id != user.id:
            raise HTTPException(status_code=403, detail="Executive Members may only assign tasks to themselves")
    assignee = db.get(User, payload.assignee_id)
    executive_role_id = get_role(db, "executive_member").id
    if (
        not assignee
        or not assignee.is_active
        or assignee.role_id != executive_role_id
        or not has_event_assignment(db, assignee, event.id)
    ):
        raise HTTPException(status_code=409, detail="The task assignee must be assigned to this event")
    task = EventTask(
        event_id=event.id,
        assignee_id=payload.assignee_id,
        created_by=user.id,
        title=payload.title,
        description=payload.description,
        due_at=payload.due_at,
    )
    db.add(task)
    db.flush()
    _record_activity(
        db,
        user.id,
        "create_event_task",
        "event_task",
        str(task.id),
        {"event_slug": event.slug, "assignee_id": task.assignee_id},
    )
    db.commit()
    return {"data": _event_task_payload(task)}


@app.put("/api/v1/admin/events/{slug}/tasks/{task_id}", tags=["administration", "events"])
def update_event_task_status(
    slug: str,
    task_id: int,
    payload: EventTaskStatusUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "tasks:manage", "tasks:assigned_manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    task = db.get(EventTask, task_id)
    if not event or not task or task.event_id != event.id:
        raise HTTPException(status_code=404, detail="Event task not found")
    if not has_permission(db, user, "tasks:manage"):
        require_event_assignment(db, user, event.id)
        if task.assignee_id != user.id:
            raise HTTPException(status_code=404, detail="Event task not found")
    previous_status = task.status
    task.status = payload.status
    _record_activity(
        db,
        user.id,
        "update_event_task",
        "event_task",
        str(task.id),
        {"event_slug": event.slug, "from_status": previous_status, "to_status": task.status},
    )
    db.commit()
    return {"data": _event_task_payload(task)}


@app.post("/api/v1/admin/events", status_code=status.HTTP_201_CREATED, tags=["administration", "events"])
def create_event(payload: EventCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "events:manage")
    values = payload.model_dump()
    requested_publication = values["status"] in {"published", "scheduled"}
    requested_status = values["status"]
    scheduled_at = values["scheduled_at"]
    values["status"] = (
        "scheduled" if requested_publication and scheduled_at and _as_utc(scheduled_at) > _utc_now()
        else "draft" if requested_publication
        else requested_status
    )
    event = Event(
        slug=_unique_slug(db, Event, payload.title),
        approval_status="pending" if requested_publication else "not_required",
        **values,
    )
    db.add(event)
    try:
        db.flush()
        if requested_publication:
            db.add(EventApproval(event_id=event.id, submitted_by=user.id))
        _record_activity(
            db,
            user.id,
            "submit" if requested_publication else "create",
            "event",
            event.slug,
            {"changed_fields": sorted(payload.model_dump()), "requested_status": "published" if requested_publication else "draft"},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The event conflicts with existing content") from None
    return {"data": _event_payload(db, event)}


@app.put("/api/v1/admin/events/{slug}", tags=["administration", "events"])
def update_event(slug: str, payload: EventCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "events:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.approval_status == "pending":
        raise HTTPException(status_code=409, detail="This event is awaiting a review decision")
    values = payload.model_dump()
    requested_publication = values["status"] in {"published", "scheduled"}
    requested_status = values["status"]
    scheduled_at = values["scheduled_at"]
    values["status"] = (
        "scheduled" if requested_publication and scheduled_at and _as_utc(scheduled_at) > _utc_now()
        else "draft" if requested_publication
        else requested_status
    )
    if values["capacity"] is not None:
        registrations = db.scalar(
            select(func.count()).select_from(EventRegistration).where(
                EventRegistration.event_id == event.id,
                EventRegistration.status == "registered",
            )
        ) or 0
        if values["capacity"] < registrations:
            raise HTTPException(status_code=409, detail="Capacity cannot be lower than the current registered count")
    changed_fields = [key for key, value in values.items() if getattr(event, key) != value]
    for key, value in values.items():
        setattr(event, key, value)
    event.approval_status = "pending" if requested_publication else "not_required"
    if requested_publication:
        db.add(EventApproval(event_id=event.id, submitted_by=user.id))
    _record_activity(
        db,
        user.id,
        "submit" if requested_publication else "update",
        "event",
        event.slug,
        {"changed_fields": sorted(changed_fields), "requested_status": "published" if requested_publication else "draft"},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The event conflicts with an existing review") from None
    return {"data": _event_payload(db, event)}


@app.post("/api/v1/admin/events/{slug}/approval", tags=["administration", "events"])
def decide_event_approval(
    slug: str,
    payload: ApprovalDecision,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_permission(db, user, "events:approve")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)).with_for_update())
    if not event or event.approval_status != "pending":
        raise HTTPException(status_code=409, detail="No pending event review exists")
    review = db.scalar(
        select(EventApproval)
        .where(EventApproval.event_id == event.id, EventApproval.decision.is_(None))
        .order_by(EventApproval.id.desc())
        .with_for_update()
    )
    if not review:
        raise HTTPException(status_code=409, detail="No pending event review exists")
    now = _utc_now()
    event_values = {
        "approval_status": payload.decision,
        "status": (
            "scheduled"
            if payload.decision == "approved" and event.scheduled_at and _as_utc(event.scheduled_at) > now
            else "published" if payload.decision == "approved"
            else "draft"
        ),
    }
    if payload.decision == "rejected":
        event_values["registration_open"] = False
    content_update = db.execute(
        update(Event)
        .where(Event.id == event.id, Event.approval_status == "pending")
        .values(**event_values)
    )
    if content_update.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="The event review has already been decided")
    review_update = db.execute(
        update(EventApproval)
        .where(EventApproval.id == review.id, EventApproval.decision.is_(None))
        .values(decision=payload.decision, note=payload.note, reviewed_by=user.id, reviewed_at=now)
    )
    if review_update.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="The event review has already been decided")
    _record_activity(db, user.id, f"{payload.decision}_event", "event", event.slug, {"decision": payload.decision})
    db.commit()
    event = db.get(Event, event.id)
    return {"data": _event_payload(db, event)}


@app.delete("/api/v1/admin/events/{slug}", tags=["administration", "events"])
def unpublish_event(slug: str, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    require_permission(db, user, "events:delete")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    previous_status = event.status
    event.status = "draft"
    event.registration_open = False
    event.deleted_at = _utc_now()
    _record_activity(db, user.id, "delete", "event", event.slug, {"from_status": previous_status})
    db.commit()
    return {"data": {"slug": event.slug, "deleted": True}}


@app.get("/api/v1/admin/events/{slug}/registrations", tags=["administration", "events"])
def list_event_registrations(
    slug: str,
    offset: int = 0,
    limit: int = 100,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "registrations:manage", "registrations:assigned_manage")
    is_registration_manager = has_permission(db, user, "registrations:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if not is_registration_manager:
        require_event_assignment(db, user, event.id)
    limit = min(max(limit, 1), 100)
    filters = [EventRegistration.event_id == event.id]
    if not is_registration_manager:
        filters.append(EventRegistration.status == "registered")
    registrations = db.scalars(
        select(EventRegistration).where(*filters)
        .order_by(EventRegistration.created_at.desc()).offset(max(offset, 0)).limit(limit)
    ).all()
    total = db.scalar(
        select(func.count()).select_from(EventRegistration).where(*filters)
    ) or 0
    return {
        "data": [
            {
                "reference_id": item.reference_id,
                "full_name": item.full_name,
                "email": item.email,
                "status": item.status,
                "created_at": item.created_at,
                **({"phone": item.phone} if is_registration_manager else {}),
            }
            for item in registrations
        ],
        "pagination": {"offset": max(offset, 0), "limit": limit, "total": total},
    }


@app.put("/api/v1/admin/events/{slug}/registrations/{reference_id}", tags=["administration", "events"])
def update_event_registration(
    slug: str,
    reference_id: str,
    payload: EventRegistrationStatusUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    require_any_permission(db, user, "registrations:manage", "registrations:assigned_manage")
    is_registration_manager = has_permission(db, user, "registrations:manage")
    event = db.scalar(select(Event).where(Event.slug == slug, Event.deleted_at.is_(None)))
    registration = db.scalar(select(EventRegistration).where(EventRegistration.reference_id == reference_id))
    if not event or not registration or registration.event_id != event.id:
        raise HTTPException(status_code=404, detail="Registration not found")
    if not is_registration_manager:
        require_event_assignment(db, user, event.id)
        if registration.status != "registered" and payload.status == "cancelled":
            raise HTTPException(status_code=404, detail="Registration not found")
    if payload.status == "registered" and registration.status != "registered" and event.capacity is not None:
        count = db.scalar(
            select(func.count()).select_from(EventRegistration).where(
                EventRegistration.event_id == event.id,
                EventRegistration.status == "registered",
            )
        ) or 0
        if count >= event.capacity:
            raise HTTPException(status_code=409, detail="Event registration is full")
    previous_status = registration.status
    registration.status = payload.status
    _record_activity(
        db,
        user.id,
        "update_registration",
        "event_registration",
        reference_id,
        {"event_slug": event.slug, "from_status": previous_status, "to_status": registration.status},
    )
    db.commit()
    return {"data": {"reference_id": reference_id, "status": registration.status}}


@app.get("/", include_in_schema=False)
def homepage():
    return FileResponse(PROJECT_ROOT / "index.html")


@app.get("/admin", include_in_schema=False)
@app.get("/admin/", include_in_schema=False)
def admin_portal():
    response = FileResponse(PROJECT_ROOT / "admin" / "index.html")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; connect-src 'self'; img-src 'self' data: https: blob:; "
        "font-src 'self' data: https:; style-src 'self' 'unsafe-inline' https:; "
        "script-src 'self'; media-src 'self' blob: https:"
    )
    return response


def frontend_page():
    from fastapi.responses import FileResponse

    frontend_build = PROJECT_ROOT / "frontend" / "dist" / "index.html"
    return FileResponse(frontend_build if frontend_build.is_file() else PROJECT_ROOT / "index.html")


@app.get("/admin/admin-analytics.js", include_in_schema=False)
def admin_analytics_bundle():
    bundle = PROJECT_ROOT / "frontend" / "dist" / "admin" / "admin-analytics.js"
    if not bundle.is_file():
        raise HTTPException(status_code=404, detail="The frontend build has not generated the analytics bundle")
    return FileResponse(bundle, media_type="text/javascript")


@app.get("/admin/admin-analytics.css", include_in_schema=False)
def admin_analytics_stylesheet():
    stylesheet = PROJECT_ROOT / "frontend" / "dist" / "admin" / "admin-analytics.css"
    if not stylesheet.is_file():
        raise HTTPException(status_code=404, detail="The frontend build has not generated the analytics stylesheet")
    return FileResponse(stylesheet, media_type="text/css")


for frontend_route in (
    "/about", "/committee", "/events", "/events/{slug}", "/gallery",
    "/news", "/news/{slug}", "/contact", "/join", "/technology",
):
    app.add_api_route(frontend_route, frontend_page, methods=["GET"], include_in_schema=False)


app.mount("/assets", StaticFiles(directory=PROJECT_ROOT / "assets"), name="assets")
frontend_assets = PROJECT_ROOT / "frontend" / "dist" / "build-assets"
if frontend_assets.is_dir():
    app.mount("/build-assets", StaticFiles(directory=frontend_assets), name="frontend-build-assets")
app.mount("/css", StaticFiles(directory=PROJECT_ROOT / "css"), name="css")
app.mount("/js", StaticFiles(directory=PROJECT_ROOT / "js"), name="js")
app.mount("/admin", StaticFiles(directory=PROJECT_ROOT / "admin", html=True), name="admin-static")

from .feature_api import FileUploadLimitMiddleware, feature_router
from .file_storage import MAX_UPLOAD_BYTES

app.add_middleware(FileUploadLimitMiddleware, max_request_bytes=MAX_UPLOAD_BYTES + 64 * 1024)
app.include_router(feature_router)
