"""普通聊天提醒回归：只使用内存 SQLite 或显式隔离 PostgreSQL。"""
from uuid import uuid4
import pytest
from sqlalchemy import event
from discussion_chat_service import publish as publish_discussion

from test_chat_participant_access import environment  # noqa: F401
from test_chat_mentions_all import chat_env, setup_discussion  # noqa: F401
from test_chat_phase_one import environment as pg_environment  # noqa: F401


@pytest.fixture
def notify_env(chat_env):
    from models import AppNotification
    def defaults(mapper, connection, row):
        if row.is_read is None:
            row.is_read = False
    event.listen(AppNotification, 'before_insert', defaults)
    try:
        yield chat_env
    finally:
        event.remove(AppNotification, 'before_insert', defaults)


def direct_pair(db, users):
    from models import ChatDirectConversation, ChatDirectMember
    pair = ChatDirectConversation(id=uuid4(), user_low_id=min(u.id for u in users[:2]), user_high_id=max(u.id for u in users[:2]))
    db.add(pair)
    db.add_all(ChatDirectMember(conversation_id=pair.id, user_id=u.id, last_read_sequence=0) for u in users[:2])
    db.commit()
    return pair.id


def check_direct(db, users):
    import direct_chat_service as service
    from models import AppNotification
    from schemas import AnnotationProjectChatMessageCreate as Payload
    from routers.direct_chat import read, ReadRequest
    from routers.chat_sessions import mention_target
    from crud import get_notifications
    cid = direct_pair(db, users)
    payload = Payload(content='普通私聊正文不进入通知', client_message_id=uuid4())
    first = service.send_message(db, cid, users[0], payload)
    service.send_message(db, cid, users[0], payload)
    notices = db.query(AppNotification).all()
    assert len(notices) == 1
    notice = notices[0]
    assert notice.notification_type == 'direct_chat' and notice.recipient_user_id == users[1].id
    assert '普通私聊正文' not in notice.content
    assert mention_target(notice.id, db, users[1])['message_id'] == first.id
    assert get_notifications(db, users[1].id, channel='business') == []
    assert len(get_notifications(db, users[1].id, channel='chat', notification_ids=[notice.id])) == 1
    assert get_notifications(db, users[2].id, channel='chat', notification_ids=[notice.id]) == []
    read(cid, ReadRequest(message_id=first.id), db, users[1])
    assert notice.is_read
    second = service.send_message(db, cid, users[0], Payload(content='@接收人', mentioned_user_ids=[users[1].id], client_message_id=uuid4()))
    assert db.query(AppNotification).count() == 2
    service.recall_message(db, cid, second.id, users[0])
    assert all(n.is_read for n in db.query(AppNotification))
    assert mention_target(db.query(AppNotification).filter_by(notification_type='direct_chat_mention').one().id, db, users[1])['message_id'] is None


def test_notify_direct_read_recall_dedup_and_visibility(notify_env):
    db, users = notify_env
    check_direct(db, users)


def test_notify_postgres_direct(pg_environment):
    db, users, _ = pg_environment
    check_direct(db, users)


def test_postgres_partial_mentions_notify_both_members(pg_environment, monkeypatch):
    from models import AppNotification, RolePermission, UserRole, AnnotationChatMember
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    from discussion_chat_models import DiscussionMember
    from routers.discussion_chat import MessageCreate
    from chat_mention_history import list_mentions
    import annotation_chat_service as annotation
    import discussion_chat_service as discussion

    db, users, _ = pg_environment
    sender, first, second = users[:3]
    monkeypatch.setattr(discussion, 'publish', lambda *a, **kw: None)
    role = db.query(UserRole.role_id).filter_by(user_id=sender.id).scalar()
    db.add(RolePermission(role_id=role, permission_code='talents:read'))
    room = setup_discussion(db, users)
    db.add(DiscussionMember(room_id=room, user_id=second.id, last_read_id=0, pinned=False, starred=False))
    project = AnnotationProject(order_no='MENTION-' + uuid4().hex[:12], project_name='提及核对', project_types=[])
    db.add(project)
    db.flush()
    db.add_all(AnnotationChatMember(project_id=project.id, user_id=u.id, last_read_sequence=0) for u in users[:3])
    db.commit()
    content = f'@{first.full_name} @{second.full_name}'
    payload = MessageCreate(content=content, client_message_id=uuid4(), mentioned_user_ids=[first.id])
    sent = discussion.send(db, sender, room, payload)
    assert discussion.send(db, sender, room, payload)['id'] == sent['id']
    message = annotation.send_message(db, project.id, sender, AnnotationProjectChatMessageCreate(
        content=content, client_message_id=uuid4(), mentioned_user_ids=[first.id]))
    for recipient in (first, second):
        notices = db.query(AppNotification).filter_by(recipient_user_id=recipient.id).all()
        assert sorted(n.notification_type for n in notices) == ['annotation_project_chat_mention', 'discussion_chat_mention']
        inbox = list_mentions(db, recipient, mention_kind='personal')
        assert {str(item['message_id']) for item in inbox['items']} == {str(sent['id']), str(message.id)}
        assert list_mentions(db, recipient, mention_kind='all')['total'] == 0


