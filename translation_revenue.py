"""客户营收：复用项目计价树，只读统计，不修改客户或项目计费口径。"""
import json
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import BoundedSemaphore
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import func, inspect, or_, select

import crud
import translation_customer_finance as finance
from annotation_progress_time import business_now, business_datetime
from database import get_db
from finance_manager_scope import manager_fields
from models import TranslationProject, Client, SubClient
from routers.auth import get_current_user, require_module_access
from search_matching import matches_keywords
from revenue_payment_status import payment_state,matches_payment,board_payment_states
from translation_document_requirements import load_order_pricing_modes, attach as attach_documents

router = APIRouter(prefix='/translation-revenue', tags=['客户营收统计'])
ZERO = Decimal('0')
FIELDS = {'billing': 'billing_totals', 'excl': 'totals_excl_tax', 'incl': 'totals_incl_tax'}
AMOUNT_LABELS = {'billing_totals': '计费金额', 'totals_excl_tax': '不含税金额', 'totals_incl_tax': '含税金额'}
AMOUNT_SHORTCUT_RANGES = (
    (50000, None), (10000, 50000), (5000, 10000), (1000, 5000),
    (500, 1000), (100, 500), (1, 100),
)
PROJECT_TYPES = ('translation', 'interpretation', 'annotation', 'recruitment', 'development')


