"""独立本机 PostgreSQL 验证；禁止连接业务数据库。"""
import os
from pathlib import Path
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session


@pytest.fixture
def environment(monkeypatch):
    url = os.getenv('CHAT_TEST_DATABASE_URL')
    if not url:
        pytest.skip('通过 tools/run_chat_phase_one_tests.py 创建隔离实例')
    parsed = make_url(url)
    assert parsed.host == '127.0.0.1' and parsed.username == 'chat_test' and parsed.database == 'postgres'
    monkeypatch.setenv('DATABASE_URL', url)
    import main
    from models import Base, AppUser, Role, RolePermission, UserRole
    import direct_chat_service as direct
    import annotation_chat_service as annotation
    import project_chat_crud
    monkeypatch.setattr(direct, 'broadcast_to_users', lambda *a, **k: None)
    monkeypatch.setattr(annotation, 'publish', lambda *a, **k: None)
    monkeypatch.setattr(annotation, 'notify_state', lambda *a, **k: None)
    monkeypatch.setattr(project_chat_crud, '_push_notifications', lambda *a, **k: None)
    schema = 'chat_' + uuid4().hex
    bootstrap = create_engine(url)
    with bootstrap.begin() as conn:
        conn.execute(text('CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public'))
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(url, connect_args={'options': f'-c search_path={schema},public -c timezone=Asia/Hong_Kong'})
    with engine.begin() as conn:
        conn.execute(text('CREATE SEQUENCE chat_message_sequence'))
    Base.metadata.create_all(engine, checkfirst=False)
    migration = (Path(__file__).resolve().parents[1] / 'data/migrations/20261010_chat_phase_one.sql').read_text(encoding='utf-8')
    with engine.begin() as conn:
        conn.execute(text(migration)); conn.execute(text(migration))
    db = Session(engine, expire_on_commit=False)
    users = [AppUser(username='chat-' + uuid4().hex, password_hash='disabled', full_name=f'聊天测试{i}', is_active=True) for i in range(4)]
    role = Role(role_name='chat-test-' + uuid4().hex[:10])
    db.add_all([*users, role]); db.flush()
    db.add(RolePermission(role_id=role.id, permission_code='projects:read'))
    db.add_all(UserRole(user_id=u.id, role_id=role.id) for u in users[:3]); db.commit()
    try:
        yield db, users, engine
    finally:
        main.app.dependency_overrides.clear()
        db.close(); engine.dispose()
        with bootstrap.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        bootstrap.dispose()


def send(db, cid, user, **kwargs):
    from direct_chat_service import send_message
    from schemas import AnnotationProjectChatMessageCreate
    return send_message(db, cid, user, AnnotationProjectChatMessageCreate(content='你好 https://example.org', **kwargs))


def test_session_directory_sql_count_does_not_grow_with_conversations(environment, monkeypatch):
    """置顶/星标与私聊会话列均为延迟列，逐行补查会让会话目录随会话数线性增长。"""
    db, users, engine = environment
    from sqlalchemy import event
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember
    import annotation_chat_service as annotation
    import direct_chat_service as service
    from routers.chat_sessions import sessions
    monkeypatch.setattr(annotation, 'can_view', lambda _db, user: bool(user and user.is_active))
    statements = []
    def count(*_args):
        statements.append(1)

    def add_conversations(total):
        for index in range(total):
            project = AnnotationProject(order_no='SQL-' + uuid4().hex[:12], project_name=f'计数项目{index}', project_types=[])
            db.add(project); db.flush()
            db.add(AnnotationChatMember(project_id=project.id, user_id=users[1].id, following=True,
                                        pinned=index % 2 == 0, starred=True, last_read_sequence=0))
            db.commit()
        peers = [users[0], users[2], users[3]]
        for peer in peers[:total]:
            cid = service.open_conversation(db, peer, users[1].id)['id']
            send(db, cid, peer)

    def measured():
        db.expire_all()
        statements.clear()
        event.listen(engine, 'before_cursor_execute', count)
        try:
            data = sessions(db, users[1])
        finally:
            event.remove(engine, 'before_cursor_execute', count)
        return len(statements), data

    add_conversations(1)
    small, _ = measured()
    add_conversations(3)
    large, data = measured()
    assert large == small, f'会话目录 SQL 条数随会话数增长：{small} -> {large}'
    annotation_rows = [row for row in data['items'] if row['kind'] == 'annotation']
    direct_rows = [row for row in data['items'] if row['kind'] == 'direct']
    assert len(annotation_rows) == 4 and all(row['starred'] for row in annotation_rows)
    assert sorted(row['pinned'] for row in annotation_rows) == [False, True, True, True]
    assert len(direct_rows) == 3 and all(row['last_message'] for row in direct_rows)


