"""对账单编排：仅在隔离内存数据库验证，不连接业务库。"""
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from openpyxl import load_workbook
from sqlalchemy import inspect
from tests.test_customer_statements import context,project
from tests.test_chat_participant_access import environment
import customer_statement_workspace as service
from tools.apply_customer_statement_workspace_migration import apply_migration,TABLES
from tests.statement_materials_support import STAMP


@pytest.fixture
def setup(context):
    http,db,clients,granted,user=context
    from tests.statement_materials_support import configure
    configure(db)
    granted.add('projects:write');http.app.include_router(service.router)
    first=project(db,clients[0],'001','2026-10');second=project(db,clients[0],'002','2026-11',fixed=True)
    return http,db,clients,granted,user,first,second


def imported(setup,months=None):
    http,_,_,_,_,first,_=setup
    response=http.post('/translation-statement-workspaces/import',json={'project_id':str(first.id),'months':months or ['2026-10','2026-11'],'revision':0,'confirmed':True})
    assert response.status_code==200,response.text
    return response.json()


def test_month_view_keeps_history_and_reuses_images(setup):
    http,db,clients,*_=setup
    original=imported(setup)
    url=f'/translation-statement-workspaces/{clients[0].id}'
    empty=http.get(url,params={'view_months':'2026-12'}).json()
    assert not empty['images'] and not empty['payload']['boards']
    assert all(doc['_summary'] for doc in empty['documents'])
    assert len(empty['documents'])==len(original['documents'])
    current=http.get(url,params={'view_months':'2026-10'}).json()
    assert current['images']
    visible=[doc for doc in current['documents'] if not doc.get('_summary')]
    assert visible and all('2026-10' in doc['statement']['months'] for doc in visible)
    cached=http.get(url,params={'view_months':'2026-10','known_images':','.join(current['images'])}).json()
    assert cached['images']=={} and cached['documents']==current['documents']
    restored=http.get(url).json()
    assert restored['revision']==original['revision']
    assert restored['payload']==original['payload']
    assert http.get(url,params={'view_months':'bad'}).status_code==422


def test_certificate_sync_uses_order_id_and_keeps_saved_snapshot(setup):
    from models import TranslationSubOrder, TranslationSubOrderChargeItem
    from translation_order_inheritance import TranslationOrderInheritance
    from word_count_schemas import WordCountMatrixPatch
    from word_count_service import patch_word_count_matrix

    http,db,clients,_,user,root,_ = setup
    clients[0].client_short_name = '凯琛留学教育'
    root.file_type_secondary = '成绩单'
    ids = [uuid4(),uuid4()]
    for i,uid in enumerate(ids, 1):
        child = TranslationSubOrder(id=uid,parent_project_id=root.id,sub_order_no=root.order_no+f'.{i:03}',
            sub_project_name='同名文件.pdf', language_pair='中文（简体）→英语（英国）',file_type_secondary='文本类型')
        child.customer_charge_items = [TranslationSubOrderChargeItem(id=uuid4(),sequence_no=1,item_name='翻译费',
            pricing_mode='fixed',currency='CNY',total_excl_tax=20,total_incl_tax=20,billing_month='2026-10')]
        db.add(child)
    db.flush()
    db.add(TranslationOrderInheritance(sub_order_id=ids[0],overrides={'certificate':{'category':'身份证'}}))
    db.commit()
    original = imported(setup,['2026-10'])
    document = original['documents'][0]
    def categories(state):
        return {row['task_id']:row['file_type_secondary'] for row in state['documents'][0]['statement']['rows']}
    assert categories(original) == {str(ids[0]):'身份证',str(ids[1]):''}
    assert all(row['language_pair']=='中文（简体）→英语（美国）' for row in document['statement']['rows'])
    for key,category in zip(ids,('毕业证/学位证','发票')):
        patch_word_count_matrix(db,'suborder',key,WordCountMatrixPatch(
            certificate={'category':category}),updated_by=user.id)
    path = f"/translation-statement-workspaces/{clients[0].id}"
    current = http.get(path).json()
    assert categories(current) == {str(ids[0]):'毕业证/学位证',str(ids[1]):'发票'}
    assert current['documents'][0]['statement']['totals'] == document['statement']['totals']
    summary = http.get(path,params={'mode':'parents'}).json()['documents'][0]['statement']['rows'][0]
    assert set(summary['file_type_secondary'].split('、')) == {'毕业证/学位证','发票'}
    params={'revision':original['revision'],'board_ids':document['id']}
    export = http.get(path+'/excel',params=params)
    assert export.status_code == 200, export.text
    sheet = load_workbook(BytesIO(export.content)).active
    cells = {cell.value for line in sheet for cell in line}
    assert {'毕业证/学位证','发票','中文（简体）→英语（美国）'} <= cells and '身份证' not in cells
    assert http.get(path+'/pdf',params=params).content.startswith(b'%PDF')
    original_tasks = service.workspace(db,clients[0].id).payload['tasks']
    assert original_tasks[str(ids[0])]['rows'][0]['file_type_secondary'] == '身份证'
    patch_word_count_matrix(db,'suborder',ids[0],WordCountMatrixPatch(certificate=None),updated_by=user.id)
    assert categories(http.get(path).json())[str(ids[0])] == ''


def test_new_statement_advances_period_and_rejects_active_duplicate(setup):
    state=imported(setup)
    original=state['documents'][0]
    original_tasks=deepcopy(state['payload']['tasks'])
    state=change(setup,state,'create_board',{'board_id':original['id'],'name':'下一期'})
    first,second=state['documents']
    assert [first['period_number'],second['period_number']]==[1,2]
    assert state['payload']['tasks']==original_tasks
    assert '第 1 期' in first['statement']['month']
    assert '第 2 期' in second['statement']['month']
    assert second['statement']['months']==['2026-10','2026-11']
    from translation_customer_finance import settlement_period_numbers
    _,db,clients,_,_,october,november=setup
    assert settlement_period_numbers(db,[(october.id,clients[0].id,'2026-10',{}),(november.id,clients[0].id,'2026-11',{})])=={october.id:1,november.id:1}
    state=change(setup,state,'create_board',{'board_id':second['id'],'name':'第三期'})
    third=state['documents'][2]
    assert third['period_number']==3
    change(setup,state,'set_board_period',{'board_id':third['id'],'period_number':2},expected=422)
    state=change(setup,state,'set_board_period',{'board_id':third['id'],'period_number':4})
    state=change(setup,state,'set_board_status',{'board_id':second['id'],'status':'void'})
    state=change(setup,state,'set_board_period',{'board_id':third['id'],'period_number':2})
    assert [board['period_number'] for board in state['documents'] if board['status']=='active']==[1,2]


@pytest.mark.parametrize('use_sub_client',[False,True])
def test_generation_marks_only_included_projects_statement_required(setup,use_sub_client):
    import crud
    import translation_customer_finance as finance
    import translation_document_requirements as documents
    from models import SubClient
    from sub_client_finance import write as write_sub_preferences
    from tools.apply_sub_client_finance_migration import apply_migration as create_sub_preferences

    http,db,clients,_,user,first,second=setup
    for order in (first,second):
        documents.save(db,order,statement_required=False,actor_id=user.id)
    if use_sub_client:
        create_sub_preferences(db.connection())
        child=SubClient(id=uuid4(),parent_client_id=clients[0].id,sub_client_code='SUB-GENERATED',client_name='generated child',client_short_name='generated child')
        db.add(child);db.flush();first.sub_client_id=child.id
        write_sub_preferences(db,child.id,{'statement_required':False},user.id)
    db.commit()
    failed=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(first.id),'months':['2026-10'],'revision':0,'confirmed':True,'board_id':'missing-board',
    })
    assert failed.status_code==404
    assert db.get(documents.TranslationProjectDocuments,first.id).statement_required is False
    imported(setup,['2026-10'])
    assert db.get(documents.TranslationProjectDocuments,first.id).statement_required is True
    assert db.get(documents.TranslationProjectDocuments,second.id).statement_required is False
    assert finance.read(db,first.id)['item']['statement_required'] is True
    assert crud.get_translation_project(db,first.id).statement_required is True
    changes=db.query(service.StatementWorkspaceHistory).filter_by(client_id=clients[0].id).order_by(service.StatementWorkspaceHistory.revision.desc()).first().changes
    assert changes['statement_requirements']==[{'project_id':str(first.id),'order_no':first.order_no,'before':False,'after':True}]
    # 已存在的历史对账单即使旧需求为否，也按实际生成记录展示为是；读取不回写旧记录。
    document=db.get(documents.TranslationProjectDocuments,first.id)
    document.statement_required=False;db.commit()
    assert finance.read(db,first.id)['item']['statement_required'] is True
    assert db.get(documents.TranslationProjectDocuments,first.id).statement_required is False


