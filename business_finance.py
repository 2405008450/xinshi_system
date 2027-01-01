from additional_service_fees import ServiceFees,ServiceWorkload,fee_rates,payload_lines
"""标注与招聘财务账簿；复用已有审计表，项目报价只读，财务保存不改项目管理。"""
from typing import Annotated
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import re
from types import SimpleNamespace
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import func
from database import get_db
from models import Client, SubClient
from annotation_progress_time import business_now
from interpretation_finance_schemas import StrictInput, InterpretationSettlement, InterpretationInvoice, SettlementAmountAdjustment
import project_customer_finance as source
from business_finance_payment import Registration, registration, history_snapshot, prepare_project_payment
from tax_prices import TaxPrices
from dispatch_salary import DispatchSalary

Module = source.LedgerModule
router = APIRouter(prefix='/business-finance', tags=['标注招聘财务'])


class Price(StrictInput):
    dispatch_salary: DispatchSalary | None = None
    project_subtype: str | None = Field(default=None,max_length=100)
    source_language_id: UUID | None = None
    target_language_id: UUID | None = None
    salary_candidate_ids: list[UUID] = Field(default_factory=list,max_length=10000)
    salary_group: bool = False
    salary_period: Literal['monthly','annual'] | None = None
    salary_basis: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    salary_multiplier: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=6)
    project_type: str | None = Field(default=None,max_length=50)
    direction: str = Field(default='客户收费', max_length=500)
    amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    currency: str = Field(default='CNY', pattern=r'^[A-Z]{3}$')
    unit: str = Field(default='个', min_length=1, max_length=30)
    quantity: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    tax_prices: TaxPrices | None = None


import dispatch_settlement as cycles


class CycleWrite(StrictInput):
    months: int = Field(ge=1, le=12, strict=True)
    revision: int = Field(ge=0)


class Write(StrictInput):
    reset_parent_revision:int|None=Field(default=None,ge=0,exclude=True)
    dispatch_cycle: CycleWrite | None = Field(default=None, exclude=True)
    # 老窗口可能回传快照中的来源标记，保存时仅读取服务端原值。
    choice_snapshot: dict | None = Field(default=None,alias='_project_settlement_choices',exclude=True)
    explicit_snapshot: bool | None = Field(default=None,alias='_settlement_mode_explicit',exclude=True)
    quotation: dict | None = Field(default=None,exclude=True)
    additional_fees: ServiceFees | None = None
    workload_counts: ServiceWorkload | None = None
    billing_periods_state: dict | None = Field(default=None,alias='_billing_periods',exclude=True)
    revision: int = Field(ge=0)
    rates: list[Price] = Field(default_factory=list, max_length=100)
    settlement: InterpretationSettlement = Field(default_factory=InterpretationSettlement)
    settlement_adjustments: list[SettlementAmountAdjustment] = Field(default_factory=list, max_length=20)
    explanation: str = Field(default='', max_length=5000)
    salary_basis: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    salary_pricing: bool | None = None
    salary_period: Literal['monthly','annual'] | None = None
    salary_multiplier: Decimal | None = Field(default=None,ge=0,max_digits=14,decimal_places=6)
    payment_registration: Registration | None = None
    aggregate_children: bool | None = None
    aggregate_version: str | None = None


class NotesWrite(StrictInput):
    revision: int = Field(ge=0)
    explanation: str | None = Field(default=None,max_length=5000)
    customer_explanation: str | None = Field(default=None,max_length=5000)


def latest(db, module, uid):
    return db.query(source.ProjectCustomerFinanceHistory).filter(
        source.ProjectCustomerFinanceHistory.module == module,
        source.ProjectCustomerFinanceHistory.project_id == uid,
        source.ProjectCustomerFinanceHistory.after['_ledger'].as_string().is_not(None)
    ).order_by(source.ProjectCustomerFinanceHistory.created_at.desc(), source.ProjectCustomerFinanceHistory.id.desc()).first()


def initial(module, project):
    rates=[]
    if module == 'development':
        rates = [dict(direction=project.project_subtype, amount=None, currency='CNY', unit='项', quantity=1, tax_prices=None)]
    elif module == 'annotation':
        rates=[dict(direction=row['language_display'] or row['project_type'] or '标注', project_type=row['project_type'], amount=row['amount'],
                    currency=row['currency'],unit=row['unit'] or '个',quantity=None,tax_prices=row.get('tax_prices'),source_language_id=row.get('source_language_id'),target_language_id=row.get('target_language_id')) for row in source.prices(project)]
    else:
        rates=[dict(direction=project.position_title or '招聘服务费', project_subtype=getattr(project,'project_subtype',None), amount=str(project.service_fee_amount) if project.service_fee_type=='fixed' and project.service_fee_amount is not None else None,
                    currency=project.service_fee_currency or 'CNY', unit='人', quantity=getattr(project,'headcount_min',None) if getattr(project,'headcount_min',None) is not None else getattr(project,'headcount_max',None),tax_prices=source.tax_snapshot(project.tax_prices))]
    result=dict(revision=0, rates=rates, settlement=InterpretationSettlement().model_dump(mode='json'), settlement_adjustments=[], explanation='', salary_basis=None)
    if module=='recruitment':
        result.update(salary_pricing=getattr(project,'project_subtype',None)!='全职外派' and project.service_fee_type!='fixed',salary_period='annual' if project.service_fee_type=='annual_salary_rate' else 'monthly',salary_multiplier=str(Decimal(str(project.service_fee_rate))/100) if project.service_fee_type=='annual_salary_rate' and project.service_fee_rate is not None else str(project.service_fee_multiplier) if project.service_fee_multiplier is not None else None)
    return result


def record(db,module,uid):
    project=source.owner(db,module,uid)
    row=latest(db,module,uid)
    from project_billing_periods import legacy_payload
    payload=legacy_payload(db,module,project,deepcopy(row.after['_ledger'] if row else initial(module,project))) if row else initial(module,project)
    if row is None:
        from business_reference_prices import defaults
        payload=defaults(db,module,project,payload)
    if module=='recruitment':
        for rate in payload.get('rates',[]):
            rate.update(direction=project.position_title or '招聘服务费', project_subtype=getattr(project,'project_subtype',None))
    from interpretation_settlement_settings import effective
    payload=effective(db,project,payload,module=module)
    return SimpleNamespace(payload=subject_defaults(db,project,payload,module),revision=row.after['_ledger']['revision'] if row else 0)


