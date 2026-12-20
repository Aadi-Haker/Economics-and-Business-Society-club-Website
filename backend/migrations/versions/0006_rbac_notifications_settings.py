"""Add normalized role permissions, notification records, and settings.

Revision ID: 0006_platform_support
Revises: 0005_site_content
"""
from alembic import op
import sqlalchemy as sa

from app.models import Notification, Permission, Role, RolePermission, SystemSetting


revision = "0006_platform_support"
down_revision = "0005_site_content"
branch_labels = None
depends_on = None


ROLES = {
    "super_administrator": "Super Administrator",
    "administrator": "Administrator",
    "editor": "Editor",
    "viewer": "Viewer",
}
PERMISSIONS = {
    "dashboard:view": "View the administrative dashboard",
    "applications:manage": "Review and update membership applications",
    "contacts:manage": "Review and update contact messages",
    "members:manage": "Create and update committee members",
    "events:manage": "Create events and manage registrations",
    "gallery:manage": "Manage gallery media and categories",
    "announcements:manage": "Publish and manage announcements",
    "site_content:manage": "Manage public page content",
    "reports:generate": "Generate administrative exports",
    "accounts:manage": "Invite and manage administrator accounts",
    "audit:read": "View administrative activity records",
    "settings:manage": "Change platform configuration",
}
ROLE_PERMISSIONS = {
    "super_administrator": set(PERMISSIONS),
    "administrator": set(PERMISSIONS) - {"accounts:manage", "audit:read", "settings:manage"},
    "editor": {"dashboard:view", "events:manage", "gallery:manage", "announcements:manage", "site_content:manage"},
    "viewer": {"dashboard:view"},
}


def upgrade():
    bind = op.get_bind()
    for table in (Role.__table__, Permission.__table__, RolePermission.__table__, Notification.__table__, SystemSetting.__table__):
        table.create(bind=bind, checkfirst=True)

    roles = Role.__table__
    permissions = Permission.__table__
    assignments = RolePermission.__table__
    role_ids = {}
    permission_ids = {}

    for name, label in ROLES.items():
        role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == name)).scalar_one_or_none()
        if role_id is None:
            role_id = bind.execute(sa.insert(roles).values(name=name, label=label, is_system=True)).inserted_primary_key[0]
        role_ids[name] = role_id

    for name, description in PERMISSIONS.items():
        permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == name)).scalar_one_or_none()
        if permission_id is None:
            permission_id = bind.execute(sa.insert(permissions).values(name=name, description=description)).inserted_primary_key[0]
        permission_ids[name] = permission_id

    for role_name, permission_names in ROLE_PERMISSIONS.items():
        for permission_name in permission_names:
            exists = bind.execute(
                sa.select(assignments.c.id).where(
                    assignments.c.role_id == role_ids[role_name],
                    assignments.c.permission_id == permission_ids[permission_name],
                )
            ).first()
            if not exists:
                bind.execute(sa.insert(assignments).values(role_id=role_ids[role_name], permission_id=permission_ids[permission_name]))


def downgrade():
    bind = op.get_bind()
    for table in (SystemSetting.__table__, Notification.__table__, RolePermission.__table__, Permission.__table__, Role.__table__):
        table.drop(bind=bind, checkfirst=True)
