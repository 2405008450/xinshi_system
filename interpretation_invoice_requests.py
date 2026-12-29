"""口译开票需求与回执，独立保存于既有口译财务 JSON，复用发票主体和负责人。"""
from invoice_status import InvoiceStatus
from copy import deepcopy
from uuid import UUID,uuid4
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import cast,String
from pydantic import BaseModel,Field
from database import get_db
from models import AppNotification, AppUser
from routers.auth import get_current_user
from annotation_progress_time import business_now
from invoice_parties import InvoiceType,SubjectKey,profile,subject,SUBJECTS,INVOICE_TYPES
from invoice_workflow import batch_settings,commit_notices
import interpretation_customer_finance as finance

from business_finance_source import MODULE, select_module
import business_finance_source as sources
router=APIRouter(prefix='/invoice-requests',tags=['财务开票需求'],dependencies=[Depends(select_module)])

def request_storage(db,target,create=False):
    if MODULE.get()=='interpretation':return finance.record(db,'project',target)
    project=sources.owner(db,target)
    client=project.client or (project.sub_client.parent_client if project.sub_client else None)
    if not client:raise HTTPException(422,'请先关联客户')
    row=finance.record(db,'client',client.id)
    if not row and create:
        row=finance.InterpretationCustomerFinance(client_id=client.id,payload={},revision=0);db.add(row);db.flush()
    return row


def preview(db,user,target,subject_key=None,project_ids=None,statement_refs=None,unit_ref=None,unit_refs=None):
    finance.permission(db,user,'project')
    from business_finance import invoice_scope
    if unit_ref or unit_refs:
        scope={'mode':'batch','month':'','client_name':''};items=[]
    elif statement_refs:
        from business_special_statements import invoice_items
        items=invoice_items(db,user,statement_refs)
        scope={'mode':'special_statement','month':'、'.join(dict.fromkeys(item['month'] for item in items)),'client_name':'、'.join(dict.fromkeys(item['client_name'] for item in items))}
    else:
        if MODULE.get()=='interpretation':scope=finance.get_invoice(target,db=db,user=user)
        else:
            from business_finance import invoice_scope
            scope=invoice_scope(db,MODULE.get(),target)
        if project_ids:
            ids=list(dict.fromkeys(project_ids))
            if target not in ids or len(ids)!=len(project_ids) or len(ids)>500:raise HTTPException(422,'请选择不重复的开票项目，并包含当前项目')
            items=[];scopes=[scope]
            for uid in ids:
                current=scope if uid==target else finance.get_invoice(uid,db=db,user=user) if MODULE.get()=='interpretation' else invoice_scope(db,MODULE.get(),uid)
                item=next((item for item in current['items'] if item['id']==str(uid)),None)
                if not item or not item['required']:raise HTTPException(422,'所选项目不需开票或随母订单结算，请重新选择')
                items.append({**item,'settlement_mode':current['mode']});scopes.append(current)
            clients=list(dict.fromkeys(value['client_name'] for value in scopes))
            months=list(dict.fromkeys(value['month'] for value in scopes if value.get('month')))
            scope={**scope,'mode':'batch','client_name':'、'.join(clients),'month':'、'.join(months)}
        else:items=[item for item in scope['items'] if item['required']]
    if unit_ref or unit_refs:
        from uuid import uuid5,NAMESPACE_URL
        from invoice_settlement_units import resolve_ref,request_scope
        refs=[unit_ref] if unit_ref else unit_refs
        if len({ref.unit_id for ref in refs})!=len(refs):raise HTTPException(422,'开票结算单元不能重复选择')
        transformed=[]
        for ref in refs:
            unit=resolve_ref(db,user,MODULE.get(),ref)
            anchor=unit['ledger_root_ids'][0]
            if unit.get('invoice_scope')=='special':
                doc=unit['special_document']
                selected=dict(id=anchor,client_id=unit['client_id'],sub_client_id=None,revision=doc['revision'],order_no=doc['statement'].get('statement_number') or doc['name'],project_name=doc['name'],subject_key=doc['subject_key'],invoice_type='electronic_normal',month='、'.join(unit['ledger_months']),client_name=doc['statement'].get('client_name',''))
            else:selected=next((item for item in items if item['id']==anchor),None)
            if not selected:
                current=finance.get_invoice(UUID(anchor),db=db,user=user) if MODULE.get()=='interpretation' else invoice_scope(db,MODULE.get(),UUID(anchor))
                selected=next((item for item in current['items'] if item['id']==anchor),None)
            if not selected or not unit['invoice_required']:raise HTTPException(422,'请先确认该结算单元需开票')
            transformed.append({**selected,'id':str(uuid5(NAMESPACE_URL,'invoice-unit:'+MODULE.get()+':'+unit['id'])),
                    'anchor_id':anchor,'project_name':unit.get('ledger_label') or selected['project_name'],
                    'totals':unit['ledger_amounts'],'settlement_unit':request_scope(unit,MODULE.get()),'required':True})
        if not any(str(target) in row['settlement_unit']['project_ids'] for row in transformed):raise HTTPException(422,'当前项目不属于所选结算单元')
        items=transformed
        scope.update(month='、'.join(dict.fromkeys(item.get('month','') for item in items)),client_name='、'.join(dict.fromkeys(item.get('client_name','') for item in items)))
    for item in items:
        if not item['client_id']:raise HTTPException(422,'请先为项目关联客户')
        info=profile(db,UUID(item['client_id']),UUID(item['sub_client_id']) if item['sub_client_id'] else None)
        item.update(buyer_group=item['sub_client_id'] or item['client_id'],buyer_options=info['parties'] or [info['party']],buyer=info['party'],default_subject=info['subject_key'],invoice_type=item.get('invoice_type') or info['invoice_type'])
    config=batch_settings(db,subject_key)
    from invoice_workflow import recipient_settings_by_subject
    return dict(recipient_settings=recipient_settings_by_subject(db),projects=items,mode=scope['mode'],month=scope['month'],client_name=scope['client_name'],subjects=[subject(db,key) for key in SUBJECTS],settings_revision=config['revision'],recipients=[item for item in config['users'] if item['id'] in config['user_ids']])


