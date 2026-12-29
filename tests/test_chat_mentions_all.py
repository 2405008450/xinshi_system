"""@所有人、讨论提及和分页隔离回归；仅连接内存 SQLite。"""
from datetime import datetime,timedelta
from uuid import uuid4,UUID
import pytest
from sqlalchemy import event,func
from fastapi import HTTPException
from test_chat_participant_access import environment

@pytest.fixture
def chat_env(environment,monkeypatch):
    db,users=environment
    import project_chat_crud,annotation_chat_service,direct_chat_service
    from models import ChatProjectMessage,ChatProjectMention,AppNotification
    from discussion_chat_models import DiscussionMessage
    from chat_time import now
    callbacks=[]
    def defaults(mapper,connection,row):
        if hasattr(row,'id') and row.id is None:
            row.id=(connection.execute(__import__('sqlalchemy').select(func.max(DiscussionMessage.id))).scalar() or 0)+1 if isinstance(row,DiscussionMessage) else uuid4()
        if isinstance(row,ChatProjectMessage) and not row.sequence_no:row.sequence_no=(connection.execute(__import__('sqlalchemy').select(func.max(ChatProjectMessage.sequence_no))).scalar() or 0)+1
        if hasattr(row,'created_at') and row.created_at is None:row.created_at=now().replace(tzinfo=None)
    for model in [ChatProjectMessage,ChatProjectMention,AppNotification,DiscussionMessage]:
        event.listen(model,'before_insert',defaults);callbacks.append(model)
    monkeypatch.setattr(project_chat_crud,'_push_notifications',lambda *args:None)
    monkeypatch.setattr(direct_chat_service,'publish',lambda *args, **kwargs:None)
    import discussion_mentions
    monkeypatch.setattr(discussion_mentions,'eligible_users',lambda session,room,ids=None:session.query(type(users[0])).filter(type(users[0]).is_active.is_(True),type(users[0]).id.in_(ids) if ids is not None else True).all())
    try:yield db,users
    finally:
        for model in callbacks:event.remove(model,'before_insert',defaults)


def setup_discussion(db,users):
    from discussion_chat_models import DiscussionMember
    from discussion_chat_service import RESOURCE_ROOT
    from chat_session_category_models import ChatSessionCategory,ChatSessionCategoryFolder
    room=ChatSessionCategory(id=uuid4(),name='提及隔离测试',active=True,revision=1,updated_by=users[0].id);db.add(room);db.flush()
    db.add(ChatSessionCategoryFolder(category_id=room.id,parent_key=RESOURCE_ROOT))
    db.add_all([DiscussionMember(room_id=room.id,user_id=user.id,last_read_id=0,pinned=False,starred=False) for user in users[:2]]);db.commit();return room.id


def test_department_group_excludes_other_departments_and_inactive_members(chat_env):
    from models import AppUser
    from discussion_chat_models import DiscussionMember
    from chat_mention_recipients import resolve_mentions
    db, users = chat_env
    sender, other, outsider = users
    sender.department = outsider.department = '客户部'
    other.department = 'IT部'
    room = setup_discussion(db, users)
    people = [AppUser(id=uuid4(), username=f'dept-{index}', password_hash='disabled',
                      department='客户部', is_active=index != 21, is_deleted=index == 22)
              for index in range(23)]
    db.add_all(people)
    db.add_all([DiscussionMember(room_id=room, user_id=person.id, last_read_id=0, pinned=False, starred=False)
                for person in people])
    db.commit()
    expected = {person.id for person in people[:21]}
    selected = resolve_mentions(db, 'discussion', room, sender, mention_departments=['客户部'])
    assert set(selected) == expected
    mixed = resolve_mentions(db, 'discussion', room, sender, explicit=[people[0].id], mention_departments=['IT部','客户部'])
    assert len(mixed) == 22 and set(mixed) == expected | {other.id}


def test_discussion_department_delivery_and_recall_metadata(chat_env, monkeypatch):
    import discussion_chat_service as service
    from discussion_chat_models import DiscussionMember
    from routers.discussion_chat import MessageCreate
    from department_models import Department, DepartmentMember
    from discussion_mentions import group
    from models import AppNotification
    db, users = chat_env
    sender, receiver, outsider = users
    monkeypatch.setattr('notification_ws.broadcast_to_users', lambda *args: None)
    sender.department = receiver.department = outsider.department = '客户部'
    extra = Department(id=uuid4(), name='兼任部门')
    db.add(extra)
    db.add(DepartmentMember(user_id=receiver.id, department_id=extra.id))
    room = setup_discussion(db, users)
    options = group(db, sender, room)
    assert set(next(p for p in options['members'] if p['id'] == str(receiver.id))['mention_departments']) == {'客户部', '兼任部门'}
    assert all(not p['mention_departments'] for p in options['invitable_users'])
    payload = MessageCreate(content='@部门【客户部】 @部门【兼任部门】', mention_departments=['客户部','兼任部门'], client_message_id=uuid4())
    sent = service.send(db, sender, room, payload)
    assert [str(m['mentioned_user_id']) for m in sent['mentions']] == [str(receiver.id)]
    assert not sent['metadata']['mention_all']
    page = service.messages(db, receiver, room)
    assert set(page['items'][0]['metadata']['mention_departments']) == {'客户部','兼任部门'}
    assert page['items'][0]['content_json'] is None
    assert db.get(DiscussionMember, (room, outsider.id)) is None
    assert db.query(AppNotification).filter_by(notification_type='discussion_chat_mention').one().recipient_user_id == receiver.id


@pytest.mark.parametrize('kind', ['direct','annotation','translation'])
def test_department_send_never_invites_nonmember(chat_env, kind):
    from models import TranslationProject, ChatProjectEnabled, ChatDirectConversation, ChatDirectMember
    from annotation_models import AnnotationProject
    from chat_access_service import MEMBERS
    from schemas import AnnotationProjectChatMessageCreate
    import direct_chat_service, annotation_chat_service, project_chat_crud
    db, (sender, receiver, outsider) = chat_env
    sender.department = receiver.department = outsider.department = '客户部'
    if kind == 'direct':
        row = ChatDirectConversation(id=uuid4(), user_low_id=min(sender.id, receiver.id), user_high_id=max(sender.id, receiver.id))
        model, column = ChatDirectMember, ChatDirectMember.conversation_id
    else:
        project = AnnotationProject if kind == 'annotation' else TranslationProject
        row = project(id=uuid4(), order_no='TEST-DEPT', project_name='部门提及')
        model, column = MEMBERS[kind]
    db.add(row)
    db.flush()
    if kind == 'translation':
        db.add(ChatProjectEnabled(id=uuid4(), project_id=row.id, enabled=True))
    db.add_all([model(**{column.key:row.id,'user_id':person.id,'last_read_sequence':0}) for person in (sender,receiver)])
    db.commit()
    def send():
        data = dict(content='@部门【客户部】', mention_departments=['客户部'], client_message_id=uuid4())
        if kind == 'translation':
            return project_chat_crud.create_project_chat_message(db,row.id,sender,**data)
        service = direct_chat_service if kind == 'direct' else annotation_chat_service
        return service.send_message(db,row.id,sender,AnnotationProjectChatMessageCreate(**data))
    assert [m.mentioned_user_id for m in send().mentions] == [receiver.id]
    assert db.get(model, (row.id, outsider.id)) is None
    if kind != 'direct':
        db.delete(db.get(model,(row.id,receiver.id)))
        db.commit()
        assert not send().mentions
        assert db.get(model,(row.id,receiver.id)) is None


