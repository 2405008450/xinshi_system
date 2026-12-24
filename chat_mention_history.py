"""当前用户的历史提及收件箱；阅读位置只影响未读标记，不影响列表。"""
from datetime import datetime, timedelta
from fastapi import HTTPException
from search_matching import keyword_ilike, keyword_or, keyword_any
from chat_receipt_read import received
from sqlalchemy import and_, case, false, func, literal, or_

import annotation_chat_service as annotation
from annotation_models import AnnotationProject
from chat_schema import phase_one_ready
from chat_catalog_read import catalog_read
from chat_time import api_time, now
from models import (AnnotationChatMember, ChatProjectEnabled, ChatProjectMemberPref,
                    ChatProjectMessage, ChatProjectMention, TranslationProject)


def attach_unread_previews(db, rows, model, id_type):
    # 只查询每个会话的定位目标，避免逐群查询或载入所有未读正文。
    targets = {}
    for row in rows:
        ids = row.get('mention_message_ids')
        if ids:
            mid = row.get('first_personal_mention_id') or ids[0]
            targets[id_type(mid)] = row
    if not targets:
        return
    messages = db.query(model.id, model.sender_name, func.substr(model.content, 1, 140)).filter(
        model.id.in_(list(targets)), model.recalled_at.is_(None))
    for mid, sender, text in messages:
        targets[mid]['unread_mention_preview'] = {
            'id': str(mid), 'sender_name': sender, 'preview': ' '.join((text or '').split()) or '[附件]'}


def mention_query(db, user, keyword='', *, project_type=None, project_status=None, project_id=None):
    message = ChatProjectMessage
    ready = phase_one_ready(db)
    annotation_scope = message.annotation_project_id.is_not(None)
    read_sequence = func.coalesce(AnnotationChatMember.last_read_sequence, 0)
    translation_read = literal(0)
    query = db.query(message).join(ChatProjectMention, ChatProjectMention.message_id == message.id)
    query = query.outerjoin(AnnotationProject, AnnotationProject.id == message.annotation_project_id).outerjoin(
        TranslationProject, TranslationProject.id == message.project_id).outerjoin(
        ChatProjectEnabled, ChatProjectEnabled.project_id == message.project_id).outerjoin(
        AnnotationChatMember, and_(AnnotationChatMember.project_id == message.annotation_project_id,
                                  AnnotationChatMember.user_id == user.id))
    if ready:
        query = query.outerjoin(ChatProjectMemberPref, and_(ChatProjectMemberPref.project_id == message.project_id,
                                                           ChatProjectMemberPref.user_id == user.id))
        translation_read = func.coalesce(ChatProjectMemberPref.last_read_sequence, 0)
    title = case((annotation_scope, AnnotationProject.project_name), else_=TranslationProject.project_name)
    subtitle = case((annotation_scope, AnnotationProject.order_no), else_=TranslationProject.order_no)
    query = query.add_columns(
        case((annotation_scope, literal('annotation')), else_=literal('translation')).label('kind'),
        title.label('title'), subtitle.label('subtitle'),
        and_(~received(db,message,user.id), message.sequence_no > case((annotation_scope, read_sequence), else_=translation_read)).label('unread'),
    ).filter(ChatProjectMention.mentioned_user_id == user.id, message.message_type == 'user',
             message.recalled_at.is_(None))
    # 沿用各会话的查看权限与笔译群启用规则；退订不会删除有权查看的历史提及。
    if not annotation.can_view(db, user):
        return query.filter(false())
    from chat_access_service import visible_ids
    query = query.filter(or_(and_(AnnotationProject.id.is_not(None), AnnotationChatMember.user_id == user.id),
                            and_(TranslationProject.id.in_(visible_ids(db, 'translation', user)), ChatProjectEnabled.enabled.is_(True))))
    if project_type == 'annotation':
        query = query.filter(annotation_scope)
    elif project_type == 'translation':
        query = query.filter(message.project_id.is_not(None))
    if project_id is not None:
        project_column = message.annotation_project_id if project_type == 'annotation' else message.project_id
        query = query.filter(project_column == project_id)
    if project_status:
        # 按项目当前状态筛选历史提及；总数与游标分页共用同一查询。
        query = query.filter(AnnotationProject.project_status == project_status)
    if keyword.strip():
        pattern = '%' + keyword.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        query = query.filter(keyword_or(lambda _search_part: or_(*(keyword_ilike(column, _search_part, escape='\\') for column in
                                  (title, subtitle, message.sender_name, message.content))), pattern))
    return query