def test_sub_client_settlement_shares_preferences_and_groups_by_period(setup):
    from models import SubClient
    from tools.apply_sub_client_finance_migration import apply_migration as create_preferences
    import crud
    import translation_customer_finance as finance
    from translation_document_requirements import TranslationProjectDocuments

    http,db,clients,_,_,_,first=setup
    http.app.include_router(finance.router)
    create_preferences(db.connection())
    create_preferences(db.connection())
    client=clients[0]
    client.client_code='CL-261116-017'
    a=SubClient(id=uuid4(),parent_client_id=client.id,client_name='甲分部',client_short_name='甲部',
                sub_client_code=crud.generate_sub_client_code(db,client.id))
    db.add(a);db.flush()
    b=SubClient(id=uuid4(),parent_client_id=client.id,client_name='乙分部',client_short_name='乙部',
                sub_client_code=crud.generate_sub_client_code(db,client.id))
    db.add(b);db.commit()
    assert a.sub_client_code=='CL-261116-017.001'
    assert b.sub_client_code=='CL-261116-017.002'
    second=project(db,client,'003',fixed=True)
    third=project(db,client,'004',fixed=True)
    later=project(db,client,'005',fixed=True)
    for order,child in [(first,a),(second,a),(third,b),(later,a)]:
        order.sub_client_id=child.id
    db.add(TranslationProjectDocuments(project_id=later.id,quotation_revision=0,
        quotation_data={'_billing_period':{'month':'2026-11','number':2}}))
    db.commit()
    settings=f'/translation-customer-finance/sub-clients/{a.id}/preferences'
    saved=http.put(settings,json={'revision':0,'quotation_required':True,'statement_required':True,'tax_mode':'incl_tax'})
    assert saved.status_code==200,saved.text
    assert http.get(settings).json()['tax_mode']=='incl_tax'
    assert http.put(settings,json={'revision':0,'tax_mode':'excl_tax'}).status_code==409
    for order in (first,second,later):
        item=http.get(f'/translation-customer-finance/project/{order.id}').json()['item']
        assert item['payment_method']=='sub_client'
        assert item['quotation_required'] and item['statement_required']
        assert item['effective_billing_tax_mode']=='incl_tax'
    invoice_scope=http.get(f'/translation-customer-finance/project/{first.id}/invoice-scope').json()
    assert {item['id'] for item in invoice_scope['items']}=={str(first.id),str(second.id)}
    summary=http.get(f'/translation-customer-finance/project/{first.id}/payment-summary',params={'method':'sub_client'}).json()
    assert summary['order_count']==2
    assert http.get(f'/translation-customer-finance/project/{third.id}/payment-summary',params={'method':'sub_client'}).json()['order_count']==1
    preview=http.post('/translation-customer-finance/statement-preview',json={
        'client_id':str(client.id),'month':'2026-11','order_ids':[str(first.id),str(second.id),str(third.id)],
        'settlement_scope':'standard',
    })
    assert preview.status_code==200,preview.text
    assert {(item['client_name'],item['sub_client_name']) for item in preview.json()['settlement_previews']}=={
        (client.client_name,a.client_name),(client.client_name,b.client_name),
    }
    result=http.post('/translation-statement-workspaces/import',json={'client_id':str(client.id),
        'months':['2026-11'],'settlement_scope':'standard','revision':0,'confirmed':True})
    assert result.status_code==200,result.text
    active=[board for board in result.json()['documents'] if board['status']=='active']
    assert len(active)==1  # 所选月份统一生成一份单据，不再按来源账期自动拆单。
    statement=active[0]['statement']
    assert len(statement['rows'])==4
    assert (statement['client_name'],statement['client_code'])==(client.client_name,client.client_code)
    assert a.client_name in statement['sub_client_name'] and b.client_name in statement['sub_client_name']
    from customer_statements import excel_bytes
    sheet=load_workbook(BytesIO(excel_bytes(statement))).active
    assert client.client_name in sheet['A3'].value and a.client_name in sheet['A3'].value
    matching=http.get('/translation-customer-finance/statement-customer-groups',params={
        'billing_month':'2026-11','keyword':'甲分部','settlement_scope':'standard',
    }).json()['items']
    assert [child['id'] for child in matching[0]['sub_clients']]==[str(a.id)]
    assert matching[0]['sub_clients'][0]['statement_project_count']==3
    scoped=http.get('/translation-customer-finance/statement-customer-groups',params={'billing_month':'2026-11','keyword':'甲分部','settlement_scope':'standard','period_number':2}).json()['items']
    assert scoped[0]['sub_clients'][0]['statement_project_count']==1


def test_period_party_and_explicit_settlement_modes_are_independent(setup):
    from models import SubClient
    import translation_customer_finance as finance
    from customer_statement_defaults import CustomerStatementDefault, CustomerTranslationFinanceDefault
    from customer_statements import CustomerStatementPreference, build_statement
    from translation_document_requirements import TranslationProjectDocuments
    from translation_project_invoices import read as read_invoice

    http, db, clients, _, _, _, first = setup
    http.app.include_router(finance.router)
    client = clients[0]
    children = [SubClient(id=uuid4(), parent_client_id=client.id, client_name=name,
                          client_short_name=name, sub_client_code=code)
                for name, code in [('甲分部', 'PARTY-A'), ('乙分部', 'PARTY-B')]]
    db.add_all(children)
    db.flush()
    second = project(db, client, '003', fixed=True)
    independent = project(db, client, '004', fixed=True)
    other_period = project(db, client, '005', fixed=True)
    inherited = project(db, client, '006', fixed=True)
    for order, child, mode, period in [
        (first, children[0], 'monthly', 1), (second, children[1], 'monthly', 1),
        (independent, children[0], 'individual', 1), (other_period, children[0], 'monthly', 2),
        (inherited, children[1], None, 1),
    ]:
        order.sub_client_id = child.id
        db.add(TranslationProjectDocuments(project_id=order.id, quotation_revision=0, quotation_data={
            '_payment_method': mode, '_billing_period': {'month': '2026-11', 'number': period},
        }))
    db.add_all([
        CustomerStatementDefault(client_id=client.id, choice='required'),
        CustomerTranslationFinanceDefault(client_id=client.id, quotation_required=True),
        CustomerStatementPreference(client_id=client.id, tax_included=False),
    ])
    db.commit()
    path = f'/translation-customer-finance/sub-clients/{children[0].id}/settlement-party'
    period = {'month': '2026-11', 'period': 1}
    assert http.get(path, params=period).json()['party'] == 'sub_client'
    updated = http.put(path, json={**period, 'party': 'client', 'expected_party': 'sub_client'})
    assert updated.status_code == 200, updated.text
    assert http.put(path, json={**period, 'party': 'client', 'expected_party': 'sub_client'}).status_code == 409
    assert http.get(path, params={**period, 'period': 2}).json()['party'] == 'sub_client'

    assert finance.read(db, independent.id)['item']['payment_method'] == 'individual'
    item = finance.read(db, first.id)['item']
    assert item['payment_method'] == 'monthly'
    assert item['quotation_required'] and item['statement_required']
    assert item['effective_billing_tax_mode'] == 'excl_tax'
    assert not build_statement(db, first.id, None, '2026-11', 'project').get('sub_client_name')
    scope = http.get(f'/translation-customer-finance/project/{first.id}/invoice-scope').json()
    assert {item['id'] for item in scope['items']} == {str(first.id), str(second.id), str(inherited.id)}
    assert read_invoice(db, first.id)['sub_client_id'] is None
    assert read_invoice(db, other_period.id)['sub_client_id'] == str(children[0].id)
    assert read_invoice(db, second.id)['sub_client_id'] == str(children[1].id)
    projects = http.get(f'/translation-customer-finance/project/{first.id}/sub-client-period-projects').json()
    assert projects['month'] == '2026-11' and projects['period'] == 1
    assert {order['id'] for order in projects['items']} == {str(first.id), str(independent.id)}


def test_sub_client_invoice_setting_and_notes_share_the_preferences_endpoint(setup):
    from models import SubClient
    from tools.apply_sub_client_finance_migration import apply_migration as create_preferences
    import translation_customer_finance as finance

    http, db, clients, _, _, _, order = setup
    http.app.include_router(finance.router)
    create_preferences(db.connection())
    child = SubClient(id=uuid4(), parent_client_id=clients[0].id, client_name='开票分部',
                      client_short_name='开票分部', sub_client_code='DOCS-A')
    db.add(child)
    db.flush()
    order.sub_client_id = child.id
    db.commit()
    path = f'/translation-customer-finance/sub-clients/{child.id}/preferences'
    saved = http.put(path,json={'revision':0,'invoice_required':False,'document_notes':{'invoice':'请登记合同编号'}})
    assert saved.status_code == 200, saved.text
    assert http.get(path).json()['document_notes']['invoice'] == '请登记合同编号'
    tax_update = http.put(path,json={'revision':1,'tax_mode':'incl_tax'})
    assert tax_update.status_code == 200, tax_update.text
    assert tax_update.json()['invoice_required'] is False
    assert finance.read(db,order.id)['item']['invoice_required'] is False
    project_path = f'/translation-customer-finance/project/{order.id}'
    state = finance.read(db, order.id)
    updated = http.put(project_path, json={
        'version': state['version'], 'order_id': str(order.id), 'documents_only': True,
        'payment_method': 'individual', 'quotation_required': True, 'invoice_required': True,
    })
    assert updated.status_code == 200, updated.text
    preferences = http.get(path).json()
    assert preferences['quotation_required'] is True and preferences['invoice_required'] is True
    assert finance.read(db, order.id)['item']['payment_method'] == 'individual'