def test_discussion_view_clears_red_but_keeps_last_message_mention_label(chat_env,monkeypatch):
    db,users=chat_env
    import discussion_chat_service as service
    import chat_message_interactions as interactions
    from routers.discussion_chat import MessageCreate
    monkeypatch.setattr('notification_ws.broadcast_to_users',lambda *args:None)
    room=setup_discussion(db,users)
    message=service.send(db,users[0],room,MessageCreate(content='@所有人 请查看',mention_all=True,client_message_id=uuid4()))
    assert service.messages(db, users[1], room, open_unread=True)['first_unread_id'] == str(message['id'])
    interactions.mark_views(db,'discussion',room,users[1],[str(message['id'])])
    assert 'first_unread_id' not in service.messages(db, users[1], room, open_unread=True)
    row=next(row for row in service.catalog(db,users[1]) if row['project_id']==str(room))
    assert row['mention_unread']==0
    assert row['last_message']['mentions_me'] is True
    assert row['last_message']['mention_all'] is True


@pytest.mark.parametrize('selected_count', [0, 1, 2])
def test_discussion_two_personal_mentions_notify_and_filter(chat_env, selected_count):
    import discussion_chat_service as service
    from discussion_chat_models import DiscussionMember
    from routers.discussion_chat import MessageCreate
    from chat_mention_history import list_mentions
    from models import AppNotification
    db, users = chat_env
    sender, first, second = users
    room = setup_discussion(db, users)
    db.add(DiscussionMember(room_id=room, user_id=second.id, last_read_id=0, pinned=False, starred=False))
    db.commit()
    content = f'@{first.full_name} @{second.full_name}'
    sent = service.send(db, sender, room, MessageCreate(
        content=content, mentioned_user_ids=[first.id, second.id][:selected_count], client_message_id=uuid4()))
    notices = db.query(AppNotification).filter_by(notification_type='discussion_chat_mention').all()
    assert {row.recipient_user_id for row in notices} == {first.id, second.id}
    for recipient in (first, second):
        inbox = list_mentions(db, recipient, project_type='discussion', mention_kind='personal')
        assert [item['message_id'] for item in inbox['items']] == [sent['id']]
        assert list_mentions(db, recipient, mention_kind='all')['total'] == 0


def test_inline_mentions_boundaries_and_opt_out(chat_env):
    import discussion_chat_service as service
    from routers.discussion_chat import MessageCreate
    from discussion_chat_models import DiscussionMember
    from chat_inline_mentions import inline_names
    db, (sender, member, outsider) = chat_env
    room = setup_discussion(db, [sender, member, outsider])
    assert inline_names('me@member.cn @张三@李四，＠王五！\n> @引用') == {'张三','李四','王五'}
    def send(text, **kw):
        return service.send(db, sender, room, MessageCreate(content=text, client_message_id=uuid4(), **kw))
    assert not send('@member', skip_inline_mentions=True)['mentions']
    with pytest.raises(HTTPException) as error:
        send('@所有人 请查看')
    assert error.value.status_code == 422
    assert not send('@owner @outsider @member2')['mentions']
    assert not db.get(DiscussionMember, (room, outsider.id))
    outsider.full_name = member.full_name
    db.commit()
    assert not send('@member')['mentions']


def test_discussion_mentions_all_and_explicit_invitation_idempotency_read_recall(chat_env):
    db,(sender,receiver,outsider)=chat_env
    from models import AppNotification
    from discussion_chat_models import DiscussionMention,DiscussionMember
    from routers.discussion_chat import MessageCreate,PreferenceWrite,recall
    import discussion_chat_service as service
    from chat_mention_history import list_mentions
    room=setup_discussion(db,[sender,receiver,outsider])
    payload=MessageCreate(content='@所有人 请查看',mention_all=True,mentioned_user_ids=[receiver.id],client_message_id=uuid4())
    result=service.send(db,sender,room,payload)
    assert len(result['mentions'])==1 and result['metadata']['mention_all']
    assert db.query(DiscussionMention).count()==1 and db.query(AppNotification).count()==1
    assert not db.get(DiscussionMember,(room,outsider.id))
    assert service.send(db,sender,room,payload)['id']==result['id']
    assert db.query(AppNotification).count()==1
    catalog=service.catalog(db,receiver);row=next(row for row in catalog if row['project_id']==str(room))
    from routers.chat_sessions import decorate_member_counts
    decorate_member_counts(db, catalog)
    assert row['member_count'] == 2
    assert row['mention_unread']==1 and row['last_message']['mentions_me']
    assert row['mention_all_unread'] == 1 and row['last_message']['mention_all']
    inbox=list_mentions(db,receiver,project_type='discussion',include_senders=True);assert inbox['total']==1
    assert inbox['senders']==[dict(name=sender.full_name,count=1,unread=1)]
    assert list_mentions(db,receiver,project_type='discussion',keyword='提及 请查看')['total']==1
    assert list_mentions(db,receiver,project_type='discussion',keyword='提及 缺少此词')['total']==0
    assert list_mentions(db,receiver,sender_name=sender.full_name)['total']==1
    assert list_mentions(db,receiver,sender_names=['不存在',sender.full_name])['total']==1
    assert list_mentions(db,receiver,sender_names=['不存在'])['total']==0
    other=list_mentions(db,receiver,sender_name='不存在的人员',include_senders=True)
    assert other['total']==0 and other['senders']==inbox['senders']
    assert inbox['items'][0]['message_id']==result['id']
    assert list_mentions(db, receiver, mention_kind='personal')['total'] == 0
    assert list_mentions(db, receiver, mention_kind='all')['items'][0]['mention_all'] is True
    assert list_mentions(db,outsider,project_type='discussion')['total']==0
    service.preferences(db,receiver,room,PreferenceWrite(read_message_id=int(result['id'])))
    assert list_mentions(db,receiver,project_type='discussion')['items'][0]['unread'] is False
    assert next(row for row in service.catalog(db,receiver) if row['project_id']==str(room))['mention_unread']==0
    recall(room,int(result['id']),db,sender)
    assert list_mentions(db,receiver,project_type='discussion')['total']==0
    result = service.send(db,sender,room,MessageCreate(content='@outsider 请查看',mentioned_user_ids=[outsider.id],client_message_id=uuid4()))
    assert db.get(DiscussionMember,(room,outsider.id))
    assert len(result['mentions']) == 1
    assert list_mentions(db,outsider,project_type='discussion')['total']==1
    with pytest.raises(HTTPException):service.send(db,sender,room,MessageCreate(content='非法目标',mentioned_user_ids=[uuid4()],client_message_id=uuid4()))


