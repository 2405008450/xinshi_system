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
import incoming_assignments as work


@pytest.mark.parametrize('scenario',['none','ocr','same','prefix','short','transfer','client','ranked'])
def test_incoming_routing(context,chat_env,monkeypatch,scenario):
    _,db,clients,_,boss=context
    _,users=chat_env
    _,one,two=users
    boss.username='williamzhao'
    boss.department,one.department,two.department='行政与财务部','客户部','销售部'
    for module in (t,work):
        monkeypatch.setattr(module,'broadcast_to_users',lambda *a,**kw:None)
    monkeypatch.setattr(work,'dispatch_personal_message',lambda *a,**kw:None)
    monkeypatch.setattr('project_chat_crud._dispatch_notifications',lambda *a,**kw:None)
    room=setup_discussion(db,users)
    db.get(ChatSessionCategory,room).name=t.ROOM
    admin=t.AppUser(id=uuid4(),username='dept-admin',password_hash='disabled',is_active=True,department='行政与财务部')
    db.add(admin)
    base='华东技术服务集团'
    for i,c in enumerate(clients):
        c.client_name=base+('甲' if not i or scenario=='same' else '乙')
        p=[one,two][i]
        db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=c.id,revision=1,action='adjust',
            actor_id=boss.id,actor_name='行政',reason='测试',new_managers=[dict(key=str(p.id),id=str(p.id),name=p.username)]))
    image=uuid4()
    payer={'none':'未知付款企业','ocr':'识别有误','short':'华东技术...','prefix':base+'...'}.get(scenario,clients[0].client_name)
    entry=dict(image=str(image),line=1,payer=payer,amount='358.00',fingerprint='token',at='2026-12-01T09:30:01+08:00')
    if scenario=='ocr':
        entry.update(payer_review=True)
        entry.pop('fingerprint')
    if scenario=='short':
        entry.update(suggestions=[clients[0].client_name])
    if scenario in ('transfer','ranked'):
        entry.update(progress_review=True)
    if scenario=='client':
        entry.update(reason=t.payments.UNKNOWN_NAME,payer='新增档案测试公司')
    receipt=t.Receipt(account='gz_gf',content=f'![截图]({t.screenshots.signed_reference(image)})',
                      created_by=boss.id,results={t.payments.KEY:[entry]})
    if scenario=='ranked':
        from incoming_comparisons import save_snapshot
        save_snapshot(receipt,entry,dict(exact=[],payments=[],projects=[],currency='CNY',
            near=[dict(client=str(clients[0].id),key='near1',gap='1.00')]))
    db.add(receipt)
    db.commit()
    work.commit_image(db,receipt,image,actor=boss,auto_threads=True)
    def bells():
        return {n.recipient_user_id for n in db.query(AppNotification).filter_by(notification_type='incoming_review')}
    if scenario in ('none','ocr','client'):
        assert bells()=={boss.id}
        assert len(work.inbox(db,boss)['items'])==1
        assert not db.query(DiscussionMessage).count()
        if scenario=='client':
            from sqlalchemy.orm import sessionmaker
            from models import Client
            factory=sessionmaker(bind=db.get_bind())
            work.install_client_notifications(factory)
            new_id=uuid4()
            with factory() as writer:
                writer.add(Client(id=new_id,client_code='NEW',client_name=entry['payer'],client_short_name='新增档案'))
                writer.commit()
                writer.add(ClientPrimaryManagerChange(owner_type='client',owner_id=new_id,revision=1,action='adjust',
                    actor_id=boss.id,actor_name='行政',reason='新增主负责人',new_managers=[
                        dict(key=str(one.id),id=str(one.id),name=one.username)]))
                writer.commit()
            db.rollback()
            t.payments.refresh(db)
            assert one.id in bells() and len(work.inbox(db,one)['items'])==1
            assert 'target' not in receipt.results[t.payments.KEY][0]
        return
    if scenario=='ranked':
        assert {m.user_id for m in db.query(DiscussionMention)}=={one.id}
        opts=t.options(receipt.id,image,1,'token',db,boss)
        assert not opts['suggested'] and opts['existing_message']
        assert {p['id'] for p in opts['all_staff']}=={str(two.id)}
        data=t.Start(room=room,uid=receipt.id,image=image,line=1,token='token',all_staff=True,invite=True)
        assert t.start(data,db,boss)['message']==opts['existing_message']
        assert db.query(DiscussionMessage).filter_by(reply_to_id=None).count()==1
        assert db.query(DiscussionMention).filter_by(user_id=one.id).count()==1
        assert db.query(DiscussionMention).filter_by(user_id=two.id).count()==1
        return
    if scenario!='transfer':
        assert bells()==({one.id,two.id} if scenario=='short' else {one.id,two.id,boss.id})
        assert {m.user_id for m in db.query(DiscussionMention)}=={one.id,two.id}
        assert db.get(t.DiscussionMember,(room,admin.id))
        assert str(admin.id) in t.threads(room,db,one)[0]['participants']
        thread,=t.threads(room,db,one)
        if scenario=='short':
            reference=t.screenshots.signed_reference(image)
            text=f'@部门【{admin.department}】 ![截图]({reference}) 请核实'
            t.reply(room,UUID(thread['client_id']),t.Reply(receipt=receipt.id,client_id=uuid4(),
                    text=text,inline_mentions=True,mention_departments=[admin.department],
                    reply_to=thread['id']),db,one)
            last=t.threads(room,db,admin)[0]['messages'][-1]
            assert last['text']==text and last['mentioned'] and last['reply_to']==thread['id']
            assert not t.threads(room,db,two)[0]['messages'][-1]['mentioned']
        assert db.query(DiscussionMessage).count()==1
        return
    opts=t.options(receipt.id,image,1,'token',db,one,assigned=True)
    assert {p['id'] for p in opts['people']}=={str(two.id)}
    data=t.Start(room=room,uid=receipt.id,image=image,line=1,token='token',assigned=True,all_staff=True,invite=True)
    opened=t.start(data,db,one)
    assert t.start(data,db,one)==opened
    assert {str(admin.id),str(boss.id)} <= set(t.threads(room,db,one)[0]['participants'])
    assert db.query(DiscussionMessage).filter_by(reply_to_id=None).count()==1
    assert {m.user_id for m in db.query(DiscussionMention)}=={two.id}
    move=work.Transfer(fingerprint='token',recipient=two.id,note='核实订单')
    work.transfer(receipt.id,image,1,move,db,one)
    assert {admin.id,two.id,boss.id}<=bells()
    assert not work.inbox(db,one)['items']
    assert work.inbox(db,two)['items'][0]['transfers'][0]['note']=='核实订单'
    assert work.inbox(db,admin)['items'][0]['readonly']
    work.commit_image(db,receipt,image,actor=boss,only_line=1,auto_threads=True)
    assert not work.inbox(db,one)['items']
    assert len(work.inbox(db,two)['items'])==1
    assert db.query(DiscussionMessage).filter_by(reply_to_id=None).count()==1
    with pytest.raises(HTTPException):
        work.transfer(receipt.id,image,1,move,db,one)


