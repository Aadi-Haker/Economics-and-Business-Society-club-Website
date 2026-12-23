import csv
import json
import os
import sqlite3
import subprocess
import sys
from io import BytesIO
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from PIL import Image
import pytest
import yaml

os.environ.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-characters")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))

from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import main as main_module
from backend.app import email_service as email_service_module
from backend.app import email_validation as email_validation_module
from backend.app.database import Base, get_db
from backend.app.main import app, login_windows, password_reset_completion_windows, password_reset_windows, request_windows
from backend.app.models import ActivityLog, AdminSession, Announcement, ApplicationStatusHistory, ContactMessage, ContactReply, Event, EventAssignment, EventRegistration, EventTask, GalleryItem, Member, MemberYear, MembershipApplication, Notification, PasswordResetToken, Permission, Role, RolePermission, SiteContent, SupportTicket, SupportTicketMessage, SystemSetting, User
from backend.app.rbac_catalog import PERMISSION_DESCRIPTIONS, ROLE_LABELS, ROLE_PERMISSION_NAMES


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


def post_contact(json):
    payload = {"website": "", **json}
    payload.setdefault("submit_token", main_module._make_contact_challenge(int(main_module.time.time()) - 4))
    original_validator = main_module.validate_contact_email
    main_module.validate_contact_email = lambda value: value.strip().lower()
    try:
        return client.post("/api/v1/contact", json=payload)
    finally:
        main_module.validate_contact_email = original_validator


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def setup_function():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()
    roles = {name: Role(name=name, label=label, is_system=True) for name, label in ROLE_LABELS.items()}
    permissions = {
        name: Permission(name=name, description=description)
        for name, description in PERMISSION_DESCRIPTIONS.items()
    }
    db.add_all([*roles.values(), *permissions.values(), MemberYear(bs_year=2082, is_active=True)])
    db.flush()
    db.add_all([
        RolePermission(role_id=roles[role_name].id, permission_id=permissions[permission_name].id)
        for role_name, permission_names in ROLE_PERMISSION_NAMES.items()
        for permission_name in permission_names
    ])
    db.commit()
    db.close()
    request_windows.clear()
    main_module.member_registration_windows.clear()
    main_module.email_registration_windows.clear()
    main_module.support_ticket_email_windows.clear()
    getattr(main_module, "application_status_windows", {}).clear()
    login_windows.clear()
    password_reset_windows.clear()
    password_reset_completion_windows.clear()
    main_module.mfa_windows.clear()
    client.cookies.clear()


def sign_in(email="admin@example.edu", role="administrator"):
    db = TestSession()
    role_record = db.query(Role).filter_by(name=role).one()
    login_id = email.split("@", 1)[0][:40]
    db.add(User(
        email=email,
        login_id=login_id,
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role=role,
        role_id=role_record.id,
    ))
    db.commit()
    db.close()
    response = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": login_id, "password": "test-password-at-least-12"},
    ))
    assert response.status_code == 200
    return response.json()["data"]["csrf_token"]


def complete_login(response, login_client=client):
    assert response.status_code == 200
    data = response.json()["data"]
    if data.get("mfa_required"):
        now = main_module.time.time()
        if data.get("setup_required"):
            secret = data["secret"]
            at = now
        else:
            db = TestSession()
            challenge_record = db.query(main_module.MfaLoginChallenge).filter_by(
                token_hash=main_module._digest(data["challenge_token"])
            ).one()
            credential = db.query(main_module.AdminMfaCredential).filter_by(user_id=challenge_record.user_id).one()
            secret = main_module.decrypt_secret(credential.secret_ciphertext, main_module.MFA_ENCRYPTION_KEY)
            at = max(now, (credential.last_counter + 1) * 30 if credential.last_counter is not None else now)
            db.close()
        original_time = main_module.time.time
        main_module.time.time = lambda: at
        try:
            code = main_module.make_totp_code(secret, at=at)
            response = login_client.post(
                "/api/v1/auth/mfa/verify",
                json={"challenge_token": data["challenge_token"], "code": code},
            )
        finally:
            main_module.time.time = original_time
        assert response.status_code == 200
    return response


def log_in_existing(email):
    db = TestSession()
    user = db.query(User).filter_by(email=email).one()
    login_id = user.login_id
    db.close()
    response = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": login_id, "password": "test-password-at-least-12"},
    ))
    assert response.status_code == 200
    return response.json()["data"]["csrf_token"]


def test_staff_login_requires_totp_and_consumes_recovery_codes_once():
    db = TestSession()
    role = db.query(Role).filter_by(name="administrator").one()
    user = User(
        email="mfa-admin@example.edu",
        login_id="mfa-admin",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=role.id,
    )
    db.add(user)
    db.commit()
    db.close()

    password_response = client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-admin", "password": "test-password-at-least-12"},
    )
    challenge = password_response.json()["data"]
    assert password_response.status_code == 200
    assert challenge["mfa_required"] is True
    assert challenge["setup_required"] is True
    assert "ccrc_session" not in password_response.cookies
    assert challenge["qr_code_data_uri"].startswith("data:image/png;base64,")

    setup_code = main_module.make_totp_code(challenge["secret"])
    setup_response = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge["challenge_token"], "code": setup_code},
    )
    assert setup_response.status_code == 200
    recovery_codes = setup_response.json()["data"]["recovery_codes"]
    assert len(recovery_codes) == 10
    assert setup_response.json()["data"]["user"]["login_id"] == "mfa-admin"

    client.cookies.clear()
    existing_challenge = client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-admin", "password": "test-password-at-least-12"},
    ).json()["data"]
    assert existing_challenge["setup_required"] is False
    assert "secret" not in existing_challenge
    replay = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": existing_challenge["challenge_token"], "code": setup_code},
    )
    assert replay.status_code == 401

    recovery_login = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": existing_challenge["challenge_token"], "code": recovery_codes[0]},
    )
    assert recovery_login.status_code == 200

    client.cookies.clear()
    next_challenge = client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-admin", "password": "test-password-at-least-12"},
    ).json()["data"]
    reused_recovery = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": next_challenge["challenge_token"], "code": recovery_codes[0]},
    )
    assert reused_recovery.status_code == 401


def test_legacy_staff_sessions_require_mfa_but_member_sessions_remain_valid():
    db = TestSession()
    staff_role = db.query(Role).filter_by(name="administrator").one()
    member_role = db.query(Role).filter_by(name="member").one()
    staff = User(
        email="legacy-staff@example.edu",
        login_id="legacy-staff",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=staff_role.id,
    )
    member = User(
        email="mfa-exempt-member@example.edu",
        login_id="mfa-exempt-member",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="member",
        role_id=member_role.id,
    )
    db.add_all([staff, member])
    db.flush()
    legacy_token = "pre-mfa-staff-session-token"
    db.add(AdminSession(
        token_hash=main_module._digest(legacy_token),
        csrf_hash=main_module._digest("legacy-staff-csrf-token"),
        user_id=staff.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    ))
    db.commit()
    staff_id = staff.id
    db.close()

    client.cookies.set(main_module.SESSION_COOKIE, legacy_token)
    assert client.get("/api/v1/auth/me").status_code == 401
    db = TestSession()
    assert db.query(AdminSession).filter_by(user_id=staff_id).count() == 0
    db.close()

    client.cookies.clear()
    member_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-exempt-member", "password": "test-password-at-least-12"},
    ))
    assert member_login.status_code == 200
    assert member_login.json()["data"]["user"]["role"] == "member"
    assert client.get("/api/v1/auth/me").status_code == 200


def test_mfa_challenge_is_removed_after_five_invalid_codes():
    db = TestSession()
    role = db.query(Role).filter_by(name="administrator").one()
    db.add(User(
        email="locked-mfa-admin@example.edu",
        login_id="locked-mfa-admin",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=role.id,
    ))
    db.commit()
    db.close()

    challenge = client.post(
        "/api/v1/auth/login",
        json={"login_id": "locked-mfa-admin", "password": "test-password-at-least-12"},
    ).json()["data"]
    for _ in range(5):
        failed = client.post(
            "/api/v1/auth/mfa/verify",
            json={"challenge_token": challenge["challenge_token"], "code": "abcdef"},
        )
        assert failed.status_code == 401
    expired = client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": challenge["challenge_token"], "code": "abcdef"},
    )
    assert expired.status_code == 401
    assert "ccrc_session" not in expired.cookies


def test_super_administrator_can_reset_another_staff_factor_and_revoke_sessions():
    csrf_token = sign_in("mfa-owner@example.edu", role="super_administrator")
    db = TestSession()
    role = db.query(Role).filter_by(name="administrator").one()
    target = User(
        email="mfa-target@example.edu",
        login_id="mfa-target",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=role.id,
    )
    db.add(target)
    db.commit()
    target_id = target.id
    owner_id = db.query(User).filter_by(login_id="mfa-owner").one().id
    db.close()

    target_client = TestClient(app)
    target_login = complete_login(target_client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-target", "password": "test-password-at-least-12"},
    ), target_client)
    assert target_login.status_code == 200
    assert target_client.get("/api/v1/auth/me").status_code == 200

    self_reset = client.post(
        f"/api/v1/admin/users/{owner_id}/mfa/reset",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert self_reset.status_code == 409

    reset = client.post(
        f"/api/v1/admin/users/{target_id}/mfa/reset",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert reset.status_code == 200
    assert reset.json()["data"]["sessions_revoked"] == 1
    assert target_client.get("/api/v1/auth/me").status_code == 401

    db = TestSession()
    assert db.query(main_module.AdminMfaCredential).filter_by(user_id=target_id).count() == 0
    assert db.query(main_module.MfaRecoveryCode).filter_by(user_id=target_id).count() == 0
    assert db.query(ActivityLog).filter_by(action="reset_user_mfa").count() == 1
    db.close()
    target_client.cookies.clear()
    reenrollment = client.post(
        "/api/v1/auth/login",
        json={"login_id": "mfa-target", "password": "test-password-at-least-12"},
    ).json()["data"]
    assert reenrollment["mfa_required"] is True
    assert reenrollment["setup_required"] is True


def test_membership_application_and_event_registration_do_not_require_email_codes(monkeypatch):
    monkeypatch.setattr(main_module, "notify_new_application", lambda *args: [])
    application_email = "applicant-without-otp@example.edu"
    application = client.post(
        "/api/v1/applications",
        json={"full_name": "Applicant Without OTP", "email": application_email, "privacy_agreement": True},
    )
    assert application.status_code == 201
    stored_application = client.get(
        f"/api/v1/applications/{application.json()['data']['application_id']}/status"
    )
    assert stored_application.status_code == 200
    assert stored_application.json()["data"]["status"] == "pending"

    db = TestSession()
    db.add(Event(
        slug="email-verification-event",
        title="Email Verification Event",
        description="",
        starts_at=datetime(2099, 1, 1, tzinfo=timezone.utc),
        location="Campus",
        registration_open=True,
        status="published",
        approval_status="approved",
    ))
    db.commit()
    db.close()

    event_email = "attendee@example.edu"
    event_registration = client.post(
        "/api/v1/events/email-verification-event/register",
        json={"full_name": "Event Attendee", "email": event_email, "class": "12", "section": "A", "stream": "Science"},
    )
    assert event_registration.status_code == 201
    assert event_registration.json()["data"]["status"] == "registered"


def test_super_administrator_provisions_permanent_password_without_forced_replacement():
    csrf_token = sign_in(role="super_administrator")
    response = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "New Admin",
            "login_id": "newadmin2026",
            "role": "administrator",
            "permanent_password": "Permanent-Password-123",
        },
    )

    assert response.status_code == 201
    result = response.json()["data"]
    assert result == {
        "id": 2,
        "name": "New Admin",
        "email": None,
        "login_id": "newadmin2026",
        "role": "administrator",
        "is_active": True,
        "must_change_password": False,
    }

    db = TestSession()
    account = db.query(User).filter_by(login_id="newadmin2026").one()
    assert account.must_change_password is False
    assert account.role_id == db.query(Role).filter_by(name="administrator").one().id
    assert "Permanent-Password-123" not in account.password_hash
    assert PasswordHasher().verify(account.password_hash, "Permanent-Password-123")
    assert db.query(PasswordResetToken).filter_by(user_id=account.id).count() == 0
    assert db.query(main_module.ActivityLog).filter_by(action="create_account").one().entity_reference == str(account.id)
    db.close()

    permanent_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "newadmin2026", "password": "Permanent-Password-123"},
    ))
    assert permanent_login.status_code == 200
    assert permanent_login.json()["data"]["user"]["must_change_password"] is False
    assert client.get("/api/v1/admin/dashboard").status_code == 200

    csrf_token = sign_in(email="second-super-admin@example.edu", role="super_administrator")
    invalid_password = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={"name": "Weak Password", "login_id": "weakpassword", "role": "administrator", "permanent_password": "weakpassword123!"},
    )
    assert invalid_password.status_code == 422


def test_super_administrator_can_provision_alphanumeric_account_ids_with_optional_unverified_email():
    csrf_token = sign_in(email="id-admin@example.edu", role="super_administrator")
    created = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "Aadi Office",
            "login_id": "aadioffice",
            "email": "aadi@outlook.com",
            "role": "administrator",
            "permanent_password": "Permanent-Password-123",
        },
    )

    assert created.status_code == 201
    assert created.json()["data"]["login_id"] == "aadioffice"
    db = TestSession()
    assert db.query(User).filter_by(login_id="aadioffice").one().email_verified_at is None
    db.close()
    accounts = client.get("/api/v1/admin/users")
    assert accounts.status_code == 200
    assert any(account["login_id"] == "aadioffice" for account in accounts.json()["data"])

    login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "aadioffice", "password": "Permanent-Password-123"},
    ))
    assert login.status_code == 200
    assert login.json()["data"]["user"]["email"] == "aadi@outlook.com"


def test_super_administrator_creates_all_supported_roles_with_unique_user_ids_and_audit_records():
    csrf_token = sign_in(email="role-manager@example.edu", role="super_administrator")
    account_password = "Permanent-Account-2026!"
    created_accounts = []
    for role, name, login_id in [
        ("administrator", "Admin User", "admin2026"),
        ("bod_member", "BOD User", "bod2026"),
        ("member", "Society Member", "member2026"),
    ]:
        response = client.post(
            "/api/v1/admin/users",
            headers={"X-CSRF-Token": csrf_token},
            json={"name": name, "login_id": login_id.upper(), "role": role, "permanent_password": account_password},
        )
        assert response.status_code == 201
        assert response.json()["data"]["login_id"] == login_id
        created_accounts.append(response.json()["data"])

    duplicate = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={"name": "Duplicate", "login_id": "ADMIN2026", "role": "member", "permanent_password": account_password},
    )
    email_as_id = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={"name": "Email ID", "login_id": "not-an-id@example.edu", "role": "member", "permanent_password": account_password},
    )
    assert duplicate.status_code == 409
    assert email_as_id.status_code == 422

    login_client = TestClient(app)
    for account in created_accounts:
        logged_in = complete_login(login_client.post(
            "/api/v1/auth/login",
            json={"login_id": account["login_id"].upper(), "password": account_password},
        ), login_client)
        assert logged_in.status_code == 200
        assert logged_in.json()["data"]["user"]["role"] == account["role"]
        login_client.cookies.clear()

    db = TestSession()
    member = db.query(User).filter_by(login_id="member2026").one()
    assert member.display_name == "Society Member"
    assert db.query(main_module.MemberProfile).filter_by(user_id=member.id).one().display_name == "Society Member"
    account_audits = db.query(ActivityLog).filter_by(action="create_account").all()
    assert len(account_audits) == 3
    assert all(row.user_id == 1 for row in account_audits)
    assert {row.metadata_json["target_user_id"] for row in account_audits} == {item["id"] for item in created_accounts}
    assert all("permanent_password" not in row.metadata_json for row in account_audits)
    assert all(row.created_at is not None for row in account_audits)
    db.close()


def test_super_administrator_password_change_audits_target_and_revokes_sessions():
    csrf_token = sign_in(email="password-manager@example.edu", role="super_administrator")
    created = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "Managed Admin",
            "login_id": "managedadmin",
            "role": "administrator",
            "permanent_password": "Original-Password-2026!",
        },
    )
    assert created.status_code == 201
    target_id = created.json()["data"]["id"]
    target_client = TestClient(app)
    target_login = complete_login(target_client.post(
        "/api/v1/auth/login",
        json={"login_id": "managedadmin", "password": "Original-Password-2026!"},
    ), target_client)
    assert target_login.status_code == 200
    assert target_client.get("/api/v1/auth/me").status_code == 200

    changed = client.put(
        f"/api/v1/admin/users/{target_id}/password",
        headers={"X-CSRF-Token": csrf_token},
        json={"new_password": "Updated-Password-2026!", "revoke_sessions": True},
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["sessions_revoked"] is True
    assert changed.json()["data"]["revoked_session_count"] == 1
    assert target_client.get("/api/v1/auth/me").status_code == 401
    target_login = complete_login(target_client.post(
        "/api/v1/auth/login",
        json={"login_id": "managedadmin", "password": "Updated-Password-2026!"},
    ), target_client)
    assert target_login.status_code == 200

    db = TestSession()
    audit = db.query(ActivityLog).filter_by(action="change_password", user_id=1).one()
    assert audit.metadata_json["target_user_id"] == target_id
    assert audit.metadata_json["login_id"] == "managedadmin"
    assert audit.created_at is not None
    db.close()


def test_only_super_administrator_can_create_accounts_or_send_password_links(monkeypatch):
    csrf_token = sign_in(email="limited-admin@example.edu", role="administrator")
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    target = User(
        email="password-target@example.edu",
        password_hash=PasswordHasher().hash("target-password-at-least-12"),
        role="administrator",
        role_id=admin_role.id,
    )
    db.add(target)
    db.commit()
    target_id = target.id
    db.close()
    monkeypatch.setattr(main_module, "require_permission", lambda db, user, permission: None)

    created = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "Unauthorized Staff",
            "login_id": "unauthorizedstaff",
            "role": "administrator",
            "permanent_password": "Permanent-Password-123",
        },
    )
    password_change = client.put(
        f"/api/v1/admin/users/{target_id}/password",
        headers={"X-CSRF-Token": csrf_token},
        json={"new_password": "New-Target-Password-2026!", "revoke_sessions": True},
    )
    password_link = client.post(
        f"/api/v1/admin/users/{target_id}/send-password-link",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert created.status_code == 403
    assert "Only a Super Administrator" in created.json()["detail"]
    assert password_change.status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403
    assert password_link.status_code == 403
    assert "Only a Super Administrator" in password_link.json()["detail"]


def test_public_member_registration_is_disabled():
    email = "self-registered@example.edu"
    direct = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "member-password-123",
            "display_name": "Club Member",
            "role": "super_administrator",
        },
    )
    assert direct.status_code == 403
    db = TestSession()
    assert db.query(User).filter_by(email=email).one_or_none() is None
    db.close()
    assert client.post("/api/v1/auth/register", json={"email": email}).status_code == 422

def test_email_code_endpoints_are_removed():
    assert client.post("/api/v1/auth/email-otp/request", json={"email": "person@example.edu"}).status_code == 404
    assert client.post("/api/v1/auth/email-otp/verify", json={"email": "person@example.edu", "code": "123456"}).status_code == 404
    assert not any("email-otp" in path for path in client.get("/openapi.json").json()["paths"])


def test_event_registration_schema_has_no_verification_token():
    schema = client.get("/openapi.json").json()["components"]["schemas"]["EventRegistrationCreate"]
    assert "verification_token" not in schema["properties"]
    assert {"class", "section", "stream"}.issubset(schema["properties"])
    assert {"class", "section", "stream"}.issubset(schema["required"])
    assert schema["properties"]["stream"]["enum"] == ["Science", "Management", "Law", "Humanities"]


def test_contact_email_validation_uses_safe_dns_fallback(monkeypatch):
    import dns.exception
    import dns.resolver
    from backend.app.email_validation import EmailDomainError, validate_contact_email

    class MissingMailResolver:
        timeout = 0
        lifetime = 0

        def resolve(self, domain, record_type):
            raise dns.resolver.NoAnswer

    monkeypatch.setattr(email_validation_module.dns.resolver, "Resolver", MissingMailResolver)
    with pytest.raises(EmailDomainError):
        validate_contact_email("person@no-mail.example.net")

    class TimedOutResolver:
        timeout = 0
        lifetime = 0

        def resolve(self, domain, record_type):
            raise dns.exception.Timeout

    monkeypatch.setattr(email_validation_module.dns.resolver, "Resolver", TimedOutResolver)
    assert validate_contact_email("  Person@Custom-Club.example.edu  ") == "person@custom-club.example.edu"
    with pytest.raises(EmailDomainError):
        validate_contact_email("person@mailinator.com")


def test_bod_member_has_read_and_approval_scope_but_not_operations():
    csrf_token = sign_in(email="bod@example.edu", role="bod_member")

    assert client.get("/api/v1/admin/members").status_code == 200
    assert client.get("/api/v1/admin/events").status_code == 200
    assert client.get("/api/v1/admin/announcements").status_code == 200
    assert client.get("/api/v1/admin/settings").status_code == 403
    assert client.get("/api/v1/admin/applications").status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/api/v1/admin/reports/registrations").status_code == 403
    member_export = client.get("/api/v1/admin/reports/members")
    assert member_export.status_code == 200
    worksheet = load_workbook(BytesIO(member_export.content), read_only=True).active
    headers = next(worksheet.iter_rows(values_only=True))
    assert "Email" not in headers
    assert "Phone" not in headers
    assert client.post(
        "/api/v1/admin/members",
        headers={"X-CSRF-Token": csrf_token},
        json={"full_name": "Unauthorized Member", "position": "Member"},
    ).status_code == 403
    db = TestSession()
    assert db.query(main_module.ActivityLog).filter_by(action="export_report", entity_reference="members").count() == 1
    db.close()


