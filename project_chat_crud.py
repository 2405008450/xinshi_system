from search_matching import keyword_ilike
import datetime as dt
import json
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import and_, insert, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from crud import create_notifications_for_users, get_users_by_role_names
from annotation_models import AnnotationProject
from models import (
    AppUser,
    ChatProjectAttachment,
    ChatProjectEnabled,
    ChatProjectMention,
    ChatProjectMessage,
    ChatProjectMessageAcknowledgement,
    ChatProjectMessageAttachment,
    ChatProjectMessageFavorite,
    TranslationProject,
)
from notification_ws import broadcast_to_users, dispatch_personal_message
from chat_time import api_time
from workflow_models import ProjectWorkbenchResponsibility
from workflow_crud import STAGE_BY_KEY


CHAT_MANAGER_ROLES = {'admin', '超级管理员', '项目经理'}
ALLOWED_RICH_TEXT_NODES = {
    'doc', 'paragraph', 'text', 'heading', 'bulletList', 'orderedList',
    'listItem', 'blockquote', 'codeBlock', 'hardBreak',
}
ALLOWED_RICH_TEXT_MARKS = {'bold', 'italic', 'strike', 'code'}


def normalize_rich_text_json(value: Optional[dict], *, chat_images=False) -> Optional[dict]:
    """只保留留言板支持的结构化节点，避免把任意 HTML 或危险属性写入数据库。"""
    if not isinstance(value, dict):
        return None

    def clean_node(node):
        if chat_images and isinstance(node, dict) and node.get('type') == 'image':
            from editor_screenshot_service import signed_reference, valid_references
            attrs = node.get('attrs')
            src = str(attrs.get('src') or '') if isinstance(attrs, dict) else ''
            ids = valid_references(src)
            if len(ids) != 1 or src != signed_reference(next(iter(ids))):
                return None
            return {'type': 'image', 'attrs': {'src': src, 'alt': '截图'}}
        if not isinstance(node, dict) or node.get('type') not in ALLOWED_RICH_TEXT_NODES:
            return None
        node_type = node['type']
        cleaned = {'type': node_type}
        if node_type == 'text':
            cleaned['text'] = str(node.get('text') or '')[:10000]
            marks = []
            for mark in node.get('marks') or []:
                if isinstance(mark, dict) and mark.get('type') in ALLOWED_RICH_TEXT_MARKS:
                    marks.append({'type': mark['type']})
            if marks:
                cleaned['marks'] = marks
        if node_type == 'heading':
            level = int((node.get('attrs') or {}).get('level') or 2)
            cleaned['attrs'] = {'level': min(3, max(1, level))}
        children = []
        for child in node.get('content') or []:
            cleaned_child = clean_node(child)
            if cleaned_child is not None:
                children.append(cleaned_child)
        if children:
            cleaned['content'] = children
        return cleaned

    cleaned = clean_node(value)
    return cleaned if cleaned and cleaned.get('type') == 'doc' else None


def rich_text_to_plain(value: Optional[dict]) -> str:
    parts: list[str] = []

    def visit(node):
        if not isinstance(node, dict):
            return
        if node.get('type') == 'text':
            parts.append(str(node.get('text') or ''))
        elif node.get('type') == 'image' and node.get('attrs', {}).get('src'):
            parts.append(f"\n![截图]({node['attrs']['src']})\n")
        elif node.get('type') in {'paragraph', 'heading', 'listItem', 'blockquote', 'codeBlock'} and parts:
            parts.append('\n')
        for child in node.get('content') or []:
            visit(child)

    visit(value)
    return ''.join(parts).strip()


def _serialize_notification(notification, *, message_id=None) -> dict:
    payload = {
        'id': str(notification.id),
        'title': notification.title,
        'content': notification.content,
        'notification_type': notification.notification_type,
        'is_read': notification.is_read,
        'related_project_id': str(notification.related_project_id) if notification.related_project_id else None,
        'related_project_type': notification.related_project_type,
        'related_entity_id': str(notification.related_entity_id) if notification.related_entity_id else None,
        'created_at': api_time(notification.created_at).isoformat() if notification.created_at else None,
    }
    if message_id is not None and (notification.notification_type or '').endswith('_mention'):
        payload['message_id'] = str(message_id)
    return payload



def _push_notifications(notifications: list, *, message_id=None) -> None:
    _dispatch_notifications(_notification_payloads(notifications, message_id=message_id))


def _notification_payloads(notifications, *, message_id=None):
    return [(row.recipient_user_id, _serialize_notification(row, message_id=message_id)) for row in notifications]


def _dispatch_notifications(payloads):
    mentions = {}
    for user_id, payload in payloads:
        dispatch_personal_message(
            user_id, {'type': 'notification', 'notification': payload},
        )
        if (payload['notification_type'] or '').endswith('_mention'):
            key = (payload['related_project_type'], payload['related_entity_id'] or payload['related_project_id'])
            mentions.setdefault(key, set()).add(user_id)
    for (kind, project_id), recipients in mentions.items():
        broadcast_to_users(list(recipients), {'type': 'chat_mention_changed', 'projectType': kind,
                                              'projectId': project_id})


