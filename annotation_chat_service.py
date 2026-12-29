"""标注开放群：权限、关注、稳定分页与消息生命周期。"""
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from annotation_models import AnnotationProject
from crud import create_notifications_for_users, get_user_roles_with_role_names
from models import (AppUser, AppNotification, AnnotationChatMember, ChatProjectMessage,
                    ChatProjectAttachment, ChatProjectMessageAttachment, ChatProjectMessageFavorite,
                    ChatProjectMessageAcknowledgement, Role, RolePermission, UserRole)
from notification_ws import broadcast_to_users, notification_manager
from permission_service import project_read_role_condition, user_has_permission
from permission_registry import SUPER_ROLE_NAMES


def annotation_department_member(db, user):
    if not user or not user.is_active:
        return False
    from department_models import Department, DepartmentMember
    return user.department == '标注项目部' or db.query(DepartmentMember.user_id).join(
        Department, Department.id == DepartmentMember.department_id).filter(
        DepartmentMember.user_id == user.id, Department.name == '标注项目部').first() is not None


def can_view(db, user):
    return bool(user and user.is_active and (user_has_permission(db, user.id, 'projects:read') or annotation_department_member(db, user)))


def project_chat_eligible_ids(db, ids, *, allow_annotation_department=False):
    if not ids:
        return set()
    permission = project_read_role_condition()
    if allow_annotation_department:
        from department_models import Department, DepartmentMember
        department_ids = select(DepartmentMember.user_id).join(Department).where(Department.name == '标注项目部')
        permission = or_(permission, AppUser.department == '标注项目部', AppUser.id.in_(department_ids))
    return {uid for uid, in db.query(AppUser.id).filter(AppUser.id.in_(ids), AppUser.is_active.is_(True), permission)}


def require_project(db, project_id, user, *, lock=False):
    from chat_access_service import require_member
    require_member(db, 'annotation', project_id, user)
    return require_project_record(db, project_id, user, lock=lock)


def require_project_record(db, project_id, user, *, lock=False):
    if not can_view(db, user):
        raise HTTPException(403, '没有查看项目的权限')
    query = db.query(AnnotationProject).filter(AnnotationProject.id == project_id)
    project = (query.with_for_update() if lock else query).first()
    if project is None:
        raise HTTPException(404, '标注项目不存在')
    return project


def latest_sequence(db, project_id):
    return db.query(func.max(ChatProjectMessage.sequence_no)).filter(
        ChatProjectMessage.annotation_project_id == project_id).scalar() or 0


def add_member(db, project_id, user_id, *, following=True, baseline=None):
    existing = db.get(AnnotationChatMember, (project_id, user_id))
    if existing is not None:
        return existing
    db.execute(insert(AnnotationChatMember).values(
        project_id=project_id, user_id=user_id, following=following,
        last_read_sequence=latest_sequence(db, project_id) if baseline is None else baseline,
    ).on_conflict_do_nothing())
    # Core INSERT 不触发 ORM after_flush；显式邀请后必须立即更新成员权限缓存。
    from chat_metadata_cache import invalidate
    invalidate('members', db=db)
    invalidate('room_specs', db=db)
    return db.get(AnnotationChatMember, (project_id, user_id), populate_existing=True)


def ensure_default_members(db, project_id):
    # 默认参与人只在显式发起新会话时添加；读取和发言不能扩大会话访问范围。
    db.flush()


def eligible_users(db, ids=None):
    from department_models import Department, DepartmentMember
    department_ids = db.query(DepartmentMember.user_id).join(Department).filter(Department.name == '标注项目部')
    query = db.query(AppUser).outerjoin(UserRole, UserRole.user_id == AppUser.id).outerjoin(
        Role, Role.id == UserRole.role_id).outerjoin(RolePermission, RolePermission.role_id == Role.id).filter(
        AppUser.is_active.is_(True), or_(AppUser.department == '标注项目部', AppUser.id.in_(department_ids), Role.role_name.in_(SUPER_ROLE_NAMES),
        RolePermission.permission_code.in_(['projects:read', '*'])))
    if ids is not None:
        query = query.filter(AppUser.id.in_(ids))
    return query.distinct().order_by(AppUser.username).all()


def publish(db, project_id, kind='changed', message_id=None):
    """仅推送失效事件；消息内容经当前权限校验后按需拉取。"""
    ids = {row.user_id for row in db.query(AnnotationChatMember).filter_by(
        project_id=project_id, following=True).all()}
    ids.update(notification_manager.annotation_viewers(str(project_id)))
    from chat_access_service import member_ids
    ids.intersection_update(member_ids(db, 'annotation', project_id))
    valid = [user.id for user in eligible_users(db, ids)] if ids else []
    broadcast_to_users(valid, {'type': 'annotation_chat_changed', 'projectId': str(project_id),
                              'kind': kind, 'messageId': str(message_id) if message_id else None})


