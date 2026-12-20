from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import EventAssignment, Permission, Role, RolePermission, User


def get_role(db: Session, role_name: str) -> Role:
    role = db.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        raise HTTPException(status_code=503, detail="The role catalog is unavailable")
    return role


def set_user_role(db: Session, user: User, role_name: str) -> None:
    role = get_role(db, role_name)
    user.role = role.name
    user.role_id = role.id
    user.role_record = role


def has_permission(db: Session, user: User, permission_name: str) -> bool:
    role_id = user.role_id
    if role_id is None:
        role_id = db.scalar(select(Role.id).where(Role.name == user.role))
    if role_id is None:
        return False
    return db.scalar(
        select(RolePermission.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(RolePermission.role_id == role_id, Permission.name == permission_name)
        .limit(1)
    ) is not None


def list_user_permissions(db: Session, user: User) -> list[str]:
    role_id = user.role_id
    if role_id is None:
        role_id = db.scalar(select(Role.id).where(Role.name == user.role))
    if role_id is None:
        return []
    return list(db.scalars(
        select(Permission.name)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role_id)
        .order_by(Permission.name)
    ).all())


def is_bod_reviewer(db: Session, user: User) -> bool:
    return has_permission(db, user, "events:approve") and not has_permission(db, user, "accounts:manage")


def has_event_assignment(db: Session, user: User, event_id: int) -> bool:
    return db.scalar(
        select(EventAssignment.id).where(
            EventAssignment.user_id == user.id,
            EventAssignment.event_id == event_id,
        ).limit(1)
    ) is not None


def require_event_assignment(db: Session, user: User, event_id: int) -> None:
    if not has_event_assignment(db, user, event_id):
        raise HTTPException(status_code=404, detail="Event not found")


def require_permission(db: Session, user: User, permission_name: str) -> None:
    if user.role == "member" and user.must_change_password:
        raise HTTPException(status_code=403, detail="Complete your required password update before continuing")
    if not has_permission(db, user, permission_name):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action")


def require_any_permission(db: Session, user: User, *permission_names: str) -> None:
    if user.role == "member" and user.must_change_password:
        raise HTTPException(status_code=403, detail="Complete your required password update before continuing")
    if not any(has_permission(db, user, permission_name) for permission_name in permission_names):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
