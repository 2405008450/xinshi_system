from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException
from models import Client
from tests.test_chat_participant_access import environment
from client_followup_actions import (
    ActionWrite, ItemWrite, create_action, add_client, save_item, read_action, read_item_history, list_actions,
    FollowUpActionItem, FollowUpActionHistory, ActionUpdate, update_action, read_action_history,
)
from client_followups import read_followups, create_followup, FollowUpWrite
from tools.apply_client_followup_actions_migration import apply_migration


def test_action_add_edit_history_and_customer_sync(environment):
    db, users = environment
    apply_migration(db.connection()); apply_migration(db.connection())
    client = Client(id=uuid4(), client_code='ACTION-C', client_name='客户全称', client_short_name='客户简称')
    db.add(client); db.commit()
    payload = ActionWrite(id=uuid4(), action_date=date(2026,12,9), responsible_id=users[1].id)
    action = create_action(payload, db=db, user=users[0])
    assert create_action(payload, db=db, user=users[0])==action
    item = add_client(payload.id, client.id, db=db, user=users[0])
    assert add_client(payload.id, client.id, db=db, user=users[0])==item
    assert db.query(FollowUpActionItem).count()==1
    linked = read_followups(client.id,page=1,page_size=10,db=db,user=users[0])
    assert linked['total']==1
    assert linked['items'][0]['source']=='action' and linked['items'][0]['content']==''
    assert linked['items'][0]['action_id']==str(payload.id)
    assert linked['items'][0]['responsible_name']==(users[1].full_name or users[1].username)
    detail = read_action(payload.id, db=db, user=users[0])
    assert detail['responsible_id']==str(users[1].id)
    row = detail['items'][0]
    assert row['followed_on']=='2026-12-09' and row['followed_by']==(users[0].full_name or users[0].username)
    draft = ItemWrite(revision=1, customer_description='客户拟扩大合作',content='已发送方案',
                      followed_on=date(2026,12,8),followed_by='指定跟进人',planned_contact_id=users[2].id)
    item_id = db.query(FollowUpActionItem).one().id
    assert save_item(payload.id,item_id,draft,db=db,user=users[0])['revision']==2
    saved = read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]
    assert saved['content']=='已发送方案' and saved['followed_by']=='指定跟进人' and saved['followed_on']=='2026-12-08'
    assert saved['customer_description']=='客户拟扩大合作'
    assert saved['planned_contact_name']==(users[2].full_name or users[2].username)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['total']==1
    assert save_item(payload.id,item_id,draft,db=db,user=users[0])['revision']==2
    assert db.query(FollowUpActionHistory).filter_by(item_id=item_id).count()==2
    with pytest.raises(HTTPException) as error:
        save_item(payload.id,item_id,draft.model_copy(update={'content':'过期修改'}),db=db,user=users[1])
    assert error.value.status_code==409
    db.rollback()
    revised = draft.model_copy(update={'revision':2,'content':'已确认需求','followed_by':'修正跟进人'})
    save_item(payload.id,item_id,revised,db=db,user=users[1])
    events=read_item_history(payload.id,item_id,db=db)['items']
    assert events[0]['before']['content']=='已发送方案' and events[0]['after']['content']=='已确认需求'
    assert events[0]['actor_name']==(users[1].full_name or users[1].username)
    assert events[0]['created_at'].endswith('+08:00')
    assert events[0]['after']['planned_contact_id']==str(users[2].id)
    assert events[0]['after']['planned_contact_name']==(users[2].full_name or users[2].username)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]['content']=='已确认需求'
    page=list_actions(page=1,page_size=10,db=db,user=users[0])
    assert page['total']==1 and page['items'][0]['client_count']==1
    assert str(users[2].id) in {person['id'] for person in page['staff_options']}
    update_action(payload.id,ActionUpdate(revision=1,responsible_id=users[0].id),db=db,user=users[1])
    changes=read_action_history(payload.id,db=db)['items']
    assert changes[0]['before']['responsible_id']==str(users[1].id)
    assert changes[0]['after']['responsible_id']==str(users[0].id)
    assert read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]['responsible_name']==(users[0].full_name or users[0].username)
    create_followup(client.id,FollowUpWrite(id=uuid4(),content='档案单独登记',followed_on=date(2026,12,10)),db=db,user=users[0])
    combined=read_followups(client.id,page=1,page_size=1,db=db,user=users[0])
    assert combined['total']==2 and combined['items'][0]['source']=='manual'
    assert read_followups(client.id,page=2,page_size=1,db=db,user=users[0])['items'][0]['source']=='action'
    other=Client(id=uuid4(),client_code='ACTION-OTHER',client_name='其他客户')
    db.add(other);db.commit()
    assert read_followups(other.id,page=1,page_size=10,db=db,user=users[0])['total']==0
    save_item(payload.id,item_id,revised.model_copy(update={'revision':3,'content':''}),db=db,user=users[0])
    cleared=read_followups(client.id,page=2,page_size=1,db=db,user=users[0])['items'][0]
    assert cleared['content']=='' and cleared['source']=='action'
    with pytest.raises(HTTPException):
        read_item_history(uuid4(),item_id,db=db)