def test_scoped_directory_keeps_personal_mention_count_after_read(environment):
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember
    from routers.chat_sessions import PreferenceRequest, preferences, session_updates
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as annotation

    db, (author, reader, *_), _ = environment
    project = AnnotationProject(id=uuid4(), order_no='SCOPED-' + uuid4().hex[:8], project_name='增量目录')
    db.add(project)
    db.flush()
    db.add_all(AnnotationChatMember(project_id=project.id, user_id=user.id, following=True, last_read_sequence=0)
               for user in (author, reader))
    db.commit()
    message = annotation.send_message(db, project.id, author, AnnotationProjectChatMessageCreate(
        content='请确认', mentioned_user_ids=[reader.id]))
    key = f'annotation:{project.id}'
    first = session_updates(db, reader, keys=key)
    assert first['mention_session_counts'] == [{'key': key, 'count': 1}]
    assert first['items'][0]['mention_unread'] == 1
    preferences('annotation', project.id, PreferenceRequest(read_message_id=message.id, pinned=True), db, reader)
    updated = session_updates(db, reader, keys=key)
    assert updated['mention_session_counts'] == first['mention_session_counts']
    assert updated['items'][0]['mention_unread'] == 0
    assert updated['items'][0]['pinned'] is True


def test_pair_idempotency_concurrency_and_member_access(environment):
    db, users, engine = environment
    import direct_chat_service as service
    from models import ChatDirectConversation, ChatDirectMember
    def opened(pair):
        with Session(engine) as session:
            return service.open_conversation(session, session.get(type(users[0]), pair[0]), pair[1])['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(opened, [(users[0].id, users[1].id), (users[1].id, users[0].id)]))
    assert ids[0] == ids[1]
    assert db.query(ChatDirectConversation).count() == 1 and db.query(ChatDirectMember).count() == 2
    with pytest.raises(HTTPException):
        service.require_project(db, ids[0], users[2])
    with pytest.raises(HTTPException):
        service.open_conversation(db, users[0], users[0].id)
    users[2].is_active = False; db.commit()
    with pytest.raises(HTTPException):
        service.open_conversation(db, users[0], users[2].id)
    # 无项目权限的启用用户可以私聊。
    assert service.open_conversation(db, users[0], users[3].id)['id']


def test_lifecycle_reply_attachment_read_history_and_preferences(environment):
    db, users, engine = environment
    import direct_chat_service as service
    from models import ChatProjectAttachment, ChatProjectMessageFavorite
    from routers.direct_chat import timeline, read, ReadRequest, history
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    cid = service.open_conversation(db, users[0], users[1].id)['id']
    other = service.open_conversation(db, users[0], users[2].id)['id']
    attachment = ChatProjectAttachment(uploaded_by=users[0].id, direct_conversation_id=cid,
        original_name='测试.txt', storage_name=uuid4().hex, content_type='text/plain', file_size=5)
    db.add(attachment); db.commit()
    first = send(db, cid, users[0], client_message_id=uuid4(), attachment_ids=[attachment.id])
    retry = send(db, cid, users[0], client_message_id=first.client_message_id, attachment_ids=[attachment.id])
    assert first.id == retry.id
    reply = send(db, cid, users[1], reply_to_message_id=first.id)
    for action in (lambda: send(db, other, users[0], reply_to_message_id=first.id),
                   lambda: send(db, other, users[0], attachment_ids=[attachment.id]),
                   lambda: service.authorize_attachment(db, attachment.id, users[2]),
                   lambda: send(db, cid, users[0], mentioned_user_ids=[users[1].id])):
        with pytest.raises(HTTPException): action()
    rows = timeline(cid, limit=1, db=db, user=users[1])['items']
    assert rows[0]['id'] == reply.id and rows[0]['created_at'].utcoffset() == timedelta(hours=8)
    assert timeline(cid, before=reply.sequence_no, limit=1, db=db, user=users[1])['items'][0]['id'] == first.id
    assert history(cid, kind='all', limit=30, db=db, user=users[1])['items'][0]['message_id'] == reply.id
    assert history(cid, kind='file', limit=30, db=db, user=users[1])['items'][0]['attachment']['id'] == attachment.id
    assert sessions(db, users[1])['total'] == 1
    read(cid, ReadRequest(message_id=reply.id), db, users[1]); read(cid, ReadRequest(message_id=first.id), db, users[1])
    assert sessions(db, users[1])['total'] == 0
    preferences('direct', cid, PreferenceRequest(pinned=True, starred=True), db, users[1])
    row = sessions(db, users[1])['items'][0]
    assert row['pinned'] and row['starred'] and not sessions(db, users[0])['items'][0]['pinned']
    db.add(ChatProjectMessageFavorite(message_id=first.id, user_id=users[1].id)); db.commit()
    with pytest.raises(HTTPException): service.recall_message(db, cid, first.id, users[1])
    service.recall_message(db, cid, first.id, users[0])
    data = service.serialize_many(db, [first, reply], users[1])
    assert not data[0]['content'] and not data[0]['attachments'] and not data[0]['is_favorited']
    assert data[1]['reply']['recalled']
    with pytest.raises(HTTPException): service.authorize_attachment(db, attachment.id, users[0])
    assert service.recall_message(db, cid, first.id, users[0]).id == first.id


def test_annotation_mentions_translation_and_api_security(environment, monkeypatch, tmp_path):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import TranslationProject, AnnotationChatMember, ChatProjectMessage, ChatProjectMention
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    import annotation_chat_service as annotation
    import direct_chat_service as direct
    from database import get_db
    from routers.auth import get_current_user
    import main
    from routers import project_chat
    monkeypatch.setattr(project_chat, 'get_chat_upload_dir', lambda: tmp_path)
    monkeypatch.setenv('CHAT_ATTACHMENT_REMOTE_URL', '')
    project = AnnotationProject(order_no='CHAT-' + uuid4().hex[:20], project_name='提醒测试', project_types=[], created_by=users[0].id)
    translation = TranslationProject(order_no='TP-' + uuid4().hex[:20], project_name='笔译测试', created_by=users[0].id)
    db.add_all([project, translation]); db.commit()
    annotation.add_member(db, project.id, users[1].id, baseline=0); db.commit()
    message = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(content='@聊天测试1 请确认', mentioned_user_ids=[users[1].id]))
    rows = sessions(db, users[1])['items']
    group = next(r for r in rows if r['kind'] == 'annotation')
    assert group['mention_unread'] == 1 and group['mention_message_ids'] == [message.id]
    preferences('annotation', project.id, PreferenceRequest(mark_read=True), db, users[1])
    assert next(r for r in sessions(db, users[1])['items'] if r['kind'] == 'annotation')['mention_unread'] == 0
    preferences('translation', translation.id, PreferenceRequest(starred=True), db, users[1])
    assert next(r for r in sessions(db, users[1])['items'] if r['kind'] == 'translation')['starred']
    cid = direct.open_conversation(db, users[0], users[1].id)['id']
    dm = send(db, cid, users[0])
    main.app.dependency_overrides[get_db] = lambda: db
    actor = [users[1]]
    main.app.dependency_overrides[get_current_user] = lambda: actor[0]
    client = TestClient(main.app)
    assert client.get(f'/chat/direct/{cid}/timeline').status_code == 200
    assert client.put(f'/project-chat/messages/{dm.id}/favorite').status_code == 200
    assert client.put(f'/project-chat/messages/{dm.id}/acknowledgement').status_code == 200
    actor[0] = users[2]
    assert client.get(f'/chat/direct/{cid}/timeline').status_code == 404
    assert client.put(f'/project-chat/messages/{dm.id}/favorite').status_code == 404
    assert client.put(f'/project-chat/messages/{dm.id}/acknowledgement').status_code == 404
    actor[0] = users[0]
    uploaded = client.post(f'/chat/direct/{cid}/files', files={'file': ('测试.txt', b'test', 'text/plain')})
    assert uploaded.status_code == 201, uploaded.text
    fid = uploaded.json()['id']
    send(db, cid, users[0], attachment_ids=[fid])
    actor[0] = users[1]
    assert client.get(f'/chat/direct/{cid}/files/{fid}').content == b'test'
    actor[0] = users[2]
    assert client.get(f'/project-chat/attachments/{fid}').status_code == 404


