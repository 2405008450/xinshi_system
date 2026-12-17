"""自定义表情的路由、配额和历史消息授权；仅使用隔离 SQLite。"""
from base64 import urlsafe_b64decode
from datetime import timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from test_chat_participant_access import environment


BASE = '/chat/emojis'


@pytest.fixture
def api(environment):
    from database import get_db
    from routers import chat_sessions, editor_screenshots
    from routers.auth import get_current_user

    db, users = environment
    app = FastAPI()
    app.include_router(chat_sessions.router)
    app.include_router(editor_screenshots.router)

    def session():
        try:
            yield db
        finally:
            db.rollback()

    app.dependency_overrides[get_db] = session
    with TestClient(app) as client:
        def login(user):
            app.dependency_overrides[get_current_user] = lambda: user
            return client
        yield login


def picture(color='blue', fmt='PNG'):
    out = BytesIO()
    image = Image.new('RGB', (6, 6), color)
    extra = {}
    if fmt == 'GIF':
        extra = dict(save_all=True, append_images=[Image.new('RGB', image.size, 'yellow')])
    image.save(out, fmt, **extra)
    return out.getvalue()


def upload(client, data, mime='image/png'):
    return client.post(BASE, files={'file': ('emoji', data, mime)})


def send(db, kind, sender, receiver, content):
    from chat_time import now
    from discussion_chat_models import DiscussionMember, DiscussionMessage
    from models import (AnnotationChatMember, ChatDirectConversation, ChatProjectMemberPref,
                        ChatProjectMessage)

    people = [sender.id, receiver.id]
    room = uuid4()
    if kind == 'discussion':
        db.add_all(DiscussionMember(room_id=room, user_id=uid) for uid in people)
        message = DiscussionMessage(room_id=room, sender_id=sender.id, sender_name=sender.username,
                                    client_message_id=uuid4(), content=content)
    else:
        if kind == 'direct':
            db.add(ChatDirectConversation(id=room, user_low_id=min(people), user_high_id=max(people)))
            scope = dict(direct_conversation_id=room)
        elif kind == 'translation':
            db.add_all(ChatProjectMemberPref(project_id=room, user_id=uid) for uid in people)
            scope = dict(project_id=room)
        else:
            db.add_all(AnnotationChatMember(project_id=room, user_id=uid) for uid in people)
            scope = dict(annotation_project_id=room)
        message = ChatProjectMessage(id=uuid4(), sender_user_id=sender.id, sender_name=sender.username,
                                     content=content, message_type='user', sequence_no=1, **scope)
    message.created_at = now() - timedelta(days=45)
    db.add(message)
    db.commit()
    return message


def test_private_upload_limit_and_screenshot_isolation(environment, api):
    import editor_screenshot_service as screenshots
    from editor_screenshot_models import EditorScreenshot, EditorScreenshotBlob

    db, (owner, member, _) = environment
    client = api(owner)
    png = picture().ljust(10240, b'\0')
    for invalid in (b'', b'<svg/>', picture()[:32], picture(fmt='JPEG')):
        assert upload(client, invalid).status_code == 422
    assert upload(client, png + b'x').status_code == 413
    result = upload(client, png)
    assert result.status_code == 201, result.text
    item = result.json()
    key = item['id']
    assert len(key) == 22
    assert item == dict(id=key, text=f'[表情#{key}]', source='upload', content_type='image/png', size=10240)
    assert client.get(BASE).json() == {'items': [item]}
    path = f'{BASE}/{key}'
    assert client.get(path + '/image').content == png
    assert upload(client, png).status_code == 409
    uid = UUID(bytes=urlsafe_b64decode(key + '=='))
    assert client.get(f'/editor-screenshots/{uid}').status_code == 403
    token, _ = screenshots.grant(db, member.id, [uid])
    assert not screenshots.permitted_ids(db, member.id, [uid], [token])
    screenshots.promote_business_references(db, [uid])
    db.commit()
    db.expire_all()
    assert db.get(EditorScreenshot, uid).retention_kind == 'emoji_upload'
    client = api(member)
    assert client.get(BASE).json() == {'items': []}
    assert client.get(path + '/image').status_code == 404
    assert client.delete(path).status_code == 404
    client = api(owner)
    for fmt in ['JPEG', 'GIF']:
        data = picture(fmt=fmt)
        row = upload(client, data, f'image/{fmt.lower()}').json()
        assert client.get(f"{BASE}/{row['id']}/image").content == data
    assert upload(client, picture(fmt='WEBP'), 'image/webp').status_code == 409
    assert client.delete(path).status_code == 204
    assert db.get(EditorScreenshot, uid) is None
    screenshots.cleanup(db)
    assert db.query(EditorScreenshotBlob).count() == 2
    assert upload(client, picture(fmt='WEBP'), 'image/webp').status_code == 201


