"""Four-module invoice void/red-credit requests, receipts and immutable cycle history."""
from copy import deepcopy
import logging
from datetime import datetime
from typing import Literal,Annotated
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import cast,String
from database import get_db
from models import AppNotification,AppUser
from routers.auth import get_current_user,require_any_permission
from annotation_progress_time import business_now,business_datetime
from invoice_settlement_units import Module,UnitRef,current_request_unit,request_scope,store_lifecycle
from invoice_lifecycle_state import is_issued,ensure_cycles,add_event,finish_adjustment,status_base
from invoice_request_numbers import consume

router=APIRouter(prefix='/invoice-lifecycle',tags=['发票作废红冲流程'])
write=require_any_permission('projects:write','finance:write')


class TypedRef(UnitRef):
    module:Module


class Selection(BaseModel):
    module:Module|Literal['multi']
    refs:list[TypedRef|UnitRef]=Field(min_length=1,max_length=100)
    kind:Literal['void','red']='void'


class Send(Selection):
    request_number:str=Field(max_length=30)
    idempotency_key:UUID
    cross_month_confirmed:bool=False
    note:str=Field(default='',max_length=2000)


class Action(BaseModel):
    revision:int=Field(ge=1)
    action:Literal['receive','complete']
    proofs:dict[str,Annotated[str,Field(max_length=20000)]]=Field(default_factory=dict,max_length=100)


def _adjustment_units(db, user, data):
    # 同一张合开发票不可只作废其中一行。从原业务窗口进入时也要展示所有关联单元。
    from invoice_settlement_units import ledger, present
    cache = {}
    selected = {}
    def lookup(module, client, unit_id):
        key = (module, client)
        if key not in cache:
            rows = present(db, module, ledger(db, user, module, client_id=client))
            cache[key] = {str(row['id']): row for row in rows if str(row.get('client_id')) == str(client)}
        unit = cache[key].get(unit_id)
        if not unit:
            raise HTTPException(409, '发票关联的结算范围已变化，请重新加载')
        return unit

    for ref in data.refs:
        module = getattr(ref, 'module', data.module)
        if module == 'multi' or data.module not in (module, 'multi'):
            raise HTTPException(422, '请选择正确的项目类型')
        key = (module, ref.client_id, ref.unit_id)
        if key in selected:
            raise HTTPException(422, '结算单元不能重复选择')
        unit = lookup(*key)
        if ref.version != unit['invoice_version']:
            raise HTTPException(409, '结算单据、范围或发票已变化，请重新加载')
        selected[key] = unit

    for (module, client, unit_id), unit in list(selected.items()):
        invoice = unit['unit_invoice']
        request_id = invoice.get('multi_request_id')
        if not request_id:
            continue
        group = invoice.get('multi_units') or []
        if not group or len(group) != invoice.get('multi_unit_count'):
            raise HTTPException(409, '合开发票关联单元不完整，请核实原开票需求')
        for member in group:
            if str(member['client_id']) != str(client):
                raise HTTPException(409, '合开发票的所属客户已变化')
            key = (member['module'], client, member['unit_id'])
            linked = lookup(*key)
            if linked['unit_invoice'].get('multi_request_id') != request_id:
                raise HTTPException(409, '关联单元已进入其他开票需求，请核对原合开发票')
            selected[key] = linked
    if len(selected) > 100:
        raise HTTPException(422, '含合开发票在内每次最多处理 100 个结算单元')
    return [(module, unit) for (module, _, _), unit in selected.items()]


def _key(item):
    return item.get('adjustment_key') or item['scope']['unit_id']