def remove_phase_one_columns(db, engine):
    from chat_schema import _ready
    db.close()
    with engine.begin() as conn:
        conn.execute(text('ALTER TABLE chat_project_message DROP COLUMN direct_conversation_id CASCADE'))
        conn.execute(text('ALTER TABLE chat_project_attachment DROP COLUMN direct_conversation_id CASCADE'))
        conn.execute(text('ALTER TABLE annotation_chat_member DROP COLUMN pinned, DROP COLUMN starred'))
        conn.execute(text('DROP TABLE chat_mention_notification_target'))
    _ready.cache_clear()


def test_legacy_schema_remains_usable_before_migration(environment):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import ChatProjectAttachment
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import sessions
    import annotation_chat_service as annotation
    remove_phase_one_columns(db, engine)
    project = AnnotationProject(order_no='OLD-' + uuid4().hex[:20], project_name='旧群兼容', project_types=[])
    db.add(project); db.commit()
    message = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(content='旧结构仍可发消息'))
    assert annotation.serialize_many(db, [message], users[1])[0]['content'] == '旧结构仍可发消息'
    attachment = ChatProjectAttachment(uploaded_by=users[0].id, annotation_project_id=project.id,
        original_name='旧文件.txt', storage_name=uuid4().hex, content_type='text/plain', file_size=4)
    db.add(attachment); db.commit()
    assert annotation.authorize_attachment(db, attachment.id, users[0]).id == attachment.id
    assert not sessions(db, users[0])['phase_one_enabled']


@pytest.mark.parametrize('migrated', [False, True])
@pytest.mark.parametrize('following', [False, True])
def test_session_mention_preview_and_read_state_in_both_schemas(environment, migrated, following):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    import annotation_chat_service as annotation
    if not migrated:
        remove_phase_one_columns(db, engine)
    project = AnnotationProject(order_no='PREVIEW-' + uuid4().hex[:16], project_name='列表提及预览', project_types=[])
    db.add(project); db.commit()
    member = annotation.add_member(db, project.id, users[1].id, following=following, baseline=0)
    member.explicit_unfollow = not following; db.commit()
    message = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(
        content='@聊天测试1 请确认列表提醒', mentioned_user_ids=[users[1].id]))
    data = sessions(db, users[1])
    row = next(r for r in data['items'] if r['project_id'] == project.id)
    assert data['phase_one_enabled'] is migrated and data['mention_total'] == 1
    assert row['unread'] == row['mention_unread'] == 1 and row['mention_message_ids'] == [message.id]
    assert row['last_message']['preview'] == message.content and row['last_message']['mentions_me']
    assert row['last_message']['created_at'].utcoffset() == timedelta(hours=8)
    assert row['following'] is following
    preferences('annotation', project.id, PreferenceRequest(mark_read=True), db, users[1])
    data = sessions(db, users[1])
    assert data['mention_total'] == data['total'] == 0
    assert db.get(AnnotationChatMember, (project.id, users[1].id)).following is following
    if following:
        row = next(r for r in data['items'] if r['project_id'] == project.id)
        assert row['mention_unread'] == 0 and row['last_message']['mentions_me']
        annotation.recall_message(db, project.id, message.id, users[0])
        row = next(r for r in sessions(db, users[1])['items'] if r['project_id'] == project.id)
        assert not row['last_message']['mentions_me'] and '撤回' in row['last_message']['preview']
    else:
        assert not any(r['project_id'] == project.id for r in data['items'])