def commit_chat_notifications(db, notifications, *, message_id=None):
    # 提交后 ORM 对象会过期。先快照已写入的通知，提交成功后再推送，避免逐人重查。
    payloads = _notification_payloads(notifications, message_id=message_id)
    db.commit()
    _dispatch_notifications(payloads)


def _serialize_realtime_message(message: ChatProjectMessage, project_type: str) -> dict:
    mention_rows = sorted(
        getattr(message, 'mentions', None) or [],
        key=lambda item: (item.created_at is None, item.created_at or dt.datetime.min, str(item.id)),
    )
    attachment_links = getattr(message, 'attachment_links', None) or []
    acknowledgements = sorted(
        getattr(message, 'acknowledgements', None) or [],
        key=lambda item: (item.created_at is None, item.created_at or dt.datetime.min, str(item.id)),
    )
    return {
        'id': str(message.id),
        'projectId': str(message.direct_conversation_id if project_type == 'direct' else message.annotation_project_id if project_type == 'annotation' else message.project_id),
        'sequenceNo': message.sequence_no,
        'projectType': project_type,
        'senderUserId': str(message.sender_user_id) if message.sender_user_id else None,
        'senderName': message.sender_name,
        'content': message.content,
        'contentJson': message.content_json,
        'messageType': message.message_type,
        'metadata': message.event_data or {},
        'createdAt': api_time(message.created_at).isoformat() if message.created_at else None,
        'updatedAt': api_time(message.updated_at).isoformat() if message.updated_at else None,
        'mentionedUserId': str(mention_rows[0].mentioned_user_id) if mention_rows else None,
        'mentionedUserName': mention_rows[0].mentioned_user_name if mention_rows else None,
        'mentions': [
            {
                'mentionedUserId': str(mention.mentioned_user_id),
                'mentionedUserName': mention.mentioned_user_name,
            }
            for mention in mention_rows
        ],
        'isFavorited': False,
        'favoritedAt': None,
        'acknowledgements': [
            {
                'userId': str(acknowledgement.user_id),
                'userName': acknowledgement.user_name,
                'acknowledgedAt': acknowledgement.created_at.isoformat() if acknowledgement.created_at else None,
            }
            for acknowledgement in acknowledgements
        ],
        'acknowledgementCount': len(acknowledgements),
        'isAcknowledged': False,
        'attachments': [
            {
                'id': str(link.attachment.id),
                'originalName': link.attachment.original_name,
                'contentType': link.attachment.content_type,
                'fileSize': link.attachment.file_size,
                'createdAt': link.attachment.created_at.isoformat() if link.attachment.created_at else None,
            }
            for link in attachment_links
            if link.attachment
        ],
    }


def _legacy_chat_participant_user_ids(
    db: Session,
    *,
    annotation_project_id: Optional[UUID] = None,
    project_id: Optional[UUID] = None,
    exclude_user_id: Optional[UUID] = None,
) -> set[UUID]:
    """返回历史发言人和项目当前负责人，供实时消息定向推送。"""
    if bool(annotation_project_id) == bool(project_id):
        raise ValueError('必须且只能指定一种项目类型')

    project_filter = (
        ChatProjectMessage.annotation_project_id == annotation_project_id
        if annotation_project_id
        else ChatProjectMessage.project_id == project_id
    )
    participants = {
        user_id
        for (user_id,) in (
            db.query(ChatProjectMessage.sender_user_id)
            .filter(project_filter, ChatProjectMessage.sender_user_id.is_not(None))
            .distinct()
            .all()
        )
        if user_id
    }

    if annotation_project_id:
        project = db.get(AnnotationProject, annotation_project_id)
        if project:
            participants.update(
                user_id
                for user_id in (
                    getattr(project, 'client_manager_id', None),
                    getattr(project, 'created_by', None),
                )
                if user_id
            )
        participants.update(
            assignee_id
            for (assignee_id,) in (
                db.query(ProjectWorkbenchResponsibility.assignee_id)
                .filter(
                    ProjectWorkbenchResponsibility.annotation_project_id == annotation_project_id,
                    ProjectWorkbenchResponsibility.assignee_id.is_not(None),
                )
                .all()
            )
            if assignee_id
        )
    else:
        project = (
            db.query(TranslationProject)
            .options(
                selectinload(TranslationProject.workflow_instance),
                selectinload(TranslationProject.project_role_assignments),
            )
            .filter(TranslationProject.id == project_id)
            .first()
        )
        if project:
            participants.update(get_default_chat_recipient_ids(db, project))
            participants.update(
                user_id
                for user_id in (project.project_manager_id, project.created_by, project.pm_confirmed_by)
                if user_id
            )
            participants.update(
                assignment.assignee_id
                for assignment in project.project_role_assignments
                if assignment.assignee_id
            )

    if exclude_user_id:
        participants.discard(exclude_user_id)
    return participants


