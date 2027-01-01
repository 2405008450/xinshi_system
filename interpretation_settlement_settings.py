"""口译客户/子客户单据与账期设置，使用口译财务 JSON 及原审计表。"""
from copy import deepcopy
from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy.orm import object_session
from sqlalchemy import event
from sqlalchemy.orm import Session
from models import Client,SubClient
from database import get_db
from routers.auth import get_current_user
from annotation_progress_time import business_now
from sub_client_finance import PreferenceWrite,PeriodPartyWrite
from customer_finance_settings import (CHOICES, FIELDS, read_shared, write_shared, update_preferences, with_sources)
from customer_settlement_choices import project_choices, selected_fields, selection_defaults

KEY='_oral_settlement_settings'
router=APIRouter(prefix='/settlement-settings',tags=['口译结算设置'])


@event.listens_for(Session,'after_commit')
@event.listens_for(Session,'after_rollback')
def clear_settings_cache(session):
    session.info.pop('oral_settlement_settings_cache',None)
    session.info.pop('financial_group_defaults',None)


class PreferenceNotes(BaseModel):
    model_config=ConfigDict(extra='forbid')
    payment_method:str=Field(default='',max_length=2000)
    statement_subject_key:str=Field(default='',max_length=2000)
    invoice_subject_key:str=Field(default='',max_length=2000)
    tax_mode:str=Field(default='',max_length=2000)


class SettingsWrite(PreferenceWrite):
    invoice_subject_key:Literal['guangzhou','shenzhen','shanghai']|None=None
    payment_method:Literal['individual','monthly','sub_client','special']|None=None
    collection_terms:str=Field(default='',max_length=300)
    preference_notes:PreferenceNotes|None=None
    versions:dict[str,int]|None=None


def _finance():
    import interpretation_customer_finance as finance
    return finance


def authorize(db,user,write=False):
    finance=_finance()
    if not any(finance.user_has_permission(db,user.id,scope+(':write' if write else ':read')) or
               (not write and finance.user_has_permission(db,user.id,scope+':write')) for scope in ('clients','projects')):
        raise HTTPException(403,'无权操作客户结算设置')


def location(db,kind,target):
    entity=db.get(SubClient if kind=='sub-client' else Client,target)
    if not entity:raise HTTPException(404,'客户或子客户不存在')
    return entity,entity.parent_client_id if kind=='sub-client' else entity.id


def state(db,client_id,module='interpretation'):
    cache=db.info.setdefault('oral_settlement_settings_cache',{})
    cache_key=(module,client_id)
    if cache_key in cache:return deepcopy(cache[cache_key])
    row=_finance().record(db,'client',client_id)
    value=deepcopy((row.payload if row else {}).get(KEY if module=='interpretation' else '_'+module+'_settlement_settings') or {'customer':{},'sub_clients':{},'parties':{}})
    cache[cache_key]=value
    return deepcopy(value)


def preferences(values,kind,target):
    return values.get('customer',{}) if kind=='client' else values.get('sub_clients',{}).get(str(target),{})


def party_value(values,sub_id,month,period):
    return values.get('parties',{}).get(f'{sub_id}:{month}:{period or 0}','sub_client')


def project_month(project,payload,module):
    if module=='interpretation':
        from interpretation_statements import billing_month
        return billing_month(project,payload)
    from business_finance import month
    return month(project,payload)


def preload_settings(db, module, client_ids, *, extra=None):
    """按客户批量取本模块及共用设置，只读取需要的 JSON 字段。"""
    model = _finance().InterpretationCustomerFinance
    cache = db.info.setdefault('oral_settlement_settings_cache', {})
    keys = {module: KEY if module=='interpretation' else '_'+module+'_settlement_settings',
            'all': '_all_settlement_settings'}
    ids = {uid for uid in client_ids if uid}
    if not ids:
        return {}
    columns = [model.payload[key] for key in keys.values()]
    if extra:
        columns.append(model.payload[extra])
    data = {uid:fields for uid,*fields in db.query(model.client_id,*columns).filter(model.client_id.in_(ids))}
    for uid in ids:
        for i, scope in enumerate(keys):
            value = data[uid][i] if uid in data else None
            cache.setdefault((scope,uid),value or {'customer':{},'sub_clients':{},'parties':{}})
    return {uid:fields[-1] or {} for uid,fields in data.items()} if extra else {}


