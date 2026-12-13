"""四类项目复用查账结算单元开票；单据发票按单元保存，避免拆单互相覆盖。"""
from invoice_status import InvoiceStatus
from copy import deepcopy
import hashlib
import inspect
import json
from typing import Literal
from uuid import UUID
from fastapi import Depends, HTTPException, Query
from fastapi.params import Param
from pydantic import BaseModel, Field
from database import get_db
from routers.auth import get_current_user, require_any_permission
from annotation_progress_time import business_now, business_datetime

Module=Literal['translation','interpretation','annotation','recruitment']


def ledger(db,user,module,manager_ids=None,only_mine=False,manager_basis='customer',client_id=None,excluded_customers=''):
    from invoice_special_units import units as special_units
    standard=standard_ledger(db,user,module,manager_ids,only_mine,manager_basis,client_id,excluded_customers)
    special=special_units(db,user,module,client_id,manager_ids,only_mine,manager_basis,standard,excluded_customers)
    boards={unit['ledger_board_id'] for unit in special}
    return [unit for unit in standard if unit.get('ledger_board_id') not in boards and unit.get('mode')!='special' and unit.get('payment_method')!='special' and unit.get('settlement_mode')!='special']+special


def standard_ledger(db,user,module,manager_ids=None,only_mine=False,manager_basis='customer',client_id=None,excluded_customers=''):
    if module!='translation':
        from business_finance import ledger as read
        return read(module,client_id=client_id,only_mine=only_mine,manager_ids=manager_ids,manager_basis=manager_basis,excluded_customers=excluded_customers,db=db,user=user)['audit_units']
    from translation_customer_finance import page
    # Resolve FastAPI's declarative defaults for the same read-only service call.
    defaults={key:(value.default.default if isinstance(value.default,Param) else value.default)
              for key,value in inspect.signature(page).parameters.items()}
    defaults.update(db=db,user=user,ledger_view=True,include_invoice_status=True,include_payment_status=True,
                    manager_ids=manager_ids,only_mine=only_mine,manager_basis=manager_basis,excluded_customers=excluded_customers,client_id=client_id,
                    skip=0,limit=100000,settlement_scope='standard',audit_customer_groups=True)
    return page(**defaults)['items']


def storage_key(module,unit):
    return module+':'+hashlib.sha256(str(unit['id']).encode()).hexdigest()


def version(unit,invoice):
    data={'id':unit['id'],'roots':sorted(unit.get('ledger_root_ids',[])),
          'amounts':unit.get('ledger_amounts',{}),'invoice':invoice}
    return hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()


def present(db,module,units,owners=None):
    from customer_statement_workspace import StatementWorkspace
    ids={UUID(str(row['client_id'])) for row in units if row.get('client_id')}
    owners=({str(row.client_id):row for row in db.query(StatementWorkspace).filter(StatementWorkspace.client_id.in_(ids))} if ids else {}) if owners is None else {str(key):value for key,value in owners.items()}
    for unit in units:
        owner=owners.get(str(unit.get('client_id')))
        saved=((owner.payload or {}).get('_financial_invoice_units',{}) if owner else {}).get(storage_key(module,unit),{})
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
        project_events=[event for uid in ([] if unit.get('invoice_scope')=='special' else unit.get('ledger_root_ids',[])) for event in ((owner.payload or {}).get('_invoice_project_events',{}).get(module+':'+str(uid),[]) if owner else [])]
        events={event['id']:event for event in [*unit['unit_invoice'].get('events',[]),*project_events]}
        if events:unit['unit_invoice']['events']=sorted(events.values(),key=lambda event:(event.get('at',''),event['id']))
        unit['invoice_version']=version(unit,unit['unit_invoice'])
        unit['unit_invoice_key']=storage_key(module,unit)
    return units


class UnitWrite(BaseModel):
    unit_id:str=Field(min_length=1,max_length=1000)
    version:str=Field(min_length=64,max_length=64)
    invoice_status:InvoiceStatus='issued'
    proofs:str=Field(default='',max_length=20000)
    customer_sent:bool=False


def install(router):
    @router.get('/settlement-units/{module}')
    def read(module:Module,manager_ids:list[UUID]|None=Query(None),only_mine:bool=False,
             excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',client_id:UUID|None=None,
             db=Depends(get_db),user=Depends(require_any_permission('projects:read','projects:write','finance:read','finance:write'))):
        units=present(db,module,ledger(db,user,module,manager_ids,only_mine,manager_basis,client_id,excluded_customers))
        attach_request_history(db,module,units)
        return {'items':units}

    @router.put('/settlement-units/{module}/{client_id}')
    def save(module:Module,client_id:UUID,data:UnitWrite,db=Depends(get_db),user=Depends(require_any_permission('projects:write','finance:write'))):
        return save_unit(db,user,module,client_id,data)