@pytest.mark.parametrize('proxy',[None,'williamzhao','lulu','ethan','masked','upload','retry'])
def test_group_thread_mentions_replies_and_permissions(context,chat_env,monkeypatch,proxy):
    _,db,clients,_,boss=context
    _,users=chat_env
    _,one,two=users
    monkeypatch.setattr('project_chat_crud._dispatch_notifications',lambda *a,**kw:None)
    monkeypatch.setattr(t,'broadcast_to_users',lambda *a,**kw:None)
    boss.department,one.department,two.department='行政与财务部','客户部','销售部'
    room=setup_discussion(db,users)
    db.get(ChatSessionCategory,room).name=t.ROOM
    db.add(ClientPrimaryManagerChange(owner_type='client',owner_id=clients[0].id,revision=1,
        action='adjust',actor_id=boss.id,actor_name='行政',reason='测试',
        new_managers=[dict(key=str(p.id),id=str(p.id),name=p.username) for p in (one,two)]))
    image=uuid4()
    entry=dict(image=str(image),line=1,source_line=4,payer=clients[0].client_name,amount='358.00',fingerprint='token',
               at='2026-12-01T09:30:01+08:00',progress_review=True)
    masked=proxy=='masked'
    if masked:
        proxy=None
        entry['payer']='*'+entry['payer'][1:]
    receipt=t.Receipt(account='gz_gf',content=f'![截图]({t.screenshots.signed_reference(image)})',created_by=boss.id,results={t.payments.KEY:[entry]})
    db.add(receipt)
    db.commit()
    options=t.options(receipt.id,image,1,'token',db,boss)
    if masked:
        assert not options['suggested'] and clients[0].client_name in options['candidate_names']
    else:
        assert set(options['suggested'])=={str(one.id),str(two.id)}
    data=t.Start(room=room,uid=receipt.id,image=image,line=1,token='token',owners=[one.id,two.id])
    with pytest.raises(HTTPException):
        t.threads(room,db,two)
    with pytest.raises(HTTPException):
        t.start(data,db,boss)
    if proxy in ('upload','retry'):
        import incoming_assignments as work
        monkeypatch.setattr(work,'broadcast_to_users',lambda *a,**kw:None)
        monkeypatch.setattr(work,'dispatch_personal_message',lambda *a,**kw:None)
        for line in (1 if proxy=='retry' else None,1):
            work.commit_image(db,receipt,image,actor=boss,only_line=line,auto_threads=True)
        assert db.query(DiscussionMessage).count()==1
        assert db.query(DiscussionMention).count()==2
        assert db.query(AppNotification).filter_by(notification_type='incoming_review').count()==2
        ref=receipt.results[t.payments.KEY][0]['delivery']['thread_ref']
        assert t.threads(room,db,one)[0]['client_id']==t.threads(room,db,two)[0]['client_id']==ref
        assert t.threads(room,db,one,receipt.id,UUID(ref))[0]['client_id']==ref
        assert not t.threads(room,db,one,uuid4(),UUID(ref))
        assert not t.threads(room,db,one,receipt.id,uuid4())
        before={n.id:(n.created_at,n.is_read) for n in db.query(AppNotification)}
        operator=one if proxy=='upload' else boss
        settled=dict(receipt.results[t.payments.KEY][0],target=dict(key='test',label='TP-01'),
                     reason='',reviewer=operator.full_name or operator.username,resolution='人工核对')
        receipt.results={**receipt.results,t.payments.KEY:[settled]}
        work.commit_confirmation(db,receipt,image,1,operator)
        assert before=={n.id:(n.created_at,n.is_read) for n in db.query(AppNotification)}
        assert all('人工已核对' in n.content for n in db.query(AppNotification).filter_by(notification_type='incoming_review'))
        for viewer in (one,two):
            thread,=t.threads(room,db,viewer)
            assert thread['status']=='人工已核对'
            reply=thread['messages'][-1]
            assert reply['mentioned']==(viewer!=operator)
            assert reply['notice_id'] is None and 'TP-01' in reply['text']
            assert t.thread_review(room,UUID(ref),receipt.id,db,viewer)['match_status']=='人工已核对'
        return
    data.invite=True
    opened=t.start(data,db,boss)
    assert t.start(data,db,boss)==opened
    assert db.query(DiscussionMention).count()==2
    assert db.query(DiscussionMessage).count()==1
    assert db.query(AppNotification).filter_by(notification_type='incoming_thread').count()==2
    row,=t.threads(room,db,one)
    if masked:
        assert row['candidate_names']==options['candidate_names']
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
    assert source['transaction_no']==review['transaction_no']==1
    assert '流水截图 · 第1笔' in row['messages'][0]['text']
    with pytest.raises(HTTPException):
        t.thread_source(room,uuid4(),receipt.id,db,one)
    assert t.locate(ref,db,one)==opened
    with pytest.raises(HTTPException):
        t.locate(ref,db,boss)
    reply=t.Reply(client_id=uuid4(),receipt=receipt.id,text='已核实',owners=[boss.id,two.id])
    t.reply(room,ref,reply,db,one)
    t.reply(room,ref,reply,db,one)
    assert db.query(AppNotification).filter_by(notification_type='incoming_thread').count()==2
    thread,=t.threads(room,db,boss)
    assert len(thread['messages'])==2 and thread['messages'][-1]['mentioned']
    assert '已核实' in thread['messages'][-1]['text']
    notice = db.query(AppNotification).filter_by(notification_type=t.REPLY_MENTION,recipient_user_id=boss.id).one()
    from notification_channels import filter_notification_channel
    assert not filter_notification_channel(db.query(AppNotification).filter_by(id=notice.id),
                                           AppNotification,'business').count()
    assert thread['messages'][-1]['unread_mention']
    assert thread['messages'][-1]['notice_id']==str(notice.id)
    assert 'notice_ids' not in thread['messages'][-1]
    assert t.threads(room,db,one)[0]['messages'][-1]['notice_id'] is None
    ack=t.ThreadAcknowledgement(receipt=receipt.id,enabled=True)
    with pytest.raises(HTTPException):
        t.acknowledge_reply(room,ref,reply.client_id,ack,db,one)
    for _ in range(2):
        t.acknowledge_reply(room,ref,reply.client_id,ack,db,boss)
    received=t.threads(room,db,one)[0]['messages'][-1]
    assert not received['is_acknowledged'] and len(received['acknowledgements'])==1
    assert received['acknowledgements'][0]['acknowledgedAt'].endswith('+08:00')
    assert db.get(AppNotification,notice.id).is_read
    assert t.threads(room,db,boss)[0]['messages'][-1]['is_acknowledged']
    ack.enabled=False
    t.acknowledge_reply(room,ref,reply.client_id,ack,db,boss)
    assert not t.threads(room,db,one)[0]['messages'][-1]['acknowledgements']
    with pytest.raises(HTTPException):
        t.reply(room,ref,t.Reply(client_id=uuid4(),receipt=receipt.id,text='引用',reply_to=str(uuid4())),db,one)
    second=t.Reply(client_id=uuid4(),receipt=receipt.id,text='@行政 补充说明',owners=[boss.id],
                   inline_mentions=True,reply_to=str(reply.client_id))
    t.reply(room,ref,second,db,one)
    messages=t.threads(room,db,boss)[0]['messages']
    assert messages[-1]['notice_id']!=messages[-2]['notice_id']
    assert messages[-1]['text']==second.text and messages[-1]['reply_to']==str(reply.client_id)
    assert [m['id'] for m in messages if m.get('notice_id')==str(notice.id)]==[str(reply.client_id)]
    def badge():
        return next(r for r in t.chat.catalog(db,boss) if r['project_id']==str(room))
    assert badge()['thread_mention_unread']==1
    third=t.Reply(client_id=uuid4(),receipt=receipt.id,text='再核实',owners=[boss.id])
    t.reply(room,ref,third,db,one)
    assert badge()['thread_mention_unread']==2
    ids=[UUID(m['notice_id']) for m in t.threads(room,db,boss)[0]['messages'] if m.get('unread_mention')]
    assert t.read_reply_mentions(room,ref,ids,db,two)['count']==0
    assert t.read_reply_mentions(room,ref,ids[:1],db,boss)['count']==1
    assert badge()['thread_mention_unread']==1
    assert t.read_reply_mentions(room,ref,ids,db,boss)['count']==1
    assert badge()['mention_unread']==0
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
    boss.department='行政与财务部'
    room=setup_discussion(db,users)
    db.get(ChatSessionCategory,room).name=t.ROOM
    people=[t.AppUser(id=uuid4(),username=f'team-{i}',password_hash='disabled',is_active=True,
                      department='客户部' if i%2 else '销售部') for i in range(22)]
    admin=t.AppUser(id=uuid4(),username='hr-test',password_hash='disabled',is_active=True,department='行政与财务部')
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