def test_sub_client_statement_subject_sync_is_isolated(setup):
    from models import SubClient
    from tools.apply_sub_client_finance_migration import apply_migration as create_preferences
    import translation_customer_finance as finance
    import statement_subject_sync as subjects

    http,db,clients,_,user,_,_=setup
    http.app.include_router(finance.router)
    create_preferences(db.connection())
    child=SubClient(id=uuid4(),parent_client_id=clients[0].id,client_name='subject child',
                    client_short_name='subject child',sub_client_code='SUB-SUBJECT')
    db.add(child);db.commit()
    subjects.write(db,user,clients[0].id,'guangzhou');db.commit()
    path=f'/translation-customer-finance/sub-clients/{child.id}/preferences'
    response=http.put(path,json={'revision':0,'statement_subject_key':'shanghai'})
    assert response.status_code==200,response.text
    assert http.get(path).json()['statement_subject_key']=='shanghai'
    assert subjects.read(db,clients[0].id)=='guangzhou'
    payload={'boards':[{'fields':{}},{'sub_client_id':str(child.id),'fields':{}}],
             subjects.KEY:{'client':'guangzhou',str(child.id):'shanghai'}}
    subjects.apply_defaults(db,payload)
    assert [board['fields']['subject_key'] for board in payload['boards']]==['guangzhou','shanghai']
    subjects.apply(db,payload,'shenzhen',child.id)
    assert [board['fields']['subject_key'] for board in payload['boards']]==['guangzhou','shenzhen']
    subjects.apply(db,payload,None,child.id)
    assert [board['fields']['subject_key'] for board in payload['boards']]==['guangzhou','guangzhou']


def change(setup,state,action,data,mode='children',expected=200,reason=''):
    http=setup[0]
    response=http.post(f"/translation-statement-workspaces/{state['client_id']}/actions",params={'mode':mode},json={'revision':state['revision'],'action':action,'data':data,'confirmed':True,'difference_reason':reason})
    assert response.status_code==expected,response.text
    return response.json()


def test_generation_versions_keep_order_combinations_and_amount_snapshots(setup):
    http,db,clients,_,_,first,second=setup
    path=f'/translation-statement-workspaces/{clients[0].id}'
    body={'client_id':str(clients[0].id),'months':['2026-10'],
          'order_ids':[str(first.id)],'confirmed':True,'revision':0}
    assert http.post(f'{path}/generation-status',json=body).json()=={'exists':False,'preview_generated':False,'direct_generated':False}
    original=http.post('/translation-statement-workspaces/import',json=body)
    assert original.status_code==200,original.text
    assert http.post(f'{path}/generation-status',json=body).json()=={'exists':True,'preview_generated':False,'direct_generated':True}
    before=original.json()['documents'][0]['statement']['totals']
    first.customer_charge_items[0].unit_price_excl_tax=200
    db.commit()
    repeated=http.post('/translation-statement-workspaces/import',json={**body,'revision':1})
    assert repeated.status_code==200,repeated.text
    assert repeated.json()['generation_saved']
    repeated_active=next(board for board in repeated.json()['documents'] if board['status']=='active')
    assert next(board for board in repeated.json()['documents'] if board['id']==original.json()['documents'][0]['id'])['status']=='void'

    other={**body,'months':['2026-11'],'order_ids':[str(second.id)],'revision':2}
    assert http.post(f'{path}/generation-status',json=other).json()=={'exists':False,'preview_generated':False,'direct_generated':False}
    result=http.post('/translation-statement-workspaces/import',json=other)
    assert result.status_code==200,result.text

    versions=http.get(f'{path}/generation-versions').json()
    assert [row['revision'] for row in versions['items']]==[3,2,1]
    latest,revised,initial=versions['items']
    assert latest['orders']==[second.order_no]
    assert revised['orders']==initial['orders']==[first.order_no]
    snapshot=lambda row:http.get(f"{path}/generation-versions/{row['id']}").json()['documents'][0]['statement']
    assert snapshot(initial)['totals']==before
    assert snapshot(revised)['totals']=={'CNY':'246.80'}
    assert snapshot(revised)['statement_number']!=snapshot(initial)['statement_number']


def test_multimonth_import_move_uniqueness_and_original_project_untouched(setup):
    http,db,clients,_,_,first,second=setup
    state=imported(setup);assert len(state['payload']['tasks'])==2
    board1=state['documents'][0]['id']
    assert state['documents'][0]['statement']['totals']=={'CNY':'623.40'}
    state=change(setup,state,'create_board',{'name':'第二份'})
    board2=state['documents'][1]['id']
    state=change(setup,state,'move_tasks',{'task_ids':[str(first.id)],'board_id':board2,'month':'2026-12'})
    assert [len(board['statement']['rows']) for board in state['documents']]==[1,1]
    assert '2026-12' in state['documents'][1]['statement']['month'] and '第 2 期' in state['documents'][1]['statement']['month']
    assert first.customer_charge_items[0].billing_month=='2026-10'
    body={'project_id':str(first.id),'months':['2026-10','2026-11'],'revision':state['revision'],'confirmed':True,'board_id':board1}
    duplicate=http.post('/translation-statement-workspaces/import',json=body).json()
    assert duplicate['imported']==0 and duplicate['existing']==2
    assert duplicate['payload']['tasks'][str(first.id)]['board_id']!=board2
    assert next(board for board in duplicate['documents'] if board['id']==board2)['status']=='void'
    state=change(setup,duplicate,'restore_task',{'task_ids':[str(first.id)]})
    assert state['payload']['tasks'][str(first.id)]['month']=='2026-10'
    assert state['payload']['tasks'][str(first.id)]['board_id']==duplicate['payload']['tasks'][str(first.id)]['board_id']


def test_statement_windows_separate_project_lists_and_existing_bill_rows(setup):
    from translation_customer_finance import router
    from translation_document_requirements import save

    http,db,clients,_,user,_,ordinary=setup
    http.app.include_router(router)
    special=project(db,clients[0],'003',fixed=True)
    special_only=project(db,clients[1],'004',fixed=True)
    save(db,ordinary,payment_method='individual',actor_id=user.id)
    save(db,special,payment_method='special',statement_required=True,actor_id=user.id)
    save(db,special_only,payment_method='special',statement_required=False,actor_id=user.id)
    db.commit()
    state=imported(setup,['2026-11'])
    assert len(state['payload']['tasks'])==2
    for scope, order in [('standard',ordinary),('special',special)]:
        params={'settlement_scope':scope,'billing_month':'2026-11'}
        page=http.get('/translation-customer-finance/page',params={**params,'client_ids':str(clients[0].id)}).json()
        assert [item['id'] for item in page['items']]==[str(order.id)]
        groups=http.get('/translation-customer-finance/statement-customer-groups',params={
            # 普通项目已生成真实对账单，也必须归入“需”，与财务列表一致。
            **params,'statement_required':True,
        }).json()
        expected={str(clients[0].id),str(clients[1].id)} if scope=='special' else {str(clients[0].id)}
        assert {item['id'] for item in groups['items']}==expected
        if scope=='standard':
            unneeded=http.get('/translation-customer-finance/statement-customer-groups',params={
                **params,'statement_required':False,
            }).json()
            assert str(clients[0].id) not in {item['id'] for item in unneeded['items']}
        workspace=http.get(f"/translation-statement-workspaces/{clients[0].id}",params={'settlement_scope':scope}).json()
        assert set(workspace['payload']['tasks'])=={str(order.id)}
        assert [row['root_id'] for row in workspace['documents'][0]['statement']['rows']]==[str(order.id)]
    groups=http.get('/translation-customer-finance/statement-customer-groups',params={
        'settlement_scope':'special','billing_month':'2026-11','statement_required':False,
    }).json()
    assert groups['items']==[]
    response=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(special_only.id),'months':['2026-11'],'revision':0,'confirmed':True,
        'settlement_scope':'special',
    })
    assert response.status_code==200,response.text
    assert response.json()['documents'][0]['statement']['title']=='对账单'


