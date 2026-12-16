"""客户转换的会话联动。消息、提及、群名与客户档案同事务，推送只在提交成功后执行。"""
import logging
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import event, func, inspect, select

from annotation_chat_conversation import AnnotationChatConversation
from annotation_progress_time import business_datetime, business_now
from chat_access_service import MEMBERS
from chat_project_views import MODELS
from chat_session_category_models import ChatSessionCategory as Category
from client_name_history import ClientNameHistory as History
from models import (AnnotationChatMember, AppUser, ChatProjectEnabled, ChatProjectMention, ChatProjectMessage,
                    Client, Consultation, SubClient)
from project_delivery import ProjectChatDispatch
from technical_requirement_models import TechnicalRoom
from translation_chat_delivery import TranslationProjectConversation


def _project_clients(model):
    # 先使用项目实际所属客户。旧项目没有直接关联时才查子客户或原咨询，绝不按简称猜测。
    owner = func.coalesce(model.client_id, SubClient.parent_client_id, Consultation.client_id)
    return (select(model.id, owner.label('owner_id')).outerjoin(SubClient, SubClient.id == model.sub_client_id)
            .outerjoin(Consultation, Consultation.id == model.consultation_id))


def conversation_conversion(db, kind, conversation_id, project):
    """仅供已通过 work_report_context 会话权限检查的项目使用，限制到该项目的客户。"""
    from chat_metadata_cache import cached_has_table
    if not project or not cached_has_table(db, History.__tablename__):
        return None
    model = MODELS[project['type']]
    source = _project_clients(model).where(model.id == UUID(project['id'])).subquery()
    fields = ('client_short_name', 'client_name', 'customer_type')
    # 数据库只选取名称和类型，避免读取联系人、地址、联系方式等转换快照内容。
    columns = [snapshot[field].as_string().label(f'{side}_{field}')
               for side, snapshot in (('before', History.before_names), ('after', History.after_names))
               for field in fields]
    rows = (db.query(History.actor_name, History.occurred_at, Client.client_short_name, *columns,
                     History.after_names['converted_by'].as_string().label('converted_by'),
                     History.after_names['converted_at'].as_string().label('converted_at'))
            .select_from(History).join(source, source.c.owner_id == History.client_id)
            .join(Client, Client.id == History.client_id)
            .filter(History.operation == 'convert_sync', History.parent_client_id.is_(None))
            .order_by(History.occurred_at.desc(), History.id.desc()).all())
    if not rows:
        return None
    name = rows[0].client_short_name or rows[0].after_client_short_name
    title = project['name']
    if kind == 'discussion':
        # 群目录名称可能被截断；使用群自身的完整标题，避免长客户简称出现两次。
        full_title = None
        if project['type'] == 'translation':
            full_title = db.scalar(select(TranslationProjectConversation.title).where(
                TranslationProjectConversation.room_id == conversation_id))
        elif cached_has_table(db, ProjectChatDispatch.__tablename__):
            full_title = db.scalar(select(ProjectChatDispatch.snapshot['title'].as_string()).where(
                ProjectChatDispatch.room_id == conversation_id,
                ProjectChatDispatch.module == project['type'],
                ProjectChatDispatch.project_id == UUID(project['id']),
            ).order_by(ProjectChatDispatch.created_at.desc(), ProjectChatDispatch.request_key.desc()).limit(1))
        if full_title:
            title = full_title
        else:
            from discussion_chat_service import room_specs
            room = next(iter(room_specs(db, (conversation_id,))), None)
            if room:
                title = room['name']
    elif kind == 'translation':
        title = f'{name} · {title}'
    history = [dict(
        before={key: getattr(row, f'before_{key}') for key in fields},
        after={key: getattr(row, f'after_{key}') for key in fields},
        actor_name=row.converted_by or row.actor_name,
        occurred_at=row.converted_at or business_datetime(row.occurred_at).isoformat(),
    ) for row in rows]
    return dict(client_short_name=name, title=title, history=history)


