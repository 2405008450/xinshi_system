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
from client_cooperation_projects import client_project_groups, client_split_references
from client_followup_actions import FollowUpAction, FollowUpActionItem, FollowUpActionPlan
from client_followups import ClientFollowUp
from customer_contracts import CustomerContract
from customer_requirements import CustomerRequirement
from database import get_db
from models import AppUser, Client, ClientContact, Consultation, TranslationProject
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


def test_duplicate_names_return_exact_records_and_recheck_on_save(api):
    db, http, old, _ = api
    data = prepare(http, old)
    preview = post(http, 'preview', data)
    db.add_all([
        Client(id=uuid4(), client_code='D1', client_name='星 海 贸易', client_short_name='同名一'),
        Client(id=uuid4(), client_code='D2', client_name=data['client_name'], client_short_name='同名二'),
        Client(id=uuid4(), client_code='D3', client_name='星海贸易发展公司', client_short_name='近似'),
    ])
    db.commit()
    for operation, token in [('preview', data['token']), ('apply', preview['token'])]:
        detail = post(http, operation, dict(data, token=token), 422)['detail']
        assert detail['code'] == 'client_duplicate' and 'confirmation' not in detail
        matches = {item['client_code']: item for item in detail['items']}
        assert set(matches) == {'D1', 'D2'}
        assert matches['D1']['reasons'] == ['填写的简称与已有全称相同']
        assert matches['D2']['reasons'] == ['客户全称相同']
        assert all(set(row) == {'id', 'client_code', 'client_name', 'client_short_name', 'reasons'}
                   for row in matches.values())
    assert not db.query(ClientConsolidationHistory).count()
    assert not db.query(BusinessNumberLease).count()


def test_confirmed_both_and_exclusive_contacts(api):
    db, http, old, _ = api
    db.add(CustomerContract(client_id=old.id, module='translation', path='文件/合同.pdf'))
    db.commit()
    data = prepare(http, old)
    modes = {row['key']: row['share_mode']
             for row in post(http, 'prepare', {'client_id': str(old.id)})['items']}
    key = next(key for key in modes if key.startswith('contact:'))
    assert modes[key] == 'single' and modes['field:city'] == 'copy'
    assignments = data['assignments'] = dict.fromkeys(modes, 1)
    assignments[key] = 'both'
    assert '只能分配给一家客户' in post(http, 'preview', data, 422)['detail']
    assignments[key] = 2
    assignments['field:city'] = assignments['finance:contract:translation'] = 'both'
    confirm = post(http, 'preview', data)
    assert confirm['counts'] == dict(original=len(modes)-1, created=3)
    assert not db.query(ClientConsolidationHistory).count()
    data['token'] = confirm['token']
    post(http, 'apply', dict(data, assignments={**assignments, 'field:city': 2}), 409)
    post(http, 'apply', data)
    db.expire_all()
    new = db.query(Client).filter_by(client_code=data['new_code']).one()
    assert old.city == new.city == '广州'
    for client in (old, new):
        assert db.query(CustomerContract).filter_by(client_id=client.id).one().path == '文件/合同.pdf'
        assert db.query(ClientContactPerson).filter_by(client_id=client.id).count() == 1
        assert f'{old.client_code}（保留）、{new.client_code}（复制）' in str(history_page(db, client.id, 1, 10))


def test_both_links_group_instead_of_copying_or_transferring_orders(api):
    db, http, old, allowed = api
    consult = Consultation(id=uuid4(), client_id=old.id, consultation_code='EQ-DEMO-001',
                           project_name='同组咨询', client_source='官网')
    project = db.query(TranslationProject).one()
    project.consultation_id = consult.id
    db.add(consult)
    db.commit()
    data = prepare(http, old)
    assignments = data['assignments'] = dict.fromkeys(data['assignments'], 1)
    project_keys = [key for key in assignments if key.startswith('project:')]
    assert len(project_keys) == 1
    assignments[project_keys[0]] = 'both'
    confirm = post(http, 'preview', data)
    assert confirm['counts'] == dict(original=len(assignments), created=1)
    assert '不重复统计' in str(confirm['warnings'])
    post(http, 'apply', dict(data, token=confirm['token']))
    db.expire_all()
    new = db.query(Client).filter_by(client_code=data['new_code']).one()
    assert db.query(TranslationProject).one().client_id == db.query(Consultation).one().client_id == old.id
    assert not client_project_groups(db, new.id)['groups']
    assert len(client_project_groups(db, old.id)['groups'][0]['items']) == 1
    actor_id = db.query(ClientConsolidationHistory).one().actor_id
    for client in (old, new):
        items = client_split_references(db, client.id, actor_id)['items']
        assert {item['code'] for item in items} == {'TP-DEMO-001', 'EQ-DEMO-001'}
        assert all(item['owner_id'] == str(old.id) for item in items)
        history = str(history_page(db, client.id, 1, 10))
        assert '仅查看' in history and 'split_reference' not in history
    allowed.remove('consultations:read')
    assert [row['code'] for row in client_split_references(db, new.id, actor_id)['items']] == ['TP-DEMO-001']


