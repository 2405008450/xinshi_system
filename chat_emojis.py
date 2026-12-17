"""账号私有表情库。会话只保存短标记，读取和收藏重新验证原消息。"""
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import case, inspect
from sqlalchemy.orm import undefer

from chat_image_policy import IMAGE_TYPES, normalize_chat_image
from database import get_db
from discussion_chat_models import DiscussionMessage
from editor_screenshot_models import EditorScreenshot as Entry, EditorScreenshotBlob as Blob
from editor_screenshot_service import require_ready, store_blob
from models import AppUser, ChatProjectMessage
from routers.auth import get_current_user

router = APIRouter(prefix='/emojis', tags=['chat_emojis'])
ChatKind = Literal['discussion', 'direct', 'translation', 'annotation', 'project']
MAX_BYTES = 10 * 1024
LIMIT = 3
UPLOAD = 'emoji_upload'
SAVED = 'emoji_saved'
ARCHIVED = 'emoji_archived'
ACTIVE = (UPLOAD, SAVED)
BUILTINS = frozenset(json.loads(Path(__file__).with_name('chat_builtin_emojis.json').read_text('utf-8')))
MARKER = re.compile(r'\[表情#([A-Za-z0-9_-]{22})\]')


class CollectRequest(BaseModel):
    message_id: str = Field(min_length=1, max_length=40)
    chat_kind: ChatKind
    text: str = Field(min_length=1, max_length=128)


def _encode(uid):
    return urlsafe_b64encode(uid.bytes).decode('ascii').rstrip('=')


def _decode(value):
    if re.fullmatch(r'[A-Za-z0-9_-]{22}', value):
        uid = UUID(bytes=urlsafe_b64decode(value + '=='))
        if _encode(uid) == value:
            return uid
    raise HTTPException(404, '表情不存在')


def _marker(uid):
    return f'[表情#{_encode(uid)}]'


def _check_size(size):
    if size > MAX_BYTES:
        raise HTTPException(413, '单张表情不能超过 10 KB')
    if size <= 0:
        raise HTTPException(422, '表情内容为空')


def _item(entry, mime, size, builtin=None):
    return dict(id=_encode(entry.id), source='upload' if entry.retention_kind == UPLOAD else 'saved',
                text=builtin or _marker(entry.id), size=size, content_type=mime)


def _lock_library(db, user):
    # 与用户草稿一致，以账号行串行化计数和写入。SQLite 测试库没有行锁。
    conn = db.connection()
    if conn.dialect.name == 'sqlite' and not conn.connection.driver_connection.in_transaction:
        conn.exec_driver_sql('BEGIN IMMEDIATE')
    db.query(AppUser.id).filter_by(id=user.id).with_for_update().one()


def _add(db, user, kind, data, mime, builtin=None):
    _check_size(len(data))
    _lock_library(db, user)
    digest = sha256(data).hexdigest()
    active = db.query(Entry.retention_kind, Entry.blob_sha256).filter(
        Entry.uploaded_by == user.id, Entry.retention_kind.in_(ACTIVE)).all()
    if any(key == digest for _, key in active):
        raise HTTPException(409, '这张表情已在自定义表情中')
    if sum(source == kind for source, _ in active) >= LIMIT:
        action = '上传' if kind == UPLOAD else '收藏'
        raise HTTPException(409, f'最多可{action} {LIMIT} 张表情，请先移除一张')
    row = Entry(id=uuid4(), uploaded_by=user.id, retention_kind=kind, blob_sha256=store_blob(db, data, mime))
    db.add(row)
    result = _item(row, mime, len(data), builtin)
    db.commit()
    return result


def _message_sender(db, user, kind, message_id, text):
    """不信任客户端提供的发送人和会话类型，以原消息所属会话为准。"""
    from chat_message_interactions import message_ids, sender_id

    mid = message_ids(kind, [message_id])[0]
    if kind == 'discussion':
        if not 0 < mid < 2**63:
            raise HTTPException(400, '消息编号无效')
        message = db.get(DiscussionMessage, mid)
    else:
        message = db.get(ChatProjectMessage, mid)
    if not message or (kind != 'discussion' and message.message_type != 'user'):
        raise HTTPException(404, '消息不存在')
    if kind == 'discussion':
        actual, room = kind, message.room_id
    elif message.annotation_project_id:
        actual, room = 'annotation', message.annotation_project_id
    elif message.project_id:
        actual, room = 'translation', message.project_id
    else:
        actual, room = 'direct', message.direct_conversation_id
    if not room or (actual != kind and not (kind == 'project' and actual in ('translation', 'annotation'))):
        raise HTTPException(404, '会话类型不匹配')
    if actual == 'direct':
        from direct_chat_service import require_project
        require_project(db, room, user)
    else:
        from routers.chat_sessions import _require_participant_scope
        _require_participant_scope(db, user, actual, room)
    if message.recalled_at or text not in message.content:
        raise HTTPException(404, '消息不存在或不含该表情')
    sender = sender_id(message, actual)
    if sender is None:
        raise HTTPException(404, '表情发送人不存在')
    return sender


