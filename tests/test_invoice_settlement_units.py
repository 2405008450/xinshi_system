from copy import deepcopy
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup, imported
import invoice_parties
import customer_statement_workspace as workspace


def test_request_history_is_scoped_to_unit_and_counts_sends_not_recipients():
    from invoice_settlement_units import match_request_history
    units=[{'id':key,'client_id':'client','ledger_root_ids':['root']} for key in ('first','second')]
    scope={'module':'translation','client_id':'client','unit_id':'first'}
    request={'id':'send-1','created_at':'2026-12-10T10:00:00+08:00',
             'snapshot':{'sender':'发送人甲','recipients':['a','b'],
                         'projects':[{'settlement_unit':scope},{'settlement_unit':scope}]}}
    match_request_history('translation',units,[request,request,
        {'id':'send-2','created_at':'2026-12-10T11:00:00+08:00',
         'snapshot':{'sender':'发送人乙','projects':[{'settlement_unit':scope}]}},
        {'id':'special','created_at':'2026-12-10T12:00:00+08:00',
         'snapshot':{'settlement_scope':'special','projects':[{'project_id':'root'}]}}])
    assert [row['id'] for row in units[0]['invoice_request_records']]==['send-2','send-1']
    assert units[0]['invoice_request_records'][0]['sender']=='发送人乙'
    assert units[1]['invoice_request_records']==[]


def test_request_history_legacy_project_matching_for_four_modules():
    from invoice_settlement_units import match_request_history
    for module in ('translation','interpretation','annotation','recruitment'):
        units=[{'id':'unit','client_id':'client','ledger_root_ids':['root']}]
        match_request_history(module,units,[{'id':'request','created_at':'2026-12-10T10:00:00+08:00',
            'snapshot':{'sender':'经理','projects':[{'project_id':'root'},{'id':'root'}]}}])
        assert len(units[0]['invoice_request_records'])==1


def test_statement_invoice_keeps_whole_unit_and_rejects_stale_write(setup):
    http,db,clients,*_=setup
    imported(setup)
    http.app.include_router(invoice_parties.router)
    response=http.get('/invoice-parties/settlement-units/translation')
    assert response.status_code==200,response.text
    unit=response.json()['items'][0]
    assert unit['ledger_kind']=='statement' and len(unit['ledger_root_ids'])==2
    url='/invoice-parties/settlement-units/translation'
    assert http.get(url,params={'view':'preview'}).json()['items']
    brief=http.get(url,params={'view':'list'}).json()['items'][0]
    assert brief['invoice_summary'] and 'proofs' not in brief['unit_invoice']
    assert len(brief['audit_projects'])==2
    detail=http.get(url,params={'view':'detail','client_id':str(clients[0].id),'unit_id':unit['id']}).json()['items'][0]
    for key in ('invoice_version','ledger_amounts','ledger_root_ids'):
        assert brief[key]==detail[key]==unit[key]
    for month in ('2026-10','2026-11'):
        scoped=http.get(url,params={'client_id':str(clients[0].id),'months':month}).json()['items']
        assert [u['id'] for u in scoped]==[unit['id']]
        assert scoped[0]['invoice_version']==unit['invoice_version']
    assert http.get(url,params={'client_id':str(clients[0].id),'months':'2026-12'}).json()['items']==[]
    assert http.get(url,params={'client_id':str(clients[0].id),'months':'2026-10','period_number':999}).json()['items']==[]
    previous=deepcopy(db.get(workspace.StatementWorkspace,clients[0].id).payload)
    data={'unit_id':unit['id'],'version':unit['invoice_version'],'invoice_status':'issued','proofs':'测试发票说明','customer_sent':True}
    url=f'/invoice-parties/settlement-units/translation/{clients[0].id}'
    saved=http.put(url,json=data)
    assert saved.status_code==200,saved.text
    assert saved.json()['unit_invoice']['project_ids']==unit['ledger_root_ids']
    after=db.get(workspace.StatementWorkspace,clients[0].id).payload
    assert after['tasks']==previous['tasks'] and after['boards']==previous['boards']
    assert http.put(url,json=data).status_code==409
    read=http.get('/invoice-parties/settlement-units/translation').json()['items'][0]
    assert read['unit_invoice']['invoice_status']=='issued'
    assert read['unit_invoice']['customer_sent']


def test_version_changes_for_membership_amount_and_invoice():
    from invoice_settlement_units import version
    unit={'id':'board','ledger_root_ids':['a','b'],'ledger_amounts':{'CNY':'100'}}
    first=version(unit,{})
    assert first==version({**unit,'ledger_root_ids':['b','a']},{})
    assert first!=version({**unit,'ledger_amounts':{'CNY':'200'}},{})
    assert first!=version({**unit,'ledger_root_ids':['a']},{})
    assert first!=version(unit,{'proofs':'new'})