def mention_count(db, user):
    return db.query(func.count()).select_from(history_query(db,user)).scalar() or 0


def annotation_mention_counts(db, user):
    """按项目汇总当前用户的有效历史提及，供会话目录逐层筛选使用。"""
    project_id = ChatProjectMessage.annotation_project_id
    rows = mention_query(db, user, project_type='annotation').with_entities(
        project_id, func.count(ChatProjectMessage.id)).group_by(project_id).all()
    return [dict(project_id=pid, count=count) for pid, count in rows]


def _history_window(history_range):
    """按香港自然日累计，选昨天时保留今天。未指定范围的旧请求仍查全部。"""
    if history_range in (None, 'all'):
        return None
    days = {'today': 1, 'yesterday': 2, 'week': 7, 'month': 30}.get(history_range)
    if days is None:
        raise HTTPException(422, '无效的提及时间范围')
    end = now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return end - timedelta(days=days), end


def _filter_history_window(query, created_at, window):
    if window is None:
        return query
    start, end = window
    # 项目及私聊消息保存香港本地时间，讨论消息保存带偏移的实际时刻。直接比较原列。
    if not created_at.type.timezone:
        start, end = start.replace(tzinfo=None), end.replace(tzinfo=None)
    return query.filter(created_at >= start, created_at < end)


