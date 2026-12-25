"""开票资料、主体目录和客户项目记录隔离测试。"""
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
from tools.apply_invoice_parties_migration import apply_migration
import invoice_parties as parties
import translation_customer_finance as finance
import translation_project_invoices as invoices


def setup(context):
    http,db,clients,permissions,actor=context
    apply_migration(db.connection());db.commit()
    http.app.include_router(parties.router);http.app.include_router(finance.router)
    return http,db,clients,permissions,actor


def test_records_include_oral_unit_with_proof_and_respect_access(context, monkeypatch):
    from uuid import uuid4
    from interpretation_models import InterpretationProject
    import invoice_settlement_units as units

    http, db, clients, permissions, _ = setup(context)
    client = clients[0]
    oral = InterpretationProject(id=uuid4(), client_id=client.id, order_no='IP-261022-005',
                                 project_name='口译测试', project_status='ended')
    db.add(oral)
    project(db, client)
    db.commit()
    member = dict(id=str(oral.id), order_no=oral.order_no, project_name=oral.project_name,
                  invoice_required=True, invoice_status='unissued', billing_totals={'CNY': '3600.00'})
    unit = dict(id='individual', client_id=str(client.id), audit_projects=[member])
    monkeypatch.setattr(units, 'ledger', lambda *args, **kwargs: [unit])
    from types import SimpleNamespace
    original = units.present
    saved = {units.storage_key('interpretation', unit): dict(invoice_status='issued', proofs='口译凭证')}
    owner = SimpleNamespace(payload={'_financial_invoice_units': saved})
    monkeypatch.setattr(units, 'present', lambda db, module, rows: original(
        db, module, rows, owners={client.id: owner}))
    path = f'/invoice-parties/clients/{client.id}/records'
    result = http.get(path, params=dict(skip=1, limit=1)).json()
    assert result['total'] == result['summary']['projects'] == 2
    assert result['summary']['issued'] == 1
    row, = result['items']
    assert row['module'] == 'interpretation' and row['invoice_proofs'] == '口译凭证'
    assert http.get(path, params=dict(keyword='IP-261022', invoice_status='issued',
                                      invoice_buyer='client', required=True)).json()['items'] == [row]
    assert http.get(path, params=dict(keyword='口译', invoice_buyer='sub_clients')).json()['total'] == 0
    permissions.remove('projects:read')
    assert http.get(path, params=dict(keyword='口译')).json()['total'] == 0


def test_multiple_client_invoice_profiles_survive_refresh_and_legacy_updates(context):
    http,db,clients,_,_=setup(context)
    path=f'/invoice-parties/clients/{clients[0].id}'
    data=dict(revision=0,party={'title':'默认抬头'},parties=[{'title':'默认抬头'},{'title':'第二抬头','tax_number':'SECOND'}],subject_key='guangzhou',subject_keys=['guangzhou','shenzhen'])
    response=http.put(path,json=data)
    assert response.status_code==200,response.text
    assert response.json()['subject_keys']==['guangzhou','shenzhen']
    assert http.get(path).json()['parties'][1]['tax_number']=='SECOND'
    response=http.put(path,json=dict(revision=1,party={'title':'更新默认'},subject_key='guangzhou'))
    assert response.status_code==200,response.text
    assert len(response.json()['parties'])==2


def test_three_subjects_blank_and_migration_repeat_preserves_filled_data(context):
    http,db,_,permissions,_=setup(context)
    values=http.get('/invoice-parties/subjects').json()['items']
    assert [item['name'] for item in values]==['广州信实翻译服务有限公司','广州信实翻译服务有限公司深圳分公司','广州信实翻译服务有限公司上海分公司']
    assert all(not item['complete'] and not item['party']['tax_number'] for item in values)
    permissions.add('system:organization:write')
    data={**values[0]['party'],'tax_number':'TEST-GZ','bank':'测试银行'}
    saved=http.put('/invoice-parties/subjects/guangzhou',json={'revision':1,'party':data})
    assert saved.status_code==200,saved.text
    assert saved.json()['updated_at'].endswith('+08:00')
    apply_migration(db.connection());db.commit();db.expire_all()
    assert parties.subject(db,'guangzhou')['party']['tax_number']=='TEST-GZ'
    assert http.put('/invoice-parties/subjects/guangzhou',json={'revision':1,'party':data}).status_code==409