def notify_state(user_id, project_id):
    broadcast_to_users([user_id], {'type': 'annotation_chat_changed', 'projectId': str(project_id), 'kind': 'state'})


def is_admin(db, user):
    return not SUPER_ROLE_NAMES.isdisjoint(get_user_roles_with_role_names(db, user.id))


def chat_now():
    """数据库无时区时间统一为香港时间，不能使用云主机的 UTC 本地时钟。"""
    return datetime.now(ZoneInfo('Asia/Hong_Kong')).replace(tzinfo=None)


def can_recall(message, user_id, admin=False, now=None):
    from chat_recall_policy import can_recall_own
    return message.message_type == 'user' and can_recall_own(message.sender_user_id, user_id, message.created_at, message.recalled_at, now)


def can_edit(message, user_id, now=None):
    from chat_recall_policy import can_edit_own
    if message.message_type != 'user':
        return False
    if isinstance(message.content_json, dict) and message.content_json.get('type') == 'annotation_creation':
        return False
    return can_edit_own(message.sender_user_id, user_id, message.created_at, message.recalled_at, now)


def message_query(db, project_id):
    return db.query(ChatProjectMessage).options(
        selectinload(ChatProjectMessage.mentions),
        selectinload(ChatProjectMessage.acknowledgements),
        selectinload(ChatProjectMessage.attachment_links).selectinload(ChatProjectMessageAttachment.attachment),
    ).filter(ChatProjectMessage.annotation_project_id == project_id)


def serialize_many(db, rows, user):
    from chat_time import api_time
    from routers.project_chat import _serialize_message
    from project_chat_crud import get_chat_message_favorite_times
    favorites = get_chat_message_favorite_times(db, [row.id for row in rows], user.id)
    reply_ids = {row.reply_to_message_id for row in rows if row.reply_to_message_id}
    replies = {row.id: row for row in db.query(ChatProjectMessage).filter(ChatProjectMessage.id.in_(reply_ids)).all()} if reply_ids else {}
    admin = is_admin(db, user)
    result = []
    for row in rows:
        data = _serialize_message(row, 'annotation', favorites.get(row.id), user.id).model_dump()
        data.update(sequence_no=row.sequence_no, client_message_id=row.client_message_id,
                    recalled_at=row.recalled_at, recall_label=row.recall_label,
                    can_recall=can_recall(row, user.id, admin),
                    edited_at=None if row.recalled_at else row.edited_at,
                    can_edit=can_edit(row, user.id), reply=None)
        reply = replies.get(row.reply_to_message_id)
        if reply and reply.annotation_project_id == row.annotation_project_id:
            data['reply'] = {'id': reply.id, 'sender_name': reply.sender_name,
                             'content': reply.recall_label if reply.recalled_at else (reply.content[:200] or '[附件]'),
                             'recalled': bool(reply.recalled_at)}
        if row.recalled_at:
            data.update(content='', content_json=None, attachments=[], mentions=[], reply=None,
                        acknowledgements=[], acknowledgement_count=0, is_acknowledged=False,
                        is_favorited=False, favorited_at=None, mentioned_user_id=None, mentioned_user_name=None)
        result.append(api_time(data))
    return result


