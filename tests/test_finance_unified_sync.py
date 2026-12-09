"""只使用隔离 SQLite，验证四类财务同步边界。"""
from copy import deepcopy
from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
from tests.test_customer_statement_workspace import setup, imported
from tests.test_customer_statements import context
import business_finance as business
import business_reference_prices as prices
import interpretation_settlement_settings as settings
import interpretation_customer_finance as oral
import interpretation_statement_workspace as workspace
import business_finance_source as source


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)


def test_recruitment_reference_roundtrip_keeps_salary_headcount_and_adjustments(environment,allowed):
    db,(user,*_)=environment
    client,_,project=seed(db)
    payload=business.record(db,'recruitment',project.id).payload
    payload.update(salary_basis='100000',salary_multiplier='0.3')
    payload['rates'][0]['quantity']='2'
    payload['settlement_adjustments']=[{'currency':'CNY','legacy_amount':'123'}]
    business.put('recruitment',project.id,business.Write.model_validate(payload),db,user)
    library=prices.library(db,'recruitment',client.id)
    assert library['items'][0]['salary_multiplier']=='0.3'
    item={**library['items'][0],'salary_multiplier':'0.4'}
    prices.save_library(db,user,'recruitment',client.id,[item],library['version']);db.commit()
    updated=business.record(db,'recruitment',project.id).payload
    assert updated['salary_basis']=='100000'
    assert updated['salary_multiplier']=='0.4'
    assert updated['rates'][0]['quantity']=='2'
    assert updated['settlement_adjustments'][0]['legacy_amount']=='123'
    ref_version=prices.library(db,'recruitment',client.id)['version']
    changed=deepcopy(updated);changed['rates'][0]['quantity']='5'
    business.put('recruitment',project.id,business.Write.model_validate({key:value for key,value in changed.items() if key in business.Write.model_fields}),db,user)
    assert prices.library(db,'recruitment',client.id)['version']==ref_version
    with pytest.raises(HTTPException) as conflict:
        prices.save_library(db,user,'recruitment',client.id,[item],library['version'])
    assert conflict.value.status_code==409


def test_annotation_customer_price_and_finance_save_are_bidirectional(environment,allowed):
    from customer_annotation_rates import create_rate,RateInput
    from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS
    db,(user,*_)=environment
    client,project,_=seed(db)
    project.project_types=['audio_annotation']
    row=project.price_items[0];row.project_type='audio_annotation';row.unit='分钟';db.commit()
    create_rate(client.id,RateInput(project_type='audio_annotation',amount='.4',unit='minute',tax_prices={'unit_price_incl_tax':'.5'}),db,user)
    payload=business.record(db,'annotation',project.id).payload
    assert Decimal(payload['rates'][0]['amount'])==Decimal('.4')
    payload['rates'][0].update(direction=ANNOTATION_PROJECT_TYPE_LABELS['audio_annotation'],amount='.6',quantity='20',tax_prices={'unit_price_incl_tax':'.7'})
    business.put('annotation',project.id,business.Write.model_validate(payload),db,user)
    ref=prices.library(db,'annotation',client.id)['items'][0]
    assert Decimal(ref['amount'])==Decimal('.6')
    assert Decimal(ref['tax_prices']['unit_price_incl_tax'])==Decimal('.7')
    assert Decimal(row.amount)==Decimal('.125')  # 财务验收不改项目原报价。


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_customer_defaults_and_project_document_reverse_sync_are_module_isolated(environment,allowed,module):
    db,(user,*_)=environment
    client,annotation,recruitment=seed(db)
    project=annotation if module=='annotation' else recruitment
    current=settings.read('client',client.id,db,user,module)
    settings.write('client',client.id,settings.SettingsWrite(revision=current['revision'],payment_method='monthly',statement_required=False),db,user,module)
    payload=business.record(db,module,project.id).payload
    assert payload['settlement']['payment_method']=='monthly'
    assert payload['settlement']['statement_required'] is False
    payload['settlement']['statement_required']=True
    business.put(module,project.id,business.Write.model_validate(payload),db,user)
    assert settings.read('client',client.id,db,user,module)['statement_required'] is True
    assert settings.read('client',client.id,db,user,'interpretation')['payment_method'] is None