def test_project_all_exceeds_twenty_without_adding_nonmembers(chat_env):
    db,(sender,receiver,outsider)=chat_env
    from models import AppUser,AnnotationChatMember,ChatProjectMention
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as service
    project=AnnotationProject(id=uuid4(),order_no='AP-TEST',project_name='全体测试',created_by=sender.id);db.add(project)
    people=[receiver]+[AppUser(id=uuid4(),username=f'member-{index}',full_name=f'成员{index}',password_hash='disabled',is_active=True,department='标注项目部') for index in range(25)]
    db.add_all(people);db.flush()
    db.add_all([AnnotationChatMember(project_id=project.id,user_id=user.id,following=True,last_read_sequence=0) for user in [sender,*people]]);db.commit()
    message=service.send_message(db,project.id,sender,AnnotationProjectChatMessageCreate(content='@所有人 查看',mention_all=True,client_message_id=uuid4()))
    from routers.annotation_chat import timeline
    opened = timeline(project.id, limit=10, db=db, user=receiver, open_unread=True)
    assert opened['first_unread_id'] == str(message.id)
    assert db.query(ChatProjectMention).filter_by(message_id=message.id).count()==26
    assert not db.get(AnnotationChatMember,(project.id,outsider.id))
    assert message.event_data['mention_all']
    assert service.send_message(db,project.id,sender,AnnotationProjectChatMessageCreate(content='重试',mention_all=True,client_message_id=message.client_message_id)).id==message.id


@pytest.mark.parametrize('direct_all', [False, True])
@pytest.mark.parametrize('structured', [False, True])
def test_direct_mentions_stay_in_private_unread_and_out_of_group_inbox(chat_env, direct_all, structured):
    db,(sender,receiver,outsider)=chat_env
    from models import ChatDirectConversation,ChatDirectMember,ChatProjectMention
    from schemas import AnnotationProjectChatMessageCreate
    import direct_chat_service as service
    from chat_mention_history import list_mentions
    pair=ChatDirectConversation(id=uuid4(),user_low_id=min(sender.id,receiver.id),user_high_id=max(sender.id,receiver.id));db.add(pair)
    db.add_all([ChatDirectMember(conversation_id=pair.id,user_id=user.id,last_read_sequence=0) for user in [sender,receiver]]);db.commit()
    message=service.send_message(db,pair.id,sender,AnnotationProjectChatMessageCreate(content='@member 私聊提及',mentioned_user_ids=[receiver.id] if structured else [],mention_all=direct_all,client_message_id=uuid4()))
    assert db.query(ChatProjectMention).filter_by(message_id=message.id,mentioned_user_id=receiver.id).count()==1
    from routers.direct_chat import timeline
    opened = timeline(pair.id, limit=10, db=db, user=receiver, open_unread=True)
    assert opened['first_unread_id'] == str(message.id)
    assert 'first_unread_id' not in timeline(pair.id, limit=10, db=db, user=sender, open_unread=True)
    with pytest.raises(HTTPException):service.send_message(db,pair.id,sender,AnnotationProjectChatMessageCreate(content='不能拉入第三人',mentioned_user_ids=[outsider.id]))
    room=setup_discussion(db,[sender,receiver,outsider])
    from routers.discussion_chat import MessageCreate
    import discussion_chat_service as discussion
    discussion.send(db,sender,room,MessageCreate(content='@所有人 第二条',mention_all=True,client_message_id=uuid4()))
    from chat_mention_history import list_mention_senders, mention_count, mention_session_statistics
    inbox=list_mentions(db,receiver,limit=1)
    assert inbox['total']==1 and not inbox['has_more']
    assert inbox['items'][0]['project_type']=='discussion'
    assert list_mentions(db,receiver,keyword='第二条')['total']==1
    assert list_mentions(db,outsider)['total']==0
    assert list_mentions(db,receiver,mention_kind='all')['total']==1
    assert list_mentions(db,receiver,mention_kind='personal')['total']==0
    assert list_mention_senders(db,receiver)['total']==1
    assert mention_count(db,receiver)==1
    assert all(kind!='direct' for kind,_ in mention_session_statistics(db,receiver))
    assert list_mentions(db,receiver,project_type='direct')['total']==1
    assert list_mentions(db,outsider,project_type='direct')['total']==0
    from routers.chat_sessions import session_rows
    private=next(row for row in session_rows(db,receiver,True,recent_only=False) if row['kind']=='direct')
    assert private['unread']==1
    assert db.get(ChatDirectMember,(pair.id,receiver.id)).last_read_sequence==0
    if not direct_all:
        later = [service.send_message(db, pair.id, sender, AnnotationProjectChatMessageCreate(
            content=f'后续消息{i}', client_message_id=uuid4())) for i in range(3)]
        member = db.get(ChatDirectMember, (pair.id, receiver.id))
        member.last_read_sequence = message.sequence_no
        db.commit()
        window = timeline(pair.id, limit=2, db=db, user=receiver, open_unread=True)
        assert window['first_unread_id'] == str(later[0].id)
        assert [row['id'] for row in window['items']] == [message.id, *(row.id for row in later)]
        assert not window['has_more'] and not window['has_newer']
        window = timeline(pair.id, limit=1, db=db, user=receiver, open_unread=True)
        assert window['has_more'] and window['has_newer']
        assert member.last_read_sequence == message.sequence_no