def test_special_statement_uses_statement_title_and_synced_subject(setup,monkeypatch):
    from translation_document_requirements import save as save_documents
    from invoice_parties import SUBJECTS

    http,db,clients,_,user,_,order=setup
    monkeypatch.setenv('APP_ENV','production')
    for key in ('guangzhou','shenzhen'):
        response=http.put('/customer-statement-settings',params={'subject_key':key},json={
            'company':SUBJECTS[key][1],'revision':0,'bank_name':key+' bank',
            'account_name':SUBJECTS[key][1],'account_number':key+' account','stamp_image':STAMP,
        })
        assert response.status_code==200,response.text
    save_documents(db,order,payment_method='special',statement_required=True,actor_id=user.id)
    db.commit()
    response=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(order.id),'months':['2026-11'],'revision':0,'confirmed':True,
        'settlement_scope':'special',
    })
    assert response.status_code==200,response.text
    state=response.json()
    board=state['documents'][0]
    assert board['name']=='2026-11 对账单'
    assert board['statement']['title']=='对账单'
    state=change(setup,state,'change_company_subject',{'board_id':board['id'],'subject_key':'shenzhen'})
    assert state['documents'][0]['statement']['subject_key']=='shenzhen'
    assert http.get(f'/clients/{clients[0].id}/statement-preference').json()['statement_subject_key'] is None
    # 已保存的旧称在读取时兼容显示，不额外写入业务记录。
    row=db.get(service.StatementWorkspace,clients[0].id)
    payload=deepcopy(row.payload)
    payload['boards'][0]['fields']['title']='特殊结算单'
    payload['boards'][0]['name']='2026-11 特殊结算单'
    row.payload=payload;db.commit()
    state=http.get(f'/translation-statement-workspaces/{clients[0].id}',params={'settlement_scope':'special'}).json()
    assert state['documents'][0]['name']=='2026-11 对账单'
    assert state['documents'][0]['statement']['title']=='对账单'


def test_special_settlement_settings_are_independent_and_can_override_each_child(setup, monkeypatch):
    from models import TranslationSubOrder,TranslationSubOrderChargeItem
    import translation_customer_finance as finance

    http,db,clients,_,user,_,root=setup
    http.app.include_router(finance.router)
    root.customer_charge_items.clear()
    children=[]
    for suffix in ('.001','.002'):
        child=TranslationSubOrder(id=uuid4(),parent_project_id=root.id,sub_order_no=root.order_no+suffix,
                                  sub_project_name='子订单'+suffix,language_pair=root.language_pair)
        db.add(child)
        children.append(child)
    db.commit()
    with pytest.raises(service.HTTPException,match='填写单价'):
        finance.save(db,user,root.id,finance.PriceWrite(version=finance.read(db,root.id)['version'],
                     order_id=root.id,documents_only=True,payment_method='special'))
    for child in children:
        child.customer_charge_items.append(TranslationSubOrderChargeItem(
            id=uuid4(),sequence_no=1,item_name='翻译费',pricing_mode='metric',currency='CNY',
            metric_type='words',unit_size=1,unit_price_excl_tax=2,unit_price_incl_tax=3,
            total_excl_tax=20,total_incl_tax=30,billing_month='2026-11',
        ))
    db.commit()
    finance.save(db,user,root.id,finance.PriceWrite(version=finance.read(db,root.id)['version'],
                 order_id=root.id,documents_only=True,payment_method='special'))
    original=finance.read(db,root.id)
    url=f'/translation-customer-finance/project/{root.id}/special-settlement'
    for child,tax,required,whole in [(children[0],'incl_tax',True,True),(children[1],'excl_tax',False,False)]:
        response=http.put(url,json={'order_id':str(child.id),'apply_to_order':whole,
                                    'tax_mode':tax,'statement_required':required})
        assert response.status_code==200,response.text
    assert finance.read(db,root.id)==original
    response=http.get('/translation-customer-finance/page',params={
        'client_ids':str(clients[0].id),'settlement_scope':'special','billing_month':'2026-11',
    })
    assert response.status_code==200,response.text
    changed=response.json()
    assert [(row['special_tax_mode'],row['statement_required'],row['invoice_required'])
            for row in changed['items'][0]['children']]==[('incl_tax',True,True),('excl_tax',True,False)]
    assert changed['client_subtotals'][0]['totals_excl_tax']=={'CNY':'40.00'}
    assert changed['client_subtotals'][0]['totals_incl_tax']=={'CNY':'60.00'}
    generation=dict(project_id=str(root.id),months=['2026-11'],revision=0,confirmed=True,settlement_scope='special')
    response=http.post('/translation-statement-workspaces/import',json=generation)
    assert response.status_code==422 and response.json()['detail']['code']=='special_difference_reason'
    response=http.post('/translation-statement-workspaces/import',json={**generation,'difference_reason':'子单计税口径不同'})
    assert response.status_code==200,response.text
    board=response.json()['documents'][0]
    assert board['fee_summary']['difference']=={'CNY':'10.00'}
    assert board['fee_summary']['reason']=='子单计税口径不同'
    rows=board['statement']['rows']
    assert [(row['unit_label'],row['subtotal']) for row in rows]==[('含税','30.00'),('不含税','20.00')]
    response=http.put(url,json={'order_id':str(children[0].id),'invoice_status':'issued','invoice_sent':True})
    assert response.status_code==200,response.text
    tracking={'settlement_scope':'special','special_invoice_tracking':True,'invoice_status':'issued'}
    response=http.get('/translation-customer-finance/page',params=tracking)
    assert response.status_code==200,response.text
    invoice,=response.json()['items']
    assert invoice['id']==str(children[0].id) and invoice['special_invoice_sent']
    assert invoice['special_invoice_required'] and invoice['invoice_status']=='unissued'
    shared = http.get('/translation-customer-finance/page',params={**tracking,'include_invoice_status':True}).json()
    assert shared['invoice_filter_applied']
    invoice,=shared['items']
    assert invoice['invoice_status']=='issued' and invoice['special_invoice_totals']=={'CNY':'30.00'}
    invoice_url=f'/translation-customer-finance/project/{root.id}/invoice'
    query={'special':True,'order_id':str(children[0].id)}
    special=http.get(invoice_url,params=query).json()
    result=http.put(invoice_url,params=query,json={
        'version':special['version'],'invoice_status':'partial','proofs':'特殊结算发票备注',
    })
    assert result.status_code==200,result.text
    assert result.json()['proofs']=='特殊结算发票备注'
    assert http.get(invoice_url).json()['invoice_status']=='unissued'

    import invoice_parties
    from invoice_workflow import batch_projects
    monkeypatch.setattr(invoice_parties,'profile',lambda _db,client_id:{
        'client_id':str(client_id),'client_name':'测试客户','party':{},
        'subject_key':None,'invoice_type':'electronic_normal',
    })
    project,=batch_projects(db,[children[0].id],special=True)
    assert project['project_id']==str(children[0].id) and project['root_id']==str(root.id)
    assert project['totals']=={'CNY':'30.00'}
    with pytest.raises(service.HTTPException,match='没有选定的含税金额'):
        batch_projects(db,[children[1].id],special=True)
    with pytest.raises(service.HTTPException,match='避免重复开票'):
        batch_projects(db,[root.id,children[0].id],special=True)
    standard=http.get('/translation-customer-finance/page',params={
        'settlement_scope':'standard','include_invoice_status':True,
    }).json()
    assert str(root.id) not in {row['id'] for row in standard['items']}
    before_payment=finance.read(db,root.id)
    payment_path=f'/translation-statement-workspaces/{clients[0].id}/special-payment/2026-11'
    deposit={'revision':0,'confirmation':{'is_paid':True,'payment_option':'deposit'},
             'payments':[{'stage_type':'deposit','actual_amount':'20.00'}]}
    response=http.put(payment_path,json=deposit)
    assert response.status_code==200,response.text
    assert response.json()['payments'][0]['actual_amount']=='20.00'
    assert http.put(payment_path,json=deposit).status_code==409
    response=http.put(payment_path,json={'revision':1,'confirmation':{
        'is_paid':True,'payment_option':'full','full_payment_amount':'60.00',
    },'payments':[]})
    assert response.status_code==200,response.text
    assert http.get(payment_path).json()['confirmation']['full_payment_amount']=='60.00'
    assert http.get(payment_path,params={'period_number':2}).json()['revision']==0
    assert finance.read(db,root.id)==before_payment


def test_add_periods_preserves_original_tasks_and_imports_into_selected_period(setup):
    http,_,_,_,_,_,second=setup
    original=imported(setup,['2026-11'])
    first_id=original['documents'][0]['id']
    tasks=original['payload']['tasks']
    second_period=change(setup,original,'add_billing_period',{'month':'2026-11'})
    change(setup,original,'add_billing_period',{'month':'2026-11'},expected=409)
    state=change(setup,second_period,'add_billing_period',{'month':'2026-11'})
    assert state['payload']['tasks']==tasks
    assert [board['statement']['month'] for board in state['documents']]==[
        '2026年11月份第1期','2026年11月份第2期','2026年11月份第3期']
    assert [board['period_number'] for board in state['documents']]==[1,2,3]
    assert state['documents'][0]['id']==first_id
    third_id=state['documents'][2]['id']
    body={'project_id':str(second.id),'months':['2026-11'],'revision':state['revision'],'confirmed':True}
    initial=http.post('/translation-statement-workspaces/import',json=body)
    assert initial.status_code==200,initial.text
    state=initial.json()
    new_order=project(setup[1],setup[2][0],'003','2026-11',fixed=True)
    response=http.post('/translation-statement-workspaces/import',json={**body,'revision':state['revision'],'board_id':third_id})
    assert response.status_code==200,response.text
    saved=response.json();target=next(board for board in saved['documents'] if board['status']=='active' and board['statement']['rows'])
    assert saved['payload']['tasks'][str(second.id)]['board_id']==target['id']
    assert saved['payload']['tasks'][str(new_order.id)]['board_id']==target['id']
    assert saved['payload']['tasks'][str(new_order.id)]['month']=='2026-11'



