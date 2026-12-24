"""客户拆分接口回归。仅使用隔离内存库。"""
from datetime import date
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import insert

import client_split as split
import interpretation_customer_finance as oral
from business_numbering import BusinessNumberLease
from client_acquisition_source import ClientAcquisitionSource
from client_consolidation_history import ClientConsolidationHistory, history_page
from client_contact_people import ClientContactPerson, ClientContactPersonDetail
from client_followup_actions import FollowUpAction, FollowUpActionItem, FollowUpActionPlan
from client_followups import ClientFollowUp
from customer_contracts import CustomerContract
from customer_requirements import CustomerRequirement
from database import get_db
from models import Client, ClientContact, TranslationProject
from routers import auth
from tests.test_chat_participant_access import environment
from translation_customer_type import ClientCustomerType


@pytest.fixture
def api(environment, monkeypatch):
    db, users = environment
    db.autoflush = False
    db.info['number_actor'] = users[0].id
    old = Client(id=uuid4(), client_code='CL-OLD', client_name='星海文化有限公司',
                 client_short_name='星海文化', english_name='Old', field_level1='文化',
                 client_status='active', city='广州', remarks='保留备注', manager_contact='内部保密')
    old.full_address = '广州海滨路1号'
    old.cooperation_info = '每周交付'
    db.add(old)
    db.flush()
    for position, name in enumerate(('甲', '乙')):
        db.add(ClientContactPerson(client_id=old.id, contact_name=name, normalized_name=name, position=position))
    db.add_all([ClientCustomerType(client_id=old.id, customer_type='企业客户'),
                ClientAcquisitionSource(client_id=old.id, manual_source='同事介绍', updated_by=users[0].id),
                CustomerRequirement(client_id=old.id, module='translation', field='remarks', content='保留表格'),
                ClientFollowUp(client_id=old.id, content='会后确认', followed_on=date(2026, 12, 20),
                               followed_by='甲', created_by=users[0].id, created_by_name='甲'),
                ClientContact(id=uuid4(), client_id=old.id, contact_name='甲', description='到访')])
    db.execute(insert(TranslationProject.__table__).values(
        id=uuid4(), order_no='TP-DEMO-001', project_name='示例', client_id=old.id))
    db.commit()
    app = FastAPI()
    app.include_router(split.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: users[0]
    allowed = {'clients:read', 'clients:write', 'projects:read', 'projects:write', 'consultations:read'}
    for module in (auth, oral):
        monkeypatch.setattr(module, 'user_has_permission', lambda db, uid, perm: perm in allowed)
    with TestClient(app, base_url='http://testserver/clients/split/') as http:
        yield db, http, old, allowed


def post(http, path, data, status=200):
    result = http.post(path, json=data)
    assert result.status_code == status, result.text
    return result.json()


def prepare(http, old):
    data = post(http, 'prepare', dict(client_id=str(old.id)))
    assert '内部保密' not in str(data)
    assert all(row['value'] and 'raw' not in row for row in data['items'])
    assert not any(i['key'] == 'field:country' for i in data['items'])
    assignments = {row['key']: 1 if row['label'] in ('乙', '备注') else 2 for row in data['items']}
    return dict(client_id=str(old.id), new_code=data['new_code'], client_name='星海贸易有限公司',
                client_short_name='星海贸易', english_name='', token=data['token'], assignments=assignments)


def test_assignments_and_names(api):
    db, http, old, allowed = api
    data = prepare(http, old)
    assert not db.query(BusinessNumberLease).count()
    assignments = data['assignments']
    for payload in ({}, dict.fromkeys(assignments, 1), dict(assignments, other=2),
                    {**assignments, 'field:city': 3}, {**assignments, 'field:city': True}):
        post(http, 'preview', dict(data, assignments=payload), 422)
    for change in (dict(client_name=old.client_name), dict(client_short_name='星 海文化'), dict(client_name=' ')):
        post(http, 'preview', dict(data, **change), 422)
    post(http, 'apply', data, 409)
    preview = post(http, 'preview', data)
    assert preview['counts'] == {'created': len(assignments)-2, 'original': 2}
    assert not db.query(BusinessNumberLease).count()
    post(http, 'apply', dict(data, token=preview['token'], client_name='改名'), 409)
    post(http, 'apply', dict(data, token=preview['token'], assignments={**assignments, 'field:city': 1}), 409)
    assert db.query(Client).count() == 1
    allowed.remove('clients:write')
    post(http, 'prepare', dict(client_id=str(old.id)), 403)


def test_transfer_and_history(api):
    db, http, old, _ = api
    data = prepare(http, old)
    data['token'] = post(http, 'preview', data)['token']
    saved = post(http, 'apply', data)
    db.expire_all()
    new = db.query(Client).filter_by(client_code=data['new_code']).one()
    assert new.client_short_name == '星海贸易' and str(new.id) == saved['new_client_id']
    assert old.client_short_name == '星海文化' and new.english_name is None
    assert old.remarks == '保留备注' and new.remarks is None
    assert not old.full_address and new.full_address == '广州海滨路1号'
    assert not old.cooperation_info and new.cooperation_info == '每周交付'
    assert not old.city and new.city == '广州'
    assert not old.manager_contact and new.manager_contact == '内部保密'
    assert db.query(ClientContactPerson).filter_by(client_id=new.id).one().contact_name == '甲'
    assert db.query(ClientContactPerson).filter_by(client_id=old.id).one().contact_name == '乙'
    for model in (CustomerRequirement, ClientCustomerType, ClientAcquisitionSource, ClientContact,
                  ClientFollowUp, TranslationProject):
        assert db.query(model).one().client_id == new.id
    for uid in (new.id, old.id):
        history = history_page(db, uid, 1, 10)
        assert history['total'] == 1 and '客户拆分' in str(history) and '内部保密' not in str(history)
        assert 'TP-DEMO-001' in str(history)
    post(http, 'apply', data, 409)
    assert db.query(Client).count() == 2
    assert db.query(BusinessNumberLease).one().state == 'used'


def test_stale_and_rollback(api, monkeypatch):
    db, http, old, _ = api
    data = prepare(http, old)
    data['token'] = post(http, 'preview', data)['token']
    db.query(ClientContactPerson).filter_by(contact_name='乙').one().contact_name = '新联系人'
    db.commit()
    post(http, 'apply', data, 409)
    data = prepare(http, old)
    data['token'] = post(http, 'preview', data)['token']
    def fail(*args, **kwargs):
        raise split.HTTPException(422, '项目冲突')
    monkeypatch.setattr(split.projects, 'transfer', fail)
    post(http, 'apply', data, 422)
    assert not db.query(BusinessNumberLease).count()
    assert db.query(Client).count() == 1 and old.city == '广州'
    assert db.query(ClientContactPerson).filter_by(client_id=old.id).count() == 2
    assert not db.query(ClientConsolidationHistory).count()


def test_code_conflict_does_not_invalidate_assignment_revision(api):
    db, http, old, _ = api
    data = prepare(http, old)
    before = post(http, 'prepare', dict(client_id=str(old.id)))
    db.add(Client(id=uuid4(), client_code=data['new_code'], client_name='新建客户', client_short_name='新建'))
    db.commit()
    post(http, 'preview', data, 409)
    updated = post(http, 'prepare', dict(client_id=str(old.id)))
    assert before['revision'] == updated['revision'] and before['new_code'] != updated['new_code']
    data.update(new_code=updated['new_code'], token=updated['token'])
    post(http, 'preview', dict(data, client_name='新 建客户'), 422)
    data['token'] = post(http, 'preview', data)['token']
    post(http, 'apply', data)
    assert db.query(Client).count() == 3


def test_action_contact_and_contract(api):
    db, http, old, _ = api
    follow = db.query(ClientFollowUp).one()
    action = FollowUpAction(id=uuid4(), action_date=follow.followed_on, responsible_name='业务经理',
                            created_by_name='业务经理')
    row = FollowUpActionItem(id=uuid4(), action_id=action.id, client_id=old.id,
                             followed_on=follow.followed_on, followed_by=follow.followed_by,
                             content=follow.content, follow_up_id=follow.id)
    plan = FollowUpActionPlan(action_id=action.id, assignments={str(row.id): 'leader'})
    person = db.query(ClientContactPerson).filter_by(contact_name='乙').one()
    detail = ClientContactPersonDetail(person_id=person.id, contact_method='乙的联系方式')
    contract = CustomerContract(client_id=old.id, path='文档/合同.pdf', module='translation')
    db.add_all([row, action, plan, detail, contract])
    db.commit()
    data = prepare(http, old)
    assert f'action:{row.id}' in data['assignments'] and f'followup:{follow.id}' not in data['assignments']
    assert 'finance:contract:translation' in data['assignments']
    data['token'] = post(http, 'preview', data)['token']
    post(http, 'apply', data)
    db.expire_all()
    new = db.query(Client).filter_by(client_code=data['new_code']).one()
    assert row.client_id == follow.client_id == contract.client_id == new.id
    assert row.revision == 2 and plan.assignments == {str(row.id): 'leader'}
    assert new.manager_contact == '内部保密' and old.manager_contact == '乙的联系方式'
    assert detail.person_id == person.id and person.client_id == old.id


def test_one_item_only_and_move_only_that_item(api):
    db, http, old, _ = api
    a = Client(id=uuid4(), client_code='CL-SINGLE', client_name='原档案公司',
               client_short_name='原档案', remarks='资料', client_status=None)
    db.add(a)
    db.commit()
    data = prepare(http, a)
    data['assignments'] = {key: 2 for key in data['assignments']}
    confirm = post(http, 'preview', data)
    assert confirm['counts']['original'] == 0
    post(http, 'apply', dict(data, token=confirm['token']))
    assert a.client_name == '原档案公司' and not a.remarks
    assert db.query(Client).filter_by(client_code=data['new_code']).one().remarks == '资料'
