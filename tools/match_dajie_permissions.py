"""用户明确授权：仅为大杰补齐瑞珠已有的角色；默认只读预览。"""
import argparse,json,socket,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))


def run():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');parser.add_argument('--expected-commit',required=True);args=parser.parse_args()
    if socket.gethostname().lower()!='william' or Path.cwd().resolve()!=ROOT or ROOT!=Path(r'D:\xinshi_system'):raise SystemExit('主机或目录不匹配')
    if subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
    from database import engine
    from sqlalchemy import text
    from datetime import datetime,timezone,timedelta
    if (engine.url.host,engine.url.port,engine.url.database)!=('43.132.156.72',15432,'xinshi_system'):raise SystemExit('数据库目标不匹配')
    with engine.begin() as db:
        db.execute(text("SET LOCAL lock_timeout='5s'"));db.execute(text("SET LOCAL statement_timeout='15s'"))
        people=db.execute(text("SELECT id,username FROM app_user WHERE username IN ('dajie','ruizhu') AND is_active=true AND is_deleted=false FOR UPDATE")).mappings().all()
        ids={p['username']:p['id'] for p in people}
        if len(ids)!=2:raise SystemExit('在用账号不唯一')
        roles={name:set(db.execute(text('SELECT role_id FROM user_role WHERE user_id=:uid'),dict(uid=uid)).scalars()) for name,uid in ids.items()}
        if not roles['ruizhu'] or roles['dajie']-roles['ruizhu']:raise SystemExit('存在额外角色差异，停止自动合并')
        missing=roles['ruizhu']-roles['dajie']
        result=dict(time=datetime.now(timezone(timedelta(hours=8))).isoformat(),source='ruizhu',target='dajie',before=sorted(map(str,roles['dajie'])),after=sorted(map(str,roles['ruizhu'])),added=len(missing),applied=args.apply)
        if args.apply:
            for role_id in missing:db.execute(text('INSERT INTO user_role (id,user_id,role_id) VALUES (gen_random_uuid(),:uid,:rid) ON CONFLICT (user_id,role_id) DO NOTHING'),dict(uid=ids['dajie'],rid=role_id))
            from permission_registry import PERMISSION_CODES
            codes={name:set(db.execute(text('SELECT DISTINCT permission_code FROM role_permission rp JOIN user_role ur ON ur.role_id=rp.role_id WHERE ur.user_id=:uid'),dict(uid=uid)).scalars())&set(PERMISSION_CODES) for name,uid in ids.items()}
            if codes['dajie']!=codes['ruizhu'] or 'projects:read' not in codes['dajie']:raise RuntimeError('权限核验失败，事务回滚')
            result['permission_count']=len(codes['dajie'])
            (ROOT/'tmp/permissions-dajie-20261130.json').write_text(json.dumps(result,ensure_ascii=True,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':run()
