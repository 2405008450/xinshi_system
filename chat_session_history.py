"""按参与人权限分页浏览全部会话，不依赖近期列表或关注状态。"""
from uuid import UUID

from sqlalchemy import String, and_, case, cast, func, literal, select, union_all
from sqlalchemy.orm import aliased, undefer

from annotation_models import AnnotationProject
from business_time import business_iso
from chat_catalog_read import catalog_read
from chat_schema import phase_one_ready
from models import (AppUser, ChatDirectConversation, ChatDirectMember, ChatProjectMessage,
    Client, TranslationProject, AnnotationChatMember, ChatProjectMemberPref)
from chat_access_service import visible_ids
from search_matching import keyword_any
from permission_service import user_has_permission
import annotation_chat_service as annotation
import discussion_chat_service as discussion


def _decorate_last_messages(db, items):
    if not items:
        return
    by_kind = {}
    for item in items:
        by_kind.setdefault(item['kind'], []).append(item)

    for kind, column in (
        ('annotation', ChatProjectMessage.annotation_project_id),
        ('translation', ChatProjectMessage.project_id),
        ('direct', ChatProjectMessage.direct_conversation_id),
    ):
        rows = by_kind.get(kind)
        if not rows:
            continue
        ids = [item['project_id'] for item in rows]
        latest = db.query(column.label('scope_id'), func.max(ChatProjectMessage.sequence_no).label('seq')).filter(
            column.in_(ids), ChatProjectMessage.message_type == 'user'
        ).group_by(column).subquery()
        messages = db.query(ChatProjectMessage).options(undefer(column)).join(
            latest, and_(column == latest.c.scope_id, ChatProjectMessage.sequence_no == latest.c.seq)
        ).all()
        by_id = {getattr(row, column.key): row for row in messages}
        for item in rows:
            msg = by_id.get(item['project_id'])
            if msg:
                item['last_message'] = {
                    'id': msg.id,
                    'sender_name': msg.sender_name,
                    'preview': msg.recall_label if msg.recalled_at else ' '.join(msg.content.split())[:140] or '[附件]',
                    'created_at': business_iso(msg.created_at),
                }

    discussion_rows = by_kind.get('discussion')
    if discussion_rows and discussion.schema_ready(db):
        from discussion_chat_models import DiscussionMessage
        ids = [item['project_id'] for item in discussion_rows]
        maxima = db.query(DiscussionMessage.room_id, func.max(DiscussionMessage.id).label('last_id')).filter(
            DiscussionMessage.room_id.in_(ids)
        ).group_by(DiscussionMessage.room_id).subquery()
        messages = db.query(DiscussionMessage).join(maxima, DiscussionMessage.id == maxima.c.last_id).all()
        by_id = {row.room_id: row for row in messages}
        for item in discussion_rows:
            msg = by_id.get(item['project_id'])
            if msg:
                item['last_message'] = {
                    'id': str(msg.id),
                    'sender_name': msg.sender_name,
                    'preview': '消息已撤回' if msg.recalled_at else msg.content[:140],
                    'created_at': business_iso(msg.created_at),
                }