@pytest.mark.parametrize('legacy', [False, True])
def test_same_image_and_fingerprint_keep_replies_separate(context, chat_env, monkeypatch, legacy):
    _, db, clients, _, boss = context
    _, users = chat_env
    monkeypatch.setattr('project_chat_crud._dispatch_notifications', lambda *a, **kw: None)
    monkeypatch.setattr(t, 'broadcast_to_users', lambda *a, **kw: None)
    boss.department = '行政与财务部'
    room = setup_discussion(db, users)
    db.get(ChatSessionCategory, room).name = t.ROOM
    staff = t.AppUser(id=uuid4(), username='sales-test', password_hash='disabled', is_active=True, department='客户部')
    db.add(staff)
    image = uuid4()
    rows = [dict(image=str(image), line=line, payer=clients[0].client_name, amount='358.00',
                 fingerprint='same', at='2026-12-01T09:30:01+08:00', progress_review=True) for line in (1, 2)]
    receipt = t.Receipt(account='gz_gf', content=f'![截图]({t.screenshots.signed_reference(image)})',
                        created_by=boss.id, results={t.payments.KEY:rows})
    db.add(receipt)
    db.commit()
    def start_line(line):
        data = t.Start(room=room, uid=receipt.id, image=image, line=line, token='same',
                       all_staff=True, notify=False, invite=True)
        return t._create_thread(db, boss, room, receipt, dict(rows[line-1], account=receipt.account), data)['message']
    first = start_line(1)
    if legacy:
        item = next(iter(receipt.results[t.KEY].values()))
        receipt.results = {**receipt.results, t.KEY:{f'{receipt.id}/{image}/same':item}}
        db.commit()
    second = start_line(2)
    assert first != second
    assert start_line(1) == first and start_line(2) == second
    groups = {row['id']:row for row in t.threads(room, db, boss)}
    refs = {mid:UUID(groups[mid]['client_id']) for mid in (first, second)}
    for mid, text in [(first, '仅第一笔'), (second, '仅第二笔')]:
        payload = t.Reply(client_id=uuid4(), receipt=receipt.id, root_id=mid, text=text)
        t.reply(room, refs[mid], payload, db, boss)
        t.reply(room, refs[mid], payload, db, boss)
        with pytest.raises(HTTPException) as wrong:
            t.reply(room, refs[second if mid == first else first], payload, db, boss)
        assert wrong.value.status_code == 409
    for mid, line, text in [(first, 1, '仅第一笔'), (second, 2, '仅第二笔')]:
        thread, = t.threads(room, db, boss, receipt.id, refs[mid])
        assert thread['id'] == mid
        assert [m['text'] for m in thread['messages'][1:]] == [text]
        assert t.thread_source(room, refs[mid], receipt.id, db, boss)['transaction_no'] == line
