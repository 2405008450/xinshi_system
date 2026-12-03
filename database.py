import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import Request

from database_pool_policy import application_name,pool_options,install_idle_session_timeout
from database_schema_cache import install_schema_introspection_cache
from performance_monitoring import install_sqlalchemy_performance_hooks, ObservedQueuePool

load_dotenv(Path(__file__).resolve().parent / ".env")


DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "xinshi_system")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    if not DB_PASSWORD:
        raise RuntimeError("DB_PASSWORD or DATABASE_URL environment variable is not set")
    DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("postgresql"):
    engine_options.update(poolclass=ObservedQueuePool, **pool_options())
    engine_options["connect_args"] = {
        # 局域网经公网连接云端数据库：TCP keepalive 防止 NAT/防火墙静默回收空闲连接，
        # 避免 pre_ping 失败后重新握手与认证（多次公网往返）。
        "keepalives": 1,
        "keepalives_idle": int(os.getenv("DB_KEEPALIVES_IDLE_SECONDS", "30")),
        "keepalives_interval": int(os.getenv("DB_KEEPALIVES_INTERVAL_SECONDS", "10")),
        "keepalives_count": int(os.getenv("DB_KEEPALIVES_COUNT", "3")),
        "connect_timeout": 5,
        "application_name": application_name("business"),
        "options": " ".join(
            [
                "-c timezone=Asia/Hong_Kong",
                f"-c statement_timeout={int(os.getenv('DB_STATEMENT_TIMEOUT_MS', '30000'))}",
                f"-c lock_timeout={int(os.getenv('DB_LOCK_TIMEOUT_MS', '5000'))}",
                f"-c idle_in_transaction_session_timeout={int(os.getenv('DB_IDLE_TRANSACTION_TIMEOUT_MS', '60000'))}",
            ]
        )
    }
engine = create_engine(DATABASE_URL, **engine_options)
if DATABASE_URL.startswith("postgresql"):
    # 迁移就绪探测（has_table/get_columns）在公网数据库下每次约 16ms，按进程缓存“已存在”的结果。
    install_schema_introspection_cache(engine)
install_sqlalchemy_performance_hooks(engine)
install_idle_session_timeout(engine)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db(request: Request = None):
    db = SessionLocal()
    db.info['number_tokens'] = request.headers.get('X-Business-Number-Leases', '[]') if request else '[]'
    db.info['project_date_adjustments'] = request.headers.get('X-Project-Date-Adjustments', '[]') if request else '[]'
    import json
    try:
        plans=json.loads(request.headers.get('X-Finance-Note-Sync-Plans','[]')) if request else []
    except (ValueError,TypeError):plans=[]
    db.info['finance_note_sync_plans']=[value for value in plans if isinstance(value,str) and len(value)==64][:100] if isinstance(plans,list) else []
    try:
        yield db
    finally:
        db.close()
