"""Expose active special statements in the shared invoice settlement ledger."""
from copy import deepcopy
from uuid import UUID
from fastapi import HTTPException


def invoice_project_scope(query, model, client_id=None):
    """只查经理可见的项目 ID 和所属母客户，子客户订单也按母客户读取工作区。"""
    from models import SubClient
    from sqlalchemy import func

    owner = func.coalesce(model.client_id, SubClient.parent_client_id)
    if client_id:
        query = query.filter(owner == client_id)
    allowed, clients = set(), set()
    for uid, parent in query.with_entities(model.id, owner):
        if parent:
            allowed.add(str(uid))
            clients.add(parent)
    return allowed, clients


def documents(db,user,module,client_id=None,manager_ids=None,only_mine=False,manager_basis='customer',excluded_customers='',months=None):
    if module=='translation':
        from customer_statement_workspace import special_invoice_documents
        return special_invoice_documents(months=months,client_id=client_id,manager_ids=manager_ids,only_mine=only_mine,compact=True,
            client_manager=None,manager_basis=manager_basis,excluded_customers=excluded_customers,db=db,user=user)['items']
    import business_finance_source as sources
    from business_special_statements import documents as read
    token=sources.MODULE.set(module)
    try:return read(db,user,client_id=client_id,manager_ids=manager_ids,only_mine=only_mine,manager_basis=manager_basis,excluded_customers=excluded_customers)
    finally:sources.MODULE.reset(token)


def units(db,user,module,client_id=None,manager_ids=None,only_mine=False,manager_basis='customer',standard=(),excluded_customers='',*,months=None,invoice_list=False):
    from models import Client,SubClient,TranslationProject,TranslationSubOrder
    from incoming_payments import records, possible_deposit_refund, confirmation
    from payment_deposit_refund import refund_fields, incoming_receipt_total
    from finance_settlement_ledger import payment_difference
    result=[]
    translation_projects={}
    refunds=None
    cached={str(row['id']):row for unit in standard for row in unit.get('audit_projects',unit.get('items',[unit]))}
    docs=list(documents(db,user,module,client_id,manager_ids,only_mine,manager_basis,excluded_customers=excluded_customers,months=months))
    if invoice_list and docs:
        from sqlalchemy.orm import load_only, lazyload
        refunds={}
        clients={row.id:row for row in db.query(Client).options(lazyload('*'),load_only(Client.client_name,Client.client_short_name))
                 .filter(Client.id.in_({UUID(doc['client_id']) for doc in docs}))}
        if module=='translation':
            ids={UUID(uid) for doc in docs for uid in doc['project_ids']}
            parents=dict(db.query(TranslationSubOrder.id,TranslationSubOrder.parent_project_id)
                         .filter(TranslationSubOrder.id.in_(ids)).all())
            projects={row.id:row for row in db.query(TranslationProject).options(lazyload('*'))
                      .filter(TranslationProject.id.in_(ids | set(parents.values())))}
            children={row.id:row for row in db.query(SubClient).options(lazyload('*'),load_only(SubClient.client_name,SubClient.client_short_name))
                      .filter(SubClient.id.in_({p.sub_client_id for p in projects.values() if p.sub_client_id}))}
    for doc in docs:
        if refunds is None:
            refunds={(row['target'].get('client'),row['target'].get('board')):row for row in records(db)
                     if possible_deposit_refund(row) and row['target'].get('module')==module and row['target'].get('special')}
        linked=refunds.get((str(doc['client_id']),str(doc['board_id'])))
        client=clients.get(UUID(doc['client_id'])) if invoice_list else db.get(Client,UUID(doc['client_id']))
        members=[]
        lines=doc['statement'].get('rows',[])
        roots=[]
        for uid in doc['project_ids']:
            root=uid
            if module=='translation' and invoice_list:
                if UUID(uid) not in projects:root=str(parents.get(UUID(uid),uid))
            elif module=='translation' and not db.get(TranslationProject,UUID(uid)):
                child=db.get(TranslationSubOrder,UUID(uid));root=str(child.parent_project_id) if child else uid
            if root in roots:continue
            roots.append(root)
            line=next((line for line in lines if str(line.get('root_id') or line.get('task_id')) in (uid,root)),{})
            entity=(projects.get(UUID(root)) if invoice_list else db.get(TranslationProject,UUID(root))) if module=='translation' else None
            from finance_audit_presentation import project as project_fields
            member=project_fields(cached[root]) if root in cached else {}
            for key in ('possible_deposit_refund','deposit_amount','prior_received'):
                member.pop(key,None)
            if entity:
                translation_projects[root]=entity
                child=(children.get(entity.sub_client_id) if invoice_list else db.get(SubClient,entity.sub_client_id)) if entity.sub_client_id else None
                if child:member.update(sub_client_name=child.client_name,sub_client_short_name=child.client_short_name)
                member.update(order_no=entity.order_no,project_name=entity.project_name,project_status=entity.project_status,
                              sub_client_id=str(entity.sub_client_id) if entity.sub_client_id else None)
            member.update(dict(id=root,client_id=doc['client_id'],client_short_name=(client.client_short_name or client.client_name) if client else '-',
                order_no=member.get('order_no') or line.get('order_no') or doc.get('name'),project_name=member.get('project_name') or line.get('project_name') or doc.get('name'),
                billing_month=(doc['statement'].get('months') or [doc['statement'].get('month')])[0],payment_method='special',settlement_mode='special',
                invoice_required=doc['invoice_required'],statement_required=True))
            members.append(member)
        result.append(dict(id=('special-statement:'+doc['board_id']) if module=='translation' else doc['board_id'],client_id=doc['client_id'],ledger_kind='statement',
            ledger_label=doc['statement'].get('statement_number') or doc['name'],ledger_board_id=doc['board_id'],ledger_root_ids=roots,
            ledger_amounts=doc['totals'],ledger_pending=bool(doc['statement'].get('pending')),ledger_months=doc['statement'].get('months') or [doc['statement'].get('month')],
            audit_projects=members,invoice_required=doc['invoice_required'],invoice_scope='special',special_document=doc))
        if linked:
            state=confirmation(linked)
            flags=refund_fields(state)
            code,amount=incoming_receipt_total(state)
            received={code:format(amount,'.2f')}
            result[-1].update(flags,payment_status='full',ledger_payment_label='已付全款',
                              ledger_received_totals=received,ledger_payment_difference=payment_difference(received,doc['totals']))
            for member in members:
                member.update(flags)
        if module == 'translation' and any(line.get('page_split') for line in lines):
            from finance_settlement_ledger import statement_details
            result[-1]['page_split'] = next(line['page_split'] for line in lines if line.get('page_split'))
            result[-1]['ledger_orders'] = statement_details(lines)
    from client_primary_managers import attach_finance_manager_roles
    all_members=[member for unit in result for member in unit['audit_projects']]
    if translation_projects:
        # 特殊结算可独立加载，项目可能不在普通发票列表中。统一取项目最新登记，不能用客户档案联系人补位。
        from project_client_manager import attach
        attach(db,'translation',list(translation_projects.values()))
        for member in all_members:
            project=translation_projects.get(member['id'])
            if project is not None:
                member['client_manager']=project.client_manager
    attach_finance_manager_roles(db,all_members)
    return result