def subject_defaults(db,project,payload,module):
    from statement_subject_sync import read
    from finance_subject_sync import scope, invoice_default
    setting=payload.get('settlement') or {}
    if setting.get('payment_method')=='special':
        return payload
    client_id,sub_id=scope(db,module,project,payload)
    if client_id and not setting.get('statement_subject_key'):
        key=read(db,client_id,sub_id)
        if key:
            setting['statement_subject_key']=key
            payload['settlement']=setting
    if client_id and not (payload.get('invoice') or {}).get('subject_key'):
        key=invoice_default(db,client_id,sub_id,setting.get('statement_subject_key'))
        if key:payload['invoice']={**(payload.get('invoice') or {}),'subject_key':key}
    return payload


def month(project,payload):
    if (getattr(project,'idempotency_key',None) or '').startswith(cycles.PREFIX):
        return project.idempotency_key.split(':')[-1]
    if (payload.get('settlement') or {}).get('billing_month'):return payload['settlement']['billing_month']
    match=re.match(r'^[A-Z]+-(\d{4}|\d{2})(\d{2})\d{2}-',project.order_no or '')
    if match:return (match[1] if len(match[1])==4 else '20'+match[1])+'-'+match[2]
    from annotation_progress_time import business_datetime
    return business_datetime(project.created_at).strftime('%Y-%m') if project.created_at else None


def normalized(module,project,payload):
    result=deepcopy(payload)
    if module=='recruitment' and (payload.get('salary_pricing') if payload.get('salary_pricing') is not None else project.service_fee_type in ('annual_salary_rate','monthly_salary_multiple')):
        basis=payload.get('salary_basis')
        factor=payload.get('salary_multiplier')
        if factor is None and payload.get('salary_period') is None:factor=Decimal(str(project.service_fee_rate))/100 if project.service_fee_type=='annual_salary_rate' and project.service_fee_rate is not None else project.service_fee_multiplier
        from recruitment_salary_pricing import unit_price
        for row in result['rates']:
            value=unit_price(payload,row) if row.get('salary_group') else Decimal(str(basis))*Decimal(str(factor)) if basis is not None and factor is not None else None
            row['amount']=str(value) if value is not None else None
            # 薪资/倍数是本次单价来源，不能继续采用之前手工录入的税价或总价。
            row['tax_prices']=None
            row['unit']='人'
    # 不把未填写的验收量/单价伪装为已确定的零。
    for row in result['rates']:
        basis=result['settlement'].get('tax_basis','legacy')
        if basis!='legacy' and row.get('amount') is not None and row.get('tax_prices') is None:
            row['tax_prices']={'unit_price_'+basis:row['amount']}
    return result


