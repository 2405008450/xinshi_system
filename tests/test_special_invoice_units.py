"""Special statements share the four-module invoice ledger without changing project invoices."""
from copy import deepcopy
from uuid import UUID
import pytest
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup
from tests.test_statement_special_documents import generate
from tests.test_business_finance_workspace import seed
from tests.test_oral_special_workspace_alignment import generated
import invoice_settlement_units as service


def assert_shared(db,actor,module,client_id,board_id):
    from invoice_special_units import documents
    def current():
        return [item for item in service.present(db,module,service.ledger(db,actor,module,client_id=client_id)) if item.get('ledger_board_id')==board_id]
    found=current()
    assert len(found)==1
    unit=found[0]
    assert unit['invoice_scope']=='special' and unit['audit_projects'][0]['payment_method']=='special'
    import invoice_list
    preview=invoice_list.preview(db,actor,module,None,False,'customer',client_id,'')
    assert all('order_no' in row for row in preview)
    optimized=service.present(db,module,service.ledger(db,actor,module,client_id=client_id,invoice_list=True))
    brief=invoice_list.summary(next(item for item in optimized if item['id']==unit['id']))
    assert brief['invoice_version']==unit['invoice_version']
    assert brief['ledger_amounts']==unit['ledger_amounts']
    assert 'invoice' not in brief['special_document']
    previous=deepcopy(unit['special_document']['statement'])
    saved=service.save_unit(db,actor,module,client_id,service.UnitWrite(unit_id=unit['id'],version=unit['invoice_version'],invoice_status='issued',proofs='本单发票',customer_sent=True))
    assert saved['unit_invoice']['invoice_status']=='issued'
    assert current()[0]['unit_invoice']['proofs']=='本单发票'
    doc=next(item for item in documents(db,actor,module,client_id=client_id) if item['board_id']==board_id)
    assert doc['invoice']['status']=='issued' and doc['invoice']['customer_sent']
    assert doc['statement']==previous
    with pytest.raises(__import__('fastapi').HTTPException) as stale:
        service.save_unit(db,actor,module,client_id,service.UnitWrite(unit_id=unit['id'],version=unit['invoice_version']))
    assert stale.value.status_code==409
    from invoice_lifecycle_state import finish_adjustment
    invoice=finish_adjustment(saved['unit_invoice'],'void','',actor,__import__('annotation_progress_time').business_now(),'IV-261211-001')
    service.store_lifecycle(db,actor,module,saved,invoice);db.commit()
    assert current()[0]['unit_invoice']['invoice_status']=='voided'
    doc=next(item for item in documents(db,actor,module,client_id=client_id) if item['board_id']==board_id)
    assert doc['invoice']['status']=='voided' and doc['invoice']['cycles'][0]['proofs']=='本单发票'


def test_translation_special_board_shared_invoice_and_history(setup):
    http,db,clients,_,actor,first,_=setup
    state=generate(setup)
    board=next(board for board in state['documents'] if board['statement']['rows'])
    import customer_statement_workspace as workspace
    owner=db.get(workspace.StatementWorkspace,clients[0].id)
    payload=deepcopy(owner.payload)
    next(item for item in payload['boards'] if item['id']==board['id'])['invoice_required']=True
    owner.payload=payload;db.commit()
    assert_shared(db,actor,'translation',clients[0].id,board['id'])
    from invoice_workflow import unit_request_projects
    unit=next(unit for unit in service.present(db,'translation',service.ledger(db,actor,'translation')) if unit.get('invoice_scope')=='special')
    rows=unit_request_projects(db,actor,service.UnitRef(client_id=clients[0].id,unit_id=unit['id'],version=unit['invoice_version']))
    assert rows[0]['settlement_unit']['invoice_scope']=='special'
    assert rows[0]['totals']==unit['ledger_amounts']
    from invoice_workflow import group_invoice
    record,_=group_invoice(db,rows,display_only=True)
    assert record['invoice_status']=='voided' and record['totals']==unit['ledger_amounts']