def history_query(db,user,keyword='',*,project_type=None,project_status=None,project_id=None,scope=None,history_range=None):
    from sqlalchemy import String, cast, select, union_all
    from models import AppUser, ChatDirectConversation, ChatDirectMember
    window = _history_window(history_range)
    sources=[]
    if project_type in (None,'annotation','translation') and (scope is None or {'annotation','translation'} & scope.keys()):
        query=mention_query(db,user,keyword,project_type=project_type,project_status=project_status,project_id=project_id)
        query = _filter_history_window(query, ChatProjectMessage.created_at, window)
        if scope is not None:
            query = query.filter(or_(
                ChatProjectMessage.annotation_project_id.in_(scope.get('annotation', ())),
                ChatProjectMessage.project_id.in_(scope.get('translation', ())),
            ))
        # 三类消息统一使用香港本地业务时间，排序与游标不依赖服务器时区。
        for_kind=case((ChatProjectMessage.annotation_project_id.is_not(None),literal('annotation')),else_=literal('translation'))
        pid=case((ChatProjectMessage.annotation_project_id.is_not(None),ChatProjectMessage.annotation_project_id),else_=ChatProjectMessage.project_id)
        sources.append(query.with_entities(cast(ChatProjectMessage.id,String).label('message_id'),cast(pid,String).label('project_id'),for_kind.label('kind'),
            case((ChatProjectMessage.annotation_project_id.is_not(None),AnnotationProject.project_name),else_=TranslationProject.project_name).label('title'),
            case((ChatProjectMessage.annotation_project_id.is_not(None),AnnotationProject.order_no),else_=TranslationProject.order_no).label('subtitle'),
            func.coalesce(cast(ChatProjectMessage.sender_user_id,String),literal('')).label('sender_id'),
            ChatProjectMessage.sender_name.label('sender_name'),ChatProjectMessage.content.label('content'),ChatProjectMessage.created_at.label('stamp'),ChatProjectMessage.sequence_no.label('sequence_no'),
            func.coalesce(ChatProjectMessage.event_data['mention_all'].as_boolean(), false()).label('mention_all'),
            and_(~received(db,ChatProjectMessage,user.id), ChatProjectMessage.sequence_no>case((ChatProjectMessage.annotation_project_id.is_not(None),func.coalesce(AnnotationChatMember.last_read_sequence,0)),else_=func.coalesce(ChatProjectMemberPref.last_read_sequence,0) if phase_one_ready(db) else literal(0))).label('unread')).statement)
    # 群聊提及收件箱及其总数、发送人均不混入私聊；显式查询私聊仍保留。
    # 私聊的普通未读数由会话目录独立计算，不随此筛选被清除。
    if project_type == 'direct' and not project_status and (scope is None or 'direct' in scope) and phase_one_ready(db):
        message=ChatProjectMessage
        query=db.query(message).join(ChatProjectMention,ChatProjectMention.message_id==message.id).join(ChatDirectConversation,ChatDirectConversation.id==message.direct_conversation_id).join(ChatDirectMember,and_(ChatDirectMember.conversation_id==ChatDirectConversation.id,ChatDirectMember.user_id==user.id)).filter(ChatProjectMention.mentioned_user_id==user.id,message.recalled_at.is_(None),or_(ChatDirectConversation.user_low_id==user.id,ChatDirectConversation.user_high_id==user.id))
        query = _filter_history_window(query, message.created_at, window)
        if project_id:query=query.filter(message.direct_conversation_id==project_id)
        if scope is not None:
            query = query.filter(message.direct_conversation_id.in_(scope['direct']))
        if keyword.strip():
            from search_matching import keyword_contains
            query=query.filter(keyword_any([message.content,message.sender_name],keyword))
        sources.append(query.with_entities(cast(message.id,String).label('message_id'),cast(message.direct_conversation_id,String).label('project_id'),literal('direct').label('kind'),literal('私聊').label('title'),literal('').label('subtitle'),func.coalesce(cast(message.sender_user_id,String),literal('')).label('sender_id'),message.sender_name.label('sender_name'),message.content.label('content'),message.created_at.label('stamp'),message.sequence_no.label('sequence_no'),func.coalesce(message.event_data['mention_all'].as_boolean(), false()).label('mention_all'),and_(~received(db,message,user.id),message.sequence_no>ChatDirectMember.last_read_sequence).label('unread')).statement)
    from discussion_mentions import ready
    if project_type in (None,'discussion') and not project_status and (scope is None or 'discussion' in scope) and ready(db):
        import discussion_chat_service as discussion
        from discussion_chat_models import DiscussionMessage as Message, DiscussionMention as Mention, DiscussionMember as Member
        from chat_session_category_models import ChatSessionCategory
        room_ids = tuple(sorted(scope['discussion'])) if scope is not None else (project_id,) if project_id else None
        room_specs = discussion.room_specs(db, room_ids)
        visible=[__import__('uuid').UUID(room['id']) for room in discussion.visible_room_specs(db,user,room_specs)]
        query=db.query(Message).join(Mention,Mention.message_id==Message.id).join(Member,and_(Member.room_id==Message.room_id,Member.user_id==user.id)).outerjoin(ChatSessionCategory,ChatSessionCategory.id==Message.room_id).filter(Mention.user_id==user.id,Message.room_id.in_(visible),Message.recalled_at.is_(None))
        query = _filter_history_window(query, Message.created_at, window)
        if project_id:query=query.filter(Message.room_id==project_id)
        titles={__import__('uuid').UUID(room['id']):room['name'] for room in room_specs}
        fallback_title = literal('讨论会话')
        title = func.coalesce(ChatSessionCategory.name,
                              case(titles, value=Message.room_id, else_=fallback_title) if titles else fallback_title)
        if keyword.strip():
            from search_matching import keyword_contains
            query=query.filter(keyword_any([title,Message.content,Message.sender_name],keyword))
        stamp=func.timezone('Asia/Hong_Kong',Message.created_at) if db.get_bind().dialect.name=='postgresql' else Message.created_at
        sources.append(query.with_entities(cast(Message.id,String).label('message_id'),cast(Message.room_id,String).label('project_id'),literal('discussion').label('kind'),title.label('title'),literal('讨论会话').label('subtitle'),func.coalesce(cast(Message.sender_id,String),literal('')).label('sender_id'),Message.sender_name.label('sender_name'),Message.content.label('content'),stamp.label('stamp'),Message.id.label('sequence_no'),func.coalesce(Mention.is_all, false()).label('mention_all'),and_(~received(db,Message,user.id,discussion=True),Message.id>Member.last_read_id).label('unread')).statement)
    if not sources:
        sources=[select(literal('').label('message_id'),literal('').label('project_id'),literal('').label('kind'),literal('').label('title'),literal('').label('subtitle'),literal('').label('sender_id'),literal('').label('sender_name'),literal('').label('content'),literal(datetime(1970,1,1)).label('stamp'),literal(0).label('sequence_no'),literal(False).label('mention_all'),literal(False).label('unread')).where(false())]
    return union_all(*sources).subquery()