def send_message(db, project_id, user, payload, *, commit=True, max_mentions=20):
    from project_chat_crud import _create_chat_mentions, commit_chat_notifications
    project = require_project(db, project_id, user, lock=False)
    # 使用标注群专属咨询锁串行化写入，避免锁定 AnnotationProject 主表影响项目编辑与进度更新。
    if db.get_bind().dialect.name == 'postgresql':
        from sqlalchemy import text as sql_text
        db.execute(sql_text("SET LOCAL lock_timeout = '1500ms'"))
        db.execute(sql_text('SELECT pg_advisory_xact_lock(73416, hashtext(:pid))'), {'pid': str(project_id)})
    if payload.client_message_id:
        existing = message_query(db, project_id).filter(
            ChatProjectMessage.sender_user_id == user.id,
            ChatProjectMessage.client_message_id == payload.client_message_id).first()
        if existing:
            return existing
    reply = None
    if payload.reply_to_message_id:
        reply = message_query(db, project_id).filter(ChatProjectMessage.id == payload.reply_to_message_id).first()
        if not reply or reply.recalled_at:
            raise HTTPException(400, '引用消息不存在、已撤回或属于其他项目')
    attachment_ids = list(dict.fromkeys(payload.attachment_ids))
    attachments = db.query(ChatProjectAttachment).filter(ChatProjectAttachment.id.in_(attachment_ids)).with_for_update().all() if attachment_ids else []
    from chat_schema import phase_one_ready
    if phase_one_ready(db) and any(a.direct_conversation_id for a in attachments):
        raise HTTPException(400, '私聊附件不能绑定到项目群，请重新上传')
    if len(attachments) != len(attachment_ids) or any(a.uploaded_by != user.id or (a.annotation_project_id and a.annotation_project_id != project_id) for a in attachments):
        raise HTTPException(400, '附件不存在或不属于当前用户')
    if attachment_ids and db.query(ChatProjectMessageAttachment).filter(
            ChatProjectMessageAttachment.attachment_id.in_(attachment_ids)).first():
        raise HTTPException(400, '附件已经发送，请重新上传')
    from workflow_models import WorkflowHandoverAttachment
    if attachment_ids and db.query(WorkflowHandoverAttachment).filter(
            WorkflowHandoverAttachment.attachment_id.in_(attachment_ids)).first():
        raise HTTPException(400, '交接附件不能直接绑定到标注群，请重新上传')
    mention_ids = set(payload.mentioned_user_ids or [])
    if payload.mentioned_user_id:
        mention_ids.add(payload.mentioned_user_id)
    from chat_inline_mentions import complete_mentions
    selected_ids = mention_ids
    mention_ids = complete_mentions(db, 'annotation', project_id, user.id, payload.content, selected_ids, max_mentions,
                                    mention_all=getattr(payload, 'mention_all', False))
    if mention_ids != project_chat_eligible_ids(db, mention_ids, allow_annotation_department=True):
        raise HTTPException(400, '提及的用户无项目查看权限或已停用')
    all_members = bool(getattr(payload, 'mention_all', False))
    from chat_mention_recipients import resolve_mentions, department_metadata
    managers = bool(getattr(payload, 'mention_managers', False))
    departments = getattr(payload, 'mention_departments', ())
    explicit = mention_ids.copy()
    if managers or departments:
        mention_ids = set(resolve_mentions(db, 'annotation', project_id, user, mention_ids, all_members, managers, departments))
    else:
        mention_ids = set(resolve_mentions(db, 'annotation', project_id, user, mention_ids, all_members))
    ensure_default_members(db, project_id)
    member = add_member(db, project_id, user.id)
    if not member.explicit_unfollow:
        member.following = True
    from chat_text_format import validate_format
    formatted=validate_format(payload.content,getattr(payload,'content_json',None))
    message = ChatProjectMessage(content_json=formatted, annotation_project_id=project_id, sender_user_id=user.id,
        sender_name=user.full_name or user.username, content=payload.content.strip(), message_type='user',
        client_message_id=payload.client_message_id, reply_to_message_id=payload.reply_to_message_id,
        event_data={'mention_all':all_members,'mention_managers':managers, **department_metadata(departments, explicit)})
    db.add(message)
    db.flush()
    if payload.topic_id:
        from chat_topic_service import set_message_topic
        set_message_topic(db, user, message, payload.topic_id)
    db.add_all(ChatProjectMessageAttachment(message_id=message.id, attachment_id=a.id) for a in attachments)
    mentioned = _create_chat_mentions(db, message, user, mentioned_user_ids=list(mention_ids), invite_ids=selected_ids, max_mentions=max(max_mentions, len(mention_ids)) if all_members or managers or departments else max_mentions)
    notifications = []
    if mentioned:
        # 通知不缓存正文，撤回后不会在桌面通知或旧缓存泄露消息内容。
        notifications = create_notifications_for_users(db, recipient_user_ids=[u.id for u in mentioned],
            title='标注项目沟通提醒', content=f'{message.sender_name} 在项目 {project.order_no} / {project.project_name or "-"} 中 @了你，点击查看消息',
            notification_type='annotation_project_chat_mention', related_project_type='annotation',
            related_entity_id=project_id, commit=False, batch=True)
    from chat_notification_target import link_notifications
    from chat_message_notifications import ordinary_notifications
    notifications.extend(ordinary_notifications(db, 'annotation', project_id, user, [p.id for p in mentioned], message))
    link_notifications(db, notifications, message.id)
    reply_settled = False
    if reply is not None and reply.sender_user_id != user.id:
        from chat_receipt_read import settle_received
        settle_received(db, reply, user.id)
        reply_settled = True
    if commit:
        commit_chat_notifications(db, notifications, message_id=message.id)
        publish(db, project_id, 'message', message.id)
        if reply_settled:
            from chat_receipt_read import notify_settled
            notify_settled(user.id, 'annotation', project_id)
        from project_chat_crud import _broadcast_live_message
        _broadcast_live_message(db, message, 'annotation')
        notify_state(user.id, project_id)
    else:
        db.flush()
        db.info.setdefault('progress_chat_events', []).append((project_id, user.id, message.id, notifications))
    return message_query(db, project_id).filter(ChatProjectMessage.id == message.id).one()


