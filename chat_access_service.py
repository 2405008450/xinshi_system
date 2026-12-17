"""会话参与人边界；关注、置顶和项目查看权限不能代替参与人资格。"""
from fastapi import HTTPException
from models import AnnotationChatMember, ChatProjectMemberPref, AppUser
from discussion_chat_models import DiscussionMember


MEMBERS = {
    'annotation': (AnnotationChatMember, AnnotationChatMember.project_id),
    'translation': (ChatProjectMemberPref, ChatProjectMemberPref.project_id),
    'discussion': (DiscussionMember, DiscussionMember.room_id),
}


def visible_ids(db, kind, user):
    if kind == 'direct':
        from models import ChatDirectMember
        return db.query(ChatDirectMember.conversation_id).filter(ChatDirectMember.user_id == user.id)
    model, column = MEMBERS[kind]
    query=db.query(column).filter(model.user_id == user.id)
    if kind=='discussion':
        from technical_task_conversations import restricted_ids
        from technical_task_conversations import can_access
        if not can_access(db,user): query=query.filter(column.notin_(restricted_ids(db)))
    return query


def _cached_restricted_ids(db):
    from chat_metadata_cache import get_or_load
    from technical_task_conversations import restricted_ids
    return get_or_load(db, 'restricted_ids', 'discussion', lambda: frozenset(restricted_ids(db)))


def member_ids(db, kind, conversation_id):
    if kind == 'direct':
        from models import ChatDirectConversation
        row = db.get(ChatDirectConversation, conversation_id)
        return {row.user_low_id, row.user_high_id} if row else set()
    from chat_metadata_cache import get_or_load

    def _load():
        model, column = MEMBERS[kind]
        query = db.query(model.user_id).filter(column == conversation_id)
        if kind == 'discussion':
            from technical_task_conversations import eligible
            if conversation_id in _cached_restricted_ids(db):
                query = query.filter(model.user_id.in_(eligible(db).with_entities(AppUser.id)))
        return frozenset(uid for uid, in query)

    return set(get_or_load(db, 'members', (kind, str(conversation_id)), _load))


def is_member(db, kind, conversation_id, user):
    if not user or not user.is_active:
        return False
    if kind == 'discussion':
        from technical_task_conversations import can_access
        if conversation_id in _cached_restricted_ids(db) and not can_access(db, user):
            return False
    return user.id in member_ids(db, kind, conversation_id)


def require_member(db, kind, conversation_id, user):
    if not is_member(db, kind, conversation_id, user):
        raise HTTPException(404, '会话不存在或你不是该会话参与人')


def invite_mentioned_users(db, kind, conversation_id, actor, targets, baseline=0):
    """显式 @ 的可邀请人员随消息事务入群；发送失败时一并回滚。"""
    require_member(db, kind, conversation_id, actor)
    from annotation_chat_service import project_chat_eligible_ids
    target_ids = {target.id for target in targets}
    if target_ids != project_chat_eligible_ids(db, target_ids, allow_annotation_department=True):
        raise ValueError('被提及的用户已停用或没有项目沟通权限')
    new_ids = target_ids - member_ids(db, kind, conversation_id)
    if new_ids:
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        insert_member = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
        model, _ = MEMBERS[kind]
        defaults = {'following': True} if kind == 'annotation' else {'pinned': False, 'starred': False}
        rows = [dict(project_id=conversation_id, user_id=uid, last_read_sequence=baseline, **defaults)
                for uid in sorted(new_ids)]
        db.execute(insert_member(model).values(rows).on_conflict_do_nothing())
        # 批量邀请绕过 ORM after_flush。推送首条消息及后续 @所有人 都需要最新成员。
        from chat_metadata_cache import invalidate_after_transaction
        invalidate_after_transaction(db, 'members', (kind, str(conversation_id)))
    db.flush()
