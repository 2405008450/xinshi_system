"""客户管理「财务信息 → 客户财务设置」读写隔离测试。"""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi import HTTPException

import business_finance as business
import interpretation_customer_finance as oral
import interpretation_settlement_settings as service
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
from tests.test_customer_settlement_choices import _add
from tests.test_customer_statements import project
from translation_billing_tax_mode import save as save_tax


@pytest.fixture
def scope(environment, monkeypatch):
    db, (user, *_) = environment
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)
    client, annotation, recruitment = seed(db)
    return db, user, client, annotation, recruitment


def read(db, user, client):
    return service.read('client', client.id, db, user, 'all')


def write(db, user, client, current, **fields):
    data = service.SettingsWrite(revision=current['revision'], versions=current['versions'], **fields)
    return service.write('client', client.id, data, db, user, 'all')


def test_four_types_use_project_votes_and_manual_source_is_field_specific(scope):
    db, user, client, *_ = scope
    root = project(db, client)
    save_tax(db, user, root, root, 'excl_tax')
    for n, module in enumerate(('interpretation', 'annotation', 'recruitment'), start=1):
        _add(db, module, client.id, n, {'_project_settlement_choices': {
            'tax_mode':'incl_tax', 'quotation_required':n == 1, 'payment_method':'monthly'}}, day=n)
    db.commit()
    current = read(db, user, client)
    assert current['tax_mode'] == 'incl_tax'
    assert current['choice_sources']['tax_mode']['total'] == 4
    assert current['choice_sources']['tax_mode']['count'] == 3
    assert current['quotation_required'] is False
    assert current['choice_sources']['quotation_required']['total'] == 3
    assert oral.record(db, 'client', client.id) is None
    updated = write(db, user, client, current, tax_mode='excl_tax')
    assert updated['tax_mode'] == 'excl_tax'
    source = updated['choice_sources']['tax_mode']
    assert source['kind']=='manual' and source['actor_name'] and source['at'].endswith('+08:00')
    assert updated['choice_sources']['payment_method']['kind'] == 'project'
    assert read(db, user, client) == updated
    assert write(db,user,client,updated,tax_mode=None)['tax_mode'] is None
    with pytest.raises(HTTPException) as error:
        write(db, user, client, current, statement_required=False)
    assert error.value.status_code == 409


def test_notes_do_not_change_sources_or_unrelated_fields(scope):
    db, user, client, annotation, _ = scope
    current = read(db, user, client)
    assert current['tax_mode'] is None and current['choice_sources'] == {}
    updated = write(db, user, client, current, invoice_required=False)
    assert updated['tax_mode'] is None and updated['invoice_required'] is False
    from customer_finance_settings import NOTES
    for group, fields in NOTES.items():
        for name in fields:
            updated = write(db, user, client, updated, **{group: {name: name}})
        assert updated[group] == {name: name for name in fields}
    assert updated['choice_sources'].keys() == {'invoice_required'}
    assert updated['tax_mode'] is None
    assert business.latest(db, 'annotation', annotation.id) is None
    assert read(db,user,client) == updated


def test_revision_permissions_and_scope(scope,monkeypatch):
    db, user, client, *_ = scope
    current = read(db, user, client)
    service.write('client',client.id,service.SettingsWrite(revision=0,collection_terms='月结'),db,user,'annotation')
    with pytest.raises(HTTPException) as conflict:
        write(db,user,client,current,payment_method='monthly')
    assert conflict.value.status_code == 409
    monkeypatch.setattr(oral,'user_has_permission',lambda db,uid,code:code=='projects:write')
    with pytest.raises(HTTPException) as denied:
        write(db,user,client,read(db,user,client),payment_method='monthly')
    assert denied.value.status_code == 403
    assert read(db,user,client)['payment_method'] is None
    with pytest.raises(HTTPException) as invalid:
        service.sub_client_project_rates(client.id,uuid4(),'annotation',db,user)
    assert invalid.value.status_code == 404