def test_active_statement_prices_and_notes_follow_finance_but_void_special_and_history_freeze(environment,allowed):
    db,(user,*_)=environment
    _,_,project=seed(db)
    payload=business.record(db,'recruitment',project.id).payload
    payload.update(salary_pricing=False)
    payload['rates'][0].update(amount='100',quantity='2')
    payload['settlement']['payment_method']='monthly'
    business.append(db,'recruitment',project,payload,user);db.commit()
    token=source.MODULE.set('recruitment')
    try:
        state=workspace.write(project.id,workspace.Write(revision=0,mode='monthly',action='generate',months=['2026-11']),db,user)
        board=state['documents'][0]
        saved=oral.record(db,'client',project.client_id)
        all_data=deepcopy(saved.payload)
        original=deepcopy(all_data['_oral_workspace']['boards'][0])
        void=deepcopy(original);void.update(id=str(uuid4()),status='void')
        special=deepcopy(original);special.update(id=str(uuid4()),mode='special',group='recruitment:special:'+str(project.client_id))
        all_data['_oral_workspace']['boards'].extend([void,special])
        saved.payload=all_data;db.commit()
        current=business.record(db,'recruitment',project.id)
        updated=deepcopy(current.payload);updated['rates'][0]['amount']='150';updated['settlement']['customer_explanation']='财务客户说明'
        business.put('recruitment',project.id,business.Write.model_validate(updated),db,user)
        ws=oral.record(db,'client',project.client_id).payload['_oral_workspace']
        active=next(item for item in ws['boards'] if item['id']==board['id'])
        assert workspace.rendered(active)['statement']['totals']=={'CNY':'300.00'}
        assert active['statement']['rows'][0]['remarks']=='财务客户说明'
        assert next(item for item in ws['boards'] if item['id']==void['id'])==void
        assert next(item for item in ws['boards'] if item['id']==special['id'])==special
        # 恢复成可编辑的普通结算范围，再验证单内客户说明反向同步。
        stored=oral.record(db,'client',project.client_id)
        cleaned=deepcopy(stored.payload)
        cleaned['_oral_workspace']['boards']=[item for item in cleaned['_oral_workspace']['boards'] if item['id']!=special['id']]
        stored.payload=cleaned;db.commit()
        row=active['statement']['rows'][0]
        workspace.write(project.id,workspace.Write(revision=ws['revision'],mode='monthly',action='edit_row',board_id=active['id'],data={'row_id':row['line_id'],'fields':{'remarks':'单内回写'}}),db,user)
        assert business.record(db,'recruitment',project.id).payload['settlement']['customer_explanation']=='单内回写'
        cleared=business.record(db,'recruitment',project.id).payload
        cleared['rates']=[]
        business.put('recruitment',project.id,business.Write.model_validate({key:value for key,value in cleared.items() if key in business.Write.model_fields}),db,user)
        refreshed=oral.record(db,'client',project.client_id).payload['_oral_workspace']
        pending=next(item for item in refreshed['boards'] if item['id']==active['id'])
        assert pending['statement']['rows'][0]['root_id']==str(project.id)
        assert workspace.rendered(pending)['statement']['totals']=={}
        assert workspace.rendered(pending)['statement']['pending']
    finally:source.MODULE.reset(token)


def test_translation_price_save_updates_existing_statement_and_quotation(setup):
    import translation_finance_audit as audit
    import translation_document_requirements as documents
    import customer_statement_workspace as translation_workspace
    http,db,clients,_,user,project,_=setup
    state=imported(setup,['2026-10'])
    documents.save(db,project,quotation_draft=documents.QuotationDraft(items=[{'unit_price':999,'quantity':1}]),actor_id=user.id)
    db.commit()
    before=audit.capture(project)
    project.customer_charge_items[0].unit_price_excl_tax=200
    audit.append(db,user,project,before);db.commit()
    result=http.get(f'/translation-statement-workspaces/{clients[0].id}').json()
    line=result['documents'][0]['statement']['rows'][0]
    assert Decimal(line['unit_price'])==Decimal('200')
    assert result['documents'][0]['statement']['totals']=={'CNY':'246.80'}
    quote=documents.quotation(db,project)['document']
    assert Decimal(quote['items'][0]['unit_price'])==Decimal('200')


def test_oral_normal_save_automatically_backwrites_customer_and_matching_project(environment,allowed):
    from tests.test_customer_finance_sync import oral_setup,oral_rate
    db,(user,*_)=environment
    client,projects=oral_setup(db)
    oral.save(db,user,'client',client.id,oral.FinanceWrite(revision=0,rates=[oral_rate()]))
    project=oral.context(db,'project',projects[0].id)
    oral.save(db,user,'project',projects[0].id,oral.FinanceWrite(revision=project['revision'],rates=[oral_rate(amount=300,quantity=3)]))
    assert oral.context(db,'client',client.id)['payload']['rates'][0]['amount']=='300'
    assert oral.context(db,'project',projects[1].id)['payload']['rates'][0]['amount']=='300'
    assert oral.context(db,'project',projects[0].id)['payload']['rates'][0]['quantity']=='3'