def test_admin_report_supports_inclusive_date_filtered_safe_csv_export():
    db = TestSession()
    db.add_all([
        MembershipApplication(
            application_id="APP-REPORT-OLD",
            full_name="Old Applicant",
            email="old-report@example.edu",
            created_at=datetime(2026, 1, 1, 23, 59, tzinfo=timezone.utc),
        ),
        MembershipApplication(
            application_id="APP-REPORT-IN-RANGE",
            full_name='=HYPERLINK("https://example.com")',
            email="range-report@example.edu",
            created_at=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
        ),
        MembershipApplication(
            application_id="APP-REPORT-NEW",
            full_name="New Applicant",
            email="new-report@example.edu",
            created_at=datetime(2026, 1, 3, 0, 0, tzinfo=timezone.utc),
        ),
    ])
    db.commit()
    db.close()
    sign_in()

    response = client.get(
        "/api/v1/admin/reports/applications?format=csv&from_date=2026-01-02&to_date=2026-01-02"
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "ccrc-applications-" in response.headers["content-disposition"]
    rows = list(csv.reader(response.content.decode("utf-8-sig").splitlines()))
    assert rows[0][0] == "Application ID"
    assert [row[0] for row in rows[1:]] == ["APP-REPORT-IN-RANGE"]
    assert rows[1][1].startswith("'=HYPERLINK")


def test_admin_report_rejects_reversed_date_range():
    sign_in()

    response = client.get(
        "/api/v1/admin/reports/applications?from_date=2026-02-01&to_date=2026-01-01"
    )

    assert response.status_code == 422


def test_executive_member_cannot_read_global_event_list_without_assignment():
    sign_in(email="executive@example.edu", role="executive_member")

    response = client.get("/api/v1/admin/events")
    assert response.status_code == 200
    assert response.json()["data"] == []
    assert client.get("/api/v1/admin/dashboard").status_code == 403


def test_event_and_announcement_submission_requires_bod_decision_before_publication():
    admin_csrf = sign_in(email="operations@example.edu", role="administrator")
    event_response = client.post(
        "/api/v1/admin/events",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "title": "Board Review Event",
            "description": "Pending event content",
            "starts_at": "2099-07-21T09:00:00Z",
            "location": "Campus Hall",
            "registration_open": True,
            "status": "published",
        },
    )
    assert event_response.status_code == 201
    event = event_response.json()["data"]
    assert event["status"] == "draft"
    assert event["approval_status"] == "pending"
    assert client.get(f"/api/v1/events/{event['slug']}").status_code == 404

    announcement_response = client.post(
        "/api/v1/admin/announcements",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "title": "Board Review Notice",
            "body": "Pending notice content",
            "category": "News",
            "status": "published",
        },
    )
    assert announcement_response.status_code == 201
    announcement = announcement_response.json()["data"]
    assert announcement["status"] == "draft"
    assert announcement["approval_status"] == "pending"
    assert client.get(f"/api/v1/announcements/{announcement['slug']}").status_code == 404
    assert client.put(
        f"/api/v1/admin/events/{event['slug']}",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "title": "Changed while pending",
            "starts_at": "2099-07-21T09:00:00Z",
            "location": "Campus Hall",
            "status": "published",
        },
    ).status_code == 409

    bod_csrf = sign_in(email="board@example.edu", role="bod_member")
    assert event["slug"] in [item["slug"] for item in client.get("/api/v1/admin/events").json()["data"]]
    assert announcement["slug"] in [item["slug"] for item in client.get("/api/v1/admin/announcements").json()["data"]]
    approved_event = client.post(
        f"/api/v1/admin/events/{event['slug']}/approval",
        headers={"X-CSRF-Token": bod_csrf},
        json={"decision": "approved", "note": "Approved by the board"},
    )
    assert approved_event.status_code == 200
    assert approved_event.json()["data"]["status"] == "published"
    assert approved_event.json()["data"]["approval_status"] == "approved"
    assert client.get(f"/api/v1/events/{event['slug']}").status_code == 200
    assert client.post(
        f"/api/v1/admin/events/{event['slug']}/approval",
        headers={"X-CSRF-Token": bod_csrf},
        json={"decision": "rejected"},
    ).status_code == 409

    rejected_announcement = client.post(
        f"/api/v1/admin/announcements/{announcement['slug']}/approval",
        headers={"X-CSRF-Token": bod_csrf},
        json={"decision": "rejected", "note": "Needs revision"},
    )
    assert rejected_announcement.status_code == 200
    assert rejected_announcement.json()["data"]["status"] == "draft"
    assert rejected_announcement.json()["data"]["approval_status"] == "rejected"
    assert client.get(f"/api/v1/announcements/{announcement['slug']}").status_code == 404
    db = TestSession()
    assert db.query(main_module.EventApproval).one().reviewed_by is not None
    assert db.query(main_module.AnnouncementApproval).one().decision == "rejected"
    assert db.query(main_module.ActivityLog).filter(main_module.ActivityLog.action.in_(["approved_event", "rejected_announcement"])).count() == 2
    db.close()


def test_admin_event_period_and_search_filters_are_server_side():
    csrf_token = sign_in(role="super_administrator")
    headers = {"X-CSRF-Token": csrf_token}
    past = client.post(
        "/api/v1/admin/events",
        headers=headers,
        json={"title": "Past Filter Event", "starts_at": "2000-01-01T09:00:00Z", "location": "Old Hall"},
    )
    upcoming = client.post(
        "/api/v1/admin/events",
        headers=headers,
        json={"title": "Upcoming Filter Event", "starts_at": "2099-01-01T09:00:00Z", "location": "New Hall"},
    )
    assert past.status_code == upcoming.status_code == 201

    upcoming_results = client.get("/api/v1/admin/events", params={"period": "upcoming"}).json()["data"]
    past_results = client.get("/api/v1/admin/events", params={"period": "past"}).json()["data"]
    search_results = client.get("/api/v1/admin/events", params={"search": "New Hall"}).json()["data"]
    assert [event["slug"] for event in upcoming_results] == [upcoming.json()["data"]["slug"]]
    assert [event["slug"] for event in past_results] == [past.json()["data"]["slug"]]
    assert [event["slug"] for event in search_results] == [upcoming.json()["data"]["slug"]]


def test_scheduled_event_is_published_after_approval_and_schedule_time():
    admin_csrf = sign_in(email="scheduled-event-admin@example.edu", role="administrator")
    schedule_time = datetime.now(timezone.utc) + timedelta(days=2)
    start_time = schedule_time + timedelta(days=1)
    created = client.post(
        "/api/v1/admin/events",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "title": "Scheduled Category Event",
            "description": "A reviewed event that becomes public at its scheduled time.",
            "starts_at": start_time.isoformat(),
            "scheduled_at": schedule_time.isoformat(),
            "event_category": "Workshop",
            "ends_at": (start_time + timedelta(hours=2)).isoformat(),
            "location": "Campus Hall",
            "status": "published",
        },
    )
    assert created.status_code == 201
    event = created.json()["data"]
    assert event["status"] == "scheduled"
    assert event["approval_status"] == "pending"
    assert event["event_category"] == "Workshop"
    assert client.get("/api/v1/events", params={"period": "upcoming"}).json()["data"] == []

    board_csrf = sign_in(email="scheduled-event-reviewer@example.edu", role="bod_member")
    approved = client.post(
        f"/api/v1/admin/events/{event['slug']}/approval",
        headers={"X-CSRF-Token": board_csrf},
        json={"decision": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["data"]["status"] == "scheduled"
    assert client.get("/api/v1/events", params={"period": "upcoming"}).json()["data"] == []

    db = TestSession()
    stored_event = db.query(Event).filter_by(slug=event["slug"]).one()
    stored_event.scheduled_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()

    public_events = client.get("/api/v1/events", params={"period": "upcoming"}).json()["data"]
    published = next(item for item in public_events if item["slug"] == event["slug"])
    assert published["status"] == "published"
    assert published["event_category"] == "Workshop"
    assert published["category"] == "upcoming"
    assert client.get(f"/api/v1/events/{event['slug']}").status_code == 200


def test_executive_event_assignment_scopes_event_registration_and_task_access():
    super_csrf = sign_in(email="supervisor@example.edu", role="super_administrator")
    event_response = client.post(
        "/api/v1/admin/events",
        headers={"X-CSRF-Token": super_csrf},
        json={
            "title": "Assigned Event",
            "description": "Only assigned executive should access this",
            "starts_at": "2099-07-21T09:00:00Z",
            "location": "Campus Hall",
            "status": "draft",
        },
    )
    other_event_response = client.post(
        "/api/v1/admin/events",
        headers={"X-CSRF-Token": super_csrf},
        json={
            "title": "Unassigned Event",
            "starts_at": "2099-08-21T09:00:00Z",
            "location": "Other Hall",
            "status": "draft",
        },
    )
    assert event_response.status_code == 201
    assert other_event_response.status_code == 201
    event = event_response.json()["data"]
    other_event = other_event_response.json()["data"]
    db = TestSession()
    executive_role = db.query(Role).filter_by(name="executive_member").one()
    executive = User(
        display_name="Assigned Executive",
        email="assigned-executive@example.edu",
        login_id="assigned-executive",
        password_hash=PasswordHasher().hash("permanent-executive-123"),
        role="executive_member",
        role_id=executive_role.id,
    )
    db.add(executive)
    db.flush()
    executive_id = executive.id
    assigned_event_record = db.query(Event).filter_by(slug=event["slug"]).one()
    db.add(main_module.EventRegistration(
        reference_id="EVT-EXECUTIVE-1",
        event_id=assigned_event_record.id,
        full_name="Attendee Name",
        email="attendee@example.edu",
        phone="private-phone",
    ))
    db.commit()
    db.close()

    executive_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "assigned-executive", "password": "permanent-executive-123"},
    ))
    assert executive_login.status_code == 200
    executive_session_cookie = client.cookies.get(main_module.SESSION_COOKIE)
    executive_csrf = executive_login.json()["data"]["csrf_token"]
    assert client.post(
        "/api/v1/auth/change-password",
        headers={"X-CSRF-Token": executive_csrf},
        json={"current_password": "permanent-executive-123", "new_password": "New-Executive-Password-2026!"},
    ).status_code == 403
    assert client.get("/api/v1/admin/events").json()["data"] == []
    assert client.get(f"/api/v1/admin/events/{event['slug']}").status_code == 404
    assert client.get(f"/api/v1/admin/events/{event['slug']}/registrations").status_code == 404

    super_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "supervisor", "password": "test-password-at-least-12"},
    ))
    assert super_login.status_code == 200
    super_csrf = super_login.json()["data"]["csrf_token"]
    assignment = client.post(
        f"/api/v1/admin/events/{event['slug']}/assignments",
        headers={"X-CSRF-Token": super_csrf},
        json={"user_id": executive_id},
    )
    assert assignment.status_code == 201
    assert client.post(
        f"/api/v1/admin/events/{event['slug']}/assignments",
        headers={"X-CSRF-Token": super_csrf},
        json={"user_id": executive_id},
    ).status_code == 409

    executive_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "assigned-executive", "password": "permanent-executive-123"},
    ))
    executive_csrf = executive_login.json()["data"]["csrf_token"]
    visible_events = client.get("/api/v1/admin/events").json()["data"]
    assert [item["slug"] for item in visible_events] == [event["slug"]]
    assert client.get(f"/api/v1/admin/events/{other_event['slug']}").status_code == 404
    registrations = client.get(f"/api/v1/admin/events/{event['slug']}/registrations")
    assert registrations.status_code == 200
    assert registrations.json()["data"][0]["email"] == "attendee@example.edu"
    assert "phone" not in registrations.json()["data"][0]
    task = client.post(
        f"/api/v1/admin/events/{event['slug']}/tasks",
        headers={"X-CSRF-Token": executive_csrf},
        json={"assignee_id": executive_id, "title": "Prepare event materials"},
    )
    assert task.status_code == 201
    assert client.put(
        f"/api/v1/admin/events/{event['slug']}/tasks/{task.json()['data']['id']}",
        headers={"X-CSRF-Token": executive_csrf},
        json={"status": "completed"},
    ).json()["data"]["status"] == "completed"
    assert client.get(f"/api/v1/admin/events/{other_event['slug']}/tasks").status_code == 404

    super_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "supervisor", "password": "test-password-at-least-12"},
    ))
    super_csrf = super_login.json()["data"]["csrf_token"]
    assert client.delete(
        f"/api/v1/admin/events/{event['slug']}/assignments/{executive_id}",
        headers={"X-CSRF-Token": super_csrf},
    ).status_code == 200
    # Restore the executive's still-valid session without exceeding the
    # production login rate limit in this single workflow test.
    client.cookies.clear()
    client.cookies.set(main_module.SESSION_COOKIE, executive_session_cookie)
    assert client.get("/api/v1/auth/me").json()["data"]["email"] == "assigned-executive@example.edu"
    assert client.get(f"/api/v1/admin/events/{event['slug']}").status_code == 404
    assert client.get(f"/api/v1/admin/events/{event['slug']}/tasks").status_code == 404
    db = TestSession()
    assert db.query(main_module.EventTask).count() == 0
    assert db.query(main_module.ActivityLog).filter(main_module.ActivityLog.action.in_(["assign_executive", "revoke_executive"])).count() == 2
    db.close()


def test_assignable_executives_lists_only_active_non_deleted_accounts_for_assignment_managers():
    db = TestSession()
    executive_role = db.query(Role).filter_by(name="executive_member").one()
    administrator_role = db.query(Role).filter_by(name="administrator").one()
    member_role = db.query(Role).filter_by(name="member").one()
    assignment_permission = db.query(Permission).filter_by(name="assignments:manage").one()
    db.add(RolePermission(role_id=administrator_role.id, permission_id=assignment_permission.id))
    active_executive = User(
        email="active-executive@example.edu",
        password_hash="hash",
        role="executive_member",
        role_id=executive_role.id,
    )
    db.add(active_executive)
    db.flush()
    active_executive_id = active_executive.id
    db.add_all([
        User(email="inactive-executive@example.edu", password_hash="hash", role="executive_member", role_id=executive_role.id, is_active=False),
        User(email="deleted-executive@example.edu", password_hash="hash", role="executive_member", role_id=executive_role.id, deleted_at=datetime.now(timezone.utc)),
        User(email="regular-member@example.edu", password_hash="hash", role="member", role_id=member_role.id),
    ])
    db.commit()
    db.close()

    sign_in(role="administrator")
    response = client.get("/api/v1/admin/executives")

    assert response.status_code == 200
    assert response.json()["data"] == [{"id": active_executive_id, "email": "active-executive@example.edu"}]


def test_admin_password_login_requires_mfa_before_session():
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    db.add(User(
        email="session@example.edu",
        login_id="session",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=admin_role.id,
    ))
    db.commit()
    db.close()

    response = client.post(
        "/api/v1/auth/login",
        json={"login_id": "session", "password": "test-password-at-least-12"},
    )

    assert response.status_code == 200
    challenge = response.json()["data"]
    assert challenge["mfa_required"] is True
    assert challenge["setup_required"] is True
    assert "ccrc_session" not in response.cookies
    session = complete_login(response)
    assert session.json()["data"]["user"]["role"] == "administrator"
    assert session.json()["data"]["csrf_token"]
    assert "set-cookie" in session.headers
    assert session.headers["cache-control"] == "no-store"
    admin_page = client.get("/admin/")
    assert "Two-step verification" not in admin_page.text
    assert "script-src 'self'" in admin_page.headers["content-security-policy"]
    assert client.get("/api/v1/auth/me").status_code == 200


def test_admin_login_with_malformed_password_hash_returns_unauthorized():
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    db.add(User(
        email="malformed-hash@example.edu",
        password_hash="not-an-argon2-hash",
        role="administrator",
        role_id=admin_role.id,
    ))
    db.commit()
    db.close()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "malformed-hash@example.edu", "password": "any-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid User ID or password"


def test_login_rate_limit_allows_shared_address_retries_and_reports_cooldown(monkeypatch):
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    db.add(User(
        email="rate-limit@example.edu",
        login_id="rate-limit",
        password_hash="test-hash",
        role="administrator",
        role_id=admin_role.id,
    ))
    db.commit()
    db.close()
    class TestPasswordHasher:
        @staticmethod
        def verify(password_hash, password):
            return password == "correct-password"

        @staticmethod
        def check_needs_rehash(password_hash):
            return False

    monkeypatch.setattr(main_module, "password_hasher", TestPasswordHasher())

    for _ in range(6):
        response = client.post(
            "/api/v1/auth/login",
            json={"login_id": "rate-limit", "password": "incorrect-password"},
        )
        assert response.status_code == 401

    successful_login = client.post(
        "/api/v1/auth/login",
        json={"login_id": "rate-limit", "password": "correct-password"},
    )
    assert successful_login.status_code == 200

    login_windows["testclient"].clear()
    login_windows["testclient"].extend([main_module.time.monotonic()] * 20)
    limited_login = client.post(
        "/api/v1/auth/login",
        json={"login_id": "rate-limit", "password": "correct-password"},
    )
    assert limited_login.status_code == 429
    assert 1 <= int(limited_login.headers["Retry-After"]) <= 900


def test_public_seo_routes_return_safe_sitemap_and_robots_policy():
    robots = client.get("/robots.txt")
    sitemap = client.get("/sitemap.xml")

    assert robots.status_code == 200
    assert "Disallow: /admin/" in robots.text
    assert "Sitemap: http://127.0.0.1:8000/sitemap.xml" in robots.text
    assert sitemap.status_code == 200
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert "<loc>http://127.0.0.1:8000/technology</loc>" in sitemap.text


def test_public_events_period_filter_excludes_past_events():
    db = TestSession()
    now = datetime.now(timezone.utc)
    db.add_all([
        Event(
            slug="past-event",
            title="Past Event",
            description="Already finished",
            starts_at=now - timedelta(days=1),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
        Event(
            slug="future-event",
            title="Future Event",
            description="Coming soon",
            starts_at=now + timedelta(days=1),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
    ])
    db.commit()
    db.close()

    response = client.get("/api/v1/events", params={"period": "upcoming", "limit": 10})

    assert response.status_code == 200
    assert [event["slug"] for event in response.json()["data"]] == ["future-event"]


def test_public_event_lifecycle_categories_match_period_filters_and_dashboard_counts():
    now = datetime.now(timezone.utc)
    db = TestSession()
    db.add_all([
        Event(
            slug="lifecycle-upcoming",
            title="Upcoming Event",
            description="Not started yet",
            starts_at=now + timedelta(days=2),
            ends_at=now + timedelta(days=3),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
        Event(
            slug="lifecycle-ongoing",
            title="Ongoing Event",
            description="In progress",
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
        Event(
            slug="lifecycle-past",
            title="Past Event",
            description="Finished",
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
        Event(
            slug="lifecycle-past-no-end",
            title="Past Event without End Time",
            description="Finished at its start time",
            starts_at=now - timedelta(days=2),
            location="CCRC",
            status="published",
            approval_status="approved",
        ),
    ])
    db.commit()
    db.close()

    by_period = {
        period: {event["slug"]: event["category"] for event in client.get("/api/v1/events", params={"period": period}).json()["data"]}
        for period in ("upcoming", "ongoing", "past")
    }
    assert by_period["upcoming"] == {"lifecycle-upcoming": "upcoming"}
    assert by_period["ongoing"] == {"lifecycle-ongoing": "ongoing"}
    assert by_period["past"] == {"lifecycle-past": "past", "lifecycle-past-no-end": "past"}

    sign_in(email="lifecycle-admin@example.edu", role="super_administrator")
    dashboard = client.get("/api/v1/admin/dashboard").json()["data"]
    assert dashboard["published_events"] == 4
    assert dashboard["upcoming_events"] == 1
    assert dashboard["ongoing_events"] == 1
    assert dashboard["past_events"] == 2


def test_admin_can_save_event_without_a_description():
    csrf_token = sign_in()
    payload = {
        "title": "Event without a description",
        "starts_at": "2099-07-21T09:00:00Z",
        "location": "Campus Hall",
    }

    created = client.post(
        "/api/v1/admin/events",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )

    assert created.status_code == 201
    event = created.json()["data"]
    assert event["description"] == ""

    updated = client.put(
        f"/api/v1/admin/events/{event['slug']}",
        headers={"X-CSRF-Token": csrf_token},
        json={**payload, "description": ""},
    )

    assert updated.status_code == 200
    assert updated.json()["data"]["description"] == ""


def test_member_media_urls_reject_http_and_allow_https_or_local_paths():
    csrf_token = sign_in()
    payload = {"full_name": "Test Member", "position": "Treasurer"}

    insecure = client.post(
        "/api/v1/admin/members",
        headers={"X-CSRF-Token": csrf_token},
        json={**payload, "photo_url": "http://images.example.edu/member.jpg"},
    )
    secure = client.post(
        "/api/v1/admin/members",
        headers={"X-CSRF-Token": csrf_token},
        json={**payload, "photo_url": "https://images.example.edu/member.jpg"},
    )
    local = client.post(
        "/api/v1/admin/members",
        headers={"X-CSRF-Token": csrf_token},
        json={**payload, "photo_url": "/assets/member.jpg"},
    )

    assert insecure.status_code == 422
    assert secure.status_code == local.status_code == 201


def test_admin_dashboard_metrics_are_role_protected_and_have_six_months():
    csrf_token = sign_in(role="administrator")
    response = client.get("/api/v1/admin/dashboard")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_members"] == 0
    assert data["active_members"] == 0
    assert data["total_administrators"] == 1
    assert data["active_administrators"] == 1
    assert data["total_events"] == 0
    assert data["published_events"] == 0
    assert data["upcoming_events"] == 0
    assert data["ongoing_events"] == 0
    assert data["past_events"] == 0
    assert data["site_content_items"] == 0
    assert data["published_site_content"] == 0
    assert data["draft_site_content"] == 0
    assert data["total_users"] == 1
    assert data["active_users"] == 1
    assert data["inactive_users"] == 0
    assert data["registered_members"] == 0
    assert data["total_applications"] == 0
    assert data["pending_applications"] == 0
    assert data["approved_applications"] == 0
    assert data["rejected_applications"] == 0
    assert data["total_records"] >= data["total_users"]
    assert len(data["monthly_activity"]) == 6
    assert data["recent_activity"][0]["action"] == "login"
    admin_audit = client.get("/api/v1/admin/audit")
    assert admin_audit.status_code == 200
    assert admin_audit.json()["pagination"]["total"] >= 1

    sign_in(email="superadmin@example.edu", role="super_administrator")
    super_dashboard = client.get("/api/v1/admin/dashboard").json()["data"]
    assert super_dashboard["recent_activity"][0]["action"] == "login"
    audit = client.get("/api/v1/admin/audit")
    assert audit.status_code == 200
    assert audit.json()["pagination"]["total"] >= 2

    sign_in(email="viewer@example.edu", role="viewer")
    denied = client.get("/api/v1/admin/dashboard")
    assert denied.status_code == 403
    assert client.get("/api/v1/admin/audit").status_code == 403


def test_audit_log_filters_by_actor_action_target_and_returns_safe_metadata():
    csrf_token = sign_in(email="audit-admin@example.edu", role="super_administrator")
    created = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "Audit Target",
            "login_id": "audittarget",
            "email": "audit-target@example.edu",
            "role": "administrator",
            "permanent_password": "Audit-Permanent-Password-2026!",
        },
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/admin/audit",
        params={
            "actor": "audit-admin",
            "action": "create_account",
            "entity_type": "user",
            "search": "audit-target@example.edu",
            "from_date": "2000-01-01",
            "to_date": "2099-12-31",
            "limit": 1,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["pagination"]["total"] == 1
    assert len(result["data"]) == 1
    entry = result["data"][0]
    assert entry["actor"] == "audit-admin"
    assert entry["action"] == "create_account"
    assert entry["entity_type"] == "user"
    assert entry["metadata"] == {
        "target_user_id": created.json()["data"]["id"],
        "name": "Audit Target",
        "login_id": "audittarget",
        "email": "audit-target@example.edu",
        "role": "administrator",
        "actor_email": "audit-admin@example.edu",
        "actor_name": None,
        "actor_login_id": "audit-admin",
    }
    assert "Audit-Permanent-Password-2026!" not in response.text


def test_audit_actor_email_remains_filterable_after_account_hard_delete():
    owner_csrf = sign_in(email="audit-owner@example.edu", role="super_administrator")
    created = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "name": "Deleted Actor",
            "login_id": "deletedactor",
            "email": "deleted-actor@example.edu",
            "role": "administrator",
            "permanent_password": "Deleted-Actor-Password-2026!",
        },
    )
    assert created.status_code == 201
    db = TestSession()
    target_id = db.query(User).filter_by(login_id="deletedactor").one().id
    db.close()
    target_login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "deletedactor", "password": "Deleted-Actor-Password-2026!"},
    ))
    assert target_login.status_code == 200

    deleting_admin_csrf = sign_in(email="audit-owner-2@example.edu", role="super_administrator")
    deleted = client.delete(f"/api/v1/admin/users/{target_id}", headers={"X-CSRF-Token": deleting_admin_csrf})
    assert deleted.status_code == 200

    response = client.get(
        "/api/v1/admin/audit",
        params={"actor": "deleted-actor@example.edu", "action": "login"},
    )
    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == 1
    assert response.json()["data"][0]["actor"] == "Deleted Actor"