def preload_groups(db, module, client_ids):
    """列表可能只含部分项目，按涉及的客户取齐同月同期的母客户项目。"""
    import business_finance as business
    from interpretation_models import InterpretationProject
    cache = db.info.setdefault('financial_group_defaults', {})
    missing = {uid for uid in client_ids if uid and (module,uid) not in cache}
    if not missing:
        return
    model = InterpretationProject if module=='interpretation' else business.source.MODELS[module]
    query = db.query(model).filter(model.client_id.in_(missing),model.sub_client_id.is_(None))
    if module != 'interpretation':
        from sqlalchemy.orm import load_only
        columns = [model.id, model.client_id, model.order_no, model.created_at]
        if hasattr(model, 'idempotency_key'):
            columns.append(model.idempotency_key)
        query = query.options(load_only(*columns))
    projects = query.all()
    stored = (_finance().finance_records(db,projects,True)[0] if module=='interpretation'
              else business.raw_records(db,module,projects))
    groups = {uid:{} for uid in missing}
    for project in projects:
        record = stored.get(project.id)
        value = (record.payload if module=='interpretation' else record) if record else {}
        setting = value.get('settlement') or {}
        if value.get('_settlement_mode_explicit') and setting.get('payment_method')!='monthly':
            continue
        if setting.get('payment_method') in ('special','sub_client') or setting.get('payment_status')=='full':
            continue
        slot = (project_month(project,value,module),setting.get('period_number'))
        counts = groups[project.client_id]
        counts[slot] = counts.get(slot,0)+1
    cache.update({(module,uid):counts for uid,counts in groups.items()})


def grouped_default(db,project,payload,module):
    """无明确模式时，同客户同月同期的未结清项目按多单合并；明确设置优先。"""
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    preload_groups(db,module,[client_id])
    period=(payload.get('settlement') or {}).get('period_number')
    slot=(project_month(project,payload,module),period)
    count=db.info['financial_group_defaults'].get((module,client_id),{}).get(slot,0)
    return 'monthly' if count>1 else 'individual'


def effective(db,project,payload,module='interpretation'):
    """仅覆盖已配置的默认项；特殊结算保留独立的项目单据设置。"""
    result=deepcopy(payload);setting=result.get('settlement') or {}
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    if not client_id:
        if module=='recruitment' and getattr(project,'project_subtype',None)=='全职外派':
            setting['payment_method']='individual'
        return result
    values=state(db,client_id,module)
    from interpretation_statements import billing_month
    parent=preferences(values,'client',client_id)
    child=preferences(values,'sub-client',project.sub_client_id) if project.sub_client_id else {}
    party=party_value(values,project.sub_client_id,project_month(project,result,module),setting.get('period_number')) if project.sub_client_id else 'client'
    selected=selection_defaults(values,project.sub_client_id if party=='sub_client' else None)
    # 客户统一设置仅补充空项，项目主动选择和子客户独立结算仍按原范围生效。
    explicit=selected_fields(setting,payload.get('_settlement_mode_explicit'),
                             payload.get('_project_settlement_choices'),{})
    for key in parent.get('_shared_fields', ()):
        if party!='sub_client' and key in explicit:
            selected.pop(key,None)
    for key in explicit:
        if key in (child if party=='sub_client' else parent).get('_project_defaults', ()):
            selected.pop(key,None)
    if module=='recruitment' and getattr(project,'project_subtype',None)=='全职外派':
        setting['payment_method']='individual'
    elif not payload.get('_settlement_mode_explicit') and selected.get('payment_method'):
        setting['payment_method']=selected['payment_method']
    elif not payload.get('_settlement_mode_explicit') and project.sub_client_id:
        setting['payment_method']='sub_client'
    elif not payload.get('_settlement_mode_explicit') and setting.get('payment_method') in (None,'individual'):
        setting['payment_method']=grouped_default(db,project,payload,module)
    if setting.get('payment_method')=='sub_client' and not project.sub_client_id:setting['payment_method']='individual'
    if setting.get('payment_method')!='special':
        for key in ('quotation_required','statement_required','statement_subject_key'):
            if selected.get(key) is not None:setting[key]=deepcopy(selected[key])
        if selected.get('document_notes') is not None:
            setting['document_notes']={**(setting.get('document_notes') or {}),**selected['document_notes']}
        if selected.get('invoice_required') is not None:setting['invoice_requirement_override']=selected['invoice_required']
        if selected.get('tax_mode'):setting['tax_basis']=selected['tax_mode']
    override=setting.get('invoice_requirement_override')
    if isinstance(override,bool):setting['invoice_required']=override
    elif setting.get('tax_basis') in ('incl_tax','excl_tax'):setting['invoice_required']=setting['tax_basis']=='incl_tax'
    result['settlement']=setting
    if setting.get('payment_method')=='special':setting['statement_required']=True
    return result