@pytest.mark.parametrize('kind', ['direct', 'translation', 'annotation', 'discussion'])
def test_authorized_messages_and_independent_collections(environment, api, monkeypatch, kind):
    from chat_time import now
    from editor_screenshot_models import EditorScreenshotBlob
    import editor_screenshot_service as screenshots

    db, (owner, member, outsider) = environment
    data = picture()
    item = upload(api(owner), data).json()
    path = f"{BASE}/{item['id']}"
    message = send(db, kind, owner, member, '收到 ' + item['text'] + ' 谢谢')
    if kind == 'discussion':
        monkeypatch.setattr('discussion_chat_service.room_specs', lambda db, ids: [{'id': str(ids[0]), 'name': '测试'}])
    payload = dict(chat_kind=kind, message_id=str(message.id), text=item['text'])
    params = dict(chat_kind=kind, chat_message_id=str(message.id))
    assert api(owner).post(BASE + '/collect', json=payload).status_code == 403
    assert api(outsider).get(path + '/image', params=params).status_code == 404
    assert api(outsider).post(BASE + '/collect', json=payload).status_code == 404
    assert api(member).get(path + '/image', params=params).content == data
    if kind != 'discussion':
        result = api(member).get(path + '/image', params={**params, 'chat_kind': 'project'})
        assert result.status_code == (404 if kind == 'direct' else 200)
    # 删除后立刻释放名额，已发送的表情仍能在历史记录中查看和收藏。
    assert api(owner).delete(path).status_code == 204
    assert api(owner).get(BASE).json() == {'items': []}
    assert api(owner).get(path + '/image').status_code == 404
    screenshots.cleanup(db)
    assert api(member).get(path + '/image', params=params).content == data
    saved = api(member).post(BASE + '/collect', json=payload).json()
    assert saved['source'] == 'saved' and saved['id'] != item['id']
    assert saved['text'] == f"[表情#{saved['id']}]"
    assert api(member).post(BASE + '/collect', json=payload).status_code == 409
    assert upload(api(member), data).status_code == 409
    forwarded = send(db, 'direct', member, outsider, saved['text'] + item['text'])
    payload2 = dict(chat_kind='direct', message_id=str(forwarded.id), text=saved['text'])
    assert api(outsider).post(BASE + '/collect', json={**payload2, 'text': item['text']}).status_code == 404
    assert api(outsider).post(BASE + '/collect', json=payload2).status_code == 201
    assert db.query(EditorScreenshotBlob).count() == 1
    message.recalled_at = now()
    db.commit()
    assert api(member).get(path + '/image', params=params).status_code == 404
    assert api(member).post(BASE + '/collect', json=payload).status_code == 404
    assert api(member).get(f"{BASE}/{saved['id']}/image").content == data


def test_builtin_collection_is_independent_of_upload_quota(environment, api):
    from chat_emojis import BUILTINS
    db, (owner, member, _) = environment
    tokens = sorted(BUILTINS)
    message = send(db, 'annotation', owner, member, '测试 ' + ' '.join(tokens[:4]))
    client = api(member)

    def collect(token):
        payload = dict(chat_kind='annotation', message_id=str(message.id), text=token)
        return client.post(BASE + '/collect', json=payload)

    for color in ('green', 'red', 'yellow'):
        assert upload(client, picture(color)).status_code == 201
    assert collect('测试').status_code == 422
    assert collect(tokens[4]).status_code == 404
    assert collect(' '.join(tokens[:2])).status_code == 422
    for token in tokens[:3]:
        saved = collect(token).json()
        assert saved['text'] == token and saved['source'] == 'saved'
        assert saved['size'] == len(token.encode()) and saved['content_type'] == 'text/plain'
        assert client.get(f"{BASE}/{saved['id']}/image").status_code == 404
    assert collect(tokens[3]).status_code == 409
    assert len(client.get(BASE).json()['items']) == 6
    assert client.delete(f"{BASE}/{saved['id']}").status_code == 204
    assert collect(tokens[3]).status_code == 201


def test_collection_rechecks_byte_limit(environment, api):
    from editor_screenshot_models import EditorScreenshotBlob
    db, (owner, member, _) = environment
    item = upload(api(owner), picture()).json()
    message = send(db, 'direct', owner, member, item['text'])
    blob = db.query(EditorScreenshotBlob).one()
    blob.content = picture().ljust(10241, b'\0')
    db.commit()
    payload = dict(chat_kind='direct', message_id=str(message.id), text=item['text'])
    assert api(member).post(BASE + '/collect', json=payload).status_code == 413
    assert api(member).get(BASE).json() == {'items': []}


def test_concurrent_uploads_use_single_account_quota(environment, tmp_path):
    """不同请求各用一个连接，避免共享内存连接掩盖并发写入。"""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from chat_emojis import UPLOAD, _add
    from editor_screenshot_models import EditorScreenshot
    from models import AppUser

    db, (owner, _, _) = environment
    uid = owner.id
    engine = create_engine(f"sqlite:///{tmp_path / 'emojis.db'}")
    barrier = Barrier(5)

    def submit(color):
        with Session(engine) as session:
            account = session.get(AppUser, uid)
            data = picture(color)
            barrier.wait(timeout=10)
            try:
                _add(session, account, UPLOAD, data, 'image/png')
                return 201
            except HTTPException as error:
                return error.status_code

    try:
        with engine.connect() as destination:
            db.connection().connection.driver_connection.backup(destination.connection.driver_connection)
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = pool.map(submit, ['red', 'yellow', 'blue', 'green', 'black'])
            assert sorted(results) == [201, 201, 201, 409, 409]
        with Session(engine) as session:
            assert session.query(EditorScreenshot).filter_by(uploaded_by=uid).count() == 3
    finally:
        engine.dispose()