def save_unit(db,user,module,client_id,data,*,commit=True):
    from models import Client
    from customer_statement_workspace import StatementWorkspace, StatementWorkspaceHistory, empty_payload
    from statement_special_documents import validate_invoice_proofs
    validate_invoice_proofs(db,data.proofs)
    if not db.query(Client).filter_by(id=client_id).with_for_update().first():raise HTTPException(404,'客户不存在')
    units=present(db,module,ledger(db,user,module,client_id=client_id))
    unit=next((row for row in units if str(row['id'])==data.unit_id),None)
    if not unit or str(unit.get('client_id'))!=str(client_id):raise HTTPException(409,'结算范围已变化，请重新加载')
    if unit['invoice_version']!=data.version:raise HTTPException(409,'单据、金额或发票已变化，请重新加载')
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
    if commit:db.commit()
    else:db.flush()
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


def match_request_history(module,units,requests):
    """Match explicit settlement identities before falling back to legacy project scopes."""
    for unit in units:
        roots=set(map(str,unit.get('ledger_root_ids',[])))
        unit.setdefault('unit_invoice',{})
        records={}
        for request in sorted(requests,key=lambda item:str(item['created_at']),reverse=True):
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
                records[str(request['id'])]={'id':str(request['id']),'sender':snapshot.get('sender') or '未记录',
                    'created_at':request['created_at'],'request_number':snapshot.get('request_number')}
                if not unit['unit_invoice'].get('issuer_snapshot'):
                    selected=next((row for row in projects if row.get('settlement_unit',{}).get('unit_id')==str(unit['id']) or str(row.get('anchor_id') or row.get('project_id') or row.get('id')) in roots),{})
                    unit['unit_invoice']['issuer_snapshot']={**{key:deepcopy(snapshot.get(key)) for key in ('subject','invoice_type','tax_rate','note','sender')},
                        'project':deepcopy(selected),'issuer':deepcopy(selected.get('issuer') or {}),'recipients':request.get('recipients') or snapshot.get('recipient_ids',[])}
        unit['invoice_request_records']=sorted(records.values(),key=lambda row:row['created_at'],reverse=True)


def attach_request_history(db,module,units):
    if not units:return
    from sqlalchemy import inspect as db_inspect, String, cast
    requests=[]
    if module=='translation':
        from invoice_workflow import InvoiceRequest
        if db_inspect(db.connection()).has_table(InvoiceRequest.__tablename__):
            requests=[{'id':row.id,'project_id':row.project_id,'snapshot':row.snapshot,'recipients':row.recipients,
                       'created_at':business_datetime(row.created_at).isoformat()}
                      for row in db.query(InvoiceRequest).order_by(InvoiceRequest.created_at.desc(),InvoiceRequest.id.desc())]
    else:
        from interpretation_customer_finance import InterpretationCustomerFinance
        for row in db.query(InterpretationCustomerFinance).filter(cast(InterpretationCustomerFinance.payload,String).contains('_oral_invoice_requests')):
            requests.extend(request for request in (row.payload or {}).get('_oral_invoice_requests',{}).values()
                            if request.get('module','interpretation')==module)
    match_request_history(module,units,requests)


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


def record_issue_request(db,user,projects,snapshot,request_id,module):
    from invoice_lifecycle_state import add_event,ensure_cycles
    from uuid import UUID
    seen=set()
    for project in projects:
        scope=project.get('settlement_unit')
        if not scope or scope['unit_id'] in seen:continue
        seen.add(scope['unit_id'])
        unit=current_request_unit(db,None,scope)
        invoice=deepcopy(unit['unit_invoice']);ensure_cycles(invoice)
        if invoice.get('pending_adjustment'):raise HTTPException(409,'该发票的作废或红冲需求尚未处理完成')
        invoice['request_number']=snapshot['request_number'];invoice['pending_issue_request']=snapshot['request_number']
        invoice['issue_request_id']=str(request_id)
        invoice['issuer_snapshot']={**{key:deepcopy(snapshot.get(key)) for key in ('subject','invoice_type','tax_rate','note','sender','recipient_names')},
            'project':deepcopy(project),'issuer':deepcopy(project.get('issuer') or {}),'recipients':deepcopy(snapshot.get('recipient_ids',[]))}
        add_event(invoice,'issue_requested',user,business_now(),request_number=snapshot['request_number'],request_id=str(request_id))
        store_lifecycle(db,user,module,unit,invoice)


def record_project_invoice_write(db,user,module,project_id,client_id,before,data):
    """Legacy project editors join the same unit history when the scope is unambiguous."""
    if not client_id:return
    matches=[unit for unit in present(db,module,ledger(db,None,module,client_id=client_id)) if unit.get('invoice_scope')!='special' and str(project_id) in unit.get('ledger_root_ids',[])]
    if not matches:return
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


def current_request_unit(db,user,scope):
    unit=next((row for row in present(db,scope['module'],ledger(db,user,scope['module'],client_id=UUID(scope['client_id']))) if str(row['id'])==scope['unit_id']),None)
    if not unit or set(unit['ledger_root_ids'])!=set(scope['project_ids']) or unit.get('ledger_amounts',{})!=scope['amounts']:
        raise HTTPException(409,'开票需求对应的结算范围或金额已变化，请先核对单据')
    return unit
