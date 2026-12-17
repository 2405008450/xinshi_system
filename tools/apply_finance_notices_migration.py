"""创建四类项目共用的财务须知栏目和附件表，保留既有表及业务数据。"""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys

from sqlalchemy import inspect, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TABLES = ('finance_notice_section', 'finance_notice_attachment')


def apply_migration(connection):
    from finance_notice_models import FinanceNoticeSection, FinanceNoticeAttachment

    for model in (FinanceNoticeSection, FinanceNoticeAttachment):
        table = model.__table__
        table.create(connection, checkfirst=True)
        columns = {column['name'] for column in inspect(connection).get_columns(table.name)}
        if not set(table.columns.keys()) <= columns:
            raise RuntimeError(f'财务须知表结构验证失败：{table.name}')


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target', required=True)
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    host = socket.gethostname()
    roots = {'william': Path(r'D:\xinshi_system'), 'pc': Path(r'E:\xinshi_system')}
    if roots.get(host.lower()) != ROOT or Path.cwd().resolve() != ROOT:
        raise SystemExit('主机或项目目录不匹配')
    if Path(sys.executable).absolute() != ROOT / '.venv/Scripts/python.exe':
        raise SystemExit('请使用项目虚拟环境')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if commit != args.expected_commit:
        raise SystemExit('Git 提交不匹配')

    from database import engine

    target = f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target != args.confirm_target or target != '43.132.156.72:15432/xinshi_system':
        raise SystemExit('数据库目标不匹配')
    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED', '').lower() not in {'0', 'false', 'off', 'no'}:
        raise SystemExit('必须关闭启动自动迁移')
    print(f'host={host} project={ROOT} commit={commit} target={target} tables={TABLES}')
    with engine.begin() as connection:
        if args.check_only:
            print({name: inspect(connection).has_table(name) for name in TABLES})
            return
        connection.execute(text("SET LOCAL lock_timeout='5s'"))
        connection.execute(text("SET LOCAL statement_timeout='30s'"))
        apply_migration(connection)
    print(f'财务须知表创建和校验完成：{target} {TABLES}')


if __name__ == '__main__':
    run()