@pytest.mark.parametrize('migrated', [False, True])
def test_mention_history_preserves_read_unfollowed_and_older_messages(environment, migrated):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import AnnotationChatMember
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    from chat_mention_history import list_mentions
    import annotation_chat_service as annotation
    if not migrated:
        remove_phase_one_columns(db, engine)
    project = AnnotationProject(order_no='MENTION-' + uuid4().hex[:12], project_name='历史提及群', project_types=[])
    db.add(project); db.commit()
    member = annotation.add_member(db, project.id, users[1].id, following=False, baseline=0)
    member.explicit_unfollow = True; db.commit()
    first = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(
        content='@聊天测试1 需要确认旧消息', mentioned_user_ids=[users[1].id]))
    second = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(
        content='@聊天测试1 需要确认新消息', mentioned_user_ids=[users[1].id, users[2].id]))
    annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(content='普通末条消息'))
    data = list_mentions(db, users[1], limit=1)
    assert data['total'] == 2 and data['has_more']
    assert data['items'][0]['message_id'] == second.id and data['items'][0]['unread']
    assert data['items'][0]['created_at'].utcoffset() == timedelta(hours=8)
    older = list_mentions(db, users[1], before=data['next_before'], limit=1)
    assert older['total'] == 2 and not older['has_more']
    assert older['items'][0]['message_id'] == first.id
    # 新消息到达不能使第二页重复；翻页计数始终包含同一筛选下的全部历史。
    third = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(
        content='@聊天测试1 分页期间新消息', mentioned_user_ids=[users[1].id]))
    assert list_mentions(db, users[1], before=data['next_before'], limit=1)['items'][0]['message_id'] == first.id
    preferences('annotation', project.id, PreferenceRequest(mark_read=True), db, users[1])
    rows = list_mentions(db, users[1])
    assert rows['total'] == 3 and not any(row['unread'] for row in rows['items'])
    assert sessions(db, users[1])['mention_history_total'] == 3
    assert sessions(db, users[1])['mention_total'] == 0
    assert not db.get(AnnotationChatMember, (project.id, users[1].id)).following
    assert not any(row['project_id'] == project.id for row in sessions(db, users[1])['items'])
    assert list_mentions(db, users[2])['total'] == 1
    assert list_mentions(db, users[3])['total'] == 0
    assert list_mentions(db, users[0])['total'] == 0
    for keyword in ('历史提及群', project.order_no, '聊天测试0', '需要确认旧消息'):
        assert list_mentions(db, users[1], keyword=keyword)['total'] >= 1
    assert list_mentions(db, users[1], keyword='%')['total'] == 0
    assert list_mentions(db, users[1], keyword='_')['total'] == 0
    annotation.recall_message(db, project.id, third.id, users[0])
    assert list_mentions(db, users[1])['total'] == 2


def test_mention_history_translation_permissions_disabled_groups_and_api(environment):
    db, users, engine = environment
    from models import TranslationProject, ChatProjectMessage, ChatProjectMention, ChatProjectEnabled, UserRole
    from chat_mention_history import list_mentions
    from database import get_db
    from routers.auth import get_current_user
    import main
    projects = [TranslationProject(order_no='MH-' + uuid4().hex[:12], project_name=name) for name in ('启用群', '关闭群')]
    db.add_all(projects); db.flush()
    db.add_all(ChatProjectEnabled(project_id=p.id, enabled=i == 0) for i, p in enumerate(projects))
    for project in projects:
        message = ChatProjectMessage(project_id=project.id, sender_user_id=users[0].id,
                                     sender_name='测试发件人', content='请确认笔译附件', message_type='user')
        db.add(message); db.flush()
        db.add(ChatProjectMention(message_id=message.id, mentioned_user_id=users[1].id, mentioned_user_name='聊天测试1'))
    db.commit()
    result = list_mentions(db, users[1])
    assert result['total'] == 1 and result['items'][0]['project_type'] == 'translation'
    assert result['items'][0]['project_id'] == projects[0].id
    assert result['items'][0]['preview'] == '请确认笔译附件'  # 身份关联优先于正文中是否出现 @名字。
    main.app.dependency_overrides[get_db] = lambda: db
    actor = [users[1]]
    main.app.dependency_overrides[get_current_user] = lambda: actor[0]
    client = TestClient(main.app)
    response = client.get('/chat/mentions', params={'limit': 1})
    assert response.status_code == 200, response.text
    assert response.json()['total'] == 1
    assert response.json()['items'][0]['created_at'].endswith('+08:00')
    assert client.get('/chat/mentions', params={'before': 0}).status_code == 422
    assert client.get('/chat/mentions', params={'limit': 101}).status_code == 422
    actor[0] = users[2]
    assert client.get('/chat/mentions').json()['total'] == 0
    db.query(UserRole).filter_by(user_id=users[1].id).delete(); db.commit()
    assert list_mentions(db, users[1])['total'] == 0