def store(db,user,client_id,values,action,module='interpretation'):
    store_modules(db,user,client_id,{module:values})


def store_modules(db,user,client_id,modules):
    """同一次客户设置变更只生成一个财务历史版本。"""
    finance=_finance();row=finance.record(db,'client',client_id)
    before=deepcopy(row.payload if row else {})
    after={**before}
    for module,values in modules.items():
        after[KEY if module=='interpretation' else '_'+module+'_settlement_settings']=deepcopy(values)
    if row:row.payload=after;row.revision+=1
    else:row=finance.InterpretationCustomerFinance(client_id=client_id,revision=1,payload=after);db.add(row);db.flush()
    db.add(finance.InterpretationCustomerFinanceHistory(finance_id=row.id,revision=row.revision,
        actor_id=user.id,actor_name=user.full_name or user.username,before=before,after=after))
    db.flush()
    for module,values in modules.items():
        db.info.setdefault('oral_settlement_settings_cache',{})[(module,client_id)]=deepcopy(values)


def propagate(db,user,client_id,skip=None,module='interpretation',reset_mode=False,sub_client_id=None,previous_values=None):
    finance=_finance()
    from interpretation_models import InterpretationProject
    from models import SubClient
    from sqlalchemy import func
    import business_finance as business
    Model=InterpretationProject if module=='interpretation' else business.source.MODELS[module]
    projects=db.query(Model).outerjoin(SubClient,Model.sub_client_id==SubClient.id).filter(func.coalesce(Model.client_id,SubClient.parent_client_id)==client_id).order_by(Model.id).all()
    records=finance.finance_records(db,projects,True)[0] if module=='interpretation' else {p.id:business.latest(db,module,p.id) for p in projects}
    for project in projects:
        if project.id==skip:continue
        row=records.get(project.id)
        if row:
            before=deepcopy(row.payload if module=='interpretation' else row.after['_ledger'])
        elif module=='interpretation':
            before=finance.FinanceWrite(revision=0).model_dump(mode='json',exclude={'revision','update_library','library_revision','sync_confirmed'})
        else:
            from business_reference_prices import defaults
            before=defaults(db,module,project,business.initial(module,project))
        candidate=deepcopy(before)
        if reset_mode and (project.sub_client_id==sub_client_id if sub_client_id else not project.sub_client_id):candidate.pop('_settlement_mode_explicit',None)
        after=effective(db,project,candidate,module)
        if before==after:continue
        if previous_values is not None:
            sub_id=project.sub_client_id
            if sub_id and party_value(previous_values,sub_id,project_month(project,before,module),
                                      (before.get('settlement') or {}).get('period_number'))=='client':
                sub_id=None
            defaults=selection_defaults(previous_values,sub_id)
            original=selected_fields(before.get('settlement'),before.get('_settlement_mode_explicit'),
                                     before.get('_project_settlement_choices'),defaults)
            after['_project_settlement_choices']={key:original.get(key) for key in FIELDS}
        if module!='interpretation':
            business.append(db,module,project,after,user)
            continue
        if row is None:
            from customer_finance_sync import store_oral
            store_oral(db,user,'project',project.id,after)
            continue
        row.payload=after;row.revision+=1
        db.add(finance.InterpretationCustomerFinanceHistory(finance_id=row.id,revision=row.revision,
            actor_id=user.id,actor_name=user.full_name or user.username,before=before,after=after))
        from finance_document_sync import synchronize
        synchronize(db,user,module,project.id)
    db.flush()


