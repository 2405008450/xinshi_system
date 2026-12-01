"""仅修复已授权2026年11月考勤及历史管理/管培生晚餐免扣；默认回滚预览。"""
import argparse,json,os,socket,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dinner-users',default='',help='仅填写用户已确认的管培生账号，空值不修复晚餐');parser.add_argument('--apply',action='store_true');parser.add_argument('--expected-commit',required=True)
    args=parser.parse_args()
    roots={'william':Path(r'D:\xinshi_system'),'pc':Path(r'E:\xinshi_system')}
    if roots.get(socket.gethostname().lower())!=ROOT or Path.cwd().resolve()!=ROOT or Path(sys.executable).resolve()!=ROOT/'.venv/Scripts/python.exe':raise SystemExit('主机、目录或虚拟环境不匹配')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    if commit!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    import main
    from database import engine,SessionLocal
    if (engine.url.host,engine.url.port,engine.url.database)!=('43.132.156.72',15432,'xinshi_system'):raise SystemExit('数据库目标不匹配')
    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED','').lower() in ('1','true','on','yes'):raise SystemExit('启动自动迁移须关闭')
    from datetime import date
    from models import AppUser
    from sqlalchemy import text
    from attendance_recalculation import recalculate,audit,AttendanceRuleAudit
    from attendance_clock import Clock,serialize,dinner_confirmation_required
    from attendance_models import AttendanceDelayStart
    from fastapi.encoders import jsonable_encoder
    with SessionLocal() as db:
        db.execute(text("SET LOCAL lock_timeout='5s'"));db.execute(text("SET LOCAL statement_timeout='120s'"))
        actor=db.query(AppUser).filter_by(username='williamzhao').one()
        start,end=date(2026,11,1),date(2026,11,30)
        usernames=[name.strip() for name in args.dinner_users.split(',') if name.strip()]
        exempt_ids={row.id for row in db.query(AppUser).filter(AppUser.username.in_(usernames))} if usernames else set()
        if len(exempt_ids)!=len(set(usernames)):raise RuntimeError('管培生账号不唯一')
        if exempt_ids:
            from employee_identity import write as write_identity
            for person in db.query(AppUser).filter(AppUser.id.in_(exempt_ids)):
                write_identity(db,person,True,actor.id)
            db.flush()
        restored=sum(20 for row in db.query(Clock).filter(Clock.check_out.is_not(None),Clock.day<=end) if row.user_id in exempt_ids and row.shift_snapshot.get('code')=='management' and not row.shift_snapshot.get('dinner_exempt') and not row.confirmations.get('legacy_completed') and row.confirmations.get('dinner_eaten') is True and dinner_confirmation_required(row.day,row.check_out) and not row.shift_snapshot.get('dinner_already_deducted'))
        before={str(row.id):serialize(row) for row in db.query(Clock).filter(Clock.day>=start,Clock.day<=end)}
        result=recalculate(db,actor,start,end,reason='用户2026-11-30授权：修正11月调班、延迟上班及请假统计')
        for row in db.query(Clock).filter(Clock.check_out.is_not(None),Clock.day<=end).with_for_update():
            if row.user_id not in exempt_ids or row.shift_snapshot.get('code')!='management' or row.shift_snapshot.get('dinner_exempt'):continue
            old=dict(row.shift_snapshot);new={**old,'dinner_exempt':True}
            audit(db,actor,row,old,new,'用户2026-11-30授权：历史管培生晚餐20分钟免扣')
            row.shift_snapshot=new
        db.flush()
        changed_metrics=0
        for row in db.query(Clock).filter(Clock.day>=start,Clock.day<=end):
            value=serialize(row);old=before.get(str(row.id),{})
            if any(old.get(key)!=value.get(key) for key in ('late_minutes','overtime_minutes','dinner_deduction_minutes')):changed_metrics+=1
        result.update(changed_metrics=changed_metrics,historical_dinner_exempt_minutes=restored,mode='applied' if args.apply else 'preview_rolled_back')
        if args.apply:db.commit()
        else:db.rollback()
        print(json.dumps(dict(host=socket.gethostname(),project=str(ROOT),commit=commit,target='43.132.156.72:15432/xinshi_system',result=result),ensure_ascii=True))


if __name__=='__main__':run()