def test_super_administrator_account_search_matches_role_and_email():
    csrf_token = sign_in(email="search-admin@example.edu", role="super_administrator")
    headers = {"X-CSRF-Token": csrf_token}
    for email, role in (
        ("search-operations@example.edu", "administrator"),
        ("search-board@example.edu", "bod_member"),
    ):
        created = client.post(
            "/api/v1/admin/users",
            headers=headers,
            json={
                "name": role,
                "login_id": "searchoperations" if role == "administrator" else "searchboard",
                "email": email,
                "role": role,
                "permanent_password": "Search-Permanent-Password-2026!",
            },
        )
        assert created.status_code == 201

    by_role = client.get("/api/v1/admin/users", params={"search": "bod_member"}).json()["data"]
    by_email = client.get("/api/v1/admin/users", params={"search": "search-operations"}).json()["data"]
    assert [account["email"] for account in by_role] == ["search-board@example.edu"]
    assert [account["email"] for account in by_email] == ["search-operations@example.edu"]


def test_alembic_migrates_a_fresh_database_and_seeds_rbac(tmp_path):
    database = tmp_path / "fresh.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "0007_contact_replies"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        legacy_role_id = connection.execute("select id from roles where name = 'editor'").fetchone()[0]
        for role in ("super_administrator", "administrator", "editor", "viewer", "BOD_MEMBER"):
            connection.execute(
                "insert into users (email, password_hash, role, role_id, is_active, must_change_password) values (?, ?, ?, ?, ?, ?)",
                (f"{role}@example.edu", "hashed-password", role, legacy_role_id, 1, 1),
            )
        connection.commit()
    finally:
        connection.close()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
        feature_tables = {
            "api_token_sessions", "account_verification_links", "short_urls", "short_url_clicks",
            "chat_conversations", "chat_participants", "chat_messages", "chat_socket_tickets",
            "stored_files", "booking_slots", "bookings",
        }
        migrated_tables = {row[0] for row in connection.execute("select name from sqlite_master where type = 'table'")}
        assert feature_tables.issubset(migrated_tables)
        assert "email_otp_verified" in {column[1] for column in connection.execute("pragma table_info(admin_sessions)")}
        assert "email_verified_at" in {column[1] for column in connection.execute("pragma table_info(members)")}
        assert connection.execute("select 1 from sqlite_master where type = 'table' and name = 'email_verifications'").fetchone()
        event_columns = {column[1] for column in connection.execute("pragma table_info(events)")}
        assert {"event_category", "scheduled_at"}.issubset(event_columns)
        registration_columns = {column[1] for column in connection.execute("pragma table_info(event_registrations)")}
        assert {"class_name", "section", "stream"}.issubset(registration_columns)
        event_indexes = {index[1] for index in connection.execute("pragma index_list(events)")}
        assert "ix_events_scheduled_at" in event_indexes
        assert connection.execute("select count(*) from roles").fetchone()[0] == 8
        assert connection.execute("select count(*) from permissions").fetchone()[0] == 33
        assert connection.execute("select count(*) from role_permissions").fetchone()[0] > 0
        assert connection.execute("select name from sqlite_master where type='table' and name='contact_replies'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='member_profiles'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='event_assignments'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='event_tasks'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='event_approvals'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='announcement_approvals'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='admin_mfa_credentials'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='mfa_login_challenges'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='mfa_recovery_codes'").fetchone()
        assert "mfa_verified_at" in {column[1] for column in connection.execute("pragma table_info(admin_sessions)")}
        assert connection.execute("select bs_year, is_active from member_years order by bs_year").fetchall() == [(2082, 0), (2083, 1)]
        assert "bs_year" in {column[1] for column in connection.execute("pragma table_info(members)").fetchall()}
        assert connection.execute("select dflt_value from pragma_table_info('members') where name = 'bs_year'").fetchone()[0] == "'2083'"
        assert connection.execute(
            "select count(*) from events where slug in (?, ?, ?, ?)",
            (
                "annual-community-blood-donation-health-camp",
                "youth-leadership-career-bootcamp",
                "green-city-tree-plantation-drive",
                "winter-warmth-blanket-distribution",
            ),
        ).fetchone()[0] == 0
        assert "deleted_at" in {
            column[1] for column in connection.execute("pragma table_info(users)").fetchall()
        }
        assert "metadata_json" in {
            column[1] for column in connection.execute("pragma table_info(activity_logs)").fetchall()
        }
        migrated_users = connection.execute(
            "select users.role, roles.name, users.must_change_password from users join roles on roles.id = users.role_id"
        ).fetchall()
        migrated_users = {role: (mapped_role, must_change) for role, mapped_role, must_change in migrated_users}
        for role in ("administrator", "editor", "super_administrator", "viewer"):
            assert migrated_users[role] == (role, 0)
        legacy_role_name, legacy_must_change = migrated_users["BOD_MEMBER"]
        assert legacy_role_name.startswith("legacy_")
        assert legacy_must_change == 0
        assert connection.execute(
            "select count(*) from role_permissions rp join roles r on r.id = rp.role_id where r.name = ?",
            (legacy_role_name,),
        ).fetchone()[0] == 0
        assert connection.execute(
            "select count(*) from role_permissions rp join roles r on r.id = rp.role_id where r.name = 'bod_member'"
        ).fetchone()[0] == 7
        assert connection.execute(
            "select count(*) from role_permissions rp join roles r on r.id = rp.role_id "
            "join permissions p on p.id = rp.permission_id where r.name in ('editor', 'viewer') and p.name = 'dashboard:view'"
        ).fetchone()[0] == 0
    finally:
        connection.close()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "downgrade", "0007_contact_replies"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0007_contact_replies"
        assert connection.execute("select name from sqlite_master where type='table' and name='member_profiles'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='event_assignments'").fetchone()
        assert connection.execute("select name from sqlite_master where type='table' and name='rbac_0008_created_objects'").fetchone() is None
        assert connection.execute("select count(*) from permissions where name = 'members:read'").fetchone()[0] == 0
        assert connection.execute(
            "select count(*) from role_permissions rp join roles r on r.id = rp.role_id "
            "join permissions p on p.id = rp.permission_id where r.name in ('editor', 'viewer') and p.name = 'dashboard:view'"
        ).fetchone()[0] == 2
    finally:
        connection.close()


def test_email_verification_migrations_preserve_existing_users_sessions_and_members(tmp_path):
    database = tmp_path / "existing-email-data.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "0027_admin_email_otp"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    connection = sqlite3.connect(database)
    try:
        role_id = connection.execute("select id from roles where name = 'super_administrator'").fetchone()[0]
        connection.execute(
            "insert into users (display_name, email, login_id, password_hash, role, role_id, is_active, "
            "must_change_password, email_verified_at) values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("Existing Administrator", "admin@example.edu", "existing-admin", "hashed-password", "super_administrator", role_id, 1, 0, "2025-01-02 03:04:05"),
        )
        user_id = connection.execute("select id from users where login_id = 'existing-admin'").fetchone()[0]
        connection.execute(
            "insert into admin_sessions (token_hash, csrf_hash, user_id, expires_at) values (?, ?, ?, ?)",
            ("a" * 64, "b" * 64, user_id, "2099-01-01 00:00:00"),
        )
        connection.execute(
            "insert into members (slug, bs_year, full_name, position, email, public_contact, is_active, sort_order, social_links) "
            "values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("existing-directory-member", 2083, "Existing Member", "Advisor", "legacy@example.edu", 1, 1, 0, "{}"),
        )
        connection.commit()
    finally:
        connection.close()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
        assert connection.execute("select email_otp_verified from admin_sessions").fetchone()[0] == 0
        assert connection.execute("select mfa_verified_at from admin_sessions").fetchone()[0] is None
        assert connection.execute("select email, email_verified_at from users where login_id = 'existing-admin'").fetchone() == (
            "admin@example.edu", "2025-01-02 03:04:05",
        )
        assert connection.execute("select email, email_verified_at from members where slug = 'existing-directory-member'").fetchone() == (
            "legacy@example.edu", None,
        )
    finally:
        connection.close()


def test_upgrade_restores_missing_password_reset_tokens_table_at_latest_revision(tmp_path):
    database = tmp_path / "missing-password-reset-tokens.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "0023_superadmin_managed_accounts"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute(
            "select name from sqlite_master where type='table' and name='password_reset_tokens'"
        ).fetchone()
        connection.execute("drop table password_reset_tokens")
        connection.commit()
    finally:
        connection.close()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == (
            "0033_staff_session_mfa"
        )
        assert connection.execute(
            "select name from sqlite_master where type='table' and name='password_reset_tokens'"
        ).fetchone()
        indexes = {index[1] for index in connection.execute("pragma index_list('password_reset_tokens')")}
        assert {
            "ix_password_reset_tokens_user_id",
            "ix_password_reset_tokens_token_hash",
            "ix_password_reset_tokens_expires_at",
        }.issubset(indexes)
    finally:
        connection.close()


def test_upgrade_handles_database_at_missing_0018_revision(tmp_path):
    database = tmp_path / "marked-0018.db"
    connection = sqlite3.connect(database)
    connection.execute("create table alembic_version (version_num varchar(32) not null)")
    connection.execute(
        "insert into alembic_version (version_num) values (?)",
        ("0018_account_ids_superadmin_passwords",),
    )
    connection.execute("create table users (id integer primary key, login_id varchar(40))")
    connection.execute("insert into users (login_id) values (?)", ("existing-superadmin",))
    connection.commit()
    connection.close()

    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        columns = {column[1] for column in connection.execute("pragma table_info(users)")}
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
        assert {"display_name", "login_id", "must_change_password"}.issubset(columns)
        assert "uq_users_login_id_ci" in {
            index[1]
            for index in connection.execute("pragma index_list(users)")
            if index[2]
        }
        assert connection.execute("select login_id, must_change_password from users").fetchone() == (
            "existing-superadmin",
            0,
        )
    finally:
        connection.close()


def test_login_id_migration_accepts_existing_sqlite_expression_index(tmp_path):
    database = tmp_path / "existing-login-id-index.db"
    connection = sqlite3.connect(database)
    connection.execute("create table alembic_version (version_num varchar(32) not null)")
    connection.execute(
        "insert into alembic_version (version_num) values (?)",
        ("0020_permanent_admin_passwords",),
    )
    connection.execute("create table users (id integer primary key, login_id varchar(40))")
    connection.execute("create unique index uq_users_login_id_ci on users (lower(login_id))")
    connection.commit()
    connection.close()

    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
        assert "uq_users_login_id_ci" in {
            index[1]
            for index in connection.execute("pragma index_list(users)")
            if index[2]
        }
    finally:
        connection.close()


def test_login_id_migration_adds_missing_nullable_column(tmp_path):
    database = tmp_path / "missing-login-id.db"
    connection = sqlite3.connect(database)
    connection.execute("create table alembic_version (version_num varchar(32) not null)")
    connection.execute(
        "insert into alembic_version (version_num) values (?)",
        ("0020_permanent_admin_passwords",),
    )
    connection.execute("create table users (id integer primary key)")
    connection.commit()
    connection.close()

    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    connection = sqlite3.connect(database)
    try:
        columns = {column[1] for column in connection.execute("pragma table_info(users)")}
        unique_indexes = {
            index[1]
            for index in connection.execute("pragma index_list(users)")
            if index[2]
        }
        assert "login_id" in columns
        assert "uq_users_login_id_ci" in unique_indexes
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
    finally:
        connection.close()


def test_managed_accounts_migration_clears_all_legacy_forced_password_flags(tmp_path):
    database = tmp_path / "permanent-admin-passwords.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    upgraded_to_0019 = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "0019_must_change_password"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgraded_to_0019.returncode == 0, upgraded_to_0019.stderr

    connection = sqlite3.connect(database)
    try:
        roles = dict(connection.execute("select name, id from roles"))
        connection.executemany(
            "insert into users (email, password_hash, role, role_id, is_active, must_change_password) values (?, ?, ?, ?, ?, ?)",
            [
                ("legacy-admin@example.edu", "hashed-admin-password", "administrator", roles["administrator"], 1, 1),
                ("member@example.edu", "hashed-member-password", "member", roles["member"], 1, 1),
            ],
        )
        connection.commit()
    finally:
        connection.close()

    upgraded_to_head = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgraded_to_head.returncode == 0, upgraded_to_head.stderr

    connection = sqlite3.connect(database)
    try:
        assert connection.execute(
            "select role, must_change_password from users order by role"
        ).fetchall() == [("administrator", 0), ("member", 1)]
    finally:
        connection.close()


def test_downgrade_preserves_password_flag_that_existed_before_0019(tmp_path):
    database = tmp_path / "existing-password-flag.db"
    connection = sqlite3.connect(database)
    connection.execute("create table alembic_version (version_num varchar(32) not null)")
    connection.execute(
        "insert into alembic_version (version_num) values (?)",
        ("0018_account_ids_superadmin_passwords",),
    )
    connection.execute(
        "create table users (id integer primary key, must_change_password boolean not null default 0)"
    )
    connection.execute("insert into users (must_change_password) values (1)")
    connection.commit()
    connection.close()

    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    upgraded = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgraded.returncode == 0, upgraded.stderr

    downgraded = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "backend/alembic.ini",
            "downgrade",
            "0018_account_ids_superadmin_passwords",
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert downgraded.returncode == 0, downgraded.stderr

    connection = sqlite3.connect(database)
    try:
        columns = {column[1] for column in connection.execute("pragma table_info(users)")}
        assert "must_change_password" in columns
        assert connection.execute("select must_change_password from users").fetchone() == (1,)
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == (
            "0018_account_ids_superadmin_passwords"
        )
    finally:
        connection.close()


def test_member_year_migration_upgrades_a_legacy_0015_database(tmp_path):
    database = tmp_path / "legacy-members.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    upgrade_legacy = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "0015_custom_role_management"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade_legacy.returncode == 0, upgrade_legacy.stderr

    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "insert into members (slug, bs_year, full_name, position, public_contact, social_links, is_active, sort_order) "
            "values (?, ?, ?, ?, ?, ?, ?, ?)",
            ("legacy-committee-member", 2082, "Legacy Committee Member", "President", 0, "{}", 1, 0),
        )
        connection.execute("drop index if exists ix_members_bs_year_sort_order")
        connection.execute("drop index if exists ix_members_bs_year")
        connection.execute("drop index if exists uq_member_years_single_active")
        connection.execute("alter table members drop column bs_year")
        connection.execute("drop table member_years")
        connection.commit()
    finally:
        connection.close()

    upgrade_head = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade_head.returncode == 0, upgrade_head.stderr
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("select bs_year from members where slug = ?", ("legacy-committee-member",)).fetchone() == (2082,)
        assert connection.execute("select bs_year, is_active from member_years order by bs_year").fetchall() == [(2082, 0), (2083, 1)]
        assert connection.execute("select dflt_value from pragma_table_info('members') where name = 'bs_year'").fetchone()[0] == "'2083'"
        assert connection.execute("select version_num from alembic_version").fetchone()[0] == "0033_staff_session_mfa"
    finally:
        connection.close()


def test_admin_session_logout_invalidates_server_session():
    csrf_token = sign_in()

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})

    assert response.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_logout_is_idempotent_without_a_valid_session():
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "logged_out"
    assert "ccrc_session=" in response.headers["set-cookie"]

    client.cookies.set(main_module.SESSION_COOKIE, "unknown-session-token")
    unknown_response = client.post("/api/v1/auth/logout")

    assert unknown_response.status_code == 200
    assert unknown_response.json()["data"]["status"] == "logged_out"

    sign_in()
    db = TestSession()
    session = db.query(AdminSession).one()
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()

    expired_response = client.post("/api/v1/auth/logout")

    assert expired_response.status_code == 200
    assert expired_response.json()["data"]["status"] == "logged_out"
    assert client.get("/api/v1/auth/me").status_code == 401
    db = TestSession()
    assert db.query(AdminSession).count() == 0
    db.close()


def test_account_session_controls_list_only_owned_metadata_and_revoke_other_sessions():
    csrf_token = sign_in()
    initial = client.get("/api/v1/auth/sessions")
    assert initial.status_code == 200
    assert len(initial.json()["data"]) == 1
    current = initial.json()["data"][0]
    assert current["is_current"] is True
    assert set(current) == {"id", "created_at", "expires_at", "is_current"}

    second_csrf = log_in_existing("admin@example.edu")
    sessions = client.get("/api/v1/auth/sessions").json()["data"]
    assert len(sessions) == 2
    assert sum(item["is_current"] for item in sessions) == 1
    revoke = client.post("/api/v1/auth/sessions/revoke-others", headers={"X-CSRF-Token": second_csrf})
    assert revoke.status_code == 200
    assert revoke.json()["data"]["revoked"] == 1
    remaining = client.get("/api/v1/auth/sessions").json()["data"]
    assert len(remaining) == 1 and remaining[0]["is_current"] is True
    assert client.post("/api/v1/auth/sessions/revoke-others").status_code == 403


def test_account_session_revoke_is_scoped_and_can_sign_out_current_session():
    sign_in(email="first@example.edu")
    own_session_id = client.get("/api/v1/auth/sessions").json()["data"][0]["id"]
    csrf_token = sign_in(email="second@example.edu")
    assert client.delete(
        f"/api/v1/auth/sessions/{own_session_id}", headers={"X-CSRF-Token": csrf_token}
    ).status_code == 404

    own = client.get("/api/v1/auth/sessions").json()["data"][0]
    revoked = client.delete(
        f"/api/v1/auth/sessions/{own['id']}", headers={"X-CSRF-Token": csrf_token}
    )
    assert revoked.status_code == 200
    assert revoked.json()["data"]["current_session"] is True
    assert client.get("/api/v1/auth/me").status_code == 401


