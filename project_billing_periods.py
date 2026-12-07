"""项目首账期与后续调整账期。只读投影不写库，修改沿用各财务账簿审计。"""
from copy import deepcopy
import re


def order_month(order_no, fallback=None):
    match = re.match(r'^[A-Z]+-(\d{8}|\d{6})-', str(order_no or '').upper())
    if not match:
        return fallback
    digits = match[1]
    year, month = (digits[:4], digits[4:6]) if len(digits) == 8 else ('20' + digits[:2], digits[2:4])
    return f'{year}-{month}' if 1 <= int(month) <= 12 else fallback


def view(order_no, stored=None, month=None, number=None):
    stored = deepcopy(stored or {})
    first = stored.get('first') or {'month': order_month(order_no, month), 'number': number,
                                    'locked': number is not None}
    second = stored.get('second')
    if not stored and month and month != first['month']:
        second = {'month': month, 'number': number}
    return {'first': first, 'second': second}


def assign(order_no, stored, old_month, old_number, month, number, *, explicit=False):
    result = view(order_no, stored, old_month, old_number)
    first = result['first']
    if not first.get('locked') and (explicit or number is not None):
        first.update(number=number, locked=True)
        if month == first['month'] and not result['second']:
            return result
    if explicit or (month, number) != (old_month, old_number):
        if result['second'] or (month, number) != (first['month'], first.get('number')):
            result['second'] = {'month': month or first['month'], 'number': number}
    return result


def update_payload(order_no, before, after, *, explicit=False, second_only=False):
    old = before.get('settlement') or {}
    new = after.get('settlement') or {}
    if second_only:
        value=payload_view(order_no,before)
        value['second']={'month':new.get('billing_month') or value['first']['month'],'number':new.get('period_number')}
        after['_billing_periods']=value
        return value
    after['_billing_periods'] = assign(order_no, before.get('_billing_periods'),
        old.get('billing_month') or order_month(order_no), old.get('period_number'),
        new.get('billing_month') or order_month(order_no), new.get('period_number'), explicit=explicit)
    return after['_billing_periods']


def payload_view(order_no, payload):
    setting = payload.get('settlement') or {}
    return view(order_no, payload.get('_billing_periods'), setting.get('billing_month'), setting.get('period_number'))


def legacy_payload(db,module,project,payload,finance_id=None):
    """旧记录优先采用最早保存的有编号账期；不执行历史数据更新。"""
    if '_billing_periods' in payload or db is None:return payload
    if module!='interpretation' and not payload.get('revision'):return payload
    result=deepcopy(payload)
    cache=db.info.setdefault('legacy_first_periods',{})
    key=(module,str(project.id))
    if key in cache:initial=cache[key]
    elif module=='interpretation':
        if finance_id is None:return result
        from interpretation_customer_finance import InterpretationCustomerFinanceHistory as History
        query=db.query(History.after).filter(History.finance_id==finance_id,
            History.after['settlement']['period_number'].as_integer().isnot(None)).order_by(History.revision)
        first=query.first();initial=(first[0].get('settlement') or {}) if first else {}
    else:
        from project_customer_finance import ProjectCustomerFinanceHistory as History
        query=db.query(History.after).filter(History.module==module,History.project_id==project.id,
            History.after['_ledger']['settlement']['period_number'].as_integer().isnot(None)).order_by(History.created_at,History.id)
        first=query.first();initial=(first[0].get('_ledger',{}).get('settlement') or {}) if first else {}
    cache[key]=initial
    if initial.get('period_number') is not None:
        current=result.get('settlement') or {}
        base={'first':{'month':order_month(project.order_no,initial.get('billing_month')),'number':initial['period_number'],'locked':True},'second':None}
        if (current.get('billing_month') or base['first']['month'],current.get('period_number'))!=(base['first']['month'],base['first']['number']):
            base['second']={'month':current.get('billing_month') or base['first']['month'],'number':current.get('period_number')}
        result['_billing_periods']=base
    return result


def fields(value):
    return {'first_billing_period': value['first'], 'second_billing_period': value['second']}


def translation_view(project):
    assignment = getattr(project, 'billing_period', {}) or {}
    from sqlalchemy.orm import object_session
    db=object_session(project) if hasattr(project,'_sa_instance_state') else None
    return translation_state(db,project,assignment)


def prime_translation_periods(db, projects):
    """列表一次批量查询最早对账单账期，避免逐单查询 StatementWorkspaceHistory N+1。"""
    if db is None or not projects:
        return
    from chat_metadata_cache import cached_has_table
    from customer_statement_workspace import StatementWorkspaceHistory

    primed = db.info.setdefault('translation_first_period_numbers', {})
    missing_order_nos = {
        project.order_no
        for project in projects
        if getattr(project, 'order_no', None)
        and (getattr(project, 'billing_period', None) or {})
        and not (getattr(project, 'billing_period', None) or {}).get('billing_periods')
        and project.order_no not in primed
    }
    if not missing_order_nos:
        return
    for order_no in missing_order_nos:
        primed[order_no] = None
    if not cached_has_table(db, StatementWorkspaceHistory.__tablename__):
        return
    order_col = StatementWorkspaceHistory.changes['order_no'].as_string()
    number_col = StatementWorkspaceHistory.changes['after']['number'].as_integer()
    rows = db.query(order_col, number_col).filter(
        order_col.in_(missing_order_nos),
        number_col.isnot(None),
    ).order_by(StatementWorkspaceHistory.revision).all()
    for order_no, number in rows:
        if order_no in primed and primed[order_no] is None:
            primed[order_no] = number