def silent_processor(db,user,request):
    """欧阳可处理熊旺获派的招聘开票需求，不加入通知接收名单。"""
    if (not db or not user or not user.is_active or getattr(user,'is_deleted',False)
            or (user.username or '').casefold()!='jinglin'
            or request.get('module','interpretation')!='recruitment'):
        return False
    if not finance.user_has_permission(db,user.id,'projects:write'):return False
    reference=db.query(AppUser.id).filter(AppUser.username=='xiongwang',AppUser.is_active.is_(True),AppUser.is_deleted.is_(False)).first()
    return bool(reference and str(reference.id) in request.get('recipients',[]))


def can_process(db,user,request):
    return str(user.id) in request.get('recipients',[]) or silent_processor(db,user,request)


def value(request,user,db=None):
    return {**deepcopy(request),'is_sender':request['created_by']==str(user.id),'is_recipient':str(user.id) in request['recipients'],
            'can_process':can_process(db,user,request),
            'has_received_request':str(user.id) in request.get('request_receipts',{}),
            'has_received_completion':str(user.id) in request.get('completion_receipts',{})}


def save(db,user,row,before,payload):
    row.payload=payload;row.revision+=1
    db.add(finance.InterpretationCustomerFinanceHistory(finance_id=row.id,revision=row.revision,actor_id=user.id,actor_name=user.full_name or user.username,before=deepcopy(before),after=deepcopy(payload)))


def locate(db,uid,user):
    model=finance.InterpretationCustomerFinance
    query=db.query(model).filter(model.payload['_oral_invoice_requests'][str(uid)].as_string().is_not(None))
    if query.with_entities(model.payload['_oral_invoice_requests'][str(uid)]['module'].as_string()).scalar()=='multi':
        from multi_invoice_requests import lock_request
        row,request=lock_request(db,uid)
    else:
        row=query.with_for_update().populate_existing().first()
        request=(row.payload.get('_oral_invoice_requests') or {}).get(str(uid)) if row else None
    if not request:raise HTTPException(404,'开票需求不存在')
    if request.get('module')!='multi':MODULE.set(request.get('module','interpretation'))
    if request['created_by']!=str(user.id) and not can_process(db,user,request):raise HTTPException(403,'无权查看该开票需求')
    return row,deepcopy(request)


