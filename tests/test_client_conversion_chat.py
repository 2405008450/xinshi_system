"""客户转换联动只用内存 SQLite，屏蔽实时推送。"""
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from test_chat_participant_access import environment
from test_chat_mentions_all import chat_env, setup_discussion
from annotation_progress_time import business_now
from annotation_chat_conversation import AnnotationChatConversation
from chat_project_views import MODELS
from chat_session_category_models import ChatSessionCategory
from client_conversion_chat import adjust_client_chats, publish_client_chat_adjustment
from client_name_history import ClientNameHistory
from discussion_chat_models import DiscussionMessage, DiscussionMention
from models import (AnnotationChatMember, AppNotification, ChatProjectEnabled, ChatProjectMemberPref,
                    ChatProjectMention, ChatProjectMessage, Client, Consultation, SubClient)
from project_delivery import ProjectChatDispatch
from routers.chat_sessions import conversation_project_context
from translation_chat_delivery import TranslationProjectConversation


@pytest.fixture
def conversion(chat_env, monkeypatch):
    db, users = chat_env
    client = Client(id=uuid4(), client_code='C-TEST', client_name='新企业全称', client_short_name='新企业')
    db.add(client)
    db.commit()
    pushed = []
    monkeypatch.setattr('notification_ws.broadcast_to_users', lambda who, data: pushed.append((set(who), data)))
    monkeypatch.setattr('project_chat_crud._dispatch_notifications', lambda data: pushed.extend(data))
    return db, users, client, pushed


def add_history(db, client_id, operation='convert_sync'):
    db.add(ClientNameHistory(
        client_id=client_id, operation=operation, actor_name='经办人',
        before_names=dict(client_short_name='原客户', client_name='原客户全称', customer_type='个人客户',
                          contacts=['不得公开']),
        after_names=dict(client_short_name='新企业', client_name='新企业全称', customer_type='企业客户',
                         address='不得公开')))
    db.flush()


def test_discussion_updates_four_modules_but_only_notifies_latest_creation(conversion):
    db, users, client, pushed = conversion
    now = business_now()
    rooms = {}
    for index, module in enumerate(('translation', 'annotation', 'recruitment', 'interpretation', 'other')):
        pid = uuid4()
        model = MODELS.get(module, MODELS['annotation'])
        project = model(id=pid, order_no=f'P-{index}', project_name='原客户来稿',
                        client_id=client.id if module != 'other' else uuid4())
        db.add(project)
        room_id = setup_discussion(db, users)
        room = db.get(ChatSessionCategory, room_id)
        room.created_at = now + timedelta(days=index)
        rooms[module] = room
        room.name = f'P-{index} · 原客户 · 原客户来稿'
        if module == 'translation':
            db.add(TranslationProjectConversation(project_id=pid, room_id=room_id, title=room.name,
                                                  day=date(2026, 10, 1), folder_id=uuid4()))
        else:
            for days in (1, 2):
                db.add(ProjectChatDispatch(
                    request_key=uuid4(), module=module if module != 'other' else 'annotation',
                    project_id=pid, room_id=room_id, actor_id=users[0].id,
                    created_at=now + timedelta(days=days - index),
                    snapshot=dict(title=room.name, subject='原客户', day='2026-10-01', folder_id=str(uuid4()))))
    db.add(DiscussionMessage(room_id=rooms['annotation'].id, sender_id=users[0].id,
                             sender_name='经办人', client_message_id=uuid4(), content='原客户历史消息'))
    db.commit()
    result = adjust_client_chats(db, users[0], client.id, '原客户', '新企业')
    assert result['chat_count'] == 4
    assert result['notified_chat_id'] == str(rooms['interpretation'].id)
    assert '新企业' not in rooms['other'].name
    assert all(' · 新企业 · 原客户来稿' in rooms[module].name for module in MODELS)
    assert db.query(TranslationProjectConversation).one().title == 'P-0 · 新企业 · 原客户来稿'
    assert all(row.snapshot['subject'] == '原客户' and ' · 新企业 · ' in row.snapshot['title']
               for row in db.query(ProjectChatDispatch) if row.room_id != rooms['other'].id)
    assert db.query(DiscussionMessage).filter_by(content='原客户历史消息').count() == 1
    notice = db.query(DiscussionMessage).filter_by(room_id=rooms['interpretation'].id).one()
    assert '@所有人' in notice.content
    mention = db.query(DiscussionMention).one()
    assert mention.is_all and mention.user_id == users[1].id and mention.message_id == notice.id
    assert db.query(AppNotification).count() == 1 and not pushed
    db.rollback()
    publish_client_chat_adjustment(db)
    assert not pushed
    assert db.query(DiscussionMessage).count() == 1
    assert db.query(DiscussionMention).count() == db.query(AppNotification).count() == 0
    assert ' · 原客户 · ' in rooms['annotation'].name
    adjust_client_chats(db, users[0], client.id, '原客户', '新企业')
    add_history(db, client.id)
    add_history(db, client.id, 'convert')
    add_history(db, uuid4())
    db.commit()
    publish_client_chat_adjustment(db)
    assert pushed[0][0] == {users[0].id, users[1].id} and pushed[0][1]['client_conversion']
    result = conversation_project_context('discussion', rooms['interpretation'].id, db, users[1])
    detail = result['client_conversion']
    assert detail['client_short_name'] == '新企业' and ' · 新企业 · ' in detail['title']
    assert len(detail['history']) == 1 and '不得公开' not in str(detail)
    assert detail['history'][0]['occurred_at'].endswith('+08:00')
    assert detail['history'][0]['before']['client_short_name'] == '原客户'
    assert detail['history'][0]['after']['customer_type'] == '企业客户'
    with pytest.raises(HTTPException) as error:
        conversation_project_context('discussion', rooms['interpretation'].id, db, users[2])
    assert error.value.status_code == 404