def _chat_participant_user_ids(db, *, annotation_project_id=None, project_id=None, exclude_user_id=None):
    if bool(annotation_project_id) == bool(project_id):
        raise ValueError('必须且只能指定一种项目类型')
    from chat_access_service import member_ids
    participants = member_ids(db, 'annotation' if annotation_project_id else 'translation', annotation_project_id or project_id)
    if exclude_user_id:
        participants.discard(exclude_user_id)
    return participants


def _broadcast_live_message(db, message, project_type, *, participants=None):
    """向当前会话成员发送完整消息；保留已有状态同步作为补偿。"""
    from chat_access_service import member_ids
    project_id = message.direct_conversation_id if project_type == 'direct' else message.annotation_project_id
    if participants is None:
        participants = member_ids(db, project_type, project_id)
    if not participants:
        return
    broadcast_to_users(participants - {message.sender_user_id}, {
        'type': 'chat_message', 'projectType': project_type, 'projectId': str(project_id),
        'message': _serialize_realtime_message(message, project_type),
    })


def _broadcast_chat_message(
    db: Session,
    message: ChatProjectMessage,
    *,
    project_type: str,
    mentioned_user_ids: list[UUID],
) -> None:
    project_id = message.annotation_project_id if project_type == 'annotation' else message.project_id
    participants = _chat_participant_user_ids(
        db,
        annotation_project_id=project_id if project_type == 'annotation' else None,
        project_id=project_id if project_type == 'translation' else None,
        exclude_user_id=message.sender_user_id,
    )
    participants.update(mentioned_user_ids)
    if project_type in {'annotation', 'translation'}:
        from chat_access_service import member_ids
        participants.intersection_update(member_ids(db, project_type, project_id))
    if message.sender_user_id:
        participants.discard(message.sender_user_id)
    broadcast_to_users(
        participants,
        {
            'type': 'chat_message',
            'projectType': project_type,
            'projectId': str(project_id),
            'message': _serialize_realtime_message(message, project_type),
        },
    )


def _broadcast_chat_acknowledgement(
    db: Session,
    message: ChatProjectMessage,
    user: AppUser,
    *,
    acknowledged: bool,
    acknowledged_at: Optional[dt.datetime] = None,
) -> None:
    from chat_schema import phase_one_ready
    if phase_one_ready(db) and message.direct_conversation_id:
        from direct_chat_service import publish
        publish(db, message.direct_conversation_id, 'acknowledgement', message.id)
        return
    project_type = 'annotation' if message.annotation_project_id else 'translation'
    project_id = message.annotation_project_id or message.project_id
    participants = _chat_participant_user_ids(
        db,
        annotation_project_id=project_id if project_type == 'annotation' else None,
        project_id=project_id if project_type == 'translation' else None,
    )
    participants.add(user.id)
    if message.sender_user_id:
        participants.add(message.sender_user_id)
    if project_type == 'annotation':
        from annotation_chat_service import eligible_users
        from notification_ws import notification_manager
        participants.update(notification_manager.annotation_viewers(str(project_id)))
        from chat_access_service import member_ids
        participants.intersection_update(member_ids(db, 'annotation', project_id))
        participants = {member.id for member in eligible_users(db, participants)}
    from chat_access_service import member_ids
    participants.intersection_update(member_ids(db, project_type, project_id))
    broadcast_to_users(
        participants,
        {
            'type': 'chat_message_acknowledgement',
            'projectType': project_type,
            'projectId': str(project_id),
            'messageId': str(message.id),
            'userId': str(user.id),
            'userName': user.full_name or user.username,
            'acknowledged': acknowledged,
            'acknowledgedAt': acknowledged_at.isoformat() if acknowledged_at else None,
        },
    )



def get_project_chat_settings(db: Session, project_id: UUID) -> Optional[ChatProjectEnabled]:
    return db.query(ChatProjectEnabled).filter(ChatProjectEnabled.project_id == project_id).first()



def set_project_chat_settings(
    db: Session,
    project_id: UUID,
    enabled: bool,
    operator_id: Optional[UUID] = None,
) -> ChatProjectEnabled:
    from business_time import business_now
    now = business_now().replace(tzinfo=None)
    settings = get_project_chat_settings(db, project_id)
    if settings is None:
        settings = ChatProjectEnabled(
            project_id=project_id,
            enabled=enabled,
            enabled_by=operator_id,
            enabled_at=now if enabled else None,
            updated_at=now,
        )
        db.add(settings)
        if enabled:
            from models import ChatProjectMemberPref
            ids = _legacy_chat_participant_user_ids(db, project_id=project_id)
            if operator_id:
                ids.add(operator_id)
            for uid in ids:
                if not db.get(ChatProjectMemberPref, (project_id, uid)):
                    db.add(ChatProjectMemberPref(project_id=project_id, user_id=uid))
    else:
        settings.enabled = enabled
        settings.enabled_by = operator_id
        settings.updated_at = now
        if enabled:
            settings.enabled_at = now
    db.commit()
    db.refresh(settings)
    return settings



