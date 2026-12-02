"""工作报告统一按主部门、人员排列，分页前完成排序。"""
from sqlalchemy import case, func
from models import AppUser
from department_service import alias_map


def department_order(db):
    aliases = alias_map(db)
    primary = func.coalesce(func.nullif(func.trim(AppUser.department), ''), '未分配部门')
    return case(aliases, value=primary, else_=primary) if aliases else primary


def person_order(db):
    return (department_order(db), func.coalesce(func.nullif(AppUser.full_name, ''), AppUser.username), AppUser.username, AppUser.id)
