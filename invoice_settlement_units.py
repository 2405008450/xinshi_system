"""四类项目复用查账结算单元开票；单据发票按单元保存，避免拆单互相覆盖。"""
from invoice_status import InvoiceStatus
from copy import deepcopy
from contextlib import contextmanager
import hashlib
import inspect
import json
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5
from fastapi import Depends, HTTPException, Query
from fastapi.params import Param
from pydantic import BaseModel, Field
from database import get_db
from routers.auth import get_current_user, require_any_permission
from annotation_progress_time import business_now, business_datetime

Module=Literal['translation','interpretation','annotation','recruitment','development']


def statement_candidates(db,client_id,months,period):
    """按订单与单据两个入口找候选项目。保留整张跨月单，不截断成员。"""
    from customer_statement_workspace import workspace_relations
    from statement_document_status import normalize,months as board_months,number
    from translation_document_requirements import billing_period_month_expression
    from models import TranslationProject as P
    from sqlalchemy import func,or_
    query=db.query(P.id).filter(P.client_id==client_id,P.annotation_migrated_at.is_(None))
    if months:
        # 兼容没有标准订单号、改用计价明细月份的旧单；最终按结算单元二次核实。
        assigned=func.nullif(billing_period_month_expression(db),'')
        order=func.upper(func.trim(P.order_no))
        matches=[order.like(f'TP-{prefix}__-%') for m in months for prefix in
                 (m[2:4]+m[5:7],m[:4]+m[5:7])]
        if db.get_bind().dialect.name=='postgresql':
            matches.append(~order.op('~')('^TP-([0-9]{2}|[0-9]{4})(0[1-9]|1[0-2])[0-9]{2}-'))
        else:
            matches.append(~or_(order.like('TP-______-%'),order.like('TP-________-%')))
        query=query.filter(or_(assigned.in_(months),assigned.is_(None)&or_(*matches)))
    ids={uid for uid, in query}
    for payload in workspace_relations(db,client_id):
        normalize(payload)
        boards={b['id']:b for b in payload['boards'] if b['status']!='void'}
        covered=set()
        selected=set()
        for task in payload['tasks'].values():
            board=boards.get(task.get('board_id'))
            if not board or task.get('pending'):continue
            roots={UUID(line['root_id']) for line in task['rows']}
            covered.update(roots)
            if months and not set(months).intersection(board_months(payload,board)):continue
            if period and number(board) and number(board)!=period and not board.get('periods_merged'):continue
            selected.update(roots)
        ids=(ids-covered)|selected
    return list(ids)


def matches_statement(unit,client_id,months,period):
    if str(unit.get('client_id'))!=str(client_id):return False
    if months and not set(months).intersection(unit.get('ledger_months') or [unit.get('billing_month')]):return False
    if not period:return True
    board=unit.get('ledger_board_id')
    status=next((s for p in [unit,*(unit.get('audit_projects') or [])] for s in p.get('statement_status') or []
                 if board and s.get('board_id')==board),{})
    value=(status.get('period_number') or (unit.get('special_document') or {}).get('statement',{}).get('period_number')
           or unit.get('settlement_period_number') or (unit.get('second_billing_period') or {}).get('number')
           or (unit.get('first_billing_period') or {}).get('number'))
    return str(value)==str(period)


@contextmanager
def incoming_ledger_scope(db):
    previous = db.info.get('incoming_ledger_read')
    db.info['incoming_ledger_read'] = True
    try:
        yield
    finally:
        if previous is None:
            db.info.pop('incoming_ledger_read', None)
        else:
            db.info['incoming_ledger_read'] = previous


def ledger(db,user,module,manager_ids=None,only_mine=False,manager_basis='customer',client_id=None,excluded_customers='',*,incoming=False,months=None,period=None,invoice_list=False):
    from invoice_special_units import units as special_units
    scoped=client_id and (months or period) and not incoming
    roots=statement_candidates(db,client_id,months,period) if scoped and module=='translation' else None
    standard=[] if roots==[] else standard_ledger(db,user,module,manager_ids,only_mine,manager_basis,client_id,excluded_customers,
                             settlement_scope=None if incoming else 'standard',roots=roots,invoice_list=invoice_list,incoming=incoming)
    special=special_units(db,user,module,client_id,manager_ids,only_mine,manager_basis,standard,excluded_customers,months=months,invoice_list=invoice_list)
    if incoming:
        from incoming_special_units import with_special_units
        return with_special_units(standard, special)
    boards={unit['ledger_board_id'] for unit in special}
    result=[unit for unit in standard if unit.get('ledger_board_id') not in boards and unit.get('mode')!='special' and unit.get('payment_method')!='special' and unit.get('settlement_mode')!='special']+special
    return [u for u in result if matches_statement(u,client_id,months,period)] if scoped else result


