"""统一会话目录、用户搜索和用户级偏好。"""
from search_matching import keyword_ilike, keyword_or
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from pydantic import Field
from sqlalchemy import BigInteger, column as sql_column, func, or_, and_, values
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, undefer, joinedload, load_only
from database import get_db
from routers.auth import get_current_user
from models import (AppUser, AnnotationChatMember, ChatDirectConversation, ChatDirectMember,
    ChatProjectMemberPref, ChatProjectMessage, ChatProjectMention, TranslationProject, ChatProjectEnabled)
from annotation_models import AnnotationProject
from annotation_schemas import ANNOTATION_PROJECT_STATUSES
from chat_time import api_time, now
from chat_catalog_read import catalog_read
from permission_service import user_has_permission
from notification_ws import broadcast_to_users
import annotation_chat_service as annotation
import direct_chat_service as direct
from chat_schema import phase_one_ready, require_phase_one
from chat_mention_history import list_mentions, mention_count, annotation_mention_counts, decorate_mention_sessions, mention_session_statistics
import chat_session_category_service as session_categories

router = APIRouter(prefix='/chat', tags=['chat_sessions'])
from routers.chat_message_interactions import router as interactions_router
from chat_emojis import router as emojis_router
router.include_router(interactions_router)
router.include_router(emojis_router)


class PresenceRequest(BaseModel):
    user_ids: list[UUID] = Field(min_length=1, max_length=200)


class PresenceHeartbeat(BaseModel):
    client_id: UUID
    sequence: int = Field(ge=1, le=2147483647)
    active: bool = True


@router.post('/presence/heartbeat')
def desktop_heartbeat(payload: PresenceHeartbeat, request: Request,
                      db=Depends(get_db), user=Depends(get_current_user)):
    from attendance_service import desktop_request
    from chat_presence_registry import record
    if not user.is_active or user.is_deleted:
        raise HTTPException(403, '账号已停用')
    if not desktop_request(request):
        return dict(recorded=False)
    return dict(recorded=record(db, user.id, payload.client_id, payload.sequence, payload.active))


@router.post('/presence')
def desktop_presence(payload: PresenceRequest, db=Depends(get_db), user=Depends(get_current_user)):
    if not user.is_active:
        raise HTTPException(403, '账号已停用')
    people = db.query(AppUser).filter(AppUser.id.in_(set(payload.user_ids)), AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).all()
    ids = [person.id for person in people]
    from notification_ws import notification_manager
    local_statuses = notification_manager.desktop_presence(ids)
    from chat_presence_registry import desktop_presence as shared_presence
    statuses = shared_presence(db, ids)
    for uid in ids:
        if local_statuses[str(uid)]:
            statuses[str(uid)] = True
    from chat_work_presence import work_presence
    schedules = work_presence(db, people)
    return api_time(dict(checked_at=now(), items=[dict(
        user_id=str(uid), desktop_online=statuses[str(uid)], **schedules[str(uid)]) for uid in ids]))


@router.get('/messages/search')
def global_message_search(keyword: str = Query('', max_length=200), offset: int = Query(0, ge=0),
                          limit: int = Query(30, ge=1, le=100), favorites_only: bool = False, tag_id: UUID | None = None, db=Depends(get_db), user=Depends(get_current_user)):
    from chat_global_search import search_messages
    return search_messages(db, user, keyword, offset=offset, limit=limit, favorites_only=favorites_only, tag_id=tag_id)

DIRECTORY_LIMIT = 1000
RECENT_LIMIT = 8


class ConversationInviteWrite(BaseModel):
    user_ids: list[UUID]


def _require_participant_scope(db, user, kind, conversation_id):
    if kind == 'discussion':
        import discussion_chat_service
        return discussion_chat_service.require_room(db, user, conversation_id)
    from chat_access_service import require_member
    require_member(db, kind, conversation_id, user)
    if not annotation.can_view(db, user):
        raise HTTPException(403, '没有项目沟通权限')


