"""财务查询专用的母客户、子客户排除条件。"""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select

from models import Client, SubClient
from search_matching import keyword_any


def parse_exclusions(value):
    groups = {'c': set(), 's': set()}
    if not value:
        return groups
    try:
        tokens = value.split(',')
        if len(tokens) > 100:
            raise ValueError
        for token in tokens:
            kind, uid = token.split(':')
            groups[kind].add(UUID(uid))
    except (ValueError, KeyError, AttributeError):
        raise HTTPException(422, '排除客户条件无效，请重新选择，最多可选 100 项') from None
    return groups


def exclude_customers(query, model, value):
    if not value:
        return query
    groups = parse_exclusions(value)
    parents, children = groups['c'], groups['s']
    if parents:
        query = query.filter(or_(model.client_id.is_(None), model.client_id.notin_(parents)))
        # 有的订单只记录子客户，不能依赖项目上的母客户字段。
        descendants = select(SubClient.id).where(SubClient.parent_client_id.in_(parents)).correlate(None)
        query = query.filter(or_(model.sub_client_id.is_(None), model.sub_client_id.notin_(descendants)))
    if children:
        query = query.filter(or_(model.sub_client_id.is_(None), model.sub_client_id.notin_(children)))
    return query


def customer_options(db, keyword, selected):
    groups = parse_exclusions(selected)
    result = []
    for kind, model, code in [('c', Client, Client.client_code), ('s', SubClient, SubClient.sub_client_code)]:
        fields = [model.client_short_name, model.client_name, code]
        query = db.query(model.id, *fields)
        if kind == 's':
            query = query.join(Client, Client.id == SubClient.parent_client_id).add_columns(
                Client.client_short_name, Client.client_name)
            fields += [Client.client_short_name, Client.client_name, Client.client_code]
        if selected:
            query = query.filter(model.id.in_(groups[kind]))
        else:
            query = query.filter(keyword_any(fields, keyword)).order_by(model.updated_at.desc(), model.id).limit(50)
        for uid, short, name, number, *parent in query:
            label = short or name or number
            if parent:
                label = f'{parent[0] or parent[1]} / {label}'
            result.append({'value':f'{kind}:{uid}', 'label':label, 'code':number, 'name':name})
    return result
