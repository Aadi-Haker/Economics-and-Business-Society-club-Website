"""Add the Super Administrator custom-role management grant.

Revision ID: 0015_custom_role_management
Revises: 0014_restore_executive_director_portrait_path
"""
from alembic import op
import sqlalchemy as sa


revision = "0015_custom_role_management"
down_revision = "0014_restore_executive_director_portrait_path"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String))
    permissions = sa.table("permissions", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("description", sa.String))
    grants = sa.table("role_permissions", sa.column("id", sa.Integer), sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer))

    permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == "roles:manage")).scalar_one_or_none()
    if permission_id is None:
        bind.execute(sa.insert(permissions).values(
            name="roles:manage",
            description="Create custom roles and manage their permission grants",
        ))
        permission_id = bind.execute(
            sa.select(permissions.c.id).where(permissions.c.name == "roles:manage")
        ).scalar_one()

    role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == "super_administrator")).scalar_one_or_none()
    if role_id is not None and bind.execute(
        sa.select(grants.c.id).where(grants.c.role_id == role_id, grants.c.permission_id == permission_id)
    ).first() is None:
        bind.execute(sa.insert(grants).values(role_id=role_id, permission_id=permission_id))


def downgrade():
    bind = op.get_bind()
    permissions = sa.table("permissions", sa.column("id", sa.Integer), sa.column("name", sa.String))
    grants = sa.table("role_permissions", sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer))
    permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == "roles:manage")).scalar_one_or_none()
    if permission_id is not None:
        bind.execute(sa.delete(grants).where(grants.c.permission_id == permission_id))
        bind.execute(sa.delete(permissions).where(permissions.c.id == permission_id))
