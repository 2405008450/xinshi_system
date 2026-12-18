"""在隔离库里验证跨项目合开，同一个单元号可来自四个业务模块。"""
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

import business_finance as business
import interpretation_customer_finance as finance
import interpretation_invoice_requests as requests
import invoice_settlement_units as settlement
import multi_invoice_requests as multi
from interpretation_models import InterpretationProject
from invoice_parties import ClientInvoiceProfile, SubClientInvoiceProfile
from models import AppNotification, FinanceRecord, SubClient
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project as translation_project


@pytest.fixture
def mixed(environment, monkeypatch):
    db, (sender, receiver, outsider) = environment
    client, annotation, recruitment = seed(db)
    translation = translation_project(db, client, '123', fixed=True)
    oral = InterpretationProject(id=uuid4(), client_id=client.id, project_name='口译项目', order_no='IP-261101-100')
    db.add(oral)
    db.add(ClientInvoiceProfile(client_id=client.id, data={'title': '母客户'}, revision=1))
    children = []
    for i in (1, 2):
        uid = uuid4()
        children.append(uid)
        db.add(SubClient(id=uid, parent_client_id=client.id, sub_client_code='CHILD-'+str(i),
                         client_name='子客户'+str(i), client_short_name='子'+str(i)))
        db.add(SubClientInvoiceProfile(sub_client_id=uid, data={'title': '子抬头'+str(i)}, revision=1))
    db.commit()
    monkeypatch.setattr(requests, 'commit_notices', lambda db, notices: db.commit())
    config = {'settings_revision': 7, 'recipients': [{'id': str(receiver.id), 'name': receiver.full_name}]}
    monkeypatch.setattr(multi, 'recipient_settings_by_subject', lambda db: {key: config for key in multi.SUBJECTS})
    projects = dict(translation=translation, interpretation=oral, annotation=annotation, recruitment=recruitment)
    raw = {}
    for index, (module, project) in enumerate(projects.items()):
        raw[module] = dict(id='same-unit-id', client_id=str(client.id), ledger_kind='project',
                           ledger_root_ids=[str(project.id)], ledger_months=['2026-11'],
                           ledger_amounts={'CNY': f'{index+1}0.01'},
                           audit_projects=[dict(id=str(project.id), order_no=project.order_no,
                                                project_name=project.project_name, invoice_required=True,
                                                sub_client_id=str(children[index % 2]))])
    monkeypatch.setattr(settlement, 'ledger', lambda db, user, module, **kw: [deepcopy(raw[module])])
    return db, sender, receiver, outsider, client, raw


def refs(db, user, modules):
    rows = []
    for module in modules:
        unit = settlement.present(db, module, settlement.ledger(db, user, module))[0]
        rows.append(multi.UnitRef(client_id=unit['client_id'], unit_id=unit['id'],
                                  version=unit['invoice_version'], module=module))
    return rows


def draft_for(data):
    db, sender, receiver, _, client, raw = data
    selected = refs(db, sender, raw)
    preview = multi.preview(multi.Selection(unit_refs=selected), db, sender)
    draft = multi.Send(unit_refs=selected, subject_key='guangzhou', settings_revision=7,
                       expected_user_ids=[receiver.id], idempotency_key=uuid4(),
                       buyer_choices={str(client.id): 1},
                       project_revisions={p['id']: p['revision'] for p in preview['projects']})
    return preview, draft


