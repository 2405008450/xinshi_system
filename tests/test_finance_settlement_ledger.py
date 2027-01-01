"""查账追账以结算单元计数和计费，所有写操作均在隔离数据库。"""
from decimal import Decimal
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
from tests.test_customer_statement_workspace import setup,imported,change
from translation_document_requirements import save as documents
import translation_customer_finance as finance


def test_process_evidence_is_independent_of_payment_amount_and_notes(setup):
    from uuid import uuid4
    from finance_payment_screenshots import Receipt
    from translation_payment_confirmation import TranslationPaymentConfirmation
    http, db, clients, _, actor, *_ = setup
    http.app.include_router(finance.router)
    first, second = [project(db, clients[0], n, '2026-11').id for n in ('081', '082')]
    proof = f'![截图](screenshot://{uuid4()})'
    db.add(TranslationPaymentConfirmation(project_id=first, proofs=proof, is_paid=True))
    db.add(TranslationPaymentConfirmation(project_id=second, proofs='已付款', is_paid=True))
    db.add(Receipt(account='gz_gf',created_by=actor.id,content='test',results={'_incoming':[
        {'target':{'module':'translation','roots':[str(first),str(second)]},
         'registered_link':{'payment_id':f'translation:project:{second}:full'}},
        {'target':{'module':'translation','roots':[str(first)]},'excluded':True,
         'registered_link':{'payment_id':f'translation:project:{first}:full'}}
    ]}))
    db.commit()
    result=http.get('/translation-customer-finance/page',params={'load_stage':'process'})
    assert result.status_code==200, result.text
    flags={row['id']:(row['has_payment_proof'],row['has_incoming']) for row in result.json()['items']}
    assert flags[str(first)]==(True,False)
    assert flags[str(second)]==(False,True)
    assert proof not in result.text


def test_process_transfer_screenshots_are_independent_and_show_partial_gaps():
    from finance_ledger_audit import payment_proof_flags,process_row
    from uuid import uuid4
    image=f'![截图](screenshot://{uuid4()})'
    def timing(proof):
        return {'transfer':{'proofs':proof}}
    assert payment_proof_flags(dict(confirmation=dict(proofs=image,payment_timing=timing('说明'))))=={'customer','missing'}
    assert payment_proof_flags(dict(confirmation=dict(payment_details_timing={'1':timing(image)})))=={'transfer'}
    assert payment_proof_flags(dict(confirmation=dict(full_receipts=[
        dict(proofs=image,payment_timing=timing(image)),dict(payment_timing=timing(''))])))=={'customer','transfer','missing'}
    flags=dict(transfer_enabled=True,has_transfer_proof=True,missing_transfer_proof=True)
    assert process_row(dict(flags,payload=image))==dict(flags,children=[])


def test_process_evidence_business_modules(environment):
    from uuid import uuid4
    from finance_ledger_audit import attach_process_payments
    db=environment[0]
    proof=f'![截图](screenshot://{uuid4()})'
    for module in ('interpretation','annotation','recruitment'):
        row=dict(id=str(uuid4()), client_id=str(uuid4()), payload={'payment_registration':{
            'confirmation':{'proofs':'纯备注','receipt_proofs':proof},'payments':[{'proofs':proof}]}})
        attach_process_payments(db,module,[row])
        assert row['has_payment_proof'] and not row['has_incoming']
        row['payload']['payment_registration']['payments']=[]
        attach_process_payments(db,module,[row])
        assert not row['has_payment_proof']
        row['payload']['payment_registration']['payments']=[
            dict(payment_timing={'transfer':{'proofs':proof}}),
            dict(payment_timing={'transfer':{'proofs':'只有文字'}})]
        attach_process_payments(db,module,[row])
        assert row['transfer_enabled'] and row['has_transfer_proof'] and row['missing_transfer_proof']
        assert not row['has_payment_proof']


def query(setup,**params):
    http=setup[0]
    if not any(getattr(route,'path','')=='/translation-customer-finance/page' for route in http.app.routes):http.app.include_router(finance.router)
    response=http.get('/translation-customer-finance/page',params={'ledger_view':True,'include_payment_status':True,**params})
    assert response.status_code==200,response.text
    return response.json()


