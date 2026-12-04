"""显式创建 AI 平台绑定表 `translation_project_ai_sync`，不修改现有项目表或历史数据。"""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def apply_migration(connection):
    from translation_ai_sync_models import TranslationProjectAiSync
    TranslationProjectAiSync.__table__.create(connection, checkfirst=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target', required=True, help='必须与数据库目标完全匹配，不包含用户名或密码')
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    expected_python = ROOT / '.venv' / 'Scripts' / 'python.exe'
    if socket.gethostname().lower() != 'pc' or ROOT != Path(r'E:\xinshi_system') or Path.cwd().resolve() != ROOT or Path(sys.executable).resolve() != expected_python:
        raise SystemExit('主机、项目目录、工作目录或虚拟环境不匹配')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if commit != args.expected_commit:
        raise SystemExit('Git 提交不匹配')

    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.engine import make_url

    raw_url = os.environ.get('TRANSLATION_AI_SYNC_MIGRATION_DATABASE_URL', '').strip()
    dispose_engine = False
    if raw_url:
        url = make_url(raw_url)
        if url.get_backend_name() == 'sqlite':
            database = Path(url.database or '').resolve()
            if not url.database or url.database == ':memory:' or not database.is_relative_to(ROOT):
                raise SystemExit('SQLite 数据库必须是项目目录内的隔离文件')
            target = f'sqlite:///{database.as_posix()}'
        else:
            if url.get_backend_name() != 'postgresql' or not url.host or not url.database:
                raise SystemExit('只允许显式指定的隔离 SQLite 或 PostgreSQL 数据库')
            target = f'{url.host}:{url.port or 5432}/{url.database}'
        if target != args.confirm_target:
            raise SystemExit('数据库目标不匹配')
        import models  # 仅注册依赖表元数据，不执行建表或应用启动。
        engine = create_engine(url)
        dispose_engine = True
        is_pg = url.get_backend_name() == 'postgresql'
    else:
        import main  # 仅注册模型，不执行启动迁移。
        from database import engine
        target = f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
        if target != args.confirm_target or target != '43.132.156.72:15432/xinshi_system':
            raise SystemExit('数据库目标不匹配')
        is_pg = True

    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}')
    try:
        with engine.begin() as connection:
            if args.check_only:
                print('translation_project_ai_sync_exists=' + str(inspect(connection).has_table('translation_project_ai_sync')))
                return
            if is_pg:
                connection.execute(text("SET LOCAL lock_timeout='5s'"))
                connection.execute(text("SET LOCAL statement_timeout='30s'"))
            apply_migration(connection)
        print('translation_project_ai_sync ready; existing project tables unchanged')
    finally:
        if dispose_engine:
            engine.dispose()


if __name__ == '__main__':
    run()