def standard_ledger(db,user,module,manager_ids=None,only_mine=False,manager_basis='customer',client_id=None,excluded_customers='',*,settlement_scope='standard',roots=None,invoice_list=False,incoming=False):
    if module!='translation':
        from business_finance import ledger as read
        return read(module,client_id=client_id,only_mine=only_mine,manager_ids=manager_ids,manager_basis=manager_basis,excluded_customers=excluded_customers,db=db,user=user)['audit_units']
    from translation_customer_finance import page
    # Resolve FastAPI's declarative defaults for the same read-only service call.
    defaults={key:(value.default.default if isinstance(value.default,Param) else value.default)
              for key,value in inspect.signature(page).parameters.items()}
    defaults.update(db=db,user=user,ledger_view=True,include_invoice_status=True,include_payment_status=not invoice_list,
                    manager_ids=manager_ids,only_mine=only_mine,manager_basis=manager_basis,excluded_customers=excluded_customers,client_id=client_id,
                    skip=0,limit=100000,settlement_scope=settlement_scope,audit_customer_groups=True,statement_root_filter=roots)
    if incoming and not invoice_list:
        # 进账只消费批量付款状态及实收，不逐单读取价格窗口的全款差异。
        with incoming_ledger_scope(db):
            return page(**defaults)['items']
    if not invoice_list:
        return page(**defaults)['items']
    from translation_page_payments import invoice_page_scope
    with invoice_page_scope(db):
        return page(**defaults)['items']


def storage_key(module,unit):
    return module+':'+hashlib.sha256(str(unit['id']).encode()).hexdigest()


def _ordered_events(events):
    # 旧记录将操作人 ID 当作了事件 ID，同一人多次操作不能只保留最后一项。
    values={}
    for event in events:
        if 'actor_id' not in event and event.get('name'):
            key=uuid5(NAMESPACE_URL,'invoice-event:'+json.dumps(event,sort_keys=True,default=str))
            event={**event,'actor_id':event['id'],'id':str(key)}
        values[event['id']]=event
    return sorted(values.values(),key=lambda event:(event.get('at',''),event['id']))


def version(unit,invoice):
    # 同次保存的附件与状态事件时间相同。与 present 的事件排序一致，避免随机 UUID 令版本漂移。
    if invoice.get('events'):
        invoice={**invoice,'events':_ordered_events(invoice['events'])}
    data={'id':unit['id'],'roots':sorted(unit.get('ledger_root_ids',[])),
          'amounts':unit.get('ledger_amounts',{}),'invoice':invoice}
    return hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()


