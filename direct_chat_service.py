"""双方私聊：成员权限、并发幂等和附件隔离。管理员没有旁路访问权限。"""
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from models import (AppUser, ChatDirectConversation, ChatDirectMember, ChatProjectMessage,
                    ChatProjectAttachment, ChatProjectMessageAttachment, ChatProjectMessageFavorite,
                    ChatProjectMessageAcknowledgement)
from notification_ws import broadcast_to_users
from chat_time import now, api_time
import annotation_chat_service as group_service


def require_project(db, project_id, user, *, lock=False):
    query = db.query(ChatDirectConversation).filter(ChatDirectConversation.id == project_id)
    conversation = (query.with_for_update() if lock else query).first()
    if not user.is_active or not conversation or user.id not in (conversation.user_low_id, conversation.user_high_id):
        raise HTTPException(404, '会话不存在或不可访问')
    return conversation


def open_conversation(db, user, target_id):
    target = db.get(AppUser, target_id)
    if not user.is_active or not target or not target.is_active or target_id == user.id:
        raise HTTPException(400, '请选择其他启用的内部用户')
    low, high = sorted((user.id, target_id))
    db.execute(insert(ChatDirectConversation).values(user_low_id=low, user_high_id=high).on_conflict_do_nothing())
    conversation = db.query(ChatDirectConversation).filter_by(user_low_id=low, user_high_id=high).with_for_update().one()
    for uid in (low, high):
        db.execute(insert(ChatDirectMember).values(conversation_id=conversation.id, user_id=uid).on_conflict_do_nothing())
    db.get(ChatDirectMember, (conversation.id, user.id), populate_existing=True).hidden_at = None
    db.commit()
    publish(db, conversation.id, 'state')
    department = (target.department or '').strip()
    return {'id': conversation.id, 'title': target.full_name or target.username, 'subtitle': department, 'department': department or None}


def message_query(db, project_id):
    return db.query(ChatProjectMessage).options(selectinload(ChatProjectMessage.mentions),
        selectinload(ChatProjectMessage.acknowledgements),
        selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment)
    ).filter(ChatProjectMessage.direct_conversation_id == project_id)


def publish(db, project_id, kind='changed', message_id=None, recipients=None):
    if recipients is None:
        row = db.get(ChatDirectConversation, project_id)
        recipients = [uid for uid in (row.user_low_id, row.user_high_id) if db.get(AppUser, uid).is_active]
    broadcast_to_users(recipients, {'type': 'direct_chat_changed', 'projectId': str(project_id),
        'kind': kind, 'messageId': str(message_id) if message_id else None})


def serialize_many(db, rows, user):
    from routers.project_chat import _serialize_message
    from project_chat_crud import get_chat_message_favorite_times
    favorites = get_chat_message_favorite_times(db, [row.id for row in rows], user.id)
    reply_ids = {row.reply_to_message_id for row in rows if row.reply_to_message_id}
    replies = {row.id: row for row in db.query(ChatProjectMessage).filter(ChatProjectMessage.id.in_(reply_ids)).all()} if reply_ids else {}
    result = []
    for row in rows:
        data = _serialize_message(row, 'direct', favorites.get(row.id), user.id).model_dump()
        data.update(sequence_no=row.sequence_no, client_message_id=row.client_message_id,
            recalled_at=row.recalled_at, recall_label=row.recall_label,
            can_recall=group_service.can_recall(row, user.id),
            edited_at=None if row.recalled_at else row.edited_at,
            can_edit=group_service.can_edit(row, user.id), reply=None)
        reply = replies.get(row.reply_to_message_id)
        if reply and reply.direct_conversation_id == row.direct_conversation_id:
            data['reply'] = {'id': reply.id, 'sender_name': reply.sender_name,
                'content': reply.recall_label if reply.recalled_at else reply.content[:200] or '[附件]', 'recalled': bool(reply.recalled_at)}
        if row.recalled_at:
            data.update(content='', attachments=[], mentions=[], reply=None, content_json=None,
                acknowledgements=[], acknowledgement_count=0, is_acknowledged=False, is_favorited=False, favorited_at=None)
        result.append(api_time(data))
    return result