def recall_message(db, project_id, message_id, user):
    require_project(db, project_id, user, lock=True)
    message = message_query(db, project_id).filter(ChatProjectMessage.id == message_id).with_for_update().populate_existing().first()
    if not message:
        raise HTTPException(404, '消息不存在')
    admin = is_admin(db, user)
    if message.recalled_at:
        if message.sender_user_id != user.id:
            raise HTTPException(403, '不能撤回他人的消息')
        return message
    if not can_recall(message, user.id, admin):
        raise HTTPException(403, '只能撤回本人一小时内发送的消息')
    message.recalled_at = chat_now()
    message.recalled_by = user.id
    message.recall_label = (f'{message.sender_name}撤回了一条消息' if message.sender_user_id == user.id
                            else f'管理员{user.full_name or user.username}移除了一条消息')
    message.content = ''
    message.content_json = None
    message.updated_at = chat_now()
    db.query(ChatProjectMessageFavorite).filter_by(message_id=message.id).delete(synchronize_session=False)
    db.query(ChatProjectMessageAcknowledgement).filter_by(message_id=message.id).delete(synchronize_session=False)
    # 兼容历史版本含正文的通知；新的通知本身不写正文。
    db.query(AppNotification).filter_by(related_project_type='annotation', related_entity_id=project_id,
        notification_type='annotation_project_chat_mention').update(
            {'content': '项目沟通消息已更新，点击查看当前消息'}, synchronize_session=False)
    from chat_message_notifications import settle_notifications
    settle_notifications(db, 'annotation', project_id, message=message)
    db.commit()
    publish(db, project_id, 'recall', message.id)
    return message


def edit_message(db, project_id, message_id, user, payload):
    require_project(db, project_id, user, lock=True)
    message = message_query(db, project_id).filter(ChatProjectMessage.id == message_id).with_for_update().populate_existing().first()
    if not message:
        raise HTTPException(404, '消息不存在')
    if message.sender_user_id != user.id:
        raise HTTPException(403, '不能编辑他人的消息')
    if message.recalled_at:
        raise HTTPException(409, '已撤回的消息不能编辑')
    if not can_edit(message, user.id):
        raise HTTPException(403, '只能编辑本人一小时内发送的普通消息')
    next_content = (payload.content or '').strip()
    if not next_content and not message.attachment_links:
        raise HTTPException(422, '消息内容不能为空')
    if next_content != message.content:
        stamp = chat_now()
        message.content = next_content
        message.content_json = None
        message.edited_at = stamp
        message.updated_at = stamp
        db.commit()
        publish(db, project_id, 'edit', message.id)
    return message


def authorize_attachment(db, attachment_id, user):
    attachment = db.get(ChatProjectAttachment, attachment_id)
    if not attachment:
        raise HTTPException(404, '附件不存在')
    from chat_schema import phase_one_ready
    ready = phase_one_ready(db)
    if ready and attachment.direct_conversation_id:
        from direct_chat_service import authorize_attachment as authorize_direct
        return authorize_direct(db, attachment_id, user)
    links = db.query(ChatProjectMessage).join(ChatProjectMessageAttachment,
        ChatProjectMessageAttachment.message_id == ChatProjectMessage.id).filter(
        ChatProjectMessageAttachment.attachment_id == attachment_id).all()
    if not links:
        # 共用附件表也保存工作流交接图片，保留原项目查看权限下的读取能力。
        from workflow_models import WorkflowHandoverAttachment
        if db.query(WorkflowHandoverAttachment).filter_by(attachment_id=attachment_id).first() and can_view(db, user):
            return attachment
        if attachment.uploaded_by != user.id:
            raise HTTPException(403, '没有访问附件的权限')
        if attachment.annotation_project_id:
            require_project(db, attachment.annotation_project_id, user)
    elif not any((not ready or not row.direct_conversation_id) and not row.recalled_at and can_view(db, user) and _can_access_attachment_message(db, row, user) for row in links):
        raise HTTPException(404, '附件已撤回或不可访问')
    return attachment


def _can_access_attachment_message(db, message, user):
    from chat_access_service import is_member
    if message.annotation_project_id:
        return is_member(db, 'annotation', message.annotation_project_id, user)
    if message.project_id:
        return is_member(db, 'translation', message.project_id, user)
    return False