def test_merge_send_receive_upload_and_deliver(mixed):
    db, sender, receiver, outsider, client, raw = mixed
    preview, draft = draft_for(mixed)
    assert preview['totals'] == {'CNY': '100.04'}
    assert {b['title'] for b in preview['projects'][0]['buyer_options']} == {'母客户', '子抬头1', '子抬头2'}
    assert len(draft.project_revisions) == 4
    sent = multi.send(draft, db, sender)
    assert sent['snapshot']['mode'] == 'multi'
    assert sent['snapshot']['request_number'].startswith('IR-')
    assert {item['buyer']['title'] for item in sent['snapshot']['projects']} == {
        preview['projects'][0]['buyer_options'][1]['title']}
    uid = UUID(sent['id'])
    assert multi.send(draft, db, sender)['id'] == sent['id']
    assert db.query(AppNotification).filter_by(related_entity_id=uid).count() == 1
    with pytest.raises(HTTPException) as denied:
        requests.read(uid, db, outsider)
    assert denied.value.status_code == 403
    upload = requests.Action(revision=1, action='upload', project_id=UUID(sent['snapshot']['projects'][0]['id']),
                             proofs='同一张发票')
    with pytest.raises(HTTPException) as early:
        requests.update(uid, upload, db, receiver)
    assert early.value.status_code == 409
    received = requests.update(uid, requests.Action(revision=1, action='receive'), db, receiver)
    assert received['has_received_request']
    upload.revision = 2
    saved = requests.update(uid, upload, db, receiver)
    assert len(saved['invoices']) == 4
    assert {i['proofs'] for i in saved['invoices'].values()} == {'同一张发票'}
    for module, row in raw.items():
        unit = settlement.present(db, module, [deepcopy(row)])[0]
        settlement.attach_request_history(db, module, [unit])
        history, = unit['invoice_request_records']
        assert history['module'] == 'multi' and history['id'] == sent['id']
        current = unit['unit_invoice']
        assert current['multi_request_id'] == sent['id'] and current['multi_unit_count'] == 4
        assert {u['module'] for u in current['multi_units']} == set(raw)
        assert current['proofs'] == '同一张发票' and current['invoice_status'] == 'issued'
        assert current['events'][0]['module'] == 'multi'
        assert current['cycles'][-1]['multi_request_id'] == sent['id']
        project = UUID(row['ledger_root_ids'][0])
        if module == 'translation':
            assert db.query(FinanceRecord).filter_by(project_id=project).one().invoice_status == 'issued'
        else:
            owner = finance.record(db, 'project', project) if module == 'interpretation' else business.record(db, module, project)
            assert owner.payload['invoice']['proofs'] == '同一张发票'
    complete = requests.update(uid, requests.Action(revision=3, action='complete'), db, receiver)
    assert complete['completed_by']['at'].endswith('+08:00')
    final = requests.update(uid, requests.Action(revision=4, action='receive_completion'), db, sender)
    assert final['has_received_completion']
    notices = db.query(AppNotification).filter_by(related_entity_id=uid).all()
    assert len(notices) == 4 and all(n.title.startswith('多类项目') for n in notices)
    assert {n.recipient_user_id for n in notices} == {sender.id, receiver.id}


def test_single_entry_save_sync_delete_and_reject_stale(mixed):
    db, sender, receiver, _, client, raw = mixed
    _, draft = draft_for(mixed)
    uid = UUID(multi.send(draft, db, sender)['id'])
    data = multi.CombinedInvoice(unit_refs=refs(db, sender, ['annotation']), invoice_status='issued',
                                  proofs='财务登记', customer_sent=True)
    saved = multi.save_invoice(uid, data, db, sender)
    assert len(saved['items']) == 4
    assert all(item['unit_invoice']['customer_sent'] for item in saved['items'])
    with pytest.raises(HTTPException) as stale:
        multi.save_invoice(uid, data, db, sender)
    assert stale.value.status_code == 409
    ref = refs(db, sender, ['translation'])[0]
    settlement.save_unit(db, sender, ref.module, client.id,
                         settlement.UnitWrite(unit_id=ref.unit_id, version=ref.version, proofs=''))
    current = requests.read(uid, db, receiver)
    assert all(not invoice['proofs'] for invoice in current['invoices'].values())
    assert current['proof_deletions'][0]['proofs'] == '财务登记'
    requests.update(uid, requests.Action(revision=3, action='receive'), db, receiver)
    with pytest.raises(HTTPException) as missing:
        requests.update(uid, requests.Action(revision=4, action='complete'), db, receiver)
    assert missing.value.status_code == 422
    assert all(not settlement.present(db, key, [deepcopy(raw[key])])[0]['unit_invoice']['proofs'] for key in raw)


