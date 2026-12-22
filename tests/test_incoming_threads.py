from uuid import UUID, uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_chat_mentions_all import chat_env, setup_discussion
from client_primary_managers import ClientPrimaryManagerChange
from chat_session_category_models import ChatSessionCategory
from discussion_chat_models import DiscussionMessage, DiscussionMention
from models import AppNotification
import incoming_threads as t


@pytest.mark.parametrize('proxy',[None,'williamzhao','lulu','ethan'])
def test_group_thread_mentions_replies_and_permissions(context,chat_env,monkeypatch,proxy):
    _,db,clients,_,boss=context
    _,users=chat_env
    _,one,two=users
    monkeypatch.setattr('project_chat_crud._dispatch_notifications',lambda *a,**kw:None)
    monkeypatch.setattr(t,'broadcast_to_users',lambda *a,**kw:None)
    boss.department,one.department,two.department='行政部','客户部','销售部'
    room=setup_discussion(db,users)
    db.get(ChatSessionCategory,room).name=t.ROOM
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=clients[0].id,revision=1,
        action='adjust',actor_id=boss.id,actor_name='行政',reason='测试',
        new_managers=[dict(key=str(p.id),id=str(p.id),name=p.username) for p in (one,two)]))
    image=uuid4()
    entry=dict(image=str(image),line=1,source_line=4,payer=clients[0].client_name,amount='358.00',fingerprint='token',
               at='2026-12-01T09:30:01+08:00',progress_review=True)
    receipt=t.Receipt(account='gz_gf',content=f'![截图]({t.screenshots.signed_reference(image)})',created_by=boss.id,results={t.payments.KEY:[entry]})
    db.add(receipt)
    db.commit()
    options=t.options(receipt.id,image,1,'token',db,boss)
    assert set(options['suggested'])=={str(one.id),str(two.id)}
    data=t.Start(room=room,uid=receipt.id,image=image,line=1,token='token',owners=[one.id,two.id])
    with pytest.raises(HTTPException):
        t.threads(room,db,two)
    with pytest.raises(HTTPException):
        t.start(data,db,boss)
    data.invite=True
    opened=t.start(data,db,boss)
    assert t.start(data,db,boss)==opened
    assert db.query(DiscussionMention).count()==2
    assert db.query(DiscussionMessage).count()==1
    assert db.query(AppNotification).filter_by(notification_type='incoming_thread').count()==2
    row,=t.threads(room,db,one)
    assert row['payer']==entry['payer'] and row['amount']=='358.00' and row['messages'][0]['mentioned']
    ref=UUID(row['client_id'])
    review=t.thread_review(room,ref,receipt.id,db,one)
    assert review['amount']=='358.00' and review['source_line']==4
    assert review['manager_id']==str(one.id) and review['image']==str(image)
    assert 'delivery' not in review and 'fingerprint' not in review
    with pytest.raises(HTTPException):
        t.thread_review(room,uuid4(),receipt.id,db,one)
    source=t.thread_source(room,ref,receipt.id,db,one)
    assert source['source_line']==4 and source['screenshot']==receipt.content
    assert '原表第 4 行' in row['messages'][0]['text']
    with pytest.raises(HTTPException):
        t.thread_source(room,uuid4(),receipt.id,db,one)
    assert t.locate(ref,db,one)==opened
    with pytest.raises(HTTPException):
        t.locate(ref,db,boss)
    reply=t.Reply(client_id=uuid4(),receipt=receipt.id,text='已核实',owners=[boss.id,two.id])
    t.reply(room,ref,reply,db,one)
    t.reply(room,ref,reply,db,one)
    assert db.query(AppNotification).filter_by(notification_type='incoming_thread').count()==4
    thread,=t.threads(room,db,boss)
    assert len(thread['messages'])==2 and thread['messages'][-1]['mentioned']
    assert '已核实' in thread['messages'][-1]['text']
    notice = db.query(AppNotification).filter_by(notification_type='incoming_thread',recipient_user_id=boss.id).one()
    assert thread['messages'][-1]['notice_id']==str(notice.id)
    assert 'notice_ids' not in thread['messages'][-1]
    assert t.threads(room,db,one)[0]['messages'][-1]['notice_id'] is None
    second=t.Reply(client_id=uuid4(),receipt=receipt.id,text='补充说明',owners=[boss.id])
    t.reply(room,ref,second,db,one)
    messages=t.threads(room,db,boss)[0]['messages']
    assert messages[-1]['notice_id']!=messages[-2]['notice_id']
    assert [m['id'] for m in messages if m.get('notice_id')==str(notice.id)]==[str(reply.client_id)]
    assert db.query(DiscussionMessage).count()==1
    assert t.locate(ref,db,boss)==opened
    assert not receipt.results[t.payments.KEY][0].get('target')
    import incoming_assignments as work
    monkeypatch.setattr(work,'broadcast_to_users',lambda *a,**kw:None)
    for person in [one,two]:
        assert work.inbox(db,person)['items'][0]['thread_ref']==str(ref)
    note=work.Note(text='订单归属已核实，由我负责',fingerprint='token')
    with pytest.raises(HTTPException):
        work.finish(receipt.id,image,1,note,one.id,db,boss)
    actor=one
    if proxy:
        boss.username=proxy
        db.commit()
        actor=boss
        assert work.inbox(db,boss)['supervisor']
        with pytest.raises(HTTPException):
            work.finish(receipt.id,image,1,note,uuid4(),db,boss)
        work.reply(receipt.id,image,1,note,one.id,db,boss)
        pending=work.inbox(db,one)['items'][0]
        assert pending['replies'][-1]['actor_id']==str(boss.id)
        assert not pending['acknowledged'] and pending['own_assignment']
    final=work.finish(receipt.id,image,1,note,one.id,db,actor)
    assert final['actor_id']==str(actor.id) and final['owner_id']==str(one.id)
    with pytest.raises(HTTPException):
        work.finish(receipt.id,image,1,note,two.id,db,two)
    assert t.threads(room,db,two)[0]['final']['actor']==actor.full_name
    assert work.inbox(db,one)['items'][0]['final']['actor']==actor.full_name
    assert not work.inbox(db,two)['items']
    assert work.inbox(db,two)['matched'][0]['final']['text']==note.text
    assert not receipt.results[t.payments.KEY][0].get('target')


