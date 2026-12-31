"""仅新建开发/AI项目表及其索引，重复执行时核验现有结构。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text
from database import engine
from development_models import DevelopmentProject, DevelopmentProjectMember
from customer_contracts import DevelopmentContract


def ensure_table(connection, table):
    created = not inspect(connection).has_table(table.name)
    table.create(connection, checkfirst=True)
    inspector = inspect(connection)
    if set(table.columns.keys()) - {c['name'] for c in inspector.get_columns(table.name)}:
        raise RuntimeError('已有表字段不完整，停止操作')
    if {idx.name for idx in table.indexes} - {idx['name'] for idx in inspector.get_indexes(table.name)}:
        raise RuntimeError('索引不完整，停止操作')
    return created


def apply(connection):
    return {model.__tablename__: ensure_table(connection, model.__table__)
            for model in (DevelopmentProject, DevelopmentContract, DevelopmentProjectMember)}


if __name__ == '__main__':
    url = engine.url
    if (url.host, url.port, url.database) != ('43.132.156.72', 15432, 'xinshi_system'):
        raise SystemExit('数据库目标不符')
    with engine.begin() as connection:
        if connection.scalar(text('select current_database()')) != url.database:
            raise SystemExit('当前数据库不符')
        created = apply(connection)
    for table, changed in created.items():
        print(table, 'created' if changed else 'verified')