def test_delete_storage_round_updates_all_merged_items_then_allows_replacement(mixed):
    from invoice_proof_deletions import remove_cycle
    db, sender, receiver, _, client, raw = mixed
    _, draft = draft_for(mixed)
    uid = UUID(multi.send(draft, db, sender)['id'])
    registration = multi.CombinedInvoice(unit_refs=refs(db, sender, ['annotation']),
                                         invoice_status='issued', proofs='合开票据', customer_sent=True)
    multi.save_invoice(uid, registration, db, sender)
    ref = refs(db, sender, ['recruitment'])[0]
    removal = settlement.ProofRemoval(unit_id=ref.unit_id, version=ref.version, cycle=1)
    assert remove_cycle(db, sender, ref.module, client.id, removal) == {'deleted': 4}
    request = requests.read(uid, db, receiver)
    assert all(not item['proofs'] for item in request['invoices'].values())
    assert request['proof_deletions'][0]['proofs'] == '合开票据'
    for module in raw:
        unit = settlement.present(db, module, [deepcopy(raw[module])])[0]['unit_invoice']
        assert unit['invoice_status'] == 'issued' and unit['customer_sent'] and not unit['proofs']
        assert [e['proofs'] for e in unit['events'] if e['kind']=='invoice_proofs_deleted'] == ['合开票据']
    with pytest.raises(HTTPException) as stale:
        remove_cycle(db, sender, ref.module, client.id, removal)
    assert stale.value.status_code == 409
    registration.unit_refs = refs(db, sender, ['interpretation'])
    registration.proofs = '更正票据'
    saved = multi.save_invoice(uid, registration, db, sender)
    assert all(item['unit_invoice']['proofs']=='更正票据' for item in saved['items'])


def test_validate_identity_amounts_and_previews(mixed):
    db, sender, receiver, _, client, raw = mixed
    _, draft = draft_for(mixed)
    ref = draft.unit_refs[0]
    for invalid in ([ref, ref], [ref, draft.unit_refs[1].model_copy(update={'client_id': uuid4()})]):
        with pytest.raises(HTTPException) as bad:
            multi.preview(multi.Selection(unit_refs=invalid), db, sender)
        assert bad.value.status_code == 422
    with pytest.raises(HTTPException) as changed:
        multi.send(draft.model_copy(update={'expected_user_ids': [sender.id]}), db, sender)
    assert changed.value.status_code == 409
    raw['annotation']['ledger_amounts'] = {'USD': '30.01'}
    with pytest.raises(HTTPException) as stale:
        multi.send(draft, db, sender)
    assert stale.value.status_code == 409
    for invalid in ({'USD': '30.01'}, {}, {'CNY': '0.00'}, {'CNY': '10', 'USD': '20'}):
        raw['annotation']['ledger_amounts'] = invalid
        with pytest.raises(HTTPException) as bad:
            multi.preview(multi.Selection(unit_refs=refs(db, sender, raw)), db, sender)
        assert bad.value.status_code == 422
    assert not db.query(AppNotification).count()


def test_reject_split_and_no_partial_write_if_one_unit_changes(mixed):
    db, sender, _, _, client, raw = mixed
    _, draft = draft_for(mixed)
    sent = multi.send(draft, db, sender)
    single = sent['snapshot']['projects'][0]
    with pytest.raises(HTTPException) as split:
        settlement.record_issue_request(db, sender, [single], sent['snapshot'], uuid4(), single['module'])
    assert split.value.status_code == 409
    with pytest.raises(HTTPException) as legacy:
        settlement.check_project_requests(db, single['module'], [{
            'client_id': client.id, 'project_id': single['anchor_id']}])
    assert legacy.value.status_code == 409
    raw['recruitment']['ledger_amounts'] = {'CNY': '41.01'}
    data = multi.CombinedInvoice(unit_refs=refs(db, sender, ['translation']), invoice_status='issued', proofs='变更金额')
    with pytest.raises(HTTPException) as stale:
        multi.save_invoice(UUID(sent['id']), data, db, sender)
    assert stale.value.status_code == 409
    for module in raw:
        assert not settlement.present(db, module, [deepcopy(raw[module])])[0]['unit_invoice']['proofs']


def test_legacy_operations_by_same_user_do_not_hide_each_other():
    old = [dict(id='operator', name='开票人', at='2026-12-17T09:00:00+08:00', kind=kind)
           for kind in ['issue_requested','invoice_uploaded','invoice_issued']]
    normalized = settlement._ordered_events(old)
    assert len(normalized) == len(old) == len({event['id'] for event in normalized})
    assert settlement._ordered_events(normalized + old) == normalized
    assert all(event['actor_id'] == 'operator' for event in normalized)