def mention_session_statistics(db, user, *, scope=None):
    """目录总数、分组计数和排序时间共用一次权限过滤及聚合。"""
    table = history_query(db, user, scope=scope)
    from uuid import UUID
    return {(kind, str(UUID(pid))): (count, stamp) for kind, pid, count, stamp in db.query(
        table.c.kind, table.c.project_id, func.count(), func.max(table.c.stamp)
    ).group_by(table.c.kind, table.c.project_id).all()}


def decorate_mention_sessions(db, user, rows, stats=None):
    """只为当前可见目录补充个人提及时间与客户，普通消息不会改变提及排序。"""
    if stats is None:
        stats = mention_session_statistics(db, user)
    from models import Client
    customers = {}
    for kind, model in [('annotation', AnnotationProject), ('translation', TranslationProject)]:
        ids = [row['project_id'] for row in rows if row['kind'] == kind and 'customer_name' not in row]
        if ids:
            customers.update({(kind, str(pid)): short or name or '' for pid, short, name in db.query(
                model.id, Client.client_short_name, Client.client_name
            ).outerjoin(Client, Client.id == model.client_id).filter(model.id.in_(ids)).all()})
    for row in rows:
        key = (row['kind'], str(row['project_id']))
        count, stamp = stats.get(key, (0, None))
        row.update(mention_history_count=count, latest_mention_at=api_time(stamp), customer_name=row.get('customer_name', customers.get(key, '')))


def _normalize_uid(raw):
    from uuid import UUID
    if not raw:
        return ''
    try:
        return str(UUID(str(raw)))
    except (ValueError, TypeError):
        return str(raw)


def _aggregate_senders(db, table, mention_kind=None):
    """按发送人聚合当前可见范围内的 @我 统计，未读优先、其次按条数与最近时间排序。"""
    from uuid import UUID
    from models import AppUser
    query = db.query(
        table.c.sender_id,
        func.max(table.c.sender_name).label('sender_name'),
        func.count().label('count'),
        func.sum(case((table.c.unread, 1), else_=0)).label('unread_count'),
        func.max(table.c.stamp).label('latest_at'),
    )
    if mention_kind is not None:
        query = query.filter(table.c.mention_all.is_(mention_kind == 'all'))
    rows = query.group_by(table.c.sender_id).all()
    merged = {}
    uuid_list = []
    for raw_sid, fallback_name, count, unread_count, latest_at in rows:
        sid = _normalize_uid(raw_sid)
        if not sid:
            continue
        entry = merged.get(sid)
        if entry is None:
            merged[sid] = dict(
                user_id=sid,
                name=fallback_name or '未知用户',
                count=int(count or 0),
                unread_count=int(unread_count or 0),
                latest_at=latest_at,
            )
            try:
                uuid_list.append(UUID(sid))
            except (ValueError, TypeError):
                pass
        else:
            entry['count'] += int(count or 0)
            entry['unread_count'] += int(unread_count or 0)
            if latest_at and (entry['latest_at'] is None or latest_at > entry['latest_at']):
                entry['latest_at'] = latest_at
                if fallback_name:
                    entry['name'] = fallback_name
    if uuid_list:
        for person in db.query(AppUser.id, AppUser.full_name, AppUser.username).filter(AppUser.id.in_(uuid_list)).all():
            key = str(person.id)
            if key in merged:
                merged[key]['name'] = person.full_name or person.username or merged[key]['name']
    items = sorted(
        merged.values(),
        key=lambda row: (
            -int(row['unread_count'] > 0),
            -row['unread_count'],
            -row['count'],
            -(api_time(row['latest_at']).timestamp() if row['latest_at'] else 0),
            row['name'].casefold(),
        ),
    )
    return [api_time(row) for row in items]


