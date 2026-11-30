"""仅创建考勤规则审计及开拓工作完成状态表；不修改既有表。"""
import argparse
from pathlib import Path
import socket
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def apply_migration(connection):
    from workflow_extension_models import DevelopmentWorkCompletion
    from attendance_recalculation import AttendanceRuleAudit
    from file_preview_office import FileOfficePreviewSession
    from employee_identity import EmployeeIdentity
    for model in (DevelopmentWorkCompletion, AttendanceRuleAudit, FileOfficePreviewSession, EmployeeIdentity):
        model.__table__.create(connection, checkfirst=True)


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True)
    parser.add_argument('--expected-commit',required=True)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    roots={'william':Path(r'D:\xinshi_system'),'pc':Path(r'E:\xinshi_system')}
    if roots.get(socket.gethostname().lower())!=ROOT or Path.cwd().resolve()!=ROOT or Path(sys.executable).resolve()!=ROOT/'.venv/Scripts/python.exe':raise SystemExit('主机、目录或虚拟环境不匹配')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if commit!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    import main  # noqa: F401 仅注册模型
    import os
    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED','').lower() in ('1','true','yes','on'):raise SystemExit('必须关闭启动自动迁移')
    from database import engine
    from sqlalchemy import inspect,text
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('数据库目标不匹配')
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}')
    with engine.begin() as connection:
        if not args.check_only:
            connection.execute(text("SET LOCAL lock_timeout='5s'"));connection.execute(text("SET LOCAL statement_timeout='30s'"))
            apply_migration(connection)
        print({name:inspect(connection).has_table(name) for name in ('resource_development_work_completion','attendance_rule_audit','file_office_preview_session','employee_identity')})
    print('check only' if args.check_only else 'table ready; historical tasks unchanged')


if __name__=='__main__':run()