def test_move_paid_project_and_previously_unassigned_consultation_after_fresh_confirmation(api, monkeypatch):
    import client_split_receipts
    from tests.test_client_split_receipts import entry, receipt
    from translation_payment_confirmation import TranslationPaymentConfirmation

    db, http, old, allowed = api
    allowed.add('consultations:write')
    monkeypatch.setattr(client_split_receipts, 'can_manage_hr', lambda *_: True)
    project = db.query(TranslationProject).one()
    linked = Consultation(id=uuid4(), consultation_code='EQ-LINK', project_name='关联咨询')
    independent = Consultation(id=uuid4(), client_id=old.id, consultation_code='EQ-INDEPENDENT')
    unrelated = Consultation(id=uuid4(), consultation_code='EQ-UNRELATED')
    project.consultation_id = linked.id
    paid = TranslationPaymentConfirmation(project_id=project.id, is_paid=True, proofs='测试凭证原文')
    db.add_all([linked, independent, unrelated, paid])
    row = entry(old, project.id, bind=True, registered=True)
    row['target']['orderNo'] = project.order_no
    payment = receipt(db, db.get(AppUser, db.info['number_actor']), row)
    current = post(http, 'prepare', {'client_id': str(old.id)})
    group = next(i for i in current['items'] if 'TP-DEMO' in i['label'])
    assert not group['original_only'] and 'EQ-LINK' in group['value'] and '原未登记客户' in group['value']
    assert any(i['section'] == '新咨询' and 'EQ-INDEPENDENT' in i['label'] for i in current['items'])
    assert 'EQ-UNRELATED' not in str(current)
    data = prepare(http, old)
    data['assignments'] = {k: 2 if k == group['key'] else 1 for k in data['assignments']}
    preview = post(http, 'preview', data)
    assert '付款确认' in str(preview['receipts']) and '进账匹配' in str(preview['receipts'])
    assert '测试凭证原文' not in str(preview) and preview['binding_count'] == 1
    confirmed = dict(data, token=preview['token'])
    post(http, 'apply', confirmed, 422)
    confirmed.update(confirm_receipts=True)
    post(http, 'apply', confirmed, 422)
    confirmed.update(confirm_bindings=True)
    payment.revision += 1
    db.commit()
    post(http, 'apply', confirmed, 409)
    assert not db.query(ClientConsolidationHistory).count() and db.query(Client).count() == 1
    assert linked.client_id is None and project.client_id == old.id
    confirmed['token'] = post(http, 'preview', data)['token']
    result = post(http, 'apply', confirmed)
    db.expire_all()
    assert str(linked.client_id) == str(project.client_id) == result['new_client_id']
    assert unrelated.client_id is None and independent.client_id == old.id
    assert paid.project_id == project.id and paid.proofs == '测试凭证原文'
    line = payment.results['_incoming'][0]
    assert line['target']['client'] == line['delivery']['client'] == line['payer_binding']['root'] == result['new_client_id']
    assert line['history'][-1]['target']['client'] == str(old.id)
    changes = db.query(ClientConsolidationHistory).one().changes
    assert {c['section'] for c in changes} >= {'项目收款', '进账核对', '新咨询', '关联项目'}
    assert any(c['before'] == '未登记客户' and c['after'] == result['new_code'] for c in changes)


def test_independent_consultation_can_be_moved_alone_without_project_access(api):
    db, http, old, allowed = api
    allowed.difference_update({'projects:read', 'projects:write'})
    consult = Consultation(id=uuid4(), client_id=old.id, consultation_code='EQ-STANDALONE',
                           contact_name='测试联系人', client_source='客户推荐')
    db.add(consult)
    db.commit()
    data = prepare(http, old)
    key = f'project:consultation:{consult.id}'
    assert key in data['assignments']
    data['assignments'] = {k: 2 if k == key else 1 for k in data['assignments']}
    post(http, 'preview', data, 403)
    allowed.add('consultations:write')
    preview = post(http, 'preview', data)
    assert preview['counts']['created'] == 1 and not preview['receipts']
    result = post(http, 'apply', dict(data, token=preview['token']))
    db.expire_all()
    assert str(consult.client_id) == result['new_client_id']
    assert consult.contact_name == '测试联系人' and consult.client_source == '客户推荐'
    assert db.query(TranslationProject).one().client_id == old.id


def test_share_unassigned_consultation_only_while_project_owner_is_unique(api):
    db, http, old, _ = api
    project = db.query(TranslationProject).one()
    consult = Consultation(id=uuid4(), consultation_code='EQ-LINKED')
    project.consultation_id = consult.id
    db.add(consult)
    db.commit()
    data = prepare(http, old)
    data['assignments'] = {k: 'both' if k.startswith('project:translation:') else 1 for k in data['assignments']}
    post(http, 'apply', dict(data, token=post(http, 'preview', data)['token']))
    db.expire_all()
    new = db.query(Client).filter_by(client_code=data['new_code']).one()
    actor_id = db.query(ClientConsolidationHistory).one().actor_id
    assert consult.client_id is None
    assert {i['code'] for i in client_split_references(db, new.id, actor_id)['items']} == {'EQ-LINKED', 'TP-DEMO-001'}
    db.execute(insert(TranslationProject.__table__).values(
        id=uuid4(), order_no='TP-CROSS', project_name='其他项目', client_id=new.id, consultation_id=consult.id))
    db.commit()
    assert 'EQ-LINKED' not in str(client_split_references(db, new.id, actor_id))
    rows = post(http, 'prepare', {'client_id': str(old.id)})['items']
    assert 'EQ-LINKED' not in str(rows)
    assert next(row for row in rows if 'TP-DEMO' in row['label'])['original_only']