def test_client_profile_subject_live_join_and_permissions(context):
    http,db,clients,permissions,_=setup(context)
    path=f'/invoice-parties/clients/{clients[0].id}'
    assert http.get(path).json()['revision']==0
    saved=http.put(path,json={'revision':0,'party':{'title':'测试开票抬头','tax_number':'TEST-TAX','address':'测试注册地址','bank_account':'TEST-ACCOUNT'},'subject_key':'shenzhen','invoice_kind':'special'})
    assert saved.status_code==200,saved.text
    assert saved.json()['subject']['name']=='广州信实翻译服务有限公司深圳分公司'
    assert http.put(path,json={'revision':0,'party':{'title':'过期修改'}}).status_code==409
    permissions.add('system:organization:write')
    http.put('/invoice-parties/subjects/shenzhen',json={'revision':1,'party':{'tax_number':'TEST-SZ','bank':'主体新银行'}})
    assert http.get(path).json()['subject']['party']['bank']=='主体新银行'
    permissions.remove('clients:write');permissions.remove('system:organization:write')
    assert http.put(path,json={'revision':1,'party':{'title':'无权修改'}}).status_code==403
    assert http.put('/invoice-parties/subjects/shenzhen',json={'revision':2,'party':{}}).status_code==403
    assert http.get(path).json()['party']['title']=='测试开票抬头'


def test_sub_client_profile_is_independent_and_filters_project_records(context):
    from uuid import uuid4
    from models import SubClient
    from tools.apply_sub_client_invoice_profile_migration import apply_migration as apply_sub_profile
    from translation_document_requirements import TranslationProjectDocuments

    http, db, clients, _, _ = setup(context)
    parties.SubClientInvoiceProfile.__table__.drop(db.connection(), checkfirst=True)
    apply_sub_profile(db.connection())
    apply_sub_profile(db.connection())
    child = SubClient(id=uuid4(), parent_client_id=clients[0].id, sub_client_code='SUB-INV',
                      client_name='分支开票对象', client_short_name='分支')
    db.add(child)
    db.commit()
    root = '/invoice-parties/clients'
    path = f'{root}/{clients[0].id}'
    child_path = f'{path}/sub-clients/{child.id}'
    assert http.get(f'{root}/{clients[1].id}/sub-clients/{child.id}').status_code == 404
    assert http.get(f'{path}/buyers').json()['sub_clients'][0]['id'] == str(child.id)
    assert http.put(path, json={'revision': 0, 'party': {'title': '主客户抬头'}}).status_code == 200
    payload = {'revision': 0, 'party': {'title': '子客户抬头'},
               'subject_key': 'shenzhen', 'invoice_type': 'electronic_special'}
    assert http.put(child_path, json=payload).status_code == 200
    assert http.put(child_path, json=payload).status_code == 409
    assert http.get(child_path).json()['party']['title'] == '子客户抬头'
    assert http.get(path).json()['party']['title'] == '主客户抬头'

    parent_order = project(db, clients[0], 'INV-PARENT', fixed=True)
    child_order = project(db, clients[0], 'INV-CHILD', fixed=True)
    child_order.sub_client_id = child.id
    db.commit()
    rows = f'{path}/records'
    assert http.get(rows, params={'invoice_buyer': 'client'}).json()['items'][0]['id'] == str(parent_order.id)
    for buyer in ('sub_clients', str(child.id)):
        response = http.get(rows, params={'invoice_buyer': buyer})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['total'] == result['summary']['projects'] == 1
        row = result['items'][0]
        assert row['id'] == str(child_order.id)
        assert row['invoice_buyer_name'] == '分支'
        assert row['invoice_selection']['subject_key'] == 'shenzhen'
        assert row['invoice_selection']['invoice_type'] == 'electronic_special'
    db.add(TranslationProjectDocuments(project_id=child_order.id, quotation_data={'_payment_method': 'special'}))
    db.commit()
    special = http.get(rows, params={'invoice_buyer': str(child.id), 'settlement_scope': 'special'})
    assert special.status_code == 200, special.text
    assert [row['id'] for row in special.json()['items']] == [str(child_order.id)]
    combined = http.get(rows, params={'invoice_buyer': str(child.id)}).json()
    assert combined == special.json()
    assert combined['items'][0]['special'] and combined['items'][0]['invoice_buyer_name'] == '分支'
    assert http.get(rows, params={'invoice_buyer': 'client', 'settlement_scope': 'special'}).json()['total'] == 0