@pytest.mark.parametrize('special', [False, True])
def test_real_four_ledgers_and_api_permissions(context, monkeypatch, special):
    from interpretation_finance_schemas import FinanceWrite
    from invoice_workflow import InvoiceSettings
    http, db, clients, granted, sender = context
    monkeypatch.setattr(requests, 'commit_notices', lambda db, notices: db.commit())
    http.app.include_router(finance.router)
    path = '/interpretation-customer-finance/invoice-requests'
    client, annotation, recruitment = seed(db)
    translation_project(db, client, '987', fixed=True)
    response = http.put(f'/clients/{client.id}/statement-preference', json={'revision': 0, 'tax_included': True})
    assert response.status_code == 200, response.text
    db.add(ClientInvoiceProfile(client_id=client.id, data={'title': '合开测试'}, revision=1))
    db.add(InvoiceSettings(key='invoice:guangzhou', user_ids=[str(sender.id)], revision=3))
    oral = InterpretationProject(id=uuid4(), order_no='IP-261101-299', client_id=client.id, project_name='口译订单')
    db.add(oral)
    data = FinanceWrite(revision=0,
        settlement={'payment_method':'monthly','pricing_mode':'fixed','tax_basis':'incl_tax','invoice_required':True},
        fixed_totals=[{'amount':100,'tax_prices':{'total_incl_tax':100}}])
    db.add(finance.InterpretationCustomerFinance(project_id=oral.id, revision=1, payload=data.model_dump(
        mode='json', exclude={'revision','update_library','library_revision','sync_confirmed'})))
    for module, project in [('annotation', annotation), ('recruitment', recruitment)]:
        payload = business.record(db,module,project.id).payload
        payload.update(salary_pricing=False)
        payload['rates'][0].update(amount='100',quantity='1',tax_prices={'unit_price_incl_tax':'100'})
        payload['settlement'].update(invoice_required=True,tax_basis='incl_tax')
        if special and module=='annotation':
            payload['settlement']['payment_method']='special'
        business.append(db,module,project,payload,sender)
    db.commit()
    if special:
        import business_finance_source as source
        import interpretation_statement_workspace as workspace
        monkeypatch.setattr(finance,'user_has_permission',lambda *_:True)
        token=source.MODULE.set('annotation')
        try:
            state=workspace.write(annotation.id, workspace.Write(revision=0,mode='special',action='generate',
                months=['2026-11'],project_ids=[annotation.id]), db,sender)
            board=next(board for board in state['documents'] if board['statement']['rows'])
            workspace.write(annotation.id, workspace.Write(revision=state['revision'],mode='special',action='edit_row',
                board_id=board['id'],difference_reason='客户折让',
                data={'row_id':board['statement']['rows'][0]['line_id'],'fields':{'subtotal':'75'}}),db,sender)
        finally:
            source.MODULE.reset(token)
    modules = ['translation','interpretation','annotation','recruitment']
    selected = refs(db, sender, modules)
    payload = {'unit_refs':[ref.model_dump(mode='json') for ref in selected]}
    assert http.post(path+'/multi/preview', json=payload).status_code == 403
    granted.add('finance:write')
    response = http.post(path+'/multi/preview', json=payload)
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview['totals'] == {'CNY':'805.00' if special else '830.00'}
    draft = dict(**payload, subject_key='guangzhou', settings_revision=3, expected_user_ids=[str(sender.id)],
        project_revisions={p['id']:p['revision'] for p in preview['projects']}, idempotency_key=str(uuid4()))
    response = http.post(path+'/multi/send', json=draft)
    assert response.status_code == 200, response.text
    uid = response.json()['id']
    latest = refs(db, sender, ['recruitment'])[0]
    response = http.put(f'{path}/multi/request/{uid}/invoice', json={
        'unit_refs':[latest.model_dump(mode='json')], 'invoice_status':'issued', 'proofs':'合开发票附件'})
    assert response.status_code == 200, response.text
    assert {item['module'] for item in response.json()['items']} == set(modules)
    assert all(item['unit_invoice']['proofs']=='合开发票附件' for item in response.json()['items'])
    if special:
        storage = finance.record(db, 'client', client.id)
        original = next(item for item in storage.payload['_oral_workspace']['boards'] if item['id']==board['id'])
        assert original['invoice']['proofs'] == '合开发票附件'
        assert storage.payload['_oral_invoice_requests'][uid]['invoices']