def test_admin_page_never_restores_a_session_and_is_not_cached():
    response = client.get("/admin/")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_notification_inbox_is_user_scoped_read_unread_and_paginated():
    csrf_token = sign_in()
    db = TestSession()
    user = db.query(User).filter_by(email="admin@example.edu").one()
    db.add_all([
        Notification(recipient=user.email, recipient_user_id=user.id, notification_type="security",
                     title="Security alert", body="A session was revoked", delivery_status="sent"),
        Notification(recipient=user.email, recipient_user_id=user.id, notification_type="system",
                     title="Announcement", body="Maintenance completed", delivery_status="sent"),
    ])
    db.commit()
    db.close()

    listed = client.get("/api/v1/notifications?limit=1")
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    notification_id = listed.json()["data"][0]["id"]
    assert listed.json()["data"][0]["read"] is False

    marked = client.post(
        f"/api/v1/notifications/{notification_id}/read",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert marked.status_code == 200
    unread = client.get("/api/v1/notifications?unread_only=true")
    assert unread.status_code == 200


def test_support_ticket_creation_owner_history_and_staff_assignment():
    created = client.post("/api/v1/support/tickets", json={
        "subject": "Cannot access event",
        "category": "technical",
        "priority": "high",
        "message": "I receive an access error when opening the event details.",
        "email": "visitor@example.edu",
    })
    assert created.status_code == 201
    reference = created.json()["data"]["reference_id"]

    db = TestSession()
    ticket = db.query(SupportTicket).filter_by(reference_id=reference).one()
    assert ticket.owner_user_id is None
    assert db.query(SupportTicketMessage).filter_by(ticket_id=ticket.id).count() == 1
    db.close()

    sign_in(email="unrelated-member@example.edu", role="member")
    denied = client.get(f"/api/v1/support/tickets/{reference}")
    assert denied.status_code == 404

    csrf_token = sign_in(role="super_administrator")
    staff_list = client.get("/api/v1/support/tickets")
    assert staff_list.status_code == 200
    assert staff_list.json()["data"][0]["owner_email"] == "visitor@example.edu"
    staff_detail = client.get(f"/api/v1/support/tickets/{reference}")
    assert staff_detail.status_code == 200
    assert staff_detail.json()["data"]["owner_user_id"] is None
    assert staff_detail.json()["data"]["owner_email"] == "visitor@example.edu"
    updated = client.patch(
        f"/api/v1/support/tickets/{reference}",
        json={"status": "in_progress", "priority": "urgent"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["status"] == "in_progress"


def test_support_ticket_accepts_email_without_verification_code():
    response = client.post("/api/v1/support/tickets", json={
        "subject": "Cannot access event",
        "category": "technical",
        "message": "I receive an access error when opening the event details.",
        "email": "visitor@example.edu",
    })
    assert response.status_code == 201


def test_support_ticket_creation_is_rate_limited_by_ip():
    payload = {
        "subject": "Visitor support",
        "category": "other",
        "priority": "normal",
        "message": "Please contact me about the club activities.",
    }
    for _ in range(10):
        response = client.post("/api/v1/support/tickets", json=payload)
        assert response.status_code == 201

    limited = client.post("/api/v1/support/tickets", json=payload)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0


def test_audit_chain_verification_accepts_new_activity_and_detects_modification():
    csrf_token = sign_in(role="super_administrator")
    verify = client.get("/api/v1/admin/audit/verify", headers={"X-CSRF-Token": csrf_token})
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is True, verify.json()

    db = TestSession()
    record = db.query(ActivityLog).order_by(ActivityLog.id.asc()).first()
    assert record is not None
    record.action = "tampered_action"
    db.commit()
    db.close()

    verify = client.get("/api/v1/admin/audit/verify", headers={"X-CSRF-Token": csrf_token})
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is False


def test_super_admin_login_requires_mfa_and_reauthenticates_legacy_sessions():
    db = TestSession()
    role = db.query(Role).filter_by(name="super_administrator").one()
    user = User(
        email=None,
        login_id="001",
        password_hash=PasswordHasher().hash("Password-Only-Login-2026!"),
        role="super_administrator",
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    user_id = user.id
    db.close()

    login = client.post("/api/v1/auth/login", json={
        "login_id": "001",
        "password": "Password-Only-Login-2026!",
    })
    assert login.status_code == 200
    challenge = login.json()["data"]
    assert challenge["mfa_required"] is True
    assert challenge["setup_required"] is True
    assert "ccrc_session" not in login.cookies
    session = complete_login(login)
    data = session.json()["data"]
    assert data["user"]["role"] == "super_administrator"
    assert data["csrf_token"]
    assert "email_otp_required" not in data
    assert client.cookies.get(main_module.SESSION_COOKIE)
    assert client.get("/api/v1/auth/me").status_code == 200
    db = TestSession()
    assert db.query(AdminSession).filter_by(user_id=user_id).one().mfa_verified_at is not None
    db.close()
    assert client.post("/api/v1/auth/email-otp/verify-admin-login", json={}).status_code == 404
    assert client.post("/api/v1/auth/email-otp/resend-admin-login", json={}).status_code == 404

    client.cookies.clear()
    db = TestSession()
    role = db.query(Role).filter_by(name="super_administrator").one()
    db.add(User(
        email="optional-recovery@example.edu",
        login_id="recovery-user-id",
        password_hash=PasswordHasher().hash("Password-Only-Login-2026!"),
        role="super_administrator",
        role_id=role.id,
        is_active=True,
    ))
    db.commit()
    db.close()
    email_login = client.post("/api/v1/auth/login", json={
        "login_id": "optional-recovery@example.edu",
        "password": "Password-Only-Login-2026!",
    })
    assert email_login.status_code == 401
    id_login = client.post("/api/v1/auth/login", json={
        "login_id": "recovery-user-id",
        "password": "Password-Only-Login-2026!",
    })
    assert id_login.status_code == 200

    client.cookies.clear()
    db = TestSession()
    legacy_token = main_module.secrets.token_urlsafe(48)
    db.add(AdminSession(
        token_hash=main_module._digest(legacy_token),
        csrf_hash=main_module._digest("legacy-csrf-token"),
        user_id=user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    ))
    db.commit()
    db.close()
    client.cookies.set(main_module.SESSION_COOKIE, legacy_token)
    assert client.get("/api/v1/auth/me").status_code == 401
    db = TestSession()
    assert db.query(AdminSession).filter_by(token_hash=main_module._digest(legacy_token)).count() == 0
    db.close()


def test_admin_shell_requires_login_and_uses_session_invalidation():
    response = client.get("/admin/")
    assert 'id="login-id" name="login_id"' in response.text
    assert "Logout" in response.text

    script = client.get("/admin/admin.js")
    assert script.status_code == 200
    assert "await invalidateExistingSession()" in script.text
    assert "apiRequest('/api/v1/auth/me')" not in script.text


def test_site_content_crud_is_admin_protected_and_publication_aware():
    assert client.get("/api/v1/admin/site-content").status_code == 401
    csrf_token = sign_in()
    payload = {
        "section": "home",
        "content_type": "notice",
        "title": "Community update",
        "body": "A published update for visitors.",
        "image_url": None,
        "sort_order": 10,
        "is_published": False,
    }

    assert client.get("/api/v1/admin/site-content").status_code == 200
    assert client.get("/api/v1/site-content?section=home").json()["data"] == []

    created = client.post(
        "/api/v1/admin/site-content",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )
    assert created.status_code == 201
    slug = created.json()["data"]["slug"]
    assert client.get("/api/v1/site-content?section=home").json()["data"] == []

    payload["is_published"] = True
    updated = client.put(
        f"/api/v1/admin/site-content/{slug}",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )
    assert updated.status_code == 200
    assert client.get("/api/v1/site-content?section=home").json()["data"][0]["title"] == "Community update"

    deleted = client.delete(
        f"/api/v1/admin/site-content/{slug}",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert deleted.status_code == 200
    assert client.get("/api/v1/site-content?section=home").json()["data"] == []


def test_homepage_hero_site_content_is_publishable():
    csrf_token = sign_in()
    response = client.post(
        "/api/v1/admin/site-content",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "section": "home",
            "content_type": "hero",
            "title": "Homepage managed hero",
            "body": "Updated introduction",
            "image_url": "/assets/homepage-hero.webp",
            "sort_order": 0,
            "is_published": True,
        },
    )

    assert response.status_code == 201
    published = client.get("/api/v1/site-content?section=home").json()["data"]
    assert published[0]["content_type"] == "hero"
    assert published[0]["title"] == "Homepage managed hero"
    assert published[0]["image_url"] == "/assets/homepage-hero.webp"

    invalid_placement = client.post(
        "/api/v1/admin/site-content",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "section": "about",
            "content_type": "hero",
            "title": "Misplaced hero",
            "body": "This must be rejected.",
            "is_published": True,
        },
    )
    assert invalid_placement.status_code == 422
    assert client.get("/api/v1/site-content?section=about").json()["data"] == []


def test_site_content_mutations_require_authenticated_admin_role():
    csrf_token = sign_in(role="viewer")
    response = client.post(
        "/api/v1/admin/site-content",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "section": "home",
            "content_type": "notice",
            "title": "Unauthorized content",
            "body": "Must not be added.",
            "is_published": True,
        },
    )
    assert response.status_code == 403


def test_viewer_cannot_read_unpublished_site_content():
    db = TestSession()
    db.add(SiteContent(
        slug="private-draft",
        section="home",
        content_type="notice",
        title="Private draft",
        body="This is not public yet.",
        is_published=False,
    ))
    db.commit()
    db.close()
    sign_in(role="viewer")

    response = client.get("/api/v1/admin/site-content")

    assert response.status_code == 200
    assert response.json()["data"] == []


def test_only_super_administrators_can_manage_user_accounts():
    csrf_token = sign_in(role="administrator")
    response = client.post(
        "/api/v1/admin/users",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "New Viewer",
            "login_id": "newviewer",
            "role": "administrator",
            "permanent_password": "Permanent-Password-123",
        },
    )

    assert response.status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403


def test_super_administrator_hard_deletion_revokes_auth_and_preserves_history():
    csrf_token = sign_in(email="superadmin@example.edu", role="super_administrator")
    db = TestSession()
    super_administrator = db.query(User).filter_by(email="superadmin@example.edu").one()
    super_administrator_id = super_administrator.id
    db.close()

    for role_name in ("administrator", "bod_member", "executive_member"):
        db = TestSession()
        role = db.query(Role).filter_by(name=role_name).one()
        account = User(
            email=f"deleted.{role_name}@example.edu",
            login_id=f"deleted.{role_name}",
            password_hash=PasswordHasher().hash("test-password-at-least-12"),
            role=role_name,
            role_id=role.id,
        )
        db.add(account)
        db.flush()
        account_id = account.id
        db.add(ActivityLog(
            user_id=account_id,
            action="historical_action",
            entity_type="test",
            entity_reference=f"retained-{role_name}",
        ))
        db.add(PasswordResetToken(
            user_id=account_id,
            token_hash=main_module._digest(f"reset-{account_id}"),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        ))
        if role_name == "executive_member":
            event = Event(
                slug="hard-delete-executive-event",
                title="Executive assignment test",
                description="Test event",
                starts_at=datetime.now(timezone.utc),
                location="Test venue",
                status="draft",
                approval_status="not_required",
            )
            db.add(event)
            db.flush()
            db.add(EventAssignment(user_id=account_id, event_id=event.id, assigned_by=account_id))
            db.flush()
            db.add(EventTask(
                event_id=event.id,
                assignee_id=account_id,
                created_by=account_id,
                title="Test assigned task",
            ))
        db.commit()
        account_login_id = account.login_id
        db.close()

        account_client = TestClient(app)
        login_windows.clear()
        login = complete_login(account_client.post(
            "/api/v1/auth/login",
            json={"login_id": account_login_id, "password": "test-password-at-least-12"},
        ), account_client)
        assert login.status_code == 200
        assert account_client.get("/api/v1/auth/me").status_code == 200

        response = client.delete(
            f"/api/v1/admin/users/{account_id}",
            headers={"X-CSRF-Token": csrf_token},
        )

        assert response.status_code == 200
        assert response.json()["data"]["deleted"] is True
        assert account_client.get("/api/v1/auth/me").status_code == 401
        assert client.put(
            f"/api/v1/admin/users/{account_id}",
            headers={"X-CSRF-Token": csrf_token},
            json={"role": role_name, "is_active": True},
        ).status_code == 404
        assert client.post(
            f"/api/v1/admin/users/{account_id}/send-password-link",
            headers={"X-CSRF-Token": csrf_token},
        ).status_code == 410
        login_windows.clear()
        assert account_client.post(
            "/api/v1/auth/login",
            json={"login_id": account_login_id, "password": "test-password-at-least-12"},
        ).status_code == 401

        db = TestSession()
        db.expire_all()
        deleted_account = db.get(User, account_id)
        assert deleted_account is None
        assert db.query(AdminSession).filter_by(user_id=account_id).count() == 0
        assert db.query(PasswordResetToken).filter_by(user_id=account_id).count() == 0
        historical_action = db.query(ActivityLog).filter_by(
            action="historical_action",
            entity_reference=f"retained-{role_name}",
        ).one()
        assert historical_action.user_id is None
        if role_name == "executive_member":
            assert db.query(EventAssignment).filter_by(user_id=account_id).count() == 0
            assert db.query(EventTask).filter_by(assignee_id=account_id).count() == 0
        audit = db.query(ActivityLog).filter_by(
            user_id=super_administrator_id,
            action="delete_account",
            entity_reference=f"{account_id}:{role_name}",
        ).one()
        assert audit.created_at is not None
        db.close()
        listed = client.get("/api/v1/admin/users").json()["data"]
        assert all(item["id"] != account_id for item in listed)
        account_client.close()


def test_only_super_administrator_can_delete_eligible_accounts_and_self_delete_is_blocked():
    db = TestSession()
    role = db.query(Role).filter_by(name="executive_member").one()
    target = User(
        email="protected.executive@example.edu",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="executive_member",
        role_id=role.id,
    )
    db.add(target)
    db.commit()
    target_id = target.id
    db.close()

    for role_name in ("administrator", "bod_member", "executive_member"):
        csrf_token = sign_in(email=f"denier.{role_name}@example.edu", role=role_name)
        denied = client.delete(f"/api/v1/admin/users/{target_id}", headers={"X-CSRF-Token": csrf_token})
        assert denied.status_code == 403

    csrf_token = sign_in(email="superadmin@example.edu", role="super_administrator")
    db = TestSession()
    super_administrator_id = db.query(User).filter_by(email="superadmin@example.edu").one().id
    db.close()
    self_delete = client.delete(
        f"/api/v1/admin/users/{super_administrator_id}",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert self_delete.status_code == 409

    db = TestSession()
    target = db.get(User, target_id)
    assert target is not None and target.deleted_at is None and target.is_active is True
    db.close()


def test_protected_request_rechecks_account_status_even_if_session_row_remains():
    sign_in(role="administrator")
    db = TestSession()
    account = db.query(User).filter_by(email="admin@example.edu").one()
    account.is_active = False
    account.deleted_at = datetime.now(timezone.utc)
    db.commit()
    account_id = account.id
    db.close()

    assert client.get("/api/v1/auth/me").status_code == 401

    db = TestSession()
    assert db.query(AdminSession).filter_by(user_id=account_id).count() == 1
    db.close()


def test_only_super_administrator_can_use_recovery_and_lower_role_password_changes_are_blocked(monkeypatch):
    sign_in(email="superadmin@example.edu", role="super_administrator")
    sent_tokens = []
    deliveries = iter([False, True])
    monkeypatch.setattr(
        main_module,
        "notify_password_reset",
        lambda email, token: sent_tokens.append(token) or next(deliveries),
    )
    lower_role = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "staff@example.edu"},
    )
    assert lower_role.status_code == 202
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    lower_account = User(
        email="staff@example.edu",
        login_id="staff",
        password_hash=PasswordHasher().hash("Original-Staff-Password-2026!"),
        role="administrator",
        role_id=admin_role.id,
    )
    db.add(lower_account)
    db.commit()
    lower_user_id = lower_account.id
    db.close()

    lower_role = client.post("/api/v1/auth/forgot-password", json={"email": "staff@example.edu"})
    assert lower_role.status_code == 202
    assert sent_tokens == []

    first = client.post("/api/v1/auth/forgot-password", json={"email": "superadmin@example.edu"})
    assert first.status_code == 202
    main_module.password_reset_windows.clear()
    retry = client.post("/api/v1/auth/forgot-password", json={"email": "superadmin@example.edu"})
    assert retry.status_code == 202
    assert len(sent_tokens) == 2

    db = TestSession()
    super_user = db.query(User).filter_by(email="superadmin@example.edu").one()
    super_user_id = super_user.id
    tokens = db.query(PasswordResetToken).filter_by(user_id=super_user_id).order_by(PasswordResetToken.id).all()
    assert len(tokens) == 2
    assert tokens[0].used_at is not None
    assert tokens[1].used_at is None
    assert tokens[1].token_hash == main_module._digest(sent_tokens[-1])
    db.close()

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": sent_tokens[-1], "new_password": "Recovered-Super-Password-2026!"},
    )
    assert reset.status_code == 200
    db = TestSession()
    super_user = db.get(User, super_user_id)
    assert PasswordHasher().verify(super_user.password_hash, "Recovered-Super-Password-2026!")
    db.close()

    lower_client = TestClient(app)
    lower_login = complete_login(lower_client.post(
        "/api/v1/auth/login",
        json={"login_id": "staff", "password": "Original-Staff-Password-2026!"},
    ), lower_client)
    assert lower_login.status_code == 200
    csrf_token = lower_login.json()["data"]["csrf_token"]
    change = lower_client.post(
        "/api/v1/auth/change-password",
        headers={"X-CSRF-Token": csrf_token},
        json={"current_password": "Original-Staff-Password-2026!", "new_password": "New-Staff-Password-2026!"},
    )
    assert change.status_code == 403

    db = TestSession()
    direct_token = "legacy-lower-role-reset-token-that-is-long-enough-123456"
    db.add(PasswordResetToken(
        user_id=lower_user_id,
        token_hash=main_module._digest(direct_token),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    ))
    db.commit()
    db.close()
    blocked_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": direct_token, "new_password": "Blocked-Staff-Password-2026!"},
    )
    assert blocked_reset.status_code == 403


def test_super_administrator_cannot_deactivate_or_change_own_account():
    csrf_token = sign_in(role="super_administrator")
    db = TestSession()
    user = db.query(User).filter_by(email="admin@example.edu").one()
    user_id = user.id
    db.close()

    response = client.put(
        f"/api/v1/admin/users/{user_id}",
        headers={"X-CSRF-Token": csrf_token},
        json={"role": "administrator", "is_active": True},
    )

    assert response.status_code == 409


def test_account_role_change_revokes_existing_sessions():
    csrf_token = sign_in(role="super_administrator")
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    target = User(
        email="member.admin@example.edu",
        login_id="member.admin",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role="administrator",
        role_id=admin_role.id,
        must_change_password=True,
    )
    db.add(target)
    db.commit()
    target_id = target.id
    db.close()

    target_client = TestClient(app)
    login_response = complete_login(target_client.post(
        "/api/v1/auth/login",
        json={"login_id": "member.admin", "password": "test-password-at-least-12"},
    ), target_client)
    assert login_response.status_code == 200
    assert target_client.get("/api/v1/auth/me").status_code == 200

    response = client.put(
        f"/api/v1/admin/users/{target_id}",
        headers={"X-CSRF-Token": csrf_token},
        json={"role": "viewer", "is_active": True},
    )

    assert response.status_code == 200
    assert response.json()["data"]["role"] == "viewer"
    assert response.json()["data"]["must_change_password"] is False
    assert target_client.get("/api/v1/auth/me").status_code == 401
    target_client.close()


def test_application_submission_generates_reference_and_status_is_public_safe():
    email = "student@example.edu"
    response = client.post(
        "/api/v1/applications",
        json={
            "full_name": "Test Applicant",
            "email": email,
            "phone": "+977 9800000000",
            "privacy_agreement": True,
        },
    )

    assert response.status_code == 201
    reference = response.json()["data"]["application_id"]
    assert reference.startswith("CCRC-")
    assert len(reference.removeprefix("CCRC-")) == 32
    status_response = client.get(f"/api/v1/applications/{reference}/status")
    assert status_response.status_code == 200
    assert status_response.json() == {"data": {"application_id": reference, "status": "pending"}}
    assert status_response.headers["cache-control"] == "no-store"
    assert "email" not in status_response.text
    db = TestSession()
    notification = db.query(Notification).filter_by(reference_id=reference, notification_type="membership_application").one()
    assert notification.delivery_status in {"sent", "failed"}
    assert notification.recipient == "student@example.edu"
    db.close()


