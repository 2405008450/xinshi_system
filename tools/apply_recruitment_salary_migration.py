"""仅创建候选人薪资附加表及必要约束，不改变现有表。"""
import argparse,os,socket,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def apply_migration(connection):
    from recruitment_candidate_salary import RecruitmentCandidateSalary
    RecruitmentCandidateSalary.__table__.create(connection,checkfirst=True)

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True)
    parser.add_argument('--expected-commit',required=True)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    expected_root={'william':Path('D:/xinshi_system'),'pc':Path('E:/xinshi_system')}.get(socket.gethostname().lower())
    if expected_root!=ROOT or Path.cwd().resolve()!=ROOT or Path(sys.executable).resolve()!=ROOT/'.venv/Scripts/python.exe':raise SystemExit('主机、目录或项目解释器不匹配')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if commit!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    import main
    from database import engine
    from sqlalchemy import inspect,text
    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED','').lower() in ('true','1','yes','on'):raise SystemExit('须关闭自动迁移')
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('数据库目标不匹配')
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}',flush=True)
    with engine.begin() as connection:
        connection.execute(text('SET TRANSACTION READ ONLY') if args.check_only else text("SET LOCAL lock_timeout='5s'"))
        if not args.check_only:apply_migration(connection)
        print('recruitment_candidate_salary_exists='+str(inspect(connection).has_table('recruitment_candidate_salary')),flush=True)
    print('只读检查完成' if args.check_only else '建表完成；现有表及业务数据未修改',flush=True)

if __name__=='__main__':run()