def test_department_thread_includes_admin_without_mention(context,chat_env,monkeypatch):
    _,db,clients,_,boss=context
    _,users=chat_env
    monkeypatch.setattr('project_chat_crud._dispatch_notifications',lambda *a,**kw:None)
    monkeypatch.setattr(t,'broadcast_to_users',lambda *a,**kw:None)
    boss.department='行政部'
    room=setup_discussion(db,users)
    db.get(ChatSessionCategory,room).name=t.ROOM
    people=[t.AppUser(id=uuid4(),username=f'team-{i}',password_hash='disabled',is_active=True,
                      department='客户部' if i%2 else '销售部') for i in range(22)]
    admin=t.AppUser(id=uuid4(),username='hr-test',password_hash='disabled',is_active=True,department='行政部')
    db.add_all([*people,admin])
    image=uuid4()
    entry=dict(image=str(image),line=3,payer=clients[0].client_name,amount='358.00',fingerprint='token',
               at='2026-12-01T09:30:01+08:00',progress_review=True)
    receipt=t.Receipt(account='gz_gf',content=f'![截图]({t.screenshots.signed_reference(image)})',
                      created_by=boss.id,results={t.payments.KEY:[entry]})
    db.add(receipt)
    db.commit()
    opts=t.options(receipt.id,image,3,'token',db,boss)
    assert {p['id'] for p in opts['all_staff']}=={str(p.id) for p in people}
    assert any(p['id']==str(admin.id) for p in opts['administration'])
    data=t.Start(room=room,uid=receipt.id,image=image,line=3,token='token',all_staff=True,notify=False)
    with pytest.raises(HTTPException):
        t.start(data,db,boss)
    data.invite=True
    opened=t.start(data,db,boss)
    assert opened==t.start(data,db,boss)
    assert db.query(t.DiscussionMember).filter_by(user_id=admin.id,room_id=room).count()==1
    assert {m.user_id for m in db.query(DiscussionMention)}=={p.id for p in people}
    assert not db.query(AppNotification).filter_by(notification_type='incoming_thread').count()
    item=next(iter(receipt.results[t.KEY].values()))
    assert item['source_line']==3
    with pytest.raises(HTTPException):
        t.thread_source(room,UUID(item['client_id']),receipt.id,db,users[2])
