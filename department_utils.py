"""部门名称兼容处理。"""

from typing import Optional

ADMIN_DEPARTMENT_NAMES = ("行政与财务部", "行政部", "行政部门")

DEPARTMENT_ALIASES = {
    "行政部": ADMIN_DEPARTMENT_NAMES[0],
    "行政部门": ADMIN_DEPARTMENT_NAMES[0],
    "招聘项目": "其他",
    "翻译部": "IT部",
}


def normalize_department(value: Optional[str]) -> Optional[str]:
    """将历史部门名称转换为当前名称。"""
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return ""
    return DEPARTMENT_ALIASES.get(normalized, normalized)


def department_filter_values(value: str, db=None, aliases=None) -> tuple[str, ...]:
    """返回查询某部门时需要兼容的当前值和历史值。

    批量换算多个部门时由调用方传入同一份 ``aliases``，避免每个名称都重新查询部门表。
    """
    if aliases is None:
        aliases = DEPARTMENT_ALIASES
        if db is not None and hasattr(db,'connection'):
            from department_service import alias_map
            aliases = alias_map(db)
    normalized = aliases.get(value.strip(), normalize_department(value)) or ""
    legacy_values = [
        legacy
        for legacy, current in aliases.items()
        if current == normalized
    ]
    return tuple(dict.fromkeys([normalized, *legacy_values]))
