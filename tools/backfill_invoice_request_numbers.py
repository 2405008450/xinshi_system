"""按原发送日期补齐四类历史开票需求编号；默认只读，--apply 显式执行。"""
import argparse,json,os,socket,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target',required=True)
    parser.add_argument('--expected-commit',required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    if socket.gethostname().lower()!='william' or Path.cwd().resolve()!=ROOT or Path(sys.executable).resolve()!=ROOT/'.venv/Scripts/python.exe':
        raise SystemExit('主机、目录或项目虚拟环境不匹配')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,cwd=ROOT).strip()
    if commit!=args.expected_commit:raise SystemExit('Git 提交不匹配')
    import main  # register existing models only; no startup hooks
    from database import engine,SessionLocal
    from sqlalchemy import text
    from annotation_progress_time import business_now
    from invoice_request_backfill import backfill
    if os.getenv('LOCAL_SCHEMA_MIGRATIONS_ENABLED','').lower() in ('true','1','yes','on'):raise SystemExit('必须关闭自动迁移')
    target=f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if target!=args.confirm_target or target!='43.132.156.72:15432/xinshi_system':raise SystemExit('数据库目标不匹配')
    print(f'host={socket.gethostname()} project={ROOT} commit={commit} target={target}',flush=True)
    with SessionLocal() as db:
        db.execute(text("SET LOCAL lock_timeout='5s'"))
        if not args.apply:db.execute(text('SET TRANSACTION READ ONLY'))
        result=backfill(db,apply=args.apply)
        if args.apply:
            receipt=ROOT/'logs'/('invoice-number-backfill-'+business_now().strftime('%Y%m%d-%H%M%S')+'.json')
            receipt.parent.mkdir(exist_ok=True)
            audit=dict(state='pending',target=target,commit=commit,at=business_now().isoformat(),**result)
            receipt.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
            db.commit()
            receipt.write_text(json.dumps({**audit,'state':'committed'},ensure_ascii=False,indent=2),encoding='utf-8')
            verify=backfill(db,apply=False)
            if verify['missing_requests']:raise RuntimeError('补号后仍有缺号记录，请检查')
        else:db.rollback()
    print(json.dumps(dict(mode='applied' if args.apply else 'read_only',missing_requests=result['missing_requests'],by_module=result['by_module']),ensure_ascii=False),flush=True)
    if args.apply:print('所有原发送日期、接收人、回执、状态和文件均保留；未发送通知；重复检查缺号数=0',flush=True)


if __name__=='__main__':run()