def normalized(invoice):
    return {**deepcopy(invoice or {}),'invoice_status':(invoice or {}).get('invoice_status') or (invoice or {}).get('status','unissued')}


def mirror(db,user,module,unit,invoice,payload):
    """Persist into the original statement, preserving all file cycles and invoice history."""
    if unit.get('invoice_scope')!='special':return
    board_id=unit['special_document']['board_id']
    if module=='translation':
        board=next((row for row in payload.get('boards',[]) if row['id']==board_id and row.get('status')!='void'),None)
        if not board:raise HTTPException(409,'特殊结算单已变化，请重新加载')
        board['invoice']={**invoice,'status':invoice['invoice_status']}
    else:
        from interpretation_customer_finance import InterpretationCustomerFinance,InterpretationCustomerFinanceHistory
        from annotation_progress_time import business_now
        storage=db.query(InterpretationCustomerFinance).filter_by(client_id=UUID(unit['client_id'])).with_for_update().populate_existing().one()
        before=deepcopy(storage.payload);after=deepcopy(before);ws=after['_oral_workspace']
        board=next((row for row in ws['boards'] if row['id']==board_id and row.get('status')=='active'),None)
        if not board:raise HTTPException(409,'特殊结算单已变化，请重新加载')
        board['invoice']={**invoice,'status':invoice['invoice_status']};ws['revision']+=1
        storage.payload=after;storage.revision+=1
        db.add(InterpretationCustomerFinanceHistory(finance_id=storage.id,revision=storage.revision,actor_id=user.id,
            actor_name=user.full_name or user.username,before=before,after=after,created_at=business_now()))


def write_board_invoice(db,board,data,user):
    from invoice_lifecycle_state import write_invoice
    from annotation_progress_time import business_now
    if (board.get('invoice') or {}).get('multi_request_id'):
        from fastapi import HTTPException
        raise HTTPException(409,'该单据已合开发票，请从财务管理的发票窗口同步维护全部结算单元')
    value=write_invoice(normalized(board.get('invoice')),{'invoice_status':data['status'],'proofs':data.get('proofs','')},user,business_now())
    value.update(status=value['invoice_status'],subject_key=data.get('subject_key'),actor_name=user.full_name or user.username,updated_at=business_now().isoformat())
    board['invoice']=value


def scope_for_document(db,module,client_id,board_id):
    from invoice_settlement_units import request_scope
    selected=next((unit for unit in units(db,None,module,client_id=UUID(str(client_id))) if unit['ledger_board_id']==str(board_id)),None)
    if selected is None:raise HTTPException(409,'特殊结算单已变化，请重新加载')
    return request_scope(selected,module)