def send_message(db, project_id, user, payload):
    conversation = require_project(db, project_id, user, lock=True)
    other_id = conversation.user_high_id if user.id == conversation.user_low_id else conversation.user_low_id
    sender_id = user.id
    if not db.get(AppUser, other_id).is_active:
        raise HTTPException(400, '对方账号已停用')
    from chat_mention_recipients import resolve_mentions, department_metadata
    from chat_inline_mentions import complete_mentions
    explicit = complete_mentions(db, 'direct', project_id, user.id, payload.content,
        [*(payload.mentioned_user_ids or []), *([payload.mentioned_user_id] if payload.mentioned_user_id else [])],
        mention_all=getattr(payload,'mention_all',False))
    mentioned_ids = resolve_mentions(db, 'direct', project_id, user,
        explicit, getattr(payload,'mention_all',False),getattr(payload,'mention_managers',False),getattr(payload,'mention_departments',()))
    if payload.client_message_id:
        existing = message_query(db, project_id).filter_by(sender_user_id=user.id, client_message_id=payload.client_message_id).first()
        if existing:
            return existing
    reply = None
    if payload.reply_to_message_id:
        reply = message_query(db, project_id).filter_by(id=payload.reply_to_message_id).first()
        if not reply or reply.recalled_at:
            raise HTTPException(400, '引用消息不存在、已撤回或属于其他会话')
    ids = set(payload.attachment_ids)
    attachments = db.query(ChatProjectAttachment).filter(ChatProjectAttachment.id.in_(ids)).with_for_update().all() if ids else []
    if len(attachments) != len(ids) or any(a.uploaded_by != user.id or a.direct_conversation_id != project_id for a in attachments):
        raise HTTPException(400, '附件不属于当前用户或会话')
    if ids and db.query(ChatProjectMessageAttachment).filter(ChatProjectMessageAttachment.attachment_id.in_(ids)).first():
        raise HTTPException(400, '附件已经发送，请重新上传')
    stamp = now()
    from chat_text_format import validate_format
    formatted=validate_format(payload.content,getattr(payload,'content_json',None))
    message = ChatProjectMessage(content_json=formatted, direct_conversation_id=project_id, sender_user_id=user.id,
        sender_name=user.full_name or user.username, content=payload.content.strip(), message_type='user',
        created_at=stamp.replace(tzinfo=None), updated_at=stamp.replace(tzinfo=None),
        client_message_id=payload.client_message_id, reply_to_message_id=payload.reply_to_message_id, event_data={'mention_all':bool(getattr(payload,'mention_all',False)),'mention_managers':bool(getattr(payload,'mention_managers',False)),
        **department_metadata(getattr(payload,'mention_departments',()), explicit)})
    db.add(message); db.flush()
    if payload.topic_id:
        from chat_topic_service import set_message_topic
        set_message_topic(db, user, message, payload.topic_id)
    db.add_all(ChatProjectMessageAttachment(message_id=message.id, attachment_id=a.id) for a in attachments)
    from project_chat_crud import _create_chat_mentions, commit_chat_notifications
    from crud import create_notifications_for_users
    from chat_notification_target import link_notifications
    mentioned = _create_chat_mentions(db,message,user,mentioned_user_ids=mentioned_ids)
    notifications = create_notifications_for_users(db,[person.id for person in mentioned],title='私聊提及提醒',
        content=f'{message.sender_name} 在私聊中 @了你',notification_type='direct_chat_mention',
        related_project_type='direct',related_entity_id=project_id,commit=False) if mentioned else []
    from chat_message_notifications import ordinary_notifications
    notifications.extend(ordinary_notifications(db, 'direct', project_id, user, [p.id for p in mentioned], message))
    link_notifications(db,notifications,message.id)
    reply_settled = False
    if reply is not None and reply.sender_user_id != user.id:
        from chat_receipt_read import settle_received
        settle_received(db, reply, user.id)
        reply_settled = True
    conversation.last_message_at = stamp
    members = db.query(ChatDirectMember).filter_by(conversation_id=project_id).all()
    for member in members:
        member.hidden_at = None
    message_id = message.id
    participants = {sender_id, other_id}
    live_recipients = {member.user_id for member in members} & {other_id}
    commit_chat_notifications(db, notifications, message_id=message_id)
    publish(db, project_id, 'message', message_id, participants)
    if reply_settled:
        from chat_receipt_read import notify_settled
        notify_settled(user.id, 'direct', project_id)
    message = message_query(db, project_id).filter_by(id=message_id).one()
    from project_chat_crud import _broadcast_live_message
    _broadcast_live_message(db, message, 'direct', participants=live_recipients)
    from routers.push import queue_push_to_user
    queue_push_to_user(other_id, '收到一条新消息', '你有一条新的私聊消息，点击查看', '/workbench')
    return message