def preview_value(db,user,data):
    from invoice_workflow import batch_settings, InvoiceSettings
    overrides = {}
    units=[];recipients={};now=business_now()
    selected = _adjustment_units(db,user,data)
    mixed = data.module == 'multi' or any(module != data.module for module,_ in selected)
    shared = {}
    for module,unit in selected:
        if not unit['unit_invoice'].get('issuer_snapshot'):
            from invoice_settlement_units import attach_request_history
            attach_request_history(db,module,[unit])
        invoice=deepcopy(unit['unit_invoice'])
        if not is_issued(invoice.get('invoice_status')):raise HTTPException(422,'仅已开票或部分开票的结算单元可发送作废、红冲需求')
        if invoice.get('pending_adjustment'):raise HTTPException(409,'该发票已有待处理的作废或红冲需求')
        cycle=ensure_cycles(invoice)[-1]
        issued_at=cycle.get('issued_at')
        needs_confirmation=not issued_at or business_datetime(datetime.fromisoformat(issued_at)).strftime('%Y-%m')!=now.strftime('%Y-%m')
        issuer=cycle.get('issuer_snapshot') or invoice.get('issuer_snapshot') or {}
        operator=(cycle.get('issued_by') or {}).get('id')
        # 多主体开票时，单元的开票主体可能与整批的默认主体不同。
        subject=(issuer.get('issuer') or {}).get('subject_key') or (issuer.get('subject') or {}).get('key')
        if subject in ('guangzhou','shenzhen','shanghai') and subject not in overrides:
            row=db.get(InvoiceSettings,'adjustment:'+subject)
            overrides[subject]=row.user_ids if row else []
        configured=overrides.get(subject)
        ids=configured or ([operator] if operator else issuer.get('recipients',[]))
        if not ids:
            key=(issuer.get('subject') or {}).get('key')
            ids=batch_settings(db,key if key in ('guangzhou','shenzhen','shanghai') else None)['user_ids']
        people=db.query(AppUser).filter(AppUser.id.in_([UUID(uid) for uid in ids]),AppUser.is_active.is_(True),AppUser.is_deleted.is_(False)).all() if ids else []
        if configured and not people:raise HTTPException(422,'红冲、作废接收人均已停用，请在财务设置中更新或清空该主体的名单')
        if not people:raise HTTPException(422,'无法确定开票人，请先核对开票接收人设置')
        local=[{'id':str(person.id),'name':person.full_name or person.username} for person in people]
        recipients.update((person['id'],person) for person in local)
        scope=request_scope(unit,module)
        key=f"{module}:{scope['client_id']}:{scope['unit_id']}" if mixed else scope['unit_id']
        proof_key=key
        if invoice.get('multi_request_id'):
            # 只接收一份红冲文件，按同一发票的各结算单元同步留存。
            ids={person['id'] for person in local}
            proof_key,assigned=shared.setdefault(invoice['multi_request_id'],(key,ids))
            if assigned!=ids:raise HTTPException(409,'合开发票的接收人不一致，请先核对')
        units.append({'scope':scope,'adjustment_key':key,'proof_key':proof_key,'cycle':cycle['number'],
            'invoice_status':invoice.get('invoice_status'),'issued_at':issued_at,'confirm_required':needs_confirmation,
            'invoice':invoice,'issuer_snapshot':issuer,'recipients':local,
            'client_name':unit.get('client_short_name') or unit.get('client_name') or unit.get('project_name')})
    return {'module':'multi' if mixed else data.module,'kind':data.kind,'units':units,'recipients':list(recipients.values()),
            'confirm_required':data.kind=='void' and any(unit['confirm_required'] for unit in units)}


@router.post('/preview')
def preview(data:Selection,db=Depends(get_db),user=Depends(write)):
    return preview_value(db,user,data)


def locate(db,uid,user,lock=False):
    from customer_statement_workspace import StatementWorkspace
    query=db.query(StatementWorkspace).filter(cast(StatementWorkspace.payload['_invoice_adjustment_requests'],String).contains(str(uid)))
    owner=(query.with_for_update().populate_existing() if lock else query).first()
    request=(owner.payload or {}).get('_invoice_adjustment_requests',{}).get(str(uid)) if owner else None
    if not request:raise HTTPException(404,'作废红冲需求不存在')
    if str(user.id)!=request['created_by'] and str(user.id) not in request['recipients']:raise HTTPException(403,'无权查看该作废红冲需求')
    return owner,deepcopy(request)


def value(request,user):
    result=deepcopy(request);result.pop('submission',None);sender=request['created_by']==str(user.id)
    own=[unit for unit in request['snapshot']['units'] if any(person['id']==str(user.id) for person in unit['recipients'])]
    completed=request.get('unit_completions',{})
    if not sender:
        result['snapshot']['units']=deepcopy(own)
        allowed={_key(unit) for unit in own}
        result['result_files']={key:proof for key,proof in request.get('result_files',{}).items() if key in allowed}
        result['unit_completions']={key:who for key,who in completed.items() if key in allowed}
    for unit in result['snapshot']['units']:
        unit['processing_result']=completed.get(_key(unit))
        unit['assigned_to_me']=any(person['id']==str(user.id) for person in unit['recipients'])
    return {**result,'is_sender':sender,'is_recipient':str(user.id) in request['recipients'],
            'has_received':str(user.id) in request['receipts'],
            'has_completed':bool(own) and all(_key(unit) in completed for unit in own)}


