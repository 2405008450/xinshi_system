"""只新建 AI 订阅账号相关的两张表，不改动已有表。

用法（本地开发机）：
    $env:APP_ENV = "development"
    $env:LOCAL_SCHEMA_MIGRATIONS_ENABLED = "true"
    .\\.venv\\Scripts\\python.exe -m tools.migrate_ai_subscriptions
    Remove-Item Env:LOCAL_SCHEMA_MIGRATIONS_ENABLED
"""
from sqlalchemy import inspect

from tools.run_runtime_migrations import require_local_migration_environment


def main() -> None:
    require_local_migration_environment()
    import main as app_main  # noqa: F401 注册全部模型，保证外键 app_user 可解析
    import ai_subscriptions
    import ai_api_usage
    from database import engine

    before = set(inspect(engine).get_table_names())
    ai_subscriptions.create_tables(engine)
    after = set(inspect(engine).get_table_names())
    for table in ai_subscriptions.TABLES + ai_api_usage.TABLES:
        state = '已存在，跳过' if table.name in before else ('已创建' if table.name in after else '创建失败')
        print(f'{table.name}: {state}')


if __name__ == '__main__':
    main()