@pytest.mark.parametrize('kind', ['translation', 'annotation'])
def test_native_notice_keeps_membership_and_uses_client_link(conversion, kind):
    db, users, client, pushed = conversion
    project = MODELS[kind](id=uuid4(), order_no='P', project_name='项目名')
    if kind == 'translation':
        sub = SubClient(id=uuid4(), parent_client_id=client.id, client_name='子客户')
        db.add(sub)
        project.sub_client_id = sub.id
        db.add(ChatProjectEnabled(id=uuid4(), project_id=project.id, enabled=True))
        member_model = ChatProjectMemberPref
    else:
        consultation = Consultation(id=uuid4(), client_id=client.id)
        db.add(consultation)
        project.consultation_id = consultation.id
        db.add(AnnotationChatConversation(project_id=project.id))
        member_model = AnnotationChatMember
    db.add(project)
    db.add(member_model(project_id=project.id, user_id=users[1].id))
    db.commit()
    assert conversation_project_context(kind, project.id, db, users[1])['client_conversion'] is None
    result = adjust_client_chats(db, users[0], client.id, '原客户', '新企业')
    assert result['notified_chat_kind'] == kind and result['notified_chat_id'] == str(project.id)
    add_history(db, client.id)
    db.commit()
    assert db.query(member_model).count() == 1 and not pushed
    assert db.query(ChatProjectMessage).one().event_data['mention_all'] is True
    assert db.query(ChatProjectMention).one().mentioned_user_id == users[1].id
    assert db.query(AppNotification).one().recipient_user_id == users[1].id
    assert conversation_project_context(kind, project.id, db, users[1])['client_conversion']['history']
    with pytest.raises(HTTPException):
        conversation_project_context(kind, project.id, db, users[0])


def test_no_chat_no_creation_or_publication(conversion):
    db, users, client, pushed = conversion
    result = adjust_client_chats(db, users[0], client.id, '原客户', '新企业')
    assert result == dict(chat_count=0, notified_chat_id=None)
    db.commit()
    publish_client_chat_adjustment(db)
    assert not pushed and db.query(AppNotification).count() == 0


def test_adjust_endpoint_publishes_once_and_selects_newer_native_room(conversion):
    from client_conversions import Conversion, adjust, convert, overview
    from translation_customer_type import save_client
    db, users, client, pushed = conversion
    db.autoflush = False
    save_client(db, client, '企业客户')
    pid = uuid4()
    db.add(MODELS['annotation'](id=pid, order_no='AP-TEST', client_id=client.id, project_name='测试标注'))
    room_id = setup_discussion(db, users)
    now = business_now()
    db.get(ChatSessionCategory, room_id).created_at = now - timedelta(days=10)
    db.add(ProjectChatDispatch(
        request_key=uuid4(), module='annotation', project_id=pid, room_id=room_id, actor_id=users[0].id,
        snapshot=dict(title='AP-TEST · 新企业 · 测试标注', day='2026-10-01', folder_id=str(uuid4()))))
    db.add(AnnotationChatConversation(project_id=pid, created_at=now))
    db.add_all(AnnotationChatMember(project_id=pid, user_id=user.id, following=True, last_read_sequence=0)
               for user in users[:2])
    db.commit()
    state = overview(client.id, db)
    result = convert(client.id, Conversion(
        version=state['version'], direction='entity_to_entity', customer_type='企业客户',
        client_short_name='变更后', client_name='变更后企业全称', reason='确认委托主体',
        contact_people=[dict(name='测试联系人')]), db, users[1])
    conversion_id = UUID(result['items'][0]['id'])
    assert not pushed and not db.query(ChatProjectMessage).count()
    for _ in range(2):
        adjusted = adjust(client.id, conversion_id, db, users[0])['items'][0]['adjustment']
        assert adjusted['chat_count'] == 2 and adjusted['notified_chat_id'] == str(pid)
    assert db.query(ChatProjectMessage).one().annotation_project_id == pid
    assert db.query(DiscussionMessage).count() == 0
    assert db.query(AppNotification).count() == 1
    assert sum(payload.get('type') == 'chat_sessions_changed' for _, payload in pushed) == 1
    detail = conversation_project_context('discussion', room_id, db, users[1])['client_conversion']
    assert detail['history'][0]['after']['client_short_name'] == '变更后'
    assert detail['history'][0]['actor_name'] == result['items'][0]['actor_name']
    assert detail['history'][0]['occurred_at'] == result['items'][0]['occurred_at']
    assert detail['title'].startswith('AP-TEST · 变更后 · ')
