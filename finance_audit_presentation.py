"""查账展示投影；项目、子客户及单据关联只读计算，不改动账期。"""
from collections import defaultdict
from finance_settlement_ledger import money_sum
from payment_deposit_refund import FILTER as REFUND_FILTER, LABEL as REFUND_LABEL, refund_fields, statement_member


def project(row):
    setting=(row.get('payload') or {}).get('settlement') or {}
    rates=(row.get('payload') or {}).get('rates') or []
    first=row.get('first_billing_period') or {'month':row.get('billing_month'),'number':None}
    return {key:row.get(key) for key in (
        'id','order_no','project_name','client_id','client_short_name','client_name','sub_client_id',
        'sub_client_short_name','sub_client_name','client_manager','client_manager_name','client_primary_manager_names',
        'invoice_required','invoice_status','invoice_proofs','invoice_customer_sent','page_split',
        'currency','totals_excl_tax','totals_incl_tax','calculated_totals_excl_tax','calculated_totals_incl_tax',
        'adjusted_totals','adjusted_total','adjusted_total_incl_tax','discounted_totals',
        'dispatch_cycle','billing_month','first_billing_period','second_billing_period','statement_status','project_status',
        'possible_deposit_refund','deposit_amount','prior_received','deposit_refund_board',
    )} | dict(first_billing_period=first,client_short_name=row.get('parent_client_short_name') or row.get('client_short_name'),
             payment_method=row.get('payment_method') or row.get('settlement_mode') or setting.get('payment_method') or 'individual',
             invoice_required=row.get('invoice_required',setting.get('invoice_required')),
             invoice_status=row.get('invoice_status') or (row.get('invoice') or (row.get('payload') or {}).get('invoice') or {}).get('invoice_status','unissued'),
             invoice_proofs=row.get('invoice_proofs') or (row.get('invoice') or (row.get('payload') or {}).get('invoice') or {}).get('proofs',''),
             pricing_mode=row.get('pricing_mode') or setting.get('pricing_mode') or 'metric',
             statement_required=bool(row.get('statement_required') or row.get('has_statement_required_orders') or setting.get('statement_required')),
             billing_totals=row.get('billing_totals') or {},
             word_count_filled=row.get('ledger_word_count_filled',bool(rates) and all(rate.get('quantity') is not None for rate in rates)),unit_price_filled=row.get('ledger_unit_price_filled',bool(rates) and all(rate.get('amount') is not None for rate in rates)))


def attach(units, rows, db=None):
    by_id={str(row['id']):project(row) for row in rows}
    missing={str(uid) for unit in units for uid in unit.get('ledger_root_ids',[]) if str(uid) not in by_id}
    if missing and db is not None:
        from models import TranslationProject,SubClient,Client
        from uuid import UUID
        from project_billing_periods import order_month
        from project_client_manager import manager_name_expression
        from sqlalchemy import func
        query=db.query(TranslationProject.id,TranslationProject.order_no,TranslationProject.project_name,
                       TranslationProject.sub_client_id,manager_name_expression('translation',TranslationProject.id).label('client_manager'),
                       SubClient.client_short_name.label('sub_client_short_name'),
                       func.coalesce(TranslationProject.client_id,SubClient.parent_client_id).label('client_id'),
                       Client.client_short_name).outerjoin(SubClient,SubClient.id==TranslationProject.sub_client_id).outerjoin(
                           Client,Client.id==func.coalesce(TranslationProject.client_id,SubClient.parent_client_id)).filter(TranslationProject.id.in_([UUID(uid) for uid in missing]))
        for row in query:
            value=dict(row._mapping);value.update(id=str(row.id),client_id=str(row.client_id) if row.client_id else None,
                sub_client_id=str(row.sub_client_id) if row.sub_client_id else None,first_billing_period={'month':order_month(row.order_no),'number':None})
            by_id[str(row.id)]=project(value)
    if db is not None:
        from client_primary_managers import attach_finance_manager_roles
        attach_finance_manager_roles(db,list(by_id.values()))
    for unit in units:
        members=[statement_member(by_id[str(uid)], unit.get('ledger_board_id'))
                 for uid in unit.get('ledger_root_ids',[]) if str(uid) in by_id]
        unit['audit_projects']=members
        unit['audit_requires_statement']=any(row['statement_required'] or row['payment_method']=='special' for row in members)
    return units