def test_combined_records_preserve_invoice_order_scope_and_paginate_once(context):
    from uuid import uuid4
    from models import TranslationSubOrder
    from translation_document_requirements import TranslationProjectDocuments

    http, db, clients, permissions, actor = setup(context)
    permissions.add('projects:write')
    regular = project(db, clients[0], 'REG', fixed=True)
    root = project(db, clients[0], 'SPL', fixed=True)
    other = project(db, clients[1], 'ACL', fixed=True)
    child = TranslationSubOrder(id=uuid4(), parent_project_id=root.id, sub_order_no=root.order_no+'.001',
                                sub_project_name='票据专用附件', language_pair=root.language_pair)
    db.add_all([child, TranslationProjectDocuments(project_id=other.id, quotation_data={'_payment_method':'special'}),
                TranslationProjectDocuments(project_id=regular.id, quotation_data={
                    '_payment_method':'individual', '_invoice_required':False, '_invoice':{'proofs':'普通备注'},
                    '_invoice_selection':{'subject_key':'guangzhou','invoice_type':'paper_normal','revision':2},
                }),
                TranslationProjectDocuments(project_id=root.id, quotation_data={
                    '_payment_method':'special', '_invoice':{'proofs':'切换前的普通记录'},
                    '_special_settlement':{
                        str(root.id):{'invoice_status':'partial','proofs':'母单备注','invoice_required':True},
                        str(child.id):{'invoice_status':'issued','proofs':'子单备注','invoice_required':True,'tax_mode':'incl_tax'},
                    },
                })])
    db.commit()
    url = f'/invoice-parties/clients/{clients[0].id}/records'

    def records(**params):
        result = http.get(url, params=params)
        assert result.status_code == 200, result.text
        return result.json()

    combined = records()
    assert combined['summary'] == dict(projects=3,required=2,issued=1,partial=1,unissued=1,not_required=1)
    rows = {item['id']:item for item in combined['items']}
    assert combined['total'] == len(rows) == 3
    assert [records(limit=1,skip=index)['items'][0] for index in range(3)] == combined['items']
    assert records(settlement_scope='standard')['items'] == [rows[str(regular.id)]]
    assert records(settlement_scope='special')['items'] == [rows[str(root.id)], rows[str(child.id)]]
    assert rows[str(regular.id)]['invoice_proofs'] == '普通备注'
    assert not rows[str(regular.id)]['special']
    assert rows[str(regular.id)]['invoice_selection']['order_invoice_type'] == 'paper_normal'
    assert rows[str(root.id)]['invoice_proofs'] == '母单备注'
    selected = rows[str(child.id)]
    assert selected['special'] and selected['root_id'] == str(root.id)
    assert selected['invoice_proofs'] == '子单备注' and selected['effective_billing_tax_mode'] == 'incl_tax'
    assert records(keyword='专用 spl.001')['items'] == [selected]
    assert records(required=True, invoice_status='issued')['items'] == [selected]

    selection = http.put('/invoice-parties/order-selections', json={'settlement_scope':'special','items':[{
        'project_id':selected['id'], 'subject_key':'shanghai', 'invoice_type':'electronic_special', 'revision':0,
    }]})
    assert selection.status_code == 200, selection.text
    invoice_url = f"/translation-customer-finance/project/{selected['root_id']}/invoice"
    args = dict(order_id=selected['id'], special=selected['special'])
    data = http.get(invoice_url, params=args).json()
    assert data['proofs'] == '子单备注'
    result = http.put(invoice_url, params=args, json={
        'version':data['version'], 'invoice_status':'issued', 'proofs':'新子单备注',
    })
    assert result.status_code == 200, result.text
    refreshed = {item['id']:item for item in records()['items']}
    assert refreshed[selected['id']]['invoice_proofs'] == '新子单备注'
    assert refreshed[selected['id']]['invoice_selection']['order_subject_key'] == 'shanghai'
    assert refreshed[str(root.id)] == rows[str(root.id)]
    assert refreshed[str(regular.id)] == rows[str(regular.id)]