def test_customer_batches_preserve_statements_and_process_flags(setup):
    import business_finance
    http,db,clients,_,user,*_=setup
    imported(setup)
    project(db,clients[1],'026','2026-11')
    http.app.include_router(business_finance.router)
    expected=query(setup,ledger_audit=True,audit_customer_groups=True,include_invoice_status=True)
    units=[]
    for skip in (0,1):
        response=http.get('/business-finance/ledger/customers/page',params={'module':'translation','only_mine':False,'skip':skip,'limit':1})
        assert response.status_code==200,response.text
        batch=response.json()
        assert batch['total']==2 and batch['next_skip']==skip+1
        units.extend(batch['sources'][0]['units'])
    def totals(rows):
        return {row['id']:(sorted(row['ledger_root_ids']),row['ledger_amounts']) for row in rows}
    assert len(units)==len(expected['items'])
    assert totals(units)==totals(expected['items'])
    url='/translation-customer-finance/page'
    original=http.get(url,params={'ledger_audit':True}).json()
    pages=[http.get(url,params={'load_stage':'process','skip':skip,'limit':1}).json() for skip in range(3)]
    assert all(p['total']==3 for p in pages)
    def flags(items):
        return {r['id']:(r['ledger_word_count_filled'],r['ledger_unit_price_filled'],r['statement_status']) for r in items}
    assert flags([p['items'][0] for p in pages])==flags(original['items'])


def test_audit_missing_manager_and_month_are_empty():
    from finance_audit_presentation import filter_units, project
    units=[{'audit_projects':[project({'billing_month':None,'client_primary_manager_names':None})]}]
    for field in ('manager','period'):
        assert filter_units(units,'{"'+field+'":{"op":"is_empty"}}')==units
        assert filter_units(units,sort=field+':ascending')==units


def test_statement_is_one_unit_and_total_is_all_pages(setup):
    imported(setup)
    data=query(setup,billing_months=['2026-10','2026-11'],limit=1)
    assert data['total']==1
    unit=data['items'][0]
    assert unit['ledger_kind']=='statement'
    assert len(unit['audit_projects'])==2
    assert {item['id'] for item in unit['audit_projects']}==set(unit['ledger_root_ids'])
    assert len(unit['ledger_orders'])==2
    assert unit['ledger_amounts']=={'CNY':'623.40'}
    assert data['settlement_summary']['billing_totals']=={'CNY':'623.40'}
    response=setup[0].get(f"/translation-statement-workspaces/{setup[2][0].id}/ledger-orders",params=[('months','2026-10'),('months','2026-11')])
    assert response.status_code==200,response.text
    assert len(response.json()['items'])==2


def test_audit_customer_groups_include_metadata_and_filter_before_paging(setup):
    import json
    from tests.test_customer_statements import project
    http,db,clients,_,actor,first,second=setup
    project(db,clients[1],'AUDIT-OTHER',month='2026-11',fixed=True)
    for order in (first,second):
        documents(db,order,payment_method='individual',statement_required=False,actor_id=actor.id)
    db.commit()
    data=query(setup,ledger_audit=True,audit_customer_groups=True,limit=1)
    assert data['total']==2
    assert len({item['client_id'] for item in data['items']})==1
    assert all(item['audit_projects'] for item in data['items'])
    assert all('ledger_client_orders' not in item and item['ledger_orders'] for item in data['items'])
    selected=clients[1].client_short_name
    filtered=query(setup,ledger_audit=True,audit_customer_groups=True,limit=1,audit_filters=json.dumps({'customer':selected}))
    assert filtered['total']==1
    assert {item['client_id'] for item in filtered['items']}=={str(clients[1].id)}
    assert filtered['settlement_summary']['unit_count']==len(filtered['items'])