def _image(db, uid, owner, *, in_message):
    # 消息中必须是发送人本人的表情编号，复制别人的标记不能获得授权。
    kinds = (*ACTIVE, ARCHIVED) if in_message else ACTIVE
    blob = db.query(Blob).options(undefer(Blob.content)).join(Entry, Entry.blob_sha256 == Blob.sha256).filter(
        Entry.id == uid, Entry.uploaded_by == owner, Entry.retention_kind.in_(kinds),
        Blob.content_type.in_(IMAGE_TYPES.values())).first()
    if not blob:
        raise HTTPException(404, '表情不存在')
    _check_size(blob.byte_size)
    _check_size(len(blob.content))
    return blob


@router.get('')
def list_emojis(db=Depends(get_db), user=Depends(get_current_user)):
    require_ready(db)
    text = case((Blob.content_type == 'text/plain', Blob.content))
    rows = db.query(Entry, Blob.content_type, Blob.byte_size, text).join(Blob, Entry.blob_sha256 == Blob.sha256).filter(
        Entry.uploaded_by == user.id, Entry.retention_kind.in_(ACTIVE)
    ).order_by(Entry.created_at, Entry.id)
    return {'items': [_item(entry, mime, size, builtin.decode('utf-8') if builtin else None)
                      for entry, mime, size, builtin in rows]}


@router.post('', status_code=201)
def upload_emoji(file: UploadFile = File(...), db=Depends(get_db), user=Depends(get_current_user)):
    data = file.file.read(MAX_BYTES + 1)
    _check_size(len(data))
    try:
        # 核验真实格式、像素和每一帧，不将动图转成静态图。
        data, mime = normalize_chat_image(data, file.content_type)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    require_ready(db)
    return _add(db, user, UPLOAD, data, mime)


@router.post('/collect', status_code=201)
def collect_emoji(payload: CollectRequest, db=Depends(get_db), user=Depends(get_current_user)):
    match = MARKER.fullmatch(payload.text)
    if not match and payload.text not in BUILTINS:
        raise HTTPException(422, '请选择消息中的一张表情')
    require_ready(db)
    sender = _message_sender(db, user, payload.chat_kind, payload.message_id, payload.text)
    if sender == user.id:
        raise HTTPException(403, '只能收藏其他人发来的表情')
    if match:
        blob = _image(db, _decode(match[1]), sender, in_message=True)
        return _add(db, user, SAVED, blob.content, blob.content_type)
    return _add(db, user, SAVED, payload.text.encode('utf-8'), 'text/plain', payload.text)


@router.get('/{emoji_id}/image')
def get_image(emoji_id: str, chat_message_id: str | None = None, chat_kind: ChatKind = 'project',
              db=Depends(get_db), user=Depends(get_current_user)):
    uid = _decode(emoji_id)
    require_ready(db)
    owner = user.id
    if chat_message_id is not None:
        owner = _message_sender(db, user, chat_kind, chat_message_id, _marker(uid))
    blob = _image(db, uid, owner, in_message=chat_message_id is not None)
    return Response(blob.content, media_type=blob.content_type, headers={
        'Cache-Control': 'private, no-store', 'Vary': 'Authorization', 'X-Content-Type-Options': 'nosniff',
    })


def _used_in_chat(db, entry):
    marker = _marker(entry.id)
    for model, sender in ((ChatProjectMessage, ChatProjectMessage.sender_user_id),
                          (DiscussionMessage, DiscussionMessage.sender_id)):
        if not inspect(db.connection()).has_table(model.__tablename__):
            continue
        query = db.query(model.id).filter(sender == entry.uploaded_by, model.recalled_at.is_(None),
                                          model.content.contains(marker, autoescape=True))
        if model is ChatProjectMessage:
            query = query.filter(model.message_type == 'user')
        if query.first():
            return True
    return False


@router.delete('/{emoji_id}', status_code=204)
def remove_emoji(emoji_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    uid = _decode(emoji_id)
    require_ready(db)
    _lock_library(db, user)
    entry = db.query(Entry).filter(Entry.id == uid, Entry.uploaded_by == user.id,
                                   Entry.retention_kind.in_(ACTIVE)).first()
    if not entry:
        raise HTTPException(404, '表情不存在')
    # 内置表情的正文独立保存。只有实际发出的图片需要保留原引用。
    if db.get(Blob, entry.blob_sha256).content_type != 'text/plain' and _used_in_chat(db, entry):
        entry.retention_kind = ARCHIVED
    else:
        db.delete(entry)  # 公共 cleanup 仅清理已无任何引用的字节。
    db.commit()
    return Response(status_code=204)
