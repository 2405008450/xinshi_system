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