def present(db,module,units,owners=None):
    from customer_statement_workspace import StatementWorkspace
    if owners is None:
        ids={UUID(str(row['client_id'])) for row in units if row.get('client_id')}
        # 发票窗口只用这两项。避免每类项目重复传输整个对账单及所有历史编辑内容。
        payload=StatementWorkspace.payload
        query=db.query(StatementWorkspace.client_id, payload['_financial_invoice_units'],
                       payload['_invoice_project_events']).filter(StatementWorkspace.client_id.in_(ids)) if ids else ()
        invoices={str(uid):(saved or {},events or {}) for uid,saved,events in query}
    else:
        invoices={str(uid):((owner.payload or {}).get('_financial_invoice_units') or {},
                            (owner.payload or {}).get('_invoice_project_events') or {})
                  for uid,owner in owners.items() if owner}
    for unit in units:
        documents,history=invoices.get(str(unit.get('client_id')),({},{}))
        saved=documents.get(storage_key(module,unit),{})
        members=unit.get('audit_projects') or unit.get('items') or [unit]
        needed=[row.get('invoice_required', (row.get('payload') or {}).get('settlement',{}).get('invoice_required')) for row in members]
        unit['invoice_required']=True if True in needed else None if None in needed else False
        states=[row.get('invoice_status') or (row.get('payload') or {}).get('invoice',{}).get('invoice_status','unissued') for row in members]
        legacy={'invoice_status':'issued' if states and all(state=='issued' for state in states) else 'partial' if any(state in ('issued','partial') for state in states) else 'unissued',
                'proofs':'\n'.join(dict.fromkeys(row.get('invoice_proofs') or (row.get('payload') or {}).get('invoice',{}).get('proofs','') for row in members if row.get('invoice_proofs') or (row.get('payload') or {}).get('invoice',{}).get('proofs'))),
                'customer_sent':all(row.get('invoice_customer_sent',False) for row in members)}
        unit['unit_invoice']=deepcopy(saved or legacy)
        if unit.get('invoice_scope')=='special':
            from invoice_special_units import normalized
            unit['unit_invoice']=normalized(unit['special_document'].get('invoice') or saved)
            unit['invoice_required']=unit['special_document']['invoice_required']
        if saved or unit.get('invoice_scope')=='special':
            effective=unit['unit_invoice']
            unit.update(invoice_status=effective.get('invoice_status','unissued'),invoice_proofs=effective.get('proofs',''),invoice_customer_sent=bool(effective.get('customer_sent')))
        project_events=[event for uid in ([] if unit.get('invoice_scope')=='special' else unit.get('ledger_root_ids',[])) for event in history.get(module+':'+str(uid),[])]
        events=_ordered_events([*unit['unit_invoice'].get('events',[]),*project_events])
        if events:unit['unit_invoice']['events']=events
        unit['invoice_version']=version(unit,unit['unit_invoice'])
        unit['unit_invoice_key']=storage_key(module,unit)
    return units


class UnitWrite(BaseModel):
    unit_id:str=Field(min_length=1,max_length=1000)
    version:str=Field(min_length=64,max_length=64)
    invoice_status:InvoiceStatus='issued'
    proofs:str=Field(default='',max_length=20000)
    customer_sent:bool=False


class ProofRemoval(BaseModel):
    unit_id:str=Field(min_length=1,max_length=1000)
    version:str=Field(min_length=64,max_length=64)
    cycle:int=Field(ge=1)


def install(router):
    @router.get('/settlement-units/{module}')
    def read(module:Module,manager_ids:list[UUID]|None=Query(None),only_mine:bool=False,
             excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',client_id:UUID|None=None,
             months:list[str]|None=Query(None,max_length=120),period_number:int|None=Query(None,ge=1),
             view:Literal['full','preview','list','detail']='full',unit_id:str='',cursor:str='',offset:int=0,
             db=Depends(get_db),user=Depends(require_any_permission('projects:read','projects:write','finance:read','finance:write'))):
        from customer_statement_workspace import MONTH
        if months and any(not MONTH.fullmatch(m) for m in months):raise HTTPException(422,'账单月份无效')
        if (months or period_number) and not client_id:raise HTTPException(422,'请指定对账单客户')
        import invoice_list
        args=(db,user,module,manager_ids,only_mine,manager_basis,client_id,excluded_customers)
        if view=='preview':
            return {'items':[] if months or period_number else invoice_list.preview(*args)}
        scope=(user.id,module,tuple(manager_ids or ()),only_mine,manager_basis,client_id,excluded_customers,tuple(months or ()),period_number)
        if view=='list' and cursor:
            cached=invoice_list.page(scope,cursor,max(0,offset))
            if cached is not None:return cached
        units=ledger(*args,months=months,period=period_number,invoice_list=view!='full')
        if view=='detail':
            units=[unit for unit in units if str(unit['id'])==unit_id]
            if len(units)!=1:raise HTTPException(409,'结算单元已变更，请重新加载')
        present(db,module,units)
        attach_request_history(db,module,units,number_only=view=='list')
        if view=='list':
            return invoice_list.page(scope,cursor,0,[invoice_list.summary(unit) for unit in units])
        return {'items':units}

    @router.put('/settlement-units/{module}/{client_id}')
    def save(module:Module,client_id:UUID,data:UnitWrite,db=Depends(get_db),user=Depends(require_any_permission('projects:write','finance:write'))):
        return save_unit(db,user,module,client_id,data)

    @router.post('/settlement-units/{module}/{client_id}/delete-proofs')
    def remove_proofs(module:Module,client_id:UUID,data:ProofRemoval,db=Depends(get_db),user=Depends(require_any_permission('projects:write','finance:write'))):
        from invoice_proof_deletions import remove_cycle
        return remove_cycle(db,user,module,client_id,data)