@pytest.mark.parametrize('migrated', [False, True])
def test_annotation_status_mentions_filter_count_pagination_and_current_state(environment, migrated):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import ChatProjectMessage, ChatProjectMention, ChatProjectEnabled, TranslationProject
    from chat_mention_history import list_mentions
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    from schemas import AnnotationProjectChatMessageCreate
    import annotation_chat_service as annotation
    if not migrated:
        remove_phase_one_columns(db, engine)
    projects = [AnnotationProject(order_no='STATUS-' + uuid4().hex[:12], project_name=name,
                                 project_types=[], project_status=status)
                for name, status in [('试标项目', 'trial_in_progress'), ('反馈项目', 'client_feedback'), ('暂停项目', 'paused')]]
    db.add_all(projects); db.commit()
    messages = []
    for project in projects:
        annotation.add_member(db, project.id, users[1].id, baseline=0); db.commit()
        for content in ('需要确认', '确认附件', '其他消息'):
            messages.append(annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(
                content=content, mentioned_user_ids=[users[1].id])))
    translation = TranslationProject(order_no='STATUS-TP-' + uuid4().hex[:12], project_name='笔译项目')
    db.add(translation); db.flush()
    db.add(ChatProjectEnabled(project_id=translation.id, enabled=True))
    message = ChatProjectMessage(project_id=translation.id, sender_user_id=users[0].id,
                                 sender_name='发件人', content='需要确认', message_type='user')
    db.add(message); db.flush()
    db.add(ChatProjectMention(message_id=message.id, mentioned_user_id=users[1].id, mentioned_user_name='聊天测试1'))
    db.commit()
    filters = dict(project_type='annotation', project_status='trial_in_progress', keyword='确认', limit=1)
    first = list_mentions(db, users[1], **filters)
    assert first['total'] == 2 and first['has_more']
    assert first['items'][0]['message_id'] == messages[1].id
    second = list_mentions(db, users[1], before=first['next_before'], **filters)
    assert second['total'] == 2 and not second['has_more']
    assert second['items'][0]['message_id'] == messages[0].id
    assert list_mentions(db, users[1], project_type='annotation')['total'] == 9
    assert list_mentions(db, users[1], project_type='translation')['total'] == 1
    assert list_mentions(db, users[1])['total'] == 10
    assert list_mentions(db, users[1], project_status='paused')['total'] == 3
    assert list_mentions(db, users[1], project_status='trial_preparation')['total'] == 0
    assert list_mentions(db, users[2], **filters)['total'] == 0
    assert list_mentions(db, users[3], **filters)['total'] == 0
    preferences('annotation', projects[0].id, PreferenceRequest(mark_read=True), db, users[1])
    read = list_mentions(db, users[1], **filters)
    assert read['total'] == 2 and not read['items'][0]['unread']
    group = next(row for row in sessions(db, users[1])['items'] if row['project_id'] == projects[0].id)
    assert group['project_status'] == 'trial_in_progress' and group['mention_unread'] == 0
    projects[0].project_status = 'client_feedback'; db.commit()
    assert list_mentions(db, users[1], **filters)['total'] == 0
    assert list_mentions(db, users[1], project_status='client_feedback')['total'] == 6
    assert next(row for row in sessions(db, users[1])['items'] if row['project_id'] == projects[0].id)['project_status'] == 'client_feedback'
    annotation.recall_message(db, projects[0].id, messages[0].id, users[0])
    assert list_mentions(db, users[1], project_status='client_feedback')['total'] == 5