def test_group_recipient_permission_is_batched_and_matches_existing_rules(notify_env):
    from annotation_chat_service import annotation_department_member, project_chat_eligible_ids
    from department_models import Department, DepartmentMember
    from models import AppUser, Role, RolePermission, UserRole
    from permission_service import user_has_permission

    db, users = notify_env
    accounts = {
        name: AppUser(id=uuid4(), username=name, password_hash='disabled', is_active=name != 'batch-inactive')
        for name in ('batch-admin', 'batch-legacy', 'batch-department', 'batch-inactive', 'batch-wildcard', 'batch-denied')
    }
    accounts['batch-legacy'].department = '标注项目部'
    accounts['batch-inactive'].department = '标注项目部'
    department = Department(id=uuid4(), name='标注项目部')
    admin = Role(id=uuid4(), role_name='admin')
    wildcard = Role(id=uuid4(), role_name='历史通配符角色')
    db.add_all([*accounts.values(), admin, wildcard, department])
    db.add_all([
        DepartmentMember(department_id=department.id, user_id=accounts['batch-department'].id),
        RolePermission(id=uuid4(), role_id=wildcard.id, permission_code='*'),
        UserRole(id=uuid4(), role_id=admin.id, user_id=accounts['batch-admin'].id),
        UserRole(id=uuid4(), role_id=wildcard.id, user_id=accounts['batch-wildcard'].id),
    ])
    db.commit()
    people = [*users, *accounts.values()]
    ids = {person.id for person in people}
    translation = {person.id for person in people if person.is_active and user_has_permission(db, person.id, 'projects:read')}
    annotation = translation | {person.id for person in people if annotation_department_member(db, person)}
    assert translation == {*(person.id for person in users), accounts['batch-admin'].id}
    assert annotation - translation == {accounts['batch-legacy'].id, accounts['batch-department'].id}

    statements = []

    def capture(_conn, _cursor, statement, *_args):
        statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, 'before_cursor_execute', capture)
    try:
        assert project_chat_eligible_ids(db, ids) == translation
        assert project_chat_eligible_ids(db, ids, allow_annotation_department=True) == annotation
    finally:
        event.remove(engine, 'before_cursor_execute', capture)
    assert len(statements) == 2


def test_notify_annotation_members_permissions_and_mentions(notify_env, monkeypatch):
    db, users = notify_env
    from models import AppUser, AppNotification, AnnotationChatMember
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate as Payload
    import annotation_chat_service as service
    from routers.annotation_chat import read, ReadRequest
    inactive = AppUser(id=uuid4(), username='disabled', password_hash='disabled', is_active=False)
    extra = AppUser(id=uuid4(), username='extra', password_hash='disabled', is_active=True, department='标注项目部')
    denied = AppUser(id=uuid4(), username='denied', password_hash='disabled', is_active=True)
    db.add_all([inactive, extra, denied])
    project = AnnotationProject(id=uuid4(), order_no='AP-NOTIFY', project_name='提醒测试', created_by=users[0].id)
    db.add(project)
    db.add_all(AnnotationChatMember(project_id=project.id, user_id=u.id, following=True, last_read_sequence=0) for u in [*users[:2], inactive, extra, denied])
    db.commit()
    monkeypatch.setattr(service, 'can_view', lambda db, u: bool(u and u.is_active and u.id != denied.id))
    payload = Payload(content='群聊', mentioned_user_ids=[users[1].id], client_message_id=uuid4())
    first = service.send_message(db, project.id, users[0], payload)
    service.send_message(db, project.id, users[0], payload)
    notices = db.query(AppNotification).all()
    assert {(n.recipient_user_id, n.notification_type) for n in notices} == {(users[1].id, 'annotation_project_chat_mention'), (extra.id, 'annotation_project_chat')}
    second = service.send_message(db, project.id, users[0], Payload(content='下一条', client_message_id=uuid4()))
    read(project.id, ReadRequest(message_id=first.id), db, extra)
    assert db.query(AppNotification).filter_by(recipient_user_id=extra.id, is_read=False).count() == 1
    service.recall_message(db, project.id, second.id, users[0])
    assert db.query(AppNotification).filter_by(recipient_user_id=extra.id, is_read=False).count() == 0