def save_unit(db,user,module,client_id,data,*,commit=True,request_scope=None,request_number=None):
    from models import Client
    from customer_statement_workspace import StatementWorkspace, StatementWorkspaceHistory, empty_payload
    from statement_special_documents import validate_invoice_proofs
    validate_invoice_proofs(db,data.proofs)
    if not db.query(Client).filter_by(id=client_id).with_for_update().first():raise HTTPException(404,'客户不存在')
    units=present(db,module,ledger(db,user,module,client_id=client_id))
    unit=next((row for row in units if str(row['id'])==data.unit_id),None)
    if request_scope is not None:
        validate_request_unit(unit, request_scope)
        invoice = unit['unit_invoice']
        current_number = invoice.get('pending_issue_request') or invoice.get('request_number')
        if current_number and request_number != current_number:
            raise HTTPException(409,'当前发票已进入另一轮开票需求，请打开对应的新需求')
        data = data.model_copy(update={'customer_sent':bool(invoice.get('customer_sent'))})
    if not unit or str(unit.get('client_id'))!=str(client_id):raise HTTPException(409,'结算范围已变化，请重新加载')
    if unit['invoice_version']!=data.version:raise HTTPException(409,'单据、金额或发票已变化，请重新加载')
    if unit['unit_invoice'].get('multi_request_id'):
        from multi_invoice_requests import save_combined
        result=save_combined(db,user,unit['unit_invoice']['multi_request_id'],data,module=module,commit=commit)
        return next(row for row in result['items'] if row['module']==module and str(row['id'])==data.unit_id)
    owner=db.query(StatementWorkspace).filter_by(client_id=client_id).with_for_update().first()
    if not owner:owner=StatementWorkspace(client_id=client_id,payload=empty_payload(),revision=0);db.add(owner);db.flush()
    before=deepcopy(owner.payload);after=deepcopy(before)
    from invoice_lifecycle_state import write_invoice
    invoice=write_invoice(unit['unit_invoice'],data.model_dump(exclude={'version','unit_id'}),user,business_now())
    invoice.update(project_ids=unit['ledger_root_ids'],
             unit_id=data.unit_id,invoice_scope=unit.get('invoice_scope','standard'),label=unit.get('ledger_label'),amounts=unit.get('ledger_amounts'),
             actor_name=user.full_name or user.username,updated_at=business_now().isoformat())
    after.setdefault('_financial_invoice_units',{})[storage_key(module,unit)]=invoice
    from invoice_special_units import mirror
    mirror(db,user,module,unit,invoice,after)
    owner.payload=after;owner.revision+=1;owner.updated_by=user.id;owner.updated_at=business_now()
    db.add(StatementWorkspaceHistory(client_id=client_id,revision=owner.revision,actor_id=user.id,
           actor_name=user.full_name or user.username,action='save_settlement_invoice',changes={'module':module,'unit_id':data.unit_id},before=before,after=after))
    sync_project_statuses(db,module,unit,after,user)
    if commit and unit['unit_invoice'].get('proofs') and not invoice.get('proofs'):
        from invoice_proof_deletions import clear_open_request
        db.flush()
        clear_open_request(db,user,module,unit)
    if commit:db.commit()
    else:db.flush()
    if request_scope is not None and not commit:
        return
    return next(row for row in present(db,module,ledger(db,user,module,client_id=client_id)) if row['id']==unit['id'])


class UnitRef(BaseModel):
    client_id:UUID
    unit_id:str=Field(min_length=1,max_length=1000)
    version:str=Field(min_length=64,max_length=64)


def resolve_ref(db,user,module,ref):
    unit=next((row for row in present(db,module,ledger(db,user,module,client_id=ref.client_id)) if str(row['id'])==ref.unit_id),None)
    if not unit or unit['invoice_version']!=ref.version:raise HTTPException(409,'结算单据、范围或发票已变化，请重新加载')
    return unit


