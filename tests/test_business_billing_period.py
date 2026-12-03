from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
import business_finance as finance
from models import Client
from annotation_models import AnnotationProject
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_month_and_period_share_finance_payload_and_preserve_other_fields(environment,monkeypatch,module):
    db,(user,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    before=deepcopy(finance.record(db,module,project.id).payload)
    options=finance.billing_period(module,project.id,'2026-12',db,user)
    saved=finance.save_billing_period(module,project.id,finance.BillingPeriodWrite(month='2026-12',revision=options['revision'],create_period=True),db,user)
    assert saved['billing_month']=='2026-12'
    assert saved['payload']['settlement']['period_number']==1
    read=finance.read(module,project.id,db,user)
    assert read['payload']==saved['payload']
    assert read['payload']['rates']==before['rates']
    stored=finance.record(db,module,project.id).payload
    assert stored['settlement']=={**before['settlement'],'billing_month':'2026-12','period_number':1}
    for key in before.keys()-{'revision','settlement','salary_multiplier'}:assert stored[key]==before[key]
    if before.get('salary_multiplier') is not None:assert Decimal(str(stored['salary_multiplier']))==Decimal(str(before['salary_multiplier']))
    existing=finance.billing_period(module,project.id,'2026-12',db,user)
    assert existing['board_id']=='2026-12:1' and existing['boards'][0]['number']==1
    with pytest.raises(HTTPException) as stale:
        finance.save_billing_period(module,project.id,finance.BillingPeriodWrite(month='2027-01',revision=0),db,user)
    assert stale.value.status_code==409
    unchanged=deepcopy(finance.record(db,module,project.id).payload)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:False)
    with pytest.raises(HTTPException) as denied:
        finance.save_billing_period(module,project.id,finance.BillingPeriodWrite(month='2027-01',revision=1),db,user)
    assert denied.value.status_code==403
    assert finance.record(db,module,project.id).payload==unchanged


def test_aggregated_annotation_children_follow_root_billing_period(environment,monkeypatch):
    db,(user,*_)=environment;monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,parent,_=seed(db)
    child=AnnotationProject(id=uuid4(),order_no='AP-261102-CHILD',project_name='子订单',client_id=client.id,parent_project_id=parent.id,project_types=['text'])
    db.add(child);db.commit()
    finance.save_billing_period('annotation',parent.id,finance.BillingPeriodWrite(month='2027-02',revision=0,period_number=3),db,user)
    value=finance.read('annotation',child.id,db,user)
    assert value['billed_by_parent'] and value['billing_month']=='2027-02' and value['effective_period_number']==3
    assert value['payload']['settlement']['billing_month'] is None
    with pytest.raises(HTTPException) as rejected:
        finance.save_billing_period('annotation',child.id,finance.BillingPeriodWrite(month='2027-03',revision=0),db,user)
    assert rejected.value.status_code==422


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_special_settlement_uses_same_dual_project_periods(environment,monkeypatch,module):
    db,(user,*_)=environment;monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    current=finance.read(module,project.id,db,user)
    finance.put(module,project.id,finance.Write.model_validate({**current['payload'],'settlement':{**current['payload']['settlement'],'payment_method':'special'}}),db,user)
    options=finance.billing_period(module,project.id,'2027-01',db,user)
    assert not options['boards'] and options['can_create']
    value=finance.save_billing_period(module,project.id,finance.BillingPeriodWrite(month='2027-01',revision=options['revision']),db,user)
    assert value['billing_month']=='2027-01' and value['payload']['settlement']['period_number'] is None
    changed=finance.save_billing_period(module,project.id,finance.BillingPeriodWrite(month='2027-01',revision=value['revision'],period_number=2),db,user)
    assert changed['first_billing_period']['number'] is None
    assert changed['second_billing_period']=={'month':'2027-01','number':2}


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_http_month_alias_and_other_client_period_isolation(environment,monkeypatch,module):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from database import get_db
    from tests.test_business_finance_workspace import business
    db,(user,*_)=environment;monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    other=Client(id=uuid4(),client_code='PERIOD-OTHER',client_name='其他客户');db.add(other);db.flush()
    model=business.source.MODELS[module]
    values=dict(id=uuid4(),order_no='PERIOD-OTHER-001',project_name='其他客户项目',client_id=other.id)
    if module=='annotation':values['project_types']=['text']
    another=model(**values);db.add(another);db.commit()
    finance.save_billing_period(module,another.id,finance.BillingPeriodWrite(month='2027-01',revision=0,period_number=9),db,user)
    app=FastAPI();app.include_router(finance.router);app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[finance.source.access]=lambda:user
    with TestClient(app) as http:
        url=f'/business-finance/{module}/project/{project.id}/billing-period'
        response=http.get(url,params={'month':'2027-01'});assert response.status_code==200,response.text
        assert response.json()['boards']==[]
        saved=http.put(url,json={'month':'2027-01','revision':0,'create_period':True});assert saved.status_code==200,saved.text
        assert saved.json()['payload']['settlement']['period_number']==1
        assert http.get(url,params={'month':'2027-99'}).status_code==422
