"""仅创建未完成任务扩展表，不修改既有表或历史记录。"""
import argparse,socket,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def apply_migration(connection):
    import task_models
    from work_report_unfinished import DailyReportUnfinished
    DailyReportUnfinished.__table__.create(connection,checkfirst=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True);parser.add_argument('--expected-commit',required=True);parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args()
    from database import engine
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or commit!=args.expected_commit:raise RuntimeError('数据库目标或Git提交不符，停止')
    print(f'Host={socket.gethostname()}; Directory={Path.cwd()}; Git={commit}; Target={target}; Table=daily_report_unfinished')
    if not args.check_only:
        with engine.begin() as connection:apply_migration(connection)
        print('Created/verified daily_report_unfinished; existing tables and business records unchanged')

if __name__=='__main__':main()