def request_scope(unit,module):
    return {'module':module,'client_id':unit['client_id'],'unit_id':str(unit['id']),
            'project_ids':unit['ledger_root_ids'],'amounts':unit.get('ledger_amounts',{}),
            'label':unit.get('ledger_label') or unit.get('project_name'),'invoice_scope':unit.get('invoice_scope','standard')}


def match_request_history(module,units,requests,*,number_only=False):
    """Match explicit settlement identities before falling back to legacy project scopes."""
    ordered=sorted(requests,key=lambda item:str(item['created_at']),reverse=True)
    for unit in units:
        roots=set(map(str,unit.get('ledger_root_ids',[])))
        unit.setdefault('unit_invoice',{})
        records={}
        for request in ordered:
            snapshot=request['snapshot'] or {}
            projects=snapshot.get('projects') or [{'project_id':request.get('project_id')}]
            scopes=[row['settlement_unit'] for row in projects if row.get('settlement_unit')]
            matches=any(scope.get('module')==module and str(scope.get('unit_id'))==str(unit['id'])
                        and str(scope.get('client_id'))==str(unit['client_id']) for scope in scopes)
            if unit.get('invoice_scope')=='special':
                matches=matches or any(str(row.get('board_id') or row.get('statement_board_id'))==unit['special_document']['board_id'] for row in projects) or any(str(ref.get('board_id'))==unit['special_document']['board_id'] and (not ref.get('client_id') or str(ref['client_id'])==str(unit['client_id'])) for ref in snapshot.get('submission',{}).get('statement_refs',[]))
            if not scopes and unit.get('invoice_scope')!='special':
                special=snapshot.get('settlement_scope')=='special' or snapshot.get('mode') in ('special','special_statement')
                matches=not special and any(str(row.get('anchor_id') or row.get('project_id') or row.get('id')) in roots for row in projects)
            if matches:
                if number_only:
                    records[str(request['id'])]={'request_number':snapshot.get('request_number'),'created_at':request['created_at']}
                    break
                records[str(request['id'])]={'id':str(request['id']),'sender':snapshot.get('sender') or '未记录',
                    'created_at':request['created_at'],'request_number':snapshot.get('request_number')}
                if request.get('module')=='multi':records[str(request['id'])]['module']='multi'
                if not unit['unit_invoice'].get('issuer_snapshot'):
                    selected=next((row for row in projects if row.get('settlement_unit',{}).get('module',module)==module
                                   and (row.get('settlement_unit',{}).get('unit_id')==str(unit['id']) or str(row.get('anchor_id') or row.get('project_id') or row.get('id')) in roots)),{})
                    unit['unit_invoice']['issuer_snapshot']={**{key:deepcopy(snapshot.get(key)) for key in ('subject','invoice_type','tax_rate','note','sender')},
                        'project':deepcopy(selected),'issuer':deepcopy(selected.get('issuer') or {}),'recipients':request.get('recipients') or snapshot.get('recipient_ids',[])}
        unit['invoice_request_records']=sorted(records.values(),key=lambda row:row['created_at'],reverse=True)


def request_history_query(db,units):
    from invoice_workflow import InvoiceRequest as R
    from sqlalchemy import or_,text
    roots={str(r) for u in units for r in u.get('ledger_root_ids',[])}
    boards={u['special_document']['board_id'] for u in units if u.get('invoice_scope')=='special'}
    query=db.query(R.id,R.project_id,R.snapshot,R.recipients,R.created_at)
    # 合并开票的主项目可能属于另一客户，须同时检查快照中的单元和旧版项目引用。
    conditions=[R.project_id.in_([UUID(r) for r in roots])]
    if db.get_bind().dialect.name=='postgresql':
        conditions.append(text("""
            EXISTS (SELECT 1 FROM json_array_elements(CASE WHEN json_typeof(snapshot->'projects')='array' THEN snapshot->'projects' ELSE '[]'::json END) p
                WHERE p->'settlement_unit'->>'unit_id'=ANY(:units)
                   OR COALESCE(NULLIF(p->>'anchor_id',''),NULLIF(p->>'project_id',''),p->>'id')=ANY(:roots)
                   OR COALESCE(NULLIF(p->>'board_id',''),p->>'statement_board_id')=ANY(:boards))
            OR EXISTS (SELECT 1 FROM json_array_elements(CASE WHEN json_typeof(snapshot->'submission'->'statement_refs')='array'
                       THEN snapshot->'submission'->'statement_refs' ELSE '[]'::json END) ref
                       WHERE ref->>'board_id'=ANY(:boards))
        """).bindparams(units=[str(u['id']) for u in units],roots=list(roots),boards=list(boards)))
    else:
        conditions.append(R.client_id.in_({UUID(str(u['client_id'])) for u in units if u.get('client_id')}))
        if db.get_bind().dialect.name=='sqlite':
            from sqlalchemy import func
            conditions.extend(func.instr(R.snapshot,key)>0 for key in roots|boards|{str(u['id']) for u in units})
    return query.filter(or_(*conditions)).order_by(R.created_at.desc(),R.id.desc())