def notification(request,uid,kind,title):
    label={'translation':'笔译','interpretation':'口译','annotation':'标注','recruitment':'招聘', 'development': '开发/AI','multi':'多类项目'}[request['snapshot']['module']]
    return AppNotification(id=uuid4(),recipient_user_id=UUID(uid),title=label+' · '+title.replace(request['request_number'],'').rstrip(' · '),
        content=request['sender']+' · 请打开核对对应发票的处理需求',notification_type=kind,
        related_project_type='invoice_lifecycle',related_entity_id=UUID(request['id']),is_read=False,
        created_at=business_now().replace(tzinfo=None))


@router.post('/requests')
def send(data:Send,db=Depends(get_db),user=Depends(write)):
    from customer_statement_workspace import StatementWorkspace
    from invoice_workflow import commit_notices
    from models import Client
    db.query(Client.id).filter(Client.id.in_({ref.client_id for ref in data.refs})).order_by(Client.id).with_for_update().all()
    previous=db.query(StatementWorkspace).filter(cast(StatementWorkspace.payload['_invoice_adjustment_requests'],String).contains(str(data.idempotency_key))).first()
    if previous:
        request=next((item for item in previous.payload.get('_invoice_adjustment_requests',{}).values() if item['idempotency_key']==str(data.idempotency_key)),None)
        if request:
            if request['created_by']!=str(user.id) or request['submission']!=data.model_dump(mode='json'):raise HTTPException(409,'需求重试内容不一致')
            return value(request,user)
    snapshot=preview_value(db,user,data)
    if snapshot['confirm_required'] and not data.cross_month_confirmed:raise HTTPException(409,'发票并非当月开具，或历史开票日期未记录，请确认后再发送作废需求')
    uid=str(uuid4());number=consume(db,user,data.request_number,uid,prefix='IV' if data.kind=='void' else 'RI')
    request={'id':uid,'request_number':number,'idempotency_key':str(data.idempotency_key),
        'created_by':str(user.id),'sender':user.full_name or user.username,'created_at':business_now().isoformat(),
        'recipients':[person['id'] for person in snapshot['recipients']],'snapshot':snapshot,'note':data.note,
        'kind':data.kind,'revision':1,'receipts':{},'completed':None,'submission':data.model_dump(mode='json')}
    for index,selected in enumerate(snapshot['units']):
        unit=current_request_unit(db,None,selected['scope']);invoice=deepcopy(unit['unit_invoice'])
        invoice['pending_adjustment']=uid
        add_event(invoice,'void_requested' if data.kind=='void' else 'red_requested',user,business_now(),request_number=number,request_id=uid)
        store_lifecycle(db,user,selected['scope']['module'],unit,invoice,request=request if index==0 else None)
    notices=[notification(request,uid,'invoice_adjustment_request',('发票作废需求' if data.kind=='void' else '发票红冲需求')+' · '+number) for uid in request['recipients']]
    db.add_all(notices);commit_notices(db,notices)
    return value(request,user)


@router.get('/requests/{uid}')
def read(uid:UUID,db=Depends(get_db),user=Depends(get_current_user)):
    _,request=locate(db,uid,user)
    return value(request,user)