def sync_project(db,user,project,before,after,module='interpretation'):
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    if not client_id:return
    previous=_finance().settlement(effective(db,project,before,module)).model_dump(mode='json')
    setting=after.get('settlement') or {}
    if module!='interpretation' and 'invoice_requirement_override' not in setting and setting.get('invoice_required')!=previous.get('invoice_required'):
        setting['invoice_requirement_override']=setting.get('invoice_required')
    if setting.get('payment_method')!=previous.get('payment_method'):
        after['_settlement_mode_explicit']=True
    elif before.get('_settlement_mode_explicit'):
        after['_settlement_mode_explicit']=True
    selected={target:setting[source] for source,target in CHOICES.items()
              if source in setting and setting[source]!=previous.get(source)}
    if selected.get('tax_mode')=='legacy':selected['tax_mode']=None
    if selected or before.get('_project_settlement_choices'):
        after['_project_settlement_choices']={**before.get('_project_settlement_choices',{}),**selected}
    if setting.get('payment_method')=='special' or getattr(project,'parent_project_id',None):return
    # 单据同步沿用原有范围。单个项目的税口径和结算模式不批量改变其他项目的金额、账期。
    changes={key:value for key,value in selected.items() if key not in ('payment_method','tax_mode')}
    if 'document_notes' in setting and setting['document_notes']!=previous.get('document_notes'):
        changes['document_notes']=setting['document_notes']
    if not changes:return
    values=state(db,client_id,module)
    previous_values=deepcopy(values)
    party=party_value(values,project.sub_client_id,project_month(project,after,module),setting.get('period_number')) if project.sub_client_id else 'client'
    current=values.setdefault('sub_clients',{}).setdefault(str(project.sub_client_id),{}) if party=='sub_client' else values.setdefault('customer',{})
    # 人工指定的统一设置继续用于未单独指定的项目。不同的项目选择仅记录在该项目。
    for key in current.get('_shared_fields',()):
        changes.pop(key,None)
    if not changes:return
    if FIELDS.intersection(changes):
        votes=project_choices(db,client_id,module,project.sub_client_id if party=='sub_client' else None,pending=(project,after))
        for key in FIELDS.intersection(changes):
            changes[key]=votes.get(key,{}).get('value')
            current.get('_manual',{}).pop(key,None)
        current['_project_defaults']=sorted(set(current.get('_project_defaults',())) | (FIELDS & changes.keys()))
    current.update(changes);current['revision']=current.get('revision',0)+1
    store(db,user,client_id,values,'项目单据设置同步客户',module)
    propagate(db,user,client_id,skip=project.id,module=module,previous_values=previous_values)


@router.get('/{kind}/{target}')
def read(kind:Literal['client','sub-client'],target:UUID,db=Depends(get_db),user=Depends(get_current_user),module:Literal['interpretation','annotation','recruitment','development','all']='interpretation',terms_only:bool=False):
    authorize(db,user);entity,client_id=location(db,kind,target)
    if module=='all':
        if kind!='client':raise HTTPException(422,'客户财务设置仅适用于母客户')
        return read_shared(db,client_id)
    value=preferences(state(db,client_id,module),kind,target)
    if terms_only:
        return dict(client_id=str(client_id),revision=value.get('revision',0),collection_terms=value.get('collection_terms',''))
    votes=project_choices(db,client_id,module,target if kind=='sub-client' else None)
    return dict(client_id=str(client_id),sub_client_name=entity.client_short_name or entity.client_name,sub_client_code=entity.sub_client_code if kind=='sub-client' else entity.client_code,
        revision=value.get('revision',0),collection_terms=value.get('collection_terms',''),**with_sources(value,votes))


