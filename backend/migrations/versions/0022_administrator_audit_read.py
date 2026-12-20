"""Grant the Administrator role read access to audit records.

Revision ID: 0022_administrator_audit_read
Revises: 0021_login_ids
"""
import sqlalchemy as sa
from alembic import op


revision = "0022_administrator_audit_read"
down_revision = "0021_login_ids"
branch_labels = None
depends_on = None


def _role_permission_ids(bind):
    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String))
    permissions = sa.table("permissions", sa.column("id", sa.Integer), sa.column("name", sa.String))
    role_permissions = sa.table(
        "role_permissions",
        sa.column("id", sa.Integer),
        sa.column("role_id", sa.Integer),
        sa.column("permission_id", sa.Integer),
    )
    role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == "administrator")).scalar_one_or_none()
    permission_id = bind.execute(
        sa.select(permissions.c.id).where(permissions.c.name == "audit:read")
    ).scalar_one_or_none()
    return role_permissions, role_id, permission_id


def upgrade():
    bind = op.get_bind()
    if not all(sa.inspect(bind).has_table(name) for name in ("roles", "permissions", "role_permissions")):
        return

    role_permissions, role_id, permission_id = _role_permission_ids(bind)
    if role_id is None or permission_id is None:
        return
    exists = bind.execute(
        sa.select(role_permissions.c.id).where(
            role_permissions.c.role_id == role_id,
            role_permissions.c.permission_id == permission_id,
        )
    ).first()
    if not exists:
        bind.execute(sa.insert(role_permissions).values(role_id=role_id, permission_id=permission_id))


def downgrade():
    bind = op.get_bind()
    if not all(sa.inspect(bind).has_table(name) for name in ("roles", "permissions", "role_permissions")):
        return

    role_permissions, role_id, permission_id = _role_permission_ids(bind)
    if role_id is not None and permission_id is not None:
        bind.execute(sa.delete(role_permissions).where(
            role_permissions.c.role_id == role_id,
            role_permissions.c.permission_id == permission_id,
        ))