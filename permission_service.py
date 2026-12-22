from uuid import UUID
from chat_catalog_read import catalog_cached

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from models import AppUser, Role, RolePermission, UserRole
from permission_registry import ALL_PERMISSION, PERMISSION_CODES, SUPER_ROLE_NAMES, validate_permission_codes


def get_role_permission_codes(db: Session, role_id: UUID) -> list[str]:
    return [
        row.permission_code
        for row in (
            db.query(RolePermission.permission_code)
            .filter(RolePermission.role_id == role_id)
            .filter(RolePermission.permission_code.in_(PERMISSION_CODES))
            .order_by(RolePermission.permission_code)
            .all()
        )
    ]


def set_role_permission_codes(db: Session, role_id: UUID, codes: list[str]) -> list[str]:
    normalized = validate_permission_codes(codes)
    role = db.query(Role).filter(Role.id == role_id).first()
    if role is None:
        raise LookupError("角色不存在")
    if role.role_name in SUPER_ROLE_NAMES:
        raise ValueError("超级管理员固定拥有全部权限，无需单独配置")

    db.query(RolePermission).filter(RolePermission.role_id == role_id).delete(
        synchronize_session=False
    )
    db.add_all(
        RolePermission(role_id=role_id, permission_code=code)
        for code in normalized
    )
    db.commit()
    return normalized


@catalog_cached
def get_user_permission_codes(db: Session, user_id: UUID) -> list[str]:
    from chat_metadata_cache import get_or_load

    def _load() -> tuple[str, ...]:
        role_names = {
            row.role_name
            for row in (
                db.query(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.id)
                .filter(UserRole.user_id == user_id)
                .all()
            )
        }
        if not SUPER_ROLE_NAMES.isdisjoint(role_names):
            return (ALL_PERMISSION,)

        rows = (
            db.query(RolePermission.permission_code)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .filter(UserRole.user_id == user_id)
            .filter(RolePermission.permission_code.in_(PERMISSION_CODES))
            .distinct()
            .order_by(RolePermission.permission_code)
            .all()
        )
        codes = {row.permission_code for row in rows}
        from hr_access import can_manage_hr
        if can_manage_hr(db, db.get(AppUser, user_id)):
            codes.update({'system:users:read', 'system:organization:write'})
        return tuple(sorted(codes))

    return list(get_or_load(db, 'user_permissions', str(user_id), _load))


def user_has_permission(db: Session, user_id: UUID, permission_code: str) -> bool:
    permissions = get_user_permission_codes(db, user_id)
    return ALL_PERMISSION in permissions or permission_code in permissions


def project_read_role_condition():
    """给集合查询复用 projects:read 的角色口径，行政与财务部附加权限不包含此权限。"""
    return role_permission_condition('projects:read')


def role_permission_condition(code):
    """按角色授权或超级管理员筛选，不含行政与财务部的附加权限。"""
    return select(UserRole.user_id).join(Role, UserRole.role_id == Role.id).outerjoin(
        RolePermission, RolePermission.role_id == Role.id,
    ).where(
        UserRole.user_id == AppUser.id,
        or_(Role.role_name.in_(SUPER_ROLE_NAMES), RolePermission.permission_code == code),
    ).exists()