@pytest.mark.parametrize('migrated', [False, True])
def test_annotation_mention_counts_do_not_expand_session_directory(environment, migrated):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import sessions, preferences, PreferenceRequest
    from chat_mention_history import annotation_mention_counts
    import annotation_chat_service as annotation
    if not migrated:
        remove_phase_one_columns(db, engine)
    projects = [AnnotationProject(order_no='SUBSET-' + uuid4().hex[:12], project_name=f'项目{i}', project_types=[]) for i in range(5)]
    db.add_all(projects); db.commit()
    for i, project in enumerate(projects):
        member = annotation.add_member(db, project.id, users[1].id, following=i < 4, baseline=0)
        if i == 4:
            member.explicit_unfollow = True
    db.commit()
    sent = []
    # 两个目录内项目有多条提及，另一个已退订项目也有历史提及。
    for i, count in [(0, 3), (1, 2), (4, 1)]:
        for _ in range(count):
            sent.append(annotation.send_message(db, projects[i].id, users[0], AnnotationProjectChatMessageCreate(
                content='请确认', mentioned_user_ids=[users[1].id])))
        preferences('annotation', projects[i].id, PreferenceRequest(mark_read=True), db, users[1])
        annotation.send_message(db, projects[i].id, users[0], AnnotationProjectChatMessageCreate(content='后续普通消息'))
    data = sessions(db, users[1])
    directory = {row['project_id'] for row in data['items'] if row['kind'] == 'annotation'}
    counts = {row['project_id']: row['count'] for row in data['annotation_mention_counts']}
    assert directory == {p.id for p in projects[:4]}
    assert directory.intersection(counts) == {projects[0].id, projects[1].id}
    assert counts == {projects[0].id: 3, projects[1].id: 2, projects[4].id: 1}
    assert data['mention_history_total'] == 6 and data['mention_total'] == 0
    annotation.recall_message(db, projects[0].id, sent[0].id, users[0])
    assert {row['project_id']: row['count'] for row in annotation_mention_counts(db, users[1])}[projects[0].id] == 2
    assert annotation_mention_counts(db, users[2]) == []
    assert annotation_mention_counts(db, users[3]) == []


def test_mention_status_api_validation_and_filtering(environment):
    db, users, _engine = environment
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    from database import get_db
    from routers.auth import get_current_user
    import annotation_chat_service as annotation
    import main
    project = AnnotationProject(order_no='API-' + uuid4().hex[:12], project_name='接口筛选', project_types=[], project_status='paused')
    db.add(project); db.commit()
    annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(content='确认', mentioned_user_ids=[users[1].id]))
    main.app.dependency_overrides[get_db] = lambda: db
    main.app.dependency_overrides[get_current_user] = lambda: users[1]
    client = TestClient(main.app)
    response = client.get('/chat/mentions', params={'project_type': 'annotation', 'project_status': 'paused', 'keyword': '确认'})
    assert response.status_code == 200 and response.json()['total'] == 1
    scoped = {'project_type': 'annotation', 'project_id': str(project.id)}
    assert client.get('/chat/mentions', params=scoped).json()['total'] == 1
    assert client.get('/chat/mentions', params={**scoped, 'project_id': str(uuid4())}).json()['total'] == 0
    assert client.get('/chat/mentions', params={**scoped, 'project_type': 'translation'}).json()['total'] == 0
    assert client.get('/chat/mentions', params={'project_id': str(project.id)}).status_code == 422
    assert client.get('/chat/mentions', params={**scoped, 'project_id': 'invalid'}).status_code == 422
    assert client.get('/chat/mentions', params={'project_status': 'trial_in_progress'}).json()['total'] == 0
    for params in ({'project_status': 'unknown'}, {'project_type': 'direct'}, {'project_type': 'translation', 'project_status': 'paused'}):
        assert client.get('/chat/mentions', params=params).status_code == 422


@pytest.mark.parametrize('migrated', [True, False])
def test_project_mentions_pagination_read_and_scope(environment, migrated):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from models import ChatProjectMessage, ChatProjectMention
    from chat_mention_history import list_mentions
    import annotation_chat_service as annotation
    if not migrated:
        remove_phase_one_columns(db, engine)
    projects = [AnnotationProject(order_no='NAV-' + uuid4().hex[:12], project_name='定位项目', project_types=[]) for _ in range(2)]
    db.add_all(projects); db.flush()
    rows = []
    for index in range(56):
        row = ChatProjectMessage(annotation_project_id=projects[index == 55].id, sender_user_id=users[0].id,
                                 sender_name='发送人', content=f'提及 {index}', message_type='user')
        db.add(row); db.flush()
        db.add(ChatProjectMention(message_id=row.id, mentioned_user_id=users[1].id, mentioned_user_name=users[1].full_name)); rows.append(row)
    db.commit()
    params = dict(project_type='annotation', project_id=projects[0].id, limit=50)
    first = list_mentions(db, users[1], **params)
    assert first['total'] == 55 and len(first['items']) == 50 and first['has_more']
    second = list_mentions(db, users[1], before=first['next_before'], **params)
    assert second['total'] == 55 and len(second['items']) == 5 and not second['has_more']
    assert {item['message_id'] for item in first['items'] + second['items']} == {row.id for row in rows[:55]}
    assert list_mentions(db, users[1])['total'] == 56
    assert list_mentions(db, users[2], **params)['total'] == 0
    assert list_mentions(db, users[3], **params)['total'] == 0
    from routers.annotation_chat import read, ReadRequest
    read(projects[0].id, ReadRequest(message_id=rows[54].id), db, users[1])
    assert list_mentions(db, users[1], **params)['total'] == 55
    assert not any(item['unread'] for item in list_mentions(db, users[1], **params)['items'])
    annotation.recall_message(db, projects[0].id, rows[54].id, users[0])
    assert list_mentions(db, users[1], **params)['total'] == 54


