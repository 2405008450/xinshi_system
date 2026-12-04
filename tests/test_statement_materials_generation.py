from copy import deepcopy
from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup, imported
from tests.statement_materials_support import configure,STAMP
from statement_materials import hydrate
import customer_statement_workspace as work
import customer_statements as settings


@pytest.mark.parametrize('app_env',[None,'development','production'])
@pytest.mark.parametrize('subject',['guangzhou','shenzhen','shanghai'])
def test_generation_uses_current_company_materials_in_every_environment(setup,monkeypatch,app_env,subject):
    http,db,clients,_,user,project,_=setup
    if app_env is None:monkeypatch.delenv('APP_ENV',raising=False)
    else:monkeypatch.setenv('APP_ENV',app_env)
    configure(db,'company' if subject=='guangzhou' else subject)
    company=settings.SUBJECTS[subject][1]
    fields={'company':company,'bank_name':'obsolete','account_name':'old','account_number':'old','stamp_image':'old'}
    hydrate(db,fields)
    assert fields['account_number']=='TEST ACCOUNT' and fields['stamp_image']==STAMP
    # 旧空白单据继续保留；本次追加生成不能继承其中的空值。
    state=imported(setup,['2026-10'])
    saved=db.get(work.StatementWorkspace,clients[0].id)
    previous=deepcopy(saved.payload)
    old_id=previous['boards'][0]['id']
    for name in settings.PRIVATE_STATEMENT_FIELDS:previous['boards'][0]['fields'].pop(name,None)
    previous['boards'][0]['fields']['company']=company
    previous['boards'][0]['fields']['subject_key']=subject
    previous['boards'][0]['company_materials_verified']=False
    saved.payload=previous;db.commit()
    result=http.post('/translation-statement-workspaces/import',json={'project_id':str(project.id),'months':['2026-10'],'revision':saved.revision,'confirmed':True,'board_id':old_id,'append_to_board':True})
    assert result.status_code==200,result.text
    db.expire_all();current=db.get(work.StatementWorkspace,clients[0].id)
    board=next(item for item in current.payload['boards'] if item['id']==old_id)
    assert board['fields']['account_number']=='TEST ACCOUNT'
    assert board['fields']['stamp_image']==STAMP
    history=db.query(work.StatementWorkspaceHistory).filter_by(client_id=clients[0].id,revision=current.revision).one()
    assert history.changes['generation']['documents'][0]['statement']['stamp_image']==STAMP
    assert 'TEST ACCOUNT' in result.text
    assert result.json()['documents'][0]['statement']['stamp_image']==STAMP
    monkeypatch.setenv('APP_ENV','production')
    visible=http.get(f'/translation-statement-workspaces/{clients[0].id}').json()
    assert next(item for item in visible['documents'] if item['id']==old_id)['statement']['stamp_image']==STAMP
    exported=http.get(f'/translation-statement-workspaces/{clients[0].id}/excel',params={'revision':current.revision,'board_ids':old_id,'expected_stamp':True})
    assert exported.status_code==200,exported.text[:100] if exported.status_code!=200 else ''
    from io import BytesIO
    from openpyxl import load_workbook
    sheet=load_workbook(BytesIO(exported.content)).active
    # 公司资料仍绑定快照；不含税导出必须等待选择个人账户。
    values=[str(value) for row in sheet.values for value in row if value is not None]
    assert '请选择个人收款信息' in values
    assert not any('TEST ACCOUNT' in value for value in values)
    assert len(sheet._images)==1


@pytest.mark.parametrize('missing',list(settings.PRIVATE_STATEMENT_FIELDS))
def test_missing_material_blocks_generation_without_touching_old_documents(setup,monkeypatch,missing):
    http,db,clients,_,_,project,_=setup
    monkeypatch.setenv('APP_ENV','development')
    state=imported(setup,['2026-10'])
    saved=db.get(work.StatementWorkspace,clients[0].id);old=deepcopy(saved.payload);revision=saved.revision
    row=db.get(settings.CustomerStatementSettings,'company');setattr(row,missing,None if missing=='stamp_image' else '');db.commit()
    response=http.post('/translation-statement-workspaces/import',json={'project_id':str(project.id),'months':['2026-10'],'revision':revision,'confirmed':True})
    assert response.status_code==422,response.text
    db.expire_all();assert db.get(work.StatementWorkspace,clients[0].id).payload==old
    assert db.get(work.StatementWorkspace,clients[0].id).revision==revision
    # 补齐公司设置后直接再次生成，无需删除原单据。
    row=db.get(settings.CustomerStatementSettings,'company')
    setattr(row,missing,STAMP if missing=='stamp_image' else {'bank_name':'TEST BANK','account_name':'TEST COMPANY','account_number':'TEST ACCOUNT'}[missing])
    db.commit()
    retry=http.post('/translation-statement-workspaces/import',json={'project_id':str(project.id),'months':['2026-10'],'revision':revision,'confirmed':True})
    assert retry.status_code==200,retry.text
    assert any(board['id']==state['documents'][0]['id'] for board in retry.json()['documents'])
    assert next(board for board in retry.json()['documents'] if board['status']=='active')['statement']['stamp_image']==STAMP