def attach_request_history(db,module,units,*,number_only=False):
    if not units:return
    from sqlalchemy import inspect as db_inspect
    requests=[]
    if module=='translation':
        from invoice_workflow import InvoiceRequest
        if db_inspect(db.connection()).has_table(InvoiceRequest.__tablename__):
            requests=[{'id':row.id,'project_id':row.project_id,'snapshot':row.snapshot,'recipients':row.recipients,
                       'created_at':business_datetime(row.created_at).isoformat()}
                      for row in request_history_query(db,units)]
    from interpretation_customer_finance import InterpretationCustomerFinance
    if db_inspect(db.connection()).has_table(InterpretationCustomerFinance.__tablename__):
        # 口译的旧需求可挂在项目上，其他类型或跨类需求可挂在客户上。
        # 直接提取需求，避免将每份财务资料转成文本再做模糊查找。
        query=db.query(InterpretationCustomerFinance.payload['_oral_invoice_requests'])
        if module=='translation':
            query=query.filter(InterpretationCustomerFinance.client_id.in_({UUID(str(unit['client_id'])) for unit in units if unit.get('client_id')}))
        for (history,) in query:
            requests.extend(request for request in (history or {}).values()
                            if request.get('module','interpretation') in (module,'multi'))
    match_request_history(module,units,requests,number_only=number_only)


def sync_project_statuses(db,module,unit,payload,user):
    """Mirror effective status for project-level forms; split units aggregate, never last-write-win."""
    from invoice_lifecycle_state import status_base,is_issued
    if unit.get('invoice_scope')=='special':return
    invoices=list((payload.get('_financial_invoice_units') or {}).values())
    for uid in unit.get('ledger_root_ids',[]):
        related=[value for key,value in (payload.get('_financial_invoice_units') or {}).items()
                 if key.startswith(module+':') and value.get('invoice_scope')!='special' and str(uid) in value.get('project_ids',[])]
        states=[value.get('invoice_status','unissued') for value in related]
        if not states:continue
        state=states[0] if len(set(states))==1 else 'partial' if any(is_issued(value) for value in states) else 'closed_mixed' if all(status_base(value) in ('voided','red_credited') for value in states) else 'unissued'
        if module=='translation':
            from models import FinanceRecord
            from translation_project_invoices import invoice_document,update_document_invoice
            row=db.query(FinanceRecord).filter_by(project_id=UUID(uid)).with_for_update().first()
            if row is None:
                from uuid import uuid4
                row=FinanceRecord(id=uuid4(),project_id=UUID(uid));db.add(row)
            row.invoice_status=state;row.edited_by=user.id
            doc=invoice_document(db,UUID(uid))
            value=deepcopy((doc.quotation_data or {}).get('_invoice',{}))
            value.update(invoice_status=state,proofs='\n'.join(dict.fromkeys(item.get('proofs','') for item in related if item.get('proofs'))),
                         unit_lifecycle=[{'unit_id':item.get('unit_id'),'cycles':item.get('cycles',[]),'events':item.get('events',[])} for item in related])
            if len(related)==1:
                value.update(issued_by=related[0].get('issued_by'),issued_at=related[0].get('issued_at'))
            update_document_invoice(doc,value,user.id,business_now())
        else:
            import business_finance_source as sources
            token=sources.MODULE.set(module)
            try:
                project=sources.owner(db,UUID(uid));row=sources.record(db,project.id)
                if module=='interpretation' and row is None:
                    from interpretation_customer_finance import InterpretationCustomerFinance
                    row=InterpretationCustomerFinance(project_id=project.id,payload={},revision=0);db.add(row);db.flush()
                data=deepcopy(row.payload or {})
                data['invoice']={**data.get('invoice',{}),'invoice_status':state,
                    'proofs':'\n'.join(dict.fromkeys(item.get('proofs','') for item in related if item.get('proofs')))}
                if module=='interpretation':row.payload=data;row.revision+=1
                else:
                    import business_finance
                    business_finance.append(db,module,project,data,user)
            finally:sources.MODULE.reset(token)