def test_message_retry_concurrency_and_recall_deadline(environment):
    db, users, engine = environment
    import direct_chat_service as service
    from models import AppUser
    from chat_time import now
    cid = service.open_conversation(db, users[0], users[1].id)['id']
    key = uuid4()
    def worker(_):
        with Session(engine) as session:
            return send(session, cid, session.get(AppUser, users[0].id), client_message_id=key).id
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(worker, range(2)))
    assert ids[0] == ids[1] and service.message_query(db, cid).count() == 1
    message = service.message_query(db, cid).first()
    message.created_at = now().replace(tzinfo=None) - timedelta(hours=25); db.commit()
    with pytest.raises(HTTPException): service.recall_message(db, cid, message.id, users[0])


def test_exact_notification_target_and_foreign_read_are_rejected(environment):
    db, users, engine = environment
    import annotation_chat_service as annotation
    from annotation_models import AnnotationProject
    from models import AppNotification
    from schemas import AnnotationProjectChatMessageCreate
    from routers.chat_sessions import mention_target, preferences, PreferenceRequest
    project = AnnotationProject(order_no='MENTION-' + uuid4().hex[:18], project_name='精确通知', project_types=[])
    db.add(project); db.commit()
    payload = AnnotationProjectChatMessageCreate(content='@聊天测试1 第一条', mentioned_user_ids=[users[1].id])
    first = annotation.send_message(db, project.id, users[0], payload)
    second = annotation.send_message(db, project.id, users[0], payload)
    notifications = db.query(AppNotification).filter_by(recipient_user_id=users[1].id).order_by(AppNotification.created_at).all()
    assert [mention_target(n.id, db, users[1])['message_id'] for n in notifications] == [first.id, second.id]
    with pytest.raises(HTTPException): mention_target(notifications[0].id, db, users[2])
    import direct_chat_service as direct
    cid = direct.open_conversation(db, users[0], users[1].id)['id']
    with pytest.raises(HTTPException): preferences('direct', cid, PreferenceRequest(read_message_id=first.id), db, users[1])


def test_directory_users_departments_keyword_and_recent(environment):
    db, users, _engine = environment
    from datetime import timedelta
    from models import AppUser, ChatDirectConversation
    from routers.chat_sessions import users as list_users
    from chat_time import now
    import direct_chat_service as service

    me, peer, inactive, blank = users
    me.department = '项目部'
    peer.full_name = '张三'
    peer.department = 'DeptB'
    inactive.department = 'DeptB'
    inactive.is_active = False
    blank.full_name = '李四'
    blank.department = '   '
    alpha = [
        AppUser(username='dir-wang-' + uuid4().hex[:8], password_hash='disabled', full_name='王安', is_active=True, department='DeptA'),
        AppUser(username='dir-zhao-' + uuid4().hex[:8], password_hash='disabled', full_name='赵六', is_active=True, department='DeptA'),
    ]
    db.add_all(alpha)
    db.commit()

    limited = list_users(keyword='', limit=1, scope='search', db=db, user=me)
    assert len(limited['items']) == 1 and {'id', 'name', 'username', 'department'} <= limited['items'][0].keys()
    data = list_users(keyword='', limit=1, scope='directory', db=db, user=me)
    assert [item['name'] for item in data['items']] == ['王安', '赵六', '张三', '李四']
    assert [item['department'] for item in data['items']] == ['DeptA', 'DeptA', 'DeptB', None]
    assert me.id not in [item['id'] for item in data['items']]
    assert inactive.id not in [item['id'] for item in data['items']]
    assert data['self']['id'] == me.id and data['self']['department'] == '项目部'
    assert [item['id'] for item in list_users(keyword='deptb', limit=50, scope='search', db=db, user=me)['items']] == [peer.id]
    assert [item['name'] for item in list_users(keyword='王安', limit=50, scope='search', db=db, user=me)['items']] == ['王安']
    assert list_users(keyword='%', limit=50, scope='search', db=db, user=me)['items'] == []

    partners = [AppUser(username=f'dir-recent-{index}-' + uuid4().hex[:8], password_hash='disabled', full_name=f'最近{index}', is_active=True, department='Recent') for index in range(9)]
    outsider_left = AppUser(username='dir-left-' + uuid4().hex[:8], password_hash='disabled', full_name='外部甲', is_active=True)
    outsider_right = AppUser(username='dir-right-' + uuid4().hex[:8], password_hash='disabled', full_name='外部乙', is_active=True)
    quiet = AppUser(username='dir-quiet-' + uuid4().hex[:8], password_hash='disabled', full_name='无消息', is_active=True)
    db.add_all([*partners, outsider_left, outsider_right, quiet])
    db.commit()
    base = now()
    opened = []
    for index, person in enumerate(partners):
        conversation_id = service.open_conversation(db, me, person.id)['id']
        send(db, conversation_id, me)
        conversation = db.get(ChatDirectConversation, conversation_id)
        conversation.last_message_at = base + timedelta(minutes=index)
        opened.append((person, conversation))
    foreign_id = service.open_conversation(db, outsider_left, outsider_right.id)['id']
    send(db, foreign_id, outsider_left)
    service.open_conversation(db, me, quiet.id)
    db.commit()

    recent = list_users(keyword='', limit=50, scope='directory', db=db, user=me)['recent']
    assert [item['user_id'] for item in recent] == [person.id for person, _conversation in reversed(opened[1:])]
    assert opened[0][0].id not in [item['user_id'] for item in recent]
    assert quiet.id not in [item['user_id'] for item in recent]
    assert outsider_left.id not in [item['user_id'] for item in recent] and outsider_right.id not in [item['user_id'] for item in recent]
    matched = next(item for item in list_users(keyword='', limit=50, scope='directory', db=db, user=me)['items'] if item['id'] == opened[-1][0].id)
    assert matched['conversation_id'] == opened[-1][1].id
    opened[-1][0].is_active = False
    db.commit()
    after_disable = [item['user_id'] for item in list_users(keyword='', limit=50, scope='recent', db=db, user=me)['recent']]
    assert opened[-1][0].id not in after_disable
    assert after_disable[0] == opened[-2][0].id and opened[0][0].id in after_disable
    assert set(list_users(keyword='', limit=50, scope='recent', db=db, user=me)) == {'recent'}


