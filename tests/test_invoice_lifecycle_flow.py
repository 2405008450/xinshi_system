"""Isolated database tests for four-module void/red-credit workflows and receipts."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project as translation_project
from tests.test_business_finance_workspace import seed
import invoice_lifecycle as flow
import invoice_settlement_units as units
from invoice_request_numbers import reserve
from models import AppNotification,FinanceRecord


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_receipts_cross_month_and_multiple_reissues_keep_every_file(context,monkeypatch,module):
    http,db,clients,_,sender=context
    from models import AppUser
    receiver=AppUser(id=uuid4(),username='invoice-cycle-receiver',full_name='隔离开票人',password_hash='unused',is_active=True)
    outsider=AppUser(id=uuid4(),username='invoice-cycle-outsider',full_name='无关人员',password_hash='unused',is_active=True)
    db.add_all([receiver,outsider]);db.commit()
    if module=='translation':entity=translation_project(db,clients[0],'LIFECYCLE',fixed=True)
    else:
        client,annotation,recruitment=seed(db)
        if module=='interpretation':
            from interpretation_models import InterpretationProject
            entity=InterpretationProject(id=uuid4(),client_id=client.id,order_no='IP-LIFECYCLE',project_name='生命周期测试')
            db.add(entity);db.commit()
        else:entity=annotation if module=='annotation' else recruitment
    base={'id':'statement:cycle-test','client_id':str(entity.client_id),'client_short_name':'隔离客户',
          'ledger_kind':'statement','ledger_label':'隔离对账单','ledger_root_ids':[str(entity.id)],
          'ledger_amounts':{'CNY':'100.00'},'audit_projects':[{'id':str(entity.id),'invoice_required':True}]}
    monkeypatch.setattr(units,'ledger',lambda *args,**kwargs:[deepcopy(base)])
    monkeypatch.setattr('invoice_workflow.commit_notices',lambda db,notices:db.commit())
    def current():return units.present(db,module,[deepcopy(base)])[0]
    def ref():
        unit=current();return units.UnitRef(client_id=entity.client_id,unit_id=unit['id'],version=unit['invoice_version'])
    def write(proof):
        unit=current()
        units.save_unit(db,receiver,module,entity.client_id,units.UnitWrite(unit_id=unit['id'],version=unit['invoice_version'],invoice_status='issued',proofs=proof))
    def request(kind):
        number=reserve(db,sender,prefix='IV' if kind=='void' else 'RI')
        data=flow.Send(module=module,refs=[ref()],kind=kind,request_number=number,idempotency_key=uuid4(),cross_month_confirmed=True)
        sent=flow.send(data,db,sender)
        assert flow.send(data,db,sender)['id']==sent['id']
        with pytest.raises(HTTPException) as forbidden:flow.read(UUID(sent['id']),db,outsider)
        assert forbidden.value.status_code==403
        with pytest.raises(HTTPException) as early:flow.act(UUID(sent['id']),flow.Action(revision=1,action='complete'),db,receiver)
        assert early.value.status_code==409
        received=flow.act(UUID(sent['id']),flow.Action(revision=1,action='receive'),db,receiver)
        assert received['receipts'][str(receiver.id)]['name']=='隔离开票人'
        assert received['receipts'][str(receiver.id)]['at'].endswith('+08:00')
        before=db.query(AppNotification).count()
        assert flow.act(UUID(sent['id']),flow.Action(revision=2,action='receive'),db,receiver)['revision']==2
        assert db.query(AppNotification).count()==before
        return received
    def reissue(proof,number):
        unit=current();invoice=deepcopy(unit['unit_invoice'])
        invoice.update(request_number=number,pending_issue_request=number)
        units.store_lifecycle(db,sender,module,unit,invoice);db.commit()
        write(proof)
    write('第一轮原发票')
    unit=current();invoice=deepcopy(unit['unit_invoice']);invoice['cycles'][0]['issued_at']='2026-11-01T10:00:00+08:00'
    units.store_lifecycle(db,sender,module,unit,invoice);db.commit()
    selection=flow.Selection(module=module,refs=[ref()],kind='void')
    assert flow.preview_value(db,sender,selection)['confirm_required']
    unchecked=flow.Send(**selection.model_dump(),request_number=reserve(db,sender,prefix='IV'),idempotency_key=uuid4())
    with pytest.raises(HTTPException) as warning:flow.send(unchecked,db,sender)
    assert warning.value.status_code==409
    received=request('void')
    done=flow.act(UUID(received['id']),flow.Action(revision=2,action='complete'),db,receiver)
    assert current()['unit_invoice']['invoice_status']=='voided'
    assert done['completed']['name']=='隔离开票人'
    if module=='translation':assert db.query(FinanceRecord).filter_by(project_id=entity.id).one().invoice_status=='voided'
    reissue('第二轮原发票','IR-261211-002')
    assert current()['unit_invoice']['invoice_status']=='reissued_void'
    received=request('red')
    with pytest.raises(HTTPException):flow.act(UUID(received['id']),flow.Action(revision=2,action='complete'),db,receiver)
    monkeypatch.setattr('editor_screenshot_service.references',lambda value:['file'] if value else [])
    monkeypatch.setattr('statement_special_documents.validate_invoice_proofs',lambda *args:None)
    flow.act(UUID(received['id']),flow.Action(revision=2,action='complete',proofs={base['id']:'第二轮红冲发票'}),db,receiver)
    assert current()['unit_invoice']['invoice_status']=='red_credited'
    reissue('第三轮原发票','IR-261211-003')
    invoice=current()['unit_invoice']
    assert invoice['invoice_status']=='reissued_red:2'
    assert [cycle['proofs'] for cycle in invoice['cycles']]==['第一轮原发票','第二轮原发票','第三轮原发票']
    assert invoice['cycles'][1]['red_proofs']=='第二轮红冲发票'
    assert invoice['cycles'][0]['adjustment_number'].startswith('IV-')
    assert invoice['cycles'][1]['adjustment_number'].startswith('RI-')
    assert {row.recipient_user_id for row in db.query(AppNotification).filter_by(notification_type='invoice_adjustment_request')}=={receiver.id}
    # Deleting an archived box never erases its associated red invoice or changes a reissue.
    from invoice_proof_deletions import remove_cycle
    removal=units.ProofRemoval(**ref().model_dump(exclude={'client_id'}),cycle=2)
    remove_cycle(db,sender,module,entity.client_id,removal)
    updated=current()['unit_invoice']
    assert updated['invoice_status']=='reissued_red:2'
    assert updated['proofs']=='第三轮原发票' and updated['issued_by']==invoice['issued_by']
    assert updated['cycles'][0]==invoice['cycles'][0] and updated['cycles'][2]==invoice['cycles'][2]
    assert not updated['cycles'][1]['proofs'] and not updated['cycles'][1]['red_proofs']
    deletion=next(event for event in updated['events'] if event['kind']=='invoice_proofs_deleted')
    assert deletion['cycle']==2 and deletion['proofs']=='第二轮原发票\n第二轮红冲发票'
    assert deletion['name']==(sender.full_name or sender.username) and deletion['at'].endswith('+08:00')
    with pytest.raises(HTTPException) as stale:
        remove_cycle(db,sender,module,entity.client_id,removal)
    assert stale.value.status_code==409
    with pytest.raises(HTTPException) as empty:
        remove_cycle(db,sender,module,entity.client_id,removal.model_copy(update={'version':ref().version}))
    assert empty.value.status_code==409


def test_batch_adjustment_receivers_only_see_and_process_their_assigned_units(context,monkeypatch):
    http,db,clients,_,sender=context
    from models import AppUser
    a=AppUser(id=uuid4(),username='issuer-a',full_name='开票人甲',password_hash='unused',is_active=True)
    b=AppUser(id=uuid4(),username='issuer-b',full_name='开票人乙',password_hash='unused',is_active=True)
    db.add_all([a,b]);db.commit()
    entity=translation_project(db,clients[0],'SPLIT-INVOICE',fixed=True)
    raw=[{'id':key,'client_id':str(clients[0].id),'ledger_root_ids':[str(entity.id)],'ledger_amounts':{'CNY':'50.00'},
          'audit_projects':[{'id':str(entity.id),'invoice_required':True}]} for key in ('first','second')]
    monkeypatch.setattr(units,'ledger',lambda *args,**kwargs:deepcopy(raw))
    monkeypatch.setattr('invoice_workflow.commit_notices',lambda db,notices:db.commit())
    for base,who in zip(raw,(a,b)):
        unit=units.present(db,'translation',[deepcopy(base)])[0]
        units.save_unit(db,who,'translation',clients[0].id,units.UnitWrite(unit_id=base['id'],version=unit['invoice_version'],invoice_status='issued',proofs=who.full_name+'的原票'))
    current=units.present(db,'translation',deepcopy(raw))
    refs=[units.UnitRef(client_id=clients[0].id,unit_id=unit['id'],version=unit['invoice_version']) for unit in current]
    sent=flow.send(flow.Send(module='translation',refs=refs,kind='void',request_number=reserve(db,sender,prefix='IV'),idempotency_key=uuid4()),db,sender)
    uid=UUID(sent['id'])
    view=flow.read(uid,db,a)
    assert [unit['scope']['unit_id'] for unit in view['snapshot']['units']]==['first']
    assert 'submission' not in view
    with pytest.raises(HTTPException) as forbidden:
        flow.act(uid,flow.Action(revision=1,action='complete',proofs={'second':'不属于甲的发票'}),db,a)
    assert forbidden.value.status_code==403
    flow.act(uid,flow.Action(revision=1,action='receive'),db,a)
    flow.act(uid,flow.Action(revision=2,action='receive'),db,b)
    result=flow.act(uid,flow.Action(revision=3,action='complete'),db,a)
    assert result['has_completed'] and not result['completed']
    assert db.query(FinanceRecord).filter_by(project_id=entity.id).one().invoice_status=='partial'
    assert units.present(db,'translation',[deepcopy(raw[1])])[0]['unit_invoice']['invoice_status']=='issued'
    result=flow.act(uid,flow.Action(revision=4,action='complete'),db,b)
    assert result['completed'] and result['has_completed']
    assert db.query(FinanceRecord).filter_by(project_id=entity.id).one().invoice_status=='voided'


def test_number_prefixes_have_independent_daily_sequences_and_owned_reservations(context):
    _,db,_,_,sender=context
    from invoice_request_numbers import consume
    numbers=[reserve(db,sender,prefix=prefix) for prefix in ('IR','IV','RI','IR')]
    assert [value.split('-')[-1] for value in numbers]==['001','001','001','002']
    assert consume(db,sender,numbers[0],uuid4())==numbers[0]
    with pytest.raises(HTTPException) as reused:consume(db,sender,numbers[0],uuid4())
    assert reused.value.status_code==409
    with pytest.raises(HTTPException):consume(db,sender,numbers[1],uuid4(),prefix='RI')


def test_self_red_credit_signed_file(context,monkeypatch):
    from editor_screenshot_service import save_invoice_file
    _,db,clients,_,actor=context
    project=translation_project(db,clients[0],'RED',fixed=True)
    base=dict(id='statement:'+str(uuid4()),client_id=str(project.client_id),ledger_kind='statement',
              ledger_label='对账单',ledger_root_ids=[str(project.id)],ledger_amounts={'CNY':'1839.96'},
              audit_projects=[dict(id=str(project.id),invoice_required=True)])
    monkeypatch.setattr(units,'ledger',lambda *a,**kw:[deepcopy(base)])
    monkeypatch.setattr('invoice_workflow.batch_settings',lambda *a,**kw:dict(user_ids=[str(actor.id)]))
    monkeypatch.setattr('notification_ws.dispatch_personal_message',lambda *a:None)
    def current():
        return units.present(db,'translation',[deepcopy(base)])[0]
    units.save_unit(db,actor,'translation',project.client_id,units.UnitWrite(unit_id=base['id'],
        version=current()['invoice_version'],invoice_status='issued',proofs='原发票'))
    ref=units.UnitRef(client_id=project.client_id,unit_id=base['id'],version=current()['invoice_version'])
    sent=flow.send(flow.Send(module='translation',refs=[ref],kind='red',request_number=reserve(db,actor,prefix='RI'),
                             idempotency_key=uuid4(),cross_month_confirmed=True),db,actor)
    uid=UUID(sent['id'])
    flow.act(uid,flow.Action(revision=1,action='receive'),db,actor)
    file=save_invoice_file(db,actor.id,b'%PDF-1.4\n%%EOF','pdf')
    data=flow.Action(revision=2,action='complete',proofs={base['id']:file['reference']})
    done=flow.act(uid,data,db,actor)
    assert done['completed'] and current()['unit_invoice']['invoice_status']=='red_credited'
    assert file['reference'] in current()['unit_invoice']['proofs']
    assert done['has_received'] and done['snapshot']['units'][0]['assigned_to_me']
    assert flow.act(uid,data,db,actor)['revision']==done['revision']
    assert db.query(AppNotification).filter_by(notification_type='invoice_adjustment_completed').count()==1

@pytest.mark.parametrize('kind', ['void', 'red'])
def test_adjustment_recipients_by_subject(context, monkeypatch, kind):
    import invoice_workflow as workflow
    from models import AppUser
    http, db, clients, granted, sender = context
    http.app.include_router(workflow.router)
    granted.add('finance:write')
    people = db.query(AppUser).filter(AppUser.id != sender.id).limit(2).all()
    ids = [str(person.id) for person in people]
    endpoint = '/invoice-workflow/adjustment-settings?subject_key=shenzhen'
    payload = dict(revision=0, user_ids=ids)
    assert http.put(endpoint, json=payload).json()['user_ids'] == ids
    assert http.put(endpoint, json=payload).status_code == 409
    assert workflow.adjustment_settings(db, 'guangzhou')['user_ids'] == []
    assert workflow.settings(db, 'shenzhen')['scope_revision'] == 0
    entity = translation_project(db, clients[0], 'ADJUST', fixed=True)
    base = dict(id='statement:adjust', client_id=str(entity.client_id), client_short_name='隔离客户',
                ledger_kind='statement', ledger_label='隔离对账单', ledger_root_ids=[str(entity.id)],
                ledger_amounts={'CNY':'100.00'}, audit_projects=[dict(id=str(entity.id), invoice_required=True)])
    monkeypatch.setattr(units, 'ledger', lambda *a, **kw: [deepcopy(base)])
    monkeypatch.setattr(workflow, 'commit_notices', lambda db, notices: db.commit())
    def current():
        return units.present(db, 'translation', [deepcopy(base)])[0]
    unit = current()
    units.save_unit(db, sender, 'translation', entity.client_id, units.UnitWrite(
        unit_id=unit['id'], version=unit['invoice_version'], invoice_status='issued', proofs='隔离原发票'))
    unit = current()
    invoice = deepcopy(unit['unit_invoice'])
    issuer = dict(subject={'key':'guangzhou'}, issuer={'subject_key':'shenzhen'})
    invoice['issuer_snapshot'] = invoice['cycles'][0]['issuer_snapshot'] = issuer
    units.store_lifecycle(db, sender, 'translation', unit, invoice)
    db.commit()
    unit = current()
    ref = units.UnitRef(client_id=entity.client_id, unit_id=unit['id'], version=unit['invoice_version'])
    data = flow.Send(module='translation', refs=[ref], kind=kind, idempotency_key=uuid4(),
                     request_number=reserve(db, sender, prefix='IV' if kind=='void' else 'RI'), cross_month_confirmed=True)
    def recipients():
        return {p['id'] for p in flow.preview_value(db, sender, data)['recipients']}
    assert recipients() == set(ids)
    assert http.put(endpoint, json=dict(revision=1, user_ids=[])).json()['user_ids'] == []
    assert recipients() == {str(sender.id)}
    assert http.put(endpoint, json=dict(revision=2, user_ids=ids)).status_code == 200
    sent = flow.send(data, db, sender)
    assert set(sent['recipients']) == set(ids)
    assert {str(n.recipient_user_id) for n in db.query(AppNotification)} == set(ids)
    assert http.put(endpoint, json=dict(revision=3, user_ids=[])).status_code == 200
    result = flow.act(UUID(sent['id']), flow.Action(revision=1, action='receive'), db, people[0])
    assert ids[0] in result['receipts']
