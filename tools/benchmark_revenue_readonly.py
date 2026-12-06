"""只读比较营收排名优化前后耗时、SQL次数与统计结果指纹；不输出客户明细。"""
import argparse
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import subprocess
import sys
import time
from collections import Counter
import re
from datetime import date

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def fingerprint(result):
    fields=['overall','items','distribution_rows','total','ranked_customers','filtered_amount','amount_shortcuts','project_type_totals']
    reports=result.get('currency_reports') or [result]
    value=[{key:report.get(key) for key in ['currency',*fields]} for report in reports]
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str).encode()).hexdigest()

def measure(function,anchor,include_trend,budget):
    from sqlalchemy import event,text
    from fastapi.params import Param
    from database import SessionLocal,engine
    from types import SimpleNamespace
    times=[];groups=Counter();stats={'queries':0,'sql_seconds':0.0};deadline=time.perf_counter()+budget
    def before(conn,cursor,statement,parameters,context,executemany):
        times.append(time.perf_counter())
        match=re.search(r'\bFROM\s+([\w.]+)',statement,re.I)
        groups[match.group(1) if match else statement.split()[0]]+=1
    def after(*_):
        stats['queries']+=1;stats['sql_seconds']+=time.perf_counter()-times.pop()
        if time.perf_counter()>deadline:raise TimeoutError('measurement_budget')
    with SessionLocal() as db:
        db.execute(text('SET TRANSACTION READ ONLY'))
        db.execute(text("SET LOCAL statement_timeout = '20s'"))
        user_row=db.execute(text('SELECT id,username,full_name,is_active FROM app_user WHERE is_active=true ORDER BY id LIMIT 1')).mappings().one()
        user=SimpleNamespace(**user_row)
        values={name:(p.default.default if isinstance(p.default,Param) else p.default)
                for name,p in inspect.signature(function).parameters.items() if name not in ('db','user')}
        values.update(period='month',anchor=anchor,project_type='all',currency='ALL')
        if 'include_trend' in values:values['include_trend']=include_trend
        event.listen(engine,'before_cursor_execute',before);event.listen(engine,'after_cursor_execute',after)
        start=time.perf_counter()
        try:
            result=function(**values,db=db,user=user)
            return {'elapsed':round(time.perf_counter()-start,3),**stats,'query_groups':groups.most_common(12),'fingerprint':fingerprint(result),'complete':True}
        except Exception as error:
            return {'elapsed':round(time.perf_counter()-start,3),**stats,'query_groups':groups.most_common(12),'complete':False,'error_type':type(error).__name__}
        finally:
            event.remove(engine,'before_cursor_execute',before);event.remove(engine,'after_cursor_execute',after)
            try:db.rollback()
            except Exception:db.invalidate()

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--anchor',type=date.fromisoformat,required=True)
    parser.add_argument('--baseline-ref');parser.add_argument('--budget',type=int,default=180)
    args=parser.parse_args()
    import main  # 仅注册模型，不运行启动、迁移或后台钩子。
    import translation_revenue as current
    optimized=measure(current.revenue,args.anchor,False,args.budget)
    print(json.dumps({'optimized':optimized}),flush=True)
    if args.baseline_ref:
        source=subprocess.check_output(['git','show',args.baseline_ref+':translation_revenue.py'],cwd=ROOT).decode('utf-8')
        spec=importlib.util.spec_from_loader('revenue_benchmark_baseline',loader=None)
        baseline=importlib.util.module_from_spec(spec)
        exec(compile(source,'revenue_benchmark_baseline.py','exec'),baseline.__dict__)
        original=measure(baseline.revenue,args.anchor,True,args.budget)
        print(json.dumps({'baseline':original,'same_statistics':optimized.get('fingerprint')==original.get('fingerprint') if original['complete'] and optimized['complete'] else None}),flush=True)

if __name__=='__main__':run()
