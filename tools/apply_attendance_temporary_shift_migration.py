"""只创建单日临时调班表及唯一约束，可重复执行；不改既有表和业务记录。"""
import argparse,socket,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def apply_migration(connection):
    from attendance_temporary_shift import TemporaryShift
    TemporaryShift.__table__.create(connection,checkfirst=True)
    from employee_identity import EmployeeIdentityPeriod
    EmployeeIdentityPeriod.__table__.create(connection,checkfirst=True)
    from system_change_audit import SystemChangeAudit
    SystemChangeAudit.__table__.create(connection,checkfirst=True)

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True);parser.add_argument('--expected-commit',required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    roots={'william':Path(r'D:\xinshi_system'),'pc':Path(r'E:\xinshi_system')}
    if roots.get(socket.gethostname().lower())!=ROOT or Path.cwd().resolve()!=ROOT or Path(sys.executable).resolve()!=ROOT/'.venv/Scripts/python.exe':raise SystemExit('主机、目录或项目虚拟环境不匹配')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if commit!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    import os
    from dotenv import dotenv_values
    from tools.local_startup_config import startup_config
    startup_config({**dotenv_values(ROOT/'.env'),**os.environ})
    from database import engine
    from sqlalchemy import inspect,text
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('目标数据库不匹配')
    print(f'host={socket.gethostname()} root={ROOT} commit={commit} target={target} auto_migration=off')
    with engine.begin() as connection:
        exists={name:inspect(connection).has_table(name) for name in ('attendance_temporary_shift','employee_identity_period','system_change_audit')}
        if args.check_only:print(exists);return
        connection.execute(text("SET LOCAL lock_timeout='5s'"));connection.execute(text("SET LOCAL statement_timeout='30s'"))
        apply_migration(connection)
        assert inspect(connection).has_table('attendance_temporary_shift')
    print('attendance_temporary_shift + employee_identity_period + system_change_audit ready; existing tables and business records unchanged')

if __name__=='__main__':run()