def business_units(rows, boards, covered):
    by_id={str(row['id']):row for row in rows}
    result=[]
    for board in boards:
        members=[by_id[uid] for uid in board['project_ids'] if uid in by_id]
        if not members:continue
        result.append({**members[0],**board,'ledger_kind':'statement','ledger_label':board['name'],
                       'ledger_board_id':board['id'],'ledger_root_ids':board['project_ids'],
                       'ledger_months':board['months'],'ledger_amounts':board['billing_totals'],
                       'items':members,'ledger_received_totals':board.get('received_totals',{}),
                       'ledger_payment_difference':board.get('payment_difference',{})})
        # 同一项目可能关联多张单据，只有实际收到全额的单据显示退定金提示。
        if not board.get('possible_deposit_refund'):
            for key in ('possible_deposit_refund','deposit_amount','prior_received'):
                result[-1].pop(key,None)
    groups=defaultdict(list)
    for row in rows:
        if row.get('billed_by_parent') or row['id'] in covered:continue
        entry=project(row);mode=entry['payment_method']
        key=(row.get('client_id'),row.get('sub_client_id'),row.get('billing_month'),mode,
             (row.get('payload') or {}).get('settlement',{}).get('period_number'),
             row['id'] if mode not in ('monthly','sub_client') else None)
        if cycle:=row.get('dispatch_cycle'):
            if cycle['is_parent']:continue
            key=(row['client_id'],cycle['parent_id'],cycle['units'][0]['key'],mode)
        groups[key].append(row)
    for key,members in groups.items():
        first=members[0];mode=key[3]
        from business_finance_payment import registration
        states=[]
        for member in members:
            state=registration(member.get('payload') or {})
            confirmation=state.get('confirmation') or {}
            payments=[item for item in state.get('payments',[]) if item.get('actual_amount') is not None]
            states.append('full' if member.get('paid_full') or confirmation.get('is_paid') and confirmation.get('payment_option')=='full' or any(item.get('stage_type')=='final' for item in payments) else 'mid' if any(item.get('stage_type')=='mid' for item in payments) else 'deposit' if confirmation.get('is_paid') or any(float(item.get('actual_amount') or 0)>0 for item in payments) else 'unpaid')
        label='已付全款' if all(value=='full' for value in states) else '部分已付款' if any(value!='unpaid' for value in states) else '未付款'
        result.append({**first,'id':'audit:'+':'.join(str(value) for value in key),
                       'ledger_kind':'merged' if first.get('dispatch_cycle') or mode in ('monthly','sub_client') else 'project',
                       'ledger_label':first.get('project_name'),'items':members,'ledger_payment_label':label,
                       'payment_status':'full' if label=='已付全款' else 'unpaid' if label=='未付款' else 'mid' if 'mid' in states else 'deposit',
                       'ledger_root_ids':[row['id'] for row in members],
                       'ledger_months':sorted({row['billing_month'] for row in members if row.get('billing_month')}),
                       'ledger_amounts':{} if mode=='special' else money_sum(row.get('billing_totals') for row in members),
                       'ledger_pending':mode=='special',
                       'ledger_received_totals':money_sum(row.get('received_totals') for row in members),
                       'ledger_payment_difference':money_sum(row.get('payment_difference') for row in members)})
        for member in members:
            if member.get('possible_deposit_refund'):
                result[-1].update(refund_fields(member))
                break
    return attach(result,rows)


