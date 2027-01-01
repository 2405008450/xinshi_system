"""按客户、账单月份范围及单价条件预览并确认各级订单单价同步。"""
import hashlib,json
from decimal import Decimal
from typing import Annotated,Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import func
from database import get_db
from models import SubClient,TranslationProject,TranslationSubOrder,TranslationSubOrderChargeItem
from routers.auth import require_permission,get_current_user
from annotation_progress_time import business_now
import translation_customer_finance as finance
import customer_translation_rates as rates
import translation_quantity_basis as basis
import translation_finance_audit as audit
from translation_rate_matching import matches,unit
from translation_service_content import project_subtypes
from translation_document_requirements import load_order_pricing_modes
from pricing_scope_metadata import write as write_scope


class SyncScope(BaseModel):
    order_id:UUID
    version:str
    billing_month:str|None=Field(default=None,pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    scope:Literal['same_month','same_sub_client_month','project_children']='same_month'
    period:Literal['same_month','previous_month','current_year','past_years']='same_month'
    months:list[Annotated[str,Field(pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$')]]=Field(default_factory=list)
    edited_price_ids:list[UUID]|None=Field(default=None,min_length=1,max_length=100)
    token:str|None=None
    prices:list[rates.RateInput]|None=Field(default=None,min_length=1,max_length=100)


class FeeSyncScope(SyncScope):
    mode:Literal['prices','items']
    keys:list[Annotated[str,Field(pattern=r'^(sorting|layout|courier|custom[0-9]+)$')]]=Field(min_length=1)
    target_ids:list[UUID]|None=Field(default=None,min_length=1)
    prices:None=None
    edited_price_ids:None=None


def merge_selected_fees(source, destination, payload):
    from additional_service_fees import ServiceFees
    result=ServiceFees.model_validate(destination).model_dump(mode='json')
    original=ServiceFees.model_validate(source).model_dump(mode='json')
    changes=[]
    seen=set()
    for key in dict.fromkeys(payload.keys):
        custom=key.startswith('custom')
        if custom:
            index=int(key[6:])
            item=original['custom'][index] if index<len(original['custom']) else None
        else:
            item=original[key]
        if not item or item['amount'] is None:
            raise HTTPException(422,'所选费用缺少单价，请先保存来源订单')
        label=item['name'] if custom else {'sorting':'整理','layout':'排版','courier':'快递'}[key]
        if custom:
            if label in seen:
                raise HTTPException(422,'请分别同步同名的自定义费用')
            seen.add(label)
            matches_by_name=[i for i,row in enumerate(result['custom']) if row['name']==label]
            if len(matches_by_name)>1:
                return None,'存在多条同名费用，无法确定同步目标'
            old=result['custom'][matches_by_name[0]] if matches_by_name else None
        else:
            old=result[key]
        if old and old['amount'] is not None and (old['unit'],old['currency'])!=(item['unit'],item['currency']):
            return None,label+'的单位或币种不一致'
        if payload.mode=='items':
            updated=item
        else:
            updated=dict(old or {},unit=item['unit'],currency=item['currency'])
            if not old and (custom or key=='courier'):
                updated.update(quantity_override=0,quantity_mode='manual')
            if custom:
                updated['name']=label
            for field in ('amount','tax_prices','tax_basis'):
                updated[field]=item[field]
        if custom:
            if old:result['custom'][matches_by_name[0]]=updated
            else:result['custom'].append(updated)
        else:
            result[key]=updated
        changes.append({'label':label,'before':old,'after':updated})
    return ServiceFees.model_validate(result).model_dump(mode='json'),changes


def target_months(payload):
    if payload.edited_price_ids and payload.scope=='same_sub_client_month':
        raise HTTPException(422,'调价后仅可选择同客户或本项目子订单')
    if payload.scope=='project_children':
        if payload.period!='same_month' or payload.months:
            raise HTTPException(422,'各级子订单同步不支持指定月份')
        return []
    if not payload.billing_month or payload.billing_month.startswith('0000'):
        raise HTTPException(422,'请确认来源订单的账单月份')
    year,month=map(int,payload.billing_month.split('-'))
    if payload.period in ('previous_month','same_month'):
        if payload.months:
            raise HTTPException(422,'同月和上月同步不能另选月份')
        if payload.period=='same_month':
            return [payload.billing_month]
        if year==1 and month==1:
            raise HTTPException(422,'无法确定上个月')
        return [f'{year:04d}-{month-1:02d}' if month>1 else f'{year-1:04d}-12']
    if not payload.months:
        raise HTTPException(422,'请至少选择一个要同步的月份')
    current_year=business_now().year
    for selected in payload.months:
        selected_year=int(selected[:4])
        if not (selected_year==current_year if payload.period=='current_year' else 0<selected_year<current_year):
            raise HTTPException(422,'所选月份不在指定的年份范围内')
    return sorted(set(payload.months))


def scoped_price(row,root,owner):
    """单价未标注子类型时，仅可从唯一的订单子类型推断。"""
    allowed=project_subtypes(getattr(owner,'service_content',None) or root.service_content)
    subtype=row.get('project_subtype')
    if subtype and allowed and subtype not in allowed:
        return None
    if not subtype and len(allowed)!=1:
        return None
    return dict(row,project_subtype=subtype or allowed[0])


def sync_count(db,order_id):
    if not audit.ready(db):return 0
    snapshots=db.query(audit.TranslationFinanceEventItem.after_snapshot).filter_by(order_id=order_id).all()
    return sum(1 for (snapshot,) in snapshots if snapshot.get('sync_operation',{}).get('type') in {
        'same_month_prices','same_sub_client_month_prices','project_child_prices'})


def plan(db,project_id,payload,lock=False):
    fee_sync=isinstance(payload,FeeSyncScope)
    months=target_months(payload)
    allowed_months=set(months)
    project_children=payload.scope=='project_children'
    same_sub_client=payload.scope=='same_sub_client_month'
    source=finance.crud.get_translation_project(db,project_id)
    if not source:raise HTTPException(404,'笔译项目不存在')
    client_id=finance.statement_client_id(source)
    if not project_children and (not client_id or not payload.billing_month):
        raise HTTPException(422,'同步前请先保存关联客户并确认账单月份')
    if same_sub_client and not source.sub_client_id:
        raise HTTPException(422,'请先保存关联的子客户')
    roots=db.query(TranslationProject).filter(TranslationProject.annotation_migrated_at.is_(None)).order_by(TranslationProject.id)
    if project_children:
        roots=roots.filter(TranslationProject.id==project_id)
    else:
        roots=roots.outerjoin(SubClient, SubClient.id==TranslationProject.sub_client_id).filter(
            func.coalesce(TranslationProject.client_id, SubClient.parent_client_id)==client_id)
        if same_sub_client:
            roots=roots.filter(TranslationProject.sub_client_id==source.sub_client_id)
    if lock:roots=roots.with_for_update(of=TranslationProject).populate_existing()
    roots=roots.all()
    if lock:db.query(TranslationSubOrder).filter(TranslationSubOrder.parent_project_id.in_([root.id for root in roots])).order_by(TranslationSubOrder.id).with_for_update().populate_existing().all()
    rates.invalidate_metadata(db);basis.invalidate(db)
    projects=[finance.crud.get_translation_project(db,root.id,refresh=lock) for root in roots]
    load_order_pricing_modes(db,projects)
    source=next((root for root in projects if root.id==project_id),None)
    if source is None:raise HTTPException(409,'来源订单的客户已变化，请重新预览')
    if finance.version(source)!=payload.version:raise HTTPException(409,'来源订单已变化，请重新打开后预览')
    source_owners,_,source_parents=finance.hierarchy(source)
    source_owner=next((owner for owner in source_owners if owner.id==payload.order_id),None)
    if source_owner is None:raise HTTPException(422,'来源订单不属于当前项目')
    if (finance.order_pricing_modes(db,source).get(str(source_owner.id))=='fixed'
                             or finance.inherits_fixed_pricing(source,source_parents,str(source_owner.id))
                             or getattr(finance.primary(source_owner),'pricing_mode',None)=='fixed'):
        raise HTTPException(422,'固定收费订单没有可同步的单价')
    if not project_children and finance.effective_billing_month(source,source_owner)!=payload.billing_month:raise HTTPException(422,'账单月份与来源订单所属月份不一致，请重新加载')
    source_month_ids={str(row.id) for row in source_owner.customer_charge_items}
    source_prices=[row for row in rates.order_rates(db,source_owner,source_owner.language_pair or source.language_pair) if row['id'] in source_month_ids]
    if payload.prices is not None:
        source_prices=[rates.normalize(db,row) for row in payload.prices]
    if payload.edited_price_ids:
        if payload.prices is not None:raise HTTPException(422,'调价后只能同步本次已保存的单价')
        ids=set(map(str,payload.edited_price_ids))
        source_prices=[row for row in source_prices if row['id'] in ids]
        if len(source_prices)!=len(ids):raise HTTPException(409,'来源单价已变化，请重新打开订单')
    if any(row.get('needs_price_review') for row in source_prices):
        raise HTTPException(422,'请先核实或修改来源订单的待核单价')
    if not source_prices or any(row['amount'] is None for row in source_prices):raise HTTPException(422,'请填写来源订单的单价后再同步')
    source_prices=[scoped_price(row,source,source_owner) for row in source_prices]
    if None in source_prices:raise HTTPException(422,'请先明确来源单价的项目子类型，并确认与订单登记一致')
    if any(not unit(row['metric'],source_owner.word_count_matrix) for row in source_prices):raise HTTPException(422,'请先明确单价的计量单位后再同步')
    keys=[rates.rate_key(row) for row in source_prices]
    if len(keys)!=len(set(keys)):raise HTTPException(422,'同语种、币种、计量单位及计价数量的来源单价不能重复')
    directions={row['language_pair'] for row in source_prices}
    targets=[];skipped=[];versions={str(source.id):finance.version(source)}
    owners={}
    for root in projects:
        root_owners,_,parents=finance.hierarchy(root)
        explicit_months={str(owner.id):{row.billing_month for row in owner.customer_charge_items if row.billing_month} for owner in root_owners}
        all_months=set().union(*explicit_months.values())
        fixed_modes=finance.order_pricing_modes(db,root)
        parent_ids=set(parents.values())
        fixed_orders={str(owner.id) for owner in root_owners
                      if fixed_modes.get(str(owner.id))=='fixed' or
                      (str(owner.id) not in parent_ids and getattr(finance.primary(owner),'pricing_mode',None)=='fixed')}
        own_prices={str(owner.id):rates.order_rates(db,owner,owner.language_pair or root.language_pair) for owner in root_owners}
        by_id={str(owner.id):owner for owner in root_owners}
        def effective_prices(owner_id):
            if own_prices[owner_id]:
                return [scoped_price(row,root,by_id[owner_id]) for row in own_prices[owner_id]]
            parent=parents.get(owner_id)
            return effective_prices(parent) if parent else []
        def order_months(owner_id):
            assignment=getattr(root,'billing_period',{})
            if assignment.get('month') and (assignment.get('board_id') or assignment.get('number')):
                return {assignment['month']}
            generated=finance.order_billing_month(root.order_no)
            if generated:return {generated}
            if explicit_months[owner_id]:return explicit_months[owner_id]
            parent=parents.get(owner_id)
            return order_months(parent) if parent else all_months if len(all_months)==1 else set()
        for owner in root_owners:
            if owner.id==source_owner.id:continue
            owner_id=str(owner.id)
            ancestor=parents.get(owner_id)
            while ancestor and ancestor!=str(source_owner.id):ancestor=parents.get(ancestor)
            descendant=bool(ancestor and root.id==source.id)
            if project_children and not descendant:continue
            order_no=root.order_no if owner is root else owner.sub_order_no
            if project_children:
                target_month=finance.effective_billing_month(root,owner)
            else:
                assigned=order_months(owner_id)
                if assigned.isdisjoint(allowed_months):continue
                if len(assigned)!=1:
                    skipped.append({'order_no':order_no,'reason':'订单有多个账单月份，请先核实'})
                    continue
                target_month=next(iter(assigned))
            ancestor=owner_id
            while ancestor and ancestor not in fixed_orders:ancestor=parents.get(ancestor)
            if ancestor:
                skipped.append({'order_no':order_no,'reason':'固定收费或继承上级固定收费'})
                continue
            choices=set(str(owner.language_pair or root.language_pair or '').split('；'))
            existing=own_prices[str(owner.id)]
            effective=effective_prices(str(owner.id)) or [{'language_pair':direction,'metric':'customer_auto','currency':'CNY','unit_size':'1'} for direction in choices if direction]
            owned_ids={row['id'] for row in existing}
            selected=[]
            different_basis=False
            for before in effective:
                if before is None:continue
                before=scoped_price(before,root,owner)
                if before is None:continue
                candidates=[row for row in source_prices if row['language_pair'] in choices and matches(row,before,source_owner.word_count_matrix,owner.word_count_matrix)]
                dimension=basis.resolve(owner.word_count_matrix,before['metric'])[1]
                matching=[row for row in candidates if basis.resolve(source_owner.word_count_matrix,row['metric'])[1]==dimension]
                if candidates and not matching:
                    different_basis=True
                if len(matching)!=1:continue
                selected.append(dict(matching[0],id=before.get('id') if before.get('id') in owned_ids else None,metric=before['metric'],reference_id=None,reference_revision=None))
            if not selected:
                reason='统计口径不一致，客户统计与我司统计不能互相同步' if different_basis else '项目子类型、语种方向、实际计量单位、币种或计价数量不匹配，或来源存在多个匹配项'
                skipped.append({'order_no':root.order_no if owner is root else owner.sub_order_no,'reason':reason})
                continue
            fee_data={}
            if fee_sync:
                updated,changes=merge_selected_fees(
                    source.additional_service_fees.get(str(source_owner.id),{}),
                    root.additional_service_fees.get(owner_id,{}),payload)
                if updated is None:
                    skipped.append({'order_no':order_no,'reason':changes})
                    continue
                fee_data={'fees':updated,'changes':changes}
            targets.append({**fee_data,'project_id':str(root.id),'order_id':str(owner.id),'order_no':order_no,'project_name':root.project_name if owner is root else owner.sub_project_name,
                            'billing_month':target_month,'language_pair':owner.language_pair or root.language_pair,'before':existing,'prices':selected})
            owners[str(owner.id)]=(root,owner)
            if str(root.id) not in versions:versions[str(root.id)]=finance.version(root)
    targets.sort(key=lambda row:(row['billing_month'] or '',row['project_id'],row['order_no']))
    token=hashlib.sha256(json.dumps({'versions':versions,'order':payload.order_id,'scope':payload.scope,'period':payload.period,'months':months,'month':payload.billing_month,'source':source_prices,'targets':targets},sort_keys=True,default=str).encode()).hexdigest()
    if fee_sync:
        token=hashlib.sha256(json.dumps([token,payload.mode,payload.keys]).encode()).hexdigest()
    return {'client_id':str(client_id) if client_id else None,'client_name':source.client_short_name or source.client_name,
            'sub_client_name':source.sub_client.client_short_name if same_sub_client and source.sub_client else None,
            'billing_month':payload.billing_month,'months':months,'directions':sorted(directions),'targets':targets,'skipped':skipped,'token':token,'sync_count':sync_count(db,payload.order_id)},owners


def apply(db,user,project_id,payload):
    audit.require_ready(db)
    preview,owners=plan(db,project_id,payload,True)
    if not payload.token or preview['token']!=payload.token:raise HTTPException(409,'匹配订单或单价已变化，请重新预览后确认')
    if not preview['targets']:raise HTTPException(422,'没有匹配订单可同步')
    fee_sync=isinstance(payload,FeeSyncScope)
    if fee_sync:
        ids=set(map(str,payload.target_ids or []))
        if not ids or not ids.issubset(owners):
            raise HTTPException(422,'请从本次预览选择目标订单')
        preview['targets']=[row for row in preview['targets'] if row['order_id'] in ids]
    source=finance.crud.get_translation_project(db,project_id)
    source_snapshot=audit.capture(source)[str(payload.order_id)]
    captured={};roots={};moment=business_now().replace(tzinfo=None)
    from translation_entry_deadlines import project_status
    for target in preview['targets']:
        root,owner=owners[target['order_id']]
        if root.id not in captured:
            project_status(db, root.id)
            captured[root.id]=audit.capture(root)
            roots[root.id]=root
        if fee_sync:
            from additional_service_fees import ServiceFees,save_translation
            save_translation(db,root,owner.id,ServiceFees.model_validate(target['fees']),user.id)
            owner.updated_at=moment
            root.updated_at=moment
            continue
        owned={str(row.id):row for row in owner.customer_charge_items}
        for data in target['prices']:
            charge=owned.get(data.get('id'))
            if charge is None:
                charge=TranslationSubOrderChargeItem(id=uuid4(),translation_project_id=root.id if owner is root else None,sub_order_id=None if owner is root else owner.id,
                    sequence_no=max((row.sequence_no or 0 for row in owner.customer_charge_items),default=0)+1,item_name='翻译费',pricing_mode='metric',created_at=moment)
                owner.customer_charge_items.append(charge)
                charge.billing_month=target['billing_month']
            tax=data.get('tax_prices')
            charge.unit_price_excl_tax=Decimal(tax['unit_price_excl_tax']) if tax and tax.get('unit_price_excl_tax') is not None else (None if tax else Decimal(data['amount']))
            charge.unit_price_incl_tax=Decimal(tax['unit_price_incl_tax']) if tax and tax.get('unit_price_incl_tax') is not None else None
            charge.unit_price=charge.unit_price_excl_tax if charge.unit_price_incl_tax is not None else Decimal(data['amount'])
            charge.currency=data['currency'];charge.metric_type=basis.storage_metric(basis.resolve(owner.word_count_matrix,data['metric'])[2]);charge.unit_size=Decimal(data['unit_size']);charge.updated_at=moment
            db.flush();basis.store(db,charge,data['metric'],owner.word_count_matrix)
            if data.get('project_subtype'):
                write_scope(db,'translation_charge',charge.id,{'project_subtype':data['project_subtype']})
            meta=db.get(rates.TranslationChargeDirection,charge.id)
            if meta is None:meta=rates.TranslationChargeDirection(charge_id=charge.id);db.add(meta)
            meta.language_pair=data['language_pair'];meta.reference_id=None;meta.reference_revision=None
        owner.updated_at=moment;root.updated_at=moment
    db.flush();rates.invalidate_metadata(db);basis.invalidate(db)
    for root_id,root in roots.items():
        from translation_price_review import mark
        mark(db,root_id)
        finance.confirmations.recheck_after_fee_change(db,root_id,user.id)
        audit.append(db,user,root,captured[root_id])
    count=preview['sync_count']+1
    event=audit.TranslationFinanceEvent(id=uuid4(),project_id=project_id,actor_id=user.id,actor_name=user.full_name or user.username,created_at=business_now())
    db.add(event);db.flush()
    after=audit.capture(source)[str(payload.order_id)]
    sync_types={'project_children':'project_child_prices','same_month':'same_month_prices','same_sub_client_month':'same_sub_client_month_prices'}
    after['sync_operation']={'type':sync_types[payload.scope],'count':count,'billing_month':payload.billing_month,'period':payload.period,'months':preview['months'],'targets':[row['order_no'] for row in preview['targets']],
        'prices':json.loads(json.dumps([row.model_dump() for row in payload.prices],default=str)) if payload.prices is not None else source_snapshot.get('prices',[])}
    if fee_sync:
        after['sync_operation'].update(type='additional_fees',mode=payload.mode,keys=payload.keys,prices=[])
    db.add(audit.TranslationFinanceEventItem(event_id=event.id,order_id=payload.order_id,order_no=source_snapshot['order_no'],project_name=source_snapshot['project_name'] or '-',before_snapshot=source_snapshot,after_snapshot=after))
    db.commit()
    return {'updated_orders':len(preview['targets']),'sync_count':count}


router=APIRouter(prefix='/translation-customer-finance',tags=['translation-customer-finance'])


@router.get('/project/{project_id}/sync-orders/status',dependencies=[Depends(require_permission('projects:read'))])
def status(project_id:UUID,order_id:UUID,db=Depends(get_db)):
    source=finance.crud.get_translation_project(db,project_id)
    if not source:raise HTTPException(404,'项目不存在')
    if not any(owner.id==order_id for owner in finance.hierarchy(source)[0]):raise HTTPException(422,'订单不属于当前项目')
    return {'sync_count':sync_count(db,order_id)}


@router.post('/project/{project_id}/sync-orders/preview',dependencies=[Depends(require_permission('projects:write'))])
def preview(project_id:UUID,payload:SyncScope,db=Depends(get_db)):
    return plan(db,project_id,payload)[0]


@router.post('/project/{project_id}/sync-orders/apply',dependencies=[Depends(require_permission('projects:write'))])
def execute(project_id:UUID,payload:SyncScope,db=Depends(get_db),user=Depends(get_current_user)):
    try:return apply(db,user,project_id,payload)
    except Exception:db.rollback();raise


@router.post('/project/{project_id}/sync-fees/preview',dependencies=[Depends(require_permission('projects:write'))])
def preview_fees(project_id:UUID,payload:FeeSyncScope,db=Depends(get_db)):
    result=plan(db,project_id,payload)[0]
    result['targets']=[{key:row[key] for key in ('order_id','order_no','project_name','billing_month','changes')} for row in result['targets']]
    return result


@router.post('/project/{project_id}/sync-fees/apply',dependencies=[Depends(require_permission('projects:write'))])
def execute_fees(project_id:UUID,payload:FeeSyncScope,db=Depends(get_db),user=Depends(get_current_user)):
    try:
        return apply(db,user,project_id,payload)
    except Exception:
        db.rollback()
        raise