def test_statement_number_retains_parent_base_across_split_and_new_child(setup):
    state=imported(setup,['2026-11'])
    main=state['documents'][0]
    number=main['statement']['statement_number']
    assert number.startswith('TB-') and '.' not in number
    state=change(setup,state,'split_board',{'task_ids':list(state['payload']['tasks']),'name':'分拆'})
    assert state['documents'][1]['statement']['statement_number']==number+'.01'
    child=state['documents'][1]
    state=change(setup,state,'create_board',{'board_id':child['id'],'name':'新增'})
    child_number=state['documents'][1]['statement']['statement_number']
    assert '.' not in child_number
    assert state['documents'][2]['period_number']==2
    state=change(setup,state,'rename_board',{'board_id':child['id'],'name':'改名'})
    assert state['documents'][1]['statement']['statement_number']==child_number
    response=setup[0].get(f"/translation-statement-workspaces/{state['client_id']}/excel",
                          params={'revision':state['revision'],'board_ids':child['id']})
    assert response.status_code==200
    sheet=load_workbook(BytesIO(response.content)).active
    assert sheet['A4'].value==f'对账单编号：{child_number}'


def test_billing_period_has_its_own_number_and_repairs_legacy_family_on_save(setup):
    from translation_statement_number import TranslationStatementNumber

    _,db,*_=setup
    state=imported(setup,['2026-11'])
    first=state['documents'][0]
    state=change(setup,state,'add_billing_period',{'month':'2026-11'})
    second=state['documents'][1]
    first_number=first['statement']['statement_number']
    second_number=second['statement']['statement_number']
    assert second_number!=first_number and '.' not in second_number
    state=change(setup,state,'create_board',{'board_id':second['id'],'name':'第二期子单'})
    child=state['documents'][2]
    assert child['period_number']==3 and '.' not in child['statement']['statement_number']

    first_entry=db.get(TranslationStatementNumber,first['id'])
    for index, board in enumerate((second,child), 1):
        entry=db.get(TranslationStatementNumber,board['id'])
        entry.number=f'{first_number}.{index:02d}'
        entry.date_code,entry.sequence,entry.child_sequence=first_entry.date_code,first_entry.sequence,index
    db.commit()

    state=change(setup,state,'create_board',{'board_id':second['id'],'name':'第二期另一张子单'})
    numbers=[board['statement']['statement_number'] for board in state['documents']]
    assert numbers[0]==first_number
    assert numbers[1]!=first_number and '.' not in numbers[1]
    assert [board['period_number'] for board in state['documents']]==[1,2,3,4]
    assert len(set(numbers))==4 and all('.' not in value for value in numbers)
    state=change(setup,state,'rename_board',{'board_id':second['id'],'name':'第二期'})
    assert [board['statement']['statement_number'] for board in state['documents']]==numbers


def test_new_unpaid_orders_roll_to_next_period_and_keep_group_when_paid(setup):
    from tests.test_translation_payment_filters import paid
    import translation_customer_finance as finance

    http,db,clients,_,actor,_,existing=setup
    http.app.include_router(finance.router)
    paid(db,actor,existing,[{'stage_type':'deposit','actual_amount':20}])
    first=project(db,clients[0],'NEW-A',fixed=True)
    second=project(db,clients[0],'NEW-B',fixed=True)
    assignment=service.place_unpaid_orders_after_paid_period(db,[first],actor)
    assert assignment['number']==2
    board=db.get(service.statement_number.TranslationStatementNumber,assignment['board_id'])
    assert '.' not in board.number
    assert service.place_unpaid_orders_after_paid_period(db,[second],actor)==assignment
    db.commit()
    for order in (first,second):
        item=finance.read(db,order.id)['item']
        assert item['payment_method']=='monthly' and item['settlement_period_number']==2
    paid(db,actor,first,[{'stage_type':'deposit','actual_amount':20}])
    assert finance.read(db,second.id)['item']['payment_method']=='monthly'
    third=project(db,clients[0],'NEW-C',fixed=True)
    assert service.place_unpaid_orders_after_paid_period(db,[third],actor)['number']==3
    db.commit()
    assert finance.read(db,third.id)['item']['payment_method']=='individual'
    summary=finance.payment_summary(db,first,'monthly',include_orders=True)
    assert {row['id'] for row in summary['orders']}=={str(first.id),str(second.id)}


def test_price_window_can_skip_periods_and_fill_gaps(setup):
    from translation_customer_finance import router

    http, _, (client, _), _, _, first, second = setup
    http.app.include_router(router)

    def assign(order, **fields):
        path = f'/translation-statement-workspaces/project/{order.id}/billing-period'
        options = http.get(path, params={'month':'2026-12'}).json()
        version = http.get(f'/translation-customer-finance/project/{order.id}').json()['version']
        return http.put(path, json={'month':'2026-12','revision':options['revision'],'version':version,**fields})

    path = '/translation-statement-workspaces/period-options/2026-12'
    params = {'client_id':str(client.id),'settlement_scope':'standard'}
    second_period = assign(first, period_number=2)
    assert second_period.status_code == 200, second_period.text
    assert second_period.json()['item']['billing_period']['number'] == 2
    assert http.get(path, params=params).json() == [2]
    assert assign(second, period_number=2).status_code == 422
    assert assign(second, period_number=0).status_code == 422

    third_period = assign(second, create_period=True)
    assert third_period.status_code == 200, third_period.text
    assert third_period.json()['item']['billing_period']['number'] == 3
    assert http.get(path, params=params).json() == [2, 3]

    first_period = assign(second, period_number=1)
    assert first_period.status_code == 200, first_period.text
    assert http.get(path, params=params).json() == [1, 2, 3]
    saved = http.get(f'/translation-customer-finance/project/{first.id}').json()['item']
    assert saved['billing_period']['number'] == 2


def test_price_window_assigns_new_order_and_moves_existing_statement_task(setup):
    from translation_customer_finance import router

    http, _, (client, _), _, _, first, second = setup
    http.app.include_router(router)
    original = imported(setup, ['2026-11'])
    first_board = original['documents'][0]['id']

    def assign(order, revision, **fields):
        url = f'/translation-statement-workspaces/project/{order.id}/billing-period'
        version = http.get(f'/translation-customer-finance/project/{order.id}').json()['version']
        response = http.put(url, json={'month':'2026-11','revision':revision,'version':version,**fields})
        assert response.status_code == 200, response.text
        return response.json()['item']['billing_period']

    period = assign(first, original['revision'], create_period=True)
    assert period['number'] == 2
    for order, number in [(first, 2), (second, 1)]:
        endpoint = f'/translation-customer-finance/project/{order.id}'
        item = http.get(endpoint).json()['item']
        assert item['settlement_period_number'] == number
        summary = http.get(f'{endpoint}/payment-summary', params={'method':'monthly'}).json()
        assert [entry['id'] for entry in summary['orders']] == [str(order.id)]
    result = http.get('/translation-customer-finance/page', params={'billing_month':'2026-11'}).json()
    assert {item['id'] for item in result['items']} == {str(first.id), str(second.id)}
    options = http.get('/translation-statement-workspaces/period-options/2026-11',
                       params={'client_id':str(client.id),'settlement_scope':'standard'})
    assert options.status_code == 200 and options.json() == [1, 2]
    result = http.get('/translation-customer-finance/page', params={
        'billing_month':'2026-11','period_number':2,'settlement_scope':'standard',
    }).json()
    assert [item['id'] for item in result['items']] == [str(first.id)]
    response = http.post('/translation-statement-workspaces/import', json={
        'project_id':str(first.id),'months':['2026-10'],'revision':original['revision']+1,'confirmed':True,
        'period_number':2,'settlement_scope':'standard',
    })
    assert response.status_code == 200, response.text
    state = response.json()
    assert state['payload']['tasks'][str(first.id)]['board_id'] != period['board_id']
    preview = http.post('/translation-customer-finance/statement-preview', json={
        'client_id':str(client.id),'month':'2026-10','order_ids':[str(first.id),str(second.id)],
        'period_number':2,'settlement_scope':'standard',
    })
    assert preview.status_code==200,preview.text
    target=next(board for board in state['documents'] if board['status']=='active' and any(line['root_id']==str(first.id) for line in board['statement']['rows']))
    assert preview.json()['statement_number']==target['statement']['statement_number']
    assert state['payload']['tasks'][str(second.id)]['board_id'] == first_board
    assign(second, state['revision'], board_id=period['board_id'])
    latest = http.get(f"/translation-statement-workspaces/{state['client_id']}").json()
    assert latest['payload']['tasks'][str(second.id)]['board_id'] == period['board_id']
    merged = http.get(f'/translation-customer-finance/project/{first.id}/payment-summary',
                      params={'method':'monthly'}).json()
    assert {entry['id'] for entry in merged['orders']} == {str(first.id), str(second.id)}