@router.post('/requests/{uid}')
def act(uid:UUID,data:Action,db=Depends(get_db),user=Depends(get_current_user)):
    from customer_statement_workspace import StatementWorkspaceHistory
    from invoice_workflow import commit_notices
    from statement_special_documents import validate_invoice_proofs
    from models import Client
    anchor,initial=locate(db,uid,user)
    if str(user.id) not in initial['recipients']:raise HTTPException(403,'仅该需求指定的接收人可处理')
    clients={UUID(unit['scope']['client_id']) for unit in initial['snapshot']['units']}
    db.query(Client.id).filter(Client.id.in_(clients)).order_by(Client.id).with_for_update().all()
    # 已定位到需求所在客户，按主键加锁重读，避免在持锁期间再次扫描全部工作区。
    from customer_statement_workspace import StatementWorkspace
    owner=db.query(StatementWorkspace).filter_by(client_id=anchor.client_id).with_for_update().populate_existing().first()
    request=deepcopy((owner.payload or {}).get('_invoice_adjustment_requests',{}).get(str(uid))) if owner else None
    if not request:raise HTTPException(409,'作废红冲需求已变更，请重新加载')
    if str(user.id) not in request['recipients']:raise HTTPException(403,'仅该需求指定的接收人可处理')
    assigned=[unit for unit in request['snapshot']['units'] if any(person['id']==str(user.id) for person in unit['recipients'])]
    if not assigned:raise HTTPException(403,'没有分配给当前开票人的结算单元')
    if set(data.proofs)-{unit.get('proof_key') or _key(unit) for unit in assigned}:raise HTTPException(403,'不能处理分配给其他开票人的发票')
    if request['completed'] or (data.action=='complete' and all(_key(unit) in request.get('unit_completions',{}) for unit in assigned)):
        return value(request,user)
    if data.action=='receive' and str(user.id) in request['receipts']:return value(request,user)
    if request['revision']!=data.revision:raise HTTPException(409,'需求已更新，请重新加载')
    moment=business_now();who={'id':str(user.id),'name':user.full_name or user.username,'at':moment.isoformat()}
    if data.action=='receive':
        request['receipts'][str(user.id)]=who
        for selected in assigned:
            unit=current_request_unit(db,None,selected['scope']);invoice=deepcopy(unit['unit_invoice'])
            add_event(invoice,'adjustment_received',user,moment,request_number=request['request_number'],request_id=str(uid))
            store_lifecycle(db,user,selected['scope']['module'],unit,invoice)
    elif str(user.id) not in request['receipts']:raise HTTPException(409,'请先发送需求收到回执')
    else:
        result_files=deepcopy(request.get('result_files',{}))
        completions=request.setdefault('unit_completions',{})
        remaining=[selected for selected in assigned if _key(selected) not in completions]
        if request['kind']=='red':
            from editor_screenshot_service import references
            required={unit.get('proof_key') or _key(unit) for unit in remaining}
            if any(not references(data.proofs.get(key,'')) for key in required):
                raise HTTPException(422,'请为每张待红冲发票上传红冲文件')
            validate_invoice_proofs(db,'\n'.join(data.proofs[key] for key in sorted(required)))
        for selected in remaining:
            unit=current_request_unit(db,None,selected['scope']);invoice=deepcopy(unit['unit_invoice'])
            if invoice.get('pending_adjustment')!=str(uid) or ensure_cycles(invoice)[-1]['number']!=selected['cycle']:raise HTTPException(409,'发票轮次已变化，请重新核对')
            proof=data.proofs.get(selected.get('proof_key') or _key(selected),'')
            invoice=finish_adjustment(invoice,request['kind'],proof,user,moment,request['request_number'])
            result_files[_key(selected)]=invoice.get('proofs','')
            store_lifecycle(db,user,selected['scope']['module'],unit,invoice)
            completions[_key(selected)]=who
        request['completed']=who if all(_key(unit) in completions for unit in request['snapshot']['units']) else None
        request['result_files']=result_files
    request['revision']+=1
    # Refresh the anchor after updating invoice units so neither update overwrites the other.
    db.refresh(owner);before=deepcopy(owner.payload);after=deepcopy(before)
    after.setdefault('_invoice_adjustment_requests',{})[str(uid)]=request
    owner.payload=after;owner.revision+=1;owner.updated_by=user.id;owner.updated_at=moment
    db.add(StatementWorkspaceHistory(client_id=owner.client_id,revision=owner.revision,actor_id=user.id,
        actor_name=who['name'],action='invoice_adjustment_'+data.action,changes={'request_number':request['request_number']},before=before,after=after))
    notice=notification(request,request['created_by'],'invoice_adjustment_receipt' if data.action=='receive' else 'invoice_adjustment_completed',
        ('作废红冲需求已收到' if data.action=='receive' else '作废红冲处理已完成')+' · '+request['request_number'])
    db.add(notice)
    try:
        commit_notices(db,[notice])
    except Exception:
        # 通知推送在提交后执行，先读回处理结果，防止把已保存的红冲误报为失败。
        db.rollback()
        _,saved=locate(db,uid,user)
        if data.action=='complete':
            persisted=all(_key(item) in saved.get('unit_completions',{}) for item in assigned)
        else:
            persisted=str(user.id) in saved.get('receipts',{})
        if not persisted:raise
        logging.getLogger(__name__).exception('作废红冲需求 %s 已保存，通知推送异常',uid)
        return value(saved,user)
    return value(request,user)
