"""离职交接手续数据库表幂等建表与默认模板初始化脚本。

用法：
    E:\\xinshi_system\\.venv\\Scripts\\python.exe tools/migrate_offboarding_tables.py
"""
from __future__ import annotations

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from database import engine
from offboarding_models import (
    DEFAULT_CHECKLIST_TEMPLATES,
    OffboardingActionLog,
    OffboardingAttachment,
    OffboardingCase,
    OffboardingChecklistItem,
    OffboardingChecklistTemplate,
)


TABLES = [
    OffboardingCase.__table__,
    OffboardingChecklistTemplate.__table__,
    OffboardingChecklistItem.__table__,
    OffboardingAttachment.__table__,
    OffboardingActionLog.__table__,
]


def ensure_offboarding_tables(target_engine=None) -> list[str]:
    bind = target_engine or engine
    inspector = inspect(bind)
    existing = set(inspector.get_table_names())
    created = []
    for table in TABLES:
        if table.name not in existing:
            table.create(bind=bind, checkfirst=True)
            created.append(table.name)
    return created


def seed_default_templates(db: Session) -> int:
    existing_count = db.query(OffboardingChecklistTemplate).count()
    if existing_count > 0:
        return 0
    for item in DEFAULT_CHECKLIST_TEMPLATES:
        db.add(OffboardingChecklistTemplate(**item))
    db.commit()
    return len(DEFAULT_CHECKLIST_TEMPLATES)


def main() -> None:
    created = ensure_offboarding_tables(engine)
    with Session(engine) as db:
        seeded = seed_default_templates(db)
    print(f"offboarding tables created: {created or 'none (already exists)'}")
    print(f"default checklist templates seeded: {seeded}")


if __name__ == '__main__':
    main()