def test_statement_company_uses_subject_account_and_prefills_new_invoice(setup,monkeypatch):
    from invoice_workflow import batch_projects
    from invoice_parties import SUBJECTS
    import translation_customer_finance as finance

    http,db,_,_,user,_,order=setup
    monkeypatch.setenv('APP_ENV','production')
    settings_url='/customer-statement-settings'
    for key in ('guangzhou','shenzhen'):
        response=http.put(settings_url,params={'subject_key':key},json={
            'company':SUBJECTS[key][1],'revision':0,'bank_name':f'{key} bank',
            'account_name':SUBJECTS[key][1],'account_number':f'{key}-account','stamp_image':STAMP,
        })
        assert response.status_code==200,response.text
    current=finance.read(db,order.id)
    finance.save(db,user,order.id,finance.PriceWrite(
        version=current['version'],order_id=order.id,pricing_mode='fixed',
        adjusted_total=500,adjusted_total_incl_tax=530,billing_tax_mode='incl_tax',payment_method='individual',
    ))
    state=imported(setup,['2026-11'])
    board=state['documents'][0]
    assert board['statement']['subject_key']=='guangzhou'
    assert board['statement']['settings']['account_number']=='guangzhou-account'
    data={'board_id':board['id'],'subject_key':'shenzhen'}
    change(setup,state,'change_company_subject',{**data,'subject_key':'shanghai'},expected=422)
    state=change(setup,state,'change_company_subject',data)
    statement=state['documents'][0]['statement']
    assert statement['subject_key']=='shenzhen'
    assert statement['company']==SUBJECTS['shenzhen'][1]
    assert statement['settings']['account_number']=='shenzhen-account'
    preference_url=f"/clients/{state['client_id']}/statement-preference"
    preference=http.get(preference_url).json()
    assert preference['statement_subject_key']=='shenzhen'
    response=http.put(preference_url,json={'revision':preference['revision'],
        'tax_included':preference['tax_included'],'statement_subject_key':'guangzhou'})
    assert response.status_code==200,response.text
    state=http.get(f"/translation-statement-workspaces/{state['client_id']}").json()
    assert all(item['statement']['subject_key']=='guangzhou' for item in state['documents'])
    state=change(setup,state,'change_company_subject',data)
    assert batch_projects(db,[order.id])[0]['default_subject']=='shenzhen'
    response=http.get(f"/translation-statement-workspaces/{state['client_id']}/excel",
                      params={'revision':state['revision'],'board_ids':board['id']})
    assert response.status_code==200,response.text[:300]
    workbook=load_workbook(BytesIO(response.content))
    values={str(value) for row in workbook.active.values for value in row if value is not None}
    assert SUBJECTS['shenzhen'][1] in values and any('shenzhen-account' in value for value in values)


@pytest.mark.parametrize('company_alias',[None,'广州总公司'])
def test_regeneration_fills_materials_missing_from_local_snapshot(setup,monkeypatch,company_alias):
    http,db,_,_,_,order,_=setup
    monkeypatch.setenv('APP_ENV','production')
    stamp=http.get('/customer-statement-settings').json()['default_stamp']
    result=http.put('/customer-statement-settings',json={
        'revision':0,'bank_name':'测试银行','account_name':'测试账户',
        'account_number':'TEST-REGENERATED','stamp_image':stamp,
    })
    assert result.status_code==200,result.text
    monkeypatch.setenv('APP_ENV','development')
    state=imported(setup,['2026-10'])
    board_id=state['documents'][0]['id']
    assert state['payload']['boards'][0]['fields']['account_number']=='TEST-REGENERATED'
    # 模拟修正前已经保存的空白单据；新生成单据不再制造这种空白。
    stored=db.get(service.StatementWorkspace,order.client_id)
    legacy=deepcopy(stored.payload)
    # 含税对账单导出公司账户，不含税对账单使用个人收款资料。
    legacy['boards'][0]['tax_included']=True
    legacy['boards'][0]['company_materials_verified']=False
    for field in service.source.PRIVATE_STATEMENT_FIELDS:legacy['boards'][0]['fields'].pop(field,None)
    stored.payload=legacy;db.commit()
    if company_alias:
        stored=db.get(service.StatementWorkspace,order.client_id)
        payload=deepcopy(stored.payload)
        payload['boards'][0]['fields']['company']=company_alias
        stored.payload=payload;db.commit()
    monkeypatch.setenv('APP_ENV','production')
    displayed=http.get(f"/translation-statement-workspaces/{state['client_id']}").json()
    assert displayed['documents'][0]['statement']['subject_key']=='guangzhou'
    assert displayed['documents'][0]['statement']['company']=='广州信实翻译服务有限公司'
    assert displayed['documents'][0]['statement']['settings']['bank_name']=='测试银行'
    assert displayed['documents'][0]['statement']['settings']['account_name']=='测试账户'
    assert displayed['documents'][0]['statement']['settings']['account_number']=='TEST-REGENERATED'
    assert displayed['documents'][0]['statement']['stamp_image']==stamp
    exported=http.get(
        f"/translation-statement-workspaces/{state['client_id']}/excel",
        params={'revision':state['revision'],'board_ids':[board_id],'expected_stamp':True},
    )
    assert exported.status_code==200,exported.text
    workbook=load_workbook(BytesIO(exported.content))
    sheet_values=[str(cell) for row in workbook.active.iter_rows(values_only=True) for cell in row if cell is not None]
    assert any('测试银行' in value for value in sheet_values)
    assert any('TEST-REGENERATED' in value for value in sheet_values)
    result=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(order.id),'months':['2026-10'],'revision':state['revision'],
        'board_id':board_id,'confirmed':True,
    })
    assert result.status_code==200,result.text
    updated=result.json()
    active=next(board for board in updated['documents'] if board['status']=='active')
    assert len(updated['documents'])==2
    assert active['statement']['settings']['account_number']=='TEST-REGENERATED'
    assert active['statement']['stamp_image']==stamp
    history=db.query(service.StatementWorkspaceHistory).order_by(service.StatementWorkspaceHistory.revision.desc()).first()
    assert history.changes['generation']['documents'][0]['statement']['settings']['account_number']=='TEST-REGENERATED'


def test_verified_local_documents_remain_complete_but_material_editing_is_restricted(setup,monkeypatch):
    http=setup[0]
    monkeypatch.setenv('APP_ENV','production')
    state=imported(setup)
    board=state['documents'][0]
    state=change(setup,state,'edit_board',{'board_id':board['id'],'fields':{'account_number':'TEST-OA-ACCOUNT'}})
    assert state['documents'][0]['statement']['settings']['account_number']=='TEST-OA-ACCOUNT'
    path=f"/translation-statement-workspaces/{state['client_id']}"

    monkeypatch.setenv('APP_ENV','development')
    local=http.get(path)
    assert local.status_code==200 and 'TEST-OA-ACCOUNT' in local.text
    assert local.json()['documents'][0]['statement']['stamp_image']
    log=http.get(f'{path}/history')
    assert log.status_code==200
    record_id=log.json()['items'][0]['id']
    assert http.get(f'{path}/history/{record_id}').status_code==200
    change(setup,state,'edit_board',{'board_id':board['id'],'fields':{'account_number':'TEST-LOCAL-ACCOUNT'}},expected=403)
    change(setup,state,'restore_history',{'history_id':record_id})

    monkeypatch.setenv('APP_ENV','production')
    assert http.get(path).json()['documents'][0]['statement']['settings']['account_number']=='TEST-OA-ACCOUNT'