def test_admin_can_delete_application_and_status_history_with_audit_record():
    csrf_token = sign_in()
    application_id = "CCRC-DELETE-TEST"
    db = TestSession()
    application = MembershipApplication(
        application_id=application_id,
        full_name="Test Applicant",
        email="applicant@example.edu",
        status="pending",
    )
    db.add(application)
    db.flush()
    db.add(ApplicationStatusHistory(application_id=application.id, old_status=None, new_status="pending"))
    db.commit()
    db.close()

    response = client.delete(
        f"/api/v1/admin/applications/{application_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"application_id": application_id, "deleted": True}
    assert client.get(f"/api/v1/applications/{application_id}/status").status_code == 404
    db = TestSession()
    assert db.query(MembershipApplication).filter_by(application_id=application_id).count() == 0
    assert db.query(ApplicationStatusHistory).count() == 0
    assert db.query(ActivityLog).filter_by(
        action="delete_application",
        entity_type="membership_application",
        entity_reference=application_id,
    ).count() == 1
    db.close()


def test_application_deletion_requires_csrf_and_manage_permission():
    admin_csrf = sign_in()
    application_id = "CCRC-DELETE-AUTH-TEST"
    db = TestSession()
    db.add(MembershipApplication(
        application_id=application_id,
        full_name="Test Applicant",
        email="applicant@example.edu",
        status="pending",
    ))
    db.commit()
    db.close()

    path = f"/api/v1/admin/applications/{application_id}"
    assert client.delete(path).status_code == 403

    bod_csrf = sign_in(email="bod@example.edu", role="bod_member")
    assert client.delete(path, headers={"X-CSRF-Token": bod_csrf}).status_code == 403
    db = TestSession()
    assert db.query(MembershipApplication).filter_by(application_id=application_id).count() == 1
    db.close()


def test_application_status_lookup_is_rate_limited():
    email = "student@example.edu"
    response = client.post(
        "/api/v1/applications",
        json={"full_name": "Test Applicant", "email": email, "privacy_agreement": True},
    )
    reference = response.json()["data"]["application_id"]

    statuses = [client.get(f"/api/v1/applications/{reference}/status").status_code for _ in range(11)]

    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429


def test_health_check_reports_database_readiness():
    assert client.get("/api/v1/health").json()["data"]["database"] == "ok"


    def unavailable_db():
        class UnavailableDatabase:
            @staticmethod
            def execute(_statement):
                raise SQLAlchemyError("database is unavailable")

        yield UnavailableDatabase()

    app.dependency_overrides[main_module.get_db] = unavailable_db
    try:
        response = TestClient(app).get("/api/v1/health")
    finally:
        app.dependency_overrides[main_module.get_db] = override_get_db

    assert response.status_code == 503
    assert response.json()["detail"] == "Service temporarily unavailable"


def test_production_readiness_rejects_an_expired_worker_heartbeat(monkeypatch):
    class CacheWithoutWorker:
        def ping(self):
            return True

        def ttl(self, key):
            assert key == "ccrc:background-worker:heartbeat"
            return -2

    monkeypatch.setattr(main_module, "ENVIRONMENT", "production")
    monkeypatch.setattr(main_module, "rate_limit_redis", CacheWithoutWorker())

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "Background worker is unavailable"


def test_production_readiness_accepts_a_fresh_worker_heartbeat(monkeypatch):
    class CacheWithWorker:
        def ping(self):
            return True

        def ttl(self, key):
            assert key == "ccrc:background-worker:heartbeat"
            return 15

    monkeypatch.setattr(main_module, "ENVIRONMENT", "production")
    monkeypatch.setattr(main_module, "rate_limit_redis", CacheWithWorker())

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["data"]["worker"]["status"] == "ok"


def test_liveness_is_independent_of_dependencies_and_metrics_endpoint_is_scrapeable():
    def unavailable_db():
        class UnavailableDatabase:
            @staticmethod
            def execute(_statement):
                raise SQLAlchemyError("database is unavailable")

        yield UnavailableDatabase()

    app.dependency_overrides[main_module.get_db] = unavailable_db
    try:
        live_response = client.get("/api/v1/health/live")
        ready_response = client.get("/api/v1/health/ready")
        metrics_response = client.get("/metrics")
    finally:
        app.dependency_overrides[main_module.get_db] = override_get_db

    assert live_response.status_code == 200
    assert ready_response.status_code == 503
    assert metrics_response.status_code == 200
    assert metrics_response.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert 'ccrc_http_requests_total{method="GET",route="/api/v1/health/live",status="200"}' in metrics_response.text
    assert "/metrics\"" not in metrics_response.text


def test_production_html_has_csp_and_metrics_require_a_token(monkeypatch):
    monkeypatch.setattr(main_module, "ENVIRONMENT", "production")
    monkeypatch.delenv("METRICS_TOKEN", raising=False)

    with TestClient(app, base_url="https://testserver") as secure_client:
        homepage_response = secure_client.get("/")
        assert homepage_response.status_code == 200
        assert "default-src 'self'" in homepage_response.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in homepage_response.headers["content-security-policy"]
        assert secure_client.get("/metrics").status_code == 404

        monkeypatch.setenv("METRICS_TOKEN", "test-metrics-token")
        assert secure_client.get(
            "/metrics",
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code == 404
        protected_metrics = secure_client.get(
            "/metrics",
            headers={"Authorization": "Bearer test-metrics-token"},
        )
        assert protected_metrics.status_code == 200
        assert protected_metrics.headers["cache-control"] == "no-store"


def test_production_rejects_http_api_requests_but_keeps_health_check(monkeypatch):
    monkeypatch.setattr(main_module, "ENVIRONMENT", "production")

    class CacheWithWorker:
        def ping(self):
            return True

        def ttl(self, key):
            assert key == "ccrc:background-worker:heartbeat"
            return 15

    monkeypatch.setattr(main_module, "rate_limit_redis", CacheWithWorker())

    assert client.get("/api/v1/events").status_code == 426
    assert client.get("/api/v1/health").status_code == 200


def test_production_startup_rejects_missing_or_development_secret():
    for secret in (
        None,
        "development-only-change-before-deployment",
        "local-development-secret-change-before-deployment",
    ):
        environment = os.environ.copy()
        environment["ENVIRONMENT"] = "production"
        environment["COOKIE_SECURE"] = "true"
        environment["CORS_ORIGINS"] = "https://www.ccrc.university.edu"
        if secret is None:
            environment.pop("SECRET_KEY", None)
        else:
            environment["SECRET_KEY"] = secret

        result = subprocess.run(
            [sys.executable, "-c", "import backend.app.main"],
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode != 0
        assert "Production requires an explicit, unique SECRET_KEY" in result.stderr

    environment = os.environ.copy()
    environment["ENVIRONMENT"] = "production"
    environment["COOKIE_SECURE"] = "true"
    environment["CORS_ORIGINS"] = "https://www.ccrc.university.edu"
    environment["SECRET_KEY"] = "valid-production-test-key-" + ("x" * 48)
    environment["DATABASE_URL"] = "postgresql+psycopg://user:password@database:5432/ccrc_ebs"
    environment["REDIS_URL"] = "redis://cache:6379/0"
    environment["ALLOWED_HOSTS"] = "localhost,127.0.0.1,ccrc.university.edu"
    environment["PUBLIC_BASE_URL"] = "https://ccrc.university.edu"
    environment["SMTP_HOST"] = "mail.ccrc-university.edu"
    environment["SMTP_PORT"] = "587"
    environment["SMTP_USERNAME"] = "mailer"
    environment["SMTP_PASSWORD"] = "production-test-password"
    environment["EMAIL_FROM"] = "CCRC EBS <noreply@ccrc-university.edu>"
    result = subprocess.run(
        [sys.executable, "-c", "import backend.app.main"],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_production_startup_rejects_missing_mail_delivery_configuration():
    environment = os.environ.copy()
    environment.update(
        ENVIRONMENT="production",
        COOKIE_SECURE="true",
        CORS_ORIGINS="https://www.ccrc.university.edu",
        SECRET_KEY="valid-production-test-key-" + ("x" * 48),
        DATABASE_URL="postgresql+psycopg://user:password@database:5432/ccrc_ebs",
        REDIS_URL="redis://cache:6379/0",
        ALLOWED_HOSTS="localhost,127.0.0.1,ccrc.university.edu",
        PUBLIC_BASE_URL="https://ccrc.university.edu",
        SMTP_HOST="",
        SMTP_PORT="587",
        SMTP_USERNAME="",
        SMTP_PASSWORD="",
        EMAIL_FROM="",
    )
    result = subprocess.run(
        [sys.executable, "-c", "import backend.app.main"],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Production requires a real SMTP_HOST and valid EMAIL_FROM" in result.stderr


def test_production_startup_disables_api_schema_docs():
    environment = os.environ.copy()
    environment.update(
        ENVIRONMENT="production",
        COOKIE_SECURE="true",
        CORS_ORIGINS="https://www.ccrc.university.edu",
        SECRET_KEY="valid-production-test-key-" + ("x" * 48),
        DATABASE_URL="postgresql+psycopg://user:password@database:5432/ccrc_ebs",
        REDIS_URL="redis://cache:6379/0",
        ALLOWED_HOSTS="localhost,127.0.0.1,ccrc.university.edu",
        PUBLIC_BASE_URL="https://ccrc.university.edu",
        SMTP_HOST="mail.ccrc-university.edu",
        SMTP_PORT="587",
        SMTP_USERNAME="mailer",
        SMTP_PASSWORD="production-test-password",
        EMAIL_FROM="CCRC EBS <noreply@ccrc-university.edu>",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from backend.app.main import app; assert app.docs_url is None; assert app.redoc_url is None; assert app.openapi_url is None",
        ],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_nginx_proxy_passes_trusted_tls_scheme_and_uses_fastapi_port():
    nginx_config = (Path(__file__).resolve().parents[2] / "infrastructure" / "nginx" / "default.conf").read_text(
        encoding="utf-8"
    )
    assert "upstream api_backend" in nginx_config
    assert "keepalive 16;" in nginx_config
    assert "proxy_connect_timeout 3s;" in nginx_config
    assert "client_max_body_size 1m;" in nginx_config
    assert "client_body_timeout 120s;" in nginx_config
    assert "client_header_timeout 15s;" in nginx_config
    assert "proxy_read_timeout 120s;" in nginx_config
    assert "proxy_send_timeout 120s;" in nginx_config
    assert "location = /api/v1/admin/public-homepage/media {" in nginx_config
    assert "location = /api/v1/admin/gallery/uploads {" in nginx_config
    assert "location ~ ^/api/v1/admin/gallery/[^/]+/(image|media)$ {" in nginx_config
    assert "client_max_body_size 256m;" in nginx_config

    proxy_locations = (
        "location /api/ {",
        "location = /robots.txt {",
        "location = /sitemap.xml {",
        "location /media/ {",
        "location /docs {",
        "location /openapi.json {",
    )
    for location in proxy_locations:
        route_config = nginx_config.split(location, 1)[1].split("}", 1)[0]
        assert "proxy_set_header X-Forwarded-Proto $http_x_forwarded_proto;" in route_config
    api_config = nginx_config.split("location /api/ {", 1)[1].split("}", 1)[0]
    assert "proxy_request_buffering off;" in api_config

    for route in ("robots.txt", "sitemap.xml"):
        location = f"location = /{route} {{"
        route_config = nginx_config.split(location, 1)[1].split("}", 1)[0]
        assert "proxy_pass http://api_backend;" in route_config

    assert "location = /metrics" not in nginx_config


def test_compose_limits_forwarded_header_trust_to_the_nginx_container():
    project_root = Path(__file__).resolve().parents[2]
    compose = yaml.safe_load((project_root / "docker-compose.yml").read_text(encoding="utf-8"))
    dockerfile = (project_root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    expected_proxy_ip = "${NGINX_PROXY_IP:-172.30.0.4}"

    assert compose["services"]["nginx"]["networks"]["ccrc_internal"]["ipv4_address"] == expected_proxy_ip
    assert compose["services"]["api"]["environment"]["FORWARDED_ALLOW_IPS"] == expected_proxy_ip
    assert '--forwarded-allow-ips=\\"${FORWARDED_ALLOW_IPS:-172.30.0.4}\\"' in dockerfile
    assert "--forwarded-allow-ips='*'" not in dockerfile


def test_production_startup_rejects_sqlite_database():
    environment = os.environ.copy()
    environment.update(
        ENVIRONMENT="production",
        COOKIE_SECURE="true",
        CORS_ORIGINS="https://www.ccrc.university.edu",
        SECRET_KEY="valid-production-test-key-" + ("x" * 48),
        DATABASE_URL="sqlite:///./ccrc_ebs.db",
        REDIS_URL="redis://cache:6379/0",
        ALLOWED_HOSTS="localhost,127.0.0.1,ccrc.university.edu",
        PUBLIC_BASE_URL="https://ccrc.university.edu",
    )
    result = subprocess.run(
        [sys.executable, "-c", "import backend.app.main"],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Production requires PostgreSQL" in result.stderr


def test_unknown_environment_fails_startup():
    environment = os.environ.copy()
    environment["ENVIRONMENT"] = "prod"
    result = subprocess.run(
        [sys.executable, "-c", "import backend.app.main"],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "ENVIRONMENT must be either development or production" in result.stderr


def test_application_requires_privacy_consent_and_valid_email():
    response = client.post(
        "/api/v1/applications",
        json={"full_name": "Applicant Name", "email": "bad-email", "privacy_agreement": False},
    )

    assert response.status_code == 422


def test_contact_message_is_stored_and_returns_reference():
    response = post_contact(
        json={
            "full_name": "Test Sender",
            "email": "  Sender@Example.EDU  ",
            "subject": "Question",
            "message": "Please contact me.",
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["reference_id"].startswith("MSG-")
    db = TestSession()
    try:
        stored = db.query(ContactMessage).one()
        assert stored.email == "sender@example.edu"
    finally:
        db.close()


def test_contact_rejects_invalid_and_gibberish_fields_without_storage():
    invalid_email = post_contact(json={
        "full_name": "Test Sender", "email": "not-an-email", "subject": "Question",
        "message": "Please contact me about the society.",
    })
    assert invalid_email.status_code == 422
    spam = post_contact(json={
        "full_name": "aaaaaaaaaaaa", "email": "sender@example.edu", "subject": "Question",
        "message": "asdfasdfasdfasdfasdfasdf",
    })
    assert spam.status_code == 422
    assert "MSG-" not in spam.text
    db = TestSession()
    try:
        assert db.query(ContactMessage).count() == 0
    finally:
        db.close()


def test_contact_accepts_message_without_email_verification():
    fields = {
        "full_name": "Test Sender",
        "email": "sender@example.edu",
        "subject": "Question",
        "message": "Please contact me about the society.",
        "website": "",
        "submit_token": main_module._make_contact_challenge(int(main_module.time.time()) - 4),
    }
    response = post_contact(fields)
    assert response.status_code == 201, response.text
    assert response.json()["data"]["status"] == "stored"
    db = TestSession()
    try:
        assert db.query(ContactMessage).count() == 1
    finally:
        db.close()


def test_contact_rejects_honeypot_and_too_fast_submissions_without_storage():
    valid_fields = {
        "full_name": "Test Sender", "email": "sender@example.edu", "subject": "Question",
        "message": "Please contact me about the society.",
    }
    honeypot = client.post("/api/v1/contact", json={
        **valid_fields, "website": "promo-link", "submit_token": main_module._make_contact_challenge(int(main_module.time.time()) - 4),
    })
    too_fast = client.post("/api/v1/contact", json={
        **valid_fields, "website": "", "submit_token": main_module._make_contact_challenge(),
    })
    assert honeypot.status_code == 400
    assert too_fast.status_code == 400
    db = TestSession()
    try:
        assert db.query(ContactMessage).count() == 0
    finally:
        db.close()


def test_contact_email_domain_rejection_is_a_field_error(monkeypatch):
    def reject_domain(_value):
        raise email_validation_module.EmailDomainError("Please enter a valid email address.")

    monkeypatch.setattr(main_module, "validate_contact_email", reject_domain)
    response = client.post("/api/v1/contact", json={
        "full_name": "Test Sender", "email": "sender@fake.example", "subject": "Question",
        "message": "Please contact me about the society.", "website": "",
        "submit_token": main_module._make_contact_challenge(int(main_module.time.time()) - 4),
    })
    assert response.status_code == 422
    assert response.json()["detail"] == {"field": "email", "message": "Please enter a valid email address."}
    db = TestSession()
    try:
        assert db.query(ContactMessage).count() == 0
    finally:
        db.close()


def test_contact_rate_limit_returns_429_without_storing_ninth_message():
    responses = [post_contact(json={
        "full_name": "Test Sender", "email": "sender@example.edu", "subject": "Question",
        "message": "Please contact me about the society.",
    }) for _ in range(9)]
    assert [response.status_code for response in responses].count(201) == 8
    assert responses[-1].status_code == 429
    db = TestSession()
    try:
        assert db.query(ContactMessage).count() == 8
    finally:
        db.close()


def test_smtp_configuration_failure_does_not_reverse_contact_storage(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_PORT", "not-a-port")
    monkeypatch.setenv("EMAIL_FROM", "noreply@example.edu")
    response = post_contact(
        json={
            "full_name": "Test Sender",
            "email": "sender@example.edu",
            "subject": "Question",
            "message": "Please contact me.",
        },
    )
    assert response.status_code == 201
    assert response.json()["data"]["status"] == "stored"


def test_admin_can_reply_to_contact_messages_and_replies_are_saved(monkeypatch):
    contact = post_contact(
        json={
            "full_name": "Test Sender",
            "email": "sender@example.edu",
            "subject": "Question",
            "message": "Could you share more information?",
        },
    ).json()["data"]
    sent = []
    monkeypatch.setattr(
        main_module,
        "notify_contact_reply",
        lambda recipient, reference_id, subject, reply_body: sent.append((recipient, reference_id, subject, reply_body)) or [(recipient, True)],
        raising=False,
    )
    csrf_token = sign_in()

    reply = client.post(
        f"/api/v1/admin/messages/{contact['reference_id']}/replies",
        headers={"X-CSRF-Token": csrf_token},
        json={"body": "Thank you for reaching out. We will follow up shortly."},
    )

    assert reply.status_code == 201
    assert reply.json()["data"]["status"] == "replied"
    assert reply.json()["data"]["reply"]["created_at"]
    assert sent == [(
        "sender@example.edu",
        contact["reference_id"],
        "Question",
        "Thank you for reaching out. We will follow up shortly.",
    )]
    messages = client.get("/api/v1/admin/messages").json()["data"]
    assert messages[0]["status"] == "replied"
    assert messages[0]["replies"][0]["body"] == "Thank you for reaching out. We will follow up shortly."


def test_admin_can_delete_contact_message_replies_and_audit_record():
    csrf_token = sign_in()
    db = TestSession()
    contact = ContactMessage(
        reference_id="MSG-DELETE-TEST",
        full_name="Test Sender",
        email="sender@example.edu",
        subject="Question",
        message="Please contact me.",
    )
    db.add(contact)
    db.flush()
    db.add(ContactReply(message_id=contact.id, body="Previous reply"))
    reference_id = contact.reference_id
    db.commit()
    db.close()

    response = client.delete(
        f"/api/v1/admin/messages/{reference_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"reference_id": reference_id, "deleted": True}
    db = TestSession()
    assert db.query(ContactMessage).filter_by(reference_id=reference_id).count() == 0
    assert db.query(ContactReply).count() == 0
    assert db.query(ActivityLog).filter_by(
        action="delete_contact_message",
        entity_type="contact_message",
        entity_reference=reference_id,
    ).count() == 1
    db.close()


def test_contact_message_deletion_requires_csrf_and_manage_permission():
    csrf_token = sign_in()
    db = TestSession()
    db.add(ContactMessage(
        reference_id="MSG-DELETE-AUTH-TEST",
        full_name="Test Sender",
        email="sender@example.edu",
        subject="Question",
        message="Please contact me.",
    ))
    db.commit()
    db.close()

    path = "/api/v1/admin/messages/MSG-DELETE-AUTH-TEST"
    assert client.delete(path).status_code == 403

    bod_csrf = sign_in(email="bod@example.edu", role="bod_member")
    assert client.delete(path, headers={"X-CSRF-Token": bod_csrf}).status_code == 403
    db = TestSession()
    assert db.query(ContactMessage).filter_by(reference_id="MSG-DELETE-AUTH-TEST").count() == 1
    db.close()


def test_failed_contact_reply_is_not_marked_as_replied(monkeypatch):
    contact = post_contact(
        json={
            "full_name": "Test Sender",
            "email": "sender@example.edu",
            "subject": "Question",
            "message": "Could you share more information?",
        },
    ).json()["data"]
    monkeypatch.setattr(
        main_module,
        "notify_contact_reply",
        lambda recipient, reference_id, subject, reply_body: [(recipient, False)],
        raising=False,
    )
    csrf_token = sign_in()

    reply = client.post(
        f"/api/v1/admin/messages/{contact['reference_id']}/replies",
        headers={"X-CSRF-Token": csrf_token},
        json={"body": "This reply should not be recorded as sent."},
    )

    assert reply.status_code == 503
    message = client.get("/api/v1/admin/messages").json()["data"][0]
    assert message["status"] == "unread"
    assert message["replies"] == []


def test_contact_reply_email_escapes_html_and_includes_a_plain_text_version(monkeypatch):
    sent = {}

    def capture_email(recipient, subject, html_body, text_body=None):
        sent.update(recipient=recipient, subject=subject, html_body=html_body, text_body=text_body)
        return True

    monkeypatch.setattr(email_service_module, "send_email", capture_email)
    attempts = email_service_module.notify_contact_reply(
        "sender@example.edu",
        "MSG-TEST-1",
        "Question",
        "Thanks <script>alert('x')</script>\nFollow-up",
    )

    assert attempts == [("sender@example.edu", True)]
    assert "&lt;script&gt;" in sent["html_body"]
    assert "<script>" in sent["text_body"]
    assert "Re: Question" == sent["subject"]


def test_cors_preflight_allows_configured_frontend_origin_only():
    response = client.options(
        "/api/v1/site-settings",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"

    denied = client.options(
        "/api/v1/site-settings",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in denied.headers


def test_public_site_settings_are_manageable_by_admin_and_super_administrator():
    assert client.get("/api/v1/admin/settings").status_code == 401
    public_settings = client.get("/api/v1/site-settings")
    assert public_settings.status_code == 200
    assert public_settings.json()["data"]["site_name"] == "Economics And Business Society"
    assert public_settings.json()["data"]["navigation_items"] == [
        {"label": "Home", "url": "/", "visible": True},
        {"label": "About", "url": "/about", "visible": True},
        {"label": "Events", "url": "/events", "visible": True},
        {"label": "Members", "url": "/committee", "visible": True},
        {"label": "Gallery", "url": "/gallery", "visible": True},
        {"label": "Contact", "url": "/contact", "visible": True},
        {"label": "Join Us", "url": "/join", "visible": True},
    ]

    admin_csrf = sign_in(role="administrator")
    assert client.get("/api/v1/admin/settings").status_code == 200
    admin_update = client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": admin_csrf},
        json={"site_name": "CCRC EBS Admin", "site_tagline": "Admin-managed public content."},
    )
    assert admin_update.status_code == 200
    assert admin_update.json()["data"]["site_name"] == "CCRC EBS Admin"
    assert client.get("/api/v1/admin/users").status_code == 403

    csrf_token = sign_in(email="superadmin@example.edu", role="super_administrator")
    updated = client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "site_name": "CCRC EBS",
            "site_tagline": "Learning and growing together.",
            "primary_color": "#243F73",
            "accent_color": "#B27D1F",
            "navigation_items": [
                {"label": "Updates", "url": "/news", "visible": True},
                {"label": "Partner portal", "url": "https://partners.example.edu", "visible": False},
            ],
            "contact_email": "hello@example.edu",
            "contact_phone": "+977 123 456 7890",
            "contact_address": "Balkumari, Lalitpur",
        },
    )

    assert updated.status_code == 200
    assert updated.json()["data"]["site_name"] == "CCRC EBS"
    assert updated.json()["data"]["primary_color"] == "#243f73"
    assert updated.json()["data"]["accent_color"] == "#b27d1f"
    assert updated.json()["data"]["navigation_items"] == [
        {"label": "Updates", "url": "/news", "visible": True},
        {"label": "Partner portal", "url": "https://partners.example.edu", "visible": False},
    ]
    exposed_settings = client.get("/api/v1/site-settings").json()["data"]
    assert exposed_settings["contact_email"] == "hello@example.edu"
    assert exposed_settings["primary_color"] == "#243f73"
    assert exposed_settings["navigation_items"] == updated.json()["data"]["navigation_items"]
    assert exposed_settings["footer_navigation_heading"] == "Navigation"
    assert "SMTP_PASSWORD" not in exposed_settings
    legacy_update = client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={"site_name": "CCRC EBS", "site_tagline": "Older settings client update."},
    )
    assert legacy_update.status_code == 200
    assert legacy_update.json()["data"]["navigation_items"] == exposed_settings["navigation_items"]
    assert client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={"site_name": "CCRC EBS", "site_tagline": "Fine", "contact_email": "not-an-email"},
    ).status_code == 422


def test_admin_can_delete_saved_setting_override_and_protected_keys_are_denied():
    csrf_token = sign_in(role="administrator")
    headers = {"X-CSRF-Token": csrf_token}
    saved = client.put(
        "/api/v1/admin/settings",
        headers=headers,
        json={"site_name": "Temporary public name", "site_tagline": "A temporary tagline."},
    )
    assert saved.status_code == 200
    assert "site_name" in saved.json()["data"]["stored_keys"]

    deleted = client.delete("/api/v1/admin/settings/site_name", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["data"] == {"key": "site_name", "deleted": True}
    current = client.get("/api/v1/admin/settings").json()["data"]
    assert current["site_name"] == main_module.DEFAULT_SITE_SETTINGS["site_name"]
    assert "site_name" not in current["stored_keys"]

    assert client.delete("/api/v1/admin/settings/public_homepage_published", headers=headers).status_code == 409
    assert client.delete("/api/v1/admin/settings/not_a_site_setting", headers=headers).status_code == 409
    assert client.delete("/api/v1/admin/settings/site_name", headers=headers).status_code == 404

    db = TestSession()
    log = db.query(ActivityLog).filter_by(action="delete_setting_override", entity_reference="site_name").one()
    assert log.metadata_json["reset_to_default"] is True
    assert log.metadata_json["actor_email"] == "admin@example.edu"
    db.close()


def test_homepage_draft_preview_publish_validation_and_role_access():
    assert client.get("/api/v1/admin/public-homepage").status_code == 401
    assert client.get("/api/v1/admin/public-homepage/preview").status_code == 401
    assert client.get("/api/v1/site-settings").json()["data"]["home_page_configured"] is False

    csrf_token = sign_in(role="administrator")
    initial = client.get("/api/v1/admin/public-homepage")
    assert initial.status_code == 200
    draft = initial.json()["data"]["draft"]
    hero = next(section for section in draft["sections"] if section["key"] == "hero")
    values = next(section for section in draft["sections"] if section["key"] == "values")
    hero["title"] = "A safe, administrator-managed landing page"
    hero["primary_cta_url"] = "https://example.edu/about"
    values["cards"][0]["icon"] = "★"
    values["cards"][0]["image_url"] = "/media/community-service.webp"
    values["cards"][0]["image_alt"] = "Community service volunteers"
    draft["sections"] = [section for section in draft["sections"] if section["key"] != "news"]

    saved_draft = client.put(
        "/api/v1/admin/public-homepage/draft",
        headers={"X-CSRF-Token": csrf_token},
        json=draft,
    )
    assert saved_draft.status_code == 200
    assert "news" not in {section["key"] for section in saved_draft.json()["data"]["sections"]}
    saved_values = next(section for section in saved_draft.json()["data"]["sections"] if section["key"] == "values")
    assert "icon" not in saved_values["cards"][0]
    assert saved_values["cards"][0]["image_url"] == "/media/community-service.webp"
    assert saved_values["cards"][0]["image_alt"] == "Community service volunteers"
    public_before_publish = client.get("/api/v1/site-settings").json()["data"]
    assert public_before_publish["home_page_configured"] is False
    assert public_before_publish["home_page"]["sections"][0]["title"] != hero["title"]

    preview = client.get("/api/v1/admin/public-homepage/preview")
    assert preview.status_code == 200
    assert preview.json()["data"]["preview_mode"] is True
    assert preview.json()["data"]["home_page"]["sections"][0]["title"] == hero["title"]

    unsafe_draft = {"sections": [dict(section) for section in draft["sections"]]}
    unsafe_draft["sections"][0]["primary_cta_url"] = "javascript:alert(1)"
    assert client.put(
        "/api/v1/admin/public-homepage/draft",
        headers={"X-CSRF-Token": csrf_token},
        json=unsafe_draft,
    ).status_code == 422
    assert client.put(
        "/api/v1/admin/public-homepage/draft",
        headers={"X-CSRF-Token": csrf_token},
        json={"sections": []},
    ).status_code == 422
    assert client.post("/api/v1/admin/public-homepage/publish").status_code == 403
    published = client.post("/api/v1/admin/public-homepage/publish", headers={"X-CSRF-Token": csrf_token})
    assert published.status_code == 200
    public_after_publish = client.get("/api/v1/site-settings").json()["data"]
    assert public_after_publish["home_page_configured"] is True
    assert public_after_publish["home_page"]["sections"][0]["title"] == hero["title"]
    assert "news" not in {section["key"] for section in public_after_publish["home_page"]["sections"]}
    published_values = next(section for section in public_after_publish["home_page"]["sections"] if section["key"] == "values")
    assert published_values["cards"][0]["image_url"] == "/media/community-service.webp"
    db = TestSession()
    homepage_audit_records = db.query(ActivityLog).filter_by(entity_type="site_homepage").all()
    homepage_audit_actions = {row.action for row in homepage_audit_records}
    db.close()
    assert {"save_draft", "publish"}.issubset(homepage_audit_actions)
    audit_record = next(row for row in homepage_audit_records if row.action == "publish")
    assert audit_record.metadata_json["changed_fields"]["hero"] == ["primary_cta_url", "title"]

    viewer_csrf = sign_in(email="viewer@example.edu", role="viewer")
    assert client.get("/api/v1/admin/public-homepage").status_code == 403
    assert client.put(
        "/api/v1/admin/public-homepage/draft",
        headers={"X-CSRF-Token": viewer_csrf},
        json=draft,
    ).status_code == 403
    super_csrf = sign_in(email="superadmin@example.edu", role="super_administrator")
    assert client.get("/api/v1/admin/public-homepage").status_code == 200
    assert client.post("/api/v1/admin/public-homepage/publish", headers={"X-CSRF-Token": super_csrf}).status_code == 200


def test_removed_homepage_sections_are_filtered_from_defaults_and_legacy_config():
    default_homepage = client.get("/api/v1/site-settings").json()["data"]["home_page"]
    default_keys = {section["key"] for section in default_homepage["sections"]}
    assert "intro" not in default_keys
    assert "join" not in default_keys

    legacy_homepage = main_module._homepage_default_config()
    legacy_homepage["sections"].append({
        "key": "intro",
        "visible": True,
        "order": 1,
        "eyebrow": "Curiosity into action",
        "title": "Economics belongs in everyday life.",
        "body": "Economics and business shape everyday life.",
        "image_url": None,
        "image_alt": "",
        "primary_cta_label": "Get to know us",
        "primary_cta_url": "/about",
        "secondary_cta_label": "",
        "secondary_cta_url": None,
        "cards": [],
    })
    legacy_homepage["sections"].append({
        "key": "join",
        "visible": True,
        "order": 9,
        "eyebrow": "Your next idea starts here",
        "title": "Curious minds are welcome.",
        "body": "You do not need to be an expert to join—only willing to learn.",
        "image_url": None,
        "image_alt": "",
        "primary_cta_label": "",
        "primary_cta_url": None,
        "secondary_cta_label": "",
        "secondary_cta_url": None,
        "cards": [],
    })
    db = TestSession()
    db.add(SystemSetting(
        key=main_module.HOMEPAGE_PUBLISHED_SETTING,
        value=json.dumps(legacy_homepage),
        description="Published homepage sections",
        is_sensitive=False,
    ))
    db.commit()
    db.close()

    published_homepage = client.get("/api/v1/site-settings").json()["data"]["home_page"]
    published_keys = {section["key"] for section in published_homepage["sections"]}
    assert "intro" not in published_keys
    assert "join" not in published_keys

    csrf_token = sign_in(role="administrator")
    saved_draft = client.put(
        "/api/v1/admin/public-homepage/draft",
        headers={"X-CSRF-Token": csrf_token},
        json=legacy_homepage,
    )
    assert saved_draft.status_code == 200
    draft_keys = {section["key"] for section in saved_draft.json()["data"]["sections"]}
    assert "intro" not in draft_keys
    assert "join" not in draft_keys

    newly_published = client.post(
        "/api/v1/admin/public-homepage/publish",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert newly_published.status_code == 200
    published_keys = {section["key"] for section in newly_published.json()["data"]["homepage"]["sections"]}
    assert "intro" not in published_keys
    assert "join" not in published_keys


def test_homepage_image_upload_is_authenticated_and_validated(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    csrf_token = sign_in(role="administrator")
    image_buffer = BytesIO()
    Image.new("RGB", (12, 8), color=(18, 52, 86)).save(image_buffer, format="PNG")
    response = client.post(
        "/api/v1/admin/public-homepage/media",
        headers={"X-CSRF-Token": csrf_token, "Content-Type": "image/png"},
        content=image_buffer.getvalue(),
    )
    assert response.status_code == 201
    media_url = response.json()["data"]["media_url"]
    assert media_url.startswith("/media/")
    assert (tmp_path / media_url.removeprefix("/media/")).is_file()
    assert client.post(
        "/api/v1/admin/public-homepage/media",
        headers={"X-CSRF-Token": csrf_token, "Content-Type": "text/html"},
        content=b"<script>alert(1)</script>",
    ).status_code == 415
    assert client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={"site_name": "CCRC EBS", "site_tagline": "Fine", "primary_color": "red"},
    ).status_code == 422
    assert client.put(
        "/api/v1/admin/settings",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "site_name": "CCRC EBS",
            "site_tagline": "Fine",
            "navigation_items": [{"label": "Unsafe", "url": "javascript:alert(1)", "visible": True}],
        },
    ).status_code == 422


def test_admin_routes_require_authentication_and_csrf():
    assert client.get("/api/v1/admin/applications").status_code == 401
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    db.add(
        User(
            email="admin@example.edu",
            login_id="admin",
            password_hash=PasswordHasher().hash("test-password-at-least-12"),
            role="administrator",
            role_id=admin_role.id,
        )
    )
    db.commit()
    db.close()

    login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "admin", "password": "test-password-at-least-12"},
    ))
    assert login.status_code == 200
    csrf_token = login.json()["data"]["csrf_token"]
    assert "httponly" in login.headers["set-cookie"].lower()
    admin_list = client.get("/api/v1/admin/applications")
    assert admin_list.status_code == 200
    assert admin_list.headers["cache-control"] == "no-store"
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token}).status_code == 200
    assert client.get("/api/v1/admin/applications").status_code == 401


def test_password_reset_is_single_use_and_revokes_existing_sessions(monkeypatch):
    sign_in(role="super_administrator")
    delivered = []
    monkeypatch.setattr("backend.app.main.notify_password_reset", lambda email, token: delivered.append((email, token)))

    known_account = client.post("/api/v1/auth/forgot-password", json={"email": "admin@example.edu"})
    unknown_account = client.post("/api/v1/auth/forgot-password", json={"email": "missing@example.edu"})

    assert known_account.status_code == unknown_account.status_code == 202
    assert known_account.json() == unknown_account.json()
    assert len(delivered) == 1
    email, token = delivered[0]
    assert email == "admin@example.edu"

    db = TestSession()
    stored_token = db.query(PasswordResetToken).one()
    assert stored_token.token_hash != token
    db.close()

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "A-new-strong-password-2026!"},
    )
    assert reset.status_code == 200
    assert reset.json()["data"]["status"] == "password_updated"
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "Another-new-password-2026!"},
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/login",
        json={"login_id": "admin", "password": "A-new-strong-password-2026!"},
    ).status_code == 200


def test_password_reset_email_keeps_token_out_of_server_visible_query(monkeypatch):
    sent = {}

    def capture_email(recipient, subject, html_body, text_body=None):
        sent.update(recipient=recipient, subject=subject, html_body=html_body)
        return True

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://club.example.edu")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setattr(email_service_module, "send_email", capture_email)

    assert email_service_module.notify_password_reset("admin@example.edu", "opaque-reset-token") is True

    assert 'href="https://club.example.edu/admin/#reset_token=opaque-reset-token"' in sent["html_body"]
    assert "?reset_token=" not in sent["html_body"]


def test_password_reset_rejects_expired_token(monkeypatch):
    sign_in(role="super_administrator")
    delivered = []
    monkeypatch.setattr("backend.app.main.notify_password_reset", lambda email, token: delivered.append(token))
    client.post("/api/v1/auth/forgot-password", json={"email": "admin@example.edu"})

    db = TestSession()
    reset_token = db.query(PasswordResetToken).one()
    token = delivered[0]
    reset_token.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()

    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "A-new-strong-password-2026!"},
    )
    assert response.status_code == 400