def test_mention_sort_unread_first_customer_and_cursor(chat_env):
    db, (sender, receiver, outsider) = chat_env
    from models import Client, AnnotationChatMember, ChatProjectMessage
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    from chat_mention_history import list_mentions, decorate_mention_sessions
    import annotation_chat_service as service
    projects, messages = [], []
    for index, customer in enumerate(['B', 'A', 'C']):
        client = Client(id=uuid4(), client_code=f'C{index}', client_name=customer, client_short_name=customer)
        project = AnnotationProject(id=uuid4(), order_no=f'AP-SORT-{index}', project_name=f'项目{index}', client_id=client.id)
        db.add(client); db.add(project); db.flush()
        db.add_all([AnnotationChatMember(project_id=project.id, user_id=user.id, following=True, last_read_sequence=0) for user in [sender, receiver]])
        db.commit()
        message = service.send_message(db, project.id, sender, AnnotationProjectChatMessageCreate(content='@所有人 排序', mention_all=True, client_message_id=uuid4()))
        message.created_at = datetime(2026, 10, 25 + index, 9)
        projects.append(project); messages.append(message)
    db.get(AnnotationChatMember, (projects[2].id, receiver.id)).last_read_sequence = messages[2].sequence_no
    # 后续普通消息比所有提及都新，不能拿它当作 @我的时间。
    ordinary = service.send_message(db, projects[0].id, sender, AnnotationProjectChatMessageCreate(content='普通消息'))
    ordinary.created_at = datetime(2026, 10, 28, 9)
    db.commit()
    for sort, expected in [('time_desc', [1,0,2]), ('time_asc', [0,1,2]), ('customer_asc', [1,0,2]), ('customer_desc', [0,1,2])]:
        ids, cursor = [], None
        while True:
            page = list_mentions(db, receiver, sort=sort, before=cursor, limit=1)
            assert page['total'] == 3
            ids.extend(item['project_id'] for item in page['items'])
            if not page['has_more']: break
            cursor = page['next_before']
        assert ids == [projects[index].id for index in expected]
    rows = [dict(kind='annotation', project_id=project.id) for project in projects]
    decorate_mention_sessions(db, receiver, rows)
    assert rows[0]['customer_name'] == 'B'
    assert rows[0]['mention_history_count'] == 1
    assert rows[0]['latest_mention_at'].day == 25
    ordinary.recalled_at = datetime(2026, 10, 28, 10)
    messages[1].recalled_at = datetime(2026, 10, 28, 10)
    db.commit()
    assert list_mentions(db, receiver)['total'] == 2


def test_personal_mentions_by_session_use_latest_matching_time_across_pages(chat_env, monkeypatch):
    from annotation_chat_service import send_message
    from annotation_models import AnnotationProject
    from chat_mention_history import list_mentions
    from chat_message_interactions import mark_views
    from chat_time import BUSINESS_TIMEZONE
    from models import AnnotationChatMember
    from schemas import AnnotationProjectChatMessageCreate

    db, (sender, receiver, other) = chat_env
    monkeypatch.setattr('notification_ws.broadcast_to_users', lambda *args: None)
    a, b = uuid4(), uuid4()
    for index, project_id in enumerate((a, b)):
        db.add(AnnotationProject(id=project_id, order_no=f'AP-GROUP-{index}', project_name='同名会话'))
        db.add_all(AnnotationChatMember(project_id=project_id, user_id=user.id, following=True,
                                        last_read_sequence=0) for user in (sender, receiver, other))
    db.commit()

    start = datetime(2026, 12, 14, 23, 57, 0, 123456, tzinfo=BUSINESS_TIMEZONE)

    def send(project_id, minute, content='排期', *, author=sender, personal=True, broadcast=False):
        message = send_message(db, project_id, author, AnnotationProjectChatMessageCreate(
            content=content, client_message_id=uuid4(), mention_all=broadcast,
            mentioned_user_ids=[receiver.id] if personal else []))
        # 旧项目消息表存储香港本地时间。
        message.created_at = (start + timedelta(minutes=minute)).replace(tzinfo=None)
        return message.id

    a_middle = send(a, 2)
    b_first = send(b, 1)
    # 模拟延迟入库，消息序号与提及时间顺序不同。
    a_first = send(a, 0)
    a_last = send(a, 4)
    b_last = send(b, 3)
    # 这些消息更新，但都不应把 B 提前。
    send(b, 5, author=other)
    send(b, 6, content='报价')
    send(b, 7, personal=False, broadcast=True)
    send(b, 8, personal=False)
    db.commit()
    mark_views(db, 'annotation', a, receiver, [str(a_last)])

    expected = [(a, a_last, False), (a, a_middle, True), (a, a_first, True),
                (b, b_last, True), (b, b_first, True)]
    cursor = None
    for index, (project_id, message_id, unread) in enumerate(expected):
        page = list_mentions(db, receiver, sort='session_desc', mention_kind='personal',
                             keyword='排期', sender_names=[sender.full_name], limit=1, before=cursor)
        assert page['total'] == len(expected)
        item, = page['items']
        assert (item['project_id'], item['message_id'], item['unread']) == (project_id, message_id, unread)
        # A 首条已读且其他未读提及都在后续页，会话仍应提示未读。
        assert item['session_has_unread'] is True
        assert item['created_at'].utcoffset() == timedelta(hours=8)
        cursor = page['next_before']
        assert page['has_more'] == bool(cursor) == (index + 1 < len(expected))

    monkeypatch.setattr('chat_mention_history.now', lambda: start + timedelta(minutes=4))
    filters = dict(sort='session_desc', mention_kind='personal', keyword='排期',
                   sender_names=[sender.full_name], history_range='today', limit=1)
    first = list_mentions(db, receiver, **filters)
    second = list_mentions(db, receiver, **filters, before=first['next_before'])
    assert first['total'] == second['total'] == 2
    assert first['items'][0]['message_id'] == a_last
    assert first['items'][0]['session_has_unread'] is False
    assert second['items'][0]['message_id'] == b_last
    assert second['items'][0]['session_has_unread'] is True
    assert not second['has_more']
    extended = list_mentions(db, receiver, **{**filters, 'history_range': 'yesterday', 'limit': 10})
    assert [row['message_id'] for row in extended['items']] == [mid for _, mid, _ in expected]
    assert all(row['session_has_unread'] is True for row in extended['items'])

    # B 还有其他发送人、其他关键词及 @所有人 的未读提及，不应影响当前筛选。
    mark_views(db, 'annotation', b, receiver, [str(b_first), str(b_last)])
    refreshed = list_mentions(db, receiver, **{**filters, 'history_range': 'yesterday', 'limit': 10})
    assert [row['session_has_unread'] for row in refreshed['items']] == [True, True, True, False, False]