def recall_message(db, project_id, message_id, user):
    require_project(db, project_id, user, lock=True)
    message = message_query(db, project_id).filter_by(id=message_id).first()
    if not message:
        raise HTTPException(404, '消息不存在')
    if message.sender_user_id != user.id:
        raise HTTPException(403, '不能撤回他人的消息')
    if message.recalled_at:
        return message
    if not group_service.can_recall(message, user.id):
        raise HTTPException(403, '只能撤回本人一小时内发送的消息')
    message.recalled_at = now().replace(tzinfo=None)
    message.recalled_by = user.id
    message.recall_label = f'{message.sender_name}撤回了一条消息'
    message.content = ''; message.content_json = None; message.updated_at = message.recalled_at
    db.query(ChatProjectMessageFavorite).filter_by(message_id=message.id).delete(synchronize_session=False)
    db.query(ChatProjectMessageAcknowledgement).filter_by(message_id=message.id).delete(synchronize_session=False)
    from chat_message_notifications import settle_notifications
    settle_notifications(db, 'direct', project_id, message=message)
    db.commit(); publish(db, project_id, 'recall', message.id)
    return message


def edit_message(db, project_id, message_id, user, payload):
    require_project(db, project_id, user, lock=True)
    message = message_query(db, project_id).filter_by(id=message_id).with_for_update().populate_existing().first()
    if not message:
        raise HTTPException(404, '消息不存在')
    if message.sender_user_id != user.id:
        raise HTTPException(403, '不能编辑他人的消息')
    if message.recalled_at:
        raise HTTPException(409, '已撤回的消息不能编辑')
    if not group_service.can_edit(message, user.id):
        raise HTTPException(403, '只能编辑本人一小时内发送的普通消息')
    next_content = (payload.content or '').strip()
    if not next_content and not message.attachment_links:
        raise HTTPException(422, '消息内容不能为空')
    if next_content != message.content:
        stamp = now().replace(tzinfo=None)
        message.content = next_content
        message.content_json = None
        message.edited_at = stamp
        message.updated_at = stamp
        db.commit()
        publish(db, project_id, 'edit', message.id)
    return message


def authorize_attachment(db, attachment_id, user):
    attachment = db.get(ChatProjectAttachment, attachment_id)
    if not attachment or not attachment.direct_conversation_id:
        raise HTTPException(404, '附件不存在')
    require_project(db, attachment.direct_conversation_id, user)
    links = db.query(ChatProjectMessage).join(ChatProjectMessageAttachment,
        ChatProjectMessageAttachment.message_id == ChatProjectMessage.id).filter(ChatProjectMessageAttachment.attachment_id == attachment_id).all()
    if (not links and attachment.uploaded_by != user.id) or (links and not any(not m.recalled_at for m in links)):
        raise HTTPException(404, '附件未发送或已撤回')
    return attachment