@router.put('/{kind}/{target}')
def write(kind:Literal['client','sub-client'],target:UUID,data:SettingsWrite,db=Depends(get_db),user=Depends(get_current_user),module:Literal['interpretation','annotation','recruitment','development','all']='interpretation'):
    authorize(db,user,True);_,client_id=location(db,kind,target)
    db.query(Client).filter_by(id=client_id).with_for_update().populate_existing().one()
    if module=='all':
        if kind!='client':raise HTTPException(422,'客户财务设置仅适用于母客户')
        return write_shared(db,user,client_id,data)
    if 'invoice_subject_key' in data.model_fields_set:
        raise HTTPException(422,'请在客户财务设置中修改发票主体')
    values=state(db,client_id,module);old=preferences(values,kind,target)
    if old.get('revision',0)!=data.revision:raise HTTPException(409,'结算设置已修改，请刷新后重试')
    changes=data.model_dump(mode='json',exclude_unset=True,exclude={'revision','versions'})
    previous_values=deepcopy(values)
    current=update_preferences(old,changes,user)
    for key in ('_project_defaults','_shared_fields'):
        if key in current:current[key]=sorted(set(current[key])-changes.keys())
    if kind=='client':values['customer']=current
    else:values.setdefault('sub_clients',{})[str(target)]=current
    store(db,user,client_id,values,'修改客户结算设置',module)
    if changes.keys() - {'collection_terms','preference_notes'}:
        propagate(db,user,client_id,module=module,reset_mode='payment_method' in changes,
                  sub_client_id=target if kind=='sub-client' else None,previous_values=previous_values)
    if changes.get('statement_subject_key'):
        from finance_subject_sync import synchronize
        synchronize(db,user,client_id,changes['statement_subject_key'],target if kind=='sub-client' else None)
    db.commit();return read(kind,target,db,user,module)


@router.get('/client/{client_id}/sub-client/{sub_client_id}/rates')
def sub_client_project_rates(client_id:UUID,sub_client_id:UUID,module:Literal['interpretation','annotation','recruitment','development'],
                             db=Depends(get_db),user=Depends(get_current_user)):
    from sub_client_project_rates import read_project_rates
    authorize(db,user)
    _,parent_id=location(db,'sub-client',sub_client_id)
    if parent_id!=client_id:
        raise HTTPException(404,'该客户下未找到此子客户')
    return read_project_rates(db,client_id,sub_client_id,module)


@router.get('/sub-client/{target}/party')
def read_party(target:UUID,month:str=Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),period:int|None=None,db=Depends(get_db),user=Depends(get_current_user),module:Literal['interpretation','annotation','recruitment','development']='interpretation'):
    authorize(db,user);_,client_id=location(db,'sub-client',target)
    return dict(party=party_value(state(db,client_id,module),target,month,period),client_id=str(client_id))


@router.put('/sub-client/{target}/party')
def write_party(target:UUID,data:PeriodPartyWrite,db=Depends(get_db),user=Depends(get_current_user),module:Literal['interpretation','annotation','recruitment','development']='interpretation'):
    authorize(db,user,True);_,client_id=location(db,'sub-client',target)
    db.query(Client).filter_by(id=client_id).with_for_update().one()
    values=state(db,client_id,module)
    if party_value(values,target,data.month,data.period)!=data.expected_party:raise HTTPException(409,'账期结算对象已修改，请刷新后重试')
    values.setdefault('parties',{})[f'{target}:{data.month}:{data.period or 0}']=data.party
    store(db,user,client_id,values,'切换账期结算对象',module);propagate(db,user,client_id,module=module);db.commit()
    return dict(party=data.party,client_id=str(client_id))


