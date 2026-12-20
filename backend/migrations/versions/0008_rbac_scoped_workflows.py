"""Normalize user roles and add scoped workflow records.

Revision ID: 0008_rbac_scoped_workflows
Revises: 0007_contact_replies
"""
import hashlib
import re

from alembic import op
import sqlalchemy as sa

from app import models
from app.rbac_catalog import PERMISSION_DESCRIPTIONS, ROLE_LABELS, ROLE_PERMISSION_NAMES


revision = "0008_rbac_scoped_workflows"
down_revision = "0007_contact_replies"
branch_labels = None
depends_on = None


ROLES = ROLE_LABELS
PERMISSIONS = PERMISSION_DESCRIPTIONS
STATE_TABLE = "rbac_0008_created_objects"


def _migration_state(bind):
    return sa.table(
        STATE_TABLE,
        sa.column("object_name", sa.String),
    )


def _record_created(bind, object_name):
    state = _migration_state(bind)
    exists = bind.execute(sa.select(state.c.object_name).where(state.c.object_name == object_name)).first()
    if not exists:
        bind.execute(sa.insert(state).values(object_name=object_name))


def _record_revoked(bind, object_name):
    _record_created(bind, f"revoked:{object_name}")


def _has_column(bind, table_name, column_name):
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name) and column_name in {
        column["name"] for column in inspector.get_columns(table_name)
    }


def _has_index(bind, table_name, index_name):
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name) and any(
        index["name"] == index_name for index in inspector.get_indexes(table_name)
    )


def _has_check_constraint(bind, table_name, constraint_name):
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name) and any(
        constraint.get("name") == constraint_name for constraint in inspector.get_check_constraints(table_name)
    )


def _role_name_for_legacy(raw_role):
    role_name = raw_role or "legacy_unknown"
    if re.fullmatch(r"[a-z][a-z0-9_]{0,39}", role_name):
        return role_name
    return f"legacy_{hashlib.sha256(role_name.encode('utf-8')).hexdigest()[:16]}"


def _ensure_role(bind, roles, name, label):
    role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == name)).scalar_one_or_none()
    if role_id is None:
        result = bind.execute(sa.insert(roles).values(name=name, label=label[:80], is_system=True))
        role_id = result.inserted_primary_key[0]
        _record_created(bind, f"role:{name}")
    return role_id


