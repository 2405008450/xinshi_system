"""Confirmed output-period assignment; never changes the project's first period."""
from copy import deepcopy
import hashlib
import json
from fastapi import HTTPException


def prepare(projects, months, number, confirmed_plan=None,*,clear_number=False):
    """projects: (id, order_no, {'first': ..., 'second': ...})."""
    months=sorted(set(months))
    changes=[]
    for uid,order_no,periods in projects:
        current=periods.get('second') or periods['first']
        target_number=None if clear_number else number if number is not None else current.get('number')
        if len(months)>1:
            if current['month'] not in months or number is not None and current.get('number')!=number:
                raise HTTPException(422,'调整项目第二账期时，请选择一个出账月份；多个出账月份无法确定每个项目的目标月份')
            continue
        target={'month':months[0],'number':target_number}
        if (current['month'],current.get('number'))==(target['month'],target['number']):continue
        changes.append({'project_id':str(uid),'order_no':order_no,'before':deepcopy(periods),'after':target})
    if not changes:return []
    plan=hashlib.sha256(json.dumps(sorted(changes,key=lambda row:row['project_id']),sort_keys=True,default=str).encode()).hexdigest()
    if confirmed_plan!=plan:
        raise HTTPException(409,{'code':'statement_billing_adjustment_required',
            'message':f'本次有 {len(changes)} 个项目的出账归属与当前归属不同。是否确认要调整项目的账单月份／账期？确认后赋予或修改第二账期，第一账期保留不变，并记录调整前后、操作人与时间。',
            'plan':plan,'projects':changes})
    return changes