def store_lifecycle(db,user,module,unit,invoice,*,request=None):
    from customer_statement_workspace import StatementWorkspace,StatementWorkspaceHistory,empty_payload
    from models import Client
    client_id=UUID(str(unit['client_id']))
    db.query(Client.id).filter_by(id=client_id).with_for_update().first()
    owner=db.query(StatementWorkspace).filter_by(client_id=client_id).with_for_update().populate_existing().first()
    if owner is None:
        owner=StatementWorkspace(client_id=client_id,payload=empty_payload(),revision=0);db.add(owner);db.flush()
    before=deepcopy(owner.payload);after=deepcopy(before)
    invoice.update(project_ids=unit['ledger_root_ids'],unit_id=str(unit['id']),invoice_scope=unit.get('invoice_scope','standard'),label=unit.get('ledger_label'),amounts=unit.get('ledger_amounts'))
    after.setdefault('_financial_invoice_units',{})[storage_key(module,unit)]=invoice
    if request:after.setdefault('_invoice_adjustment_requests',{})[request['id']]=request
    from invoice_special_units import mirror
    mirror(db,user,module,unit,invoice,after)
    owner.payload=after;owner.revision+=1;owner.updated_by=user.id;owner.updated_at=business_now()
    db.add(StatementWorkspaceHistory(client_id=client_id,revision=owner.revision,actor_id=user.id,
        actor_name=user.full_name or user.username,action='invoice_lifecycle',changes={'module':module,'unit_id':str(unit['id'])},before=before,after=after))
    sync_project_statuses(db,module,unit,after,user)
    db.flush()


def check_project_requests(db,module,projects):
    """老项目入口不带结算单元时，也不能拆开发送已合开的项目。"""
    from customer_statement_workspace import StatementWorkspace
    clients={}
    for project in projects:
        if project.get('settlement_unit') or not project.get('client_id'):continue
        uid=project.get('anchor_id') or project.get('project_id') or project.get('id')
        if uid:
            clients.setdefault(UUID(str(project['client_id'])),set()).add(str(uid))
    if not clients:return
    for row in db.query(StatementWorkspace).filter(StatementWorkspace.client_id.in_(clients)):
        for key,invoice in row.payload.get('_financial_invoice_units',{}).items():
            if not key.startswith(module+':') or not invoice.get('multi_request_id'):continue
            if invoice.get('invoice_status') in ('voided','red_credited') and not invoice.get('pending_issue_request'):continue
            if clients[row.client_id].intersection(invoice.get('project_ids',[])):
                raise HTTPException(409,'该项目已参与合开发票，请在多类项目中按原合开范围发送')


def record_issue_request(db,user,projects,snapshot,request_id,module,*,resolved=None):
    from invoice_lifecycle_state import add_event,ensure_cycles
    seen=set()
    versions={}
    multi_units=[{key:project['settlement_unit'][key] for key in ('module','unit_id','client_id')}
                 for project in projects] if module=='multi' else []
    selection={(ref['module'],ref['unit_id']) for ref in multi_units}
    for project in projects:
        scope=project.get('settlement_unit')
        if not scope:continue
        key=(scope['module'],scope['unit_id'])
        if key in seen:continue
        seen.add(key)
        unit=resolved[key] if resolved is not None else current_request_unit(db,None,scope)
        invoice=deepcopy(unit['unit_invoice']);ensure_cycles(invoice)
        if invoice.get('pending_adjustment'):raise HTTPException(409,'该发票的作废或红冲需求尚未处理完成')
        if invoice.get('multi_request_id') and (invoice.get('pending_issue_request') or invoice.get('invoice_status') not in ('voided','red_credited')):
            if {(ref['module'],ref['unit_id']) for ref in invoice['multi_units']}!=selection:
                raise HTTPException(409,'该单元已参与合开发票，请先处理原合开需求，不能拆分发送')
        if multi_units:
            invoice.update(multi_request_id=str(request_id),multi_unit_count=len(multi_units),multi_units=multi_units)
        else:
            for field in ('multi_request_id','multi_unit_count','multi_units'):invoice.pop(field,None)
        invoice['request_number']=snapshot['request_number'];invoice['pending_issue_request']=snapshot['request_number']
        invoice['issue_request_id']=str(request_id)
        invoice['issuer_snapshot']={**{key:deepcopy(snapshot.get(key)) for key in ('subject','invoice_type','tax_rate','note','sender','recipient_names')},
            'project':deepcopy(project),'issuer':deepcopy(project.get('issuer') or {}),'recipients':deepcopy(snapshot.get('recipient_ids',[]))}
        add_event(invoice,'issue_requested',user,business_now(),request_number=snapshot['request_number'],request_id=str(request_id),module=module)
        store_lifecycle(db,user,scope['module'],unit,invoice)
        if multi_units:
            if unit.get('invoice_scope')=='special':invoice['status']=invoice['invoice_status']
            versions[project['id']]=version(unit,invoice)
    return versions