def test_special_materials_are_preserved_and_partial_custom_account_is_not_mixed(environment):
    db,_=environment;configure(db)
    special={'company':settings.COMPANY,'bank_name':'CUSTOM BANK','account_name':'CUSTOM OWNER','account_number':'CUSTOM NUMBER','stamp_image':'custom-stamp'}
    old=deepcopy(special);hydrate(db,special,special=True);assert special==old
    partial={'company':settings.COMPANY,'bank_name':'CUSTOM BANK'}
    with pytest.raises(HTTPException) as error:hydrate(db,partial,special=True)
    assert error.value.status_code==422


def test_generation_does_not_require_customer_settings_edit_permission(setup,monkeypatch):
    http,db,clients,granted,_,project,_=setup
    monkeypatch.setenv('APP_ENV','production')
    granted.discard('clients:write')
    assert http.put('/customer-statement-settings',json={'revision':0}).status_code==403
    state=imported(setup,['2026-10'])
    assert state['documents'][0]['statement']['stamp_image']==STAMP
    assert state['documents'][0]['statement']['settings']['account_number']=='TEST ACCOUNT'
    # 未核验的旧数据仍保持原本的本地脱敏规则。
    stored=db.get(work.StatementWorkspace,clients[0].id)
    legacy=deepcopy(stored.payload);legacy['boards'][0]['company_materials_verified']=False
    stored.payload=legacy;db.commit()
    monkeypatch.setenv('APP_ENV','development')
    hidden=http.get(f'/translation-statement-workspaces/{clients[0].id}').json()
    assert hidden['documents'][0]['statement']['stamp_image'] is None
    repaired=http.post('/translation-statement-workspaces/import',json={'project_id':str(project.id),'months':['2026-10'],'revision':stored.revision,'confirmed':True,'board_id':state['documents'][0]['id'],'append_to_board':True})
    assert repaired.status_code==200,repaired.text
    assert repaired.json()['documents'][0]['statement']['settings']['account_number']=='TEST ACCOUNT'


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
@pytest.mark.parametrize('app_env',[None,'development','production'])
def test_all_business_modules_store_complete_materials_independent_of_actor(environment,monkeypatch,module,app_env):
    import interpretation_statement_workspace as workspace
    import interpretation_customer_finance as finance
    import business_finance_source as source
    from tests.test_business_finance_workspace import seed
    from tests.test_interpretation_settlement_settings import seed as seed_oral
    db,users=environment
    if app_env is None:monkeypatch.delenv('APP_ENV',raising=False)
    else:monkeypatch.setenv('APP_ENV',app_env)
    monkeypatch.setattr(finance,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    if module=='interpretation':
        _,_,_,_,projects=seed_oral(environment,monkeypatch);project=projects[0];mode='sub_client'
    else:
        import business_finance as business
        _,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
        value=business.record(db,module,project.id).payload;value['settlement']['payment_method']='monthly'
        business.append(db,module,project,value,users[0]);db.commit();mode='monthly'
    token=source.MODULE.set(module)
    try:
        for actor in users:
            row=finance.record(db,'client',project.client_id)
            revision=((row.payload if row else {}).get('_oral_workspace') or {}).get('revision',0)
            result=workspace.write(project.id,workspace.Write(revision=revision,mode=mode,action='generate',months=['2026-11']),db,actor)
            stored=finance.record(db,'client',project.client_id).payload['_oral_workspace']
            active=next(item for item in stored['boards'] if item['group']==result['group'] and item['status']=='active')
            assert active['statement']['settings']['account_number']=='TEST ACCOUNT'
            assert active['statement']['stamp_image']==STAMP
            assert 'TEST ACCOUNT' in str(result)
        exported=workspace.export(project.id,active['id'],'excel',db,actor,amount_decimals=2,expected_stamp=True,unit_price_decimals=4,subtotal_decimals=2,total_decimals=2,hidden_columns=None,client_name_mode='full',sub_client_display='header')
        from io import BytesIO
        from openpyxl import load_workbook
        sheet=load_workbook(BytesIO(exported.body)).active
        assert any('TEST ACCOUNT' in str(value) for row in sheet.values for value in row if value is not None)
        assert len(sheet._images)==1
    finally:source.MODULE.reset(token)