def test_mention_new_member_receives_live_message_target_and_immediate_broadcast(notify_env, monkeypatch):
    from annotation_chat_service import send_message
    from chat_access_service import member_ids
    from models import AnnotationChatMember, AppNotification
    from routers.chat_sessions import mention_target
    from schemas import AnnotationProjectChatMessageCreate as Payload
    from test_chat_participant_access import project

    monkeypatch.setenv('CHAT_METADATA_CACHE_TTL_SECONDS', '30')
    db, (owner, recipient, outsider) = notify_env
    row = project(db, owner)
    db.add(AnnotationChatMember(project_id=row.id, user_id=owner.id, following=True, last_read_sequence=0))
    db.commit()
    assert member_ids(db, 'annotation', row.id) == {owner.id}
    broadcasts = []
    monkeypatch.setattr('project_chat_crud.broadcast_to_users',
                        lambda ids, event: broadcasts.append((event['type'], set(ids))))
    first = send_message(db, row.id, owner, Payload(
        content='@member 请确认', mentioned_user_ids=[recipient.id], client_message_id=uuid4()))
    assert ('chat_message', {recipient.id}) in broadcasts
    assert ('chat_mention_changed', {recipient.id}) in broadcasts
    notice = db.query(AppNotification).filter_by(recipient_user_id=recipient.id).one()
    assert mention_target(notice.id, db, recipient)['message_id'] == first.id
    second = send_message(db, row.id, owner, Payload(content='@所有人 再确认', mention_all=True, client_message_id=uuid4()))
    assert [person.mentioned_user_id for person in second.mentions] == [recipient.id]
    assert db.query(AppNotification).filter_by(
        recipient_user_id=recipient.id, notification_type='annotation_project_chat_mention', is_read=False).count() == 2
    assert db.get(AnnotationChatMember, (row.id, outsider.id)) is None


def test_notify_discussion_members_read_and_recall(notify_env, monkeypatch):
    db, users = notify_env
    from models import AppNotification
    from routers.discussion_chat import MessageCreate, PreferenceWrite, recall
    import discussion_chat_service as service
    room = setup_discussion(db, users)
    broadcasts = []
    monkeypatch.setattr(service, 'publish', publish_discussion)
    monkeypatch.setattr(service, 'broadcast_to_users', lambda ids, event: broadcasts.append((set(ids), event)))
    payload = MessageCreate(content='普通讨论', client_message_id=uuid4())
    first = service.send(db, users[0], room, payload)
    service.send(db, users[0], room, payload)
    assert broadcasts == [({users[0].id, users[1].id}, {
        'type': 'chat_sessions_changed', 'projectType': 'discussion',
        'projectId': str(room), 'membersChanged': False, 'kind': 'message',
        'messageId': str(first['id']),
        'message': {**first, 'can_recall': False, 'can_edit': False, 'is_favorited': False, 'is_acknowledged': False},
    })]
    notice = db.query(AppNotification).one()
    assert notice.notification_type == 'discussion_chat' and notice.recipient_user_id == users[1].id
    service.preferences(db, users[1], room, PreferenceWrite(pinned=True))
    assert broadcasts[-1] == ({users[1].id}, {
        'type': 'chat_sessions_changed', 'projectType': 'discussion',
        'projectId': str(room), 'membersChanged': False, 'kind': 'state',
    })
    assert not notice.is_read
    service.preferences(db, users[1], room, PreferenceWrite(read_message_id=int(first['id'])))
    assert notice.is_read
    second = service.send(db, users[0], room, MessageCreate(content='新消息', client_message_id=uuid4()))
    recall(room, int(second['id']), db, users[0])
    assert db.query(AppNotification).filter_by(is_read=False).count() == 0


