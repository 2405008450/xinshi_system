"""标注母子订单财务汇总；保留独立源记录，计费时只统计一次。"""
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from collections import defaultdict
from contextlib import contextmanager
from fastapi import HTTPException
from annotation_models import AnnotationProject


AMOUNT_KEYS=('totals','adjusted_totals','totals_excl_tax','totals_incl_tax','received_totals')


@contextmanager
def preload(db, projects):
    """只在一次只读汇总内批量加载完整母子树，退出即释放，避免逐子单查历史和参考价。"""
    import business_finance as finance
    import project_customer_finance as source
    from sqlalchemy import or_
    from sqlalchemy.orm import selectinload
    from models import SubClient
    key='revenue_annotation_hierarchy'
    previous=db.info.get(key)
    entities={project.id:project for project in projects}
    frontier=set(entities)
    while frontier:
        parents={entities[uid].parent_project_id for uid in frontier}-{None}-entities.keys()
        rows=source.project_query(db,'annotation').options(
            selectinload(AnnotationProject.sub_client).joinedload(SubClient.parent_client)
        ).filter(or_(AnnotationProject.id.in_(parents),AnnotationProject.parent_project_id.in_(frontier))).all()
        frontier={row.id for row in rows}-entities.keys()
        entities.update({row.id:row for row in rows})
    children=defaultdict(list)
    for row in entities.values():children[row.parent_project_id].append(row)
    for rows in children.values():rows.sort(key=lambda row:(row.child_sequence_no or 0,row.id))
    records=finance.records(db,'annotation',list(entities.values()))
    db.info[key]={'entities':entities,'children':children,'records':records}
    try:yield records
    finally:
        if previous is None:db.info.pop(key,None)
        else:db.info[key]=previous


def stored_record(db, project_id):
    import business_finance as finance
    loaded=db.info.get('revenue_annotation_hierarchy')
    return loaded['records'][project_id] if loaded and project_id in loaded['records'] else finance.record(db,'annotation',project_id)


def party(project):
    return (project.client_id or (project.sub_client.parent_client_id if project.sub_client else None),project.sub_client_id)


def billing_root(db,project):
    import business_finance as finance
    visited=set()
    while project.parent_project_id:
        if project.id in visited:raise HTTPException(422,'标注母子订单存在循环关联')
        visited.add(project.id)
        loaded=db.info.get('revenue_annotation_hierarchy')
        parent=loaded['entities'].get(project.parent_project_id) if loaded else db.get(AnnotationProject,project.parent_project_id)
        if not parent or party(parent)!=party(project) or (stored_record(db,parent.id).payload.get('aggregate_children') is False or stored_record(db,parent.id).payload.get('settlement',{}).get('pricing_mode')=='fixed'):break
        project=parent
    return project


def display_roots(db,projects):
    roots={}
    for project in projects:
        # 展示完整母子结构，不能因关键词或分页把子单汇总重复为两份金额。
        node=project;visited=set()
        while node.parent_project_id:
            if node.id in visited:raise HTTPException(422,'标注母子订单存在循环关联')
            visited.add(node.id);parent=db.get(AnnotationProject,node.parent_project_id)
            if not parent:break
            node=parent
        roots[node.id]=node
    return sorted(roots.values(),key=lambda row:row.order_no or '',reverse=True)