def _native_rooms(db, tables, projects):
    """独立项目群取启用/创建时间。老群无创建记录时用第一条消息，不能取最近发言时间。"""
    rooms = {}
    if ChatProjectEnabled.__tablename__ in tables and projects.get('translation'):
        for row in db.query(ChatProjectEnabled).filter(
            ChatProjectEnabled.project_id.in_(projects['translation']), ChatProjectEnabled.enabled.is_(True),
        ):
            rooms['translation', row.project_id] = row.enabled_at
    if projects.get('annotation'):
        if AnnotationChatConversation.__tablename__ in tables:
            for row in db.query(AnnotationChatConversation).filter(
                AnnotationChatConversation.project_id.in_(projects['annotation']),
            ):
                rooms['annotation', row.project_id] = row.created_at
        elif AnnotationChatMember.__tablename__ in tables:
            field = AnnotationChatMember.project_id
            for pid, joined in db.query(field, func.min(AnnotationChatMember.joined_at)).filter(
                field.in_(projects['annotation']),
            ).group_by(field):
                rooms['annotation', pid] = joined
    if ChatProjectMessage.__tablename__ in tables:
        for kind, field in (('translation', ChatProjectMessage.project_id),
                            ('annotation', ChatProjectMessage.annotation_project_id)):
            ids = [pid for pid in projects.get(kind, ()) if not rooms.get((kind, pid))]
            if kind == 'translation':
                ids = [pid for pid in ids if (kind, pid) in rooms]
            if ids:
                for pid, first in db.query(field, func.min(ChatProjectMessage.created_at)).filter(
                    field.in_(ids),
                ).group_by(field):
                    rooms[kind, pid] = first
    return rooms


def _rename(title, names, new):
    # 讨论群格式为「订单号 · 客户简称 · 子客户 · 项目名称」，只改客户位置。
    # 名称本身也可能包含分隔符，优先匹配最长原名。
    order, separator, rest = (title or '').partition(' · ')
    if not separator:
        return title
    for name in names:
        if rest == name or rest.startswith(name + separator):
            return order + separator + new + rest[len(name):]
    return title


def _discussion_rooms(db, user, tables, projects, names, new):
    if Category.__tablename__ not in tables:
        return {}
    rooms = {}
    titles = {}
    sources = [('translation', TranslationProjectConversation), ('annotation', TechnicalRoom)]
    sources.extend((module, ProjectChatDispatch) for module in MODELS if module != 'translation')
    for module, model in sources:
        if model.__tablename__ not in tables or not projects.get(module):
            continue
        query = db.query(model, Category).join(Category, Category.id == model.room_id).filter(
            Category.active.is_(True), model.project_id.in_(projects[module]))
        if model is ProjectChatDispatch:
            query = query.filter(model.module == module).order_by(model.created_at, model.request_key)
        for link, room in query:
            rooms['discussion', room.id] = room.created_at
            if model is TechnicalRoom:
                # 技术需求的标题仅有项目名称，原文保持不变。
                continue
            if model is TranslationProjectConversation:
                link.title = _rename(link.title, names, new)
                title = link.title[:80]
            else:
                snapshot = link.snapshot or {}
                old = snapshot.get('title')
                if not old:
                    continue
                title = _rename(old, names, new)
                if title != old:
                    link.snapshot = {**snapshot, 'title': title}
                day = (snapshot.get('day') or '').replace('-', '')[2:]
                title = title[:65] + (f' · {day}' if day else '')
            # 同一个房间可能有多次发送记录，群名以最后一条为准，只更新一次版本。
            titles[room] = title
    for room, title in titles.items():
        if room.name != title:
            room.name = title
            room.updated_at = business_now()
            room.updated_by = user.id
            room.revision += 1
    return rooms


def _discussion_notice(db, user, room_id, content):
    from discussion_chat_models import DiscussionMessage
    from discussion_chat_service import room_specs
    from discussion_mentions import create, recipients
    room = next(iter(room_specs(db, (room_id,))), None)
    if not room:
        raise HTTPException(409, '最新项目讨论群不可用，请检查会话及成员设置后再调整过往记录')
    payload = SimpleNamespace(mention_all=True)
    people, members = recipients(db, user, room_id, payload, room=room)
    message = DiscussionMessage(room_id=room_id, sender_id=user.id, sender_name=user.full_name or user.username,
                                client_message_id=uuid4(), content=content)
    db.add(message)
    db.flush()
    return message.id, create(db, user, message, payload, people, members)