LABELS={'interpretation':'口译','annotation':'标注','recruitment':'招聘', 'development': '开发/AI','multi':'多类项目'}


def label(request=None):
    return LABELS.get((request or {}).get('module') or MODULE.get(),'口译')


def notice(user_id,request,title,kind):
    from business_invoice_notification_titles import title as module_title
    title=module_title(request,title)
    return AppNotification(id=uuid4(),recipient_user_id=UUID(user_id),title=title,content=f"{request['snapshot']['client_name']} · {request['snapshot']['month']} · {request['snapshot']['sender']}，请打开核对。",notification_type=kind,related_project_id=None,related_project_type='business_invoice_request',related_entity_id=UUID(request['id']),is_read=False,created_at=business_now().replace(tzinfo=None))


class StatementRef(BaseModel):
    board_id:UUID
    revision:int=Field(ge=0)


from invoice_issuer_groups import IssuerChoice, freeze_issuers
from invoice_settlement_units import UnitRef

class Send(BaseModel):
    request_number:str|None=Field(default=None,max_length=30)
    unit_ref:UnitRef|None=None
    unit_refs:list[UnitRef]=Field(default_factory=list,max_length=100)
    issuer_mode:Literal['one','multiple']='one'
    buyer_issuers:dict[str,IssuerChoice]=Field(default_factory=dict)
    statement_refs:list[StatementRef]=Field(default_factory=list,max_length=100)
    project_ids:list[UUID]=Field(default_factory=list,max_length=500)
    subject_key:SubjectKey
    invoice_type:InvoiceType='electronic_normal'
    tax_rate:Literal[1,3,6]|None=None
    buyer_choices:dict[str,int]=Field(default_factory=dict)
    settings_revision:int=Field(ge=0)
    expected_user_ids:list[UUID]=Field(default_factory=list,max_length=500)
    project_revisions:dict[str,int]
    idempotency_key:UUID
    note:str=Field(default='',max_length=2000)


@router.get('/project/{target}/preview')
def read_preview(target:UUID,db=Depends(get_db),user=Depends(get_current_user),project_ids:list[UUID]|None=Query(None),statement_refs:str|None=None,unit_ref:str|None=None,unit_refs:str|None=None):
    refs=None
    if isinstance(statement_refs,str):
        import json
        try:refs=[StatementRef.model_validate(item) for item in json.loads(statement_refs)]
        except (ValueError,TypeError):raise HTTPException(422,'特殊结算单选择无效')
        if not refs or len(refs)>100:raise HTTPException(422,'请选择1至100份单据')
    if unit_ref:
        import json
        try:unit_ref=UnitRef.model_validate(json.loads(unit_ref))
        except (ValueError,TypeError):raise HTTPException(422,'开票结算范围无效')
    if unit_refs:
        import json
        try:unit_refs=[UnitRef.model_validate(item) for item in json.loads(unit_refs)]
        except (ValueError,TypeError):raise HTTPException(422,'开票结算范围无效')
        if not unit_refs or len(unit_refs)>100:raise HTTPException(422,'请选择1至100个开票单元')
    return preview(db,user,target,unit_ref=unit_ref,unit_refs=unit_refs,project_ids=project_ids if isinstance(project_ids,list) else None,statement_refs=refs)