def customer_page(units, skip, limit):
    customers={}
    for unit in units:
        key=unit.get('client_id') or 'unlinked:'+unit['id']
        customers.setdefault(key,[]).append(unit)
    return [unit for group in list(customers.values())[skip:skip+limit] for unit in group],len(customers)


PAYMENT_FILTERS = frozenset(('unpaid','deposit','mid','partial','full','full_mismatch','paid',REFUND_FILTER))


def payment_filters(unit):
    """查账列的多选条件使用并集，退定金和全款差额可同时命中。"""
    from decimal import Decimal
    label=unit.get('ledger_payment_label')
    payload=unit.get('payload') or {}
    state=unit.get('payment_status') or (payload.get('settlement') or {}).get('payment_status')
    state={'partial':'mid','unrecorded':'unpaid'}.get(state,state)
    if unit.get('possible_deposit_refund') or label=='已付全款':
        state='full'
    elif label=='未付款':
        state='unpaid'
    elif label=='部分已付款' and state not in ('deposit','mid'):
        state='deposit'
    elif not state:
        registration=payload.get('payment_registration') or {}
        confirmation=registration.get('confirmation') or unit.get('payment_confirmation') or {}
        stages={item.get('stage_type') for item in registration.get('payments',[]) if item.get('actual_amount') is not None}
        received=unit.get('ledger_received_totals') or unit.get('received_totals') or {}
        if unit.get('paid_full') or confirmation.get('is_paid') and confirmation.get('payment_option')=='full' or 'final' in stages:
            state='full'
        elif 'mid' in stages:
            state='mid'
        elif confirmation.get('is_paid') or 'deposit' in stages or any(Decimal(str(v or 0))>0 for v in received.values()):
            state='deposit'
        else:
            state='unpaid'
    matches={state}
    if state!='unpaid':
        matches.add('paid')
    if state in ('deposit','mid'):
        matches.add('partial')
    if state=='full':
        if unit.get('possible_deposit_refund'):
            matches.add(REFUND_FILTER)
        difference=unit.get('ledger_payment_difference') or unit.get('payment_difference') or {}
        if unit.get('payment_amount_mismatch') or any(Decimal(str(v or 0))!=0 for v in difference.values()):
            matches.add('full_mismatch')
    return matches