def record_project_invoice_write(db,user,module,project_id,client_id,before,data):
    """Legacy project editors join the same unit history when the scope is unambiguous."""
    if not client_id:return
    matches=[unit for unit in present(db,module,ledger(db,None,module,client_id=client_id)) if unit.get('invoice_scope')!='special' and str(project_id) in unit.get('ledger_root_ids',[])]
    if not matches:return
    if any(unit['unit_invoice'].get('multi_request_id') for unit in matches):
        raise HTTPException(409,'该项目已合开发票，请从财务管理的发票窗口同步维护全部结算单元')
    if len(matches)>1 or len(matches[0].get('ledger_root_ids',[]))>1:
        if any(unit['unit_invoice'].get('cycles') for unit in matches):raise HTTPException(409,'该项目涉及整份结算单元发票，请从对应结算单元的发票流程维护')
        from customer_statement_workspace import StatementWorkspace,StatementWorkspaceHistory,empty_payload
        from invoice_lifecycle_state import write_invoice
        value=write_invoice({key:deepcopy(before.get(key)) for key in ('invoice_status','proofs','issued_by','issued_at')},data,user,business_now())
        if not value.get('events'):return
        owner=db.query(StatementWorkspace).filter_by(client_id=client_id).with_for_update().first()
        if owner is None:owner=StatementWorkspace(client_id=client_id,payload=empty_payload(),revision=0);db.add(owner);db.flush()
        previous=deepcopy(owner.payload);after=deepcopy(previous)
        after.setdefault('_invoice_project_events',{}).setdefault(module+':'+str(project_id),[]).extend({**event,'project_id':str(project_id)} for event in value['events'])
        owner.payload=after;owner.revision+=1;owner.updated_by=user.id;owner.updated_at=business_now()
        db.add(StatementWorkspaceHistory(client_id=client_id,revision=owner.revision,actor_id=user.id,actor_name=user.full_name or user.username,
            action='project_invoice_event',changes={'module':module,'project_id':str(project_id)},before=previous,after=after))
        db.flush();return
    unit=matches[0]
    from invoice_lifecycle_state import write_invoice
    previous=unit['unit_invoice'] if unit['unit_invoice'].get('cycles') else {key:deepcopy(before.get(key)) for key in ('invoice_status','proofs','issued_by','issued_at')}
    invoice=write_invoice(previous,data,user,business_now())
    store_lifecycle(db,user,module,unit,invoice)
    if previous.get('proofs') and not invoice.get('proofs'):
        from invoice_proof_deletions import clear_open_request
        clear_open_request(db,user,module,unit)


def current_request_unit(db,user,scope):
    unit=next((row for row in present(db,scope['module'],ledger(db,user,scope['module'],client_id=UUID(scope['client_id']))) if str(row['id'])==scope['unit_id']),None)
    validate_request_unit(unit, scope)
    return unit


def validate_request_unit(unit, scope):
    if not unit or set(unit['ledger_root_ids'])!=set(scope['project_ids']) or unit.get('ledger_amounts',{})!=scope['amounts']:
        raise HTTPException(409,'开票需求对应的结算范围或金额已变化，请先核对单据')