def test_statement_and_merged_ledger_include_each_projects_current_finance_notes(setup):
    _,db,_,_,actor,first,second=setup
    for project,label in [(first,'一'),(second,'二')]:
        current=finance.read(db,project.id)
        finance.save_table_cell(db,actor,project.id,finance.TablePatch(version=current['version'],order_id=project.id,
            explanation='内部说明'+label,customer_explanation='客户说明'+label))
    imported(setup)
    unit=query(setup,billing_months=['2026-10','2026-11'])['items'][0]
    notes={entry['order_no']:entry for entry in unit['ledger_notes']}
    assert notes[first.order_no]['explanation']=='内部说明一'
    assert notes[second.order_no]['customer_explanation']=='客户说明二'
    current=finance.read(db,first.id)
    finance.save_table_cell(db,actor,first.id,finance.TablePatch(version=current['version'],order_id=first.id,explanation='当前内部说明'))
    refreshed=query(setup,billing_months=['2026-10','2026-11'])['items'][0]
    assert next(entry for entry in refreshed['ledger_notes'] if entry['id']==str(first.id))['explanation']=='当前内部说明'


def test_monthly_groups_stay_separate_and_individual_is_one_unit(setup):
    _,db,clients,_,actor,first,second=setup
    documents(db,first,payment_method='monthly',actor_id=actor.id)
    documents(db,second,payment_method='monthly',actor_id=actor.id)
    third=project(db,clients[0],'THIRD',fixed=True)
    documents(db,third,payment_method='monthly',actor_id=actor.id)
    single=project(db,clients[0],'SINGLE',fixed=True)
    documents(db,single,payment_method='individual',actor_id=actor.id);db.commit()
    data=query(setup,billing_months=['2026-10','2026-11'],limit=1)
    assert data['total']==3 and len(data['items'])==1
    assert data['settlement_summary']['billing_totals']=={'CNY':'1623.40'}
    all_units=query(setup,billing_months=['2026-10','2026-11'],limit=100)['items']
    assert sorted(len(row['ledger_orders']) for row in all_units)==[1,1,2]
    assert sum(row['ledger_kind']=='project' for row in all_units)==1


def test_collection_terms_persist_for_client_and_guard_stale_edits(setup):
    http,db,clients,_,actor,first,second=setup
    original=first.customer_charge_items[0].unit_price_excl_tax
    path=f'/translation-statement-workspaces/{clients[0].id}/collection-terms'
    response=http.put(path,json={'revision':0,'value':'（验收后）2月结，月底付款'})
    assert response.status_code==200,response.text
    assert response.json()['updated_at'].endswith('+08:00')
    data=query(setup)
    assert all(unit['payment_terms']=='（验收后）2月结，月底付款' for unit in data['items'])
    assert http.put(path,json={'revision':0,'value':'旧窗口覆盖'}).status_code==409
    assert first.customer_charge_items[0].unit_price_excl_tax==original


def test_cross_month_statement_uses_statement_month_in_ledger(setup):
    http,db,clients,_,actor,first,second=setup
    state=imported(setup,['2026-10'])
    # 首账期选十月、出账归属选十二月，显式确认第二账期调整。
    body=dict(project_id=str(first.id),months=['2026-12'],project_months=['2026-10'],revision=state['revision'],confirmed=True)
    preview=http.post('/translation-statement-workspaces/import',json=body)
    assert preview.status_code==409,preview.text
    body['billing_adjustment_plan']=preview.json()['detail']['plan']
    generated=http.post('/translation-statement-workspaces/import',json=body)
    assert generated.status_code==200,generated.text
    data=query(setup,billing_months=['2026-12'])
    assert data['total']==1 and data['items'][0]['ledger_kind']=='statement'
    assert data['items'][0]['ledger_orders'][0]['order_no']==first.order_no
    detail=http.get(f'/translation-statement-workspaces/{clients[0].id}/ledger-orders',params={'months':'2026-12'})
    assert detail.status_code==200,detail.text
    assert detail.json()['items'][0]['order_no']==first.order_no
    october=query(setup,billing_months=['2026-10'])
    assert october['total']==0


def test_payment_difference_uses_cumulative_receipts_per_currency():
    from finance_settlement_ledger import payment_difference,settlement_summary
    assert payment_difference({'CNY':'120.00','USD':'9.00'},{'CNY':'200.00','USD':'7.00'})=={'CNY':'-80.00','USD':'2.00'}
    units=[{'ledger_amounts':{'CNY':'200.00'},'ledger_received_totals':{'CNY':'120.00'}},
           {'ledger_amounts':{'CNY':'50.00'},'ledger_received_totals':{'CNY':'60.00'}}]
    totals=settlement_summary(units)
    assert totals['received_totals']=={'CNY':'180.00'}
    assert totals['payment_difference_totals']=={'CNY':'-70.00'}