def list_sessions(db, user, keyword='', offset=0, limit=30, mine=False, groups_only=False):
    if not user.is_active:
        return dict(items=[], total=0)
    ready = phase_one_ready(db)
    is_pg = db.get_bind().dialect.name == 'postgresql'
    queries = []
    protected_rooms = set()
    def preference(member, id_column, target, field):
        if not ready:
            return literal(False).label(field)
        return func.coalesce(select(getattr(member, field)).where(
            id_column == target, member.user_id == user.id).scalar_subquery(), False).label(field)
    for kind, model, allowed in (
        ('annotation', AnnotationProject, annotation.can_view(db, user)),
        ('translation', TranslationProject, ready and user_has_permission(db, user.id, 'projects:read')),
    ):
        if allowed:
            member = AnnotationChatMember if kind == 'annotation' else ChatProjectMemberPref
            message_column = ChatProjectMessage.annotation_project_id if kind == 'annotation' else ChatProjectMessage.project_id
            last_message_at = select(func.max(ChatProjectMessage.created_at)).where(
                message_column == model.id,
                ChatProjectMessage.message_type == 'user',
            ).scalar_subquery().label('last_message_at')
            query = select(literal(kind).label('kind'), cast(model.id, String).label('project_id'),
                model.project_name.label('title'), model.order_no.label('subtitle'),
                preference(member, member.project_id, model.id, 'pinned'),
                preference(member, member.project_id, model.id, 'starred'),
                last_message_at).where(
                    model.id.in_(visible_ids(db, kind, user)))
            if kind == 'translation':
                client_name = func.coalesce(func.nullif(func.trim(Client.client_short_name), ''),
                                            func.nullif(func.trim(Client.client_name), ''))
                project_name = func.coalesce(model.project_name, '未命名项目')
                title = case((client_name.is_not(None), client_name + literal(' · ') + project_name),
                             else_=project_name)
                query = query.with_only_columns(literal(kind).label('kind'),
                    cast(model.id, String).label('project_id'), title.label('title'),
                    model.order_no.label('subtitle'),
                    preference(member, member.project_id, model.id, 'pinned'),
                    preference(member, member.project_id, model.id, 'starred'),
                    last_message_at).outerjoin(Client, Client.id == model.client_id)
            if mine:
                from chat_project_views import mine_condition
                query = query.where(mine_condition(db, kind, model, user))
            queries.append(query)
    if ready and not (mine or groups_only):
        peer = aliased(AppUser)
        direct = ChatDirectConversation
        peer_id = case((direct.user_low_id == user.id, direct.user_high_id), else_=direct.user_low_id)
        direct_last = func.timezone('Asia/Hong_Kong', direct.last_message_at) if is_pg else direct.last_message_at
        queries.append(select(literal('direct').label('kind'), cast(direct.id, String).label('project_id'),
            func.coalesce(peer.full_name, peer.username).label('title'), peer.department.label('subtitle'),
            func.coalesce(ChatDirectMember.pinned, False).label('pinned'),
            func.coalesce(ChatDirectMember.starred, False).label('starred'),
            direct_last.label('last_message_at'))
            .select_from(direct).join(peer, peer.id == peer_id)
            .join(ChatDirectMember, ChatDirectMember.conversation_id == direct.id).where(
                (direct.user_low_id == user.id) | (direct.user_high_id == user.id),
                ChatDirectMember.user_id == user.id, ChatDirectMember.hidden_at.is_(None)))
    if discussion.schema_ready(db):
        from discussion_chat_models import DiscussionMember, DiscussionMessage
        rooms = discussion.visible_room_specs(db, user)
        if mine:
            from chat_project_views import owned_discussion_ids
            owned = owned_discussion_ids(db, user, [room['id'] for room in rooms])
            rooms = [room for room in rooms if room['id'] in owned]
        if rooms:
            protected_rooms = {room['id'] for room in rooms if room.get('deletion_protected')}
            name = case(*[(DiscussionMember.room_id == UUID(room['id']), room['name']) for room in rooms], else_='讨论群')
            discussion_last = select(func.max(DiscussionMessage.created_at)).where(
                DiscussionMessage.room_id == DiscussionMember.room_id,
            ).scalar_subquery()
            discussion_last_at = (func.timezone('Asia/Hong_Kong', discussion_last) if is_pg else discussion_last).label('last_message_at')
            queries.append(select(literal('discussion').label('kind'), cast(DiscussionMember.room_id, String).label('project_id'),
                name.label('title'), literal('讨论群').label('subtitle'),
                func.coalesce(DiscussionMember.pinned, False).label('pinned'),
                func.coalesce(DiscussionMember.starred, False).label('starred'),
                discussion_last_at).where(
                    DiscussionMember.user_id == user.id,
                    DiscussionMember.room_id.in_([UUID(room['id']) for room in rooms]),
                    DiscussionMember.room_id.in_(visible_ids(db, 'discussion', user))))
    if not queries:
        return dict(items=[], total=0)
    directory = union_all(*queries).subquery()
    query = select(directory)
    if keyword.strip():
        query = query.where(keyword_any([directory.c.title, directory.c.subtitle], keyword))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(
        directory.c.pinned.desc(),
        directory.c.last_message_at.desc().nullslast(),
        directory.c.title,
        directory.c.kind,
        directory.c.project_id,
    ).offset(offset).limit(limit)).mappings()
    items = []
    for row in rows:
        project_id = str(UUID(row['project_id']))
        item = {k: v for k, v in row.items() if k != 'last_message_at'}
        item.update(project_id=project_id, key=f"{row['kind']}:{project_id}")
        if row['kind'] == 'discussion':
            item['deletion_protected'] = project_id in protected_rooms
        items.append(item)
    return dict(items=items, total=total)


@catalog_read
def history_page(db, user, keyword='', offset=0, limit=30, mine=False, groups_only=False):
    from chat_project_views import decorate_sessions
    from chat_session_category_service import decorate_sessions as decorate_categories
    from routers.chat_sessions import decorate_member_counts

    result = list_sessions(db, user, keyword, offset, limit, mine, groups_only)
    items = result['items']
    for item in items:
        item['project_id'] = UUID(item['project_id'])
    decorate_sessions(db, user, items)
    decorate_member_counts(db, items)
    decorate_categories(db, items)
    _decorate_last_messages(db, items)
    return dict(result, offset=offset, limit=limit, has_more=offset + len(items) < result['total'])