def filter_units(units, raw_filters='{}', sort=''):
    import json
    import re
    from fastapi import HTTPException
    from search_matching import matches_keywords
    modes={'individual':'逐笔独立结算','monthly':'多单合并结算','statement':'多单合并结算','sub_client':'子客户合并结算','special':'特殊结算'}
    prices={'fixed':'固定收费','metric':'按工作量','workload':'按工作量','aggregate':'子订单汇总'}
    try:
        filters=json.loads(raw_filters or '{}')
        if not isinstance(filters,dict) or len(filters)>20:raise ValueError()
    except (ValueError,TypeError):raise HTTPException(422,'查账字段筛选格式无效')
    if not filters and not sort:
        return units
    def money(value):return ' / '.join(f'{code} {amount}' for code,amount in sorted((value or {}).items()))
    def fields(unit):
        projects=unit.get('audit_projects',[])
        return dict(customer=unit.get('client_short_name') or next((row.get('client_short_name') for row in projects if row.get('client_short_name')),''),
            subClient=' '.join(row.get('sub_client_short_name') or row.get('sub_client_name') or '' for row in projects),
            pricing=' '.join(modes.get(row['payment_method'],row['payment_method'])+' · '+prices.get(row['pricing_mode'],row['pricing_mode']) for row in projects),
            settlement=' '.join([unit.get('ledger_label') or '',*[row.get('project_name') or '' for row in projects]]),
            amount=' '.join(money(unit.get(key)) for key in ('ledger_amounts','totals_excl_tax','totals_incl_tax')),
            paymentStatus=REFUND_LABEL if unit.get('possible_deposit_refund') else unit.get('ledger_payment_label') or unit.get('payment_status',''),
            received=money(unit.get('ledger_received_totals')),difference=money(unit.get('ledger_payment_difference')),
            manager=' '.join(name for row in projects for name in (row.get('client_primary_manager_names') or []) if name),
            period=' '.join((row.get('second_billing_period') or row.get('first_billing_period') or {}).get('month') or '' for row in projects),
            filled='工作量：'+('已填' if all(row['word_count_filled'] for row in projects) else '未填')+' 单价：'+('已填' if all(row['unit_price_filled'] for row in projects) else '未填'),
            rebate=str(unit.get('ledger_rebate') or ''),notes=' '.join(str(row.get('explanation') or '')+' '+str(row.get('customer_explanation') or '') for row in unit.get('ledger_notes',[])),
            invoice=unit.get('invoice_status',''),profit='待开发')
    values=[(unit,fields(unit)) for unit in units]
    for key,value in filters.items():
        if key not in (values[0][1] if values else fields({})):raise HTTPException(422,'查账筛选字段无效')
        if isinstance(value,dict) and value.get('op')=='is_empty':values=[pair for pair in values if not str(pair[1][key]).strip()]
        elif key=='paymentStatus' and isinstance(value,list) and value:
            if len(value)>len(PAYMENT_FILTERS) or not all(isinstance(v,str) and v in PAYMENT_FILTERS for v in value):
                raise HTTPException(422,'付款状态筛选值无效')
            selected=set(value)
            values=[pair for pair in values if selected & payment_filters(pair[0])]
        elif value not in ('',None,[]):
            if not isinstance(value,(str,int,float)):raise HTTPException(422,'查账筛选值无效')
            search=REFUND_LABEL if key=='paymentStatus' and value==REFUND_FILTER else str(value)
            values=[pair for pair in values if matches_keywords(str(pair[1][key]),search)]
    if sort:
        key,_,direction=sort.partition(':')
        if key not in fields({}) or direction not in ('ascending','descending'):raise HTTPException(422,'查账排序字段无效')
        def natural(value):return tuple((1,float(part)) if re.fullmatch(r'-?\d+(?:\.\d+)?',part) else (0,part.casefold()) for part in re.split(r'(-?\d+(?:\.\d+)?)',str(value)))
        values.sort(key=lambda pair:natural(pair[1][key]),reverse=direction=='descending')
    return [unit for unit,_ in values]


def payment_counts(units):
    """按结算单元分类，各分类内客户和项目分别去重。"""
    from decimal import Decimal
    groups={key:dict(clients=set(),projects=set(),units=set()) for key in ('total','paid','partial','full_difference',REFUND_FILTER,'unpaid')}
    for unit in units:
        label=unit.get('ledger_payment_label')
        status=unit.get('payment_status') or (unit.get('payload') or {}).get('settlement',{}).get('payment_status')
        full=label=='已付全款' if label else status=='full' or bool(unit.get('paid_full'))
        paid=label!='未付款' if label else full or status in ('deposit','mid','partial') or any(Decimal(str(value or 0))>0 for value in (unit.get('ledger_received_totals') or unit.get('received_totals') or {}).values())
        keys=['total','paid' if paid else 'unpaid']
        if paid and not full:keys.append('partial')
        if full and unit.get('possible_deposit_refund'):keys.append(REFUND_FILTER)
        difference=unit.get('ledger_payment_difference') or unit.get('payment_difference') or {}
        if full and any(Decimal(str(value or 0))!=0 for value in difference.values()):keys.append('full_difference')
        for key in keys:
            group=groups[key]
            if unit.get('client_id'):group['clients'].add(str(unit['client_id']))
            group['projects'].update(str(value) for value in unit.get('ledger_root_ids',[]))
            group['units'].add(str(unit['id']))
    return {key:dict(client_count=len(group['clients']),project_count=len(group['projects']),unit_count=len(group['units'])) for key,group in groups.items()}
