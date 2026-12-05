"""验证讨论群 around 单次定位、@通知 message_id 直传及 WS 轻量消息体直推。"""
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

import discussion_chat_service as service
from chat_realtime_bus import relay_payload
from discussion_chat_models import DiscussionMember as Member, DiscussionMessage as Message
from project_chat_crud import _notification_payloads
from routers.discussion_chat import MessageCreate
from test_chat_session_folders_unit import actor, local_db  # noqa: F401


@pytest.fixture
def discussion_env(local_db, monkeypatch):  # noqa: F811
    import chat_message_notifications

    monkeypatch.setattr(chat_message_notifications, 'ordinary_notifications', lambda *a, **kw: [])
    monkeypatch.setattr(chat_message_notifications, 'settle_notifications', lambda *a, **kw: None)
    engine = local_db.get_bind()
    Message.__table__.create(engine, checkfirst=True)
    Member.__table__.create(engine, checkfirst=True)
    monkeypatch.setattr(service, 'get_user_permission_codes', lambda db, uid: ['talents:read'])
    monkeypatch.setattr(service, 'user_has_permission', lambda db, uid, code: False)
    user = actor()
    room_id = UUID(service.room_specs(local_db)[0]['id'])
    local_db.add(Member(room_id=room_id, user_id=user.id, last_read_id=0, pinned=False, starred=False))
    local_db.commit()
    return local_db, room_id, user


def test_discussion_around_loads_context_in_single_call(discussion_env, monkeypatch):
    db, room_id, user = discussion_env
    monkeypatch.setattr(service, 'publish', lambda *args, **kwargs: None)
    ids_created = []
    for idx in range(1, 31):
        created = service.send(db, user, room_id, MessageCreate(client_message_id=uuid4(), content=f'消息 {idx}'))
        ids_created.append(int(created['id']))

    target_id = ids_created[14]  # 第 15 条消息
    result = service.messages(db, user, room_id, around=target_id, limit=10)
    ids = [int(item['id']) for item in result['items']]
    assert target_id in ids
    assert ids == sorted(ids)
    assert result['has_more'] is True
    assert result['has_newer'] is True
    assert ids[0] < target_id < ids[-1]


def test_mention_notification_payload_carries_message_id_and_relays_safely():
    room_id = uuid4()
    notice = SimpleNamespace(
        id=uuid4(),
        recipient_user_id=uuid4(),
        title='讨论提及提醒',
        content='Alice @了你',
        notification_type='discussion_chat_mention',
        is_read=False,
        related_project_id=None,
        related_project_type='discussion',
        related_entity_id=room_id,
        created_at=datetime.now(timezone.utc),
    )
    _, payload = _notification_payloads([notice], message_id=98765)[0]
    assert payload['message_id'] == '98765'

    relayed = relay_payload({'type': 'notification', 'notification': payload})
    assert relayed == {
        'type': 'chat_mention_notification',
        'notificationId': str(notice.id),
        'notificationType': 'discussion_chat_mention',
        'projectType': 'discussion',
        'projectId': str(room_id),
        'messageId': '98765',
    }


def test_discussion_send_broadcasts_live_message_without_leaking_to_redis_relay(discussion_env, monkeypatch):
    db, room_id, user = discussion_env
    captured = []
    monkeypatch.setattr(service, 'broadcast_to_users', lambda recipients, event: captured.append((recipients, event)))

    created = service.send(
        db,
        user,
        room_id,
        MessageCreate(client_message_id=uuid4(), content='实时直推测试'),
    )
    assert created['content'] == '实时直推测试'
    assert len(captured) == 1
    _, event = captured[0]
    assert event['type'] == 'chat_sessions_changed'
    assert event['kind'] == 'message'
    assert event['message']['id'] == created['id']
    assert event['message']['content'] == '实时直推测试'
    # Redis 跨端转发通道仍剥离正文，只保留轻量事件元信息。
    relayed = relay_payload(event)
    assert relayed is not None
    assert 'message' not in relayed
    assert relayed['messageId'] == created['id']