def test_unfollowed_mention_still_appears_without_changing_follow_preference(environment):
    db, users, engine = environment
    from annotation_models import AnnotationProject
    from schemas import AnnotationProjectChatMessageCreate
    from models import AnnotationChatMember
    from routers.chat_sessions import sessions
    from routers.annotation_chat import read, ReadRequest
    import annotation_chat_service as annotation
    project = AnnotationProject(order_no='UNFOLLOW-' + uuid4().hex[:16], project_name='未关注提醒', project_types=[])
    db.add(project); db.commit()
    member = annotation.add_member(db, project.id, users[1].id, following=False, baseline=0)
    member.explicit_unfollow = True; db.commit()
    message = annotation.send_message(db, project.id, users[0], AnnotationProjectChatMessageCreate(content='@聊天测试1 请查看', mentioned_user_ids=[users[1].id]))
    row = next(r for r in sessions(db, users[1])['items'] if r['project_id'] == project.id)
    assert row['mention_unread'] == 1
    assert not db.get(AnnotationChatMember, (project.id, users[1].id)).following
    read(project.id, ReadRequest(message_id=message.id), db, users[1])
    assert not any(r['project_id'] == project.id for r in sessions(db, users[1])['items'])


def test_notification_channels_filter_before_pagination_and_read_independently(environment):
    db, users, _engine = environment
    from models import AppNotification
    from crud import get_notifications, count_unread_notifications, mark_all_notifications_read
    from notification_channels import CHAT_NOTIFICATION_TYPES
    from chat_time import now
    from database import get_db
    from routers.auth import get_current_user
    import main
    business = AppNotification(recipient_user_id=users[0].id, title='待接收交接', content='交接内容', notification_type='workflow_handover_pending', created_at=now().replace(tzinfo=None) - timedelta(hours=1))
    foreign = AppNotification(recipient_user_id=users[1].id, title='其他人的交接', content='隔离', notification_type='workflow_handover_pending')
    chats = [AppNotification(recipient_user_id=users[0].id, title=kind, content='聊天', notification_type=kind) for kind in CHAT_NOTIFICATION_TYPES]
    db.add_all([business, foreign, *chats]); db.commit()
    assert get_notifications(db, users[0].id, limit=1, channel='business') == [business]
    assert count_unread_notifications(db, users[0].id, 'business') == 1
    assert count_unread_notifications(db, users[0].id, 'chat') == len(chats)
    main.app.dependency_overrides[get_db] = lambda: db
    main.app.dependency_overrides[get_current_user] = lambda: users[0]
    client = TestClient(main.app)
    response = client.get('/notifications/', params={'channel': 'business', 'limit': 1})
    assert response.status_code == 200 and [row['id'] for row in response.json()] == [str(business.id)]
    assert client.get('/notifications/unread-count?channel=business').json() == {'count': 1}
    assert client.get('/notifications/?channel=invalid').status_code == 422
    assert client.post('/notifications/read-all?channel=business').json() == {'updated': 1}
    assert business.is_read and not foreign.is_read and all(not row.is_read for row in chats)
    assert count_unread_notifications(db, users[0].id, 'business') == 0
    assert count_unread_notifications(db, users[0].id, 'chat') == len(chats)
    assert mark_all_notifications_read(db, users[0].id, 'chat') == len(chats)
    assert count_unread_notifications(db, users[1].id) == 1


def test_chat_summary_does_not_count_workbench_handover_records(environment):
    db, users, _engine = environment
    from models import TranslationProject, ChatProjectMessage
    from routers.chat_sessions import summaries
    project = TranslationProject(order_no='NOTICE-' + uuid4().hex[:16], project_name='业务与聊天分离')
    db.add(project); db.flush()
    chat = ChatProjectMessage(project_id=project.id, sender_user_id=users[0].id, sender_name='用户甲', content='群聊消息', message_type='user')
    handover = ChatProjectMessage(project_id=project.id, sender_user_id=users[0].id, sender_name='用户甲', content='工作台交接记录', message_type='handover')
    db.add(chat); db.flush(); db.add(handover); db.commit()
    row = summaries(db, ChatProjectMessage.project_id, [project.id], {project.id: 0}, users[1].id)[project.id]
    assert row['unread'] == 1 and row['last_message']['id'] == chat.id
    row = summaries(db, ChatProjectMessage.project_id, [project.id], {project.id: chat.sequence_no}, users[1].id)[project.id]
    assert row['unread'] == 0
