"""按当前账号的会话成员关系批量推进已读位置。"""
from uuid import UUID

from sqlalchemy import func

import annotation_chat_service as annotation
import discussion_chat_service as discussion
from chat_access_service import MEMBERS
from chat_message_notifications import settle_notifications
from chat_schema import phase_one_ready
from discussion_chat_delivery import lock_read_delivery, ready as delivery_ready
from discussion_chat_models import DiscussionMessage
from models import AppNotification, ChatDirectConversation, ChatDirectMember, ChatProjectMessage
from permission_service import user_has_permission


def read_all(db, user):
    # 先记录各会话消息上限，更新时不把其后到达的新消息一并标为已读。
    ready = phase_one_ready(db)
    scopes = []
    if annotation.can_view(db, user):
        scopes.append(('annotation', ChatProjectMessage.annotation_project_id))
        if ready and user_has_permission(db, user.id, 'projects:read'):
            scopes.append(('translation', ChatProjectMessage.project_id))
    if ready:
        scopes.append(('direct', ChatProjectMessage.direct_conversation_id))
    if discussion.schema_ready(db):
        scopes.append(('discussion', DiscussionMessage.room_id))

    targets = {}
    for kind, column in scopes:
        direct = kind == 'direct'
        member, key = (ChatDirectMember, ChatDirectMember.conversation_id) if direct else MEMBERS[kind]
        position = member.last_read_id if kind == 'discussion' else member.last_read_sequence
        sequence = DiscussionMessage.id if kind == 'discussion' else ChatProjectMessage.sequence_no
        query = db.query(key, func.max(sequence)).join(column.class_, column == key).filter(
            member.user_id == user.id, sequence > position)
        if direct:
            pair = ChatDirectConversation
            query = query.join(pair, pair.id == key).filter(member.hidden_at.is_(None),
                (pair.user_low_id == user.id) | (pair.user_high_id == user.id))
        if kind == 'discussion':
            rooms = [UUID(room['id']) for room in discussion.visible_room_specs(db, user)]
            query = query.filter(key.in_(rooms))
        limits = dict(query.group_by(key).all())
        if limits:
            targets[kind] = member, key, position.key, limits

    if not targets:
        return 0
    notifications = set(db.query(AppNotification.related_project_type,
        func.coalesce(AppNotification.related_entity_id, AppNotification.related_project_id)).filter(
        AppNotification.recipient_user_id == user.id, AppNotification.is_read.is_(False),
        AppNotification.related_project_type.in_(list(targets))).distinct().all())
    count = 0
    for kind, (member, key, field, limits) in targets.items():
        if kind == 'discussion' and delivery_ready(db):
            for room_id in sorted(limits):
                lock_read_delivery(db, room_id, user.id)
        rows = db.query(member).filter(member.user_id == user.id, key.in_(list(limits))).order_by(
            key).populate_existing().with_for_update().all()
        for row in rows:
            cid = getattr(row, key.key)
            limit = limits[cid]
            if getattr(row, field) >= limit:
                continue
            if kind == 'discussion' or (kind, cid) in notifications:
                settle_notifications(db, kind, cid, user_id=user.id, sequence=limit)
            setattr(row, field, limit)
            count += 1
    return count