def test_edits_confirmation_audit_restore_and_immutable_identity(setup):
    http,db,_,_,user,first,_=setup
    state=imported(setup);board=state['documents'][0];line=board['statement']['rows'][0]
    target={'board_id':board['id'],'row_id':line['_row_id'],'fields':{'project_name':'对账单专用名称','subtotal':'25.50','remarks':'约定调整'}}
    no_confirm=http.post(f"/translation-statement-workspaces/{state['client_id']}/actions",json={'revision':state['revision'],'action':'edit_row','data':target})
    assert no_confirm.status_code==422
    state=change(setup,state,'edit_row',target)
    changed=state['documents'][0]['statement']['rows'][0]
    assert changed['project_name']=='对账单专用名称' and changed['order_no']==line['order_no']
    assert first.project_name=='测试项目.docx'
    assert Decimal(first.customer_charge_items[0].unit_price_excl_tax)==100
    assert state['documents'][0]['statement']['totals']=={'CNY':'525.50'}
    change(setup,state,'edit_row',{**target,'fields':{'order_no':'OTHER'}},expected=422)
    change(setup,state,'edit_row',{**target,'fields':{'subtotal':'NaN'}},expected=422)
    stale={**state,'revision':1};change(setup,stale,'edit_row',target,expected=409)
    history=http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()
    assert history['items'][0]['actor_name']==user.full_name
    assert history['items'][0]['created_at'].endswith('+08:00')
    assert history['items'][0]['changes']['fields']['project_name']['before']=='测试项目.docx'
    state=change(setup,state,'restore_history',{'history_id':history['items'][0]['id']})
    assert state['documents'][0]['statement']['rows'][0]['project_name']=='测试项目.docx'
    assert http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['total']==3


def test_header_layout_excel_multisheet_and_formula_escape(setup,monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    http,db,_,_,_,first,_=setup
    state=imported(setup);first_board=state['documents'][0]['id']
    state=change(setup,state,'edit_board',{'board_id':first_board,'fields':{'company':'=1+1','title':'合并月结对账单','bank_name':'编排开户行','billing_label':'十月至十一月'}})
    state=change(setup,state,'position_board',{'board_id':first_board,'x':150,'y':35})
    assert state['documents'][0]['x']==150
    state=change(setup,state,'create_board',{'name':'另一份'})
    second_board=state['documents'][1]['id']
    state=change(setup,state,'move_tasks',{'task_ids':[str(first.id)],'board_id':second_board,'month':'2026-12'})
    response=http.get(f"/translation-statement-workspaces/{state['client_id']}/excel",params=[('revision',state['revision']),('board_ids',first_board),('board_ids',second_board)])
    assert response.status_code==200,response.text
    workbook=load_workbook(BytesIO(response.content));assert len(workbook.worksheets)==2
    sheet=workbook.worksheets[0]
    assert sheet['A1'].data_type!='f'
    assert sheet['A2'].value=='合并月结对账单'
    assert sheet['A5'].value=='序号'
    assert sheet['B5'].value=='来稿日期'
    assert sheet['C5'].value=='项目名称'
    assert sheet['C6'].value==state['documents'][0]['statement']['rows'][0]['project_name']
    assert not any(cell.value in ('订单号','账单月份') for cell in sheet[5])
    assert any(cell.value=='请选择个人收款信息' for row in sheet for cell in row)
    assert not any(cell.value=='开户行：编排开户行' for row in sheet for cell in row)
    assert http.get(f"/translation-statement-workspaces/{state['client_id']}/excel",params={'revision':1,'board_ids':first_board}).status_code==409


def test_no_cross_customer_restore_and_permissions(setup):
    http,_,clients,granted,_,first,_=setup
    state=imported(setup)
    other=project(setup[1],clients[1],'003')
    new=http.post('/translation-statement-workspaces/import',json={'project_id':str(other.id),'months':['2026-11'],'revision':0,'confirmed':True}).json()
    history=http.get(f"/translation-statement-workspaces/{new['client_id']}/history").json()
    change(setup,state,'restore_history',{'history_id':history['items'][0]['id']},expected=422)
    change(setup,state,'move_tasks',{'task_ids':[str(other.id)],'board_id':state['documents'][0]['id'],'month':'2026-12'},expected=422)
    granted.remove('projects:write')
    change(setup,state,'create_board',{'name':'越权'},expected=403)
    granted.remove('projects:read')
    assert http.get(f'/translation-statement-workspaces/project/{first.id}').status_code==403


def test_create_only_migration_repeatable(setup):
    _,db,*_=setup
    for name in reversed(TABLES):service.Base.metadata.tables[name].drop(db.connection())
    before=set(inspect(db.connection()).get_table_names())
    existing=[item['name'] for item in inspect(db.connection()).get_columns('translation_sub_order_charge_item')]
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())-before==set(TABLES)
    assert existing==[item['name'] for item in inspect(db.connection()).get_columns('translation_sub_order_charge_item')]


def test_delete_selected_boards_releases_tasks_for_regeneration_and_keeps_history(setup):
    http,db,_,_,user,first,second=setup
    state=imported(setup);original=state['documents'][0]['id']
    state=change(setup,state,'create_board',{'name':'保留的一份'})
    keep=state['documents'][1]['id']
    state=change(setup,state,'move_tasks',{'task_ids':[str(second.id)],'board_id':keep,'month':'2026-11'})
    state=change(setup,state,'edit_row',{'board_id':original,'row_id':state['documents'][0]['statement']['rows'][0]['_row_id'],'fields':{'project_name':'删除前自定义名称'}})
    stale=deepcopy(state)
    state=change(setup,state,'delete_boards',{'board_ids':[original]})
    assert [board['id'] for board in state['documents']]==[keep]
    assert str(first.id) not in state['payload']['tasks'] and str(second.id) in state['payload']['tasks']
    assert first.project_name=='测试项目.docx'
    log=http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['items'][0]
    assert log['action']=='删除对账单' and log['actor_name']==user.full_name and log['restorable']
    assert log['changes']['deleted_boards'][0]['name']
    stored=db.get(service.StatementWorkspaceHistory, __import__('uuid').UUID(log['id']))
    assert stored.before['tasks'][str(first.id)]['rows'][0]['project_name']=='删除前自定义名称'
    change(setup,stale,'delete_boards',{'board_ids':[keep]},expected=409)
    restored=change(setup,state,'restore_history',{'history_id':log['id']})
    assert restored['documents'][0]['statement']['rows'][0]['project_name']=='删除前自定义名称'
    state=change(setup,restored,'delete_boards',{'board_ids':[original]})
    response=http.post('/translation-statement-workspaces/import',json={'project_id':str(first.id),'months':['2026-10','2026-11'],'revision':state['revision'],'board_id':keep,'confirmed':True})
    assert response.status_code==200,response.text
    regenerated=response.json();assert regenerated['imported']==1 and regenerated['existing']==1
    assert len(regenerated['payload']['tasks'])==2
    assert regenerated['payload']['tasks'][str(first.id)]['rows'][0]['project_name']=='测试项目.docx'
    assert any(row['action']=='删除对账单' for row in http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['items'])


def test_delete_all_batch_validation_restore_and_regenerate(setup):
    http,_,clients,granted,_,first,_=setup
    state=imported(setup);state=change(setup,state,'create_board',{'name':'空对账单'})
    ids=[board['id'] for board in state['documents']]
    for data in [{'board_ids':ids},{'board_ids':[]},{'board_ids':[ids[0],ids[0]],'confirmation':'删除'},{'board_ids':[ids[0],str(uuid4())],'confirmation':'删除'}]:
        response=http.post(f"/translation-statement-workspaces/{state['client_id']}/actions",json={'revision':state['revision'],'action':'delete_boards','data':data,'confirmed':True})
        assert response.status_code in (404,422)
    unchanged=http.get(f"/translation-statement-workspaces/{state['client_id']}").json();assert unchanged['revision']==state['revision']
    deleted=change(setup,state,'delete_boards',{'board_ids':ids,'confirmation':'删除'})
    assert deleted['documents']==[] and deleted['payload']['tasks']=={} and deleted['payload']['roots']=={}
    change(setup,deleted,'create_board',{'name':'应提示先生成'},expected=422)
    response=http.post('/translation-statement-workspaces/import',json={'project_id':str(first.id),'months':['2026-10','2026-11'],'revision':deleted['revision'],'confirmed':True})
    assert response.status_code==200,response.text
    regenerated=response.json();assert len(regenerated['documents'])==1 and regenerated['imported']==2
    assert regenerated['documents'][0]['id'] not in ids
    log=http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['items'][0]
    # 重新生成也可恢复到生成前的空工作区。
    assert log['restorable']
    empty=change(setup,regenerated,'restore_history',{'history_id':log['id']})
    assert not empty['documents']
    granted.remove('projects:write')
    change(setup,empty,'delete_boards',{'board_ids':ids,'confirmation':'删除'},expected=403)


