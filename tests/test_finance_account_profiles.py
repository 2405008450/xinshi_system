"""公司/个人账户隔离、旧资料保留、附件校验及创建权限：仅内存数据库。"""
from base64 import b64encode
from uuid import UUID
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
import customer_statements as statements
import finance_account_profiles as accounts
import business_options as options
from tools.apply_finance_account_profiles_migration import apply_migration


@pytest.fixture
def workspace(context,monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    http,db,clients,granted,user=context
    http.app.include_router(accounts.router)
    apply_migration(db.connection());apply_migration(db.connection());options.seed_defaults(db.connection());db.commit()
    return http,db,granted,user


def data(**extra):
    return dict(revision=0,bank_name='隔离银行',account_name='隔离账户',account_number='DEMO-ONLY',notes='隔离备注',attachments=[{'name':'demo.txt','content':b64encode(b'test-only').decode()}],**extra)


@pytest.mark.parametrize('path,endpoint',[
    ('/finance/collection-accounts', accounts.overview),
    ('/finance/collection-accounts/statement-options', accounts.statement_options),
])
def test_application_routes_collection_accounts_before_finance_uuid(path,endpoint):
    import main  # 仅检查真实应用路由，不启动服务或访问业务库。
    from starlette.routing import Match
    scope={'type':'http','path':path,'method':'GET','root_path':''}
    route=next(route for route in main.app.routes if route.matches(scope)[0]==Match.FULL)
    # FastAPI 新版保留 IncludedRouter，旧版直接展开 APIRoute。
    if hasattr(route,'original_router'):
        assert route.original_router is accounts.router
        route=next(item for item in accounts.router.routes if item.matches(scope)[0]==Match.FULL)
    assert route.endpoint is endpoint


def test_overview_three_companies_personal_accounts_no_private_fields(workspace):
    http,db,*_=workspace
    result=http.get('/finance/collection-accounts').json()
    assert [row['subject_key'] for row in result['companies']]==['guangzhou','shenzhen','shanghai']
    assert {row['name']:row['account_type'] for row in result['personal']}==accounts.PRESET_TYPES
    assert all('bank_name' not in row and 'attachments' not in row for row in result['personal'])


def test_removed_legacy_accounts_are_absent_from_settings_and_statement_choices(workspace):
    http,db,_,user=workspace
    for name in accounts.REMOVED_ACCOUNT_OPTIONS:
        options.add_one(db,user,'payment_account',name)
    db.commit()
    settings=http.get('/finance/collection-accounts')
    choices=http.get('/finance/collection-accounts/statement-options')
    assert settings.status_code==choices.status_code==200
    assert not accounts.REMOVED_ACCOUNT_OPTIONS.intersection(row['name'] for row in settings.json()['personal'])
    assert not accounts.REMOVED_ACCOUNT_OPTIONS.intersection(row['name'] for row in choices.json()['items'])
    assert '赵震锋招行' in {row['name'] for row in settings.json()['personal']}
    assert db.query(options.BusinessOption).filter(options.BusinessOption.name.in_(accounts.REMOVED_ACCOUNT_OPTIONS)).count()==4


@pytest.mark.parametrize('subject',['guangzhou','shenzhen','shanghai'])
def test_company_account_notes_attachment_reuse_and_stamp_preserved(workspace,subject):
    http,db,*_=workspace
    key='company' if subject=='guangzhou' else subject
    db.add(statements.CustomerStatementSettings(key=key,revision=1,bank_name='原开户行',account_name='原账户',account_number='ORIGINAL',stamp_image='original-stamp'));db.add(statements.CollectionAccountMaterials(key=key,notes='原备注',attachments=[]));db.commit()
    url='/finance/collection-accounts/companies/'+subject
    old=http.get(url).json();assert old['bank_name']=='原开户行' and old['notes']=='原备注'
    body=data();body['revision']=1
    saved=http.put(url,json=body);assert saved.status_code==200,saved.text
    assert saved.json()['attachments']==body['attachments'] and saved.json()['notes']=='隔离备注'
    assert db.get(statements.CustomerStatementSettings,key).stamp_image=='original-stamp'
    assert http.put(url,json=body).status_code==409
    other='shanghai' if subject!='shanghai' else 'guangzhou'
    assert http.get('/finance/collection-accounts/companies/'+other).json()['bank_name']==''
    assert http.get('/customer-statement-settings',params={'subject_key':subject}).json()['account_number']=='DEMO-ONLY'


def test_legacy_default_company_is_not_assumed_guangzhou(workspace):
    http,db,*_=workspace
    db.add(statements.CustomerStatementCompany(key='company',company=statements.SUBJECTS['shenzhen'][1]));db.add(statements.CustomerStatementSettings(key='company',revision=1,bank_name='深圳原账户'));db.add(statements.CollectionAccountMaterials(key='company',notes='深圳原备注',attachments=[]));db.commit()
    assert http.get('/finance/collection-accounts/companies/shenzhen').json()['notes']=='深圳原备注'
    assert http.put('/finance/collection-accounts/companies/guangzhou',json=data()).status_code==200
    assert db.get(statements.CustomerStatementSettings,'company').bank_name=='深圳原账户'


@pytest.mark.parametrize('account_type',['bank','wallet'])
def test_personal_create_save_reopen_and_option_shared(workspace,account_type):
    http,db,granted,user=workspace
    row=http.post('/finance/collection-accounts/personal',json={'name':'新'+account_type,'account_type':account_type});assert row.status_code==200,row.text
    key=row.json()['id'];url='/finance/collection-accounts/personal/'+key
    original=http.get(url).json();assert original['account_type']==account_type and original['revision']==1
    body=data(account_type=account_type);body['revision']=1
    if account_type=='wallet':body.update(bank_name='',account_name='',account_number='')
    saved=http.put(url,json=body);assert saved.status_code==200,saved.text
    assert saved.json()['revision']==2 and http.get(url).json()['attachments']==body['attachments']
    assert http.put(url,json=body).status_code==409
    option=db.get(options.BusinessOption,UUID(key));assert option.kind=='payment_account' and option.active and option.created_by==user.id
    assert db.get(accounts.PaymentAccountProfile,UUID(key)).updated_by==user.id
    assert saved.json()['updated_at'].endswith('+08:00')
    assert http.post('/finance/collection-accounts/personal',json={'name':'新'+account_type,'account_type':account_type}).status_code==409


def test_types_validation_disabled_and_company_exclusion(workspace):
    http,db,*_=workspace
    listed=http.get('/finance/collection-accounts').json()['personal']
    wallet=next(row for row in listed if row['name']=='LULU微信');url='/finance/collection-accounts/personal/'+wallet['id']
    assert http.put(url,json=data(account_type='bank')).status_code==422
    assert http.put(url,json=data(account_type='wallet')).status_code==422
    body=data(account_type='wallet');body.update(bank_name='',account_name='',account_number='');body['attachments']=[{'name':'x','content':'@@@@'}]
    assert http.put(url,json=body).status_code==422
    row=db.get(options.BusinessOption,UUID(wallet['id']));row.active=False;db.commit();body['attachments']=[]
    assert http.put(url,json=body).status_code==409
    assert http.get(url).status_code==200
    for name in ['现金','广州公司公账','__add_payment_account__',' ']:
        assert http.post('/finance/collection-accounts/personal',json={'name':name,'account_type':'bank'}).status_code==422


def test_stamp_only_save_preserves_company_bank_data(workspace):
    http,db,*_=workspace
    assert http.put('/finance/collection-accounts/companies/shanghai',json=data()).status_code==200
    result=http.put('/customer-statement-settings',params={'subject_key':'shanghai'},json={'revision':1,'company':statements.SUBJECTS['shanghai'][1],'stamp_image':None})
    assert result.status_code==200,result.text
    assert result.json()['bank_name']=='隔离银行' and result.json()['account_number']=='DEMO-ONLY'
    assert http.get('/finance/collection-accounts/companies/shanghai').json()['notes']=='隔离备注'


def test_profile_access_and_environment_guards(workspace,monkeypatch):
    http,db,granted,*_=workspace
    monkeypatch.setenv('APP_ENV','development')
    assert http.get('/finance/collection-accounts').status_code==200
    assert http.get('/finance/collection-accounts/companies/guangzhou').status_code==403
    assert http.post('/finance/collection-accounts/personal',json={'name':'禁止本地维护','account_type':'bank'}).status_code==403
    granted.discard('clients:write')
    assert http.get('/finance/collection-accounts').status_code==403


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('special',[False,True])
def test_relocated_settings_still_generate_account_logo_stamp_in_four_types(workspace,environment,monkeypatch,module,special):
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.statement_materials_support import STAMP
    from tests.test_statement_branding_presentation import logo
    http,db,granted,user=workspace
    granted.add('projects:write')
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    import interpretation_customer_finance as finance
    monkeypatch.setattr(finance,'user_has_permission',lambda *_:True)
    if module=='translation':
        from tests.test_customer_statements import project
        from models import Client
        owner=project(db,db.query(Client).first(),month='2026-11',fixed=True)
        if special:
            from translation_document_requirements import save
            save(db,owner,payment_method='special',statement_required=True,actor_id=user.id);db.commit()
    elif module=='interpretation':
        from tests.test_interpretation_settlement_settings import seed
        *_,projects=seed(environment,monkeypatch);owner=projects[4] if special else projects[0]
    else:
        from tests.test_business_finance_workspace import seed
        import business_finance as business
        _,annotation,recruitment=seed(db);owner=annotation if module=='annotation' else recruitment
        payload=business.record(db,module,owner.id).payload;payload['settlement']['payment_method']='special' if special else 'monthly';business.append(db,module,owner,payload,user);db.commit()
    current=http.get('/finance/collection-accounts/companies/guangzhou').json()
    body=data();body['revision']=current['revision'];assert http.put('/finance/collection-accounts/companies/guangzhou',json=body).status_code==200
    current=http.get('/customer-statement-settings').json()
    assert http.put('/customer-statement-settings',json={'revision':current['revision'],'stamp_image':STAMP}).status_code==200
    assert http.put('/company-logo-settings',json={'logo_revision':0,'logo_image':logo()}).status_code==200
    personal=http.post('/finance/collection-accounts/personal',json={'name':'生成绑定个人银行','account_type':'bank'}).json()
    personal_body=data(account_type='bank');personal_body.update(revision=1,account_number='PERSONAL-001')
    assert http.put('/finance/collection-accounts/personal/'+personal['id'],json=personal_body).status_code==200
    if module=='translation':
        import customer_statement_workspace as work
        http.app.include_router(work.router)
        state=http.post('/translation-statement-workspaces/import',json={'project_id':str(owner.id),'months':['2026-11'],'revision':0,'confirmed':True,'settlement_scope':'special' if special else 'standard'})
        assert state.status_code==200,state.text
        document=state.json()['documents'][0]
        state=http.post(f'/translation-statement-workspaces/{owner.client_id}/actions',params={'settlement_scope':'special' if special else 'standard'},json={'revision':state.json()['revision'],'action':'select_collection_account','data':{'board_id':document['id'],'choice':personal['id']},'confirmed':True})
        assert state.status_code==200,state.text
        document=state.json()['documents'][0];paper=document['statement']
        exported=http.get(f'/translation-statement-workspaces/{owner.client_id}/excel',params={'board_ids':document['id'],'revision':state.json()['revision'],'settlement_scope':'special' if special else 'standard'})
        assert exported.status_code==200;excel=exported.content
    else:
        import business_finance_source as source
        import interpretation_statement_workspace as work
        token=source.MODULE.set(module)
        try:
            mode='special' if special else 'sub_client' if module=='interpretation' else 'monthly'
            state=work.write(owner.id,work.Write(revision=0,mode=mode,action='generate',months=['2026-11']),db,user)
            stored=finance.record(db,'client',owner.client_id).payload['_oral_workspace']
            document=next(item for item in stored['boards'] if item['status']=='active')
            state=work.write(owner.id,work.Write(revision=state['revision'],mode=mode,action='select_collection_account',board_id=document['id'],data={'choice':personal['id']}),db,user)
            stored=finance.record(db,'client',owner.client_id).payload['_oral_workspace'];document=next(item for item in stored['boards'] if item['id']==document['id']);paper=document['statement']
            excel=work.export(owner.id,document['id'],'excel',db,user,amount_decimals=2,expected_stamp=True,unit_price_decimals=4,subtotal_decimals=2,total_decimals=2,hidden_columns=None,client_name_mode='full',sub_client_display='header').body
        finally:source.MODULE.reset(token)
    assert paper['logo_image'] and paper['stamp_image'] and paper['settings']['account_number']=='DEMO-ONLY'
    sheet=load_workbook(BytesIO(excel)).active
    assert len(sheet._images)==2
    from statement_collection_accounts import uses_personal
    exported_text=str([[value for value in row] for row in sheet.values])
    assert ('DEMO-ONLY' in exported_text) is (not uses_personal(paper))
    assert paper['personal_collection_account']['account_number']=='PERSONAL-001'
    assert ('PERSONAL-001' in exported_text) is uses_personal(paper)
    from statement_pdf import pdf_bytes
    from pypdf import PdfReader
    pdf=PdfReader(BytesIO(pdf_bytes([paper])))
    assert len(pdf.pages[0].images)==2
    assert ('DEMO-ONLY' in ''.join(page.extract_text() for page in pdf.pages)) is (not uses_personal(paper))
