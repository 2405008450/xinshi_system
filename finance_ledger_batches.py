"""查账和追账按客户取数。先确定归属，再给同一批客户计算四类项目。"""
from inspect import signature
from uuid import UUID
from fastapi.params import Param
from sqlalchemy import func
from models import Client, SubClient, TranslationProject


def customer_batch(db,user,module,skip,limit,only_mine,client_manager,excluded_customers,manager_basis,manager_ids):
    from business_finance import ledger_projects,ledger_result
    from finance_manager_scope import manager_fields
    from translation_customer_finance import page
    import crud
    types=['translation','interpretation','annotation','recruitment','development'] if module=='all' else [module]
    scope=dict(only_mine=only_mine,client_manager=client_manager,excluded_customers=excluded_customers,
               manager_basis=manager_basis,manager_ids=manager_ids)
    groups={}
    queries={}
    parents={}

    def parent(key):
        while parents[key]!=key:
            parents[key]=parents[parents[key]]
            key=parents[key]
        return key

    for kind in types:
        if kind=='translation':
            model=TranslationProject
            query=db.query(model).outerjoin(Client,model.client_id==Client.id).outerjoin(
                SubClient,model.sub_client_id==SubClient.id).filter(model.annotation_migrated_at.is_(None))
            fields=manager_fields(db,user,manager_ids,only_mine,client_manager,manager_basis,excluded_customers)
            query=crud._apply_translation_project_filters(query,field_filters=fields)
        else:
            query,model=ledger_projects(db,user,kind,None,**scope)
            queries[kind]=(query,model)
        for uid,client in query.with_entities(model.id,func.coalesce(model.client_id,SubClient.parent_client_id)):
            key=str(client) if client else kind+':'+str(uid)
            parents[key]=key
            groups.setdefault(key,{}).setdefault(kind,set()).add(uid)

    # 同一张跨客户对账单的项目必须同批计算，否则会重复计入整单金额。
    if 'translation' in types and groups:
        from translation_statement_status import _workspace_index
        links=_workspace_index(db)[1]
        for key,projects in groups.items():
            for uid in projects.get('translation',()):
                for board,_ in links.get(str(uid),()):
                    target=str(board['client_id'])
                    parents.setdefault(target,target)
                    parents[parent(key)]=parent(target)
    batches={}
    for key in groups:
        batches.setdefault(parent(key),[]).append(key)
    keys=sorted(batches)
    chosen=[key for group in keys[skip:skip+limit] for key in batches[group]]
    result=[]
    for kind in types:
        ids={uid for key in chosen for uid in groups[key].get(kind,())}
        if not ids:continue
        if kind=='translation':
            defaults={k:p.default.default for k,p in signature(page).parameters.items() if isinstance(p.default,Param)}
            defaults.update(scope,db=db,user=user,skip=0,limit=100000,statement_root_filter=list(ids),
                            ledger_view=True,ledger_audit=True,audit_customer_groups=True,
                            include_payment_status=True,include_invoice_status=True)
            units=page(**defaults)['items']
        else:
            query,model=queries[kind]
            projects=query.filter(model.id.in_(ids)).order_by(model.order_no).all()
            units=ledger_result(db,kind,projects)['audit_units']
        result.append(dict(type=kind,units=units))
    # 跟进筛选使用同一批授权客户，不必在切换追账时再次查询四类项目。
    ids={UUID(str(unit['client_id'])) for group in result for unit in group['units'] if unit.get('client_id')}
    clients=[dict(id=str(uid),short_name=short or name,name=name,code=code)
             for uid,short,name,code in db.query(Client.id,Client.client_short_name,Client.client_name,Client.client_code)
             .filter(Client.id.in_(ids))] if ids else []
    return dict(sources=result,clients=clients,total=len(keys),next_skip=skip+limit)