def translation_state(db,project,assignment):
    if not assignment:return view(project.order_no)
    stored=assignment.get('billing_periods')
    cache=db.info.setdefault('translation_first_period_cache',{}) if db is not None else {}
    cache_key=(project.order_no,assignment.get('month'),assignment.get('number'))
    if not stored and cache_key in cache:return deepcopy(cache[cache_key])
    if not stored and db is not None:
        primed = db.info.get('translation_first_period_numbers')
        if primed is not None and project.order_no in primed:
            number = primed[project.order_no]
        else:
            from chat_metadata_cache import cached_has_table
            from customer_statement_workspace import StatementWorkspaceHistory
            number = None
            if cached_has_table(db, StatementWorkspaceHistory.__tablename__):
                first=db.query(StatementWorkspaceHistory.changes).filter(
                    StatementWorkspaceHistory.changes['order_no'].as_string()==project.order_no,
                    StatementWorkspaceHistory.changes['after']['number'].as_integer().isnot(None)
                ).order_by(StatementWorkspaceHistory.revision).first()
                if first:
                    number=first[0]['after']['number']
        if number is not None:
            stored={'first':{'month':order_month(project.order_no),'number':number,'locked':True},'second':None}
            current=(assignment.get('month') or stored['first']['month'],assignment.get('number'))
            if current!=(stored['first']['month'],number):stored['second']={'month':current[0],'number':current[1]}
    result=view(project.order_no,stored,assignment.get('month'),assignment.get('number'))
    if not assignment.get('billing_periods'):cache[cache_key]=deepcopy(result)
    return result


def prime_legacy_periods(db,module,projects,records):
    """列表一次取齐最早账期，避免对每一行额外查询历史。"""
    from sqlalchemy import select,func
    missing=[project for project in projects if project.id in records and '_billing_periods' not in records[project.id].payload]
    if not missing:return
    cache=db.info.setdefault('legacy_first_periods',{})
    for project in missing:cache[(module,str(project.id))]={}
    if module=='interpretation':
        from interpretation_customer_finance import InterpretationCustomerFinanceHistory as History
        owners={records[project.id].id:str(project.id) for project in missing}
        group=History.finance_id
        value=History.after['settlement']
        criteria=History.finance_id.in_(owners)
        ordering=History.revision
    else:
        from project_customer_finance import ProjectCustomerFinanceHistory as History
        owners={project.id:str(project.id) for project in missing}
        group=History.project_id
        value=History.after['_ledger']['settlement']
        criteria=(History.module==module)&History.project_id.in_(owners)
        ordering=(History.created_at,History.id)
    ranked=select(History.id,func.row_number().over(partition_by=group,order_by=ordering).label('position')).where(criteria,value['period_number'].as_integer().isnot(None)).subquery()
    for row in db.query(History).join(ranked,History.id==ranked.c.id).filter(ranked.c.position==1):
        owner=getattr(row,'finance_id' if module=='interpretation' else 'project_id')
        payload=row.after if module=='interpretation' else row.after.get('_ledger',{})
        cache[(module,owners[owner])]=payload.get('settlement') or {}


def adjust_from_statement(db,module,project,user,month,number,*,second_only=False):
    """单据流程赋予的第二账期与财务主表使用同一记录、同一事务。"""
    if module=='translation':
        from translation_document_requirements import TranslationProjectDocuments
        from annotation_progress_time import business_now
        row=db.get(TranslationProjectDocuments,project.id)
        if row is None:
            row=TranslationProjectDocuments(project_id=project.id,quotation_revision=0);db.add(row)
        old=deepcopy((row.quotation_data or {}).get('_billing_period') or {})
        value={**old,'month':month,'number':number}
        value['billing_periods']=assign(project.order_no,translation_state(db,project,old),old.get('month') or order_month(project.order_no),old.get('number'),month,number,explicit=True)
        if second_only:
            value['billing_periods']=deepcopy(translation_state(db,project,old))
            value['billing_periods']['second']={'month':month,'number':number}
        row.quotation_data={**(row.quotation_data or {}),'_billing_period':value}
        row.updated_by=user.id;row.updated_at=business_now()
        return {'project_id':str(project.id),'before':old,'after':value}
    if second_only:db.info['second_only_billing_period']=True
    if module=='interpretation':
        import interpretation_customer_finance as finance
        row=finance.record(db,'project',project.id)
        payload=deepcopy(row.payload if row else {})
        payload.setdefault('settlement',{}).update(billing_month=month,period_number=number)
        db.info['explicit_billing_period']=True
        finance.save(db,user,'project',project.id,finance.FinanceWrite.model_validate({**payload,'revision':row.revision if row else 0}),commit=False)
    else:
        import business_finance as finance
        payload=finance.record(db,module,project.id).payload
        payload['settlement'].update(billing_month=month,period_number=number)
        db.info['explicit_billing_period']=True
        finance.append(db,module,project,payload,user)


def translation_statement_changes(db,user,before,payload):
    from models import TranslationProject
    from uuid import UUID
    old_boards={item['id']:item for item in before['boards']}
    boards={item['id']:item for item in payload['boards']}
    targets={}
    for uid,task in payload['tasks'].items():
        old=before['tasks'].get(uid)
        if not old:continue
        board=boards.get(task.get('board_id'),{})
        old_board=old_boards.get(old.get('board_id'),{})
        pair=(task['month'],board.get('period_number'))
        if pair==(old['month'],old_board.get('period_number')):continue
        for row in task['rows']:
            targets.setdefault(row['root_id'],set()).add(pair)
    changes=[]
    for uid,pairs in targets.items():
        if len(pairs)!=1:
            from fastapi import HTTPException
            raise HTTPException(422,'同一项目只能设置一个第二账期，请统一该项目的目标月份与账期')
        project=db.get(TranslationProject,UUID(uid))
        if project:changes.append(adjust_from_statement(db,'translation',project,user,*next(iter(pairs))))
    return changes