def test_customer_project_records_scope_filters_summary_pagination(context):
    from translation_document_requirements import TranslationProjectDocuments

    http,db,clients,permissions,actor=setup(context);permissions.add('projects:write')
    first=project(db,clients[0],'INV-PROFILE-A',fixed=True)
    second=project(db,clients[0],'INV-PROFILE-B',fixed=True)
    pending=project(db,clients[0],'INV-PROFILE-C',fixed=True)
    no_need=project(db,clients[0],'INV-PROFILE-D',fixed=True)
    other=project(db,clients[1],'INV-PROFILE-OTHER',fixed=True)
    db.add(TranslationProjectDocuments(project_id=no_need.id,quotation_data={'_payment_method':'individual'}))
    db.commit()
    for row in (first,second,pending,other):
        current=finance.read(db,row.id)
        finance.save(db,actor,row.id,finance.PriceWrite(version=current['version'],order_id=row.id,pricing_mode='fixed',adjusted_total=500,adjusted_total_incl_tax=530,billing_tax_mode='incl_tax'))
    for row in (first,second,other):
        current=invoices.read(db,row.id)
        invoices.save(db,row.id,invoices.InvoiceWrite(version=current['version'],invoice_status='issued',proofs='该项目发票备注'),actor.id)
    path=f'/invoice-parties/clients/{clients[0].id}/records'
    pages=[http.get(path,params={'required':True,'invoice_status':'issued','skip':skip,'limit':1}).json() for skip in (0,1)]
    assert all(page['total']==2 for page in pages)
    assert {page['items'][0]['id'] for page in pages}=={str(first.id),str(second.id)}
    assert pages[0]['summary']=={'projects':4,'required':3,'issued':2,'partial':0,'unissued':2,'not_required':1}
    assert pages[0]['items'][0]['invoice_proofs']=='该项目发票备注'
    assert http.get(path,params={'required':False}).json()['items'][0]['id']==str(no_need.id)
    assert http.get(f'/translation-customer-finance/project/{first.id}/invoice').json()['client_id']==str(clients[0].id)


def test_invoice_subject_sync_preserves_order_invoice_type(context):
    http,db,clients,_,_=setup(context)
    order=project(db,clients[0],'INV-CHOICE',fixed=True)
    path=f'/invoice-parties/clients/{clients[0].id}'

    def selection():
        return http.get(f'{path}/records').json()['items'][0]['invoice_selection']

    assert selection()['invoice_type']=='electronic_normal'
    assert http.put(path,json={'revision':0,'party':{},'subject_key':'guangzhou',
                               'invoice_type':'electronic_special'}).status_code==200
    assert selection()['subject_key']=='guangzhou'
    assert http.get(f'/invoice-parties/orders/{order.id}/subject').json()['subject_key']=='guangzhou'
    assert selection()['invoice_type']=='electronic_special'
    override={'project_id':str(order.id),'revision':0,'subject_key':'shenzhen','invoice_type':'paper_normal'}
    assert http.put('/invoice-parties/order-selections',json={'items':[override]}).status_code==200
    revision=http.get(path).json()['revision']
    assert http.put(path,json={'revision':revision,'party':{},'subject_key':'shanghai',
                               'invoice_type':'paper_special'}).status_code==200
    assert selection()['subject_key']=='shanghai'
    assert http.get(f'/invoice-parties/orders/{order.id}/subject').json()['subject_key']=='shanghai'
    assert selection()['invoice_type']=='paper_normal'
    assert http.put('/invoice-parties/order-selections',json={'items':[override]}).status_code==409
    reset={**override,'revision':selection()['revision'],'subject_key':None,'invoice_type':None}
    assert http.put('/invoice-parties/order-selections',json={'items':[reset]}).status_code==200
    assert selection()['subject_key']=='shanghai'
    assert selection()['invoice_type']=='paper_special'


