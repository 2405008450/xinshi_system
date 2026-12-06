"""仅创建汇率设置与审计新表；首次写入已核验的参考汇率，不覆盖现有设置。"""
import argparse
from pathlib import Path
import socket
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def apply_migration(connection):
    from sqlalchemy import select
    from currency_settings import CurrencyRateSettings,CurrencyRateAudit,DEFAULT_RATES
    from chat_time import now
    for model in (CurrencyRateSettings,CurrencyRateAudit):model.__table__.create(connection,checkfirst=True)
    settings=CurrencyRateSettings.__table__;audit=CurrencyRateAudit.__table__
    if connection.execute(select(settings.c.id).where(settings.c.id==1)).first():return
    at=now()
    connection.execute(settings.insert().values(id=1,rates=DEFAULT_RATES,revision=1,updated_at=at,updated_by=None,updated_by_name='系统初始化'))
    connection.execute(audit.insert().values(revision=1,changes=[dict(currency=code,before=None,after=value) for code,value in DEFAULT_RATES.items()],
        reason='2026-12-06初始化：官方最新2026-12-04中间价；BRL/IDR采用中国银行2026-12-06中行折算价',actor_id=None,actor_name='系统初始化',created_at=at))

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True)
    parser.add_argument('--expected-commit',required=True)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    roots={'william':Path(r'D:\xinshi_system'),'pc':Path(r'E:\xinshi_system')}
    if roots.get(socket.gethostname().lower())!=ROOT or Path.cwd().resolve()!=ROOT:raise SystemExit('主机或项目目录不匹配')
    if Path(sys.executable).absolute()!=ROOT/'.venv/Scripts/python.exe':raise SystemExit('请使用项目虚拟环境')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if commit!=args.expected_commit:raise SystemExit('Git提交不匹配')
    from tools.local_startup_config import startup_config
    import os
    from dotenv import dotenv_values
    startup_config({**dotenv_values(ROOT/'.env'),**os.environ})
    from database import engine
    from sqlalchemy import inspect,text
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('数据库目标不匹配')
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}')
    with engine.begin() as connection:
        if not args.check_only:
            connection.execute(text("SET LOCAL lock_timeout='5s'"));connection.execute(text("SET LOCAL statement_timeout='30s'"))
            connection.execute(text('SELECT pg_advisory_xact_lock(261206001)'))
            apply_migration(connection)
        for table in ('currency_rate_settings','currency_rate_audit'):print(f'{table}_exists={inspect(connection).has_table(table)}')

if __name__=='__main__':run()