def _native_notice(db, user, kind, pid, content):
    from chat_mention_recipients import resolve_mentions
    from chat_notification_target import link_notifications
    from crud import create_notifications_for_users
    # 客户档案操作人不一定是群成员。自动通知不得借机邀请操作人进群或改变成员关注状态。
    ids = resolve_mentions(db, kind, pid, user, mention_all=True)
    stamp = business_now().replace(tzinfo=None)
    message = ChatProjectMessage(
        project_id=pid if kind == 'translation' else None,
        annotation_project_id=pid if kind == 'annotation' else None,
        sender_user_id=user.id, sender_name=user.full_name or user.username, client_message_id=uuid4(),
        content=content, message_type='user', event_data={'mention_all': True, 'client_conversion': True},
        created_at=stamp, updated_at=stamp,
    )
    db.add(message)
    db.flush()
    if ids:
        db.add_all(ChatProjectMention(id=uuid4(), message_id=message.id, mentioned_user_id=person.id,
                                      mentioned_user_name=person.full_name or person.username)
                   for person in db.query(AppUser).filter(AppUser.id.in_(ids)))
    notifications = create_notifications_for_users(
        db, ids, title='客户转换提醒', content='客户资料已变更，点击查看项目群通知',
        notification_type='project_chat_mention' if kind == 'translation' else 'annotation_project_chat_mention',
        related_project_id=message.project_id, related_project_type=kind, related_entity_id=pid,
        created_at=stamp, commit=False, batch=True)
    link_notifications(db, notifications, message.id)
    return message.id, notifications


def _discard_pending(db):
    db.info.pop('client_conversion_chat', None)


def adjust_client_chats(db, user, client_id, old_short_name, new_short_name, *, previous_names=()):
    from project_chat_crud import _notification_payloads
    db.flush()
    tables = set(inspect(db.connection()).get_table_names())
    projects = {}
    for module, model in MODELS.items():
        if model.__tablename__ in tables:
            source = _project_clients(model).subquery()
            projects[module] = set(db.scalars(select(source.c.id).where(source.c.owner_id == client_id)))
    new = new_short_name.strip()
    names = sorted({name.strip() for name in (old_short_name, new, *previous_names) if name and name.strip()},
                   key=len, reverse=True)
    rooms = _native_rooms(db, tables, projects)
    rooms.update(_discussion_rooms(db, user, tables, projects, names, new))
    if not rooms:
        return dict(chat_count=0, notified_chat_id=None)
    kind, room_id = max(rooms, key=lambda key: (
        rooms[key] is not None, business_datetime(rooms[key]), key))
    change = (f'客户简称由「{old_short_name}」变更为「{new}」' if old_short_name != new
              else f'客户「{new}」的档案已转换')
    content = f'@所有人 【客户转换自动通知】{change}。点击会话顶部的红色客户名称可查看变更记录。'
    if kind == 'discussion':
        message_id, notifications = _discussion_notice(db, user, room_id, content)
    else:
        message_id, notifications = _native_notice(db, user, kind, room_id, content)
    db.flush()
    recipients = set()
    for group, (member, column) in MEMBERS.items():
        ids = [rid for k, rid in rooms if k == group]
        if ids:
            recipients.update(db.scalars(select(member.user_id).where(column.in_(ids)).distinct()))
    if not event.contains(db, 'after_rollback', _discard_pending):
        event.listen(db, 'after_rollback', _discard_pending)
    db.info['client_conversion_chat'] = (
        recipients, _notification_payloads(notifications, message_id=message_id), kind, room_id, message_id)
    return dict(chat_count=len(rooms), notified_chat_id=str(room_id), notified_chat_kind=kind)


def publish_client_chat_adjustment(db):
    """只推送刷新信号和已落库的提醒，消息内容与精简历史仍须通过会话权限检查。"""
    pending = db.info.pop('client_conversion_chat', None)
    if not pending:
        return
    recipients, notices, kind, room_id, message_id = pending
    try:
        from chat_metadata_cache import invalidate
        from notification_ws import broadcast_to_users
        from project_chat_crud import _dispatch_notifications
        invalidate('room_specs', db=db)
        broadcast_to_users(recipients, dict(type='chat_sessions_changed', kind='client_conversion',
                                            client_conversion=True))
        broadcast_to_users([uid for uid, _ in notices], dict(
            type='chat_remote_message_changed', kind='message', projectType=kind,
            projectId=str(room_id), messageId=str(message_id)))
        _dispatch_notifications(notices)
    except Exception:
        logging.getLogger(__name__).exception('客户转换已保存，会话实时推送未完成')