def test_invoice_request_uses_statement_amount_instead_of_root_totals(monkeypatch):
    from uuid import uuid4
    import invoice_workflow as workflow
    import invoice_settlement_units as units
    ids=[str(uuid4()),str(uuid4())]
    unit={'id':'statement-1','client_id':str(uuid4()),'ledger_root_ids':ids,
          'ledger_amounts':{'CNY':'75.00'},'invoice_required':True,'ledger_label':'拆分对账单'}
    monkeypatch.setattr(units,'resolve_ref',lambda *args:unit)
    monkeypatch.setattr(workflow,'batch_projects',lambda *args:[{'project_id':uid,'project_name':'原项目','totals':{'CNY':'100.00'}} for uid in ids])
    rows=workflow.unit_request_projects(None,None,__import__('types').SimpleNamespace(unit_id='statement-1'))
    assert len(rows)==1 and rows[0]['totals']=={'CNY':'75.00'}
    assert rows[0]['settlement_unit']['project_ids']==ids
    assert rows[0]['settlement_group']=='unit:statement-1'


def test_two_statement_units_can_share_one_original_project_without_sharing_invoice_identity(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    import invoice_workflow as workflow
    import invoice_settlement_units as units
    root=str(uuid4());client=str(uuid4())
    monkeypatch.setattr(units,'resolve_ref',lambda db,user,module,ref:{'id':ref.unit_id,'client_id':client,'ledger_root_ids':[root], 'ledger_amounts':{'CNY':'40.00' if ref.unit_id=='first' else '60.00'},'invoice_required':True})
    monkeypatch.setattr(workflow,'batch_projects',lambda *_:[{'project_id':root,'project_name':'原项目','totals':{'CNY':'100.00'}}])
    rows=workflow.unit_request_projects(None,None,refs=[SimpleNamespace(unit_id='first'),SimpleNamespace(unit_id='second')])
    assert len({row['project_id'] for row in rows})==2
    assert {row['anchor_id'] for row in rows}=={root}
    assert [row['totals']['CNY'] for row in rows]==['40.00','60.00']


def test_statement_request_upload_writes_the_same_invoice_unit(setup,monkeypatch):
    from uuid import UUID,uuid4
    import invoice_workflow as workflow
    import invoice_settlement_units as service
    from translation_project_invoices import InvoiceWrite
    http,db,clients,_,actor,*_=setup
    response=http.put(f'/clients/{clients[0].id}/statement-preference',json={'revision':0,'tax_included':True})
    assert response.status_code==200,response.text
    imported(setup)
    unit=service.present(db,'translation',service.ledger(db,actor,'translation'))[0]
    config={'revision':0,'user_ids':[str(actor.id)],'users':[{'id':str(actor.id),'name':'演示接收人'}]}
    monkeypatch.setattr(workflow,'batch_settings',lambda *args:config)
    monkeypatch.setattr('invoice_parties.subject',lambda db,key:{'key':key,'name':'演示开票主体','party':{}})
    monkeypatch.setattr(workflow,'commit_notices',lambda db,notices:db.commit())
    ref=service.UnitRef(client_id=clients[0].id,unit_id=unit['id'],version=unit['invoice_version'])
    payload=workflow.BatchWrite(unit_ref=ref,project_ids=[UUID(unit['ledger_root_ids'][0])],subject_key='guangzhou',settings_revision=0,expected_user_ids=[actor.id],idempotency_key=uuid4())
    sent=workflow.send_batch(db,actor,payload)
    service.attach_request_history(db,'translation',[unit])
    assert [record['id'] for record in unit['invoice_request_records']]==[sent['id']]
    assert unit['invoice_request_records'][0]['sender']==(actor.full_name or actor.username)
    assert unit['invoice_request_records'][0]['created_at'].endswith('+08:00')
    assert len(sent['snapshot']['projects'])==1
    assert sent['snapshot']['projects'][0]['totals']==unit['ledger_amounts']
    uid=UUID(sent['id']);anchor=UUID(sent['snapshot']['projects'][0]['project_id'])
    workflow.confirm_receipt(uid,workflow.ReceiptWrite(),db,actor)
    invoice=workflow.read_request_invoice(uid,anchor,db,actor)
    from unittest.mock import Mock
    ledger = Mock(wraps=service.ledger)
    monkeypatch.setattr(service,'ledger',ledger)
    saved=workflow.save_request_invoice(uid,anchor,InvoiceWrite(version=invoice['version'],invoice_status='issued',proofs='测试单据发票'),db,actor)
    assert ledger.call_count == 2  # 客户锁内核对一次，提交后回读一次
    with pytest.raises(HTTPException) as stale:
        workflow.save_request_invoice(uid,anchor,InvoiceWrite(version=invoice['version'],invoice_status='issued',proofs='旧版本'),db,actor)
    assert stale.value.status_code == 409
    db.rollback()
    assert saved['invoice_status']=='issued'
    actual=service.present(db,'translation',service.ledger(db,actor,'translation'))[0]
    assert actual['unit_invoice']['proofs']=='测试单据发票'
    removed=workflow.save_request_invoice(uid,anchor,InvoiceWrite(version=saved['version'],invoice_status='issued',proofs=''),db,actor)
    assert removed['invoice_status']=='issued' and not removed['proofs']
    event=removed['history'][-1]
    assert event['before']['proofs']=='测试单据发票' and not event['after']['proofs']
    assert event['actor_name']==(actor.full_name or actor.username) and event['at'].endswith('+08:00')


def test_oral_monthly_request_upload_keeps_both_members(environment,monkeypatch):
    from uuid import UUID,uuid4
    from models import Client
    from interpretation_models import InterpretationProject
    from interpretation_finance_schemas import FinanceWrite
    import interpretation_customer_finance as finance
    import interpretation_invoice_requests as requests
    import business_finance_source as source
    import invoice_settlement_units as units
    db,(actor,receiver,*_)=environment
    monkeypatch.setattr(finance,'user_has_permission',lambda *_:True)
    monkeypatch.setattr(requests,'profile',lambda *_:{'party':{'title':'演示买方'},'parties':[{'title':'演示买方'}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
    monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key,'name':'演示主体','party':{}})
    monkeypatch.setattr(requests,'batch_settings',lambda *_:{'revision':0,'user_ids':[str(receiver.id)],'users':[{'id':str(receiver.id),'name':'演示接收人'}]})
    monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
    monkeypatch.setattr(requests,'commit_notices',lambda db,notices:db.commit())
    client=Client(id=uuid4(),client_code='CL-UNIT',client_name='演示口译客户');db.add(client)
    projects=[]
    for index in range(2):
        project=InterpretationProject(id=uuid4(),order_no=f'IP-261101-{index+1:03}',client_id=client.id)
        data=FinanceWrite(revision=0,settlement={'payment_method':'monthly','pricing_mode':'fixed','tax_basis':'incl_tax','invoice_required':True},fixed_totals=[{'amount':100,'tax_prices':{'total_incl_tax':100}}])
        db.add(project);db.add(finance.InterpretationCustomerFinance(project_id=project.id,revision=1,payload=data.model_dump(mode='json',exclude={'revision','update_library','library_revision','sync_confirmed'})));projects.append(project)
    db.commit();token=source.MODULE.set('interpretation')
    try:
        unit=units.present(db,'interpretation',units.ledger(db,actor,'interpretation'))[0]
        assert len(unit['ledger_root_ids'])==2 and unit['ledger_amounts']=={'CNY':'200.00'}
        ref=units.UnitRef(client_id=client.id,unit_id=unit['id'],version=unit['invoice_version'])
        sent=requests.send(projects[0].id,requests.Send(unit_ref=ref,subject_key='guangzhou',settings_revision=0,expected_user_ids=[receiver.id],project_revisions={item['id']:item['revision'] for item in requests.preview(db,actor,projects[0].id,unit_ref=ref)['projects']},idempotency_key=uuid4()),db,actor)
        assert len(sent['snapshot']['projects'])==1 and sent['snapshot']['projects'][0]['totals']=={'CNY':'200.00'}
        uid=UUID(sent['id']);requests.update(uid,requests.Action(revision=1,action='receive'),db,receiver)
        requests.update(uid,requests.Action(revision=2,action='upload',project_id=UUID(sent['snapshot']['projects'][0]['id']),proofs='演示口译合并发票'),db,receiver)
        actual=units.present(db,'interpretation',units.ledger(db,actor,'interpretation'))[0]
        assert actual['unit_invoice']['proofs']=='演示口译合并发票' and len(actual['unit_invoice']['project_ids'])==2
        units.save_unit(db,actor,'interpretation',client.id,units.UnitWrite(
            unit_id=unit['id'],version=actual['invoice_version'],invoice_status='issued',proofs=''))
        updated=requests.read(uid,db,receiver)
        assert updated['proof_deletions'][0]['proofs']=='演示口译合并发票'
        assert not updated['invoices'][sent['snapshot']['projects'][0]['id']]['proofs']
        with pytest.raises(HTTPException) as error:
            requests.update(uid,requests.Action(revision=updated['revision'],action='complete'),db,receiver)
        assert error.value.status_code==422
    finally:source.MODULE.reset(token)


def test_invoice_summary_pages_keep_scope_and_do_not_mix_snapshots(monkeypatch):
    import invoice_list
    from collections import OrderedDict
    monkeypatch.setattr(invoice_list, '_pages', OrderedDict())
    rows = [{'id': index} for index in range(227)]
    first = invoice_list.page(('actor', 'translation'), '', 0, rows)
    token = first['cursor']
    assert len(first['items']) == 20 and first['total'] == 227
    assert invoice_list.page(('other', 'translation'), token, 20) is None
    assert invoice_list.page(('actor', 'annotation'), token, 20) is None
    second = invoice_list.page(('actor', 'translation'), token, 20)
    last = invoice_list.page(('actor', 'translation'), token, 220)
    assert first['items'] + second['items'] + last['items'] == rows
    assert not last['cursor']
    monkeypatch.setattr(invoice_list, 'monotonic', lambda: float('inf'))
    assert invoice_list.page(('actor', 'translation'), token, 20) is None
    assert invoice_list.page(('actor', 'translation'), token, 0, rows)['items'] == rows
