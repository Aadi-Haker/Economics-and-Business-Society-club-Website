import base64
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from starlette.websockets import WebSocketDisconnect

from backend.app import feature_api, main as main_module
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import (
    ApiTokenSession,
    Booking,
    BookingSlot,
    Role,
    RolePermission,
    Permission,
    ShortUrlClick,
    User,
)
from backend.app.rbac_catalog import PERMISSION_DESCRIPTIONS, ROLE_LABELS, ROLE_PERMISSION_NAMES


class MemoryStorage:
    def __init__(self):
        self.objects = {}

    def put(self, key, data, content_type):
        self.objects[key] = (data, content_type)

    def get(self, key):
        return self.objects[key][0]

    def delete(self, key):
        self.objects.pop(key, None)


@pytest.fixture
def feature_client(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'feature-api.db'}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    Base.metadata.create_all(bind=engine)
    feature_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        db = feature_session()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setattr(feature_api, "SessionLocal", feature_session)
    monkeypatch.setattr(feature_api, "object_storage", MemoryStorage())
    monkeypatch.setattr(main_module, "_allow_request", lambda *args, **kwargs: None)

    db = feature_session()
    roles = {name: Role(name=name, label=label, is_system=True) for name, label in ROLE_LABELS.items()}
    permissions = {name: Permission(name=name, description=description) for name, description in PERMISSION_DESCRIPTIONS.items()}
    db.add_all([*roles.values(), *permissions.values()])
    db.flush()
    db.add_all([
        RolePermission(role_id=roles[role_name].id, permission_id=permissions[permission_name].id)
        for role_name, permission_names in ROLE_PERMISSION_NAMES.items()
        for permission_name in permission_names
    ])
    db.commit()
    db.close()

    client = TestClient(app)
    yield client, feature_session
    client.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def create_verified_user(session_factory, email, role_name="member"):
    db = session_factory()
    role = db.scalar(select(Role).where(Role.name == role_name))
    user = User(
        display_name=email.split("@")[0],
        email=email,
        password_hash=PasswordHasher().hash("StrongTestPassword!42"),
        role=role_name,
        role_id=role.id,
        is_active=True,
        email_verified_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    access_token, _, session = feature_api._issue_api_tokens(db, user)
    db.commit()
    user_id = user.id
    session_id = session.id
    db.close()
    return user_id, access_token, session_id


def auth_headers(access_token):
    return {"Authorization": f"Bearer {access_token}"}


def test_registration_verification_login_refresh_and_logout(feature_client, monkeypatch):
    client, session_factory = feature_client
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://testserver")
    sent_emails = []
    monkeypatch.setattr(feature_api, "send_email", lambda *args: sent_emails.append(args) or True)

    registered = client.post("/api/v1/identity/register", json={
        "name": "Test Member",
        "email": "Test.Member@example.org",
        "password": "LongStrongPassword!42",
    })
    assert registered.status_code == 201
    assert len(sent_emails) == 1
    link = re.search(r'href="([^"]+)"', sent_emails[0][2]).group(1)
    token = parse_qs(urlsplit(link).query)["token"][0]
    unverified_login = client.post("/api/v1/identity/login", json={
        "email": "test.member@example.org",
        "password": "LongStrongPassword!42",
    })
    assert unverified_login.status_code == 403

    preview = client.get(f"/api/v1/identity/verify-email?token={token}")
    assert preview.status_code == 200
    assert "Confirm email address" in preview.text
    verified = client.post("/api/v1/identity/verify-email/confirm", data={"token": token})
    assert verified.status_code == 200 and "Email verified" in verified.text
    assert client.post("/api/v1/identity/verify-email", json={"token": token}).status_code == 400

    logged_in = client.post("/api/v1/identity/login", json={
        "email": "test.member@example.org",
        "password": "LongStrongPassword!42",
    })
    assert logged_in.status_code == 200
    access_token = logged_in.json()["data"]["access_token"]
    cookie_header = logged_in.headers["set-cookie"].lower()
    assert "httponly" in cookie_header and "samesite=strict" in cookie_header
    assert client.get("/api/v1/identity/me", headers=auth_headers(access_token)).status_code == 200

    original_refresh = client.cookies.get(feature_api.REFRESH_COOKIE)
    assert client.post("/api/v1/identity/refresh").status_code == 403
    assert client.post("/api/v1/identity/refresh", headers={"Origin": "https://attacker.example"}).status_code == 403
    refreshed = client.post("/api/v1/identity/refresh", headers={"Origin": "http://testserver"})
    assert refreshed.status_code == 200
    new_access_token = refreshed.json()["data"]["access_token"]
    assert new_access_token != access_token
    replay_client = TestClient(app)
    replay_client.cookies.set(feature_api.REFRESH_COOKIE, original_refresh, path="/api/v1/identity")
    assert replay_client.post("/api/v1/identity/refresh", headers={"Origin": "http://testserver"}).status_code == 401
    replay_client.close()
    assert client.post("/api/v1/identity/logout", headers={"Origin": "http://testserver"}).status_code == 204
    assert client.get("/api/v1/identity/me", headers=auth_headers(new_access_token)).status_code == 401

    db = session_factory()
    stored = db.scalar(select(User).where(User.email == "test.member@example.org"))
    assert stored.email_verified_at is not None
    assert db.scalar(select(func.count()).select_from(ApiTokenSession).where(ApiTokenSession.user_id == stored.id)) == 1
    db.close()


def test_identity_refresh_accepts_configured_frontend_origin(feature_client, monkeypatch):
    client, _ = feature_client
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.example.net")
    monkeypatch.setattr(main_module, "CORS_ORIGINS", ["https://frontend.example.net"])

    accepted = client.post(
        "/api/v1/identity/refresh",
        headers={"Origin": "https://frontend.example.net"},
    )
    denied = client.post(
        "/api/v1/identity/refresh",
        headers={"Origin": "https://untrusted.example.net"},
    )

    assert accepted.status_code == 401
    assert denied.status_code == 403


def test_short_url_redirect_and_owner_analytics(feature_client):
    client, session_factory = feature_client
    _, access_token, _ = create_verified_user(session_factory, "short-owner@example.org")
    created = client.post("/api/v1/short-urls", headers=auth_headers(access_token), json={
        "target_url": "https://example.org/a/path?private=value",
        "alias": "events-2026",
    })
    assert created.status_code == 201
    redirect = client.get("/s/events-2026", headers={"Referer": "https://user:secret@source.example/path?secret=1"}, follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == "https://example.org/a/path?private=value"
    analytics = client.get("/api/v1/short-urls/events-2026/analytics", headers=auth_headers(access_token))
    assert analytics.status_code == 200
    assert analytics.json()["data"]["total_clicks"] == 1
    assert analytics.json()["data"]["clicks"][0]["referrer"] == "https://source.example/path"
    db = session_factory()
    assert db.scalar(select(func.count()).select_from(ShortUrlClick)) == 1
    db.close()


def test_short_url_rejects_insecure_and_internal_destinations(feature_client):
    client, session_factory = feature_client
    _, access_token, _ = create_verified_user(session_factory, "short-url-owner@example.org")
    headers = auth_headers(access_token)
    for target_url in (
        "http://example.org/path",
        "https://127.0.0.1/admin",
        "https://service.internal/admin",
    ):
        response = client.post(
            "/api/v1/short-urls",
            headers=headers,
            json={"target_url": target_url},
        )
        assert response.status_code == 422


def test_chat_socket_ticket_auth_and_room_membership(feature_client):
    client, session_factory = feature_client
    first_id, first_token, _ = create_verified_user(session_factory, "chat-first@example.org")
    second_id, second_token, _ = create_verified_user(session_factory, "chat-second@example.org")
    _, outsider_token, _ = create_verified_user(session_factory, "chat-outsider@example.org")
    conversation = client.post(
        "/api/v1/chat/conversations",
        headers=auth_headers(first_token),
        json={"participant_ids": [second_id]},
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["data"]["id"]

    ticket_response = client.post("/api/v1/chat/socket-ticket", headers=auth_headers(first_token))
    ticket = ticket_response.json()["data"]["ticket"]
    with client.websocket_connect(f"/api/v1/chat/ws?ticket={ticket}") as websocket:
        assert websocket.receive_json()["type"] == "ready"
        websocket.send_json({"type": "join", "conversation_id": conversation_id})
        assert websocket.receive_json()["type"] == "presence"
        websocket.send_json({"type": "message", "conversation_id": conversation_id, "body": "Room-authenticated message"})
        sent = websocket.receive_json()
        assert sent["type"] == "message" and sent["sender_id"] == first_id

    outsider_ticket = client.post("/api/v1/chat/socket-ticket", headers=auth_headers(outsider_token)).json()["data"]["ticket"]
    with client.websocket_connect(f"/api/v1/chat/ws?ticket={outsider_ticket}") as websocket:
        assert websocket.receive_json()["type"] == "ready"
        websocket.send_json({"type": "join", "conversation_id": conversation_id})
        assert websocket.receive_json()["type"] == "error"

    history = client.get(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=auth_headers(second_token),
    )
    assert history.status_code == 200
    assert history.json()["data"][0]["body"] == "Room-authenticated message"
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/chat/ws?ticket=invalid-ticket"):
            pass


def test_file_signature_validation_and_owner_access(feature_client, monkeypatch):
    client, session_factory = feature_client
    _, owner_token, _ = create_verified_user(session_factory, "file-owner@example.org")
    _, other_token, _ = create_verified_user(session_factory, "file-other@example.org")
    _, gallery_manager_token, _ = create_verified_user(
        session_factory, "file-gallery-manager@example.org", role_name="editor"
    )
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jq+kAAAAASUVORK5CYII=")

    rejected = client.post(
        "/api/v1/files",
        headers=auth_headers(owner_token),
        files={"file": ("not-a-png.png", b"plain text", "image/png")},
    )
    assert rejected.status_code == 415
    upload_limit = feature_api.MAX_UPLOAD_BYTES
    monkeypatch.setattr(feature_api, "MAX_UPLOAD_BYTES", len(png) - 1)
    oversized = client.post(
        "/api/v1/files",
        headers=auth_headers(owner_token),
        files={"file": ("oversized.png", png, "image/png")},
    )
    assert oversized.status_code == 413
    monkeypatch.setattr(feature_api, "MAX_UPLOAD_BYTES", upload_limit)
    uploaded = client.post(
        "/api/v1/files",
        headers=auth_headers(owner_token),
        files={"file": ("tiny.png", png, "image/png")},
    )
    assert uploaded.status_code == 201
    file_id = uploaded.json()["data"]["id"]
    preview = client.get(f"/api/v1/files/{file_id}", headers=auth_headers(owner_token))
    assert preview.status_code == 200 and preview.content == png
    assert client.get(f"/api/v1/files/{file_id}", headers=auth_headers(other_token)).status_code == 404
    assert client.get(
        f"/api/v1/files/{file_id}", headers=auth_headers(gallery_manager_token)
    ).status_code == 404
    assert client.delete(
        f"/api/v1/files/{file_id}", headers=auth_headers(gallery_manager_token)
    ).status_code == 404
    assert client.delete(f"/api/v1/files/{file_id}", headers=auth_headers(owner_token)).status_code == 204


def test_file_upload_is_rate_limited(feature_client, monkeypatch):
    client, session_factory = feature_client
    _, owner_token, _ = create_verified_user(session_factory, "file-rate-limit@example.org")
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jq+kAAAAASUVORK5CYII=")
    calls = []
    monkeypatch.setattr(
        main_module,
        "_allow_request",
        lambda request, bucket, limit, window_seconds: calls.append((bucket, limit, window_seconds)),
    )
    response = client.post(
        "/api/v1/files",
        headers=auth_headers(owner_token),
        files={"file": ("tiny.png", png, "image/png")},
    )
    assert response.status_code == 201
    assert calls == [(main_module.file_upload_windows, 10, 3600)]


def test_file_upload_request_size_limit_short_circuits_multipart_parsing():
    test_app = FastAPI()
    test_app.add_middleware(feature_api.FileUploadLimitMiddleware, max_request_bytes=8)
    handler_called = False

    @test_app.post("/api/v1/files")
    async def accept_upload(request: Request):
        nonlocal handler_called
        handler_called = True
        return {"bytes": len(await request.body())}

    with TestClient(test_app) as client:
        rejected = client.post("/api/v1/files", content=b"123456789")
        accepted = client.post("/api/v1/files", content=b"12345678")
    assert rejected.status_code == 413
    assert accepted.status_code == 200
    assert handler_called


def test_production_responses_include_hsts(feature_client, monkeypatch):
    monkeypatch.setattr(main_module, "ENVIRONMENT", "production")
    client = TestClient(app, base_url="https://testserver")
    response = client.get("/")
    stylesheet = client.get("/css/tailwind.generated.css")
    client.close()
    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "cdn.tailwindcss.com" not in response.headers["content-security-policy"]
    assert stylesheet.status_code == 200
    assert b".hidden" in stylesheet.content


def test_legacy_homepage_has_no_inline_event_handlers():
    project_root = Path(__file__).resolve().parents[2]
    homepage = (project_root / "index.html").read_text(encoding="utf-8")
    app_script = (project_root / "js" / "app.js").read_text(encoding="utf-8")
    assert re.search(r"\bon(?:click|input|change|submit)\s*=", homepage, re.IGNORECASE) is None
    assert "css/tailwind.generated.css" in homepage
    assert "https://cdn.tailwindcss.com" not in homepage
    assert re.search(r"\bonclick\s*=", app_script, re.IGNORECASE) is None


def test_concurrent_bookings_cannot_exceed_slot_capacity(feature_client):
    client, session_factory = feature_client
    _, first_token, _ = create_verified_user(session_factory, "booking-first@example.org")
    _, second_token, _ = create_verified_user(session_factory, "booking-second@example.org")
    now = datetime.now(timezone.utc)
    db = session_factory()
    creator = db.scalar(select(User).where(User.email == "booking-first@example.org"))
    slot = BookingSlot(
        resource_key="court-1",
        starts_at=now + timedelta(hours=2),
        ends_at=now + timedelta(hours=3),
        capacity=1,
        reserved_count=0,
        is_open=True,
        created_by=creator.id,
    )
    db.add(slot)
    db.commit()
    slot_id = slot.id
    db.close()

    def reserve(token):
        return client.post("/api/v1/bookings", headers=auth_headers(token), json={"slot_id": slot_id})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(reserve, [first_token, second_token]))
    assert sorted(response.status_code for response in responses) == [201, 409]

    db = session_factory()
    slot = db.get(BookingSlot, slot_id)
    assert slot.reserved_count == 1
    assert db.scalar(select(func.count()).select_from(Booking).where(Booking.slot_id == slot_id, Booking.status == "confirmed")) == 1
    db.close()


def test_member_cannot_race_into_overlapping_resource_slots(feature_client):
    client, session_factory = feature_client
    member_id, access_token, _ = create_verified_user(session_factory, "booking-overlap@example.org")
    now = datetime.now(timezone.utc)
    db = session_factory()
    slots = [
        BookingSlot(
            resource_key="room-2",
            starts_at=now + timedelta(hours=4 + offset),
            ends_at=now + timedelta(hours=6 + offset),
            capacity=2,
            reserved_count=0,
            is_open=True,
            created_by=member_id,
        )
        for offset in (0, 1)
    ]
    db.add_all(slots)
    db.commit()
    slot_ids = [slot.id for slot in slots]
    db.close()

    def reserve(slot_id):
        return client.post("/api/v1/bookings", headers=auth_headers(access_token), json={"slot_id": slot_id})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(reserve, slot_ids))
    assert sorted(response.status_code for response in responses) == [201, 409]

    db = session_factory()
    assert db.scalar(select(func.count()).select_from(Booking).where(Booking.user_id == member_id, Booking.status == "confirmed")) == 1
    assert sum(db.get(BookingSlot, slot_id).reserved_count for slot_id in slot_ids) == 1
    db.close()


def test_feature_routes_are_in_openapi():
    paths = app.openapi()["paths"]
    assert {
        "/api/v1/identity/register",
        "/api/v1/short-urls",
        "/api/v1/chat/socket-ticket",
        "/api/v1/files",
        "/api/v1/bookings",
    }.issubset(paths)