@router.post('/project/{target}/send')
def send(target:UUID,data:Send,db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project',True)
    early=request_storage(db,target,False)
    submission=data.model_dump(mode='json',exclude=({'project_ids'} if not data.project_ids else set())|({'statement_refs'} if not data.statement_refs else set()))
    if data.request_number is None:submission.pop('request_number',None)
    existing=next((item for item in (early.payload.get('_oral_invoice_requests',{}) if early else {}).values() if item['idempotency_key']==str(data.idempotency_key)),None)
    if existing:
        if existing['created_by']!=str(user.id) or existing['submission']!=submission:raise HTTPException(409,'发送标识不匹配')
        return value(existing,user,db)
    project=sources.owner(db,target)
    # 与收费保存保持同一客户→项目锁序。
    from models import Client
    selected_ids=data.project_ids or [target]
    if data.statement_refs:
        from business_special_statements import invoice_items
        selected_ids=[UUID(uid) for item in invoice_items(db,user,data.statement_refs) for uid in item['project_ids']]
    if data.unit_ref or data.unit_refs:
        from invoice_settlement_units import resolve_ref
        selected_ids=list({UUID(uid) for ref in ([data.unit_ref] if data.unit_ref else data.unit_refs) for uid in resolve_ref(db,user,MODULE.get(),ref)['ledger_root_ids']})
    selected=[sources.owner(db,uid) for uid in selected_ids]
    clients={item.client_id or (item.sub_client.parent_client_id if item.sub_client else None) for item in selected}-{None}
    db.query(Client).filter(Client.id.in_(clients)).order_by(Client.id).with_for_update().all()
    db.query(sources.model()).filter(sources.model().id.in_([item.id for item in selected])).order_by(sources.model().id).with_for_update().all()
    row=request_storage(db,target,True)
    if not row:raise HTTPException(422,'请先保存项目收费资料')
    before=deepcopy(row.payload);payload=deepcopy(before);requests=payload.setdefault('_oral_invoice_requests',{})
    submission=data.model_dump(mode='json',exclude=({'project_ids'} if not data.project_ids else set())|({'statement_refs'} if not data.statement_refs else set()))
    if data.request_number is None:submission.pop('request_number',None)
    existing=next((item for item in requests.values() if item['idempotency_key']==str(data.idempotency_key)),None)
    if existing:
        if existing['created_by']!=str(user.id) or existing['submission']!=submission:raise HTTPException(409,'发送标识不匹配')
        return value(existing,user,db)
    snapshot=preview(db,user,target,data.subject_key,data.project_ids,data.statement_refs,data.unit_ref,data.unit_refs)
    if not snapshot['projects']:raise HTTPException(422,'当前结算范围没有需开发票项目，请先确认发票需求')
    from invoice_settlement_units import check_project_requests
    check_project_requests(db,MODULE.get(),snapshot['projects'])
    if data.issuer_mode=='multiple':
        configs,frozen=freeze_issuers(db,snapshot['projects'],data.buyer_issuers,lambda item:item['buyer_group'])
        snapshot['recipients']=configs['users'];snapshot['buyer_issuers']=frozen
    if data.issuer_mode=='one' and (data.settings_revision!=snapshot['settings_revision'] or {str(uid) for uid in data.expected_user_ids}!={item['id'] for item in snapshot['recipients']}):raise HTTPException(409,'开票接收人设置已变化，请重新加载')
    if data.project_revisions!={item['id']:item['revision'] for item in snapshot['projects']}:raise HTTPException(409,'项目开票资料已变化，请重新加载')
    if data.issuer_mode=='multiple':rate=None
    elif data.invoice_type.endswith('_special'):
        rate=data.tax_rate or (6 if data.subject_key=='guangzhou' else None)
        if rate not in ({6} if data.subject_key=='guangzhou' else {1,3}):raise HTTPException(422,'请按开票主体选择专票税率')
    else:rate=None
    for item in snapshot['projects']:
        index=data.buyer_choices.get(item['buyer_group'],0)
        if not 0<=index<len(item['buyer_options']):raise HTTPException(409,'客户开票资料已变化')
        item['buyer']=item['buyer_options'][index]
        if not item['buyer'].get('title'):raise HTTPException(422,'请先填写客户开票抬头')
        if not item['totals']:raise HTTPException(422,'请先补全含税结算金额，再发送开票需求')
    snapshot['issuer_mode']=data.issuer_mode
    snapshot.update(subject=subject(db,data.subject_key),invoice_type=INVOICE_TYPES[data.invoice_type],tax_rate=rate,note=data.note,sender=user.full_name or user.username)
    request=dict(module=MODULE.get(),id=str(uuid4()),anchor_id=str(target),created_by=str(user.id),created_at=business_now().isoformat(),revision=1,recipients=[item['id'] for item in snapshot['recipients']],snapshot=snapshot,request_receipts={},completion_receipts={},completed_by=None,idempotency_key=str(data.idempotency_key),submission=submission)
    from invoice_request_numbers import consume
    snapshot['request_number']=consume(db,user,data.request_number,request['id'])
    snapshot['recipient_ids']=request['recipients']
    requests[request['id']]=request;save(db,user,row,before,payload)
    db.flush()
    if snapshot['mode'] not in ('special','special_statement'):
        from finance_subject_sync import synchronize, scope as subject_scope
        synced=set()
        for item in snapshot['projects']:
            if item.get('settlement_mode')=='special':continue
            project=sources.owner(db,UUID(item.get('anchor_id') or item['id']))
            finance_row=sources.record(db,project.id)
            client_id,sub_id=subject_scope(db,MODULE.get(),project,finance_row.payload if finance_row else {})
            if (client_id,sub_id) not in synced:
                synchronize(db,user,client_id,item.get('issuer',{}).get('subject_key',data.subject_key),sub_id,source='invoice');synced.add((client_id,sub_id))
    from invoice_settlement_units import record_issue_request
    record_issue_request(db,user,snapshot['projects'],snapshot,request['id'],MODULE.get())
    notices=[notice(uid,request,f"{label(request)}开票需求 · {snapshot['projects'][0]['order_no']}",'invoice_request') for uid in request['recipients']]
    db.add_all(notices);commit_notices(db,notices)
    return value(request,user,db)


@router.get('/project/{target}/history')
def history(target:UUID,db=Depends(get_db),user=Depends(get_current_user)):
    finance.permission(db,user,'project')
    sources.owner(db,target)
    rows=db.query(finance.InterpretationCustomerFinance).filter(cast(finance.InterpretationCustomerFinance.payload,String).contains(str(target))).all()
    def belongs(item):
        projects=item.get('snapshot',{}).get('projects',[])
        if item.get('module')=='multi':
            return any(project.get('module')==MODULE.get() and str(target) in project['settlement_unit']['project_ids'] for project in projects)
        return item.get('module','interpretation')==MODULE.get() and (item.get('anchor_id')==str(target) or any(project['id']==str(target) for project in projects))
    requests=[item for row in rows for item in (row.payload.get('_oral_invoice_requests') or {}).values() if belongs(item)]
    return {'items':[value(item,user,db) for item in sorted(requests,key=lambda item:item['created_at'],reverse=True) if item['created_by']==str(user.id) or can_process(db,user,item)]}


@router.get('/request/{uid}')
def read(uid:UUID,db=Depends(get_db),user=Depends(get_current_user)):
    _,request=locate(db,uid,user)
    return value(request,user,db)


class Action(BaseModel):
    revision:int=Field(ge=1)
    action:Literal['receive','upload','complete','receive_completion']
    project_id:UUID|None=None
    invoice_status:InvoiceStatus='issued'
    proofs:str=Field(default='',max_length=20000)
    receipt_proofs:str=Field(default='',max_length=20000)


@router.post('/request/{uid}')
def update(uid:UUID,data:Action,db=Depends(get_db),user=Depends(get_current_user)):
    row,request=locate(db,uid,user)
    if data.revision!=request['revision']:raise HTTPException(409,'需求已更新，请重新加载')
    recipient=can_process(db,user,request);sender=str(user.id)==request['created_by']
    if data.action in ('receive','upload','complete') and not recipient:raise HTTPException(403,'仅获授权的开票处理人员可操作')
    before=deepcopy(row.payload);payload=deepcopy(before);now=business_now().isoformat();who=dict(name=user.full_name or user.username,at=now)
    notices=[]
    if data.action=='receive':
        request['request_receipts'][str(user.id)]=who
        notices=[notice(request['created_by'],request,f'{label(request)}开票需求已收到','invoice_request_received')]
    elif data.action=='upload':
        if str(user.id) not in request['request_receipts']:raise HTTPException(409,'请先发送收到回执')
        if not data.project_id or str(data.project_id) not in {item['id'] for item in request['snapshot']['projects']}:raise HTTPException(422,'项目不属于该需求')
        if request.get('module')=='multi':
            from multi_invoice_requests import _save_invoice
            _save_invoice(db,user,row,request,data)
            db.commit()
            return value(request,user,db)
        from statement_special_documents import validate_invoice_proofs
        validate_invoice_proofs(db,data.proofs)
        selected=next(item for item in request['snapshot']['projects'] if item['id']==str(data.project_id))
        issuer=selected.get('issuer') or request['submission']
        if selected.get('settlement_unit'):
            from invoice_settlement_units import current_request_unit,save_unit,UnitWrite
            scope=selected['settlement_unit'];unit=current_request_unit(db,user,scope)
            current_number=unit['unit_invoice'].get('pending_issue_request') or unit['unit_invoice'].get('request_number')
            if current_number and request['snapshot'].get('request_number')!=current_number:raise HTTPException(409,'该发票已进入新的开票需求，请打开对应的新需求')
            if not data.proofs.strip() and unit['unit_invoice'].get('proofs'):
                previous=request.get('invoices',{}).get(str(data.project_id),{})
                if previous.get('proofs')!=unit['unit_invoice']['proofs']:
                    raise HTTPException(409,'发票内容已变化，请在财务发票窗口核对后再删除')
            save_unit(db,user,scope['module'],UUID(scope['client_id']),UnitWrite(unit_id=scope['unit_id'],version=unit['invoice_version'],
                      invoice_status=data.invoice_status,proofs=data.proofs,
                      customer_sent=bool(unit['unit_invoice'].get('customer_sent'))),commit=False)
            if row.payload!=before:
                payload=deepcopy(row.payload)
            invoice=dict(invoice_status=data.invoice_status,proofs=data.proofs,subject_key=issuer['subject_key'])
        elif request['snapshot'].get('mode')=='special_statement':
            from business_special_statements import register_request_invoice
            target_row=register_request_invoice(db,user,request,data.project_id,data)
            invoice=dict(invoice_status=data.invoice_status,proofs=data.proofs,subject_key=issuer['subject_key'])
            if target_row.id==row.id:payload=deepcopy(target_row.payload)
        else:
            target_row=sources.record(db,data.project_id)
            if not target_row:raise HTTPException(404,'项目收费资料不存在')
            target_before=deepcopy(target_row.payload);target_payload=deepcopy(target_before)
            invoice=dict(invoice_status=data.invoice_status,proofs=data.proofs,subject_key=issuer['subject_key'],invoice_type=issuer['invoice_type'],buyer_index=request['submission']['buyer_choices'].get(next(item['buyer_group'] for item in request['snapshot']['projects'] if item['id']==str(data.project_id)),0))
            target_payload['invoice']=invoice
            if request.get('module','interpretation')!='interpretation':
                import business_finance as business
                target_entity=sources.owner(db,data.project_id)
                business.append(db,MODULE.get(),target_entity,target_payload,user)
            elif target_row.id==row.id:payload['invoice']=invoice
            else:save(db,user,target_row,target_before,target_payload)
        if not data.proofs.strip():
            from invoice_proof_deletions import log_request_deletion
            previous=request.get('invoices',{}).get(str(data.project_id),{})
            log_request_deletion(request,user,previous.get('proofs'),project_id=str(data.project_id))
        request.setdefault('invoices',{})[str(data.project_id)]={**invoice,**who}
    elif data.action=='complete':
        if str(user.id) not in request['request_receipts']:raise HTTPException(409,'请先发送收到回执')
        if any(request.get('invoices',{}).get(item['id'],{}).get('invoice_status')!='issued' or not request.get('invoices',{}).get(item['id'],{}).get('proofs') for item in request['snapshot']['projects']):raise HTTPException(422,'请先登记所有项目的已开发票及附件')
        if request.get('module')=='multi':
            from multi_invoice_requests import _current
            _current(db,user,request)
        request['completed_by']=who;notices=[notice(request['created_by'],request,f'{label(request)}开票完成','invoice_completed')]
    else:
        if not sender or not request.get('completed_by'):raise HTTPException(403,'仅需求人可在开票完成后回执')
        request['completion_receipts'][str(user.id)]=who;notices=[notice(uid,request,f'{label(request)}发票已收到','invoice_received') for uid in request['recipients']]
    request['revision']+=1;payload.setdefault('_oral_invoice_requests',{})[str(uid)]=request;save(db,user,row,before,payload)
    db.add_all(notices);commit_notices(db,notices)
    return value(request,user,db)


from multi_invoice_requests import router as multi_invoice_router
router.include_router(multi_invoice_router)