def test_interpretation_special_board_shared_invoice(environment,monkeypatch):
    db,actor,project,state,board=generated(environment,monkeypatch)
    assert_shared(db,actor,'interpretation',project.client_id,board['id'])


def test_invoice_listing_does_not_copy_or_erase_print_assets(setup):
    from customer_statement_workspace import StatementWorkspace
    from invoice_special_units import documents
    _,db,clients,_,actor,*_=setup
    state=generate(setup)
    board=next(item for item in state['documents'] if item['statement']['rows'])
    owner=db.get(StatementWorkspace,clients[0].id)
    payload=deepcopy(owner.payload)
    sheet=next(item for item in payload['boards'] if item['id']==board['id'])
    sheet['fields'].update(logo_image='logo-original',stamp_image='stamp-original')
    sheet['company_materials_verified']=True
    owner.payload=payload
    db.commit()
    entry=next(doc for doc in documents(db,actor,'translation') if doc['board_id']==board['id'])
    assert entry['totals']==board['statement']['totals']
    assert not entry['statement'].get('logo_image') and not entry['statement'].get('stamp_image')
    db.refresh(owner)
    saved=next(item for item in owner.payload['boards'] if item['id']==board['id'])
    assert saved['fields']['logo_image']=='logo-original'
    assert saved['fields']['stamp_image']=='stamp-original'


def test_special_invoice_workspaces_follow_visible_projects(setup):
    """笔译只读取有可见项目的客户，保留仅挂在子客户的订单。"""
    from sqlalchemy import event
    from uuid import uuid4
    from invoice_special_units import documents
    from models import SubClient
    _,db,clients,_,actor,first,second=setup
    state=generate(setup)
    board=next(item for item in state['documents'] if item['statement']['rows'])
    owner=clients[0].id
    child=SubClient(id=uuid4(),parent_client_id=owner,sub_client_code='SUB-INV',
                    client_short_name='子客户',client_name='子客户')
    db.add(child)
    db.flush()
    first.client_id=None
    first.sub_client_id=child.id
    second.client_id=clients[1].id
    excluded='c:'+str(clients[1].id)
    db.commit()
    queries=[]
    def record(conn,cursor,sql,params,*_):
        if 'FROM customer_statement_workspace ' in ' '.join(sql.split())+' ':
            queries.append((sql,params))
    engine=db.get_bind()
    event.listen(engine,'before_cursor_execute',record)
    try:
        doc,=documents(db,actor,'translation',excluded_customers=excluded)
        assert doc['board_id']==board['id'] and doc['client_id']==str(owner)
        assert queries and 'customer_statement_workspace.client_id IN' in queries[0][0]
        assert queries[0][1]==(owner.hex,)
        queries.clear()
        assert documents(db,actor,'translation',client_id=owner,excluded_customers='c:'+str(owner))==[]
        assert not queries
    finally:
        event.remove(engine,'before_cursor_execute',record)