def list_project_chat_messages(
    db: Session,
    project_id: UUID,
    skip: int = 0,
    limit: int = 20,
    keyword: Optional[str] = None,
    sender_user_id: Optional[UUID] = None,
    date_from: Optional[dt.datetime] = None,
    date_to: Optional[dt.datetime] = None,
    include_user_messages: bool = True,
    current_user_id: Optional[UUID] = None,
    favorites_only: bool = False,
) -> tuple[list[ChatProjectMessage], int]:
    query = (
        db.query(ChatProjectMessage)
        .options(
            selectinload(ChatProjectMessage.mentions),
            selectinload(ChatProjectMessage.acknowledgements),
            selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
        )
        .filter(ChatProjectMessage.project_id == project_id)
    )

    if not include_user_messages:
        query = query.filter(ChatProjectMessage.message_type != 'user')
    if favorites_only:
        if current_user_id is None:
            return [], 0
        query = query.filter(
            ChatProjectMessage.favorites.any(ChatProjectMessageFavorite.user_id == current_user_id)
        )
    if keyword:
        query = query.filter(keyword_ilike(ChatProjectMessage.content, f'%{keyword.strip()}%'))
    if sender_user_id:
        query = query.filter(ChatProjectMessage.sender_user_id == sender_user_id)
    if date_from:
        query = query.filter(ChatProjectMessage.created_at >= date_from)
    if date_to:
        query = query.filter(ChatProjectMessage.created_at <= date_to)

    total = query.count()
    items = (
        query.order_by(ChatProjectMessage.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return items, total


def _visible_translation_messages(db: Session, project_id: UUID, include_user_messages: bool = True):
    query = (
        db.query(ChatProjectMessage)
        .options(
            selectinload(ChatProjectMessage.mentions),
            selectinload(ChatProjectMessage.acknowledgements),
            selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
        )
        .filter(ChatProjectMessage.project_id == project_id)
    )
    if not include_user_messages:
        query = query.filter(ChatProjectMessage.message_type != 'user')
    return query


def _older_than(created_at: dt.datetime, message_id: UUID):
    return or_(
        ChatProjectMessage.created_at < created_at,
        and_(ChatProjectMessage.created_at == created_at, ChatProjectMessage.id < message_id),
    )


def _newer_than(created_at: dt.datetime, message_id: UUID):
    return or_(
        ChatProjectMessage.created_at > created_at,
        and_(ChatProjectMessage.created_at == created_at, ChatProjectMessage.id > message_id),
    )


def list_project_chat_messages_around(
    db: Session,
    project_id: UUID,
    message_id: UUID,
    limit: int = 40,
    include_user_messages: bool = True,
) -> tuple[list[ChatProjectMessage], int, bool, bool]:
    """返回目标消息前后的时间正序窗口，供聊天记录定位后就地阅读。"""
    query = _visible_translation_messages(db, project_id, include_user_messages)
    anchor = query.filter(ChatProjectMessage.id == message_id).first()
    if anchor is None or anchor.created_at is None:
        raise ValueError('消息不存在')
    older_limit = max(limit // 2, 1)
    newer_limit = max(limit - older_limit - 1, 0)
    older_rows = (
        query.filter(_older_than(anchor.created_at, anchor.id))
        .order_by(ChatProjectMessage.created_at.desc(), ChatProjectMessage.id.desc())
        .limit(older_limit + 1)
        .all()
    )
    newer_rows = (
        query.filter(_newer_than(anchor.created_at, anchor.id))
        .order_by(ChatProjectMessage.created_at.asc(), ChatProjectMessage.id.asc())
        .limit(newer_limit + 1)
        .all()
    )
    has_older = len(older_rows) > older_limit
    has_newer = len(newer_rows) > newer_limit
    items = list(reversed(older_rows[:older_limit])) + [anchor] + newer_rows[:newer_limit]
    return items, query.count(), has_older, has_newer


def list_project_chat_messages_before(
    db: Session,
    project_id: UUID,
    before_created_at: dt.datetime,
    before_id: UUID,
    limit: int = 20,
    include_user_messages: bool = True,
) -> tuple[list[ChatProjectMessage], bool]:
    """从已定位窗口继续向更早的消息加载，结果按时间正序。"""
    query = _visible_translation_messages(db, project_id, include_user_messages)
    rows = (
        query.filter(_older_than(before_created_at, before_id))
        .order_by(ChatProjectMessage.created_at.desc(), ChatProjectMessage.id.desc())
        .limit(limit + 1)
        .all()
    )
    has_older = len(rows) > limit
    return list(reversed(rows[:limit])), has_older


def list_annotation_project_chat_messages(
    db: Session,
    annotation_project_id: UUID,
    skip: int = 0,
    limit: int = 20,
    keyword: Optional[str] = None,
    sender_user_id: Optional[UUID] = None,
    date_from: Optional[dt.datetime] = None,
    date_to: Optional[dt.datetime] = None,
    current_user_id: Optional[UUID] = None,
    favorites_only: bool = False,
) -> tuple[list[ChatProjectMessage], int]:
    query = (
        db.query(ChatProjectMessage)
        .options(
            selectinload(ChatProjectMessage.mentions),
            selectinload(ChatProjectMessage.acknowledgements),
            selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
        )
        .filter(ChatProjectMessage.annotation_project_id == annotation_project_id)
    )
    if favorites_only:
        if current_user_id is None:
            return [], 0
        query = query.filter(
            ChatProjectMessage.favorites.any(ChatProjectMessageFavorite.user_id == current_user_id)
        )
    if keyword:
        query = query.filter(keyword_ilike(ChatProjectMessage.content, f'%{keyword.strip()}%'))
    if sender_user_id:
        query = query.filter(ChatProjectMessage.sender_user_id == sender_user_id)
    if date_from:
        query = query.filter(ChatProjectMessage.created_at >= date_from)
    if date_to:
        query = query.filter(ChatProjectMessage.created_at <= date_to)

    total = query.count()
    items = (
        query.order_by(ChatProjectMessage.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return items, total


def _normalize_mentioned_user_ids(
    sender_user_id: UUID,
    mentioned_user_id: Optional[UUID] = None,
    mentioned_user_ids: Optional[list[UUID]] = None,
    max_mentions: int = 20,
) -> list[UUID]:
    """兼容旧单值字段，按请求顺序去重，并自动排除发送者本人。"""
    normalized: list[UUID] = []
    seen: set[UUID] = set()
    for user_id in [*(mentioned_user_ids or []), *([mentioned_user_id] if mentioned_user_id else [])]:
        if user_id == sender_user_id or user_id in seen:
            continue
        seen.add(user_id)
        normalized.append(user_id)
    if len(normalized) > max_mentions:
        raise ValueError(f'每条消息最多可提及 {max_mentions} 名用户')
    return normalized


def _create_chat_mentions(
    db: Session,
    message: ChatProjectMessage,
    sender: AppUser,
    mentioned_user_id: Optional[UUID] = None,
    mentioned_user_ids: Optional[list[UUID]] = None,
    max_mentions: int = 20,
    invite_ids=None,
) -> list[AppUser]:
    normalized_ids = _normalize_mentioned_user_ids(
        sender.id,
        mentioned_user_id=mentioned_user_id,
        mentioned_user_ids=mentioned_user_ids,
        max_mentions=max_mentions,
    )
    if not normalized_ids:
        return []

    users = (
        db.query(AppUser)
        .filter(AppUser.id.in_(normalized_ids), AppUser.is_active == True)
        .all()
    )
    users_by_id = {user.id: user for user in users}
    invalid_ids = [user_id for user_id in normalized_ids if user_id not in users_by_id]
    if invalid_ids:
        raise ValueError('被提及的用户不存在或已停用')

    ordered_users = [users_by_id[user_id] for user_id in normalized_ids]
    invitees = ordered_users if invite_ids is None else [person for person in ordered_users if person.id in invite_ids]
    if invitees and (message.annotation_project_id or message.project_id):
        from chat_access_service import invite_mentioned_users
        invite_mentioned_users(db, 'annotation' if message.annotation_project_id else 'translation',
            message.annotation_project_id or message.project_id, sender, invitees,
            baseline=max(0, (message.sequence_no or 0) - 1))
    mentions = [
        dict(
            id=uuid4(),
            message_id=message.id,
            mentioned_user_id=user.id,
            mentioned_user_name=(user.full_name or user.username),
        )
        for user in ordered_users
    ]
    if len(mentions) > 1 and db.get_bind().dialect.name == 'postgresql':
        for offset in range(0, len(mentions), 500):
            db.execute(insert(ChatProjectMention).values(mentions[offset:offset + 500]))
    else:
        db.add_all(ChatProjectMention(**row) for row in mentions)
    return ordered_users


def get_chat_message_favorite_times(
    db: Session,
    message_ids: list[UUID],
    user_id: UUID,
) -> dict[UUID, dt.datetime]:
    if not message_ids:
        return {}
    rows = (
        db.query(ChatProjectMessageFavorite.message_id, ChatProjectMessageFavorite.created_at)
        .filter(
            ChatProjectMessageFavorite.message_id.in_(message_ids),
            ChatProjectMessageFavorite.user_id == user_id,
        )
        .all()
    )
    return {message_id: created_at for message_id, created_at in rows}


def favorite_chat_message(db: Session, message_id: UUID, user_id: UUID) -> ChatProjectMessageFavorite:
    favorite = (
        db.query(ChatProjectMessageFavorite)
        .filter(
            ChatProjectMessageFavorite.message_id == message_id,
            ChatProjectMessageFavorite.user_id == user_id,
        )
        .first()
    )
    if favorite is not None:
        return favorite

    favorite = ChatProjectMessageFavorite(message_id=message_id, user_id=user_id)
    db.add(favorite)
    try:
        db.commit()
        db.refresh(favorite)
        return favorite
    except IntegrityError:
        # 并发重复 PUT 触发唯一约束时，仍按幂等成功处理。
        db.rollback()
        existing = (
            db.query(ChatProjectMessageFavorite)
            .filter(
                ChatProjectMessageFavorite.message_id == message_id,
                ChatProjectMessageFavorite.user_id == user_id,
            )
            .first()
        )
        if existing is None:
            raise
        return existing


def unfavorite_chat_message(db: Session, message_id: UUID, user_id: UUID) -> None:
    (
        db.query(ChatProjectMessageFavorite)
        .filter(
            ChatProjectMessageFavorite.message_id == message_id,
            ChatProjectMessageFavorite.user_id == user_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()


def list_chat_message_acknowledgements(
    db: Session,
    message_id: UUID,
) -> list[ChatProjectMessageAcknowledgement]:
    return (
        db.query(ChatProjectMessageAcknowledgement)
        .filter(ChatProjectMessageAcknowledgement.message_id == message_id)
        .order_by(
            ChatProjectMessageAcknowledgement.created_at.asc(),
            ChatProjectMessageAcknowledgement.id.asc(),
        )
        .all()
    )


def acknowledge_chat_message(
    db: Session,
    message: ChatProjectMessage,
    user: AppUser,
) -> tuple[ChatProjectMessageAcknowledgement, list[ChatProjectMessageAcknowledgement]]:
    if message.message_type != 'user':
        raise ValueError('系统消息无需标记收到')
    if message.sender_user_id == user.id:
        raise ValueError('不能标记自己发送的消息')

    acknowledgement = (
        db.query(ChatProjectMessageAcknowledgement)
        .filter(
            ChatProjectMessageAcknowledgement.message_id == message.id,
            ChatProjectMessageAcknowledgement.user_id == user.id,
        )
        .first()
    )
    created = acknowledgement is None
    if created:
        acknowledgement = ChatProjectMessageAcknowledgement(
            message_id=message.id,
            user_id=user.id,
            user_name=user.full_name or user.username,
        )
        db.add(acknowledgement)
        try:
            db.commit()
            db.refresh(acknowledgement)
        except IntegrityError:
            db.rollback()
            acknowledgement = (
                db.query(ChatProjectMessageAcknowledgement)
                .filter(
                    ChatProjectMessageAcknowledgement.message_id == message.id,
                    ChatProjectMessageAcknowledgement.user_id == user.id,
                )
                .first()
            )
            if acknowledgement is None:
                raise
            created = False

    from chat_receipt_read import settle_received
    settle_received(db, message, user.id)
    db.commit()
    acknowledgements = list_chat_message_acknowledgements(db, message.id)
    if created:
        _broadcast_chat_acknowledgement(
            db,
            message,
            user,
            acknowledged=True,
            acknowledged_at=acknowledgement.created_at,
        )
    return acknowledgement, acknowledgements


def unacknowledge_chat_message(
    db: Session,
    message: ChatProjectMessage,
    user: AppUser,
) -> list[ChatProjectMessageAcknowledgement]:
    if message.message_type != 'user':
        raise ValueError('系统消息无需标记收到')
    if message.sender_user_id == user.id:
        raise ValueError('不能标记自己发送的消息')

    acknowledgement = (
        db.query(ChatProjectMessageAcknowledgement)
        .filter(
            ChatProjectMessageAcknowledgement.message_id == message.id,
            ChatProjectMessageAcknowledgement.user_id == user.id,
        )
        .first()
    )
    if acknowledgement is not None:
        db.delete(acknowledgement)
        db.commit()
        _broadcast_chat_acknowledgement(db, message, user, acknowledged=False)
    return list_chat_message_acknowledgements(db, message.id)



def _collect_stage_role_users(db: Session, stage_key: Optional[str]) -> list[UUID]:
    if not stage_key:
        return []
    stage_info = STAGE_BY_KEY.get(stage_key) or {}
    role_names: list[str] = []
    assign_roles = stage_info.get('assignRoles') or []
    for role_name in assign_roles:
        if role_name and role_name not in role_names:
            role_names.append(role_name)
    stage_role = stage_info.get('role')
    if stage_role and stage_role != '-':
        for raw_name in str(stage_role).replace('／', '/').split('/'):
            role_name = raw_name.strip()
            if role_name and role_name not in role_names:
                role_names.append(role_name)
    return [user.id for user in get_users_by_role_names(db, role_names)]



def get_default_chat_recipient_ids(db: Session, project: TranslationProject) -> list[UUID]:
    recipients: set[UUID] = set()

    if project.created_by:
        recipients.add(project.created_by)
    if project.pm_confirmed_by:
        recipients.add(project.pm_confirmed_by)

    workflow = project.workflow_instance
    if workflow:
        if workflow.current_assignee_id:
            recipients.add(workflow.current_assignee_id)
        if workflow.group_assign_role:
            recipients.update(user.id for user in get_users_by_role_names(db, [workflow.group_assign_role]))
        else:
            recipients.update(_collect_stage_role_users(db, workflow.current_stage_key))

    return list(recipients)



def create_project_chat_message(
    db: Session,
    project_id: UUID,
    sender: AppUser,
    content: str,
    mentioned_user_id: Optional[UUID] = None,
    mentioned_user_ids: Optional[list[UUID]] = None,
    mention_all: bool = False,
    mention_managers: bool = False,
    content_json: Optional[dict] = None,
    attachment_ids: Optional[list[UUID]] = None,
    message_type: str = 'user',
    event_data: Optional[dict] = None,
    bypass_enabled: bool = False,
    commit: bool = True,
    notify: bool = True,
    topic_id: Optional[UUID] = None,
    client_message_id: Optional[UUID] = None,
    reply_to_message_id: Optional[UUID] = None,
    mention_departments: Optional[list[str]] = None,
) -> ChatProjectMessage:
    settings = get_project_chat_settings(db, project_id)
    if not bypass_enabled and (settings is None or not settings.enabled):
        raise ValueError('项目沟通功能未启用')

    project = (
        db.query(TranslationProject)
        .options(selectinload(TranslationProject.workflow_instance))
        .filter(TranslationProject.id == project_id)
        .first()
    )
    if project is None:
        raise ValueError('项目不存在')

    if client_message_id:
        # 使用会话专属咨询锁串行化幂等发送及序号分配，避免锁定 TranslationProject 主表影响项目编辑与截止日计算。
        if db.get_bind().dialect.name == 'postgresql':
            from sqlalchemy import text as sql_text
            db.execute(sql_text("SET LOCAL lock_timeout = '1500ms'"))
            db.execute(sql_text('SELECT pg_advisory_xact_lock(73415, hashtext(:pid))'), {'pid': str(project_id)})
        existing = db.query(ChatProjectMessage).filter_by(project_id=project_id, sender_user_id=sender.id,
                                                         client_message_id=client_message_id).first()
        if existing:
            return existing

    reply = None
    if reply_to_message_id:
        reply = db.query(ChatProjectMessage).filter_by(id=reply_to_message_id, project_id=project_id).first()
        if not reply or reply.recalled_at:
            raise ValueError('引用消息不存在或已撤回')
    normalized_json = normalize_rich_text_json(content_json, chat_images=True)
    if normalized_json and len(json.dumps(normalized_json, ensure_ascii=False)) > 100000:
        raise ValueError('消息内容过长')
    plain_content = (content or '').strip()
    if normalized_json:
        plain_content = rich_text_to_plain(normalized_json) or plain_content
        if len(plain_content) > 10000:
            raise ValueError('消息内容过长')
    attachment_ids = list(dict.fromkeys(attachment_ids or []))
    if not plain_content and not attachment_ids:
        raise ValueError('消息内容和附件不能同时为空')

    invite_ids = None
    if message_type == 'user':
        from chat_inline_mentions import complete_mentions
        from chat_mention_recipients import resolve_mentions, department_metadata
        invite_ids = set(mentioned_user_ids or [])
        if mentioned_user_id:
            invite_ids.add(mentioned_user_id)
        explicit = complete_mentions(db, 'translation', project_id, sender.id, plain_content, invite_ids,
                                     mention_all=mention_all)
        if mention_departments:
            event_data = {**(event_data or {}), **department_metadata(mention_departments, explicit)}
        mentioned_user_ids = resolve_mentions(db, 'translation', project_id, sender,
            explicit, mention_all, mention_managers, mention_departments)
        mentioned_user_id = None
    message = ChatProjectMessage(
        project_id=project_id,
        sender_user_id=sender.id,
        sender_name=(sender.full_name or sender.username),
        content=plain_content,
        content_json=normalized_json,
        message_type=message_type,
        client_message_id=client_message_id,
        reply_to_message_id=reply_to_message_id,
        event_data=event_data or {},
    )
    db.add(message)
    db.flush()

    if topic_id:
        from chat_topic_service import set_message_topic
        set_message_topic(db, sender, message, topic_id)

    if attachment_ids:
        attachments = (
            db.query(ChatProjectAttachment)
            .filter(
                ChatProjectAttachment.id.in_(attachment_ids),
                ChatProjectAttachment.uploaded_by == sender.id,
            )
            .all()
        )
        if len(attachments) != len(attachment_ids):
            raise ValueError('附件不存在或不属于当前用户')
        from chat_schema import phase_one_ready
        if phase_one_ready(db) and any(a.direct_conversation_id for a in attachments):
            raise ValueError('私聊附件不能绑定到项目群，请重新上传')
        db.add_all(
            ChatProjectMessageAttachment(message_id=message.id, attachment_id=attachment.id)
            for attachment in attachments
        )

    if (mention_all or mention_managers) and message_type == 'user':
        message.event_data = {**(message.event_data or {}), 'mention_all': mention_all,'mention_managers':mention_managers}
    mention_users = _create_chat_mentions(
        db,
        message,
        sender,
        mentioned_user_id if message_type == 'user' else None,
        mentioned_user_ids if message_type == 'user' else None,
        invite_ids=invite_ids,
        max_mentions=max(20,len(mentioned_user_ids or [])) if mention_all or mention_managers or mention_departments else 20,
    )
    mention_recipients = [user.id for user in mention_users]

    reply_settled = False
    if reply is not None and reply.sender_user_id != sender.id:
        from chat_receipt_read import settle_received
        settle_received(db, reply, sender.id)
        reply_settled = True

    # 消息、提及关系和通知目标一起提交，避免通知写入失败后重试命中只有消息的幂等记录。
    notifications = []
    if notify:
        if mention_recipients:
            notifications.extend(create_notifications_for_users(
                db, recipient_user_ids=mention_recipients, title='项目沟通提醒',
                content=f'{message.sender_name} 在项目 {project.order_no} / {project.project_name} 中 @了你，点击查看消息',
                notification_type='project_chat_mention', related_project_id=project.id, commit=False, batch=True,
            ))
        from chat_message_notifications import ordinary_notifications
        notifications.extend(ordinary_notifications(db, 'translation', project_id, sender, mention_recipients, message))
        from chat_notification_target import link_notifications
        link_notifications(db, notifications, message.id)

    if not commit:
        db.flush()
        return message

    message_id = message.id
    if notifications:
        commit_chat_notifications(db, notifications, message_id=message_id)
    else:
        db.commit()
    created = (
        db.query(ChatProjectMessage)
        .options(
            selectinload(ChatProjectMessage.mentions),
            selectinload(ChatProjectMessage.acknowledgements),
            selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
        )
        .filter(ChatProjectMessage.id == message_id)
        .first()
    )
    if created is None:
        raise ValueError('消息已创建，但读取消息失败')
    if not notify:
        return created

    _broadcast_chat_message(
        db,
        created,
        project_type='translation',
        mentioned_user_ids=mention_recipients,
    )
    if reply_settled:
        from chat_receipt_read import notify_settled
        notify_settled(sender.id, 'translation', project_id)

    return created


def create_annotation_project_chat_message(
    db: Session,
    annotation_project_id: UUID,
    sender: AppUser,
    content: str,
    mentioned_user_id: Optional[UUID] = None,
    mentioned_user_ids: Optional[list[UUID]] = None,
    attachment_ids: Optional[list[UUID]] = None,
) -> ChatProjectMessage:
    """保存标注项目文字及图片；只有明确被提及的用户会收到提醒。"""
    project = db.get(AnnotationProject, annotation_project_id)
    if project is None:
        raise ValueError('标注项目不存在')

    plain_content = (content or '').strip()
    attachment_ids = list(dict.fromkeys(attachment_ids or []))
    if len(attachment_ids) > 9:
        raise ValueError('每条留言最多添加 9 张图片')
    if not plain_content and not attachment_ids:
        raise ValueError('消息内容和附件不能同时为空')

    attachments = []
    if attachment_ids:
        attachments = db.query(ChatProjectAttachment).filter(
            ChatProjectAttachment.id.in_(attachment_ids),
            ChatProjectAttachment.uploaded_by == sender.id,
        ).all()
        if len(attachments) != len(attachment_ids):
            raise ValueError('附件不存在或不属于当前用户')

    message = ChatProjectMessage(
        annotation_project_id=annotation_project_id,
        sender_user_id=sender.id,
        sender_name=(sender.full_name or sender.username),
        content=plain_content,
        content_json=None,
        message_type='user',
        event_data={},
    )
    db.add(message)
    db.flush()
    db.add_all(
        ChatProjectMessageAttachment(message_id=message.id, attachment_id=attachment.id)
        for attachment in attachments
    )
    mention_users = _create_chat_mentions(
        db,
        message,
        sender,
        mentioned_user_id=mentioned_user_id,
        mentioned_user_ids=mentioned_user_ids,
    )
    db.commit()

    created = (
        db.query(ChatProjectMessage)
        .options(
            selectinload(ChatProjectMessage.mentions),
            selectinload(ChatProjectMessage.acknowledgements),
            selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
        )
        .filter(ChatProjectMessage.id == message.id)
        .first()
    )
    if created is None:
        raise ValueError('消息已创建，但读取消息失败')

    if mention_users:
        from chat_emojis import MARKER as EMOJI_MARKER
        preview = EMOJI_MARKER.sub('[表情]', created.content).replace('\r', ' ').replace('\n', ' ').strip() or '[图片]'
        if len(preview) > 60:
            preview = preview[:57] + '...'
        notifications = create_notifications_for_users(
            db,
            recipient_user_ids=[user.id for user in mention_users],
            title='标注项目沟通提醒',
            content=f'{created.sender_name} 在标注项目 {project.order_no} / {project.project_name or "-"} 中 @了你：{preview}',
            notification_type='annotation_project_chat_mention',
            related_project_type='annotation',
            related_entity_id=project.id,
            commit=True,
        )
        _push_notifications(notifications)

    _broadcast_chat_message(
        db,
        created,
        project_type='annotation',
        mentioned_user_ids=[user.id for user in mention_users],
    )

    return created
