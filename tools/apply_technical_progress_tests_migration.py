"""仅创建技术进度测试情况快照表，不修改既有表和业务数据。"""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def apply_migration(connection):
    import technical_development  # 注册新表引用的既有任务元数据。
    from technical_progress_tests import ProgressTestDetails
    TABLES = [ProgressTestDetails.__table__]
    for table in TABLES: table.create(connection, checkfirst=True)


def run():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target', required=True)
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    if {'william': Path(r'D:\xinshi_system'), 'pc': Path(r'E:\xinshi_system')}.get(socket.gethostname().lower()) != ROOT or Path.cwd().resolve() != ROOT or Path(sys.executable).resolve() != ROOT / '.venv/Scripts/python.exe': raise SystemExit('主机、目录或虚拟环境不匹配')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if commit != args.expected_commit: raise SystemExit('Git 提交不匹配')
    from dotenv import dotenv_values
    from tools.local_startup_config import startup_config
    startup_config({**dotenv_values(ROOT / '.env'), **os.environ})
    from database import engine
    from sqlalchemy import inspect, text
    from technical_progress_tests import ProgressTestDetails
    TABLES = [ProgressTestDetails.__table__]
    target = f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target != args.confirm_target or target != '43.132.156.72:15432/xinshi_system': raise SystemExit('数据库目标不匹配')
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}')
    with engine.begin() as connection:
        if args.check_only:
            print({table.name: inspect(connection).has_table(table.name) for table in TABLES}); return
        connection.execute(text("SET LOCAL lock_timeout='5s'")); connection.execute(text("SET LOCAL statement_timeout='30s'"))
        apply_migration(connection)
    print('technical_progress_test_details：已就绪；未修改既有表和业务数据。')


if __name__ == '__main__': run()