def test_application_status_changes_require_csrf_and_write_history():
    email = "student@example.edu"
    application_response = client.post(
        "/api/v1/applications",
        json={"full_name": "Test Applicant", "email": email, "privacy_agreement": True},
    )
    reference = application_response.json()["data"]["application_id"]
    db = TestSession()
    admin_role = db.query(Role).filter_by(name="administrator").one()
    db.add(
        User(
            email="admin@example.edu",
            login_id="admin",
            password_hash=PasswordHasher().hash("test-password-at-least-12"),
            role="administrator",
            role_id=admin_role.id,
        )
    )
    db.commit()
    db.close()
    login = complete_login(client.post(
        "/api/v1/auth/login",
        json={"login_id": "admin", "password": "test-password-at-least-12"},
    ))
    csrf_token = login.json()["data"]["csrf_token"]

    denied = client.put(
        f"/api/v1/admin/applications/{reference}/status",
        json={"status": "approved"},
    )
    approved = client.put(
        f"/api/v1/admin/applications/{reference}/status",
        json={"status": "approved", "internal_note": "Reviewed"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert denied.status_code == 403
    assert approved.status_code == 200
    assert client.get(f"/api/v1/applications/{reference}/status").json()["data"]["status"] == "approved"


def test_public_pages_and_admin_signin_page_are_served():
    homepage = client.get("/")
    assert homepage.status_code == 200
    assert "Economics And Business Society | Official Website" in homepage.text
    assert "Understand how money," in homepage.text
    assert 'id="home-contact"' in homepage.text
    assert 'id="contact-form"' in homepage.text
    assert "Club Office &amp; Socials" in homepage.text
    assert "Ready to Join?" not in homepage.text
    assert 'id="quick-join-form"' not in homepage.text
    assert 'data-page="contact"' not in homepage.text
    assert 'href="#contact"' not in homepage.text
    admin_page = client.get("/admin/")
    assert admin_page.status_code == 200
    assert "Staff and administrator sign in" in admin_page.text
    assert client.get("/admin/admin.js").status_code == 200


def test_technology_directory_contains_requested_fifty_entries_and_no_fake_video():
    source = (os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    with open(os.path.join(source, "js", "app.js"), encoding="utf-8") as file:
        javascript = file.read()
    directory = javascript.split("const technologyData = [", 1)[1].split("].map(([name", 1)[0]
    entries = [line for line in directory.splitlines() if line.strip().startswith('["')]
    assert len(entries) == 50
    gallery = javascript.split("const galleryData = [", 1)[1].split("];", 1)[0]
    assert 'type: "video"' not in gallery
    assert "youtube.com" not in gallery


def test_member_admin_crud_keeps_private_contact_out_of_public_api():
    csrf_token = sign_in()
    payload = {
        "full_name": "Test Member",
        "position": "Coordinator",
        "biography": "Supports club programs.",
        "email": "private@example.edu",
        "phone": "+977 9800000000",
        "public_contact": False,
        "photo_url": "/assets/members/test.jpeg",
    }
    created = client.post("/api/v1/admin/members", json=payload, headers={"X-CSRF-Token": csrf_token})
    assert created.status_code == 201
    slug = created.json()["data"]["slug"]
    assert created.json()["data"]["email"] == "private@example.edu"

    public_response = client.get(f"/api/v1/members/{slug}")
    assert public_response.status_code == 200
    assert public_response.json()["data"]["email"] is None
    assert public_response.json()["data"]["phone"] is None

    deactivated = client.delete(f"/api/v1/admin/members/{slug}", headers={"X-CSRF-Token": csrf_token})
    assert deactivated.status_code == 200
    assert client.get(f"/api/v1/members/{slug}").status_code == 404


def test_public_member_count_label_tracks_members_added_to_active_year():
    csrf_token = sign_in()
    db = TestSession()
    db.add_all(
        Member(slug=f"existing-committee-member-{index}", bs_year=2082, full_name=f"Existing Member {index}", position="Member")
        for index in range(11)
    )
    db.commit()
    db.close()

    initial = client.get("/api/v1/members?offset=0&limit=100")
    assert initial.json()["pagination"]["total"] == 11
    assert initial.json()["pagination"]["total_label"] == "11+"

    for count in range(12, 14):
        created = client.post(
            "/api/v1/admin/members",
            json={"full_name": f"Added Committee Member {count - 11}", "position": "Coordinator"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert created.status_code == 201

        public_members = client.get("/api/v1/members?offset=0&limit=100")
        assert public_members.status_code == 200
        assert public_members.json()["pagination"]["total"] == count
        assert public_members.json()["pagination"]["total_label"] == f"{count}+"
        assert created.json()["data"]["slug"] in {member["slug"] for member in public_members.json()["data"]}


def test_admin_member_listing_is_independent_of_announcement_records():
    csrf_token = sign_in()
    created = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Committee Member", "position": "Secretary"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created.status_code == 201

    response = client.get("/api/v1/admin/members")

    assert response.status_code == 200
    assert [member["slug"] for member in response.json()["data"]] == [created.json()["data"]["slug"]]


def test_member_hierarchy_is_consistent_across_years_views_and_exports():
    sign_in()
    hierarchy = [
        "President",
        "Club Executive Director (CED)",
        "Vice President",
        "Secretary",
        "Treasurer",
        "Executive Head",
        "Program Incharge",
        "Coordinator",
        "IT Head",
        "Content Creator",
        "Communication Incharge",
        "Advisor",
    ]
    years = [2080, 2082, 2084]
    roster = [
        ("President", "President Zara", 1),
        ("President", "President Ari", 0),
        ("Club Executive Director (CED)", "CED Member", 0),
        ("Club Executive Director", "Legacy CED Member", 0),
        ("Vice President", "Vice President Beatrice", 0),
        ("Vice President", "Vice President Alina", 0),
        ("Secretary", "Secretary Member", 0),
        ("Treasurer", "Treasurer Member", 0),
        ("Executive Head", "Executive Head Member", 0),
        ("Program Incharge", "Program Incharge Member", 0),
        ("Coordinator", "Coordinator Member", 0),
        ("IT Head", "IT Head Member", 0),
        ("Content Creator", "Content Creator Member", 0),
        ("Communication Incharge", "Communication Incharge Member", 0),
        ("Advisor", "Advisor Member", 0),
        ("Web Coordinator", "Web Coordinator Member", 0),
        ("Archivist", "Archivist Member", 0),
    ]
    expected_names = [
        "President Ari", "President Zara", "CED Member", "Legacy CED Member", "Vice President Alina", "Vice President Beatrice",
        "Secretary Member", "Treasurer Member", "Executive Head Member", "Program Incharge Member",
        "Coordinator Member", "IT Head Member", "Content Creator Member", "Communication Incharge Member",
        "Advisor Member", "Archivist Member", "Web Coordinator Member",
    ]
    db = TestSession()
    db.add_all(MemberYear(bs_year=year, is_active=False) for year in (2080, 2084))
    db.add_all(
        Member(
            slug=f"hierarchy-{year}-{index}",
            bs_year=year,
            full_name=name,
            position=position,
            sort_order=sort_order,
            social_links={},
        )
        for year in years
        for index, (position, name, sort_order) in enumerate(roster)
    )
    db.commit()
    db.close()

    for year in years:
        public = client.get(f"/api/v1/members?bs_year={year}&limit=100").json()["data"]
        admin = client.get(f"/api/v1/admin/members?bs_year={year}&limit=100").json()["data"]
        assert [member["full_name"] for member in public] == expected_names
        assert [member["full_name"] for member in admin] == expected_names
        assert [member["position"] for member in public] == [
            "President", "President", "Club Executive Director (CED)", "Club Executive Director", "Vice President", "Vice President",
            *hierarchy[3:], "Archivist", "Web Coordinator",
        ]

        exported = client.get(f"/api/v1/admin/member-years/{year}/export.csv")
        assert exported.status_code == 200
        export_rows = list(csv.DictReader(exported.content.decode("utf-8-sig").splitlines()))
        assert [row["full_name"] for row in export_rows] == expected_names

    report = client.get("/api/v1/admin/reports/members")
    assert report.status_code == 200
    worksheet = load_workbook(BytesIO(report.content), read_only=True).active
    rows = list(worksheet.iter_rows(values_only=True))
    report_positions = [row[1] for row in rows[1:]]
    rank = {position: index for index, position in enumerate(hierarchy)}
    rank["Club Executive Director"] = rank["Club Executive Director (CED)"]
    report_ranks = [rank.get(position, len(hierarchy)) for position in report_positions]
    assert report_ranks == sorted(report_ranks)
    assert report_positions[-9:] == [
        "Advisor", "Advisor", "Advisor", "Archivist", "Archivist", "Archivist",
        "Web Coordinator", "Web Coordinator", "Web Coordinator",
    ]


def test_member_years_filter_records_and_clone_positions_without_changing_history():
    csrf_token = sign_in()
    source_response = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Year History Member", "position": "President", "bs_year": 2082},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert source_response.status_code == 201
    source = source_response.json()["data"]

    created_year = client.post(
        "/api/v1/admin/member-years",
        json={"bs_year": 2083, "make_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created_year.status_code == 201
    clone_response = client.post(
        f"/api/v1/admin/members/{source['slug']}/clone?target_year=2083",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert clone_response.status_code == 201
    clone = clone_response.json()["data"]
    assert clone["bs_year"] == 2083
    assert clone["position"] == "President"
    assert clone["slug"] != source["slug"]

    updated = client.put(
        f"/api/v1/admin/members/{clone['slug']}",
        json={"full_name": "Year History Member", "position": "Vice President", "bs_year": 2083},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert updated.status_code == 200
    assert client.get(f"/api/v1/members?bs_year=2082").json()["data"][0]["position"] == "President"
    assert client.get(f"/api/v1/members?bs_year=2083").json()["data"][0]["position"] == "Vice President"
    assert client.get("/api/v1/members").json()["data"][0]["bs_year"] == 2082

    moved = client.put(
        f"/api/v1/admin/members/{source['slug']}",
        json={"full_name": "Year History Member", "position": "Changed", "bs_year": 2083},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert moved.status_code == 409
    assert "already has a record in BS year 2083" in moved.json()["detail"]
    assert source["slug"] in {member["slug"] for member in client.get("/api/v1/admin/members?bs_year=2082").json()["data"]}
    activated = client.put("/api/v1/admin/member-years/2083/activate", headers={"X-CSRF-Token": csrf_token})
    assert activated.status_code == 200
    assert client.get("/api/v1/members").json()["data"][0]["position"] == "Vice President"
    assert client.get("/api/v1/member-years").json()["data"] == {"years": [2083, 2082], "active_year": 2083}


def test_public_member_directory_defaults_to_active_bs_2083():
    csrf_token = sign_in()
    created_year = client.post(
        "/api/v1/admin/member-years",
        json={"bs_year": 2083, "make_active": True},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created_year.status_code == 201
    archived = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Archived Year Member", "position": "President", "bs_year": 2082},
        headers={"X-CSRF-Token": csrf_token},
    )
    active = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Active Year Member", "position": "President"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert archived.status_code == 201
    assert active.status_code == 201
    assert active.json()["data"]["bs_year"] == 2083

    members = client.get("/api/v1/members")
    assert members.status_code == 200
    assert [member["full_name"] for member in members.json()["data"]] == ["Active Year Member"]
    assert client.get("/api/v1/member-years").json()["data"]["active_year"] == 2083


def test_member_directory_email_saves_without_code_and_hides_unverified_addresses():
    csrf_token = sign_in()
    headers = {"X-CSRF-Token": csrf_token}
    member_payload = {
        "full_name": "Directory Member",
        "position": "Coordinator",
        "bs_year": 2082,
        "email": "directory@example.edu",
        "public_contact": True,
    }
    created = client.post(
        "/api/v1/admin/members",
        json=member_payload,
        headers=headers,
    )
    assert created.status_code == 201
    verified_at = created.json()["data"]["email_verified_at"]
    assert verified_at is None

    unchanged = client.put(
        f"/api/v1/admin/members/{created.json()['data']['slug']}",
        json={**member_payload, "position": "Advisor"},
        headers=headers,
    )
    assert unchanged.status_code == 200
    assert unchanged.json()["data"]["email_verified_at"] == verified_at

    changed_payload = {**member_payload, "email": "new-directory@example.edu"}
    changed = client.put(
        f"/api/v1/admin/members/{created.json()['data']['slug']}",
        json=changed_payload,
        headers=headers,
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["email_verified_at"] is None

    db = TestSession()
    db.add(Member(
        slug="legacy-unverified-member",
        bs_year=2082,
        full_name="Legacy Unverified Member",
        position="Advisor",
        email="legacy@example.edu",
        public_contact=True,
    ))
    db.commit()
    db.close()
    public_members = client.get("/api/v1/members?bs_year=2082").json()["data"]
    records = {member["full_name"]: member for member in public_members}
    assert records["Directory Member"]["email"] is None
    assert records["Legacy Unverified Member"]["email"] is None


def test_member_can_move_to_another_year_and_duplicate_target_records_are_rejected():
    csrf_token = sign_in()
    created_year = client.post(
        "/api/v1/admin/member-years",
        json={"bs_year": 2083, "make_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created_year.status_code == 201

    source = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Year Move Member", "position": "Coordinator", "bs_year": 2082},
        headers={"X-CSRF-Token": csrf_token},
    ).json()["data"]
    moved = client.put(
        f"/api/v1/admin/members/{source['slug']}",
        json={"full_name": "Year Move Member", "position": "IT Head", "bs_year": 2083},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert moved.status_code == 200
    assert moved.json()["data"]["bs_year"] == 2083
    assert moved.json()["data"]["position"] == "IT Head"
    assert source["slug"] not in {member["slug"] for member in client.get("/api/v1/admin/members?bs_year=2082").json()["data"]}
    assert source["slug"] in {member["slug"] for member in client.get("/api/v1/admin/members?bs_year=2083").json()["data"]}

    target_record = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Duplicate Year Member", "position": "President", "bs_year": 2083},
        headers={"X-CSRF-Token": csrf_token},
    ).json()["data"]
    duplicate_source = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Duplicate Year Member", "position": "Advisor", "bs_year": 2082},
        headers={"X-CSRF-Token": csrf_token},
    ).json()["data"]
    duplicate_move = client.put(
        f"/api/v1/admin/members/{duplicate_source['slug']}",
        json={"full_name": "Duplicate Year Member", "position": "Advisor", "bs_year": 2083},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert duplicate_move.status_code == 409
    assert "already has a record in BS year 2083" in duplicate_move.json()["detail"]
    assert duplicate_source["slug"] in {member["slug"] for member in client.get("/api/v1/admin/members?bs_year=2082").json()["data"]}
    assert target_record["slug"] in {member["slug"] for member in client.get("/api/v1/admin/members?bs_year=2083").json()["data"]}


def test_member_year_csv_import_export_is_scoped_validated_and_rbac_protected():
    csrf_token = sign_in()
    created_year = client.post(
        "/api/v1/admin/member-years",
        json={"bs_year": 2084, "make_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert created_year.status_code == 201
    csv_content = (
        "full_name,position,biography,email,public_contact,is_active,social_links\n"
        '"CSV Member","Treasurer","Budget support",csv-member@example.edu,false,true,"{}"\n'
    )
    imported = client.post(
        "/api/v1/admin/member-years/2084/import",
        content=csv_content.encode("utf-8"),
        headers={"X-CSRF-Token": csrf_token, "Content-Type": "text/csv"},
    )
    assert imported.status_code == 201
    assert imported.json()["data"] == {"bs_year": 2084, "imported": 1}
    records = client.get("/api/v1/admin/members?bs_year=2084")
    assert records.status_code == 200
    assert records.json()["data"][0]["email"] == "csv-member@example.edu"
    assert records.json()["data"][0]["email_verified_at"] is None
    assert client.get("/api/v1/members?bs_year=2084").json()["data"][0]["email"] is None

    exported = client.get("/api/v1/admin/member-years/2084/export.csv")
    assert exported.status_code == 200
    assert 'filename="members-2084.csv"' in exported.headers["content-disposition"]
    assert "CSV Member" in exported.text
    assert "Treasurer" in exported.text

    duplicate = client.post(
        "/api/v1/admin/member-years/2084/import",
        content=csv_content.encode("utf-8"),
        headers={"X-CSRF-Token": csrf_token, "Content-Type": "text/csv"},
    )
    assert duplicate.status_code == 409
    assert client.get("/api/v1/admin/members?bs_year=2084").json()["pagination"]["total"] == 1

    invalid = client.post(
        "/api/v1/admin/member-years/2084/import",
        content=b"full_name,position,email\nValid Before Invalid,Secretary,\nInvalid Member,Secretary,not-an-email\n",
        headers={"X-CSRF-Token": csrf_token, "Content-Type": "text/csv"},
    )
    assert invalid.status_code == 422
    assert client.get("/api/v1/admin/members?bs_year=2084").json()["pagination"]["total"] == 1

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert client.get("/api/v1/admin/member-years").status_code == 401
    viewer_token = sign_in(email="viewer@example.edu", role="viewer")
    assert client.get("/api/v1/admin/member-years/2084/export.csv").status_code == 403
    assert client.post(
        "/api/v1/admin/member-years",
        json={"bs_year": 2085, "make_active": False},
        headers={"X-CSRF-Token": viewer_token},
    ).status_code == 403


def test_reports_are_admin_only_and_export_database_records_as_xlsx_and_pdf(monkeypatch):
    assert client.get("/api/v1/admin/reports/members").status_code == 401
    viewer_token = sign_in(role="viewer")
    assert client.get("/api/v1/admin/reports/members").status_code == 403
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": viewer_token})

    admin_token = sign_in(email="admin2@example.edu")
    member = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Formula Export Test", "position": "=1+1"},
        headers={"X-CSRF-Token": admin_token},
    )
    assert member.status_code == 201
    application_email = "report-applicant@example.edu"
    application = client.post(
        "/api/v1/applications",
        json={
            "full_name": "Report Applicant",
            "email": application_email,
            "interest": "Economics research",
            "privacy_agreement": True,
        },
    )
    assert application.status_code == 201
    contact = post_contact(
        json={
            "full_name": "Report Sender",
            "email": "report-sender@example.edu",
            "subject": "Report subject",
            "message": "Please include this record in exports.",
        },
    )
    assert contact.status_code == 201
    event = client.post(
        "/api/v1/admin/events",
        json={
            "title": "Report Workshop",
            "description": "A report test event.",
            "starts_at": "2099-01-18T09:00:00Z",
            "location": "Campus Hall",
            "capacity": 2,
            "registration_open": True,
            "status": "published",
        },
        headers={"X-CSRF-Token": admin_token},
    )
    assert event.status_code == 201
    board_csrf = sign_in(email="report-board@example.edu", role="bod_member")
    approved_event = client.post(
        f"/api/v1/admin/events/{event.json()['data']['slug']}/approval",
        json={"decision": "approved"},
        headers={"X-CSRF-Token": board_csrf},
    )
    assert approved_event.status_code == 200
    admin_token = log_in_existing("admin2@example.edu")
    attendee_email = "report-attendee@example.edu"
    registration = client.post(
        f"/api/v1/events/{event.json()['data']['slug']}/register",
        json={"full_name": "Report Attendee", "email": attendee_email, "class": "12", "section": "A", "stream": "Science"},
    )
    assert registration.status_code == 201

    excel = client.get("/api/v1/admin/reports/members?format=xlsx")
    assert excel.status_code == 200
    assert excel.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    workbook = load_workbook(BytesIO(excel.content), read_only=True, data_only=True)
    worksheet = workbook.active
    assert list(worksheet.values)[1][0] == "Formula Export Test"
    assert worksheet["B2"].value == "=1+1"
    assert worksheet["B2"].data_type == "s"
    workbook.close()

    pdf = client.get("/api/v1/admin/reports/members?format=pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF-")
    assert pdf.headers["cache-control"] == "private, no-store"

    report_expectations = {
        "applications": "Report Applicant",
        "events": "Report Workshop",
        "registrations": "Report Attendee",
        "messages": "Report subject",
        "monthly_summary": "Contact messages",
        "yearly_summary": "Applications",
    }
    for report_type, expected_value in report_expectations.items():
        response = client.get(f"/api/v1/admin/reports/{report_type}?format=xlsx")
        assert response.status_code == 200
        assert response.content.startswith(b"PK")
        report_workbook = load_workbook(BytesIO(response.content), read_only=True, data_only=True)
        report_values = " ".join(str(value) for row in report_workbook.active.values for value in row)
        assert expected_value in report_values
        report_workbook.close()


def test_viewer_cannot_read_private_applications_messages_or_event_registrants():
    admin_csrf = sign_in()
    applicant_email = "private-applicant@example.edu"
    application = client.post(
        "/api/v1/applications",
        json={"full_name": "Private Applicant", "email": applicant_email, "privacy_agreement": True},
    )
    message = post_contact(
        json={
            "full_name": "Private Sender",
            "email": "private-sender@example.edu",
            "subject": "Private message",
            "message": "Confidential contact message.",
        },
    )
    event = client.post(
        "/api/v1/admin/events",
        json={
            "title": "Private attendee event",
            "description": "Registration data is restricted.",
            "starts_at": "2099-01-18T09:00:00Z",
            "location": "Campus Hall",
            "registration_open": True,
            "status": "published",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    board_csrf = sign_in(email="privacy-board@example.edu", role="bod_member")
    approved_event = client.post(
        f"/api/v1/admin/events/{event.json()['data']['slug']}/approval",
        json={"decision": "approved"},
        headers={"X-CSRF-Token": board_csrf},
    )
    assert approved_event.status_code == 200
    admin_csrf = log_in_existing("admin@example.edu")
    member = client.post(
        "/api/v1/admin/members",
        json={
            "full_name": "Private Directory Member",
            "position": "Treasurer",
            "email": "private-member@example.edu",
            "phone": "+1 555 0100",
            "public_contact": False,
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert application.status_code == 201
    assert message.status_code == 201
    assert event.status_code == 201
    event_slug = event.json()["data"]["slug"]
    attendee_email = "private-attendee@example.edu"
    registration = client.post(
        f"/api/v1/events/{event_slug}/register",
        json={"full_name": "Private Attendee", "email": attendee_email, "class": "12", "section": "B", "stream": "Management"},
    )
    assert registration.status_code == 201

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": admin_csrf})
    sign_in(email="viewer@example.edu", role="viewer")

    assert client.get("/api/v1/admin/applications").status_code == 403
    assert client.get("/api/v1/admin/messages").status_code == 403
    assert client.get(f"/api/v1/admin/events/{event_slug}/registrations").status_code == 403
    members = client.get("/api/v1/admin/members")
    assert members.status_code == 200
    private_member = next(item for item in members.json()["data"] if item["full_name"] == "Private Directory Member")
    assert private_member["email"] is None
    assert private_member["phone"] is None
    assert client.get("/api/v1/admin/events").status_code == 200
    assert client.get("/api/v1/admin/gallery").status_code == 200
    assert client.get("/api/v1/admin/announcements").status_code == 200


def test_admin_can_upload_and_serve_validated_gallery_image(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    csrf_token = sign_in()
    image_buffer = BytesIO()
    Image.new("RGB", (12, 8), color=(18, 52, 86)).save(image_buffer, format="PNG")

    response = client.post(
        "/api/v1/admin/gallery/uploads?title=Annual%20Forum%20-%20club%20photo&category=annual-forum&is_published=true",
        content=image_buffer.getvalue(),
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201
    item = response.json()["data"]
    assert item["type"] == "photo"
    event_gallery = client.get("/api/v1/gallery?category=annual-forum&type=photo")
    assert event_gallery.status_code == 200
    assert [photo["slug"] for photo in event_gallery.json()["data"]] == [item["slug"]]
    assert event_gallery.json()["data"][0]["category"] == "annual-forum"
    unrelated = client.post(
        "/api/v1/admin/gallery",
        json={
            "type": "photo",
            "title": "Other event photo",
            "media_url": "/assets/other-event.jpg",
            "category": "other-event",
            "is_published": True,
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert unrelated.status_code == 201
    admin_event_gallery = client.get("/api/v1/admin/gallery?category=annual-forum&type=photo")
    assert admin_event_gallery.status_code == 200
    assert [photo["slug"] for photo in admin_event_gallery.json()["data"]] == [item["slug"]]
    assert item["media_url"].startswith("/media/")
    stored_image = client.get(item["media_url"])
    assert stored_image.status_code == 200
    assert stored_image.headers["content-type"] == "image/png"
    assert stored_image.headers["x-content-type-options"] == "nosniff"
    assert stored_image.content.startswith(b"\x89PNG\r\n\x1a\n")
    upload_schema = client.get("/openapi.json").json()["paths"]["/api/v1/admin/gallery/uploads"]["post"]
    assert set(upload_schema["requestBody"]["content"]) == {
        "image/jpeg", "image/png", "image/webp", "video/mp4", "video/webm", "video/ogg"
    }

    jpeg_buffer = BytesIO()
    Image.new("RGB", (6, 4), color=(200, 150, 100)).save(jpeg_buffer, format="JPEG")
    replacement = client.put(
        f"/api/v1/admin/gallery/{item['slug']}/image?title=Updated%20club%20photo&is_published=true",
        content=jpeg_buffer.getvalue(),
        headers={"Content-Type": "image/jpeg", "X-CSRF-Token": csrf_token},
    )
    assert replacement.status_code == 200
    updated_item = replacement.json()["data"]
    assert updated_item["title"] == "Updated club photo"
    assert updated_item["media_url"] != item["media_url"]
    assert client.get(updated_item["media_url"]).headers["content-type"] == "image/jpeg"


def test_gallery_image_upload_rejects_bad_content_and_unauthorized_users():
    csrf_token = sign_in()
    unsupported = client.post(
        "/api/v1/admin/gallery/uploads?title=Unsupported%20image",
        content=b"not an image",
        headers={"Content-Type": "image/gif", "X-CSRF-Token": csrf_token},
    )
    assert unsupported.status_code == 415
    invalid = client.post(
        "/api/v1/admin/gallery/uploads?title=Invalid%20image",
        content=b"not an image",
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )
    assert invalid.status_code == 422

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    viewer_csrf = sign_in(email="viewer@example.edu", role="viewer")
    viewer_upload = client.post(
        "/api/v1/admin/gallery/uploads?title=Unauthorized%20image",
        content=b"not an image",
        headers={"Content-Type": "image/png", "X-CSRF-Token": viewer_csrf},
    )
    assert viewer_upload.status_code == 403


def test_gallery_upload_rejects_content_larger_than_image_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    monkeypatch.setattr(main_module, "MAX_IMAGE_UPLOAD_BYTES", 8, raising=False)
    csrf_token = sign_in()

    response = client.post(
        "/api/v1/admin/gallery/uploads?title=Oversized%20photo",
        content=b"123456789",
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 413

    streamed_response = client.post(
        "/api/v1/admin/gallery/uploads?title=Oversized%20stream",
        content=iter((b"1234", b"56789")),
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )

    assert streamed_response.status_code == 413
    assert not list(tmp_path.glob(".*.upload"))


def test_gallery_upload_enforces_aggregate_media_storage_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    existing_media = tmp_path / "existing-media.bin"
    existing_media.write_bytes(b"existing-media")
    image_buffer = BytesIO()
    Image.new("RGB", (12, 8), color=(18, 52, 86)).save(image_buffer, format="PNG")
    image_bytes = image_buffer.getvalue()
    capacity = existing_media.stat().st_size + len(image_bytes)
    monkeypatch.setattr(main_module, "MAX_MEDIA_STORAGE_BYTES", capacity - 1, raising=False)
    csrf_token = sign_in()

    rejected = client.post(
        "/api/v1/admin/gallery/uploads?title=Capacity%20limit",
        content=image_bytes,
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )

    assert rejected.status_code == 507
    assert existing_media.read_bytes() == b"existing-media"
    assert not list(tmp_path.glob(".*.upload"))

    monkeypatch.setattr(main_module, "MAX_MEDIA_STORAGE_BYTES", capacity, raising=False)
    accepted = client.post(
        "/api/v1/admin/gallery/uploads?title=Capacity%20boundary",
        content=image_bytes,
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )

    assert accepted.status_code == 201
    stored_bytes = sum(
        path.stat().st_size
        for path in tmp_path.iterdir()
        if path.is_file() and path.name != ".media-storage.lock"
    )
    assert stored_bytes == capacity


def test_gallery_accepts_large_images_within_limits_and_streamable_video(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    csrf_token = sign_in()
    image_buffer = BytesIO()
    Image.new("RGB", (12, 8), color=(18, 52, 86)).save(image_buffer, format="PNG")
    large_image = image_buffer.getvalue() + (b" " * (5 * 1024 * 1024 + 1))

    large_upload = client.post(
        "/api/v1/admin/gallery/uploads?title=Large%20photo",
        content=large_image,
        headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
    )
    assert large_upload.status_code == 201
    large_item = large_upload.json()["data"]
    stored_path = tmp_path / large_item["media_url"].rsplit("/", 1)[-1]
    assert stored_path.stat().st_size == len(large_image)

    video_bytes = b"\x00\x00\x00\x18ftypisom" + (b"sample-video-data-" * 32)
    video_upload = client.post(
        "/api/v1/admin/gallery/uploads?title=Event%20recording&category=annual-forum&is_published=true",
        content=video_bytes,
        headers={"Content-Type": "video/mp4", "X-CSRF-Token": csrf_token},
    )
    assert video_upload.status_code == 201
    video_item = video_upload.json()["data"]
    assert video_item["type"] == "video"
    streamed = client.get(video_item["media_url"], headers={"Range": "bytes=4-11"})
    assert streamed.status_code == 206
    assert streamed.headers["content-type"] == "video/mp4"
    assert streamed.headers["content-range"] == f"bytes 4-11/{len(video_bytes)}"
    assert streamed.content == video_bytes[4:12]
    suffix = client.get(video_item["media_url"], headers={"Range": "bytes=-4"})
    assert suffix.status_code == 206
    assert suffix.content == video_bytes[-4:]
    invalid_range = client.get(video_item["media_url"], headers={"Range": "bytes=invalid"})
    assert invalid_range.status_code == 416
    assert invalid_range.headers["content-range"] == f"bytes */{len(video_bytes)}"
    oversized_range_header = client.get(video_item["media_url"], headers={"Range": "bytes=" + ("9" * 129) + "-"})
    assert oversized_range_header.status_code == 416

    for index in range(21):
        response = client.post(
            f"/api/v1/admin/gallery/uploads?title=Batch%20photo%20{index}",
            content=image_buffer.getvalue(),
            headers={"Content-Type": "image/png", "X-CSRF-Token": csrf_token},
        )
        assert response.status_code == 201


def test_member_editor_cannot_manage_members_and_invalid_photo_url_is_rejected():
    csrf_token = sign_in(role="editor")
    assert client.get("/api/v1/admin/members").status_code == 403
    denied = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Test Member", "position": "Coordinator"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert denied.status_code == 403

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    csrf_token = sign_in(email="admin2@example.edu", role="administrator")
    invalid = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Test Member", "position": "Coordinator", "photo_url": "javascript:alert(1)"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert invalid.status_code == 422


def test_event_registration_hides_registered_events_and_admin_cancellation_restores_visibility(monkeypatch):
    csrf_token = sign_in()
    event_response = client.post(
        "/api/v1/admin/events",
        json={
            "title": "Future Workshop",
            "description": "A practical economics workshop.",
            "starts_at": "2099-01-18T09:00:00Z",
            "location": "Campus Hall",
            "capacity": 1,
            "registration_open": True,
            "status": "published",
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert event_response.status_code == 201
    slug = event_response.json()["data"]["slug"]
    board_csrf = sign_in(email="registration-board@example.edu", role="bod_member")
    approved_event = client.post(
        f"/api/v1/admin/events/{slug}/approval",
        json={"decision": "approved"},
        headers={"X-CSRF-Token": board_csrf},
    )
    assert approved_event.status_code == 200
    csrf_token = log_in_existing("admin@example.edu")
    public_event = client.get(f"/api/v1/events/{slug}")
    assert public_event.status_code == 200
    assert public_event.json()["data"]["remaining_capacity"] == 1

    first_email = "one@example.edu"
    first = client.post(
        f"/api/v1/events/{slug}/register",
        json={"full_name": "First Attendee", "email": first_email, "class": "12", "section": "A", "stream": "Science"},
    )
    second_email = "two@example.edu"
    additional_registration = client.post(
        f"/api/v1/events/{slug}/register",
        json={"full_name": "Second Attendee", "email": second_email, "class": "12", "section": "B", "stream": "Management"},
    )
    assert first.status_code == 201
    assert first.json()["data"]["reference_id"].startswith("EVT-")
    assert additional_registration.status_code == 404

    public_events = client.get("/api/v1/events", params={"period": "all"})
    assert public_events.status_code == 200
    assert public_events.json()["pagination"]["total"] == 0
    assert client.get(f"/api/v1/events/{slug}").status_code == 404
    assert f"/events/{slug}" not in client.get("/sitemap.xml").text

    admin_events = client.get("/api/v1/admin/events")
    assert admin_events.status_code == 200
    assert any(event["slug"] == slug for event in admin_events.json()["data"])

    registrations = client.get(f"/api/v1/admin/events/{slug}/registrations")
    assert registrations.status_code == 200
    assert registrations.json()["pagination"]["total"] == 1
    reference = registrations.json()["data"][0]["reference_id"]
    cancelled = client.put(
        f"/api/v1/admin/events/{slug}/registrations/{reference}",
        json={"status": "cancelled"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert cancelled.status_code == 200
    restored_event = client.get(f"/api/v1/events/{slug}")
    assert restored_event.status_code == 200
    assert restored_event.json()["data"]["remaining_capacity"] == 1
    assert f"/events/{slug}" in client.get("/sitemap.xml").text

    reactivated = client.post(
        f"/api/v1/events/{slug}/register",
        json={"full_name": "First Attendee", "email": first_email, "class": "12", "section": "A", "stream": "Science"},
    )
    assert reactivated.status_code == 201
    assert reactivated.json()["data"]["reference_id"] == reference
    assert client.get(f"/api/v1/events/{slug}").status_code == 404
    assert f"/events/{slug}" not in client.get("/sitemap.xml").text


def test_ongoing_event_registration_saves_class_section_and_stream():
    csrf_token = sign_in()
    now = datetime.now(timezone.utc)
    event_response = client.post(
        "/api/v1/admin/events",
        json={
            "title": "Ongoing Workshop Registration",
            "description": "Registration remains open while the event is in progress.",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
            "location": "Campus Hall",
            "registration_open": True,
            "status": "published",
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert event_response.status_code == 201
    slug = event_response.json()["data"]["slug"]
    board_csrf = sign_in(email="ongoing-registration-board@example.edu", role="bod_member")
    approved_event = client.post(
        f"/api/v1/admin/events/{slug}/approval",
        json={"decision": "approved"},
        headers={"X-CSRF-Token": board_csrf},
    )
    assert approved_event.status_code == 200
    log_in_existing("admin@example.edu")

    missing_details = client.post(
        f"/api/v1/events/{slug}/register",
        json={"full_name": "Ongoing Attendee", "email": "missing-details@example.edu"},
    )
    assert missing_details.status_code == 422
    invalid_stream = client.post(
        f"/api/v1/events/{slug}/register",
        json={
            "full_name": "Ongoing Attendee",
            "email": "invalid-stream@example.edu",
            "class": "12",
            "section": "A",
            "stream": "Arts",
        },
    )
    assert invalid_stream.status_code == 422

    response = client.post(
        f"/api/v1/events/{slug}/register",
        json={
            "full_name": "Ongoing Attendee",
            "email": "ongoing-attendee@example.edu",
            "class": "12",
            "section": "A",
            "stream": "Science",
        },
    )

    assert response.status_code == 201
    db = TestSession()
    try:
        registration = db.query(EventRegistration).filter_by(reference_id=response.json()["data"]["reference_id"]).one()
        assert registration.class_name == "12"
        assert registration.section == "A"
        assert registration.stream == "Science"
    finally:
        db.close()


def test_event_editor_can_manage_events_but_viewer_cannot_change_them():
    csrf_token = sign_in(role="editor")
    payload = {
        "title": "Editor Event",
        "description": "An event managed by the content editor.",
        "starts_at": "2099-02-01T10:00:00Z",
        "location": "Main Campus",
        "status": "draft",
    }
    created = client.post("/api/v1/admin/events", json=payload, headers={"X-CSRF-Token": csrf_token})
    assert created.status_code == 201
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})

    csrf_token = sign_in(email="viewer@example.edu", role="viewer")
    denied = client.post("/api/v1/admin/events", json=payload, headers={"X-CSRF-Token": csrf_token})
    assert denied.status_code == 403


def test_editor_can_manage_gallery_and_announcements_with_publication_scheduling():
    csrf_token = sign_in(role="editor")
    headers = {"X-CSRF-Token": csrf_token}
    gallery = client.post(
        "/api/v1/admin/gallery",
        json={
            "type": "video",
            "title": "Workshop highlights",
            "description": "Highlights from the economics workshop.",
            "media_url": "/assets/workshop.webm",
            "category": "Workshops",
            "is_featured": True,
            "is_published": True,
        },
        headers=headers,
    )
    assert gallery.status_code == 201
    media_slug = gallery.json()["data"]["slug"]
    public_gallery = client.get("/api/v1/gallery?type=video")
    assert public_gallery.status_code == 200
    assert public_gallery.json()["data"][0]["slug"] == media_slug
    assert public_gallery.json()["data"][0]["category"] == "Workshops"
    assert client.get("/api/v1/gallery/categories").json()["data"] == ["Workshops"]

    updated_media = client.put(
        f"/api/v1/admin/gallery/{media_slug}",
        json={
            "type": "video",
            "title": "Workshop highlights edited",
            "media_url": "/assets/workshop.webm",
            "category": "Workshops",
            "is_published": True,
        },
        headers=headers,
    )
    assert updated_media.status_code == 200
    assert updated_media.json()["data"]["title"] == "Workshop highlights edited"

    category = client.post(
        "/api/v1/admin/gallery/categories",
        json={"name": "Special programs"},
        headers=headers,
    )
    assert category.status_code == 201
    category_slug = category.json()["data"]["slug"]
    renamed = client.put(
        f"/api/v1/admin/gallery/categories/{category_slug}",
        json={"name": "Special activities"},
        headers=headers,
    )
    assert renamed.status_code == 200
    assert renamed.json()["data"]["name"] == "Special activities"
    assert client.delete(
        f"/api/v1/admin/gallery/categories/{category_slug}",
        headers=headers,
    ).status_code == 200

    announcement = client.post(
        "/api/v1/admin/announcements",
        json={
            "title": "Society workshop recap",
            "summary": "A short recap of the latest workshop.",
            "body": "Members explored practical market analysis.",
            "category": "News",
            "status": "published",
            "is_featured": True,
        },
        headers=headers,
    )
    scheduled = client.post(
        "/api/v1/admin/announcements",
        json={
            "title": "Scheduled update",
            "body": "This update is not public until its scheduled time.",
            "status": "published",
            "scheduled_at": "2099-01-01T00:00:00Z",
        },
        headers=headers,
    )
    assert announcement.status_code == 201
    assert scheduled.status_code == 201
    board_csrf = sign_in(email="content-board@example.edu", role="bod_member")
    for submitted in (announcement, scheduled):
        assert client.post(
            f"/api/v1/admin/announcements/{submitted.json()['data']['slug']}/approval",
            json={"decision": "approved"},
            headers={"X-CSRF-Token": board_csrf},
        ).status_code == 200
    editor_csrf = log_in_existing("admin@example.edu")
    headers = {"X-CSRF-Token": editor_csrf}
    public_announcements = client.get("/api/v1/announcements")
    assert public_announcements.status_code == 200
    assert [item["title"] for item in public_announcements.json()["data"]] == ["Society workshop recap"]
    assert client.get("/api/v1/announcements/categories").json()["data"] == ["News"]
    assert client.get("/api/v1/announcements?search=market&category=News").json()["pagination"]["total"] == 1
    assert client.get("/api/v1/announcements?search=missing").json()["pagination"]["total"] == 0

    unpublished = client.put(
        f"/api/v1/admin/announcements/{announcement.json()['data']['slug']}",
        json={
            "title": "Society workshop recap",
            "summary": "Updated recap.",
            "body": "Updated workshop details.",
            "category": "News",
            "status": "draft",
        },
        headers=headers,
    )
    assert unpublished.status_code == 200
    assert client.get(f"/api/v1/announcements/{announcement.json()['data']['slug']}").status_code == 404
    deleted_announcement = client.delete(
        f"/api/v1/admin/announcements/{announcement.json()['data']['slug']}",
        headers=headers,
    )
    assert deleted_announcement.status_code == 200
    assert deleted_announcement.json()["data"]["deleted"] is True
    assert client.get("/api/v1/admin/announcements").json()["pagination"]["total"] == 1

    deleted = client.delete(
        f"/api/v1/admin/gallery/{media_slug}",
        headers=headers,
    )
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/gallery/{media_slug}").status_code == 404


def test_gallery_rejects_placeholder_or_unsafe_video_and_viewers_cannot_publish():
    csrf_token = sign_in(role="viewer")
    denied = client.post(
        "/api/v1/admin/announcements",
        json={"title": "Viewer post", "body": "This should not publish."},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert denied.status_code == 403

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    csrf_token = sign_in(email="editor@example.edu", role="editor")
    unsafe = client.post(
        "/api/v1/admin/gallery",
        json={
            "type": "video",
            "title": "Unapproved media",
            "media_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "is_published": True,
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert unsafe.status_code == 422
    assert client.get("/api/v1/events").json()["pagination"]["total"] == 0


def test_permission_record_delete_protects_system_and_assigned_permissions():
    csrf_token = sign_in(email="permission-owner@example.edu", role="super_administrator")
    db = TestSession()
    role = Role(name="custom_permission_holder", label="Permission Holder", is_system=False)
    system_permission = db.query(Permission).filter_by(name="members:read").one()
    assigned_permission = Permission(name="legacy:assigned", description="An assigned legacy grant")
    unused_permission = Permission(name="legacy:unused", description="An unused legacy grant")
    db.add_all([role, assigned_permission, unused_permission])
    db.flush()
    db.add(RolePermission(role_id=role.id, permission_id=assigned_permission.id))
    db.commit()
    system_permission_id = system_permission.id
    assigned_permission_id = assigned_permission.id
    unused_permission_id = unused_permission.id
    db.close()

    listed = client.get("/api/v1/admin/roles")
    assert listed.status_code == 200
    managed_permissions = {item["name"]: item for item in listed.json()["data"]["managed_permissions"]}
    assert managed_permissions["legacy:assigned"]["role_count"] == 1
    assert managed_permissions["legacy:unused"]["role_count"] == 0

    headers = {"X-CSRF-Token": csrf_token}
    assert client.delete(f"/api/v1/admin/permissions/{system_permission_id}", headers=headers).status_code == 409
    assert client.delete(f"/api/v1/admin/permissions/{assigned_permission_id}", headers=headers).status_code == 409
    deleted = client.delete(f"/api/v1/admin/permissions/{unused_permission_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["data"] == {"id": unused_permission_id, "name": "legacy:unused", "deleted": True}

    db = TestSession()
    assert db.get(Permission, unused_permission_id) is None
    assert db.get(Permission, assigned_permission_id) is not None
    assert db.get(Permission, system_permission_id) is not None
    assert db.query(ActivityLog).filter_by(action="delete_permission", entity_reference="legacy:unused").count() == 1
    db.close()


def test_custom_roles_enforce_grants_and_revoke_sessions_when_permissions_change():
    super_csrf = sign_in(email="roles@example.edu", role="super_administrator")
    headers = {"X-CSRF-Token": super_csrf}
    listed = client.get("/api/v1/admin/roles")
    assert listed.status_code == 200
    assert any(item["name"] == "members:read" and item["assignable_to_custom_role"] for item in listed.json()["data"]["permissions"])

    forbidden = client.post(
        "/api/v1/admin/roles",
        json={"label": "Restricted Role", "permissions": ["accounts:manage"]},
        headers=headers,
    )
    assert forbidden.status_code == 422
    created = client.post(
        "/api/v1/admin/roles",
        json={"label": "Directory Reader", "permissions": ["members:read"]},
        headers=headers,
    )
    assert created.status_code == 201
    role = created.json()["data"]
    assert role["name"] == "custom_directory_reader"
    assert role["permissions"] == ["members:read"]
    db = TestSession()
    role_record = db.query(Role).filter_by(id=role["id"]).one()
    db.add(User(
        display_name="Custom Reader",
        email="reader@example.edu",
        login_id="reader",
        password_hash=PasswordHasher().hash("test-password-at-least-12"),
        role=role_record.name,
        role_id=role_record.id,
    ))
    db.commit()
    db.close()
    reader_login = complete_login(client.post("/api/v1/auth/login", json={"login_id": "reader", "password": "test-password-at-least-12"}))
    assert reader_login.status_code == 200
    assert reader_login.json()["data"]["user"]["permissions"] == ["members:read"]
    read_headers = {"X-CSRF-Token": reader_login.json()["data"]["csrf_token"]}
    assert client.get("/api/v1/admin/members").status_code == 200
    denied_mutation = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Test Person", "position": "Member"},
        headers=read_headers,
    )
    assert denied_mutation.status_code == 403

    client.post("/api/v1/auth/logout", headers=read_headers)
    super_csrf = log_in_existing("roles@example.edu")
    headers = {"X-CSRF-Token": super_csrf}
    updated = client.put(
        f"/api/v1/admin/roles/{role['id']}",
        json={"label": "Directory Editor", "permissions": ["members:manage"]},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["permissions"] == ["members:manage"]

    # Existing sessions for the changed role are revoked; a fresh sign-in gets
    # the new grant and can perform the protected write.
    reader_login = complete_login(client.post("/api/v1/auth/login", json={"login_id": "reader", "password": "test-password-at-least-12"}))
    assert reader_login.status_code == 200
    reader_headers = {"X-CSRF-Token": reader_login.json()["data"]["csrf_token"]}
    member = client.post(
        "/api/v1/admin/members",
        json={"full_name": "Test Person", "position": "Member"},
        headers=reader_headers,
    )
    assert member.status_code == 201

    client.post("/api/v1/auth/logout", headers=reader_headers)
    super_csrf = log_in_existing("roles@example.edu")
    headers = {"X-CSRF-Token": super_csrf}
    immutable = client.put(
        "/api/v1/admin/roles/1",
        json={"label": "Renamed System Role", "permissions": []},
        headers=headers,
    )
    assert immutable.status_code == 409
    in_use_delete = client.delete(f"/api/v1/admin/roles/{role['id']}", headers=headers)
    assert in_use_delete.status_code == 409
    unused = client.post(
        "/api/v1/admin/roles",
        json={"label": "Unused Role", "permissions": []},
        headers=headers,
    )
    assert unused.status_code == 201
    removed = client.delete(f"/api/v1/admin/roles/{unused.json()['data']['id']}", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["data"]["deleted"] is True


def test_custom_role_management_is_forbidden_without_roles_permission():
    csrf = sign_in(email="ordinary-admin@example.edu", role="administrator")
    assert client.get("/api/v1/admin/roles").status_code == 403
    denied = client.post(
        "/api/v1/admin/roles",
        json={"label": "Unauthorized", "permissions": ["members:read"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 403


def test_audit_entry_can_only_be_deleted_by_super_admin_and_delete_is_logged():
    db = TestSession()
    entry = ActivityLog(action="login", entity_type="user", entity_reference="audit-delete-target", metadata_json={})
    protected_entry = ActivityLog(action="delete_audit_record", entity_type="audit", entity_reference="protected", metadata_json={})
    db.add_all([entry, protected_entry])
    db.commit()
    entry_id = entry.id
    protected_entry_id = protected_entry.id
    db.close()

    administrator_csrf = sign_in(email="audit-delete-admin@example.edu", role="administrator")
    denied = client.delete(
        f"/api/v1/admin/audit/{entry_id}",
        headers={"X-CSRF-Token": administrator_csrf},
    )
    assert denied.status_code == 403

    super_csrf = sign_in(email="audit-delete-super@example.edu", role="super_administrator")
    assert client.delete(f"/api/v1/admin/audit/{entry_id}").status_code == 403
    protected = client.delete(
        f"/api/v1/admin/audit/{protected_entry_id}",
        headers={"X-CSRF-Token": super_csrf},
    )
    assert protected.status_code == 409

    deleted = client.delete(
        f"/api/v1/admin/audit/{entry_id}",
        headers={"X-CSRF-Token": super_csrf},
    )
    assert deleted.status_code == 200
    assert deleted.json()["data"] == {"id": entry_id, "deleted": True}

    db = TestSession()
    assert db.get(ActivityLog, entry_id) is None
    assert db.get(ActivityLog, protected_entry_id) is not None
    deletion_log = db.query(ActivityLog).filter_by(
        action="delete_audit_record", entity_type="audit", entity_reference=str(entry_id)
    ).one()
    assert deletion_log.metadata_json["deleted_action"] == "login"
    db.close()


def test_clear_audit_log_requires_super_admin_and_retains_cleanup_history():
    db = TestSession()
    db.add_all([
        ActivityLog(action="login", entity_type="user", entity_reference="clear-one", metadata_json={}),
        ActivityLog(action="update_member", entity_type="member", entity_reference="clear-two", metadata_json={}),
        ActivityLog(action="delete_audit_record", entity_type="audit", entity_reference="prior", metadata_json={}),
    ])
    db.commit()
    db.close()

    administrator_csrf = sign_in(email="audit-clear-admin@example.edu", role="administrator")
    denied = client.delete("/api/v1/admin/audit", headers={"X-CSRF-Token": administrator_csrf})
    assert denied.status_code == 403

    super_csrf = sign_in(email="audit-clear-super@example.edu", role="super_administrator")
    assert client.delete("/api/v1/admin/audit").status_code == 403
    db = TestSession()
    deletable_count = db.query(ActivityLog).filter(
        ActivityLog.action.notin_(("delete_audit_record", "clear_audit_log"))
    ).count()
    db.close()
    cleared = client.delete("/api/v1/admin/audit", headers={"X-CSRF-Token": super_csrf})

    assert cleared.status_code == 200
    assert cleared.json()["data"]["deleted_count"] == deletable_count
    db = TestSession()
    assert db.query(ActivityLog).filter(ActivityLog.action == "login").count() == 0
    assert db.query(ActivityLog).filter(ActivityLog.action == "update_member").count() == 0
    assert db.query(ActivityLog).filter_by(action="delete_audit_record").count() == 1
    cleanup = db.query(ActivityLog).filter_by(action="clear_audit_log").one()
    assert cleanup.metadata_json["deleted_count"] == deletable_count
    db.close()


def test_recycle_bin_restores_members_and_events_without_publishing_them():
    csrf_token = sign_in()
    deleted_at = datetime.now(timezone.utc)
    db = TestSession()
    db.add_all([
        Member(
            slug="recycle-member",
            full_name="Recycle Member",
            position="Alumni",
            is_active=True,
            deleted_at=deleted_at,
        ),
        Event(
            slug="recycle-event",
            title="Restored Event",
            description="Previously published event",
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            location="Campus",
            registration_open=True,
            status="published",
            approval_status="approved",
            deleted_at=deleted_at,
        ),
    ])
    db.commit()
    db.close()

    listing = client.get("/api/v1/admin/recycle-bin?limit=1")
    assert listing.status_code == 200
    assert listing.json()["pagination"] == {"offset": 0, "limit": 1, "total": 2}
    assert len(listing.json()["data"]) == 1

    headers = {"X-CSRF-Token": csrf_token}
    restored_member = client.post(
        "/api/v1/admin/recycle-bin/member/recycle-member/restore",
        headers=headers,
    )
    restored_event = client.post(
        "/api/v1/admin/recycle-bin/event/recycle-event/restore",
        headers=headers,
    )
    assert restored_member.status_code == 200
    assert restored_event.status_code == 200
    db = TestSession()
    member = db.query(Member).filter_by(slug="recycle-member").one()
    event = db.query(Event).filter_by(slug="recycle-event").one()
    assert member.deleted_at is None
    assert member.is_active is False
    assert event.deleted_at is None
    assert event.status == "draft"
    assert event.approval_status == "not_required"
    assert event.registration_open is False
    assert db.query(ActivityLog).filter_by(action="restore").count() == 2
    db.close()


def test_recycle_bin_restore_requires_csrf_and_resource_permission():
    db = TestSession()
    db.add(Member(
        slug="protected-recycle-member",
        full_name="Protected Member",
        position="Alumni",
        deleted_at=datetime.now(timezone.utc),
    ))
    db.commit()
    db.close()

    csrf_token = sign_in(email="reviewer@example.edu", role="bod_member")
    path = "/api/v1/admin/recycle-bin/member/protected-recycle-member/restore"
    assert client.get("/api/v1/admin/recycle-bin").status_code == 403
    assert client.post(path).status_code == 403
    assert client.post(path, headers={"X-CSRF-Token": csrf_token}).status_code == 403
    db = TestSession()
    assert db.query(Member).filter_by(slug="protected-recycle-member").one().deleted_at is not None
    db.close()


def test_recycle_bin_permanent_delete_removes_event_registrations_and_audits():
    csrf_token = sign_in()
    db = TestSession()
    event = Event(
        slug="permanent-delete-event",
        title="Permanently deleted event",
        description="This event has already been moved to the recycle bin.",
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        location="Campus",
        status="draft",
        deleted_at=datetime.now(timezone.utc),
    )
    db.add(event)
    db.flush()
    db.add(EventRegistration(
        reference_id="REG-PERMANENT-DELETE",
        event_id=event.id,
        full_name="Registered Visitor",
        email="registered@example.edu",
    ))
    db.commit()
    db.close()

    response = client.delete(
        "/api/v1/admin/recycle-bin/event/permanent-delete-event",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {"type": "event", "reference": "permanent-delete-event", "deleted": True}
    db = TestSession()
    assert db.query(Event).filter_by(slug="permanent-delete-event").count() == 0
    assert db.query(EventRegistration).filter_by(reference_id="REG-PERMANENT-DELETE").count() == 0
    assert db.query(ActivityLog).filter_by(
        action="permanent_delete", entity_type="event", entity_reference="permanent-delete-event"
    ).count() == 1
    db.close()


def test_empty_recycle_bin_requires_csrf_and_clears_deleted_records_and_uploads(monkeypatch, tmp_path):
    csrf_token = sign_in()
    filename = "a" * 32 + ".jpg"
    image_path = tmp_path / filename
    image_path.write_bytes(b"test-image")
    shared_filename = "b" * 32 + ".png"
    shared_image_path = tmp_path / shared_filename
    shared_image_path.write_bytes(b"shared-image")
    monkeypatch.setattr(main_module, "MEDIA_DIRECTORY", tmp_path)
    db = TestSession()
    deleted_at = datetime.now(timezone.utc)
    event = Event(
        slug="empty-bin-event",
        title="Recycle event",
        description="Deleted event",
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        location="Campus",
        status="draft",
        deleted_at=deleted_at,
    )
    db.add_all([
        Member(slug="empty-bin-member", full_name="Recycle member", position="Member", deleted_at=deleted_at),
        event,
        Announcement(slug="empty-bin-announcement", title="Recycle announcement", body="Deleted", deleted_at=deleted_at),
        GalleryItem(
            slug="empty-bin-photo", media_type="photo", title="Recycle photo", media_url=f"/media/{filename}",
            is_published=False, deleted_at=deleted_at,
        ),
        GalleryItem(
            slug="empty-bin-shared-photo", media_type="photo", title="Shared recycle photo",
            media_url=f"/media/{shared_filename}", is_published=False, deleted_at=deleted_at,
        ),
        GalleryItem(
            slug="keep-shared-photo", media_type="photo", title="Still-used photo",
            media_url=f"/media/{shared_filename}", is_published=True,
        ),
        SiteContent(slug="empty-bin-content", section="home", title="Recycle content", body="Deleted", deleted_at=deleted_at),
        Member(slug="keep-member", full_name="Active member", position="Member"),
    ])
    db.flush()
    db.add(EventRegistration(
        reference_id="REG-EMPTY-BIN",
        event_id=event.id,
        full_name="Registered Visitor",
        email="empty-bin@example.edu",
    ))
    db.commit()
    db.close()

    assert client.delete("/api/v1/admin/recycle-bin").status_code == 403
    response = client.delete("/api/v1/admin/recycle-bin", headers={"X-CSRF-Token": csrf_token})

    assert response.status_code == 200
    assert response.json()["data"]["deleted_count"] == 6
    assert response.json()["data"]["deleted_by_type"] == {
        "member": 1, "event": 1, "announcement": 1, "gallery_item": 2, "site_content": 1,
    }
    assert not image_path.exists()
    assert shared_image_path.exists()
    db = TestSession()
    assert db.query(Member).filter_by(slug="keep-member").count() == 1
    assert db.query(Member).filter_by(slug="empty-bin-member").count() == 0
    assert db.query(Event).filter_by(slug="empty-bin-event").count() == 0
    assert db.query(EventRegistration).filter_by(reference_id="REG-EMPTY-BIN").count() == 0
    assert db.query(Announcement).filter_by(slug="empty-bin-announcement").count() == 0
    assert db.query(GalleryItem).filter_by(slug="empty-bin-photo").count() == 0
    assert db.query(GalleryItem).filter_by(slug="empty-bin-shared-photo").count() == 0
    assert db.query(GalleryItem).filter_by(slug="keep-shared-photo").count() == 1
    assert db.query(SiteContent).filter_by(slug="empty-bin-content").count() == 0
    assert db.query(ActivityLog).filter_by(action="permanent_delete").count() == 6
    assert db.query(ActivityLog).filter_by(action="empty", entity_type="recycle_bin").count() == 1
    db.close()


def test_empty_recycle_bin_rejects_users_without_every_management_permission():
    db = TestSession()
    db.add(Member(
        slug="editor-empty-bin-member",
        full_name="Protected Member",
        position="Member",
        deleted_at=datetime.now(timezone.utc),
    ))
    db.commit()
    db.close()
    csrf_token = sign_in(email="editor@example.edu", role="editor")

    response = client.delete("/api/v1/admin/recycle-bin", headers={"X-CSRF-Token": csrf_token})

    assert response.status_code == 403
    db = TestSession()
    assert db.query(Member).filter_by(slug="editor-empty-bin-member").one().deleted_at is not None
    db.close()
