"""仅创建客户档案经理关联表、约束及索引，可重复运行。"""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TARGET = '43.132.156.72:15432/xinshi_system'


def apply_migration(connection):
    from client_account_manager import ClientAccountManager

    ClientAccountManager.__table__.create(connection, checkfirst=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--confirm-target', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()

    roots = {'william': Path(r'D:\xinshi_system'), 'pc': Path(r'E:\xinshi_system')}
    host = socket.gethostname()
    if (roots.get(host.lower()) != ROOT or Path.cwd().resolve() != ROOT
            or Path(sys.executable).resolve() != ROOT / '.venv/Scripts/python.exe'):
        raise SystemExit('主机、目录或项目虚拟环境不匹配')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if commit != args.expected_commit:
        raise SystemExit('Git 提交不匹配')

    from sqlalchemy import inspect, text
    from database import engine
    from client_account_manager import ClientAccountManager

    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED', '').strip().lower() in {'1', 'true', 'yes', 'on'}:
        raise SystemExit('请先关闭启动自动迁移')
    target = f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if engine.url.get_backend_name() != 'postgresql' or target != TARGET or target != args.confirm_target:
        raise SystemExit('数据库目标不匹配')
    print(f'host={host} project={ROOT} commit={commit} target={target}')
    with engine.begin() as connection:
        if args.check_only:
            connection.execute(text('SET TRANSACTION READ ONLY'))
        else:
            connection.execute(text("SET LOCAL lock_timeout='5s'"))
            connection.execute(text("SET LOCAL statement_timeout='30s'"))
            apply_migration(connection)
        table_name = ClientAccountManager.__tablename__
        exists = inspect(connection).has_table(table_name)
    print(f'{table_name}_exists={exists}')


if __name__ == '__main__':
    run()
