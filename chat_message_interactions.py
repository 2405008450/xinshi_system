"""消息引用与真实阅读回执；全部入口遵守当前会话参与人边界。"""
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import inspect, select
from models import AppUser, ChatProjectMessage, ChatProjectMention, ChatDirectMember
from discussion_chat_models import DiscussionMessage, DiscussionMention
from chat_access_service import MEMBERS, member_ids
from chat_message_view_models import ChatMessageView
from chat_time import api_time, now


def scope(db, kind, conversation_id, user):
    if kind == 'direct':
        import direct_chat_service
        direct_chat_service.require_project(db, conversation_id, user)
        recipients = {uid for uid, in db.query(ChatDirectMember.user_id).filter_by(conversation_id=conversation_id)}
    elif kind in MEMBERS:
        from routers.chat_sessions import _require_participant_scope
        _require_participant_scope(db, user, kind, conversation_id)
        recipients = member_ids(db, kind, conversation_id)
    else:
        raise HTTPException(404, '会话不存在')
    recipients = {uid for uid, in db.query(AppUser.id).filter(AppUser.id.in_(recipients), AppUser.is_active.is_(True))}
    if kind == 'discussion':
        return db.query(DiscussionMessage).filter_by(room_id=conversation_id), DiscussionMessage, recipients
    field = {'annotation': ChatProjectMessage.annotation_project_id, 'translation': ChatProjectMessage.project_id, 'direct': ChatProjectMessage.direct_conversation_id}[kind]
    return db.query(ChatProjectMessage).filter(field == conversation_id), ChatProjectMessage, recipients


def message_ids(kind, values):
    try:
        return list(dict.fromkeys(int(value) if kind == 'discussion' else UUID(str(value)) for value in values))
    except (ValueError, TypeError):
        raise HTTPException(400, '消息编号无效')


def sender_id(message, kind):
    return message.sender_id if kind == 'discussion' else message.sender_user_id


def load_mentions(db, kind, rows):
    ids = [row.id for row in rows if row is not None and not row.recalled_at]
    if not ids:
        return {}
    grouped = {}
    if kind == 'discussion':
        import discussion_mentions
        if not discussion_mentions.ready(db):
            return {}
        for row in db.query(DiscussionMention).filter(DiscussionMention.message_id.in_(ids)).order_by(DiscussionMention.user_name, DiscussionMention.user_id).all():
            grouped.setdefault(row.message_id, []).append(dict(
                mentioned_user_id=str(row.user_id),
                mentioned_user_name=row.user_name,
                is_all=bool(row.is_all),
            ))
        return grouped
    for row in db.query(ChatProjectMention).filter(ChatProjectMention.message_id.in_(ids)).order_by(ChatProjectMention.mentioned_user_name, ChatProjectMention.mentioned_user_id).all():
        grouped.setdefault(row.message_id, []).append(dict(
            mentioned_user_id=str(row.mentioned_user_id),
            mentioned_user_name=row.mentioned_user_name,
        ))
    return grouped


def brief(message, kind, mentions_map=None):
    recalled = bool(message.recalled_at)
    row_mentions = [] if recalled else (mentions_map or {}).get(message.id, [])
    meta = {}
    if not recalled:
        if kind == 'discussion':
            if any(item.get('is_all') for item in row_mentions):
                meta = dict(mention_all=True)
        else:
            raw_meta = getattr(message, 'event_data', None) or {}
            if raw_meta.get('mention_all') or raw_meta.get('mentionAll'):
                meta = dict(mention_all=True)
    return api_time(dict(id=str(message.id), sender_user_id=sender_id(message, kind), sender_name=message.sender_name,
        content='消息已撤回' if recalled else message.content or '[附件]', created_at=message.created_at,
        recalled_at=message.recalled_at, mentions=row_mentions, metadata=meta))


def ready(db):
    return inspect(db.connection()).has_table(ChatMessageView.__tablename__)


def stats(db, kind, conversation_id, user, values, *, include_readers=True):
    query, model, recipients = scope(db, kind, conversation_id, user)
    ids = message_ids(kind, values)
    rows = query.filter(model.id.in_(ids)).all()
    if len(rows) != len(ids):
        raise HTTPException(404, '消息不属于当前会话')
    available = ready(db)
    own_ids = [str(row.id) for row in rows if sender_id(row, kind) == user.id and not row.recalled_at]
    names = {person.id: person.full_name or person.username for person in db.query(AppUser).filter(
        AppUser.id.in_(recipients))} if include_readers and own_ids and available else {}
    views = db.query(ChatMessageView).filter_by(conversation_kind=kind, conversation_id=conversation_id).filter(
        ChatMessageView.message_id.in_(own_ids), ChatMessageView.user_id.in_(recipients)).all() if available and own_ids else []
    views_by_message = {}
    for view in views:
        if view.user_id != user.id:
            views_by_message.setdefault(view.message_id, []).append(view)
    reply_field = model.reply_to_id if kind == 'discussion' else model.reply_to_message_id
    replies = query.filter(reply_field.in_(ids), model.recalled_at.is_(None)).all() if ids else []
    grouped = {}
    for reply in replies:
        parent = str(reply.reply_to_id if kind == 'discussion' else reply.reply_to_message_id)
        grouped.setdefault(parent, []).append(reply)
    result = []
    for row in rows:
        mid, author = str(row.id), sender_id(row, kind)
        seen = views_by_message.get(mid, [])
        quoted = grouped.get(mid, []) if not row.recalled_at else []
        reply_users = {str(sender_id(reply, kind)): reply.sender_name for reply in quoted}
        own = author == user.id
        readable = own and available and not row.recalled_at
        unread = sorted(recipients - {author} - {view.user_id for view in seen},
                        key=lambda uid: (names[uid].casefold(), str(uid))) if readable and include_readers else []
        result.append(dict(message_id=mid, reply_count=len(quoted), has_replied=str(user.id) in reply_users,
            reply_users=[dict(id=uid, name=name) for uid, name in reply_users.items()],
            seen_count=len(seen) if own and available and not row.recalled_at else None,
            recipient_count=len(recipients - {author}) if own else None,
            seen_users=[dict(id=view.user_id, name=names[view.user_id], seen_at=api_time(view.seen_at)) for view in seen] if readable and include_readers else [],
            unread_count=len(recipients - {author}) - len(seen) if readable else None,
            unread_users=[dict(id=uid, name=names[uid]) for uid in unread]))
    return dict(views_available=available, items=result)