def test_batch_invoice_delivery_and_receipts(context):
    from io import BytesIO
    from uuid import uuid4
    from PIL import Image
    from sqlalchemy import event
    from department_models import Department
    from models import AppNotification, AppUser
    from routers import auth
    from routers.editor_screenshots import router as attachments
    import invoice_workflow as workflow

    http, db, clients, permissions, sender = setup(context)
    http.app.include_router(workflow.router)
    http.app.include_router(attachments)
    permissions.update(('projects:write', 'system:users:write'))
    receiver = AppUser(id=uuid4(), username='invoice_qa_xiong', full_name='熊旺', password_hash='unused', department='客户部', is_active=True)
    db.add_all([receiver, Department(name='客户部')])
    db.commit()
    @event.listens_for(db, 'before_flush')
    def emulate_postgres_user_id(session, _context, _instances):
        for user in session.new:
            if isinstance(user, AppUser) and user.id is None:
                user.id = uuid4()
    created = http.post('/invoice-workflow/settings/test-recipient', json={'password':'Invoice-Test-Password-123'})
    assert created.status_code == 201, created.text
    test_account = db.query(AppUser).filter_by(username=workflow.TEST_RECIPIENT_USERNAME).one()
    assert test_account.department == '客户部'
    for subject_key in ('guangzhou','shenzhen','shanghai'):
        assert workflow.batch_settings(db,subject_key)['user_ids'] == [str(receiver.id),str(test_account.id)]
    assert db.get(workflow.InvoiceSettings,'invoice').user_ids is None

    project_ids = []
    for number, client, currency, amount in [
        ('BATCH-A', clients[0], 'CNY', '530.10'),
        ('BATCH-B', clients[1], 'CNY', '530.00'),
        ('BATCH-C', clients[0], 'CNY', '123.45'),
        ('BATCH-D', clients[0], 'USD', '25.00'),
    ]:
        row = project(db, client, number, fixed=True, currency=currency)
        current = finance.read(db, row.id)
        finance.save(db, sender, row.id, finance.PriceWrite(version=current['version'], order_id=row.id,
            pricing_mode='fixed', currency=currency, adjusted_total=500, adjusted_total_incl_tax=amount, billing_tax_mode='incl_tax'))
        project_ids.append(str(row.id))
    preview = http.post('/invoice-workflow/requests/preview', json={'project_ids':project_ids}).json()
    groups = preview['customer_groups']
    assert groups == [
        {'client_id': str(clients[0].id), 'project_ids': [project_ids[0], project_ids[2], project_ids[3]],
         'totals': {'CNY': '653.55', 'USD': '25.00'}},
        {'client_id': str(clients[1].id), 'project_ids': [project_ids[1]], 'totals': {'CNY': '530.00'}},
    ]
    assert {person['id'] for person in preview['recipients']} == {str(receiver.id), str(test_account.id)}
    payload = {'project_ids':project_ids, 'subject_key':'shenzhen', 'invoice_type':'electronic_special',
        'tax_rate':6, 'settings_revision':preview['settings_revision'],
        'expected_user_ids':[person['id'] for person in preview['recipients']], 'idempotency_key':str(uuid4()), 'note':'测试开票说明'}
    assert http.post('/invoice-workflow/requests/batch', json=payload).status_code == 422
    payload['tax_rate'] = 3
    result = http.post('/invoice-workflow/requests/batch', json=payload)
    assert result.status_code == 200, result.text
    request_id = result.json()['id']
    assert http.post('/invoice-workflow/requests/batch', json=payload).json()['id'] == request_id
    assert db.query(AppNotification).filter_by(notification_type='invoice_request').count() == 2

    url = f'/invoice-workflow/requests/{request_id}'
    http.app.dependency_overrides[auth.get_current_user] = lambda: test_account
    permissions.clear()
    request = http.get(url).json()
    assert request['is_recipient']
    assert request['customer_groups'] == groups
    for _ in range(2):
        assert http.post(url + '/receipts', json={}).status_code == 200
    assert db.query(AppNotification).filter_by(notification_type='invoice_receipt').count() == 1
    invoice_url = f'{url}/projects/{project_ids[0]}/invoice?combined=true'
    invoice = http.get(invoice_url).json()
    assert invoice['totals'] == groups[0]['totals']
    buffer = BytesIO()
    Image.new('RGB', (16, 16), 'white').save(buffer, 'PDF')
    attachment = http.post('/editor-screenshots/invoice-pdf', data={'request_id':request_id},
        files={'file':('invoice.pdf', buffer.getvalue(), 'application/pdf')})
    assert attachment.status_code == 201, attachment.text
    proof = f"![截图]({attachment.json()['reference']})"
    saved = http.put(invoice_url, json={'version':invoice['version'], 'invoice_status':'issued','proofs':proof})
    assert saved.status_code == 200, saved.text
    http.app.dependency_overrides[auth.get_current_user] = lambda: receiver
    other_recipient_view = http.get(invoice_url)
    assert other_recipient_view.status_code == 200, other_recipient_view.text
    assert other_recipient_view.json()['invoice_status'] == 'issued'
    assert other_recipient_view.json()['proofs'] == proof
    assert other_recipient_view.json()['version'] == saved.json()['version']
    http.app.dependency_overrides[auth.get_current_user] = lambda: sender
    requester_view = http.get(invoice_url)
    assert requester_view.status_code == 200 and requester_view.json()['proofs'] == proof
    http.app.dependency_overrides[auth.get_current_user] = lambda: test_account
    delivery_url = f'{url}/projects/{project_ids[0]}/deliver?combined=true'
    for _ in range(2):
        delivered = http.post(delivery_url, json={'version':saved.json()['version']})
        assert delivered.status_code == 200, delivered.text
    assert db.query(AppNotification).filter_by(notification_type='invoice_delivered', recipient_user_id=sender.id).count() == 1
    assert {key for key, delivery in delivered.json()['snapshot']['deliveries'].items()
            if delivery['proofs'] == proof} == set(groups[0]['project_ids'])

    http.app.dependency_overrides[auth.get_current_user] = lambda: sender
    permissions.update(('projects:read', 'projects:write'))
    finance_url = f'/translation-customer-finance/project/{project_ids[0]}/invoice'
    issued = http.get(finance_url).json()
    assert issued['issued_by']['name'] == test_account.full_name
    assert issued['issued_notification']['at'].endswith('+08:00')
    marked = http.put(finance_url + '/customer-sent', json={'sent':True})
    assert marked.status_code == 200
    action = marked.json()['customer_sent']
    assert action['name'] == sender.full_name and action['at'].endswith('+08:00')
    assert http.put(finance_url + '/customer-sent', json={'sent':True}).json()['customer_sent'] == action
    rows = http.get('/translation-customer-finance/page', params={'include_invoice_status':True,
                    'payment_project_id':project_ids[0]}).json()['items']
    assert rows[0]['customer_sent'] == action and rows[0]['issued_notification'] == issued['issued_notification']
    received = http.post(url + '/receipts', json={'project_id':project_ids[0]})
    assert received.status_code == 200
    delivery = received.json()['snapshot']['deliveries'][project_ids[0]]
    assert delivery['proofs'] == proof and delivery['receipt']['at'].endswith('+08:00')
    assert all(received.json()['snapshot']['deliveries'][key]['receipt'] == delivery['receipt']
               for key in groups[0]['project_ids'])
    assert db.query(AppNotification).filter_by(notification_type='invoice_receipt', recipient_user_id=test_account.id).count() == 1

    http.app.dependency_overrides[auth.get_current_user] = lambda: receiver
    assert http.post(url + '/receipts', json={}).status_code == 200
    second_invoice_url = f'/translation-customer-finance/project/{project_ids[1]}/invoice'
    pending = http.get(second_invoice_url).json()
    assert pending['can_notify_requester'] is True
    attached = http.post('/editor-screenshots/invoice-pdf',
        files={'file':('second.pdf', buffer.getvalue(), 'application/pdf')}).json()
    second_saved = http.put(second_invoice_url, json={'version':pending['version'], 'invoice_status':'issued',
        'proofs':f"![截图]({attached['reference']})"})
    assert second_saved.status_code == 200
    notify_url = f'/invoice-workflow/projects/{project_ids[1]}/notify-issued'
    assert http.post(notify_url, json={'version':second_saved.json()['version']}).json()['notified'] == 1
    assert http.get(second_invoice_url).json()['issued_notification']['name'] == receiver.full_name
    assert http.get(second_invoice_url).json()['can_notify_requester'] is False