def test_business_invoice_uses_scoped_board_projection(environment,monkeypatch):
    """共用工作区只读所需 JSON 片段，无可见项目时不查工作区。"""
    from sqlalchemy import event
    from invoice_special_units import documents
    db,actor,project,state,board=generated(environment,monkeypatch)
    owner=project.client_id
    queries=[]
    def record(conn,cursor,sql,params,*_):
        if 'FROM interpretation_customer_finance ' in ' '.join(sql.split())+' ':
            queries.append((sql,params))
    engine=db.get_bind()
    event.listen(engine,'before_cursor_execute',record)
    try:
        doc,=documents(db,actor,'interpretation')
        assert doc['board_id']==board['id'] and doc['revision']==state['revision']
        assert queries
        sql,params=queries[0]
        assert 'interpretation_customer_finance.client_id IN' in sql and owner.hex in params
        assert 'JSON_EXTRACT' in sql and ' AS interpretation_customer_finance_payload' not in sql
        queries.clear()
        for module in ('interpretation','annotation','recruitment'):
            assert documents(db,actor,module,excluded_customers='c:'+str(owner))==[]
        assert not queries
    finally:
        event.remove(engine,'before_cursor_execute',record)


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_business_special_board_shared_invoice(environment,monkeypatch,module):
    import business_finance as business
    import business_finance_source as sources
    import interpretation_statement_workspace as workspace
    db,(actor,*_)=environment
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db)
    project=annotation if module=='annotation' else recruitment
    payload=business.record(db,module,project.id).payload
    payload['settlement'].update(payment_method='special',invoice_required=True,tax_basis='incl_tax')
    payload.update(salary_pricing=False)
    payload['rates'][0].update(amount='100',quantity='1',tax_prices={'unit_price_incl_tax':'100'})
    business.append(db,module,project,payload,actor);db.commit()
    token=sources.MODULE.set(module)
    try:
        state=workspace.write(project.id,workspace.Write(revision=0,mode='special',action='generate',months=['2026-11'],project_ids=[project.id]),db,actor)
        board=next(board for board in state['documents'] if board['statement']['rows'])
        update=workspace.Write(revision=state['revision'],mode='special',action='edit_row',board_id=board['id'],
            data={'row_id':board['statement']['rows'][0]['line_id'],'fields':{'subtotal':'75'}})
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as error:
            workspace.write(project.id,update,db,actor)
        assert error.value.detail['code']=='special_difference_reason'
        db.rollback()
        update.difference_reason='客户折让'
        changed=workspace.write(project.id,update,db,actor)
        fee=changed['documents'][0]['fee_summary']
        assert fee['difference']=={'CNY':'-25.00'} and fee['reason']=='客户折让'
        from special_settlement_amounts import apply_revenue
        entry=dict(id=module+':'+str(project.id),client_id=str(client.id),module=module,special=True)
        apply_revenue(db,[entry])
        assert entry['billing_totals']==fee['actual']=={'CNY':'75.00'}
        assert_shared(db,actor,module,client.id,board['id'])
        import interpretation_invoice_requests as requests
        monkeypatch.setattr(requests,'profile',lambda *_:{'party':{},'parties':[{}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
        monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key})
        monkeypatch.setattr(requests,'batch_settings',lambda *_:{'revision':1,'users':[],'user_ids':[]})
        monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
        unit=next(unit for unit in service.present(db,module,service.ledger(db,actor,module)) if unit.get('invoice_scope')=='special')
        snapshot=requests.preview(db,actor,project.id,unit_refs=[service.UnitRef(client_id=client.id,unit_id=unit['id'],version=unit['invoice_version'])])
        assert snapshot['projects'][0]['settlement_unit']['invoice_scope']=='special'
        assert snapshot['projects'][0]['totals']==unit['ledger_amounts']==fee['actual']
    finally:sources.MODULE.reset(token)


def test_existing_shared_invoice_is_retained_until_special_board_has_own_invoice():
    from types import SimpleNamespace
    from uuid import uuid4
    client=str(uuid4());board=str(uuid4())
    unit={'id':board,'client_id':client,'invoice_scope':'special','ledger_root_ids':[],
          'special_document':{'invoice':{},'invoice_required':True},'audit_projects':[{'invoice_required':True}]}
    saved={'invoice_status':'issued','proofs':'原统一窗口附件','events':[]}
    owner=SimpleNamespace(payload={'_financial_invoice_units':{service.storage_key('annotation',unit):saved}})
    value=service.present(None,'annotation',[deepcopy(unit)],{client:owner})[0]
    assert value['unit_invoice']['proofs']=='原统一窗口附件'
    unit['special_document']['invoice']={'status':'partial','proofs':'原特殊结算单附件'}
    value=service.present(None,'annotation',[deepcopy(unit)],{client:owner})[0]
    assert value['unit_invoice']['invoice_status']=='partial'
    assert value['invoice_proofs']=='原特殊结算单附件'
