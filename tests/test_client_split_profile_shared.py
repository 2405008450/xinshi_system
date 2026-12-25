"""客户拆分双选资料的隔离回归。"""
from datetime import date
from uuid import uuid4

import pytest
from fastapi import HTTPException

import client_split_profile as profile
from annotation_progress_time import business_datetime, business_now
from client_account_manager import ClientAccountManager
from client_acquisition_source import ClientAcquisitionSource
from client_contact_people import ClientContactPerson
from client_followup_actions import (
    FollowUpAction, FollowUpActionItem, FollowUpActionPlan, FollowUpItemTime,
    ItemWrite, read_item_history, save_item,
)
from client_followups import ClientFollowUp, read_followups
from customer_requirements import CustomerRequirement
from models import Client, ClientContact
from tests.test_chat_participant_access import environment
from translation_customer_type import ClientCustomerType


@pytest.fixture
def clients(environment):
    db, users = environment
    db.autoflush = False
    old, new = [Client(id=uuid4(), client_code=f'CL-{i}', client_short_name=name,
                       client_name=name + '有限公司') for i, name in enumerate(('原档', '新档'))]
    db.add_all([old, new])
    db.commit()
    return db, users, old, new


def test_mixed_copies_preserve_originals_and_do_not_expose_contact_methods(clients):
    db, (user, manager, _), old, new = clients
    old.client_status, old.field_level1, old.city = 'active', '教育', '广州'
    old.manager_contact = '保密联系方式'
    old.full_address, old.cooperation_info = '广州海滨路', '按周交付'
    old.remarks = '只给新客户'
    db.add_all([
        ClientCustomerType(client_id=old.id, customer_type='企业客户'),
        ClientAcquisitionSource(client_id=old.id, manual_source='推荐', updated_by=user.id),
        ClientAccountManager(client_id=old.id, manager_id=manager.id, source='legacy_name',
                             source_name=manager.full_name, reason='已核实'),
        CustomerRequirement(client_id=old.id, module='translation', field='remarks', content='中英对照'),
        ClientContact(id=uuid4(), client_id=old.id, contact_name='甲', client_name=old.client_name,
                      client_code=old.client_code, client_short_name=old.client_short_name,
                      idempotency_key='首次登记', description='已拜访', manager_contact='外勤保密'),
        ClientFollowUp(client_id=old.id, content='独立跟进', followed_by='甲', followed_on=date(2026, 12, 1),
                       created_by=user.id, created_by_name=user.full_name),
    ])
    db.commit()
    rows = list(profile.items(db, old, user, lock=True))
    assert all('保密' not in row['value'] for row in rows)
    keys = {row['key'] for row in rows}
    profile.transfer(db, old, new, keys, user, business_now(), shared_keys=keys - {'field:remarks'})
    db.commit()
    db.expire_all()
    for field in ('client_status', 'field_level1', 'city', 'manager_contact', 'full_address', 'cooperation_info'):
        assert getattr(new, field) == getattr(old, field) and getattr(old, field)
    assert not old.remarks and new.remarks == '只给新客户'
    for model, field in ((ClientCustomerType, 'customer_type'), (ClientAccountManager, 'manager_id'),
                         (CustomerRequirement, 'content'), (ClientFollowUp, 'content'), (ClientContact, 'contact_name')):
        original = db.query(model).filter_by(client_id=old.id).one()
        copy = db.query(model).filter_by(client_id=new.id).one()
        assert original.id != copy.id and getattr(original, field) == getattr(copy, field)
    for client in (old, new):
        assert db.get(ClientAcquisitionSource, client.id).manual_source == '推荐'
        visit = db.query(ClientContact).filter_by(client_id=client.id).one()
        assert (visit.client_code, visit.client_name, visit.client_short_name) == (
            client.client_code, client.client_name, client.client_short_name)
        assert visit.idempotency_key == ('首次登记' if client == old else None)
        assert all('保密' not in row['value'] for row in profile.items(db, client, user))
    new.full_address = '另一地址'
    db.commit()
    assert old.full_address == '广州海滨路'


def test_contacts_remain_exclusive(clients):
    db, (user, *_), old, new = clients
    person = ClientContactPerson(client_id=old.id, contact_name='甲', normalized_name='甲')
    db.add(person)
    db.commit()
    key = f'contact:{person.id}'
    with pytest.raises(HTTPException, match='只能分配给一家客户'):
        profile.transfer(db, old, new, {key}, user, business_now(), shared_keys={key})
    profile.transfer(db, old, new, {key}, user, business_now())
    db.flush()
    assert db.query(ClientContactPerson).one().client_id == new.id


@pytest.mark.parametrize('filled', [True, False])
def test_copied_action_has_own_followup_and_assignment(clients, filled):
    db, (user, author, _), old, new = clients
    stamp = business_now()
    action = FollowUpAction(id=uuid4(), action_date=stamp.date(), responsible_name='甲', created_by_name='甲')
    linked = ClientFollowUp(id=uuid4(), client_id=old.id, content='已有跟进', followed_by=author.full_name,
                            followed_on=stamp.date(), created_by=author.id, created_by_name=author.full_name)
    item = FollowUpActionItem(id=uuid4(), action_id=action.id, client_id=old.id, followed_on=stamp.date(),
                              followed_by=author.full_name, content=linked.content if filled else '', revision=3,
                              follow_up_id=linked.id if filled else None, customer_description='已有客户说明')
    db.add_all([action, item])
    if filled:
        item.time_record = FollowUpItemTime(followed_at=stamp)
        db.add_all([linked, FollowUpActionPlan(action_id=action.id, assignments={str(item.id): '甲'}, revision=2)])
    db.commit()
    key = f'action:{item.id}'
    assert [i['key'] for i in profile.items(db, old, user, lock=True) if i['section'] == '客户跟进'] == [key]
    profile.transfer(db, old, new, {key}, user, stamp, shared_keys={key})
    db.commit()
    db.expire_all()
    copy = db.query(FollowUpActionItem).filter_by(client_id=new.id).one()
    assert copy.action_id == action.id and copy.id != item.id
    assert copy.revision == 1 and item.revision == 3 and copy.customer_description == '已有客户说明'
    if filled:
        assert copy.follow_up_id != linked.id and db.get(ClientFollowUp, copy.follow_up_id).client_id == new.id
        assert business_datetime(copy.time_record.followed_at) == stamp
        plan = db.get(FollowUpActionPlan, action.id)
        assert plan.assignments == {str(item.id): '甲', str(copy.id): '甲'} and plan.revision == 3
    else:
        assert not copy.follow_up_id and not copy.time_record
        assert db.get(FollowUpActionPlan, action.id) is None
    history = read_item_history(action.id, copy.id, db=db)['items']
    assert len(history) == 1 and history[0]['actor_name'] == user.full_name
    save_item(action.id, copy.id, ItemWrite(revision=1, followed_on=stamp.date(), followed_by=user.full_name,
              content='新客户单独更新'), db=db, user=user)
    for client, expected in ((old, '已有跟进' if filled else ''), (new, '新客户单独更新')):
        result = read_followups(client.id, page=1, page_size=10, db=db, user=user)
        assert result['total'] == 1 and result['items'][0]['content'] == expected
    if filled:
        assert linked.content == '已有跟进' and linked.client_id == old.id