def test_translation_mention_failure_and_retry_are_atomic(notify_env, monkeypatch):
    import project_chat_crud as service
    from models import (AppNotification, ChatMentionNotificationTarget, ChatProjectEnabled,
                        ChatProjectMemberPref, ChatProjectMention, ChatProjectMessage, TranslationProject)
    from routers.chat_sessions import mention_target

    db, (sender, recipient, _) = notify_env
    row = TranslationProject(id=uuid4(), order_no='TP-RETRY', project_name='提醒重试', created_by=sender.id)
    db.add(row)
    db.flush()
    db.add(ChatProjectEnabled(id=uuid4(), project_id=row.id, enabled=True, enabled_by=sender.id))
    db.add(ChatProjectMemberPref(project_id=row.id, user_id=sender.id, last_read_sequence=0))
    db.commit()
    events = []
    event.listen(db, 'after_commit', lambda session: events.append('commit'))
    monkeypatch.setattr(service, 'dispatch_personal_message',
                        lambda uid, event: events.append((uid, event['notification']['notification_type'])))
    monkeypatch.setattr(service, 'broadcast_to_users', lambda ids, event: events.append(event['type']))
    request_id = uuid4()

    def send(**options):
        return service.create_project_chat_message(db, row.id, sender, content='@member 请确认',
            mentioned_user_ids=[recipient.id], client_message_id=request_id, **options)

    def fail_target(*args, **kwargs):
        raise RuntimeError('模拟通知目标保存失败')

    with monkeypatch.context() as patch:
        patch.setattr('chat_notification_target.link_notifications', fail_target)
        with pytest.raises(RuntimeError, match='通知目标保存失败'):
            send()
    db.rollback()
    assert not events
    assert db.get(ChatProjectMemberPref, (row.id, recipient.id)) is None
    for model in (ChatProjectMessage, ChatProjectMention, AppNotification, ChatMentionNotificationTarget):
        assert db.query(model).count() == 0

    # 外层事务自行控制的任务交接不提交，也不推送。
    send(commit=False, notify=False)
    assert db.query(AppNotification).count() == 0 and not events
    db.rollback()

    sent = send()
    assert send().id == sent.id
    assert events == ['commit', (recipient.id, 'project_chat_mention'), 'chat_mention_changed', 'chat_message']
    assert db.query(ChatProjectMessage).count() == db.query(ChatProjectMention).count() == 1
    notice = db.query(AppNotification).one()
    assert notice.related_project_type == 'translation'
    assert notice.related_project_id == notice.related_entity_id == row.id
    assert mention_target(notice.id, db, recipient)['message_id'] == sent.id


def test_notify_translation_all_members_not_only_default(notify_env, monkeypatch):
    db, users = notify_env
    from models import AppNotification, TranslationProject, ChatProjectMemberPref, ChatProjectEnabled
    from project_chat_crud import create_project_chat_message
    from chat_message_notifications import settle_notifications
    import permission_service
    monkeypatch.setattr(permission_service, 'user_has_permission', lambda db, uid, code: True)
    row = TranslationProject(id=uuid4(), order_no='TP-NOTIFY', project_name='项目群提醒', created_by=users[0].id)
    db.add(row); db.flush()
    db.add(ChatProjectEnabled(id=uuid4(), project_id=row.id, enabled=True, enabled_by=users[0].id))
    db.add_all(ChatProjectMemberPref(project_id=row.id, user_id=u.id, last_read_sequence=0) for u in users[:2])
    db.commit()
    message = create_project_chat_message(db, row.id, users[0], content='新消息')
    notice = db.query(AppNotification).one()
    assert notice.notification_type == 'project_chat' and notice.recipient_user_id == users[1].id
    settle_notifications(db, 'translation', row.id, user_id=users[1].id, sequence=message.sequence_no)
    assert notice.is_read