@catalog_read
def list_mention_senders(db, user, *, keyword='', project_type=None, project_status=None, project_id=None, mention_kind=None):
    table = history_query(db, user, keyword, project_type=project_type, project_status=project_status, project_id=project_id)
    items = _aggregate_senders(db, table, mention_kind=mention_kind)
    return dict(
        items=items,
        total=sum(row['count'] for row in items),
        unread_total=sum(row['unread_count'] for row in items),
    )


@catalog_read
def list_mentions(db, user, *, keyword='', before=None, limit=50, project_type=None, project_status=None, project_id=None, sort='time_desc', mention_kind=None, sender_id=None, sender_name=None, sender_names=None, include_senders=False, history_range=None):
    import base64,json
    from uuid import UUID
    if sort not in ('time_desc', 'time_asc', 'customer_asc', 'customer_desc', 'session_desc'):
        raise HTTPException(422, '无效的提及排序')
    table = history_query(db, user, keyword, project_type=project_type, project_status=project_status,
                          project_id=project_id, history_range=history_range)
    ascending = sort == 'time_asc'
    customer_sort = sort.startswith('customer_')
    if customer_sort:
        from sqlalchemy import String, cast, select
        from models import Client
        # 仅在按客户排序时关联真实客户字段；默认时间排序无需为每行跑关联标量子查询。
        names = []
        for kind, model in [('annotation', AnnotationProject), ('translation', TranslationProject)]:
            name = select(func.coalesce(func.nullif(Client.client_short_name, ''), Client.client_name, '')).select_from(model).outerjoin(
                Client, Client.id == model.client_id).where(cast(model.id, String) == table.c.project_id).scalar_subquery()
            names.append((table.c.kind == kind, name))
        table = db.query(table, func.coalesce(case(*names, else_=''), '').label('customer_name')).subquery()
    query=db.query(table)
    if mention_kind is not None:
        query = query.filter(table.c.mention_all.is_(mention_kind == 'all'))
    # 仅在需要时聚合发送人；无关键词时复用 10 秒短缓存，避免前端并发调 /mentions 和 /mentions/senders 重复扫描。
    if include_senders:
        senders = [
            dict(name=name or '未知发送人', count=count, unread=int(unread or 0))
            for name, count, unread in query.with_entities(
                table.c.sender_name, func.count(), func.sum(case((table.c.unread, 1), else_=0))
            ).group_by(table.c.sender_name).order_by(
                func.sum(case((table.c.unread, 1), else_=0)).desc(), func.count().desc(), table.c.sender_name
            ).all()
        ]
    else:
        senders = _aggregate_senders(db, table, mention_kind=mention_kind)
    if sender_names:
        query=query.filter(table.c.sender_name.in_(sender_names))
    elif sender_name is not None:
        query=query.filter(table.c.sender_name==sender_name)
    if sender_id is not None:
        sender_uuid = sender_id if isinstance(sender_id, UUID) else UUID(str(sender_id))
        query = query.filter(table.c.sender_id.in_([str(sender_uuid), sender_uuid.hex]))
    total=query.count()
    # 时间与客户排序保留未读优先。按会话时已读状态不能拆散同一会话。
    unread_order = case((table.c.unread, 1), else_=0)
    columns = [unread_order, table.c.stamp, table.c.kind, table.c.sequence_no]
    directions = [False, ascending, ascending, ascending]
    values_from = lambda row: [int(bool(row.unread)), row.stamp.isoformat(), row.kind, row.sequence_no]
    if sort == 'session_desc':
        # 先按筛选后的整组提及计算，未读消息即使在下一页也能标红会话标题。
        session_key = (table.c.kind, table.c.project_id)
        latest = func.max(table.c.stamp).over(partition_by=session_key)
        has_unread = func.max(unread_order).over(partition_by=session_key)
        table = query.add_columns(latest.label('session_latest'), has_unread.label('session_has_unread')).subquery()
        query = db.query(table)
        columns = [table.c.session_latest, table.c.kind, table.c.project_id, table.c.stamp, table.c.sequence_no]
        directions = [False] * len(columns)
        values_from = lambda row: [row.session_latest.isoformat(), row.kind, row.project_id, row.stamp.isoformat(), row.sequence_no]
    elif customer_sort:
        columns = [unread_order, case((table.c.customer_name == '', 1), else_=0), table.c.customer_name, table.c.stamp, table.c.kind, table.c.sequence_no]
        directions = [False, True, sort == 'customer_asc', False, False, False]
        values_from = lambda row: [int(bool(row.unread)), int(not row.customer_name), row.customer_name, row.stamp.isoformat(), row.kind, row.sequence_no]
    if before is not None:
        token=str(before)
        if token.isdecimal() and sort != 'session_desc':query=query.filter(table.c.sequence_no<int(token))
        else:
            try:
                decoded=json.loads(base64.urlsafe_b64decode(token[3:].encode()).decode())
                if token.startswith('v2.') and sort == 'time_desc': values=[0, *decoded]
                elif token.startswith('v3.') and decoded[0] == sort: values=decoded[1:]
                else: raise ValueError()
                if len(values) != len(columns): raise ValueError()
                if sort == 'session_desc':
                    values[0] = datetime.fromisoformat(values[0])
                    values[3] = datetime.fromisoformat(values[3])
                else:
                    values[-3] = datetime.fromisoformat(values[-3])
                values[-1] = int(values[-1])
            except Exception as exc:raise HTTPException(422,'无效的提及分页游标') from exc
            query=query.filter(or_(*(and_(*[columns[j] == values[j] for j in range(i)], column > values[i] if directions[i] else column < values[i]) for i, column in enumerate(columns))))
    rows=query.order_by(*[column.asc() if asc else column.desc() for column, asc in zip(columns, directions)]).limit(limit+1).all()
    items=[]
    for row in rows[:limit]:
        pid=UUID(row.project_id)
        item = dict(
            message_id=str(row.message_id) if row.kind == 'discussion' else UUID(row.message_id),
            sequence_no=row.sequence_no, key=f'{row.kind}:{pid}', project_id=pid, project_type=row.kind,
            title=row.title or '未命名会话', subtitle=row.subtitle or '',
            sender_id=_normalize_uid(row.sender_id), sender_name=row.sender_name,
            preview=' '.join((row.content or '').split())[:500] or '[附件]',
            created_at=api_time(row.stamp), unread=bool(row.unread), mention_all=bool(row.mention_all),
        )
        if sort == 'session_desc':
            item['session_has_unread'] = bool(row.session_has_unread)
        items.append(item)
    has_more=len(rows)>limit
    cursor=None
    if has_more and items:
        last=rows[limit-1];cursor='v3.'+base64.urlsafe_b64encode(json.dumps([sort, *values_from(last)]).encode()).decode()
    return dict(items=items,total=total,has_more=has_more,next_before=cursor,senders=senders)