@router.get('/conversations/{kind}/{conversation_id}/participants')
def conversation_participants(kind: Literal['annotation', 'translation', 'discussion'], conversation_id: UUID,
                              db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    room = _require_participant_scope(db, user, kind, conversation_id)
    from chat_access_service import member_ids
    ids = member_ids(db, kind, conversation_id)
    users = db.query(AppUser).order_by(AppUser.full_name, AppUser.username).all()
    import discussion_chat_service
    candidates = [row for row in users if row.is_active and row.id not in ids]
    if room is None:
        allowed = annotation.project_chat_eligible_ids(db, {row.id for row in candidates}, allow_annotation_department=True)
        eligible = [row for row in candidates if row.id in allowed]
    else:
        eligible = [row for row in candidates if discussion_chat_service.can_view_room(db, row, room)]
    from chat_mention_recipients import member_departments
    groups = member_departments(db, ids)
    item = lambda row: dict(id=row.id, name=row.full_name or row.username, username=row.username, mention_departments=groups.get(row.id, []))
    return dict(members=[item(row) for row in users if row.id in ids], eligible_users=[item(row) for row in eligible])


@router.get('/conversations/{kind}/{conversation_id}/work-report-context')
def conversation_work_report_context(kind: Literal['annotation','translation','discussion','direct'], conversation_id: UUID,
                                     db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if not any(user_has_permission(db,user.id,permission) for permission in ('reports:read','reports:write')):
        raise HTTPException(403,'没有工作报告权限')
    from chat_project_views import work_report_context
    return work_report_context(db,user,kind,conversation_id)


@router.get('/conversations/{kind}/{conversation_id}/progress-context')
def conversation_progress_context(kind: Literal['annotation','translation','discussion','direct'], conversation_id: UUID,
                                  db: Session=Depends(get_db),user: AppUser=Depends(get_current_user)):
    if not user_has_permission(db,user.id,'projects:write'):
        raise HTTPException(403,'没有项目进度编辑权限')
    from chat_project_views import work_report_context
    return work_report_context(db,user,kind,conversation_id)


@router.get('/conversations/{kind}/{conversation_id}/project-context')
def conversation_project_context(kind: Literal['annotation','translation','discussion','direct'], conversation_id: UUID,
                                 db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from chat_project_views import work_report_context
    from client_conversion_chat import conversation_conversion
    context = work_report_context(db, user, kind, conversation_id)
    if context.get('project'):
        context['client_conversion'] = conversation_conversion(db, kind, conversation_id, context['project'])
    return context


@router.get('/conversations/{kind}/{conversation_id}/deadline-context')
def conversation_deadline_context(kind:Literal['annotation','translation','discussion','direct'],conversation_id:UUID,
                                  db:Session=Depends(get_db),user:AppUser=Depends(get_current_user)):
    from chat_project_views import work_report_context
    from models import TranslationProject
    from annotation_progress_time import business_datetime
    context=work_report_context(db,user,kind,conversation_id).get('project')
    if not context or context['type']!='translation':return dict(applicable=False)
    from sqlalchemy.orm import joinedload
    project=db.query(TranslationProject).options(joinedload(TranslationProject.client),joinedload(TranslationProject.sub_client)).filter(TranslationProject.id==UUID(context['id'])).one()
    client,sub_client=project.client,project.sub_client
    return dict(applicable=True,deadline=business_datetime(project.customer_deadline_time).isoformat() if project.customer_deadline_time else None,
                order_no=project.order_no,project_name=project.project_name,language_pair=project.language_pair,service_content=project.service_content,
                client_name=client.client_name if client else None,client_short_name=client.client_short_name if client else None,
                sub_client_name=sub_client.client_name if sub_client else None,
                 sub_client_short_name=sub_client.client_short_name if sub_client else None)


@router.post('/conversations/{kind}/{conversation_id}/invitations')
def conversation_invite(kind: Literal['translation', 'discussion'], conversation_id: UUID, payload: ConversationInviteWrite,
                        db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    room = _require_participant_scope(db, user, kind, conversation_id)
    if not payload.user_ids or len(payload.user_ids) > 1000:
        raise HTTPException(422, '每次请选择1至1000位人员')
    targets = db.query(AppUser).filter(AppUser.id.in_(set(payload.user_ids)), AppUser.is_active.is_(True)).all()
    import discussion_chat_service
    if len(targets) != len(set(payload.user_ids)) or any(not (discussion_chat_service.can_view_room(db, target, room) if kind == 'discussion' else annotation.can_view(db, target)) for target in targets):
        raise HTTPException(422, '邀请对象已停用或没有相应模块权限')
    from chat_access_service import MEMBERS
    model, column = MEMBERS[kind]
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert_member = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
    for target in targets:
        db.execute(insert_member(model).values(**{column.key: conversation_id, 'user_id': target.id,
            'pinned': False, 'starred': False, 'last_read_id' if kind == 'discussion' else 'last_read_sequence': 0}).on_conflict_do_nothing())
    db.commit()
    from chat_metadata_cache import invalidate
    invalidate('members', db=db)
    invalidate('room_specs', db=db)
    invalidate('discussion_eligible', db=db)
    broadcast_to_users([user.id, *[target.id for target in targets]], {'type': 'chat_sessions_changed'})
    return conversation_participants(kind, conversation_id, db, user)


@router.post('/conversations/{kind}/{conversation_id}/participants/remove')
def conversation_remove_participants(kind: Literal['annotation', 'translation', 'discussion'], conversation_id: UUID,
                                    payload: ConversationInviteWrite, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if not payload.user_ids or len(payload.user_ids) > 1000:
        raise HTTPException(422, '请选择需要移出的参与人')
    if user.id in payload.user_ids:
        raise HTTPException(400, '不能通过删除参与人移出自己')
    if kind == 'annotation':
        annotation.require_project(db, conversation_id, user, lock=True)
    else:
        _require_participant_scope(db, user, kind, conversation_id)
        if kind == 'translation':
            db.query(TranslationProject).filter_by(id=conversation_id).with_for_update().first()
    from chat_access_service import MEMBERS, member_ids, require_member
    require_member(db, kind, conversation_id, user)
    before = member_ids(db, kind, conversation_id)
    targets = set(payload.user_ids)
    if not targets.issubset(before):
        raise HTTPException(400, '部分人员已经不在会话中，请刷新后重试')
    model, column = MEMBERS[kind]
    db.query(model).filter(column == conversation_id, model.user_id.in_(targets)).delete(synchronize_session=False)
    db.commit()
    from chat_metadata_cache import invalidate
    invalidate('members', db=db)
    invalidate('room_specs', db=db)
    invalidate('discussion_eligible', db=db)
    broadcast_to_users(list(before), {'type': 'chat_sessions_changed'})
    broadcast_to_users(list(targets), {'type': 'chat_conversation_removed', 'projectType': kind, 'projectId': str(conversation_id)})
    if kind == 'annotation':
        annotation.publish(db, conversation_id, 'members')
        for uid in targets:
            annotation.notify_state(uid, conversation_id)
    return {'removed_count': len(targets)}


@router.post('/conversations/{kind}/{conversation_id}/participants/leave')
def conversation_leave(kind: Literal['annotation', 'translation', 'discussion'], conversation_id: UUID,
                       db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if kind == 'annotation':
        annotation.require_project(db, conversation_id, user, lock=True)
    else:
        _require_participant_scope(db, user, kind, conversation_id)
        if kind == 'translation':
            db.query(TranslationProject).filter_by(id=conversation_id).with_for_update().first()
    from chat_access_service import MEMBERS, member_ids
    before = member_ids(db, kind, conversation_id)
    model, column = MEMBERS[kind]
    db.query(model).filter(column == conversation_id, model.user_id == user.id).delete(synchronize_session=False)
    db.commit()
    from chat_metadata_cache import invalidate
    invalidate('members', db=db)
    invalidate('room_specs', db=db)
    invalidate('discussion_eligible', db=db)
    broadcast_to_users(list(before), {'type': 'chat_sessions_changed'})
    broadcast_to_users([user.id], {'type': 'chat_conversation_removed', 'projectType': kind, 'projectId': str(conversation_id)})
    if kind == 'annotation':
        annotation.publish(db, conversation_id, 'members')
    return {'left': True}


def _department(value):
    text = (value or '').strip()
    return text or None


def _user_item(row, conversation_id=None):
    item = {'id': row.id, 'name': row.full_name or row.username, 'username': row.username, 'department': _department(row.department)}
    if conversation_id:
        item['conversation_id'] = conversation_id
    return item


def _peer_id(row, user_id):
    return row.user_high_id if row.user_low_id == user_id else row.user_low_id


def _direct_conversations(db, user):
    if not phase_one_ready(db):
        return []
    return db.query(ChatDirectConversation).filter(or_(
        ChatDirectConversation.user_low_id == user.id, ChatDirectConversation.user_high_id == user.id)).all()


def _recent_contacts(db, user, conversations):
    ordered = sorted((row for row in conversations if row.last_message_at), key=lambda row: (row.last_message_at, row.id), reverse=True)
    peer_ids = [_peer_id(row, user.id) for row in ordered]
    active = {uid for (uid,) in db.query(AppUser.id).filter(AppUser.id.in_(peer_ids), AppUser.is_active.is_(True))} if peer_ids else set()
    result = []
    for row in ordered:
        peer = _peer_id(row, user.id)
        if peer not in active:
            continue
        result.append({'user_id': peer, 'conversation_id': row.id, 'last_message_at': api_time(row.last_message_at)})
        if len(result) >= RECENT_LIMIT:
            break
    return result


@router.get('/users')
def users(keyword: str = '', limit: int = Query(50, ge=1, le=100), scope: str = Query('search'), db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    conversations = _direct_conversations(db, user)
    recent = _recent_contacts(db, user, conversations)
    if scope == 'recent':
        return {'recent': recent}
    query = db.query(AppUser).filter(AppUser.is_active.is_(True), AppUser.id != user.id)
    if keyword.strip():
        text = '%' + keyword.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(AppUser.full_name, _search_part, escape='\\'),
            keyword_ilike(AppUser.username, _search_part, escape='\\'),
            keyword_ilike(AppUser.department, _search_part, escape='\\'),
        ), text))
    if scope == 'directory':
        department_key = func.nullif(func.btrim(AppUser.department), '')
        query = query.order_by(department_key.asc().nullslast(), AppUser.full_name.asc().nullslast(), AppUser.username.asc(), AppUser.id.asc())
        cap = DIRECTORY_LIMIT
    else:
        query = query.order_by(AppUser.full_name.asc().nullslast(), AppUser.username.asc(), AppUser.id.asc())
        cap = limit
    conversation_ids = {_peer_id(row, user.id): row.id for row in conversations}
    items = [_user_item(row, conversation_ids.get(row.id)) for row in query.limit(cap)]
    return {
        'items': items,
        'recent': recent,
        'self': _user_item(user),
        'truncated': scope == 'directory' and len(items) >= DIRECTORY_LIMIT,
    }


def summaries(db, column, ids, baselines, user_id):
    from models import AppNotification, ChatProjectMessageAcknowledgement as Ack, ChatMentionNotificationTarget as Target
    if not ids:
        return {}
    # direct_conversation_id 为延迟列，下方按会话归组时需要读取，随最新消息一次取回。
    if db.get_bind().dialect.name == 'postgresql':
        last = (
            db.query(ChatProjectMessage)
            .options(undefer(column))
            .filter(column.in_(ids), ChatProjectMessage.message_type == 'user')
            .distinct(column)
            .order_by(column, ChatProjectMessage.sequence_no.desc())
            .all()
        )
    else:
        latest = db.query(column.label('scope_id'), func.max(ChatProjectMessage.sequence_no).label('seq')).filter(column.in_(ids), ChatProjectMessage.message_type == 'user').group_by(column).subquery()
        last = db.query(ChatProjectMessage).options(undefer(column)).join(latest, and_(column == latest.c.scope_id, ChatProjectMessage.sequence_no == latest.c.seq)).all()
    last_mentions = {mid for (mid,) in db.query(ChatProjectMention.message_id).filter(
        ChatProjectMention.message_id.in_([row.id for row in last]),
        ChatProjectMention.mentioned_user_id == user_id)} if last else set()
    # 通过基线表关联未读序号，避免数百个 OR 分支触发昂贵的查询规划与 JIT。
    read_baselines = values(
        sql_column('scope_id', column.type),
        sql_column('last_read_sequence', BigInteger),
    ).data(list(baselines.items())).cte('session_read_baselines')
    unread_query = db.query(column, ChatProjectMessage.sequence_no, ChatProjectMessage.id,
        ChatProjectMention.mentioned_user_id, ChatProjectMessage.event_data['mention_all'].as_boolean()).join(
        read_baselines, column == read_baselines.c.scope_id).outerjoin(ChatProjectMention,
        and_(ChatProjectMention.message_id == ChatProjectMessage.id, ChatProjectMention.mentioned_user_id == user_id)).outerjoin(
        Ack, and_(Ack.message_id == ChatProjectMessage.id, Ack.user_id == user_id)).filter(
        column.in_(ids), Ack.message_id.is_(None), ChatProjectMessage.message_type == 'user',
        ChatProjectMessage.recalled_at.is_(None), ChatProjectMessage.sender_user_id != user_id,
        ChatProjectMessage.sequence_no > read_baselines.c.last_read_sequence)
    replied_messages = db.query(ChatProjectMessage.reply_to_message_id.label('message_id')).filter(
        column.in_(ids),
        ChatProjectMessage.sender_user_id == user_id,
        ChatProjectMessage.reply_to_message_id.is_not(None),
        ChatProjectMessage.recalled_at.is_(None),
    ).distinct().subquery()
    unread_query = unread_query.outerjoin(
        replied_messages, replied_messages.c.message_id == ChatProjectMessage.id,
    ).filter(replied_messages.c.message_id.is_(None))
    if phase_one_ready(db):
        # 批量关联本人的已读通知，避免 OR 内相关子查询产生昂贵的 JIT 编译。
        read_notifications = db.query(Target.message_id).join(AppNotification,
            AppNotification.id == Target.notification_id).filter(
            AppNotification.recipient_user_id == user_id, AppNotification.is_read.is_(True)).distinct().subquery()
        unread_query = unread_query.outerjoin(read_notifications,
            read_notifications.c.message_id == ChatProjectMessage.id).filter(read_notifications.c.message_id.is_(None))
    from chat_receipt_read import viewed
    unread_rows = unread_query.filter(~viewed(db,ChatProjectMessage,user_id)).order_by(ChatProjectMessage.sequence_no).all()
    result = {uid: {'unread': 0, 'mention_unread': 0, 'mention_all_unread': 0, 'mention_message_ids': [], 'last_message': None} for uid in ids}
    for uid, seq, mid, mentioned, mention_all in unread_rows:
        result[uid]['unread'] += 1
        if mentioned:
            result[uid]['mention_unread'] += 1
            if mention_all:
                result[uid]['mention_all_unread'] += 1
            else:
                result[uid].setdefault('first_personal_mention_id', mid)
            result[uid]['mention_message_ids'].append(mid)
    for row in last:
        result[getattr(row, column.key)]['last_message'] = {'id': row.id,
            'preview': row.recall_label if row.recalled_at else ' '.join(row.content.split())[:140] or '[附件]',
            'sender_name': row.sender_name, 'created_at': api_time(row.created_at),
            'mentions_me': not row.recalled_at and row.id in last_mentions,
            'mention_all': not row.recalled_at and row.id in last_mentions and (row.event_data or {}).get('mention_all') is True}
    from chat_mention_history import attach_unread_previews
    attach_unread_previews(db, result.values(), ChatProjectMessage, lambda mid: mid)
    return result


def decorate_member_counts(db, rows):
    from chat_access_service import MEMBERS
    for kind, (model, column) in MEMBERS.items():
        ids = {UUID(str(row['project_id'])) for row in rows if row['kind'] == kind}
        if not ids:
            continue
        counts = {str(pid): count for pid, count in db.query(column, func.count(model.user_id)).join(AppUser, AppUser.id == model.user_id).filter(
            column.in_(ids), AppUser.is_active.is_(True)).group_by(column).all()}
        for row in rows:
            if row['kind'] == kind:
                row['member_count'] = counts.get(str(row['project_id']), 0)


def annotation_sessions_query(db, user, ready):
    from workflow_models import ProjectWorkbenchResponsibility as Responsibility
    manages_project = AnnotationProject.workbench_responsibilities.any(and_(
        Responsibility.role_code == 'project_manager', Responsibility.assignee_id == user.id))
    mentioned_projects = db.query(ChatProjectMessage.annotation_project_id).join(ChatProjectMention,
        ChatProjectMention.message_id == ChatProjectMessage.id).outerjoin(AnnotationChatMember,
        and_(AnnotationChatMember.project_id == ChatProjectMessage.annotation_project_id,
             AnnotationChatMember.user_id == user.id)).filter(
        ChatProjectMention.mentioned_user_id == user.id, ChatProjectMessage.recalled_at.is_(None),
        ChatProjectMessage.sequence_no > func.coalesce(AnnotationChatMember.last_read_sequence, 0))
    conditions = [AnnotationChatMember.following.is_(True), AnnotationProject.id.in_(mentioned_projects)]
    if ready:
        conditions.extend([AnnotationChatMember.pinned.is_(True), AnnotationChatMember.starred.is_(True)])
    query = db.query(AnnotationProject, AnnotationChatMember, manages_project.label('is_project_manager')).join(
        AnnotationChatMember, and_(AnnotationChatMember.project_id == AnnotationProject.id,
                                  AnnotationChatMember.user_id == user.id)).filter(or_(*conditions))
    if ready:
        query = query.options(undefer(AnnotationChatMember.pinned), undefer(AnnotationChatMember.starred))
    return query


def translation_sessions_query(db, user):
    from chat_access_service import visible_ids
    prefs = db.query(ChatProjectMemberPref.project_id).filter_by(user_id=user.id)
    return db.query(TranslationProject).filter(TranslationProject.id.in_(visible_ids(db, 'translation', user))).outerjoin(
        ChatProjectEnabled, ChatProjectEnabled.project_id == TranslationProject.id).filter(or_(
        ChatProjectEnabled.enabled.is_(True), TranslationProject.id.in_(prefs),
        TranslationProject.created_by == user.id, TranslationProject.id.in_(db.query(
            ChatProjectMessage.project_id).filter(ChatProjectMessage.project_id.is_not(None),
                                                 ChatProjectMessage.message_type == 'user'))))


def direct_sessions_query(db, user):
    return db.query(ChatDirectConversation, ChatDirectMember).join(ChatDirectMember,
        ChatDirectMember.conversation_id == ChatDirectConversation.id).filter(
        ChatDirectMember.user_id == user.id, ChatDirectMember.hidden_at.is_(None),
        or_(ChatDirectConversation.user_low_id == user.id, ChatDirectConversation.user_high_id == user.id))


def can_read_all_sessions(user):
    return bool(user.is_active and not user.is_deleted and
                (user.username or '').casefold() in {'williamzhao', 'lulu'})


@router.post('/sessions/read-all')
def read_all_sessions(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if not can_read_all_sessions(user):
        raise HTTPException(403, '当前账号无权使用全部已读')
    from chat_read_all import read_all
    user_id = user.id
    count = read_all(db, user)
    db.commit()
    broadcast_to_users([user_id], {'type': 'chat_sessions_changed', 'kind': 'read_all'})
    return {'updated': count}


@router.get('/sessions')
def session_catalog(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    return sessions(db, user, recent_only=True)


@router.get('/sessions/updates')
@catalog_read
def session_updates(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user), *,
                    keys: str = Query(min_length=1, max_length=587)):
    parts = keys.split(',')
    if len(parts) > 12:
        raise HTTPException(422, '一次最多刷新 12 个会话')
    scope = {}
    try:
        for key in parts:
            kind, project_id = key.split(':', 1)
            if kind not in {'annotation', 'translation', 'direct', 'discussion'}:
                raise ValueError(kind)
            scope.setdefault(kind, set()).add(UUID(project_id))
    except ValueError:
        raise HTTPException(422, '会话标识无效') from None

    ready = phase_one_ready(db)
    rows = session_rows(db, user, ready, recent_only=True, scope=scope)
    mention_stats = mention_session_statistics(db, user, scope=scope)
    if rows:
        decorate_mention_sessions(db, user, rows, mention_stats)
    return {'items': rows, 'mention_session_counts': mention_session_counts(mention_stats), 'phase_one_enabled': ready}


@catalog_read
def sessions(db, user, *, recent_only=False):
    ready = phase_one_ready(db)
    mention_stats = mention_session_statistics(db, user)
    history_total = sum(count for count, _stamp in mention_stats.values())
    annotation_counts = [dict(project_id=UUID(pid), count=count) for (kind, pid), (count, _stamp) in mention_stats.items() if kind == 'annotation']
    rows = session_rows(db, user, ready, recent_only=recent_only)
    decorate_mention_sessions(db, user, rows, mention_stats)
    return {'phase_one_enabled': ready, 'can_read_all_sessions': can_read_all_sessions(user),
            'items': rows, 'session_categories': session_categories.catalog(db, user),
            'total': sum(row['unread'] for row in rows), 'mention_history_total': history_total,
            'annotation_mention_counts': annotation_counts, 'mention_session_counts': mention_session_counts(mention_stats),
            'mention_total': sum(row['mention_unread'] for row in rows)}


def mention_session_counts(stats):
    return [{'key': f'{kind}:{project_id}', 'count': count}
            for (kind, project_id), (count, _stamp) in stats.items()]


def session_rows(db, user, ready, *, recent_only, scope=None):
    from chat_session_activity import active_project_scope
    from models import Client
    import discussion_chat_service

    rows = []
    if (scope is None or 'annotation' in scope) and annotation.can_view(db, user):
        projects_query = annotation_sessions_query(db, user, ready).options(load_only(
            AnnotationProject.id, AnnotationProject.project_name, AnnotationProject.order_no,
            AnnotationProject.project_status, AnnotationProject.created_by, AnnotationProject.client_manager_id))
        if scope is not None:
            projects_query = projects_query.filter(AnnotationProject.id.in_(scope['annotation']))
        if recent_only:
            projects_query = projects_query.filter(active_project_scope(db,
                ChatProjectMessage.annotation_project_id, AnnotationProject.id,
                AnnotationChatMember.last_read_sequence, user.id,
                pinned=AnnotationChatMember.pinned if ready else None,
                starred=AnnotationChatMember.starred if ready else None))
        projects = projects_query.all()
        stats = summaries(db, ChatProjectMessage.annotation_project_id, [p.id for p, m, _ in projects], {p.id: m.last_read_sequence if m else 0 for p, m, _ in projects}, user.id)
        for p, m, is_project_manager in projects:
            rows.append(dict(key=f'annotation:{p.id}', kind='annotation', project_id=p.id, title=p.project_name or '未命名项目',
                subtitle=p.order_no, project_status=p.project_status, is_project_manager=is_project_manager,
                following=bool(m and m.following), pinned=bool(ready and m and m.pinned), starred=bool(ready and m and m.starred), is_creator=user.id in (p.created_by, p.client_manager_id), **stats[p.id]))
    if ready and (scope is None or 'translation' in scope) and annotation.can_view(db, user):
        projects_query = (translation_sessions_query(db, user)
            .options(load_only(TranslationProject.id, TranslationProject.order_no, TranslationProject.project_name,
                               TranslationProject.created_by, TranslationProject.project_manager_id),
                     joinedload(TranslationProject.client).load_only(Client.client_short_name, Client.client_name))
            .outerjoin(ChatProjectMemberPref, and_(
                ChatProjectMemberPref.project_id == TranslationProject.id,
                ChatProjectMemberPref.user_id == user.id))
            .add_entity(ChatProjectMemberPref))
        if scope is not None:
            projects_query = projects_query.filter(TranslationProject.id.in_(scope['translation']))
        if recent_only:
            projects_query = projects_query.filter(active_project_scope(db,
                    ChatProjectMessage.project_id, TranslationProject.id,
                    ChatProjectMemberPref.last_read_sequence, user.id,
                    pinned=ChatProjectMemberPref.pinned, starred=ChatProjectMemberPref.starred))
        projects = projects_query.all()
        stats = summaries(db, ChatProjectMessage.project_id, [p.id for p, _ in projects],
                          {p.id: m.last_read_sequence if m else 0 for p, m in projects}, user.id)
        for p, m in projects:
            customer = (p.client.client_short_name or p.client.client_name or '') if p.client else ''
            client_name = customer.strip()
            title = ' · '.join(part for part in (client_name, p.project_name or '未命名项目') if part)
            rows.append(dict(key=f'translation:{p.id}', kind='translation', project_id=p.id, title=title, customer_name=customer,
                subtitle=p.order_no, pinned=bool(m and m.pinned), starred=bool(m and m.starred),
                is_creator=user.id in (p.created_by, p.project_manager_id), **stats[p.id]))
    if ready and (scope is None or 'direct' in scope):
        conversations_query = direct_sessions_query(db, user)
        if scope is not None:
            conversations_query = conversations_query.filter(ChatDirectConversation.id.in_(scope['direct']))
        if recent_only:
            conversations_query = conversations_query.filter(active_project_scope(db,
                ChatProjectMessage.direct_conversation_id, ChatDirectConversation.id,
                ChatDirectMember.last_read_sequence, user.id, pinned=ChatDirectMember.pinned,
                starred=ChatDirectMember.starred))
        conversations = conversations_query.all()
        target_ids = [p.user_high_id if p.user_low_id == user.id else p.user_low_id for p, m in conversations]
        targets = {u.id: u for u in db.query(AppUser.id, AppUser.full_name, AppUser.username,
            AppUser.department, AppUser.is_active).filter(AppUser.id.in_(target_ids))} if target_ids else {}
        stats = summaries(db, ChatProjectMessage.direct_conversation_id, [p.id for p, m in conversations], {p.id: m.last_read_sequence for p, m in conversations}, user.id)
        for p, m in conversations:
            target = targets[p.user_high_id if p.user_low_id == user.id else p.user_low_id]
            rows.append(dict(key=f'direct:{p.id}', kind='direct', project_id=p.id, title=target.full_name or target.username,
                subtitle=((target.department or '').strip() + ('' if target.is_active else '（账号已停用）')), department=_department(target.department), pinned=m.pinned, starred=m.starred, is_creator=False, **stats[p.id]))
    if scope is None or 'discussion' in scope:
        rows.extend(discussion_chat_service.catalog(db, user, recent_only=recent_only,
                                                  room_ids=scope['discussion'] if scope is not None else None))
    from chat_project_views import decorate_sessions as decorate_project_views
    decorate_project_views(db, user, rows)
    decorate_member_counts(db, rows)
    session_categories.decorate_sessions(db, rows)
    return rows


@router.get('/sessions/history')
def session_history(keyword: str = Query('', max_length=200), offset: int = Query(0, ge=0),
                    limit: int = Query(30, ge=1, le=100), mine: bool = False, groups_only: bool = False, db: Session = Depends(get_db),
                    user: AppUser = Depends(get_current_user),
                    translation_statuses: str = '', annotation_statuses: str = '',
                    interpretation_statuses: str = '', recruitment_statuses: str = ''):
    return _history(db, user, keyword, offset, limit, mine, groups_only, translation_statuses,
                    annotation_statuses, interpretation_statuses, recruitment_statuses)


class TaggedHistoryRequest(BaseModel):
    session_keys: list[str] | None = Field(default=None, max_length=20000)
    hidden_folders: list[UUID] = Field(default_factory=list, max_length=20000)
    hidden_sessions: list[str] = Field(default_factory=list, max_length=1000)
    keyword: str = Field(default='', max_length=200)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=30, ge=1, le=100)
    mine: bool = False
    translation_statuses: str = ''
    annotation_statuses: str = ''
    interpretation_statuses: str = ''
    recruitment_statuses: str = ''


@router.post('/sessions/history/filtered')
@router.post('/sessions/history/tagged')
def tagged_history(payload: TaggedHistoryRequest, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    try:
        for key in (payload.session_keys or []) + payload.hidden_sessions:
            kind, uid = key.split(':', 1)
            if kind not in ('annotation', 'translation', 'discussion'):
                raise ValueError
            UUID(uid)
    except ValueError:
        raise HTTPException(422, '筛选中的群聊标识无效') from None
    return _history(db, user, groups_only=True, **payload.model_dump())


def _history(db, user, keyword, offset, limit, mine, groups_only, translation_statuses,
             annotation_statuses, interpretation_statuses, recruitment_statuses, session_keys=None,
             hidden_folders=None, hidden_sessions=None):
    from chat_session_history import history_page
    filters = {'translation': translation_statuses, 'annotation': annotation_statuses,
               'interpretation': interpretation_statuses, 'recruitment': recruitment_statuses}
    statuses = {}
    for kind, raw in filters.items():
        if len(raw) > 2000 or raw.count(',') >= 50:
            raise HTTPException(422, '项目状态筛选项过多')
        statuses[kind] = {value.strip() for value in raw.split(',') if value.strip()}
    return history_page(db, user, keyword=keyword, offset=offset, limit=limit, mine=mine,
                        groups_only=groups_only, statuses=statuses, session_keys=session_keys,
                        hidden_folders=hidden_folders, hidden_sessions=hidden_sessions)


@router.get('/mentions')
def mentions(keyword: str = Query('', max_length=200), before: str | None = Query(None,max_length=400),
             limit: int = Query(50, ge=1, le=100), project_type: Literal['annotation', 'translation', 'discussion', 'direct'] | None = None,
             project_status: str | None = None, project_id: UUID | None = None,
             sort: Literal['time_desc', 'time_asc', 'customer_asc', 'customer_desc', 'session_desc'] = 'time_desc',
             history_range: Literal['today', 'yesterday', 'week', 'month', 'all'] | None = None,
             mention_kind: Literal['personal', 'all'] | None = None,
             sender_id: UUID | None = None,
             sender_name: str | None = Query(None,max_length=255), sender_names: str | None = Query(None,max_length=20000), include_senders: bool = False,
             db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    selected_senders = None
    if sender_names:
        import json
        try:
            selected_senders = json.loads(sender_names)
        except (ValueError, TypeError):
            raise HTTPException(422, '发送人筛选格式不正确')
        if not isinstance(selected_senders, list) or len(selected_senders)>200 or any(not isinstance(name,str) or not name or len(name)>255 for name in selected_senders):
            raise HTTPException(422, '发送人筛选格式不正确')
    if project_id is not None and project_type is None:
        raise HTTPException(422, '指定项目时必须同时指定项目类型')
    if project_status is not None and project_status not in ANNOTATION_PROJECT_STATUSES:
        raise HTTPException(422, '无效的标注项目状态')
    if project_status and project_type == 'translation':
        raise HTTPException(422, '标注项目状态不能用于笔译项目')
    return list_mentions(db, user, keyword=keyword, before=before, limit=limit,
                         project_type=project_type, project_status=project_status, project_id=project_id,
                         sort=sort, history_range=history_range, mention_kind=mention_kind, sender_id=sender_id,
                         sender_name=sender_name, sender_names=selected_senders, include_senders=include_senders)


@router.get('/mentions/senders')
def mention_senders(keyword: str = Query('', max_length=200),
                    project_type: Literal['annotation', 'translation', 'discussion', 'direct'] | None = None,
                    project_status: str | None = None, project_id: UUID | None = None,
                    mention_kind: Literal['personal', 'all'] | None = None,
                    db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if project_id is not None and project_type is None:
        raise HTTPException(422, '指定项目时必须同时指定项目类型')
    if project_status is not None and project_status not in ANNOTATION_PROJECT_STATUSES:
        raise HTTPException(422, '无效的标注项目状态')
    if project_status and project_type == 'translation':
        raise HTTPException(422, '标注项目状态不能用于笔译项目')
    from chat_mention_history import list_mention_senders
    return list_mention_senders(db, user, keyword=keyword, project_type=project_type,
                                project_status=project_status, project_id=project_id, mention_kind=mention_kind)


class PreferenceRequest(BaseModel):
    pinned: bool | None = None
    starred: bool | None = None
    mark_read: bool = False
    read_message_id: UUID | None = None


@router.put('/sessions/{kind}/{project_id}/preferences')
def preferences(kind: str, project_id: UUID, payload: PreferenceRequest, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    ready = phase_one_ready(db)
    updates_read = payload.mark_read or payload.read_message_id is not None
    if not ready and (kind != 'annotation' or payload.pinned is not None or payload.starred is not None):
        require_phase_one(db)
    if kind == 'direct':
        direct.require_project(db, project_id, user)
        member_model = ChatDirectMember
        column = ChatProjectMessage.direct_conversation_id
    elif kind == 'annotation':
        annotation.require_project(db, project_id, user)
        member_model = AnnotationChatMember
        column = ChatProjectMessage.annotation_project_id
    elif kind == 'translation':
        from chat_access_service import require_member
        require_member(db, 'translation', project_id, user)
        if not user_has_permission(db, user.id, 'projects:read'):
            raise HTTPException(403, '没有项目查看权限')
        project_query = db.query(TranslationProject).filter_by(id=project_id)
        if not project_query.first():
            raise HTTPException(404, '项目不存在')
        member_model = ChatProjectMemberPref
        column = ChatProjectMessage.project_id
    else:
        raise HTTPException(400, '不支持的会话类型')
    user_id = user.id
    member = db.get(member_model, (project_id, user_id), with_for_update=True, populate_existing=True)
    if member is None:
        raise HTTPException(404, '会话不存在或你不是该会话参与人')
    for field in ('pinned', 'starred'):
        value = getattr(payload, field)
        if value is not None:
            setattr(member, field, value)
    if payload.mark_read:
        member.last_read_sequence = max(member.last_read_sequence, db.query(func.max(ChatProjectMessage.sequence_no)).filter(column == project_id).scalar() or 0)
    elif payload.read_message_id:
        message = db.query(ChatProjectMessage).filter(column == project_id, ChatProjectMessage.id == payload.read_message_id).first()
        if not message:
            raise HTTPException(404, '消息不属于当前会话')
        member.last_read_sequence = max(member.last_read_sequence, message.sequence_no)
    if updates_read:
        from chat_message_notifications import settle_notifications
        settle_notifications(db, kind, project_id, user_id=user_id, sequence=member.last_read_sequence)
    result = {'pinned': bool(ready and member.pinned), 'starred': bool(ready and member.starred),
              'last_read_sequence': member.last_read_sequence}
    db.commit()
    event = {'type': 'chat_sessions_changed', 'projectType': kind, 'projectId': str(project_id),
             'kind': 'read' if updates_read and payload.pinned is None and payload.starred is None else 'state'}
    broadcast_to_users([user_id], event)
    return result


@router.get('/mentions/{notification_id}/target')
def mention_target(notification_id: UUID, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from models import AppNotification
    notification = db.query(AppNotification).filter_by(id=notification_id, recipient_user_id=user.id).first()
    if not notification:
        raise HTTPException(404, '通知不存在')
    from chat_access_service import require_member
    kind = notification.related_project_type
    if kind == 'direct':
        direct.require_project(db, notification.related_entity_id, user)
    if kind in {'annotation', 'translation'}:
        require_member(db, kind, notification.related_entity_id or notification.related_project_id, user)
    if kind == 'discussion':
        import discussion_chat_service
        from discussion_mentions import ready as discussion_mentions_ready
        from discussion_chat_models import DiscussionMention, DiscussionMessage
        discussion_chat_service.require_room(db,user,notification.related_entity_id)
        target=db.query(DiscussionMention).join(DiscussionMessage,DiscussionMessage.id==DiscussionMention.message_id).filter(DiscussionMention.notification_id==notification.id,DiscussionMention.user_id==user.id,DiscussionMessage.room_id==notification.related_entity_id,DiscussionMessage.recalled_at.is_(None)).first() if discussion_mentions_ready(db) else None
        return {'message_id':str(target.message_id) if target else None}
    if phase_one_ready(db):
        from models import ChatMentionNotificationTarget
        target = db.get(ChatMentionNotificationTarget, notification_id)
        if target:
            message = db.get(ChatProjectMessage, target.message_id)
            return {'message_id': message.id if message and not message.recalled_at else None}
    column = ChatProjectMessage.annotation_project_id if notification.related_project_type == 'annotation' else ChatProjectMessage.project_id
    query = db.query(ChatProjectMessage).join(ChatProjectMention).filter(column == (notification.related_entity_id or notification.related_project_id),
        ChatProjectMention.mentioned_user_id == user.id)
    # 通知和消息在同一事务创建，按通知时间定位对应消息，兼容历史通知。
    row = query.filter(ChatProjectMessage.created_at <= notification.created_at).order_by(ChatProjectMessage.sequence_no.desc()).first()
    return {'message_id': row.id if row else None}