def totals(payload):
    result={}
    for basis,key in [('legacy','totals'),('excl_tax','totals_excl_tax'),('incl_tax','totals_incl_tax')]:
        values={};missing=set()
        for row in [*payload.get('rates',[]),*([] if payload.get('settlement',{}).get('pricing_mode')=='fixed' else fee_rates(payload))]:
            currency=row['currency']
            if payload.get('settlement',{}).get('pricing_mode')=='fixed':
                fixed_value=(row.get('tax_prices') or {}).get('total_'+basis) if basis!='legacy' else None
                value=Decimal(str(fixed_value)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP) if fixed_value is not None else None
            else:value=rate_amount(row,basis)
            if value is None:missing.add(currency)
            else:values[currency]=values.get(currency,Decimal(0))+value
        for currency in missing:values.pop(currency,None)
        result[key]={currency:format(value,'.2f') for currency,value in values.items()}
        adjusted=dict(result[key]);prefix={'legacy':'legacy','excl_tax':'excl','incl_tax':'incl'}[basis]
        for row in payload.get('settlement_adjustments',[]):
            currency=row['currency'];manual=row.get(prefix+'_amount');discount=row.get(prefix+'_discount')
            if manual is not None:adjusted[currency]=format(Decimal(str(manual)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'.2f')
            elif discount is not None and currency in adjusted:adjusted[currency]=format((Decimal(adjusted[currency])*Decimal(str(discount))/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'.2f')
        result['adjusted_totals' if basis=='legacy' else key]=adjusted
    return result


def rate_amount(row,basis):
    prices=row.get('tax_prices') or {}
    value=prices.get('total_'+basis) if basis!='legacy' else None
    unit=row.get('amount') if basis=='legacy' else prices.get('unit_price_'+basis)
    if value is None:
        if unit is None or row.get('quantity') is None:return None
        value=Decimal(str(unit))*Decimal(str(row['quantity']))
    return Decimal(str(value)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)


def raw_records(db,module,projects):
    if not projects:return {}
    from sqlalchemy import select,func
    History=source.ProjectCustomerFinanceHistory
    ranked=select(History.id,func.row_number().over(partition_by=History.project_id,order_by=(History.created_at.desc(),History.id.desc())).label('position')).where(
        History.module==module,History.project_id.in_([item.id for item in projects]),History.after['_ledger'].as_string().is_not(None)).subquery()
    values={uid:ledger for uid,ledger in db.query(History.project_id,History.after['_ledger']).join(
        ranked,History.id==ranked.c.id).filter(ranked.c.position==1)}
    return values


def records(db,module,projects):
    from statement_subject_sync import preload as preload_subjects
    from business_reference_prices import client_id
    preload_subjects(db,{client_id(project) for project in projects})
    if module=='recruitment':
        from recruitment_candidate_pricing import candidates
        cycles.preload(db,projects)
        candidates(db,[project.id for project in projects])
    values=raw_records(db,module,projects)
    from business_reference_prices import batch_references,apply
    from interpretation_settlement_settings import effective,preload_groups
    clients={client_id(p) for p in projects}
    needed={client_id(p) for p in projects if p.id not in values and client_id(p)}
    references=batch_references(db,module,clients,needed)
    preload_groups(db,module,{p.client_id for p in projects if not p.sub_client_id})
    result={}
    for project in projects:
        payload=deepcopy(values.get(project.id) or initial(module,project))
        if project.id not in values and client_id(project):
            uid=client_id(project)
            payload=apply(module,payload,references[uid])
        payload=effective(db,project,payload,module=module)
        result[project.id]=SimpleNamespace(payload=subject_defaults(db,project,payload,module),revision=(values.get(project.id) or {}).get('revision',0))
    from project_billing_periods import prime_legacy_periods
    prime_legacy_periods(db,module,projects,result)
    return result


def context(db,module,project,payload=None,stored=None,*,_ancestors=None,amounts_only=False):
    from payment_deposit_refund import attach_project
    stored=stored or record(db,module,project.id)
    payload=payload or stored.payload
    from project_billing_periods import legacy_payload
    payload=legacy_payload(db,module,project,payload)
    if module=='recruitment':
        from recruitment_candidate_pricing import resolve,candidates
        payload=resolve(db,project,payload)
    from incoming_payments import project_payment
    payload=project_payment(db,project.id,payload)
    payload['payment_registration']=registration(payload)
    actual=normalized(module,project,payload)
    amounts=totals(actual)
    client=project.client or (project.sub_client.parent_client if project.sub_client else None)
    kind=payload['settlement'].get('tax_basis','legacy')
    billing=amounts['adjusted_totals' if kind=='legacy' else 'totals_'+kind]
    received={}
    for entry in payload['settlement'].get('payments',[]):received[entry['currency']]=received.get(entry['currency'],Decimal(0))+Decimal(str(entry['amount']))
    if amounts_only:
        value=dict(id=str(project.id),module=module,order_no=project.order_no,project_name=project.project_name,
                   client_id=str(client.id) if client else None,payload=payload,revision=stored.revision,
                   billing_month=month(project,payload),settlement_mode=payload['settlement']['payment_method'],
                   price_lines=actual['rates'],aggregate_version='',
                   amount_currencies=sorted({rate['currency'] for rate in [*actual['rates'],*fee_rates(actual)]}|{row['currency'] for row in payload.get('settlement_adjustments',[])}),
                   **amounts,billing_totals=billing,
                   received_totals={code:format(amount,'.2f') for code,amount in received.items()})
        if module=='annotation':
            from business_finance_hierarchy import attach
            attach(db,project,value,_ancestors or set(),amounts_only=True)
        return attach_project(db,value)
    value=dict(id=str(project.id),module=module,order_no=project.order_no,project_name=project.project_name,
                client_id=str(client.id) if client else None,sub_client_id=str(project.sub_client_id) if project.sub_client_id else None,
                client_name=(client.client_short_name or client.client_name) if client else '-',client_full_name=client.client_name if client else '',client_short_name=client.client_short_name if client else '',client_code=client.client_code if client else '',sub_client_full_name=project.sub_client.client_name if project.sub_client else '',sub_client_short_name=project.sub_client.client_short_name if project.sub_client else '',sub_client_code=project.sub_client.sub_client_code if project.sub_client else '',sub_client_name=(project.sub_client.client_short_name or project.sub_client.client_name) if project.sub_client else '',client_manager_name=project.client_manager_name,
                project_status=project.project_status,billing_month=month(project,payload),settlement_mode=payload['settlement']['payment_method'],
                revision=stored.revision,payload=payload,price_lines=actual['rates'],amount_currencies=sorted({rate['currency'] for rate in [*actual['rates'],*fee_rates(actual)]}|{row['currency'] for row in payload.get('settlement_adjustments',[])}),source_price=source.snapshot(module,project),
                service_fee_type=getattr(project,'service_fee_type',None),service_fee_rate=str(project.service_fee_rate) if getattr(project,'service_fee_rate',None) is not None else None,
                service_fee_multiplier=str(project.service_fee_multiplier) if getattr(project,'service_fee_multiplier',None) is not None else None,
                position_title=getattr(project,'position_title',None),**amounts,billing_totals=billing,
                headcount_min=getattr(project,'headcount_min',None),headcount_max=getattr(project,'headcount_max',None),
                received_totals={code:format(value,'.2f') for code,value in received.items()},
                payment_difference={code:format(received.get(code,Decimal(0))-Decimal(value),'.2f') for code,value in billing.items()})
    from project_billing_periods import fields,payload_view
    value.update(fields(payload_view(project.order_no,payload)))
    value['additional_fee_lines']=payload_lines(payload)
    value['additional_fee_pending']=any(line['total'] is None for line in value['additional_fee_lines'])
    if module=='annotation':
        value['language_items_display']=project.language_items_display
        from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS
        value['pricing_scope_choices']=[dict(project_type=kind,source_language_id=str(language.source_language_id),target_language_id=str(language.target_language_id) if language.target_language_id else None,language_display=language.display,label=ANNOTATION_PROJECT_TYPE_LABELS.get(kind,kind)+' · '+language.display) for kind in project.project_types or [] for language in project.language_items]
        value['language_directions']=[{'source_language_id':item['source_language_id'],'target_language_id':item['target_language_id'],'label':item['language_display']} for item in source.prices(project) if item['source_language_id'] or item['target_language_id']]
        from business_finance_hierarchy import attach
        attach(db,project,value,_ancestors or set())
    if module=='development':
        value['project_subtype'] = project.project_subtype
    if module=='recruitment':
        cycle=cycles.cycle(db, project)
        if cycle:
            value['dispatch_cycle']=cycle
            if cycle.get('month'):
                value['first_billing_period']={'month':cycle['month'],'number':None}
        value['project_subtype']=getattr(project,'project_subtype',None)
        value['position_title']=project.position_title
        value['candidate_salaries']=candidates(db,[project.id])[project.id]
        value['language_directions']=[{'id':str(item.id),'direction_type':item.direction_type,'source_language_id':str(item.source_language_id),'target_language_id':str(item.target_language_id) if item.target_language_id else None,'source_language_label':item.source_language_label,'target_language_label':item.target_language_label,'label':item.label} for item in project.language_directions]
        value['language_items_display']='；'.join(item.label for item in project.language_directions)
    return attach_project(db,value)


def append(db,module,project,payload,user,*,prior_payload=None):
    previous=record(db,module,project.id)
    payload=deepcopy(payload);payload['revision']=previous.revision+1
    from project_billing_periods import update_payload
    update_payload(project.order_no,previous.payload,payload,explicit=bool(db.info.pop('explicit_billing_period',False)),second_only=bool(db.info.pop('second_only_billing_period',False)))
    from finance_subject_sync import prepare_change, project_changed
    change=prepare_change(db,module,project,previous.payload if prior_payload is None else prior_payload,payload)
    db.add(source.ProjectCustomerFinanceHistory(module=module,project_id=project.id,order_no=project.order_no,
           actor_id=user.id,actor_name=user.full_name or user.username,before={'_ledger':previous.payload},after={'_ledger':payload},created_at=business_now()))
    db.flush()
    db.info.pop('financial_group_defaults',None)
    project_changed(db,user,change,payload)
    from finance_document_sync import synchronize
    synchronize(db,user,module,project.id)
    return payload


@router.get('/{module}/page')
def page(module:Module,keyword:str='',client_id:UUID|None=None,only_mine:bool=False,client_manager:str='',excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',
         skip:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=1000),db=Depends(get_db),user=Depends(source.access),manager_ids:list[UUID]|None=Query(None),summary_only:bool=False,
         payment_status:Literal['unrecorded','deposit','partial','full','paid','full_deposit_refund']|None=None,process_payments:bool=False):
    from search_matching import keyword_any
    model=source.MODELS[module]
    query=source.project_query(db,module).outerjoin(SubClient,model.sub_client_id==SubClient.id).outerjoin(Client,func.coalesce(model.client_id,SubClient.parent_client_id)==Client.id)
    if client_id:query=query.filter(Client.id==client_id)
    from client_primary_managers import financial_query
    query=financial_query(db,query,model,user,manager_ids=manager_ids if isinstance(manager_ids,list) else None,only_mine=only_mine,client_manager=client_manager,manager_basis=manager_basis,excluded_customers=excluded_customers)
    query=query.filter(keyword_any([model.order_no,model.project_name,Client.client_name,Client.client_short_name],keyword))
    projects=query.order_by(model.order_no.desc(),model.id.desc()).all()
    if module=='annotation':
        from business_finance_hierarchy import display_roots,preload
        projects=display_roots(db,projects)
    if payment_status=='full_deposit_refund':
        from incoming_payments import index,possible_deposit_refund
        linked=index(db)
        projects=[project for project in projects if possible_deposit_refund(linked.get(str(project.id)))]
    filter_after=payment_status and payment_status!='full_deposit_refund'
    selected=projects if filter_after else projects[skip:skip+limit]
    if module=='annotation':
        with preload(db,selected) as saved:
            items=[context(db,module,project,stored=saved[project.id]) for project in selected]
    else:
        saved=records(db,module,selected)
        items=[context(db,module,project,stored=saved[project.id]) for project in selected]
    if module=='recruitment' and not summary_only:cycles.summarize(db,items)
    total=len(projects)
    if filter_after:
        from interpretation_finance_filters import payment_values
        items=[row for row in items if payment_status in payment_values(row)]
        total=len(items)
        items=items[skip:skip+limit]
    from client_primary_managers import attach_finance_manager_roles
    attach_finance_manager_roles(db,items)
    if process_payments:
        from finance_ledger_audit import attach_process_payments
        attach_process_payments(db,module,items)
    if summary_only:
        from finance_disclosure_summary import finance_disclosure_summary
        items = [finance_disclosure_summary(item) for item in items]
    return dict(items=items,total=total)


@router.get('/recruitment/draft')
def recruitment_draft(client_id: UUID | None = None, sub_client_id: UUID | None = None,
                      position_title: str = '', project_subtype: str | None = None,
                      headcount: int | None = Query(None, ge=0), order_no: str = '',
                      db=Depends(get_db), user=Depends(source.access)):
    from business_reference_prices import defaults
    from interpretation_settlement_settings import effective
    if sub_client_id and not db.query(SubClient.id).filter_by(id=sub_client_id, parent_client_id=client_id).first():
        raise HTTPException(422, '请选择当前客户下的子客户')
    project = SimpleNamespace(client_id=client_id, sub_client_id=sub_client_id, sub_client=None,
        position_title=position_title, project_subtype=project_subtype, headcount_min=headcount,
        headcount_max=None, order_no=order_no, created_at=business_now(), tax_prices=None,
        service_fee_type=None, service_fee_currency=None, service_fee_multiplier=None)
    payload = defaults(db, 'recruitment', project, initial('recruitment', project))
    payload = effective(db, project, payload, module='recruitment')
    payload = subject_defaults(db, project, payload, 'recruitment')
    payload['payment_registration'] = registration(payload)
    return dict(module='recruitment', revision=0, client_id=client_id, sub_client_id=sub_client_id,
                billing_month=month(project, payload), headcount_min=headcount, payload=payload)


@router.get('/{module}/project/{uid}')
def read(module:Module,uid:UUID,db=Depends(get_db),user=Depends(source.access)):
    project=source.owner(db,module,uid)
    if module=='annotation':
        from business_finance_hierarchy import preload
        with preload(db,[project]) as saved:
            value=context(db,module,project,stored=saved[uid])
    else:
        value=context(db,module,project)
    if value.get('dispatch_cycle'):cycles.summarize(db,[value])
    elif value['settlement_mode']=='individual':
        from payment_plan_storage import individual_statement_totals
        value['payment_plan_statement_totals']=individual_statement_totals(db,module,uid,value['client_id'])
    from client_primary_managers import attach_finance_manager_roles
    attach_finance_manager_roles(db,[value])
    return value


@router.get('/{module}/project/{uid}/merged-settlement')
def merged_settlement(module:Module,uid:UUID,db=Depends(get_db),user=Depends(source.access)):
    """合并结算第二页签的费用参考；收款仍归属有效对账单，避免重复登记。"""
    import business_finance_source as sources
    import interpretation_statement_workspace as workspace
    token=sources.MODULE.set(module)
    try:
        project,client,_,_,ws,group,mode=workspace.context(db,uid)
        if mode not in ('monthly','sub_client','special'):raise HTTPException(422,'当前项目不是合并结算模式')
        current=context(db,module,project)
        billing_month=current['billing_month'];period=current['payload']['settlement'].get('period_number')
        orders=[item for item in workspace.candidates(db,project,client,mode,[]) if
                item['billing_month']==billing_month and item['payload']['settlement'].get('period_number')==period]
        amounts={}
        for field in ('billing_totals','totals_excl_tax','totals_incl_tax'):
            values={};missing=set()
            for item in orders:
                currencies=set(item.get('amount_currencies',[]))|set(item['billing_totals'])|set(item['totals_excl_tax'])|set(item['totals_incl_tax'])
                for currency in currencies:
                    value=item[field].get(currency)
                    if value is None:missing.add(currency)
                    else:values[currency]=values.get(currency,Decimal(0))+Decimal(str(value))
            amounts[field]={code:format(value,'.2f') for code,value in values.items() if code not in missing}
        from special_settlement_amounts import settlement_documents
        documents=settlement_documents(ws,group,mode,billing_month,period)
        checks=[('quotation_required','报价单需求'),('statement_required','对账单需求'),('invoice_required','发票需求'),('tax_basis','计费口径')]
        differences=[{'key':key,'label':label} for key,label in checks if len({str(item['payload']['settlement'].get(key)) for item in orders})>1]
        warnings=[{'id':item['id'],'order_no':item['order_no'],'reason':'缺少计费数量、单价或金额'} for item in orders if not item['billing_totals']]
        return {**amounts,'orders':orders,'documents':documents,'revision':ws['revision'],'month':billing_month,'mode':mode,
                'pending':bool(warnings),'warnings':warnings,'differences':differences,'tax_basis':orders[0]['payload']['settlement'].get('tax_basis') if orders else None}
    finally:sources.MODULE.reset(token)


@router.put('/{module}/project/{uid}')
def put(module:Module,uid:UUID,data:Write,db=Depends(get_db),user=Depends(source.access)):
    save_finance(module, uid, data, db, user)
    db.commit()
    return read(module,uid,db,user)


def save_finance(module, uid, data, db, user):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    project=source.owner(db,module,uid)
    from business_reference_prices import client_id,project_saved
    if client_id(project):db.query(Client).filter_by(id=client_id(project)).with_for_update().one()
    project=source.owner(db,module,uid,True);previous=record(db,module,uid)
    if data.dispatch_cycle:
        if module!='recruitment':raise HTTPException(422,'仅适用于全职外派')
        cycles.save(db,project,data.dispatch_cycle.months,data.dispatch_cycle.revision)
    if module=='recruitment' and project.project_subtype=='全职外派':
        data.settlement.payment_method='individual'
    if data.revision!=previous.revision:raise HTTPException(409,'财务数据已更新，请重新加载')
    if module=='annotation' and data.aggregate_version is not None:
        if context(db,module,project)['aggregate_version']!=data.aggregate_version:raise HTTPException(409,'子订单财务已变化，请重新加载母订单后保存')
    if module=='annotation':
        scopes={(str(item.source_language_id),str(item.target_language_id or '')) for item in project.language_items}
        for rate in data.rates:
            if rate.project_type and rate.project_type not in (project.project_types or []):raise HTTPException(422,'收费明细的项目子类型不在当前项目登记范围内')
            if rate.source_language_id and (str(rate.source_language_id),str(rate.target_language_id or '')) not in scopes:raise HTTPException(422,'收费明细的语种不在当前项目登记范围内')
    if 'invoice_requirement_override' not in data.settlement.model_fields_set and 'invoice_required' in data.settlement.model_fields_set and data.settlement.invoice_required!=previous.payload.get('settlement',{}).get('invoice_required'):
        data.settlement.invoice_requirement_override=data.settlement.invoice_required
    payload=data.model_dump(mode='json',exclude={'aggregate_version'});payload['invoice']=previous.payload.get('invoice',{})
    if previous.payload.get('quotation') is not None:payload['quotation']=previous.payload['quotation']
    dispatch = (module == 'recruitment' and project.project_subtype == '全职外派'
                and not data.salary_pricing and data.settlement.pricing_mode != 'fixed')
    plans = any(rate.dispatch_salary for rate in data.rates)
    if plans and (not dispatch or not all(rate.dispatch_salary for rate in data.rates)):
        raise HTTPException(422,'全职外派客户薪资不能与其他单价混用')
    if dispatch:
        from recruitment_candidate_pricing import candidates
        roster = {item['id'] for item in candidates(db,[uid])[uid] if item.get('actual_onboard_date')}
        linked = [str(person) for price in data.rates for person in price.salary_candidate_ids]
        if len(roster)>=2 or linked:
            if set(linked)!=roster or len(linked)!=len(roster) or any(len(price.salary_candidate_ids)!=1 or price.quantity!=1 for price in data.rates):
                raise HTTPException(409,'实际入职人选已变化，请重新打开并逐人核对客户金额')
            for rate in payload['rates']:
                if rate.get('tax_prices'):
                    rate['tax_prices'].update(total_excl_tax=None,total_incl_tax=None)
        if linked or plans:
            payload['settlement_adjustments']=[]
    for rate, price in zip(payload['rates'],data.rates):
        if not price.dispatch_salary:
            rate.pop('dispatch_salary',None)
            continue
        amount=str(price.dispatch_salary.amount())
        basis=data.settlement.tax_basis
        rate.update(amount=amount,unit='人',tax_prices=None if basis=='legacy' else {'unit_price_'+basis:amount})
    if module=='recruitment':
        for rate in payload['rates']:
            rate.update(direction=project.position_title or '招聘服务费',project_subtype=getattr(project,'project_subtype',None))
        from recruitment_candidate_pricing import resolve
        try:payload=resolve(db,project,payload)
        except ValueError as exc:raise HTTPException(422,str(exc))
    for key in ('additional_fees','workload_counts'):
        if key not in data.model_fields_set:payload[key]=previous.payload.get(key)
    payable={}
    if data.payment_registration is not None:
        payload['payment_registration']=data.payment_registration.input_payload()
        amounts=totals(normalized(module,project,payload))
        basis=payload['settlement'].get('tax_basis','legacy')
        payable=context(db,module,project,payload)['billing_totals'] if module=='annotation' else amounts['adjusted_totals' if basis=='legacy' else 'totals_'+basis]
    prepare_project_payment(db,project,payload,previous.payload,payable,module)
    if len({row.currency for row in data.settlement_adjustments})!=len(data.settlement_adjustments):raise HTTPException(422,'同币种不能重复调整')
    if payload.get('payment_registration'):
        from business_finance_payment import promote_payment_proofs
        promote_payment_proofs(db,payload['payment_registration'])
    from interpretation_settlement_settings import sync_project
    sync_project(db,user,project,previous.payload,payload,module=module)
    if data.reset_parent_revision is not None:
        if module!='annotation' or not project.parent_project_id:
            raise HTTPException(422,'仅汇总计费的标注子单可恢复母单汇总')
        from business_finance_hierarchy import party
        parent=source.owner(db,module,project.parent_project_id,True)
        saved=record(db,module,parent.id)
        if (saved.revision!=data.reset_parent_revision or party(parent)!=party(project)
                or saved.payload.get('aggregate_children') is False
                or saved.payload.get('settlement',{}).get('pricing_mode')=='fixed'):
            raise HTTPException(409,'母单已变化，请刷新后重试')
        restored=deepcopy(saved.payload)
        for adjustment in restored.get('settlement_adjustments') or []:
            for field in ('excl_amount','incl_amount','legacy_amount'):
                adjustment.pop(field,None)
        append(db,module,parent,restored,user,prior_payload=saved.payload)
    append(db,module,project,payload,user,prior_payload=previous.payload)
    project_saved(db,user,module,project,previous.payload,payload)


class SettlementWrite(StrictInput):
    revision: int = Field(ge=0)
    payment_method: Literal['individual','monthly','sub_client','special']


class BillingPeriodWrite(StrictInput):
    month:str=Field(pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    revision:int=Field(ge=0)
    board_id:str|None=None
    create_period:bool=False
    period_number:int|None=Field(default=None,ge=1,le=999)
    version:str|None=None


@router.get('/{module}/project/{uid}/billing-period')
def billing_period(module:Module,uid:UUID,billing_month:str=Query(alias='month',pattern=r'^\d{4}-(0[1-9]|1[0-2])$'),db=Depends(get_db),user=Depends(source.access)):
    project=source.owner(db,module,uid);current=record(db,module,uid)
    special=False
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    model=source.MODELS[module];query=source.project_query(db,module).outerjoin(SubClient,model.sub_client_id==SubClient.id)
    if client_id:
        query=query.filter(func.coalesce(model.client_id,SubClient.parent_client_id)==client_id,model.sub_client_id==project.sub_client_id)
    else:query=query.filter(model.id==uid)
    numbers=set()
    if not special:
        for item in query.all():
            if module=='annotation':
                from business_finance_hierarchy import billing_root
                if billing_root(db,item).id!=item.id:continue
            payload=record(db,module,item.id).payload;setting=payload['settlement']
            if month(item,payload)==billing_month and setting.get('period_number'):numbers.add(setting['period_number'])
    setting=current.payload['settlement'];number=setting.get('period_number')
    selected=f'{billing_month}:{number}' if not special and number and month(project,current.payload)==billing_month else None
    from project_billing_periods import payload_view
    return dict(billing_periods=payload_view(project.order_no,current.payload),revision=current.revision,board_id=selected,boards=[dict(id=f'{billing_month}:{number}',number=number,name=f'第{number}期') for number in sorted(numbers)],can_create=not special,can_create_custom=not special)


@router.put('/{module}/project/{uid}/billing-period')
def save_billing_period(module:Module,uid:UUID,data:BillingPeriodWrite,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    project=source.owner(db,module,uid,True)
    if module=='annotation':
        from business_finance_hierarchy import billing_root
        if billing_root(db,project).id!=uid:raise HTTPException(422,'子订单随母订单结算，请在母订单调整账单月份与账期')
    current=record(db,module,uid)
    if current.revision!=data.revision:raise HTTPException(409,'财务账期已变化，请重新打开')
    options=billing_period(module,uid,data.month,db,user);numbers=[item['number'] for item in options['boards']]
    number=data.period_number
    if data.board_id:
        selected=next((item for item in options['boards'] if item['id']==data.board_id),None)
        if not selected:raise HTTPException(422,'所选账期不存在，请重新选择')
        number=selected['number']
    elif data.create_period:number=max(numbers,default=0)+1
    elif number in numbers:raise HTTPException(409,'该期次已存在，请直接选择')
    if number and number>999:raise HTTPException(422,'账期编号不能超过999')
    payload=deepcopy(current.payload);payload['settlement'].update(billing_month=data.month,period_number=number)
    db.info['explicit_billing_period']=True
    append(db,module,project,payload,user);db.commit()
    return context(db,module,project)


@router.patch('/recruitment/project/{uid}/dispatch-cycle')
def save_cycle(uid:UUID,data:CycleWrite,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    from business_reference_prices import client_id
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    project=source.owner(db,'recruitment',uid)
    if client_id(project):db.query(Client).filter_by(id=client_id(project)).with_for_update().one()
    cycles.save(db,project,data.months,data.revision)
    db.commit()
    return cycles.cycle(db,project)


@router.patch('/{module}/project/{uid}/settlement')
def save_settlement(module:Module,uid:UUID,data:SettlementWrite,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    project=source.owner(db,module,uid,True);previous=record(db,module,uid)
    if previous.revision!=data.revision:raise HTTPException(409,'财务数据已更新，请重新加载')
    if module=='annotation' and context(db,module,project).get('billed_by_parent'):raise HTTPException(422,'子订单随母订单结算，请在母订单调整结算模式')
    if module=='recruitment' and project.project_subtype=='全职外派':raise HTTPException(422,'全职外派请设置付款周期')
    if data.payment_method=='sub_client' and not project.sub_client_id:raise HTTPException(422,'请先关联子客户')
    payload=deepcopy(previous.payload);payload['settlement']['payment_method']=data.payment_method
    payload['_settlement_mode_explicit']=True
    payload.setdefault('_project_settlement_choices',{})['payment_method']=data.payment_method
    append(db,module,project,payload,user);db.commit()
    return context(db,module,project)


@router.patch('/{module}/project/{uid}/notes')
def save_notes(module:Module,uid:UUID,data:NotesWrite,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    fields=data.model_fields_set-{'revision'}
    if not fields or any(getattr(data,key) is None for key in fields):raise HTTPException(422,'请选择需要保存的说明字段，清空时提交空文本')
    project=source.owner(db,module,uid,True);row=record(db,module,uid)
    if data.revision!=row.revision:raise HTTPException(409,'财务数据已更新，请重新加载后编辑说明')
    payload=deepcopy(row.payload)
    if 'explanation' in fields:payload['explanation']=data.explanation
    if 'customer_explanation' in fields:payload.setdefault('settlement',{})['customer_explanation']=data.customer_explanation
    if payload!=row.payload:append(db,module,project,payload,user)
    db.commit()
    return context(db,module,project)


@router.get('/{module}/project/{uid}/history')
def price_history(module:Module,uid:UUID,page:int=Query(1,ge=1),page_size:int=Query(10,ge=1,le=100),db=Depends(get_db),user=Depends(source.access)):
    from chat_time import api_time
    source.owner(db,module,uid)
    query=db.query(source.ProjectCustomerFinanceHistory).filter_by(module=module,project_id=uid).filter(source.ProjectCustomerFinanceHistory.after['_ledger'].as_string().is_not(None))
    total=query.count()
    rows=query.order_by(source.ProjectCustomerFinanceHistory.created_at.desc(),source.ProjectCustomerFinanceHistory.id.desc()).offset((page-1)*page_size).limit(page_size).all()
    return dict(total=total,items=[api_time(dict(id=str(row.id),revision=row.after['_ledger']['revision'],actor_name=row.actor_name,created_at=row.created_at,before=row.before.get('_ledger',{}),after=row.after['_ledger'])) for row in rows])


@router.get('/{module}/project/{uid}/payment-history')
def payment_history(module:Module,uid:UUID,page:int=Query(1,ge=1),db=Depends(get_db),user=Depends(source.access), page_size: Annotated[int, Query(ge=1, le=100)] = 10):
    from chat_time import api_time
    source.owner(db,module,uid)
    query=db.query(source.ProjectCustomerFinanceHistory).filter_by(module=module,project_id=uid).order_by(
        source.ProjectCustomerFinanceHistory.created_at.desc(),source.ProjectCustomerFinanceHistory.id.desc())
    items=[]
    for row in query:
        before,after=row.before.get('_ledger'),row.after.get('_ledger')
        if after is None:continue
        old=history_snapshot(before or {})
        new=history_snapshot(after)
        if old!=new:items.append(api_time(dict(id=str(row.id),actor_name=row.actor_name,created_at=row.created_at,before=old,after=new)))
    return dict(items=items[(page-1)*page_size:page*page_size],total=len(items))


def invoice_values(payload,mode):
    values={key:payload.get('invoice',{}).get(key) for key in ('subject_key','invoice_type','buyer_index')}
    return values


def invoice_pricing(item):
    currencies=set(item['adjusted_totals'])|set(item['totals_excl_tax'])|set(item['totals_incl_tax'])
    return dict(rates=[] if item.get('price_aggregate') else item['price_lines'],
                settlement_adjustments=item['payload'].get('settlement_adjustments',[]),
                adjusted_totals=[dict(currency=code,amount=item['adjusted_totals'].get(code),tax_prices=dict(total_excl_tax=item['totals_excl_tax'].get(code),total_incl_tax=item['totals_incl_tax'].get(code))) for code in sorted(currencies)],
                explanation='母订单按子订单汇总，母单原收费不重复计入。' if item.get('price_aggregate') else '')


def invoice_scope(db,module,uid):
    project=source.owner(db,module,uid);anchor=context(db,module,project);mode=anchor['settlement_mode']
    if module=='annotation' and anchor.get('billing_root_id')!=str(uid):
        uid=UUID(anchor['billing_root_id']);project=source.owner(db,module,uid);anchor=context(db,module,project);mode=anchor['settlement_mode']
    model=source.MODELS[module]
    query=source.project_query(db,module).outerjoin(SubClient,model.sub_client_id==SubClient.id).filter(func.coalesce(model.client_id,SubClient.parent_client_id)==UUID(anchor['client_id'])) if anchor['client_id'] else source.project_query(db,module).filter(model.id==uid)
    projects=query.order_by(model.order_no).all();saved=records(db,module,projects)
    rows=[context(db,module,item,stored=saved[item.id]) for item in projects]
    cycle=anchor.get('dispatch_cycle')
    if cycle:
        ids={i['id'] for i in (cycles.current(cycle) or {}).get('items',[])}
        rows=[item for item in rows if item['id'] in ids]
    else:rows=[item for item in rows if not item.get('billed_by_parent') and (item['id']==str(uid) if mode in ('individual','special') else item['settlement_mode']==mode and item['billing_month']==anchor['billing_month'] and (mode!='sub_client' or item['sub_client_id']==anchor['sub_client_id']))]
    items=[dict(first_billing_period=item.get('first_billing_period'),second_billing_period=item.get('second_billing_period'),id=item['id'],order_no=item['order_no'],project_name=item['project_name'],client_id=item['client_id'],sub_client_id=item['sub_client_id'],revision=item['revision'],required=item['payload']['settlement']['invoice_required'],pricing=invoice_pricing(item),totals=item['totals_incl_tax'],invoice_status=item['payload'].get('invoice',{}).get('invoice_status','unissued'),proofs=item['payload'].get('invoice',{}).get('proofs',''),**invoice_values(item['payload'],item['settlement_mode'])) for item in rows]
    total={}
    for item in items:
        if item['required']:
            for code,value in item['totals'].items():total[code]=total.get(code,Decimal(0))+Decimal(value)
    missing={code for item in rows if item['payload']['settlement']['invoice_required'] for code in item['amount_currencies'] if code not in item['totals_incl_tax']}
    return dict(dispatch_cycle=cycle,mode=mode,month=anchor['billing_month'],client_name=anchor['client_name'],items=items,pending_currencies=sorted(missing),totals={code:format(value,'.2f') for code,value in total.items() if code not in missing})


@router.get('/{module}/project/{uid}/invoice')
def invoice(module:Module,uid:UUID,db=Depends(get_db),user=Depends(source.access)):
    return invoice_scope(db,module,uid)


class InvoiceWrite(InterpretationInvoice):
    revision:int=Field(ge=0)


@router.put('/{module}/project/{uid}/invoice')
def save_invoice(module:Module,uid:UUID,data:InvoiceWrite,db=Depends(get_db),user=Depends(source.access)):
    from permission_service import user_has_permission
    if not user_has_permission(db,user.id,'projects:write'):raise HTTPException(403,'没有项目财务编辑权限')
    from statement_special_documents import validate_invoice_proofs
    validate_invoice_proofs(db,data.proofs)
    project=source.owner(db,module,uid)
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    if client_id:db.query(Client.id).filter_by(id=client_id).with_for_update().first()
    project=source.owner(db,module,uid,True);row=record(db,module,uid)
    if module=='annotation' and context(db,module,project).get('billed_by_parent'):raise HTTPException(422,'该子订单随母订单结算，请从母订单发票窗口维护')
    if row.revision!=data.revision:raise HTTPException(409,'发票已变化，请重新加载')
    from invoice_lifecycle_state import validate_legacy_transition
    validate_legacy_transition(row.payload.get('invoice',{}).get('invoice_status','unissued'),data.invoice_status)
    before=deepcopy(row.payload.get('invoice',{}))
    row.payload['invoice']=data.model_dump(mode='json',exclude={'revision'});append(db,module,project,row.payload,user)
    from invoice_settlement_units import record_project_invoice_write
    record_project_invoice_write(db,user,module,uid,project.client_id,before,{'invoice_status':data.invoice_status,'proofs':data.proofs})
    db.commit()
    return next(item for item in invoice_scope(db,module,uid)['items'] if item['id']==str(uid))


@router.get('/{module}/ledger')
def ledger(module:Literal['interpretation','annotation','recruitment','development'],client_id:UUID|None=None,only_mine:bool=True,client_manager:str='',excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer',manager_ids:list[UUID]|None=Query(None),db=Depends(get_db),user=Depends(source.access)):
    query,Model=ledger_projects(db,user,module,client_id,only_mine,client_manager,excluded_customers,manager_basis,manager_ids)
    return ledger_result(db,module,query.order_by(Model.order_no).all())


def ledger_projects(db,user,module,client_id,only_mine,client_manager,excluded_customers,manager_basis,manager_ids):
    import interpretation_customer_finance as oral
    from interpretation_models import InterpretationProject
    from sqlalchemy.orm import joinedload,selectinload
    Model=InterpretationProject if module=='interpretation' else source.MODELS[module]
    if module=='interpretation':
        query=oral.project_directions(db.query(Model)).options(joinedload(Model.sub_client).joinedload(SubClient.parent_client))
    else:
        query=source.project_query(db,module).options(selectinload(Model.sub_client).joinedload(SubClient.parent_client))
    query=query.outerjoin(SubClient,Model.sub_client_id==SubClient.id)
    if client_id:query=query.filter(func.coalesce(Model.client_id,SubClient.parent_client_id)==client_id)
    from client_primary_managers import financial_query
    query=financial_query(db,query,Model,user,only_mine=only_mine,client_manager=client_manager,manager_ids=manager_ids if isinstance(manager_ids,list) else None,manager_basis=manager_basis,excluded_customers=excluded_customers)
    return query,Model


def ledger_result(db,module,projects):
    import interpretation_customer_finance as oral
    if module=='interpretation':
        from interpretation_settlement_settings import preload_settings,preload_groups
        from business_reference_prices import client_id as project_client
        preload_settings(db,module,{project_client(p) for p in projects})
        preload_groups(db,module,{p.client_id for p in projects if not p.sub_client_id})
    if module=='annotation':
        from business_finance_hierarchy import preload
        with preload(db,projects) as saved:
            result=[context(db,module,project,stored=saved[project.id]) for project in projects]
    else:
        saved=oral.finance_records(db,projects,True)[0] if module=='interpretation' else records(db,module,projects)
        result=[oral.finance_context('project',project,True,saved.get(project.id)) if module=='interpretation' else context(db,module,project,stored=saved.get(project.id)) for project in projects]
    from client_primary_managers import attach_finance_manager_roles
    attach_finance_manager_roles(db,result)
    from interpretation_board_payments import ledger_units
    result=[row for row in result if not row.get('dispatch_cycle',{}).get('is_parent')]
    units,covered=ledger_units(db,result,module,include_individual=True)
    from finance_audit_presentation import business_units
    audit_units=business_units(result,units,covered)
    from invoice_settlement_units import present
    present(db,module,audit_units)
    return {'items':result,'units':units,'covered_project_ids':covered,'audit_units':audit_units}

@router.get('/ledger/customers/page')
def ledger_page(module:Literal['all','translation','interpretation','annotation','recruitment','development']='all',
                skip:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),
                only_mine:bool=True,client_manager:str='',excluded_customers:str='',
                manager_basis:Literal['customer','project','either']='customer',manager_ids:list[UUID]|None=Query(None),
                db=Depends(get_db),user=Depends(source.access)):
    from finance_ledger_batches import customer_batch
    return customer_batch(db,user,module,skip,limit,only_mine,client_manager,excluded_customers,manager_basis,manager_ids)


from business_document_workspace import router as document_workspace_router
router.include_router(document_workspace_router)
from business_reference_prices import install as install_reference_prices
install_reference_prices(router)
from business_quotations import install as install_quotations
install_quotations(router)
