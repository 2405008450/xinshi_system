"""仅初始化个人工作报告分类及常用类型表，不修改既有表及历史报告。"""
import argparse
import socket
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def apply_migration(connection):
    import task_models
    from work_report_custom_categories import ReportCustomCategory,ReportTypePreference
    for model in (ReportCustomCategory,ReportTypePreference):
        model.__table__.create(connection,checkfirst=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True)
    parser.add_argument('--expected-commit',required=True)
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    from database import engine
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or commit!=args.expected_commit:
        raise RuntimeError('数据库目标或Git提交不符，停止')
    print(f'Host={socket.gethostname()}; Directory={Path.cwd()}; Git={commit}; Target={target}; Tables=work_report_custom_category,work_report_type_preference')
    if not args.check_only:
        with engine.begin() as connection:apply_migration(connection)
        print('Created/verified both private category tables; existing tables and report records unchanged')

if __name__=='__main__':main()