def test_inline_document_edit_audits_every_field_and_moves_month_without_changing_project(setup,monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    http,db,_,_,user,first,_=setup
    state=imported(setup);board=state['documents'][0];line=board['statement']['rows'][0]
    state=change(setup,state,'edit_document',{'board_id':board['id'],'fields':{'company':'对账单抬头','title':'核对清单','bank_name':'对账单专用银行'},'rows':[{'row_id':line['_row_id'],'fields':{'project_name':'对账专用名称','subtotal':'42.50','remarks':'协商调整','billing_month':'2026-12'}}]})
    changed=state['documents'][0]['statement'];row=next(item for item in changed['rows'] if item['_row_id']==line['_row_id'])
    assert changed['company']=='对账单抬头' and changed['title']=='核对清单' and changed['settings']['bank_name']=='对账单专用银行'
    assert row['project_name']=='对账专用名称' and row['subtotal']=='123.40' and row['billing_month']=='2026-12'
    edited=next(item for item in changed['edit_rows'] if item['_row_id']==line['_row_id'])
    assert edited['subtotal']=='42.50' and edited['remarks']=='协商调整'
    assert [(item['price_summary'],item['subtotal']) for item in changed['rows']
            if item.get('price_summary') and item['root_id']==line['root_id']]==[
        ('original','123.40'),('adjustment','-80.90'),('final','42.50')]
    assert first.project_name=='测试项目.docx' and first.customer_charge_items[0].billing_month=='2026-10'
    assert first.customer_charge_items[0].unit_price_excl_tax==100
    log=http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['items'][0]
    assert log['action']=='直接编辑对账单' and log['actor_name']==user.full_name and log['created_at'].endswith('+08:00')
    assert log['changes']['fields']['company']['after']=='对账单抬头'
    assert log['changes']['rows'][0]['fields']['project_name']=={'before':line['project_name'],'after':'对账专用名称'}
    assert log['changes']['rows'][0]['fields']['billing_month']['after']=='2026-12'
    restored=change(setup,state,'restore_history',{'history_id':log['id']})
    assert restored['documents'][0]['statement']['rows'][0]['project_name']==line['project_name']
    assert restored['documents'][0]['statement']['company']==board['statement']['company']


def test_inline_invalid_changes_are_atomic_and_identity_locked(setup):
    http,_,_,_,_,_,_=setup;state=imported(setup);board=state['documents'][0];line=board['statement']['rows'][0]
    for fields in [{'order_no':'FAKE'},{'billing_month':'2026-13'},{'subtotal':'NaN'},{'currency':'bad-code'}]:
        change(setup,state,'edit_document',{'board_id':board['id'],'fields':{'company':'不可部分保存'},'rows':[{'row_id':line['_row_id'],'fields':fields}]},expected=422)
    current=http.get(f"/translation-statement-workspaces/{state['client_id']}").json()
    assert current['revision']==state['revision'] and current['documents'][0]['statement']['company']==board['statement']['company']
    change(setup,state,'edit_document',{'board_id':board['id'],'rows':[{'row_id':'missing','fields':{'remarks':'wrong'}}]},expected=409)
    state=change(setup,state,'edit_document',{'board_id':board['id'],'rows':[{'row_id':line['_row_id'],'fields':{'remarks':'修改一次'}}]})
    change(setup,{**state,'revision':state['revision']-1},'edit_document',{'board_id':board['id'],'rows':[{'row_id':line['_row_id'],'fields':{'remarks':'旧窗口覆盖'}}]},expected=409)


def test_membership_tracks_board_months_delete_restore_and_customer_snapshot(setup):
    import crud
    from translation_statement_status import attach
    http,db,clients,_,_,first,second=setup
    attach(db,[first,second]);assert first.statement_status==[]
    state=imported(setup);board=state['documents'][0]['id']
    root=crud.get_translation_project(db,first.id)
    assert root.statement_status==[{'client_id':str(clients[0].id),'board_id':board,'board_name':'2026-10、2026-11 对账单','months':['2026-10']}]
    state=change(setup,state,'create_board',{'name':'另一个月'})
    other=state['documents'][1]['id']
    state=change(setup,state,'move_tasks',{'task_ids':[str(first.id)],'board_id':other,'month':'2027-01'})
    assert crud.get_translation_project(db,first.id).statement_status[0]['months']==['2027-01']
    assert crud.get_translation_project(db,first.id).statement_status[0]['board_id']==other
    # 项目客户改动不应掩盖已独立保存的旧客户对账单归属。
    first.client_id=clients[1].id;db.commit()
    assert crud.get_translation_project(db,first.id).statement_status[0]['client_id']==str(clients[0].id)
    state=change(setup,state,'delete_boards',{'board_ids':[other]})
    assert crud.get_translation_project(db,first.id).statement_status==[]
    # 新增账期保留原单有效，原项目仍属于第一期。
    assert crud.get_translation_project(db,second.id).statement_status[0]['board_id']==board
    log=http.get(f"/translation-statement-workspaces/{state['client_id']}/history").json()['items'][0]
    state=change(setup,state,'restore_history',{'history_id':log['id']})
    assert crud.get_translation_project(db,first.id).statement_status[0]['months']==['2027-01']


def test_issue_date_is_frozen_and_month_moves_to_title(setup,monkeypatch):
    from datetime import datetime,timezone,timedelta
    import customer_statement_workspace as service
    import customer_statements as statements
    http,db,clients,*_=setup
    first=datetime(2026,11,5,18,tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(service,'business_now',lambda:first)
    state=imported(setup,['2026-10'])
    board=state['documents'][0]
    assert board['fields']['issue_date']=='2026-11-05'
    monkeypatch.setattr(service,'business_now',lambda:datetime(2026,11,8,18,tzinfo=first.tzinfo))
    fresh=http.get(f"/translation-statement-workspaces/{clients[0].id}").json()
    paper=fresh['documents'][0]['statement']
    assert paper['issue_date']=='2026-11-05'
    assert statements.statement_title(paper)=='对账单'
    # 旧版本从首次生成记录推算日期，不能把再次查看的日期当作出账日。
    row=db.get(service.StatementWorkspace,clients[0].id)
    import copy
    original=copy.deepcopy(row.payload)
    row.payload=copy.deepcopy(original)
    for saved in row.payload['boards']:saved['fields'].pop('issue_date',None)
    assert service.serialize(row,db=db)['documents'][0]['statement']['issue_date']=='2026-11-05'
    row.payload=original


def test_pdf_download_checks_revision_and_board_scope(setup):
    http,db,clients,_,_,_,_=setup
    state=imported(setup);board=state['documents'][0]
    params={'revision':state['revision'],'board_ids':[board['id']]}
    response=http.get(f"/translation-statement-workspaces/{state['client_id']}/pdf",params=params)
    assert response.status_code==200,response.text
    assert response.headers['content-type']=='application/pdf'
    assert response.content.startswith(b'%PDF-') and len(response.content)>1000
    assert http.get(f"/translation-statement-workspaces/{state['client_id']}/pdf",params={**params,'revision':0}).status_code==409
    assert http.get(f"/translation-statement-workspaces/{state['client_id']}/pdf",params={**params,'board_ids':['unknown']}).status_code==404


def test_move_tasks_rejects_cross_month_change_on_single_month_board(setup):
    http,db,clients,_,_,first,_=setup
    state=imported(setup,['2026-10'])
    board=state['documents'][0]
    assert board['billing_months']==['2026-10']
    change(setup,state,'move_tasks',{'task_ids':[str(first.id)],'board_id':board['id'],'month':'2026-11'},expected=422)
    # 即使历史旧单未固化 billing_months，也不能把单月对账单内的任务原地改为其他月份。
    row=db.get(service.StatementWorkspace,clients[0].id)
    payload=deepcopy(row.payload)
    payload['boards'][0].pop('billing_months',None)
    row.payload=payload
    db.commit()
    fresh=http.get(f"/translation-statement-workspaces/{clients[0].id}").json()
    change(setup,fresh,'move_tasks',{'task_ids':[str(first.id)],'board_id':board['id'],'month':'2026-11'},expected=422)


def test_import_new_month_does_not_merge_into_legacy_previous_month_board(setup):
    http,db,clients,_,_,first,second=setup
    state=imported(setup,['2026-10'])
    legacy_board_id=state['documents'][0]['id']
    # 模拟历史脏数据：10月对账单未设置 period_month 和 billing_months，但单内任务月份被改成了 2026-11。
    row=db.get(service.StatementWorkspace,clients[0].id)
    payload=deepcopy(row.payload)
    payload['boards'][0].pop('billing_months',None)
    payload['boards'][0]['name']='2026-10 对账单'
    payload['boards'][0]['fields']['billing_label']='2026年10月份'
    payload['tasks'][str(first.id)]['month']='2026-11'
    row.payload=payload
    db.commit()
    fresh=http.get(f"/translation-statement-workspaces/{clients[0].id}").json()
    response=http.post('/translation-statement-workspaces/import',json={
        'client_id':str(clients[0].id),'scope':'customer','months':['2026-11'],'revision':fresh['revision'],'confirmed':True,
    })
    assert response.status_code==200,response.text
    result=response.json()
    assert len(result['documents'])==2
    nov_board=next(item for item in result['documents'] if item['id']!=legacy_board_id)
    assert nov_board['name']=='2026-11 对账单'
    assert nov_board['billing_months']==['2026-11']
    assert [line['order_no'] for line in nov_board['statement']['rows']]==[second.order_no]
    assert result['payload']['tasks'][str(second.id)]['board_id']==nov_board['id']
    assert result['payload']['tasks'][str(first.id)]['board_id']==legacy_board_id