def test_mention_history_range_api_uses_cumulative_hong_kong_days(chat_env, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chat_time import BUSINESS_TIMEZONE
    from discussion_chat_models import DiscussionMessage, DiscussionMention
    from routers import chat_sessions

    db, users = chat_env
    sender, receiver, _ = users
    room = setup_discussion(db, users)
    today = datetime(2026, 1, 1, tzinfo=BUSINESS_TIMEZONE)
    monkeypatch.setattr('chat_mention_history.now', lambda: today + timedelta(minutes=5))
    # 覆盖当天两端、昨天最后一微秒、含今天的 7 天和 30 天边界，以及次日零点。
    stamps = [today + timedelta(days=1) - timedelta(microseconds=1), today,
              today - timedelta(microseconds=1), today - timedelta(days=1),
              today - timedelta(days=6), today - timedelta(days=7),
              today - timedelta(days=29), today - timedelta(days=30), today + timedelta(days=1)]
    for number, stamp in enumerate(stamps, 1):
        db.add(DiscussionMessage(id=number, room_id=room, sender_id=sender.id, sender_name=sender.full_name,
                                 client_message_id=uuid4(), content=f'排期 {number}', created_at=stamp))
        db.add(DiscussionMention(message_id=number, user_id=receiver.id, user_name=receiver.full_name))
    db.commit()
    app = FastAPI()
    app.include_router(chat_sessions.router)
    app.dependency_overrides[chat_sessions.get_db] = lambda: db
    app.dependency_overrides[chat_sessions.get_current_user] = lambda: receiver
    client = TestClient(app)
    params = dict(sort='session_desc', mention_kind='personal', include_senders=True)
    for period, count in [('today', 2), ('yesterday', 4), ('week', 5), ('month', 7)]:
        response = client.get('/chat/mentions', params={**params, 'history_range': period})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['total'] == count
        assert [row['message_id'] for row in data['items']] == [str(i) for i in range(1, count + 1)]
        assert all(row['session_has_unread'] is True for row in data['items'])
        assert all(row['created_at'].endswith('+08:00') for row in data['items'])
        assert data['senders'] == [dict(name=sender.full_name, count=count, unread=count)]
    # 按发送人补查首条未读时也必须使用当前范围。
    unread = client.get('/chat/mentions', params=dict(history_range='today', sort='time_desc',
                                                      sender_name=sender.full_name, limit=1)).json()
    assert unread['total'] == 2 and unread['items'][0]['message_id'] == '1'
    assert 'session_has_unread' not in unread['items'][0]
    original = client.get('/chat/mentions', params=params).json()
    assert original['total'] == len(stamps)
    assert client.get('/chat/mentions', params={**params, 'history_range': 'all'}).json() == original
    assert client.get('/chat/mentions', params={'history_range': 'invalid'}).status_code == 422


def test_migration_is_create_only_repeatable(chat_env):
    db,_=chat_env
    from tools.apply_discussion_mentions_migration import apply_migration
    from discussion_chat_models import DiscussionMention
    DiscussionMention.__table__.drop(db.connection())
    apply_migration(db.connection());apply_migration(db.connection())
    assert db.query(DiscussionMention).count()==0


def test_translation_all_uses_existing_members_and_keeps_individual_limit(chat_env,monkeypatch):
    db,(sender,receiver,outsider)=chat_env
    from models import TranslationProject,ChatProjectEnabled,ChatProjectMemberPref,ChatProjectMention
    import project_chat_crud as service
    project=TranslationProject(id=uuid4(),order_no='TP-TEST-ALL',project_name='笔译群全体测试');db.add(project);db.flush()
    db.add(ChatProjectEnabled(id=uuid4(),project_id=project.id,enabled=True))
    db.add_all([ChatProjectMemberPref(project_id=project.id,user_id=user.id,last_read_sequence=0,pinned=False,starred=False) for user in [sender,receiver]]);db.commit()
    monkeypatch.setattr(service,'get_default_chat_recipient_ids',lambda *args:[])
    message=service.create_project_chat_message(db,project.id,sender,'@所有人 请查看',mention_all=True,client_message_id=uuid4())
    assert message.event_data['mention_all']
    assert db.query(ChatProjectMention).filter_by(message_id=message.id,mentioned_user_id=receiver.id).count()==1
    from chat_receipt_read import first_unread_id
    assert first_unread_id(db, 'translation', project.id, receiver.id) == message.id
    assert not db.get(ChatProjectMemberPref,(project.id,outsider.id))
    with pytest.raises(ValueError):service._normalize_mentioned_user_ids(sender.id,mentioned_user_ids=[uuid4() for _ in range(21)])


@pytest.mark.parametrize('kind', ['annotation', 'translation', 'discussion', 'direct'])
@pytest.mark.parametrize('mention_all', [False, True])
def test_explicit_invitation_allowed_for_groups_but_not_direct(kind, mention_all, chat_env):
    db, (sender, receiver, outsider) = chat_env
    from chat_mention_recipients import resolve_mentions
    from chat_access_service import MEMBERS
    from models import TranslationProject, ChatDirectConversation, ChatDirectMember
    from annotation_models import AnnotationProject
    if kind == 'discussion':
        cid = setup_discussion(db, [sender, receiver, outsider])
        model, column = MEMBERS[kind]
    elif kind == 'direct':
        row = ChatDirectConversation(id=uuid4(), user_low_id=min(sender.id, receiver.id), user_high_id=max(sender.id, receiver.id))
        db.add(row); db.flush(); cid = row.id
        model, column = ChatDirectMember, ChatDirectMember.conversation_id
    else:
        row = (AnnotationProject(id=uuid4(), order_no='AP-BOUNDARY', project_name='边界测试') if kind == 'annotation' else TranslationProject(id=uuid4(), order_no='T-BOUNDARY', project_name='边界测试'))
        db.add(row); db.flush(); cid = row.id
        model, column = MEMBERS[kind]
    if kind != 'discussion':
        db.add_all([model(**{column.key: cid, 'user_id': person.id}) for person in [sender, receiver]])
        db.commit()
    if kind == 'direct':
        with pytest.raises(HTTPException) as error:
            resolve_mentions(db, kind, cid, sender, [receiver.id, outsider.id], mention_all)
        assert error.value.status_code == 422
    else:
        assert set(resolve_mentions(db, kind, cid, sender, [receiver.id, outsider.id], mention_all)) == {receiver.id, outsider.id}
    # 解析候选本身不加入，只有消息成功发送才入群。
    assert db.get(model, (cid, outsider.id)) is None
    assert resolve_mentions(db, kind, cid, sender, [receiver.id], mention_all) == [receiver.id]



@pytest.mark.parametrize('kind', ['annotation', 'translation'])
@pytest.mark.parametrize('mention_all', [False, True])
@pytest.mark.parametrize('partial', [False, True])
def test_project_send_explicitly_invites_outsider_with_message(kind, mention_all, partial, chat_env):
    db, (sender, receiver, outsider) = chat_env
    from models import TranslationProject, ChatProjectEnabled, ChatProjectMessage, AppNotification
    from annotation_models import AnnotationProject
    from chat_access_service import MEMBERS, is_member
    from routers.chat_sessions import mention_target
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service
    import project_chat_crud
    row = (AnnotationProject(id=uuid4(), order_no='AP-REJECT', project_name='边界测试') if kind == 'annotation' else TranslationProject(id=uuid4(), order_no='T-REJECT', project_name='边界测试'))
    db.add(row); db.flush()
    if kind == 'translation': db.add(ChatProjectEnabled(id=uuid4(), project_id=row.id, enabled=True))
    model, column = MEMBERS[kind]
    db.add_all([model(**{column.key: row.id, 'user_id': person.id}) for person in [sender, receiver]])
    db.commit()
    before_messages, before_notices = db.query(ChatProjectMessage).count(), db.query(AppNotification).count()
    content = '@outsider @member' if partial else '@outsider'
    if kind == 'annotation':
        message = annotation_chat_service.send_message(db, row.id, sender, AnnotationProjectChatMessageCreate(content=content, mentioned_user_ids=[outsider.id], mention_all=mention_all, client_message_id=uuid4()))
    else:
        message = project_chat_crud.create_project_chat_message(db, row.id, sender, content, mentioned_user_ids=[outsider.id], mention_all=mention_all, client_message_id=uuid4())
    assert db.get(model, (row.id, outsider.id)) is not None
    assert is_member(db, kind, row.id, outsider)
    notice = db.query(AppNotification).filter_by(recipient_user_id=outsider.id).one()
    assert mention_target(notice.id, db, outsider)['message_id'] == message.id
    assert db.query(ChatProjectMessage).count() == before_messages + 1
    assert db.query(AppNotification).count() > before_notices
    assert {person.mentioned_user_id for person in message.mentions} == ({outsider.id, receiver.id} if mention_all or partial else {outsider.id})


def test_unread_preview_prioritizes_personal_mention(chat_env):
    db, (sender, receiver, outsider) = chat_env
    import discussion_chat_service as service
    from routers.discussion_chat import MessageCreate
    room = setup_discussion(db, [sender, receiver, outsider])
    def send(text, **kwargs):
        return service.send(db, sender, room, MessageCreate(content=text, client_message_id=uuid4(), **kwargs))['id']
    broadcast = send('@所有人 通知', mention_all=True)
    personal = send('请核对', mentioned_user_ids=[receiver.id])
    send('其他消息', mentioned_user_ids=[outsider.id])
    row = next(row for row in service.catalog(db, receiver) if row['project_id'] == str(room))
    assert row['mention_message_ids'] == [str(broadcast), str(personal)]
    assert row['first_personal_mention_id'] == row['unread_mention_preview']['id'] == str(personal)
    assert row['unread_mention_preview']['preview'] == '请核对'
    assert row['last_message']['preview'] == '其他消息'


def test_receipt_clears_only_own_single_discussion_mention(chat_env):
    db, (sender, receiver, outsider) = chat_env
    import discussion_chat_service as service
    from discussion_message_actions import set_action
    from routers.discussion_chat import MessageCreate
    from chat_mention_history import list_mentions
    from discussion_chat_models import DiscussionMember
    room = setup_discussion(db, [sender, receiver, outsider])
    ids = [int(service.send(db, sender, room, MessageCreate(content='请确认', mentioned_user_ids=[receiver.id], client_message_id=uuid4()))['id']) for _ in range(2)]
    set_action(db, receiver, room, ids[1], 'acknowledgement', True)
    row = next(row for row in service.catalog(db, receiver) if row['project_id']==str(room))
    assert row['mention_message_ids'] == [str(ids[0])]
    assert db.get(DiscussionMember, (room, receiver.id)).last_read_id == 0
    items = {item['message_id']: item for item in list_mentions(db, receiver, project_type='discussion')['items']}
    assert items[str(ids[0])]['unread'] and not items[str(ids[1])]['unread']
    set_action(db, receiver, room, ids[1], 'acknowledgement', False)
    row = next(row for row in service.catalog(db, receiver) if row['project_id']==str(room))
    assert row['mention_message_ids'] == [str(ids[0])]


def test_project_receipt_clears_only_matching_mention(chat_env):
    db, (sender, receiver, outsider) = chat_env
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember, ChatProjectMessageAcknowledgement as Ack
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as service
    from project_chat_crud import acknowledge_chat_message, unacknowledge_chat_message
    from routers.chat_sessions import summaries
    from models import ChatProjectMessage
    from chat_mention_history import list_mentions
    from sqlalchemy import event
    def defaults(mapper, connection, row):
        if row.id is None: row.id = uuid4()
    event.listen(Ack, 'before_insert', defaults)
    try:
        project=AnnotationProject(id=uuid4(),order_no='AP-RECEIPT',project_name='Receipt',created_by=sender.id)
        db.add(project);db.flush()
        db.add_all([AnnotationChatMember(project_id=project.id,user_id=user.id,following=True,last_read_sequence=0) for user in [sender,receiver]])
        db.commit()
        messages=[service.send_message(db,project.id,sender,AnnotationProjectChatMessageCreate(content='Confirm',mentioned_user_ids=[receiver.id],client_message_id=uuid4())) for _ in range(2)]
        acknowledge_chat_message(db,messages[1],receiver)
        stats=summaries(db,ChatProjectMessage.annotation_project_id,[project.id],{project.id:0},receiver.id)[project.id]
        assert stats['mention_message_ids']==[messages[0].id]
        assert stats['first_personal_mention_id'] == messages[0].id
        assert stats['unread_mention_preview']['id'] == str(messages[0].id)
        assert stats['unread_mention_preview']['preview'] == 'Confirm'
        rows={str(row['message_id']):row for row in list_mentions(db,receiver,project_type='annotation')['items']}
        assert rows[str(messages[0].id)]['unread'] and not rows[str(messages[1].id)]['unread']
        unacknowledge_chat_message(db,messages[1],receiver)
        assert summaries(db,ChatProjectMessage.annotation_project_id,[project.id],{project.id:0},receiver.id)[project.id]['mention_message_ids']==[messages[0].id]
    finally:
        event.remove(Ack,'before_insert',defaults)


@pytest.mark.parametrize('mention_all', [False, True])
def test_discussion_explicit_invitation_is_atomic_and_idempotent(chat_env, monkeypatch, mention_all):
    db, (sender, receiver, outsider) = chat_env
    from chat_access_service import is_member
    from discussion_chat_models import DiscussionMember, DiscussionMessage, DiscussionMention
    from models import AppNotification
    from routers.discussion_chat import MessageCreate
    import discussion_chat_service as service
    import discussion_mentions
    room = setup_discussion(db, [sender, receiver, outsider])
    payload = MessageCreate(content='@outsider 请参会', mentioned_user_ids=[outsider.id], mention_all=mention_all, client_message_id=uuid4())
    original_create = discussion_mentions.create
    def fail_after_mentions(*args):
        original_create(*args)
        # 模拟发送普通通知时在事务内读取名单，随后提交失败。
        assert is_member(db, 'discussion', room, outsider)
        raise RuntimeError('隔离测试：模拟发送失败')
    monkeypatch.setattr(discussion_mentions, 'create', fail_after_mentions)
    with pytest.raises(RuntimeError):
        service.send(db, sender, room, payload)
    db.rollback()
    assert db.get(DiscussionMember, (room, outsider.id)) is None
    assert not is_member(db, 'discussion', room, outsider)
    assert db.query(DiscussionMessage).count() == 0
    assert db.query(AppNotification).count() == 0
    monkeypatch.setattr(discussion_mentions, 'create', original_create)
    message = service.send(db, sender, room, payload)
    membership = db.get(DiscussionMember, (room, outsider.id))
    assert membership is not None and membership.last_read_id == int(message['id']) - 1
    assert is_member(db, 'discussion', room, outsider)
    mentions = db.query(DiscussionMention).filter_by(message_id=int(message['id'])).all()
    assert {row.user_id for row in mentions} == ({receiver.id, outsider.id} if mention_all else {outsider.id})
    assert not next(row for row in mentions if row.user_id == outsider.id).is_all
    notices = db.query(AppNotification).count()
    assert service.send(db, sender, room, payload)['id'] == message['id']
    assert db.query(AppNotification).count() == notices
    assert db.query(DiscussionMember).filter_by(room_id=room, user_id=outsider.id).count() == 1


def test_discussion_cannot_invite_inactive_target_through_mention(chat_env):
    db, (sender, receiver, outsider) = chat_env
    from discussion_chat_models import DiscussionMember, DiscussionMessage
    from routers.discussion_chat import MessageCreate
    import discussion_chat_service as service
    room = setup_discussion(db, [sender, receiver, outsider])
    outsider.is_active = False; db.commit()
    with pytest.raises(HTTPException) as error:
        service.send(db, sender, room, MessageCreate(content='@outsider', mentioned_user_ids=[outsider.id], client_message_id=uuid4()))
    assert error.value.status_code == 422
    assert db.get(DiscussionMember, (room, outsider.id)) is None
    assert db.query(DiscussionMessage).count() == 0


def test_mentions_filter_by_sender_and_aggregate_senders(chat_env):
    db, (sender, receiver, outsider) = chat_env
    from models import AnnotationChatMember
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as annotation_service
    from routers.discussion_chat import MessageCreate
    import discussion_chat_service as discussion_service
    from chat_mention_history import list_mentions, list_mention_senders

    project = AnnotationProject(id=uuid4(), order_no='AP-SENDER-1', project_name='按提及人筛选', created_by=sender.id)
    db.add(project)
    db.flush()
    db.add_all([AnnotationChatMember(project_id=project.id, user_id=u.id, following=True, last_read_sequence=0) for u in (sender, receiver, outsider)])
    db.commit()

    # sender mentions receiver twice (1 personal, 1 all); outsider mentions receiver once (personal)
    m1 = annotation_service.send_message(db, project.id, sender, AnnotationProjectChatMessageCreate(
        content='@receiver 第一条', mentioned_user_ids=[receiver.id], client_message_id=uuid4()))
    annotation_service.send_message(db, project.id, sender, AnnotationProjectChatMessageCreate(
        content='@所有人 全体通知', mention_all=True, client_message_id=uuid4()))
    room = setup_discussion(db, [sender, receiver, outsider])
    from discussion_chat_models import DiscussionMember
    db.add(DiscussionMember(room_id=room, user_id=outsider.id, last_read_id=0))
    db.commit()
    discussion_service.send(db, outsider, room, MessageCreate(
        content='@receiver 讨论提及', mentioned_user_ids=[receiver.id], client_message_id=uuid4()))

    # Mark project message read so outsider's unread mention sorts ahead of sender's read mention
    db.get(AnnotationChatMember, (project.id, receiver.id)).last_read_sequence = m1.sequence_no + 10
    db.commit()

    personal_senders = list_mention_senders(db, receiver, mention_kind='personal')
    assert personal_senders['total'] == 2
    assert personal_senders['unread_total'] == 1
    assert [row['user_id'] for row in personal_senders['items']] == [str(outsider.id), str(sender.id)]
    assert personal_senders['items'][0]['unread_count'] == 1 and personal_senders['items'][0]['count'] == 1
    assert personal_senders['items'][1]['unread_count'] == 0 and personal_senders['items'][1]['count'] == 1

    filtered = list_mentions(db, receiver, mention_kind='personal', sender_id=sender.id)
    assert filtered['total'] == 1
    assert filtered['items'][0]['sender_id'] == str(sender.id)
    # senders list still exposes all personal senders so user can switch directly
    assert {row['user_id'] for row in filtered['senders']} == {str(sender.id), str(outsider.id)}

    all_senders = list_mention_senders(db, receiver, mention_kind='all')
    assert all_senders['total'] == 1
    assert [row['user_id'] for row in all_senders['items']] == [str(sender.id)]


def test_quoted_reply_clears_single_mention_red_dot_in_discussion_and_project_chats(chat_env):
    db, (sender, receiver, outsider) = chat_env
    import discussion_chat_service as discussion_service
    from routers.discussion_chat import MessageCreate
    from discussion_chat_models import DiscussionMember
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember, AppNotification, ChatDirectConversation, ChatDirectMember, ChatProjectMessage
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as annotation_service
    import direct_chat_service
    from routers.chat_sessions import summaries
    from chat_mention_history import list_mentions

    # 1. Discussion chat: quoting ids[1] clears ONLY ids[1] without advancing last_read_id
    room = setup_discussion(db, [sender, receiver, outsider])
    ids = [int(discussion_service.send(db, sender, room, MessageCreate(
        content=f'请确认 {idx}', mentioned_user_ids=[receiver.id], client_message_id=uuid4(),
    ))['id']) for idx in range(2)]
    discussion_service.send(db, receiver, room, MessageCreate(
        content='好的，已处理', reply_to_id=ids[1], client_message_id=uuid4(),
    ))
    row = next(r for r in discussion_service.catalog(db, receiver) if r['project_id'] == str(room))
    assert row['mention_message_ids'] == [str(ids[0])]
    assert row['mention_unread'] == 1
    assert row['unread'] == 1
    assert db.get(DiscussionMember, (room, receiver.id)).last_read_id == 0
    items = {item['message_id']: item for item in list_mentions(db, receiver, project_type='discussion')['items']}
    assert items[str(ids[0])]['unread'] and not items[str(ids[1])]['unread']

    # 2. Annotation project chat: quoting messages[1] clears ONLY messages[1] + its notification
    project = AnnotationProject(id=uuid4(), order_no='AP-QUOTE-READ', project_name='引用已读', created_by=sender.id)
    db.add(project); db.flush()
    db.add_all([AnnotationChatMember(project_id=project.id, user_id=u.id, following=True, last_read_sequence=0) for u in (sender, receiver)])
    db.commit()
    messages = [annotation_service.send_message(db, project.id, sender, AnnotationProjectChatMessageCreate(
        content=f'请查看 {idx}', mentioned_user_ids=[receiver.id], client_message_id=uuid4(),
    )) for idx in range(2)]
    annotation_service.send_message(db, project.id, receiver, AnnotationProjectChatMessageCreate(
        content='收到，我来跟进', reply_to_message_id=messages[1].id, client_message_id=uuid4(),
    ))
    stats = summaries(db, ChatProjectMessage.annotation_project_id, [project.id], {project.id: 0}, receiver.id)[project.id]
    assert stats['mention_message_ids'] == [messages[0].id]
    assert stats['mention_unread'] == 1
    assert stats['unread'] == 1
    assert db.get(AnnotationChatMember, (project.id, receiver.id)).last_read_sequence == 0
    rows = {str(r['message_id']): r for r in list_mentions(db, receiver, project_type='annotation')['items']}
    assert rows[str(messages[0].id)]['unread'] and not rows[str(messages[1].id)]['unread']

    # 3. Direct chat: quoting dm clears red dot & notification
    pair = ChatDirectConversation(id=uuid4(), user_low_id=min(sender.id, receiver.id), user_high_id=max(sender.id, receiver.id))
    db.add(pair)
    db.add_all([ChatDirectMember(conversation_id=pair.id, user_id=u.id, last_read_sequence=0) for u in (sender, receiver)])
    db.commit()
    dm = direct_chat_service.send_message(db, pair.id, sender, AnnotationProjectChatMessageCreate(
        content='@receiver 私聊提醒', mentioned_user_ids=[receiver.id], client_message_id=uuid4(),
    ))
    direct_chat_service.send_message(db, pair.id, receiver, AnnotationProjectChatMessageCreate(
        content='马上处理', reply_to_message_id=dm.id, client_message_id=uuid4(),
    ))
    dm_stats = summaries(db, ChatProjectMessage.direct_conversation_id, [pair.id], {pair.id: 0}, receiver.id)[pair.id]
    assert dm_stats['mention_unread'] == 0 and dm_stats['unread'] == 0
    assert db.query(AppNotification).filter_by(recipient_user_id=receiver.id, related_entity_id=pair.id, is_read=False).count() == 0


@pytest.mark.parametrize('username', ['williamzhao', 'LuLu'])
def test_read_all_only_own_conversations_and_notifications(chat_env, username, monkeypatch):
    db, (sender, receiver, other) = chat_env
    from routers import chat_sessions
    from routers.discussion_chat import MessageCreate
    from discussion_chat_models import DiscussionMember
    import discussion_chat_service as discussion
    import annotation_chat_service as annotation
    import direct_chat_service as direct
    import project_chat_crud
    from annotation_models import AnnotationProject
    from models import (AnnotationChatMember, AppNotification, ChatDirectConversation, ChatDirectMember,
                        ChatProjectMemberPref, TranslationProject, ChatProjectEnabled)
    from schemas import AnnotationProjectChatMessageCreate
    receiver.username = username
    other.full_name = '赵震锋'
    monkeypatch.setattr(chat_sessions, 'broadcast_to_users', lambda *_: None)
    room = setup_discussion(db, [sender, receiver])
    discussion.send(db, sender, room, MessageCreate(content='请查看', mentioned_user_ids=[receiver.id], client_message_id=uuid4()))
    group = AnnotationProject(id=uuid4(), order_no='AP-TEST.001', project_name='子订单')
    project = TranslationProject(id=uuid4(), order_no='TP-TEST', project_name='笔译')
    pair = ChatDirectConversation(id=uuid4(), user_low_id=min(sender.id, receiver.id), user_high_id=max(sender.id, receiver.id))
    db.add_all([group, project, pair, ChatProjectEnabled(id=uuid4(), project_id=project.id, enabled=True)])
    for person in (sender, receiver, other):
        db.add(AnnotationChatMember(project_id=group.id, user_id=person.id, following=True, last_read_sequence=0))
        db.add(ChatProjectMemberPref(project_id=project.id, user_id=person.id, last_read_sequence=0))
    for person in (sender, receiver):
        db.add(ChatDirectMember(conversation_id=pair.id, user_id=person.id, last_read_sequence=0))
    db.commit()
    def payload():
        return AnnotationProjectChatMessageCreate(content='请查收', mentioned_user_ids=[receiver.id], client_message_id=uuid4())
    direct.send_message(db, pair.id, sender, payload())
    annotation.send_message(db, group.id, sender, payload())
    project_chat_crud.create_project_chat_message(db, project.id, sender, '笔译', mentioned_user_ids=[receiver.id], client_message_id=uuid4())
    with pytest.raises(HTTPException) as denied:
        chat_sessions.read_all_sessions(db, other)
    assert denied.value.status_code == 403
    assert chat_sessions.read_all_sessions(db, receiver)['updated'] == 4
    assert db.get(DiscussionMember, (room, receiver.id)).last_read_id > 0
    for model, cid in [(AnnotationChatMember, group.id), (ChatProjectMemberPref, project.id), (ChatDirectMember, pair.id)]:
        assert db.get(model, (cid, receiver.id)).last_read_sequence > 0
    assert db.get(AnnotationChatMember, (group.id, other.id)).last_read_sequence == 0
    assert db.query(AppNotification).filter_by(recipient_user_id=receiver.id, is_read=False).count() == 0
    assert chat_sessions.read_all_sessions(db, receiver)['updated'] == 0
    later = annotation.send_message(db, group.id, sender, payload())
    assert db.get(AnnotationChatMember, (group.id, receiver.id)).last_read_sequence < later.sequence_no
