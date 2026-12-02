"""仅创建聊天保存来源关联表，不修改既有表。"""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chat_saved_sources import ChatSavedSource
def apply_migration(connection):
    ChatSavedSource.__table__.create(connection,checkfirst=True)
if __name__=='__main__':
    import argparse,socket,subprocess
    from sqlalchemy import inspect,text
    parser=argparse.ArgumentParser();parser.add_argument('--confirm-target',required=True);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    from database import engine
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('数据库目标不匹配')
    commit=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip()
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}')
    with engine.begin() as connection:
        if not args.check_only:
            connection.execute(text("SET LOCAL lock_timeout='5s'"));connection.execute(text("SET LOCAL statement_timeout='30s'"))
            apply_migration(connection)
        print({'chat_saved_source':inspect(connection).has_table('chat_saved_source')})
    print('check only' if args.check_only else 'table ready; existing tables and historical data unchanged')