def attach(db,project,value,ancestors,*,amounts_only=False):
    import business_finance as finance
    import project_customer_finance as source
    if project.id in ancestors or len(ancestors)>20:raise HTTPException(422,'标注母子订单层级异常')
    ancestors=ancestors|{project.id}
    loaded=db.info.get('revenue_annotation_hierarchy')
    children=loaded['children'].get(project.id,[]) if loaded else source.project_query(db,'annotation').filter(AnnotationProject.parent_project_id==project.id).order_by(AnnotationProject.child_sequence_no,AnnotationProject.id).all()
    values=[finance.context(db,'annotation',child,stored=stored_record(db,child.id),_ancestors=ancestors,amounts_only=amounts_only) for child in children]
    root=billing_root(db,project)
    value.update(parent_project_id=str(project.parent_project_id) if project.parent_project_id else None,
                 billing_root_id=str(root.id),billed_by_parent=root.id!=project.id,
                 children=values,has_children=bool(values),price_aggregate=bool(values) and value['payload'].get('aggregate_children') is not False and value['payload'].get('settlement',{}).get('pricing_mode')!='fixed')
    value['effective_settlement_mode']=stored_record(db,root.id).payload['settlement']['payment_method'] if root.id!=project.id else value['settlement_mode']
    root_payload=stored_record(db,root.id).payload if root.id!=project.id else value['payload']
    value['effective_period_number']=root_payload['settlement'].get('period_number')
    if root.id!=project.id:value['billing_month']=finance.month(root,root_payload)
    if not amounts_only:
        signature=[(child['id'],child['revision'],child['aggregate_version'],child['price_lines'],child['billing_totals']) for child in values]
        value['aggregate_version']=sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
    if not value['price_aggregate']:return
    values=[child for child,entity in zip(values,children) if party(entity)==party(project)]
    if not values:
        value['price_aggregate']=False
        return
    value['own_payload']=deepcopy(value['payload'])
    value['amount_currencies']=sorted({code for child in values for code in child['amount_currencies']}|{row['currency'] for row in value['payload'].get('settlement_adjustments',[])})
    for key in AMOUNT_KEYS:
        currencies={code for child in values for code in child.get(key,{})}|{code for child in values for code in child['amount_currencies']}
        amounts={}
        for currency in currencies:
            relevant=[child for child in values if currency in child.get(key,{}) or currency in child['amount_currencies']]
            if key!='received_totals' and any(currency not in child.get(key,{}) for child in relevant):continue
            amounts[currency]=format(sum((Decimal(child.get(key,{}).get(currency,'0')) for child in relevant),Decimal(0)),'.2f')
        value[key]=amounts
    from additional_service_fees import fee_rates
    fees=fee_rates(value['payload'])
    if fees:
        own=finance.totals({'rates':fees,'settlement_adjustments':[]})
        currencies={fee['currency'] for fee in fees}
        child_currencies=set(value['amount_currencies'])
        value['amount_currencies']=sorted(child_currencies|currencies)
        for field in ('totals','adjusted_totals','totals_excl_tax','totals_incl_tax'):
            amounts=dict(value.get(field) or {})
            for code in currencies:
                if code not in own[field] or code in child_currencies and code not in amounts:amounts.pop(code,None)
                else:amounts[code]=format(Decimal(str(amounts.get(code,0)))+Decimal(own[field][code]),'.2f')
            value[field]=amounts
    from interpretation_rate_groups import apply_adjustments
    for basis,key in [('legacy','adjusted_totals'),('excl_tax','totals_excl_tax'),('incl_tax','totals_incl_tax')]:
        amounts=apply_adjustments({code:Decimal(amount) for code,amount in value[key].items()},value['payload'].get('settlement_adjustments',[]),basis)
        value[key]={code:format(amount,'.2f') for code,amount in amounts.items()}
    basis=value['payload']['settlement'].get('tax_basis','legacy')
    value['billing_totals']=value['adjusted_totals' if basis=='legacy' else 'totals_'+basis]
    # 母单自行登记的收款与子单收款均保留，前端只对最上层显示行做小计。
    own={}
    for row in value['own_payload'].get('settlement',{}).get('payments',[]):own[row['currency']]=own.get(row['currency'],Decimal(0))+Decimal(str(row['amount']))
    for code,amount in own.items():value['received_totals'][code]=format(Decimal(value['received_totals'].get(code,'0'))+amount,'.2f')
    value['payment_difference']={code:format(Decimal(value['received_totals'].get(code,'0'))-Decimal(value['billing_totals'].get(code,'0')),'.2f') for code in set(value['received_totals'])|set(value['billing_totals'])}