def test_project_updates_and_most_frequent_selection_survive_further_saves(scope):
    db,user,client,_,recruitment=scope
    for n in [2,3]:
        _add(db,'recruitment',client.id,n,{'revision':1,'rates':[],'settlement':{'quotation_required':False},
            '_project_settlement_choices':{'quotation_required':False}},day=n)
    db.commit()
    original=business.record(db,'recruitment',recruitment.id).payload
    payload=deepcopy(original)
    payload['settlement']['quotation_required']=True
    business.put('recruitment',recruitment.id,business.Write.model_validate(payload),db,user)
    result=read(db,user,client)
    assert result['quotation_required'] is False
    assert result['choice_sources']['quotation_required']['count']==2
    assert result['choice_sources']['quotation_required']['total']==3
    item=business.record(db,'recruitment',recruitment.id).payload
    assert item['settlement']['quotation_required'] is True
    item['explanation']='核对'
    data = business.Write.model_validate({k:v for k,v in item.items() if k in business.Write.model_fields})
    business.put('recruitment',recruitment.id,data,db,user)
    assert read(db,user,client)['choice_sources']==result['choice_sources']


@pytest.mark.parametrize('first,second', [('statement_subject_key','invoice_subject_key'),
                                          ('invoice_subject_key','statement_subject_key')])
def test_link_then_override_separate_rejoin_and_clear(scope,first,second):
    from invoice_parties import ClientInvoiceProfile, OrganizationInvoiceSubject
    from statement_subject_sync import read as statement_key
    db,user,client,annotation,_=scope
    for key in ('guangzhou','shenzhen','shanghai'):
        if not db.get(OrganizationInvoiceSubject,key):
            db.add(OrganizationInvoiceSubject(key=key,data={}))
    db.commit()
    initial = read(db,user,client)
    linked = write(db,user,client,initial,**{first:'shanghai'})
    assert linked[first]==linked[second]=='shanghai'
    assert linked['choice_sources'][second]['kind']=='linked'
    assert {row['field']:row['automatic'] for row in linked['subject_history']}=={first:False,second:True}
    assert all(row['actor_name'] and row['at'].endswith('+08:00') for row in linked['subject_history'])
    changed = write(db,user,client,linked,**{first:'guangzhou'})
    assert changed[first]==changed[second]=='guangzhou'
    split = write(db,user,client,changed,**{second:'shenzhen'})
    assert split[first]=='guangzhou' and split[second]=='shenzhen'
    assert len(split['subject_history'])==5
    assert split['subject_history'][0]['before']=='guangzhou' and not split['subject_history'][0]['automatic']
    split = write(db,user,client,split,**{first:'shanghai'})
    assert split[first]=='shanghai' and split[second]=='shenzhen'
    assert db.get(ClientInvoiceProfile,client.id).subject_key==split['invoice_subject_key']
    assert statement_key(db,client.id)==split['statement_subject_key']
    data = business.record(db,'annotation',annotation.id).payload
    assert data['invoice']['subject_key']==split['invoice_subject_key']
    assert data['settlement']['statement_subject_key']==split['statement_subject_key']
    notes = write(db,user,client,split,preference_notes={second:'单据说明'})
    assert notes['subject_history']==split['subject_history']
    together = write(db,user,client,notes,**{first:'shenzhen'})
    cleared = write(db,user,client,together,**{first:None})
    assert cleared[first] is None and cleared[second] is None
    assert read(db,user,client)==cleared
    assert db.get(ClientInvoiceProfile,client.id).subject_key is None
    assert statement_key(db,client.id) is None


def test_external_subject_change_after_manual_override(scope):
    from finance_subject_sync import synchronize
    db,user,client,*_=scope
    current=write(db,user,client,read(db,user,client),invoice_subject_key='guangzhou',statement_subject_key='shanghai')
    synchronize(db,user,client.id,'shenzhen',source='invoice')
    db.commit()
    after=read(db,user,client)
    assert after['invoice_subject_key']=='shenzhen' and after['statement_subject_key']=='shanghai'
    assert len(after['subject_history'])==len(current['subject_history'])+1
    assert after['subject_history'][0]['field']=='invoice_subject_key'
    with pytest.raises(HTTPException) as conflict:
        write(db,user,client,current,statement_subject_key='guangzhou')
    assert conflict.value.status_code==409