def money(value):
    return str(value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def start_of(day, period):
    if period=='all':return date.min
    if period == 'week':
        return day - timedelta(days=day.weekday())
    if period == 'year':
        return date(day.year, 1, 1)
    return date(day.year, ((day.month - 1) // 3 * 3 + 1) if period == 'quarter' else day.month, 1)


def shift(start, period, count):
    if period=='all':return date.max
    if period == 'week':
        return start + timedelta(weeks=count)
    months = start.year * 12 + start.month - 1 + count * {'month': 1, 'quarter': 3, 'year': 12}[period]
    year, month = divmod(months, 12)
    return date(year, month + 1, 1)


def previous_year(start, period):
    if period=='all':return None
    if period == 'week':
        year, week, _ = start.isocalendar()
        try:
            return date.fromisocalendar(year - 1, week, 1)
        except ValueError:
            return None  # 第53周不冒充上年的第52周。
    return start.replace(year=start.year - 1)


def bounds(start, period):
    if start is None:
        return None
    if period=='all':return {'start':date.min.isoformat(),'end':date.max.isoformat(),'label':'历史全部'}
    end = shift(start, period, 1)
    if period == 'week':
        year, week, _ = start.isocalendar()
        label = f'{year}年第{week}周'
    elif period == 'quarter':
        label = f'{start.year}年第{(start.month - 1) // 3 + 1}季度'
    else:
        label = start.strftime('%Y年%m月' if period == 'month' else '%Y年')
    return {'start': start.isoformat(), 'end': (end - timedelta(days=1)).isoformat(), 'label': label}


def order_date(project):
    match = re.match(r'^(?:TP|IP|AP|HP|DP)-(\d{8}|\d{6})-', (project.order_no or '').strip().upper())
    if match:
        digits = match[1] if len(match[1]) == 8 else '20' + match[1]
        try:
            return date(int(digits[:4]), int(digits[4:6]), int(digits[6:])), False
        except ValueError:
            pass
    fallback = (project.customer_reception_time if hasattr(project, 'customer_reception_time') else
                project.customer_confirmation_time or project.customer_consultation_time or project.created_at)
    if fallback:
        return business_datetime(fallback).date(), True
    return None, False


def comparison(current, baseline):
    if baseline is None:
        return {'amount': None, 'difference': None, 'rate': None, 'state': 'unavailable'}
    delta = current - baseline
    return {'amount': money(baseline), 'difference': money(delta),
            'rate': money(delta / abs(baseline) * 100) if baseline else None,
            'state': 'normal' if baseline else 'zero' if not current else 'new'}


def client_modes(raw):
    try:
        values = json.loads(raw or '{}')
        if not isinstance(values, dict) or len(values) > 2000:
            raise ValueError()
        return {str(UUID(key)): value for key, value in values.items()
                if value in FIELDS} if all(value in FIELDS for value in values.values()) else invalid_modes()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, '客户统计口径无效')


def invalid_modes():
    raise HTTPException(422, '请选择有效的客户统计口径')


def aggregate_periods(entries, starts, period, currency, modes, *, details_start=None):
    result = {start: {} for start in starts if start is not None}
    for entry in entries:
        start = start_of(entry['day'], period)
        group_by_customer = result.get(start)
        if group_by_customer is None:
            continue
        group = group_by_customer.setdefault(entry['key'], {'amount': ZERO, 'projects': 0, 'missing': 0})
        field = FIELDS[modes.get(entry['client_id'], 'billing')]
        values = entry[field]
        if currency in values:
            group['amount'] += Decimal(str(values[currency]))
            group['projects'] += 1
            group['client_id'] = entry['client_id']
            if entry.get('module'):
                group.setdefault('amount_modules', set()).add(entry['module'])
        missing_orders = entry.get('missing_orders')
        if missing_orders is not None:
            is_missing = bool(missing_orders)
        else:
            is_missing = not values or field in entry.get('incomplete_fields', [])
        group['visible'] = group.get('visible') or is_missing or currency in values or (
            missing_orders == [] and (
                currency in entry.get('priced_currencies', ())
                or any(currency in entry[amount_field] for amount_field in FIELDS.values())
            )
        )
        if is_missing:
            group['missing'] += 1
            if start == details_start:
                details = missing_orders or ([{
                    'order_no': entry.get('order_no'), 'project_name': entry.get('project_name'),
                    'reasons': [f'{AMOUNT_LABELS[field]}待补'],
                }] if entry.get('order_no') else [])
                group.setdefault('missing_orders', []).extend(details)
                group.setdefault('missing_order_groups', []).extend(entry.get('missing_order_groups') or [dict(item,id=f"{entry.get('id','order')}:{index}") for index,item in enumerate(details)])
    return result


def _amount_scope(group, focus=None):
    """只记录实际参与该币种金额的来源，便于前端按客户和项目类型显示。"""
    clients, modules = set(), set()
    for key, row in (group or {}).items():
        if row['projects'] and (focus is None or key == focus):
            clients.add(row['client_id'])
            modules.update(row.get('amount_modules', ()))
    return {'client_id': next(iter(clients)) if len(clients) == 1 else None,
            'amount_modules': sorted(modules)}


def amount_in_range(amount, minimum, maximum):
    return (minimum is None or amount >= minimum) and (maximum is None or amount <= maximum)


def tax_breakdown(entries, keys, start, end, currency):
    """复用已取回的财务金额；双税价不再查询项目或完整趋势。"""
    orders=[];groups={}
    for index,entry in enumerate(entries):
        if entry['key'] not in keys or not start<=entry['day']<end:continue
        known=set().union(*(set(entry.get(field,{}) or {}) for field in FIELDS.values()))
        if known and currency not in known:continue
        order=dict(id=entry.get('id') or f"{entry.get('module','project')}:{index}",module=entry.get('module'),
                   client_id=entry['client_id'],client_name=entry['client_name'],client_short_name=entry['client_short_name'],
                   order_no=entry.get('order_no') or '未登记订单号',project_name=entry.get('project_name') or '-',
                   order_date=entry['day'].isoformat() if entry['day']!=date.min else None)
        for basis in ('incl_tax','excl_tax'):
            field='totals_'+basis;values=entry.get(field) or {}
            amounts={currency:money(Decimal(str(values[currency])))} if currency in values else {}
            complete=bool(amounts) and field not in entry.get('incomplete_fields',[])
            order['amounts_'+basis]=amounts;order['amount_complete_'+basis]=complete
            item=groups.setdefault((entry['key'],basis),dict(total=ZERO,complete_total=ZERO,priced=0,complete=0))
            if amounts:
                value=Decimal(amounts[currency]);item['total']+=value;item['priced']+=1
                if complete:item['complete_total']+=value;item['complete']+=1
        orders.append(order)
    def amount_row(items):
        total=sum((item['total'] for item in items),ZERO)
        complete=sum(item['complete'] for item in items);priced=sum(item['priced'] for item in items)
        complete_total=sum((item['complete_total'] for item in items),ZERO)
        return [dict(currency=currency,total_amount=money(total),average_amount=money(complete_total/complete) if complete else None,
                     complete_order_count=complete,priced_order_count=priced)] if priced else []
    summaries={basis:{'amounts':amount_row([item for (key,tax),item in groups.items() if tax==basis])} for basis in ('incl_tax','excl_tax')}
    clients={key:{basis:amount_row([groups[(key,basis)]]) if (key,basis) in groups else [] for basis in ('incl_tax','excl_tax')} for key in keys}
    return orders,summaries,clients


def project_type_totals(entries, start, end, currency, modes):
    summaries = {module: {'clients': set(), 'billed_clients': set(), 'orders': 0, 'amount': ZERO} for module in PROJECT_TYPES}
    for entry in entries:
        if not start <= entry['day'] < end:
            continue
        summary = summaries[entry['module']]
        summary['orders'] += 1
        client = entry['client_id']
        if client:
            summary['clients'].add(client)
        field = FIELDS[modes.get(client, 'billing')]
        if currency in entry[field]:
            summary['billed_clients'].add(client)
        summary['amount'] += Decimal(str(entry[field].get(currency, ZERO)))
    return [{'module': module, 'customers': len(summary['clients']), 'orders': summary['orders'],
             **({'client_id': next(iter(summary['billed_clients']))} if len(summary['billed_clients']) == 1 else {}),
             'amount': money(summary['amount'])} for module, summary in summaries.items()]


def report(entries, period, anchor, currency='CNY', modes=None, keyword='', rank_min=None,
           rank_max=None, amount_min=None, amount_max=None, focus_client=None, skip=0, limit=20, include_trend=True, include_ranking=True, include_tax=True, include_customer_charts=True, include_amount_charts=True):
    modes = modes or {}
    start = start_of(anchor, period)
    timeline_starts = [shift(start, period, offset) for offset in range(-11, 1)] if period!='all' and include_trend else [start]
    comparisons = [(point, shift(point, period, -1), previous_year(point, period)) for point in timeline_starts] if period!='all' else [(start,None,None)]
    starts = comparisons[-1]
    report_starts = {point for comparison_dates in comparisons for point in comparison_dates}
    by_period = aggregate_periods(entries, report_starts, period, currency, modes, details_start=start if include_ranking else None)
    groups = [by_period.get(point) for point in starts]
    all_clients = {entry['key']: entry for entry in entries}
    keys = set(groups[0] or {})

    def value(group, key=None):
        if group is None:
            return None
        if key is not None:
            return group.get(key, {}).get('amount', ZERO)
        return sum((row['amount'] for row in group.values()), ZERO)

    rows = []
    for key in keys:
        entry = all_clients[key]
        current = value(groups[0], key)
        metrics = groups[0].get(key, {})
        if not metrics.get('visible'):
            continue  # 排名仅包括本期该币种的项目，不把上期或历史客户混入。
        rows.append({'key': key, 'client_id': entry['client_id'], 'client_name': entry['client_name'],
                     'amount_modules': sorted(metrics.get('amount_modules', ())),
                     'client_short_name': entry['client_short_name'], 'amount': money(current),
                     'projects': metrics.get('projects', 0), 'missing': metrics.get('missing', 0),
                     'basis': modes.get(entry['client_id'], 'billing'),
                     'mom': comparison(current, value(groups[1], key)), 'yoy': comparison(current, value(groups[2], key))})
    rows.sort(key=lambda row: (-Decimal(row['amount']), row['client_name'], row['key']))
    for index, row in enumerate(rows, 1):
        row['rank'] = index
    ranked_count = len(rows)
    matching_rows = [(row, Decimal(row['amount'])) for row in rows
                     if matches_keywords(' '.join([row['client_name'], row['client_short_name']]), keyword)]
    amount_shortcuts = [
        {'min': minimum, 'max': maximum,
         'customers': sum(amount_in_range(amount, minimum, maximum) for _, amount in matching_rows)}
        for minimum, maximum in AMOUNT_SHORTCUT_RANGES
    ]
    rows = [row for row, amount in matching_rows if (rank_min is None or row['rank'] >= rank_min)
            and (rank_max is None or row['rank'] <= rank_max)
            and amount_in_range(amount, amount_min, amount_max)]
    page = rows[skip:skip + limit]
    tax_orders,tax_summaries,tax_clients=tax_breakdown(entries,{row['key'] for row in rows},start,shift(start,period,1),currency) if include_tax or include_amount_charts else ([],{}, {})
    for row in rows:
        for basis,amounts in tax_clients.get(row['key'],{}).items():row['amounts_'+basis]=amounts
    for row in page if include_ranking else []:
        row['missing_orders'] = sorted(groups[0].get(row['key'], {}).get('missing_orders', []),
                                       key=lambda item: item['order_no'])
        row['missing_order_groups'] = sorted(groups[0].get(row['key'], {}).get('missing_order_groups', []),key=lambda item:item.get('order_no') or '')
    timeline = []
    for point, previous, last_year in comparisons if include_trend else []:
        current_group = by_period[point]
        current = value(current_group, focus_client)
        timeline.append({**bounds(point, period), 'amount': money(current), **_amount_scope(current_group, focus_client),
                         'mom': comparison(current, value(by_period.get(previous), focus_client)),
                         'yoy': comparison(current, value(by_period.get(last_year), focus_client)),
                         'missing': sum(row['missing'] for key, row in current_group.items() if focus_client is None or key == focus_client)})
    overall = value(groups[0])
    period_bounds=bounds(start,period)
    if period=='all':
        days=[entry['day'] for entry in entries if entry['day']!=date.min]
        period_bounds={**period_bounds,'start':min(days).isoformat() if days else anchor.isoformat(),'end':max(days).isoformat() if days else anchor.isoformat()}
        for point in timeline:point.update(period_bounds)
    return {'period': period_bounds, 'previous': bounds(starts[1], period), 'last_year': bounds(starts[2], period),
            'currency': currency, 'overall': {'amount': money(overall), **_amount_scope(groups[0]),
            'mom': {**comparison(overall, value(groups[1])), **_amount_scope(groups[1])},
            'yoy': {**comparison(overall, value(groups[2])), **_amount_scope(groups[2])},
            'customers': sum(row['projects'] > 0 for row in groups[0].values()),
            'missing': sum(row['missing'] for row in groups[0].values())},
            'items': page if include_ranking else [], 'distribution_rows':rows if include_ranking or include_customer_charts or include_amount_charts else [], 'total': len(rows), 'ranked_customers': ranked_count,
            'tax_orders':tax_orders if include_tax else [],'tax_summaries':tax_summaries if include_tax else {},
            'ranking_included':include_ranking,'tax_included':include_tax,'customer_charts_included':include_customer_charts,'amount_charts_included':include_amount_charts,
            'amount_shortcuts': amount_shortcuts, 'amount_shortcut_total': len(matching_rows),
            'filtered_amount': money(sum((Decimal(row['amount']) for row in rows), ZERO)),
            'filtered_amount_scope': _amount_scope({row['key']: row for row in rows}),
            'timeline': timeline, 'trend_included':include_trend, 'focus_client': focus_client,
            'client_options': [{'key': key, 'id': item['client_id'], 'name': item['client_name']} for key, item in sorted(all_clients.items(), key=lambda pair: (pair[1]['client_name'], pair[0]))]}


def scope_detail(query, client_column, order_column, detail_key):
    if detail_key is None:
        return query
    key, unlinked = detail_key
    if unlinked:
        return query.filter(client_column.is_(None), order_column == key)
    return query.filter(client_column == key)


def other_project_query(db, module, client_id, fields, detail_key=None):
    from interpretation_models import InterpretationProject
    from project_customer_finance import MODELS
    from project_client_manager import manager_ids_expression

    model = InterpretationProject if module == 'interpretation' else MODELS[module]
    if not inspect(db.connection()).has_table(model.__tablename__):
        return model, None
    query = db.query(model).outerjoin(SubClient, model.sub_client_id == SubClient.id).outerjoin(
        Client, func.coalesce(model.client_id, SubClient.parent_client_id) == Client.id)
    if module == 'annotation':
        # 子订单会复制母订单价格，按母订单统计，避免重复计入。
        query = query.filter(model.parent_project_id.is_(None))
    if client_id:
        query = query.filter(Client.id == client_id)
    if fields and 'finance_excluded_customers' in fields:
        from finance_customer_exclusion import exclude_customers
        query=exclude_customers(query,model,fields['finance_excluded_customers']['value'])
    def registered_condition(spec):
        ids=[UUID(value) for value in (spec.get('ids') or ([spec['id']] if spec.get('id') else []))]
        if hasattr(model,'client_manager_id'):
            if ids:return model.client_manager_id.in_(ids)
            from models import AppUser
            from search_matching import keyword_any
            return model.client_manager_id.in_(select(AppUser.id).where(or_(*[keyword_any([AppUser.full_name,AppUser.username],name) for name in spec['names']])))
        return manager_ids_expression(module,model.id,ids)
    if fields and 'finance_manager_either' in fields:
        from client_primary_managers import scope_condition
        value=fields['finance_manager_either']['value']
        query=query.filter(or_(scope_condition(model,value['scope']),registered_condition(value['project'])))
    elif fields and 'finance_primary_scope' in fields:
        from client_primary_managers import scope_condition
        query=query.filter(scope_condition(model,fields['finance_primary_scope']['value']))
    elif fields and 'finance_manager_ids' in fields:
        query=query.filter(registered_condition(fields['finance_manager_ids']['value']))
    return model, scope_detail(query, Client.id, model.id, detail_key)


def converted_revenue_entries(entries,rates):
    from currency_settings import convert_to_cny
    return [{**entry,**{field:({'CNY':str(convert_to_cny(entry[field],rates))} if entry[field] else {})
                       for field in FIELDS.values()},'priced_currencies':['CNY']} for entry in entries]


@contextmanager
def project_amount_cache(db):
    """只在一次统计请求内复用项目金额，不跨请求缓存或更改财务资料。"""
    key='revenue_project_amount_cache'
    previous=db.info.get(key)
    db.info[key]={}
    try:yield
    finally:
        if previous is None:db.info.pop(key,None)
        else:db.info[key]=previous


def context_amounts(value):
    # 主表已确定的项目金额是营收依据，不再验证收费明细完整性。
    return {field:value.get(field) or {} for field in FIELDS.values()}


def other_amounts(module, project, record):
    if module == 'interpretation':
        import interpretation_customer_finance as oral
        payload = record.payload if record else {}
        totals = oral.calculate(payload)
        result = {field: totals[field] for field in ('totals_excl_tax', 'totals_incl_tax')}
        result['billing_totals'] = oral.billing_totals(payload, totals)
        return result

    if record and (getattr(record,'revision',0)>0 or getattr(record,'has_finance_children',False)):
        from sqlalchemy.orm import object_session
        from business_finance import context
        value=context(object_session(project),module,project,stored=record,amounts_only=True)
        return context_amounts(value)
    from project_customer_finance import totals
    if module == 'development':
        return dict(totals_excl_tax={}, totals_incl_tax={}, billing_totals={})
    amounts = totals(module, [project])
    if module == 'recruitment':
        legacy = {project.service_fee_currency or 'CNY': project.service_fee_amount} if project.service_fee_amount is not None else {}
    else:
        # 标注历史单价没有已确认工作量，只有已登记的总价可计入。
        legacy = {}
    excl, incl = amounts['totals_excl_tax'], amounts['totals_incl_tax']
    result = {'totals_excl_tax': excl, 'totals_incl_tax': incl, 'billing_totals': {**legacy, **incl, **excl}}
    return result


def other_entries(db, module, client_id, fields, earliest, end, detail_key=None,include_undated=False,payment_status='all',date_windows=None):
    from interpretation_customer_finance import finance_records, ready
    from project_customer_finance import project_query

    model, query = other_project_query(db, module, client_id, fields, detail_key)
    if query is None:
        return [], 0, 0
    from sqlalchemy import null
    confirmed = null().label('customer_confirmation_time') if module == 'development' else model.customer_confirmation_time
    candidates = query.with_entities(model.id, model.order_no, confirmed,
                                     model.customer_consultation_time, model.created_at)
    dates = {}
    missing_date = fallback_date = 0
    for project in candidates:
        day, fallback = order_date(project)
        if day is None:
            missing_date += 1
            if include_undated:dates[project.id]=date.min
        elif earliest <= day < end and (not date_windows or any(left<=day<right for left,right in date_windows)):
            dates[project.id] = day
            fallback_date += int(fallback)
    entries = []
    if not dates:
        return entries, missing_date, fallback_date
    if module == 'interpretation':
        details = db.query(model).options(joinedload(model.client),
                                          joinedload(model.sub_client).joinedload(SubClient.parent_client))
    else:
        details = project_query(db, module).options(selectinload(model.sub_client).joinedload(SubClient.parent_client))
    load_client = joinedload if module == 'interpretation' else selectinload
    details = details.options(load_client(model.client).lazyload('*'),
                              load_client(model.sub_client).joinedload(SubClient.parent_client).lazyload('*'))
    project_ids = list(dates)
    for offset in range(0, len(project_ids), 2000):
        selected = details.filter(model.id.in_(project_ids[offset:offset + 2000])).all()
        from statement_subject_sync import preload as preload_subjects
        preload_subjects(db, {project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
                              for project in selected})
        from contextlib import nullcontext
        from business_finance_hierarchy import preload as preload_hierarchy
        with preload_hierarchy(db,selected) if module=='annotation' else nullcontext(None) as hierarchy_records:
            if module=='interpretation':records,_=finance_records(db,selected,ready(db))
            else:
                from business_finance import records as business_records
                records=hierarchy_records or business_records(db,module,selected)
                if module=='annotation':
                    parents={uid for uid, in db.query(model.parent_project_id).filter(model.parent_project_id.in_([project.id for project in selected])).distinct()}
                    for uid in parents:records[uid].has_finance_children=True
            contexts={}
            if payment_status!='all':
                from business_finance import context as business_context
                import interpretation_customer_finance as oral
                contexts={str(project.id):oral.finance_context('project',project,True,records.get(project.id)) if module=='interpretation' else business_context(db,module,project,stored=records[project.id],amounts_only=True) for project in selected}
                refund_ids=set()
                paid_by_board=board_payment_states(db,list(contexts.values()),module,refund_ids=refund_ids)
            for project in selected:
                if payment_status!='all':
                    value=contexts[str(project.id)]
                    state=paid_by_board.get(str(project.id),payment_state(value['payload'],value.get('received_totals')))
                    refund=str(project.id) in refund_ids if str(project.id) in paid_by_board else value.get('possible_deposit_refund')
                    if not matches_payment(state,payment_status,refund=refund):continue
                client = project.client or (project.sub_client.parent_client if project.sub_client else None)
                uid = str(client.id) if client else None
                record = records.get(project.id)
                value=contexts.get(str(project.id)) if module!='interpretation' else None
                if module!='interpretation' and (getattr(record,'revision',0)>0 or getattr(record,'has_finance_children',False) or getattr(project,'parent_project_id',None)):
                    from business_finance import context as business_context
                    value=value or business_context(db,module,project,stored=record,amounts_only=True)
                    if value.get('billed_by_parent'):continue
                settlement = (getattr(record, 'payload', None) or {}).get('settlement') or {}
                special = (value or {}).get('settlement_mode') == 'special' or settlement.get('payment_method') == 'special'
                entry = dict(special=special,id=f'{module}:{project.id}',key=uid or 'unlinked:' + str(project.id), client_id=uid, module=module,
                                    client_name=(client.client_name or client.client_short_name) if client else '未关联客户',
                                    client_short_name=(client.client_short_name or '') if client else '',
                                    day=dates[project.id], order_no=project.order_no or '未登记订单号', project_name=project.project_name,
                                    **(context_amounts(value) if value is not None else other_amounts(module, project, record)))
                if detail_key is not None:
                    entry['order_details'] = [{
                        **{name: entry[name] for name in ('order_no', 'project_name', *FIELDS.values())},
                        'id': f'{module}:{project.id}', 'module': module, 'depth': 0,
                        'prices': other_unit_prices(module, project, record),
                    }]
                entries.append(entry)
    return entries, missing_date, fallback_date


def has_unit_price(price):
    tax = price.get('tax_prices') or {}
    return any(value is not None and value != '' for value in (
        price.get('amount'), tax.get('unit_price_excl_tax'), tax.get('unit_price_incl_tax'),
    ))


_extra_reader = BoundedSemaphore(1)


@contextmanager
def other_modules(db, project_type, **filters):
    """全部项目首屏允许一条额外只读连接。繁忙、外部事务或单模块查询沿用串行。"""
    from database import engine, SessionLocal
    from sqlalchemy import text

    def collect(session):
        return [other_entries(session, module, **filters) for module in PROJECT_TYPES[1:]
                if project_type in ('all', module)]

    def read_only():
        with SessionLocal() as reader:
            reader.execute(text('SET TRANSACTION READ ONLY'))
            return collect(reader)

    if (project_type != 'all' or filters['detail_key'] is not None
            or filters['payment_status'] != 'all' or db.get_bind() is not engine
            or engine.dialect.name != 'postgresql' or db.new or db.dirty or db.deleted
            or db.in_nested_transaction() or not hasattr(engine.pool, 'checkedout')
            or engine.pool.checkedout() >= engine.pool.size() - 1
            or not _extra_reader.acquire(blocking=False)):
        yield lambda: collect(db)
        return
    try:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix='revenue') as pool:
            task = pool.submit(copy_context().run, read_only)
            yield task.result
    finally:
        _extra_reader.release()


def order_unit_price(price):
    tax = price.get('tax_prices') or {}
    return {
        'label': price.get('language_pair') or price.get('language_display'),
        'currency': price.get('currency') or 'CNY',
        'excl': tax.get('unit_price_excl_tax'),
        'incl': tax.get('unit_price_incl_tax'),
        'legacy': price.get('amount') if not any(tax.get(key) is not None for key in (
            'unit_price_excl_tax', 'unit_price_incl_tax',
        )) else None,
        'unit': price.get('unit') or price.get('quantity_metric') or price.get('metric'),
        'unit_size': price.get('unit_size') or '1',
    }


def other_unit_prices(module, project, record):
    if module!='interpretation' and record and getattr(record,'revision',0)>0:
        from business_finance import normalized
        prices=normalized(module,project,record.payload)['rates']
    elif module == 'interpretation':
        from interpretation_customer_finance import settlement
        payload = record.payload if record else {}
        prices = payload.get('rates', []) if settlement(payload).pricing_mode != 'fixed' else []
    elif module == 'annotation':
        from project_customer_finance import prices as annotation_prices
        prices = annotation_prices(project)
    else:
        prices = [{'tax_prices': project.tax_prices, 'currency': project.service_fee_currency}]
    return [order_unit_price(price) for price in prices if has_unit_price(price)]


def translation_order_details(node, depth=0):
    own = node.get('page_split_own') or node
    yield {
        **{name: node[name] for name in ('id', 'order_no', 'project_name')},
        **{name: own[name] for name in FIELDS.values()},
        **({'page_split':node['page_split']} if node.get('page_split') else {}),
        'module': 'translation', 'depth': depth, 'pricing_mode': node['pricing_mode'],
        'prices': [order_unit_price(price) for price in node['prices'] if has_unit_price(price)],
    }
    for child in node['children']:
        yield from translation_order_details(child, depth + 1)


def translation_priced_currencies(node):
    for price in node['prices']:
        if has_unit_price(price):
            yield price['currency']
    for child in node['children']:
        yield from translation_priced_currencies(child)


def translation_missing_orders(node, field):
    if node.get('page_split_own') and node['children']:
        own = {**node, **node['page_split_own'], 'children':[]}
        return [item for part in [own, *node['children']] for item in translation_missing_orders(part, field)]
    tax = node.get('effective_billing_tax_mode') if field == 'billing_totals' else field.removeprefix('totals_')
    amount_field = 'totals_' + tax if tax in ('incl_tax', 'excl_tax') else field
    amount_label = AMOUNT_LABELS[amount_field]
    prices = node['prices']
    override = node.get('total_adjustment') or {}
    if tax in override and {price['currency'] for price in prices} <= {override['currency']}:
        return []
    if not node.get('direct_pricing') and node['children']:
        return [item for child in node['children'] for item in translation_missing_orders(child, field)]
    if node.get(field) and not (field == 'billing_totals' and node.get('billing_tax_pending')):
        return []
    if node['pricing_mode'] == 'fixed':
        reasons = [f'固定收费的{amount_label}未填写']
    else:
        reasons = []
        if not any(has_unit_price(price) for price in prices) and node.get('amount') is None:
            reasons.append('未填写单价')
        if not any(price.get('quantity') is not None for price in prices) and finance.matches_missing_fields(node, word_count=True):
            reasons.append('缺少计价所需工作量')
        if not reasons:
            return []
    return [{'order_no':node['order_no'] or '未登记订单号', 'project_name':node['project_name'], 'reasons':reasons}]


def translation_missing_order_groups(node, missing):
    """待补母单及其原始层级；补齐的兄弟订单也可展开核对，不重复计入待补数。"""
    if not missing:return []
    reasons={item['order_no']:item['reasons'] for item in missing}
    def build(current):
        children=[build(child) for child in current.get('children',[])]
        own=reasons.get(current.get('order_no') or '未登记订单号',[])
        return {'id':current['id'],'order_no':current.get('order_no'),'project_name':current.get('project_name'),
                'reasons':own,'has_pending':bool(own) or any(child['has_pending'] for child in children),'children':children}
    return [build(node)]


def translation_tax_incomplete(node, field):
    if not node.get(field):return True
    tax=field.removeprefix('totals_')
    if tax in (node.get('total_adjustment') or {}):return False
    return not node.get('direct_pricing') and any(translation_tax_incomplete(child,field) for child in node.get('children',[]))


@router.get('', dependencies=[Depends(require_module_access('projects:read', 'projects:write'))])
def revenue(period: Literal['week', 'month', 'quarter', 'year', 'all'] = 'month', anchor: date | None = None,
            currency: str = Query('CNY', pattern=r'^(?:[A-Z]{3}|SUMMARY)$'), client_basis: str = Query('{}', max_length=100000),
            keyword: str = Query('', max_length=300), rank_min: int | None = Query(None, ge=1),
            rank_max: int | None = Query(None, ge=1), amount_min: Decimal | None = Query(None, allow_inf_nan=False),
            amount_max: Decimal | None = Query(None, allow_inf_nan=False),
            focus_client: str | None = Query(None, max_length=100), skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
            manager_ids: list[UUID] | None = Query(None, max_length=2000), only_mine: bool = False,
            client_id: UUID | None = None, db: Session = Depends(get_db), user=Depends(get_current_user),
            project_type: Literal['all', 'translation', 'interpretation', 'annotation', 'recruitment', 'development'] = 'translation',
            detail_client: Annotated[str, Query(max_length=50)] = '',
            payment_status: Literal['all','paid','full','unpaid','full_deposit_refund'] = 'all', include_trend: bool = True, include_ranking:bool=True,include_tax:bool=True,include_customer_charts:bool=True,include_amount_charts:bool=True,excluded_customers:str='',manager_basis:Literal['customer','project','either']='customer'):
    anchor = anchor or business_now().date()
    if not 2000 <= anchor.year <= 2100:
        raise HTTPException(422, '统计年份须为2000至2100年')
    if rank_min is not None and rank_max is not None and rank_min > rank_max:
        rank_min, rank_max = rank_max, rank_min
    if amount_min is not None and amount_max is not None and amount_min > amount_max:
        amount_min, amount_max = amount_max, amount_min
    client_modes(client_basis)  # 保留旧接口参数格式校验，不采用旧统计口径。
    modes = {}  # 特殊结算采用有效单据实际金额，其余采用财务主表项目金额，旧版客户税价选择不再改变营收。
    detail_key = None
    if detail_client:
        unlinked = detail_client.startswith('unlinked:')
        try:
            detail_key = (UUID(detail_client.removeprefix('unlinked:')), unlinked)
        except ValueError:
            raise HTTPException(422, '客户标识无效')
    fields = manager_fields(db, user, manager_ids, only_mine,basis=manager_basis,excluded_customers=excluded_customers)
    query = db.query(TranslationProject).outerjoin(Client, TranslationProject.client_id == Client.id).outerjoin(
        SubClient, TranslationProject.sub_client_id == SubClient.id).filter(TranslationProject.annotation_migrated_at.is_(None))
    query = crud._apply_translation_project_filters(query, field_filters=fields)
    client_column = func.coalesce(TranslationProject.client_id, SubClient.parent_client_id)
    if client_id:
        query = query.filter(client_column == client_id)
    query = scope_detail(query, client_column, TranslationProject.id, detail_key)
    start = start_of(anchor, period)
    earliest = date.min if period=='all' else previous_year(shift(start, period, -11), period)
    if earliest is None:
        earliest = shift(start, period, -65)
    if detail_key is not None:
        earliest = start
    end = shift(start, period, 1)
    date_windows=None
    if not include_trend and period!='all' and detail_key is None:
        points={start,shift(start,period,-1),previous_year(start,period)}-{None}
        date_windows=[(point,shift(point,period,1)) for point in sorted(points)]
        earliest=min(points)
    dates = {}
    missing_date = fallback_date = 0
    if project_type in ('all', 'translation'):
        candidates = query.with_entities(TranslationProject.id, TranslationProject.order_no,
                                         TranslationProject.customer_reception_time)
        for project in candidates:
            day, fallback = order_date(project)
            if day is None:
                missing_date += 1
                if period=='all':dates[project.id]=date.min
            elif earliest <= day < end and (not date_windows or any(left<=day<right for left,right in date_windows)):
                dates[project.id] = day
                fallback_date += int(fallback)
    from translation_page_payments import invoice_page_scope
    projects_query = db.query(TranslationProject).options(*crud.translation_finance_loaders(),
        joinedload(TranslationProject.sub_client).joinedload(SubClient.parent_client)
        .load_only(Client.id,Client.client_name,Client.client_short_name).lazyload('*'))
    entries = []
    currencies = {'CNY'}

    project_ids = list(dates)
    with other_modules(db, project_type, client_id=client_id, fields=fields, earliest=earliest,
                       end=end, detail_key=detail_key, include_undated=period=='all',
                       payment_status=payment_status, date_windows=date_windows) as collect_other, \
            project_amount_cache(db), invoice_page_scope(db):
        for offset in range(0, len(project_ids), 2000):
            projects = projects_query.filter(TranslationProject.id.in_(project_ids[offset:offset + 2000])).all()
            # 不按付款状态筛选时，计税分组仍由 settlement_candidates 独立读取付款标记。
            attach_documents(db, projects, include_confirmations=payment_status!='all')
            load_order_pricing_modes(db, projects)
            # 计价树仍读取方向元数据与同月结算口径，必须批量预载。
            # 否则公网数据库下每个订单都会重复往返查询。
            finance.load_charge_metadata(db, projects)
            finance.attach_monthly_payment_peers(db, projects)
            finance.preload_monthly_tax_projects(db, projects)
            finance.prime_invoice_tax_modes(db)
            finance.load_finance_details(db, projects, tax_only=True)
            crud._attach_word_count_matrices(db, projects=projects)
            payment_states={}
            refunds=set()
            if payment_status!='all':
                from translation_payment_filters import settlement_payment_states
                payment_states=settlement_payment_states(db,projects)
                if payment_status=='full_deposit_refund':
                    from incoming_payments import index,possible_deposit_refund
                    refunds={uid for uid,row in index(db).items() if possible_deposit_refund(row)}
            # 同组计税可能在当前项目之前先访问同组的任一母单。
            for project in projects:
                parent = project.client or (project.sub_client.parent_client if project.sub_client else None)
                project.client_name = parent.client_name if parent else None
                project.client_short_name = parent.client_short_name if parent else None
            finance.prepare_certificate_prices(db,projects)
            for project in projects:
                if payment_status!='all':
                    source,status,_=payment_states[str(project.id)]
                    if not matches_payment(status,payment_status,refund=str(source) in refunds):continue
                parent = project.client or (project.sub_client.parent_client if project.sub_client else None)
                node = finance.tree(project, summary_only=True, include_version=False, amounts_only=True)['item']
                uid = str(parent.id) if parent else None
                entry = {'special':node.get('payment_method')=='special','id':f'translation:{project.id}','key': uid or 'unlinked:' + str(project.id), 'client_id': uid, 'module': 'translation',
                         'client_name': parent.client_name if parent else '未关联客户（未关联）',
                         'client_short_name': parent.client_short_name or '' if parent else '', 'day': dates[project.id],
                         'order_no': node['order_no'] or '未登记订单号', 'project_name': node['project_name'],
                         **{field: node.get(field) or {} for field in FIELDS.values()}}
                if detail_key is not None:
                    entry['order_details'] = list(translation_order_details(node))
                entries.append(entry)
                for field in FIELDS.values():
                    currencies.update(entry[field])
    for extra, undated, fallback in collect_other():
        entries.extend(extra)
        missing_date += undated
        fallback_date += fallback
        for entry in extra:
            for field in FIELDS.values():
                currencies.update(entry[field])
    from special_settlement_amounts import apply_revenue
    apply_revenue(db, entries)
    for entry in entries:
        currencies.update(entry['billing_totals'])
    if detail_key is not None:
        entries.sort(key=lambda entry: (entry['day'], entry['order_no']), reverse=True)
        return {'items': [{**order, 'date': entry['day'].isoformat() if entry['day']!=date.min else None}
                          for entry in entries for order in entry['order_details']]}
    report_currencies=sorted(currencies) if currency=='ALL' else [currency]
    reports=[report(entries,period,anchor,code,modes,keyword,rank_min,rank_max,amount_min,amount_max,focus_client,skip,limit,include_trend=include_trend,include_ranking=include_ranking,include_tax=include_tax,include_customer_charts=include_customer_charts,include_amount_charts=include_amount_charts) for code in report_currencies]
    summary=None
    converted_entries=[]
    if currency in ('ALL','SUMMARY'):
        from currency_settings import snapshot
        settings=snapshot(db)
        conversion_error=''
        try:converted_entries=converted_revenue_entries(entries,settings['rates'])
        except ValueError as exc:conversion_error=str(exc)
        summary=report(converted_entries,period,anchor,'CNY',modes,keyword,rank_min,rank_max,amount_min,amount_max,focus_client,skip,limit,include_trend=include_trend,include_ranking=include_ranking,include_tax=include_tax,include_customer_charts=include_customer_charts,include_amount_charts=include_amount_charts)
        summary.update(report_key='SUMMARY',exchange_rates=settings,conversion_error=conversion_error)
        if currency=='SUMMARY':reports=[summary];report_currencies=['CNY']
        else:reports.append(summary);report_currencies.append('CNY')
    # All currencies share the same authorized source scan and cohort query.
    from client_cohort import snapshots,order_records
    cohort_ids=sorted({row['client_id'] for result in reports for row in result['distribution_rows'] if row.get('client_id')}) if include_ranking or include_customer_charts else []
    cohort_records=order_records(db,cohort_ids,excluded_customers=excluded_customers) if cohort_ids else []
    cohort_states=snapshots(db,cohort_ids,start=None if period=='all' else start,end=end-timedelta(days=1),records=cohort_records) if cohort_ids else {}
    for code,result in zip(report_currencies,reports):
        for row in result['distribution_rows']:
            state=cohort_states.get(row['client_id'],{})
            row['cohort']=state.get('cohort','unknown');row['order_count']=state.get('order_count',row['projects']);row['currency']=code
            row['orders']=[dict(id=item['id'],module=item['module'],order_no=item['order_no'],project_name=item['project_name'],order_date=item['day'].isoformat() if item['day'] else None) for item in cohort_records if item['client_id']==row['client_id'] and (period=='all' or item['day'] and start<=item['day']<end)]
        if project_type=='all':result['project_type_totals']=project_type_totals(converted_entries if result is summary else entries,start,end,code,modes)
        result.update(currencies=sorted(currencies),missing_date=missing_date if period!='all' else 0,undated_included=missing_date if period=='all' else 0,fallback_date=fallback_date,
                      generated_at=business_now().isoformat(),partial_period=period!='all' and start<=business_now().date()<end)
    return {'currency':'ALL','currencies':sorted(currencies),'currency_reports':reports[:-1],'summary_report':summary} if currency=='ALL' else reports[0]
