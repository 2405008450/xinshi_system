"""讨论 @ 的持久关系、候选人员和通知；从不解析正文伪造提醒。"""
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import inspect
from chat_catalog_read import catalog_cached
from models import AppUser
from discussion_chat_models import DiscussionMention as Mention, DiscussionMember as Member, DiscussionMessage as Message


@catalog_cached
def ready(db):
    return inspect(db.connection()).has_table(Mention.__tablename__)


def eligible_users(db, room, ids=None):
    from sqlalchemy import or_,func
    from models import Role,UserRole,RolePermission
    from permission_registry import SUPER_ROLE_NAMES
    import discussion_chat_service as service
    query=db.query(AppUser).filter(AppUser.is_active.is_(True))
    if ids is not None:query=query.filter(AppUser.id.in_(ids))
    from technical_task_conversations import ROOT_ID,GENERAL_NAME,eligible
    if room.get('parent_key')==ROOT_ID or room.get('technical_task_id') or room.get('name')==GENERAL_NAME: query=query.filter(AppUser.id.in_(eligible(db).with_entities(AppUser.id)))
    if room.get('parent_key',service.RESOURCE_ROOT)==service.RESOURCE_ROOT:
        query=query.outerjoin(UserRole,UserRole.user_id==AppUser.id).outerjoin(Role,Role.id==UserRole.role_id).outerjoin(RolePermission,RolePermission.role_id==Role.id).filter(or_(func.lower(AppUser.username)=='jimmy',Role.role_name.in_(SUPER_ROLE_NAMES),RolePermission.permission_code.in_([*service.VIEW_PERMISSIONS,'*'])))
    return query.distinct().order_by(AppUser.username).all()


def group(db, user, room_id):
    import discussion_chat_service as service
    room = service.require_room(db,user,room_id)
    member_ids = {uid for uid, in db.query(Member.user_id).filter_by(room_id=room_id)}
    users = eligible_users(db,room)
    from chat_mention_recipients import member_departments
    groups = member_departments(db, member_ids)
    serialize = lambda person:dict(id=str(person.id),name=person.full_name or person.username,username=person.username,mention_departments=groups.get(person.id, []))
    return dict(members=[serialize(person) for person in users if person.id in member_ids],eligible_users=[serialize(person) for person in users if person.id in member_ids],invitable_users=[serialize(person) for person in users if person.id not in member_ids])


def recipients(db,user,room_id,payload,*,room=None):
    if room is None:
        from discussion_chat_service import require_room
        room = require_room(db, user, room_id)
    explicit=set(getattr(payload,'mentioned_user_ids',[]) or [])-{user.id}
    mention_all = bool(getattr(payload, 'mention_all', False))
    departments = getattr(payload, 'mention_departments', ())
    if not explicit and not mention_all and not departments and not getattr(payload, 'mention_managers', False):
        return [], set()
    members={uid for uid, in db.query(Member.user_id).filter_by(room_id=room_id)}
    from chat_mention_recipients import manager_role_user_ids, department_recipients
    managers=(members & manager_role_user_ids(db))-{user.id} if getattr(payload,'mention_managers',False) else set()
    requested=explicit|managers|(members-{user.id} if getattr(payload,'mention_all',False) else set())
    requested |= department_recipients(db, members, user, departments)
    people=eligible_users(db,room,requested) if requested else []
    if not explicit.issubset({person.id for person in people}):raise HTTPException(422,'被提及的用户不存在、已停用或没有会话权限')
    return people,members


def create(db,user,message,payload,people,members):
    if not people:return []
    if not ready(db):raise HTTPException(503,'讨论提及表尚未初始化')
    from crud import create_notifications_for_users
    from chat_time import now
    notifications=create_notifications_for_users(db,[person.id for person in people],title='讨论提及提醒',content=f'{message.sender_name} 在讨论中 @了你，点击查看消息',notification_type='discussion_chat_mention',related_project_type='discussion',related_entity_id=message.room_id,commit=False,created_at=now().replace(tzinfo=None),batch=True)
    by_user={notice.recipient_user_id:notice for notice in notifications}
    new_members = sorted({person.id for person in people} - members)
    join_members(db,message.room_id,new_members,max(0,message.id-1))
    for person in people:
        notice=by_user.get(person.id)
        db.add(Mention(message_id=message.id,user_id=person.id,user_name=person.full_name or person.username,is_all=bool(getattr(payload,'mention_all',False) and person.id in members),notification_id=notice.id if notice else None))
    return notifications


def join_members(db,room_id,new_members,last_read_id):
    if new_members:
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        insert_member = pg_insert if db.get_bind().dialect.name == 'postgresql' else sqlite_insert
        rows = [dict(room_id=room_id, user_id=uid, last_read_id=last_read_id,
                     pinned=False, starred=False) for uid in new_members]
        db.execute(insert_member(Member).values(rows).on_conflict_do_nothing())
        from chat_metadata_cache import invalidate, invalidate_after_transaction
        # 普通通知会在提交前读取成员，避免把尚未提交的入群资格写入进程缓存。
        invalidate_after_transaction(db, 'members', ('discussion', str(room_id)))
        invalidate('room_specs', db=db)
        invalidate('discussion_eligible', db=db)


def serialize(db,message_id):
    if not ready(db):return []
    return [dict(mentioned_user_id=str(row.user_id),mentioned_user_name=row.user_name,is_all=row.is_all) for row in db.query(Mention).filter_by(message_id=message_id).order_by(Mention.user_name,Mention.user_id)]