def mark_views(db, kind, conversation_id, user, values):
    query, model, recipients = scope(db, kind, conversation_id, user)
    if not ready(db):
        raise HTTPException(503, '阅读回执尚未启用')
    ids = message_ids(kind, values)
    rows = query.filter(model.id.in_(ids)).all()
    if len(rows) != len(ids):
        raise HTTPException(404, '消息不属于当前会话')
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
    stamp = now()
    entries = [dict(conversation_kind=kind, conversation_id=conversation_id, message_id=str(row.id),
                    user_id=user.id, seen_at=stamp) for row in rows
               if not row.recalled_at and sender_id(row, kind) != user.id]
    recorded = db.execute(insert(ChatMessageView).values(entries).on_conflict_do_nothing()
                          .returning(ChatMessageView.message_id)).scalars().all() if entries else []
    recorded_ids = set(recorded)
    authors = {sender_id(row, kind) for row in rows if str(row.id) in recorded_ids}
    db.commit()
    if recorded:
        from notification_ws import broadcast_to_users
        broadcast_to_users(list(recipients & authors), dict(type='chat_message_interactions', projectType=kind,
            projectId=str(conversation_id), messageIds=recorded))
        from chat_receipt_read import notify_settled
        notify_settled(user.id,kind,conversation_id)
    return dict(message_ids=[str(value) for value in ids])


def references(db, kind, conversation_id, user, message_id, offset=0, limit=30):
    query, model, _ = scope(db, kind, conversation_id, user)
    mid = message_ids(kind, [message_id])[0]
    selected = query.filter(model.id == mid).first()
    if not selected:
        raise HTTPException(404, '消息不属于当前会话')
    field = model.reply_to_id if kind == 'discussion' else model.reply_to_message_id
    parent_id = lambda row: row.reply_to_id if kind == 'discussion' else row.reply_to_message_id
    # 从任意一次引用进入，都回到同一条原消息；父节点必须仍属于当前会话。
    original, visited = selected, {selected.id}
    while parent_id(original) is not None and parent_id(original) not in visited:
        parent = query.filter(model.id == parent_id(original)).first()
        if parent is None:
            break
        visited.add(parent.id)
        original = parent
    if original.recalled_at:
        return dict(original=brief(original, kind), items=[], total=0, has_more=False)
    # UNION 去重防止异常循环；递归范围始终受会话与成员权限约束。
    chain = query.with_entities(model.id.label('id'), field.label('parent_id')).filter(model.id == original.id).cte('message_reference_chain', recursive=True)
    chain = chain.union(query.with_entities(model.id, field).join(chain, field == chain.c.id).statement)
    replies = query.filter(model.id.in_(select(chain.c.id)), model.id != original.id, model.recalled_at.is_(None)).order_by(model.created_at, model.id)
    catalog = replies.with_entities(model.id, field).all()
    numbers = {rid: index + 1 for index, (rid, _) in enumerate(catalog)}
    parents = dict(db.query(chain.c.id, chain.c.parent_id).all())
    total = len(catalog)
    rows = replies.offset(offset).limit(limit).all()
    parent_rows = {row.id: row for row in query.filter(model.id.in_({parent_id(row) for row in rows})).all()} if rows else {}
    mentions_map = load_mentions(db, kind, [original, *rows])
    items = []
    for row in rows:
        pid = parent_id(row)
        path, seen = [], {row.id}
        current = pid
        while current is not None and current != original.id and current not in seen:
            seen.add(current); path.append(current); current = parents.get(current)
        items.append(dict(brief(row, kind, mentions_map), parent_id=str(pid) if pid else None,
            reference_number=numbers[row.id], parent_reference_number=numbers.get(pid), depth=len(path)+1,
            ancestor_ids=[str(value) for value in reversed(path)],
            parent=brief(parent_rows[pid], kind) if pid in parent_rows else None))
    return dict(original=brief(original, kind, mentions_map), selected_message_id=str(mid),
        selected_reference_number=numbers.get(mid), items=items, total=total,
        direct_count=sum(pid == original.id for _, pid in catalog), has_more=offset + len(rows) < total)