def upgrade():
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(STATE_TABLE):
        op.create_table(
            STATE_TABLE,
            sa.Column("object_name", sa.String(length=120), primary_key=True),
        )
    roles = models.Role.__table__
    permissions = models.Permission.__table__
    role_permissions = models.RolePermission.__table__
    users = sa.table("users", sa.column("id", sa.Integer), sa.column("role", sa.String), sa.column("role_id", sa.Integer))

    user_columns = {column["name"]: column for column in sa.inspect(bind).get_columns("users")}
    user_foreign_keys = sa.inspect(bind).get_foreign_keys("users")
    has_role_foreign_key = any(
        foreign_key.get("referred_table") == "roles" and foreign_key.get("constrained_columns") == ["role_id"]
        for foreign_key in user_foreign_keys
    )
    missing_user_columns = {"role_id", "must_change_password"} - set(user_columns)
    if missing_user_columns or ("role_id" in user_columns and not has_role_foreign_key):
        with op.batch_alter_table("users") as batch_op:
            if "role_id" in missing_user_columns:
                batch_op.add_column(sa.Column("role_id", sa.Integer(), nullable=True))
                _record_created(bind, "column:users:role_id")
            if "must_change_password" in missing_user_columns:
                batch_op.add_column(sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False))
                _record_created(bind, "column:users:must_change_password")
            if "role_id" in missing_user_columns or not has_role_foreign_key:
                batch_op.create_foreign_key("fk_users_role_id_roles", "roles", ["role_id"], ["id"], ondelete="RESTRICT")
                _record_created(bind, "foreign_key:users:fk_users_role_id_roles")
    if not _has_index(bind, "users", "ix_users_role_id"):
        op.create_index("ix_users_role_id", "users", ["role_id"])
        _record_created(bind, "index:users:ix_users_role_id")

    for table_name in ("events", "announcements"):
        if not _has_column(bind, table_name, "approval_status"):
            op.add_column(
                table_name,
                sa.Column("approval_status", sa.String(length=20), server_default="not_required", nullable=False),
            )
            _record_created(bind, f"column:{table_name}:approval_status")
        index_name = f"ix_{table_name}_approval_status"
        if not _has_index(bind, table_name, index_name):
            op.create_index(index_name, table_name, ["approval_status"])
            _record_created(bind, f"index:{table_name}:{index_name}")

    role_ids = {name: _ensure_role(bind, roles, name, label) for name, label in ROLES.items()}
    user_rows = bind.execute(sa.select(users.c.id, users.c.role)).all()
    for user_id, raw_role in user_rows:
        role_name = _role_name_for_legacy(raw_role)
        role_id = role_ids.get(role_name)
        if role_id is None:
            role_id = _ensure_role(bind, roles, role_name, f"Legacy role: {raw_role or 'unknown'}")
            role_ids[role_name] = role_id
        bind.execute(sa.update(users).where(users.c.id == user_id).values(role_id=role_id))
    user_role_column = next(column for column in sa.inspect(bind).get_columns("users") if column["name"] == "role_id")
    if user_role_column["nullable"]:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column("role_id", existing_type=sa.Integer(), nullable=False)
        _record_created(bind, "nullable:users:role_id")

    for name, description in PERMISSIONS.items():
        permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == name)).scalar_one_or_none()
        if permission_id is None:
            result = bind.execute(sa.insert(permissions).values(name=name, description=description))
            permission_id = result.inserted_primary_key[0]
            _record_created(bind, f"permission:{name}")

    existing_permissions = bind.execute(sa.select(permissions.c.id, permissions.c.name)).all()
    all_permission_ids = {name: permission_id for permission_id, name in existing_permissions}
    for role_name, permission_names in ROLE_PERMISSION_NAMES.items():
        role_id = role_ids[role_name]
        for permission_name in permission_names:
            permission_id = all_permission_ids.get(permission_name)
            if permission_id is None:
                continue
            exists = bind.execute(
                sa.select(role_permissions.c.id).where(
                    role_permissions.c.role_id == role_id,
                    role_permissions.c.permission_id == permission_id,
                )
            ).first()
            if not exists:
                bind.execute(sa.insert(role_permissions).values(role_id=role_id, permission_id=permission_id))
                _record_created(bind, f"grant:{role_name}:{permission_name}")

    dashboard_permission_id = all_permission_ids.get("dashboard:view")
    if dashboard_permission_id is not None:
        for legacy_name in ("editor", "viewer"):
            revoked = bind.execute(
                sa.delete(role_permissions).where(
                    role_permissions.c.role_id == role_ids[legacy_name],
                    role_permissions.c.permission_id == dashboard_permission_id,
                )
            )
            if revoked.rowcount:
                _record_revoked(bind, f"{legacy_name}:dashboard:view")


    events = sa.table("events", sa.column("status", sa.String), sa.column("approval_status", sa.String))
    announcements = sa.table("announcements", sa.column("status", sa.String), sa.column("approval_status", sa.String))
    bind.execute(sa.update(events).where(events.c.status == "published").values(approval_status="approved"))
    bind.execute(sa.update(announcements).where(announcements.c.status == "published").values(approval_status="approved"))
    for table_name, constraint_name in (
        ("events", "ck_event_approval_status"),
        ("announcements", "ck_announcement_approval_status"),
    ):
        if not _has_check_constraint(bind, table_name, constraint_name):
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.create_check_constraint(
                    constraint_name,
                    "approval_status IN ('not_required', 'pending', 'approved', 'rejected')",
                )
            _record_created(bind, f"check:{table_name}:{constraint_name}")

    for table in (
        models.MemberProfile.__table__,
        models.EventAssignment.__table__,
        models.EventTask.__table__,
        models.EventApproval.__table__,
        models.AnnouncementApproval.__table__,
    ):
        if not sa.inspect(bind).has_table(table.name):
            table.create(bind=bind)
            _record_created(bind, f"table:{table.name}")


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(STATE_TABLE):
        return
    state = _migration_state(bind)
    created = {
        row[0] for row in bind.execute(sa.select(state.c.object_name)).all()
    }
    role_permissions = models.RolePermission.__table__
    permissions = models.Permission.__table__
    roles = models.Role.__table__

    for table_name in (
        "announcement_approvals", "event_approvals", "event_tasks", "event_assignments", "member_profiles",
    ):
        if f"table:{table_name}" in created and inspector.has_table(table_name):
            op.drop_table(table_name)

    for table_name, constraint_name in (
        ("announcements", "ck_announcement_approval_status"),
        ("events", "ck_event_approval_status"),
    ):
        if f"check:{table_name}:{constraint_name}" in created:
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.drop_constraint(constraint_name, type_="check")

    for object_name in created:
        if not object_name.startswith("index:"):
            continue
        _, table_name, index_name = object_name.split(":", 2)
        if sa.inspect(bind).has_table(table_name) and _has_index(bind, table_name, index_name):
            op.drop_index(index_name, table_name=table_name)

    user_fields = [
        name for name in ("must_change_password", "role_id")
        if f"column:users:{name}" in created and _has_column(bind, "users", name)
    ]
    if "foreign_key:users:fk_users_role_id_roles" in created or user_fields:
        with op.batch_alter_table("users") as batch_op:
            if "foreign_key:users:fk_users_role_id_roles" in created:
                batch_op.drop_constraint("fk_users_role_id_roles", type_="foreignkey")
            for name in user_fields:
                batch_op.drop_column(name)
    elif "nullable:users:role_id" in created and _has_column(bind, "users", "role_id"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column("role_id", existing_type=sa.Integer(), nullable=True)

    for table_name in ("announcements", "events"):
        if f"column:{table_name}:approval_status" in created and _has_column(bind, table_name, "approval_status"):
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.drop_column("approval_status")

    for object_name in created:
        if object_name.startswith("grant:"):
            _, role_name, permission_name = object_name.split(":", 2)
            role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == role_name)).scalar_one_or_none()
            permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == permission_name)).scalar_one_or_none()
            if role_id is not None and permission_id is not None:
                bind.execute(sa.delete(role_permissions).where(
                    role_permissions.c.role_id == role_id,
                    role_permissions.c.permission_id == permission_id,
                ))
        elif object_name.startswith("revoked:"):
            _, role_name, permission_name = object_name.split(":", 2)
            role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == role_name)).scalar_one_or_none()
            permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == permission_name)).scalar_one_or_none()
            if role_id is not None and permission_id is not None:
                exists = bind.execute(sa.select(role_permissions.c.id).where(
                    role_permissions.c.role_id == role_id,
                    role_permissions.c.permission_id == permission_id,
                )).first()
                if not exists:
                    bind.execute(sa.insert(role_permissions).values(role_id=role_id, permission_id=permission_id))

    for object_name in created:
        if not object_name.startswith("permission:"):
            continue
        permission_name = object_name.split(":", 1)[1]
        permission_id = bind.execute(sa.select(permissions.c.id).where(permissions.c.name == permission_name)).scalar_one_or_none()
        if permission_id is not None:
            bind.execute(sa.delete(role_permissions).where(role_permissions.c.permission_id == permission_id))
            bind.execute(sa.delete(permissions).where(permissions.c.id == permission_id))

    for object_name in created:
        if not object_name.startswith("role:"):
            continue
        role_name = object_name.split(":", 1)[1]
        role_id = bind.execute(sa.select(roles.c.id).where(roles.c.name == role_name)).scalar_one_or_none()
        if role_id is not None:
            role_is_referenced = False
            if _has_column(bind, "users", "role_id"):
                users = sa.table("users", sa.column("role_id", sa.Integer))
                role_is_referenced = bind.execute(
                    sa.select(sa.literal(1)).select_from(users).where(users.c.role_id == role_id).limit(1)
                ).first() is not None
            if not role_is_referenced:
                bind.execute(sa.delete(role_permissions).where(role_permissions.c.role_id == role_id))
                bind.execute(sa.delete(roles).where(roles.c.id == role_id))

    op.drop_table(STATE_TABLE)