def period_projects(db,project):
    finance=_finance()
    from interpretation_models import InterpretationProject
    from interpretation_statements import billing_month
    current=finance.record(db,'project',project.id)
    setting=finance.settlement(current.payload if current else {})
    month=billing_month(project,current.payload if current else {})
    rows=db.query(InterpretationProject).filter(InterpretationProject.client_id==project.client_id)
    if project.sub_client_id:rows=rows.filter(InterpretationProject.sub_client_id==project.sub_client_id)
    projects=rows.order_by(InterpretationProject.order_no).all()
    records=finance.finance_records(db,projects,True)[0]
    matches=[item for item in projects if billing_month(item,records[item.id].payload if item.id in records else {})==month and finance.settlement(records[item.id].payload if item.id in records else {}).period_number==setting.period_number]
    return dict(month=month,period=setting.period_number,items=[dict(id=str(p.id),orderNo=p.order_no,projectName=p.project_name) for p in matches])


@router.get('/project/{target}/period-projects')
def get_period_projects(target:UUID,db=Depends(get_db),user=Depends(get_current_user)):
    authorize(db,user);return period_projects(db,_finance().owner(db,'project',target))


@router.get('/project/{target}/billing-period')
def billing_period(target:UUID,month:str=Query(pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),db=Depends(get_db),user=Depends(get_current_user)):
    authorize(db,user);finance=_finance();project=finance.owner(db,'project',target)
    current=finance.record(db,'project',target)
    from project_billing_periods import payload_view,legacy_payload
    periods_value=payload_view(project.order_no,legacy_payload(db,'interpretation',project,current.payload if current else {},current.id if current else None))
    from interpretation_models import InterpretationProject
    query=db.query(InterpretationProject)
    projects=(query.filter_by(client_id=project.client_id) if project.client_id else query.filter_by(id=target)).all()
    records=finance.finance_records(db,projects,True)[0]
    from interpretation_statements import billing_month
    periods=sorted({finance.settlement(r.payload).period_number for r in records.values() if finance.settlement(r.payload).period_number and billing_month(next(p for p in projects if p.id==r.project_id),r.payload)==month})
    row=finance.record(db,'project',target);setting=finance.settlement(row.payload if row else {})
    return dict(billing_periods=periods_value,revision=row.revision if row else 0,board_id=f'{month}:{setting.period_number}' if setting.period_number and billing_month(project,row.payload if row else {})==month else None,
        boards=[dict(id=f'{month}:{n}',number=n,name=f'第{n}期') for n in periods],can_create=True,can_create_custom=True)


class BillingWrite(BaseModel):
    month:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    revision:int=Field(ge=0)
    board_id:str|None=None
    create_period:bool=False
    period_number:int|None=Field(default=None,ge=1,le=999)
    version:str|None=None


@router.put('/project/{target}/billing-period')
def save_billing_period(target:UUID,data:BillingWrite,db=Depends(get_db),user=Depends(get_current_user)):
    authorize(db,user,True);finance=_finance();project=finance.owner(db,'project',target)
    options=billing_period(target,data.month,db,user)
    if options['revision']!=data.revision:raise HTTPException(409,'项目账期已修改，请重新打开')
    periods=[item['number'] for item in options['boards']]
    number=data.period_number
    if data.board_id:
        board=next((item for item in options['boards'] if item['id']==data.board_id),None)
        if not board:raise HTTPException(422,'所选账期不存在，请重新选择')
        number=board['number']
    elif data.create_period:number=max(periods,default=0)+1
    elif number in periods:raise HTTPException(409,'该期次已存在，请直接选择')
    if number and number>999:raise HTTPException(422,'账期编号不能超过999')
    row=finance.record(db,'project',target)
    payload=deepcopy(row.payload if row else {})
    setting=payload.get('settlement') or {}
    setting.update(billing_month=data.month,period_number=number)
    payload['settlement']=setting
    db.info['explicit_billing_period']=True
    result=finance.save(db,user,'project',target,finance.FinanceWrite.model_validate({**payload,'revision':data.revision}))
    return result