def test_rebate_saved_with_audit_and_stale_guard_without_changing_project(setup):
    http,db,clients,_,actor,first,second=setup
    before=first.customer_charge_items[0].unit_price_excl_tax
    unit=query(setup)['items'][0]
    path=f'/translation-statement-workspaces/{clients[0].id}/ledger-rebate'
    data=dict(unit_id=unit['id'],revision=0,recipient='测试返点人',rate='10',payment_status='partial',paid_amounts={'CNY':'1.00'},note='隔离记账')
    response=http.put(path,json=data)
    assert response.status_code==200,response.text
    value=response.json()
    assert value['amounts']=={key:f'{Decimal(amount)*Decimal("0.10"):.2f}' for key,amount in unit['ledger_amounts'].items()}
    assert value['remaining_amounts']=={key:f'{Decimal(amount)-Decimal(value["paid_amounts"].get(key,"0")):.2f}' for key,amount in value['amounts'].items()}
    assert value['updated_at'].endswith('+08:00') and value['actor_name']
    assert http.put(path,json=data).status_code==409
    saved=next(row for row in query(setup)['items'] if row['id']==unit['id'])
    assert saved['ledger_rebate']['paid_amounts']=={'CNY':'1.00'}
    data.update(revision=1,payment_status='full')
    full=http.put(path,json=data)
    assert full.status_code==200,full.text
    assert full.json()['paid_amounts']==full.json()['amounts']
    assert all(Decimal(amount)==0 for amount in full.json()['remaining_amounts'].values())
    data.update(revision=2,payment_status='partial',paid_amounts={'CNY':'999999'})
    assert http.put(path,json=data).status_code==422
    assert first.customer_charge_items[0].unit_price_excl_tax==before


def test_rebate_recipient_can_link_customer_or_child_contact_and_keep_manual_text(setup):
    from client_contact_people import ClientContactPerson
    from models import SubClient
    from uuid import uuid4
    http,db,clients,_,actor,first,second=setup
    child=SubClient(id=uuid4(),parent_client_id=clients[0].id,sub_client_code='REBATE-SUB',client_name='返点子客户',client_short_name='返点子客户')
    db.add(child)
    people=[ClientContactPerson(id=uuid4(),client_id=clients[0].id,contact_name='客户联系人',normalized_name='客户联系人',is_active=True,position=0),
            ClientContactPerson(id=uuid4(),sub_client_id=child.id,contact_name='子客户联系人',normalized_name='子客户联系人',is_active=True,position=0),
            ClientContactPerson(id=uuid4(),client_id=clients[1].id,contact_name='其他客户',normalized_name='其他客户',is_active=True,position=0)]
    db.add_all(people);db.commit()
    path=f'/translation-statement-workspaces/{clients[0].id}/ledger-rebate'
    options=http.get(path+'-contacts')
    assert options.status_code==200,options.text
    assert {row['id'] for row in options.json()['items']}=={str(people[0].id),str(people[1].id)}
    assert all(set(row)=={'id','name','sub_client_id','scope'} for row in options.json()['items'])
    unit=query(setup)['items'][0]
    data=dict(unit_id=unit['id'],revision=0,recipient='由服务器核实姓名',recipient_contact_id=str(people[1].id),rate='10')
    result=http.put(path,json=data)
    assert result.status_code==200,result.text
    assert result.json()['recipient']=='子客户联系人'
    assert result.json()['recipient_contact_id']==str(people[1].id)
    assert result.json()['remaining_amounts']==result.json()['amounts']
    data.update(revision=1,recipient_contact_id=str(people[2].id))
    assert http.put(path,json=data).status_code==422
    data.update(recipient_contact_id=None,recipient='手工填写返点人')
    result=http.put(path,json=data)
    assert result.status_code==200,result.text
    assert result.json()['recipient']=='手工填写返点人' and result.json()['recipient_contact_id'] is None
