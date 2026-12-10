"""按行动组织多客户跟进，修改时保留前后版本。"""
from datetime import date, datetime, time
from uuid import UUID, uuid4, uuid5
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid, func, or_, select
from sqlalchemy.orm import relationship
from models import Base, Client, AppUser
from database import get_db
from annotation_progress_time import business_now, business_datetime, BUSINESS_TIMEZONE
from routers.auth import get_current_user, require_permission
from client_followups import ClientFollowUp


class FollowUpAction(Base):
    __tablename__ = 'client_follow_up_action'
    id = Column(Uuid, primary_key=True)
    action_date = Column(Date, nullable=False)
    responsible_id = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    responsible_name = Column(String(255), nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    created_by_name = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)
    details = relationship('FollowUpActionDetails', uselist=False, lazy='joined', cascade='all, delete-orphan')


class FollowUpActionDetails(Base):
    __tablename__ = 'client_follow_up_action_details'
    action_id = Column(Uuid, ForeignKey('client_follow_up_action.id', ondelete='CASCADE'), primary_key=True)
    action_name = Column(String(255), nullable=False, default='')
    action_description = Column(Text, nullable=False)


class FollowUpActionItem(Base):
    __tablename__ = 'client_follow_up_action_item'
    __table_args__ = (UniqueConstraint('action_id', 'client_id', name='uq_follow_up_action_client'),)
    id = Column(Uuid, primary_key=True, default=uuid4)
    action_id = Column(Uuid, ForeignKey('client_follow_up_action.id', ondelete='CASCADE'), nullable=False, index=True)
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'), nullable=False)
    customer_description = Column(Text, nullable=False, default='')
    content = Column(Text, nullable=False, default='')
    followed_on = Column(Date, nullable=False)
    followed_by = Column(String(100), nullable=False)
    planned_contact_id = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    planned_contact_name = Column(String(255))
    follow_up_id = Column(Uuid, ForeignKey('client_follow_up.id', ondelete='SET NULL'))
    revision = Column(Integer, nullable=False, default=1)
    time_record = relationship('FollowUpItemTime', uselist=False, lazy='joined', cascade='all, delete-orphan')


class FollowUpItemTime(Base):
    __tablename__ = 'client_follow_up_item_time'
    item_id = Column(Uuid, ForeignKey('client_follow_up_action_item.id', ondelete='CASCADE'), primary_key=True)
    followed_at = Column(DateTime(timezone=True), nullable=False)


class FollowUpActionHistory(Base):
    __tablename__ = 'client_follow_up_action_history'
    __table_args__ = (Index('ix_follow_up_action_history_item', 'item_id', 'created_at'),)
    id = Column(Uuid, primary_key=True, default=uuid4)
    item_id = Column(Uuid, ForeignKey('client_follow_up_action_item.id', ondelete='CASCADE'))
    action_id = Column(Uuid, ForeignKey('client_follow_up_action.id', ondelete='CASCADE'), index=True)
    before = Column(JSON)
    after = Column(JSON, nullable=False)
    actor_id = Column(Uuid, nullable=False)
    actor_name = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)


class FollowUpActionPlan(Base):
    __tablename__ = 'client_follow_up_action_plan'
    action_id = Column(Uuid, ForeignKey('client_follow_up_action.id', ondelete='CASCADE'), primary_key=True)
    nodes = Column(JSON, nullable=False, default=list)
    assignments = Column(JSON, nullable=False, default=dict)
    revision = Column(Integer, nullable=False, default=1)


class FollowUpActionDeletion(Base):
    __tablename__ = 'client_follow_up_action_deletion'
    # 不级联删除审计数据；行动原始内容保留，正常业务查询排除此标记。
    action_id = Column(Uuid, primary_key=True)
    action_date = Column(Date, nullable=False)
    responsible_name = Column(String(255), nullable=False)
    client_count = Column(Integer, nullable=False)
    snapshot = Column(JSON, nullable=False)
    deleted_by = Column(Uuid, nullable=False)
    deleted_by_name = Column(String(255), nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=False, default=business_now, index=True)


def active_action_condition():
    return ~FollowUpAction.id.in_(select(FollowUpActionDeletion.action_id))


class LeaderWrite(BaseModel):
    id: UUID
    user_id: UUID
    parent_id: UUID | None = None


class PlanWrite(BaseModel):
    revision: int = Field(ge=0)
    nodes: list[LeaderWrite] = Field(default_factory=list, max_length=200)
    assignments: dict[UUID, UUID] = Field(default_factory=dict, max_length=5000)


class MatchWrite(BaseModel):
    names: list[str] = Field(min_length=1, max_length=200)

    @field_validator('names')
    @classmethod
    def valid_names(cls, values):
        if any(not value.strip() or len(value.strip()) > 255 for value in values):
            raise ValueError('客户名单每行请填写1至255个字符')
        return [value.strip() for value in values]


class ClearClientsWrite(BaseModel):
    region: Literal['all', '1', '2', '3', '4']
    plan_revision: int = Field(ge=0)
    item_revisions: dict[UUID, int] = Field(max_length=10000)


def plan_data(db, action_id):
    row = db.get(FollowUpActionPlan, action_id)
    if row:
        return dict(nodes=row.nodes, assignments=row.assignments, revision=row.revision)
    action = db.get(FollowUpAction, action_id)
    defaults = [dict(id=str(uuid5(action_id, 'primary-leader')), user_id=str(action.responsible_id),
                     name=action.responsible_name, parent_id=None)] if action and action.responsible_id else []
    return dict(nodes=defaults, assignments={}, revision=0)


class ActionWrite(BaseModel):
    id: UUID
    action_date: date = Field(default_factory=lambda: business_now().date())
    responsible_id: UUID | None = None
    leaders: list[LeaderWrite] = Field(default_factory=list, max_length=200)
    action_name: str = Field(default='', max_length=255)
    action_description: str = Field(min_length=1, max_length=10000)

    @field_validator('action_description')
    @classmethod
    def description_required(cls, value):
        if not value.strip():
            raise ValueError('请填写行动说明')
        return value.strip()


class ActionUpdate(BaseModel):
    revision: int = Field(ge=1)
    responsible_id: UUID
    action_name: str | None = Field(default=None, max_length=255)
    action_description: str | None = Field(default=None, min_length=1, max_length=10000)

    @field_validator('action_description')
    @classmethod
    def description_required(cls, value):
        if value is not None and not value.strip():
            raise ValueError('请填写行动说明')
        return value.strip() if value is not None else value


class ItemWrite(BaseModel):
    revision: int = Field(ge=1)
    customer_description: str = Field(default='', max_length=10000)
    content: str = Field(default='', max_length=10000)
    followed_on: date
    followed_by: str = Field(min_length=1, max_length=100)
    planned_contact_id: UUID | None = None
    followed_at: datetime | None = None

    @field_validator('followed_at')
    @classmethod
    def aware_time(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError('跟进时间必须包含时区')
        return business_datetime(value)

    @field_validator('followed_by')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('请填写跟进人')
        return value.strip()


router = APIRouter(prefix='/follow-up-actions', tags=['客户跟进行动'])
read_access = Depends(require_permission('clients:read'))
write_access = Depends(require_permission('clients:write'))


def action_or_404(db, action_id, lock=False):
    query = db.query(FollowUpAction).filter_by(id=action_id)
    row = query.with_for_update(of=FollowUpAction).first() if lock else query.first()
    if row is None or db.get(FollowUpActionDeletion, action_id):
        raise HTTPException(404, '客户跟进行动不存在')
    return row


def snapshot(row):
    return dict(customer_description=row.customer_description, content=row.content,
                followed_on=row.followed_on.isoformat(), followed_by=row.followed_by,
                planned_contact_id=str(row.planned_contact_id) if row.planned_contact_id else None,
                planned_contact_name=row.planned_contact_name,
                followed_at=business_datetime(row.time_record.followed_at).isoformat() if row.time_record else datetime.combine(row.followed_on, time.min, BUSINESS_TIMEZONE).isoformat())


def staff(db, user_id):
    row = db.query(AppUser).filter(AppUser.id==user_id, AppUser.is_deleted.is_(False)).first()
    if row is None:
        raise HTTPException(422, '请选择公司人员名单中的有效人员')
    return row


def validated_nodes(db, values):
    nodes = {node.id: node for node in values}
    if len(nodes) != len(values):
        raise HTTPException(422, '负责人节点重复')
    for node in values:
        if node.parent_id is not None:
            parent = nodes.get(node.parent_id)
            if parent is None or parent.parent_id is not None or parent.id == node.id:
                raise HTTPException(422, '二级负责人必须属于一级负责人，最多两级')
    siblings = [(node.parent_id, node.user_id) for node in values]
    if len(set(siblings)) != len(siblings):
        raise HTTPException(422, '同一级别下不能重复添加同一负责人')
    people = {node.user_id: staff(db, node.user_id) for node in values}
    return [dict(id=str(node.id), user_id=str(node.user_id), parent_id=str(node.parent_id) if node.parent_id else None,
                 name=people[node.user_id].full_name or people[node.user_id].username) for node in values]


def action_snapshot(row):
    return dict(action_date=row.action_date.isoformat(), responsible_id=str(row.responsible_id) if row.responsible_id else None,
                responsible_name=row.responsible_name, action_name=row.details.action_name if row.details else '',
                action_description=row.details.action_description if row.details else '')


def history(db, row, before, user):
    db.add(FollowUpActionHistory(item_id=row.id, before=before, after=snapshot(row),
                                actor_id=user.id, actor_name=user.full_name or user.username,
                                created_at=business_now()))


@router.get('', dependencies=[read_access])
def list_actions(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                 db=Depends(get_db), user=Depends(get_current_user)):
    query = db.query(FollowUpAction).filter(active_action_condition())
    total = query.count()
    rows = query.order_by(FollowUpAction.action_date.desc(), FollowUpAction.created_at.desc(),
                          FollowUpAction.id.desc()).offset((page-1)*page_size).limit(page_size).all()
    counts = dict(db.query(FollowUpActionItem.action_id, func.count(FollowUpActionItem.id)).filter(
        FollowUpActionItem.action_id.in_([row.id for row in rows])).group_by(FollowUpActionItem.action_id).all())
    plans = dict(db.query(FollowUpActionPlan.action_id, FollowUpActionPlan.nodes).filter(
        FollowUpActionPlan.action_id.in_([row.id for row in rows])).all())
    return dict(total=total, items=[dict(id=str(row.id), action_date=row.action_date.isoformat(),
                client_count=counts.get(row.id, 0), created_by_name=row.created_by_name, responsible_name=row.responsible_name,
                action_name=row.details.action_name if row.details else '', action_description=row.details.action_description if row.details else '',
                first_level_names='、'.join(dict.fromkeys(node['name'] for node in plans.get(row.id, []) if not node.get('parent_id'))) if row.id in plans else row.responsible_name,
                second_level_names='、'.join(dict.fromkeys(node['name'] for node in plans.get(row.id, []) if node.get('parent_id'))),
                created_at=business_datetime(row.created_at).isoformat()) for row in rows],
                defaults=dict(action_date=business_now().date().isoformat(), followed_by=user.full_name or user.username,
                              responsible_id=str(user.id), user_id=str(user.id)),
                staff_options=[dict(id=str(person.id), name=person.full_name or person.username,
                                    department=person.department, is_active=person.is_active)
                               for person in db.query(AppUser).filter(AppUser.is_deleted.is_(False)).order_by(
                                   AppUser.full_name, AppUser.username, AppUser.id).all()])


@router.post('', dependencies=[write_access])
def create_action(payload: ActionWrite, db=Depends(get_db), user=Depends(get_current_user)):
    if db.get(FollowUpActionDeletion, payload.id):
        raise HTTPException(409, '此客户跟进行动已经删除，请重新新建行动')
    row = db.get(FollowUpAction, payload.id)
    if not row:
        owner = staff(db, payload.responsible_id or user.id)
        leaders = validated_nodes(db, payload.leaders)
        if not leaders:
            leaders = [dict(id=str(uuid4()), user_id=str(owner.id), parent_id=None, name=owner.full_name or owner.username)]
        else:
            # 已指定层级时保留人工设置；主负责人也在一级中时排在首位。
            leaders.sort(key=lambda node: not (not node['parent_id'] and node['user_id']==str(owner.id)))
        row = FollowUpAction(id=payload.id, action_date=payload.action_date,
                             responsible_id=owner.id, responsible_name=owner.full_name or owner.username, revision=1,
                             created_by_name=user.full_name or user.username, created_at=business_now())
        row.details = FollowUpActionDetails(action_name=payload.action_name.strip(), action_description=payload.action_description)
        db.add(row)
        try:
            db.flush()
            db.add(FollowUpActionHistory(action_id=row.id, before=None, after=action_snapshot(row),
                                        actor_id=user.id, actor_name=user.full_name or user.username, created_at=business_now()))
            if leaders:
                db.add(FollowUpActionPlan(action_id=row.id, nodes=leaders, assignments={}, revision=1))
                db.add(FollowUpActionHistory(action_id=row.id, before=None,
                    after=dict(kind='plan', nodes=leaders, assignments={}, revision=1),
                    actor_id=user.id, actor_name=user.full_name or user.username, created_at=business_now()))
            db.commit()
        except Exception:
            db.rollback()
            if db.get(FollowUpAction, payload.id) is None:
                raise
    return dict(id=str(payload.id))


def deletion_summary(row):
    return dict(action_id=str(row.action_id), action_date=row.action_date.isoformat(),
                responsible_name=row.responsible_name, client_count=row.client_count,
                deleted_by_name=row.deleted_by_name, deleted_at=business_datetime(row.deleted_at).isoformat())


@router.get('/deleted', dependencies=[read_access])
def list_deleted_actions(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100), db=Depends(get_db)):
    query = db.query(FollowUpActionDeletion)
    total = query.count()
    rows = query.order_by(FollowUpActionDeletion.deleted_at.desc(), FollowUpActionDeletion.action_id.desc()).offset(
        (page-1)*page_size).limit(page_size).all()
    return dict(total=total, items=[deletion_summary(row) for row in rows])


@router.get('/deleted/{action_id}', dependencies=[read_access])
def deleted_action_detail(action_id: UUID, db=Depends(get_db)):
    row = db.get(FollowUpActionDeletion, action_id)
    if row is None:
        raise HTTPException(404, '删除记录不存在')
    return dict(**deletion_summary(row), snapshot=row.snapshot)


@router.delete('/{action_id}', dependencies=[write_access])
def delete_action(action_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    action = db.query(FollowUpAction).filter_by(id=action_id).with_for_update(of=FollowUpAction).first()
    previous = db.get(FollowUpActionDeletion, action_id)
    if previous:
        return deletion_summary(previous)
    if action is None:
        raise HTTPException(404, '客户跟进行动不存在')
    content = read_action(action_id, db=db, user=user)
    item_ids = [item_id for item_id, in db.query(FollowUpActionItem.id).filter_by(action_id=action_id)]
    histories = db.query(FollowUpActionHistory).filter(or_(FollowUpActionHistory.action_id==action_id,
        FollowUpActionHistory.item_id.in_(item_ids))).order_by(FollowUpActionHistory.created_at, FollowUpActionHistory.id).all()
    content.update(created_by_name=action.created_by_name, created_at=business_datetime(action.created_at).isoformat(),
        history=[dict(item_id=str(event.item_id) if event.item_id else None, before=event.before, after=event.after,
                      actor_name=event.actor_name, created_at=business_datetime(event.created_at).isoformat()) for event in histories])
    row = FollowUpActionDeletion(action_id=action_id, action_date=action.action_date,
        responsible_name=action.responsible_name, client_count=len(content['items']), snapshot=content,
        deleted_by=user.id, deleted_by_name=user.full_name or user.username, deleted_at=business_now())
    db.add(row)
    db.commit()
    return deletion_summary(row)


@router.put('/{action_id}', dependencies=[write_access])
def update_action(action_id: UUID, payload: ActionUpdate, db=Depends(get_db), user=Depends(get_current_user)):
    row = action_or_404(db, action_id, lock=True)
    before = action_snapshot(row)
    name = payload.action_name.strip() if payload.action_name is not None else before['action_name']
    description = payload.action_description if payload.action_description is not None else before['action_description']
    if row.responsible_id == payload.responsible_id and name==before['action_name'] and description==before['action_description']:
        return dict(revision=row.revision)
    if row.revision != payload.revision:
        raise HTTPException(409, '行动主负责人已被修改，请刷新后再保存')
    owner = staff(db, payload.responsible_id)
    row.responsible_id = owner.id
    row.responsible_name = owner.full_name or owner.username
    if row.details is None:
        row.details = FollowUpActionDetails(action_name=name, action_description=description)
    else:
        row.details.action_name = name
        row.details.action_description = description
    row.revision += 1
    db.add(FollowUpActionHistory(action_id=row.id, before=before, after=action_snapshot(row),
                                actor_id=user.id, actor_name=user.full_name or user.username, created_at=business_now()))
    db.commit()
    return dict(revision=row.revision)


@router.get('/{action_id}', dependencies=[read_access])
def read_action(action_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    action = action_or_404(db, action_id)
    rows = db.query(FollowUpActionItem, Client).join(Client, Client.id==FollowUpActionItem.client_id).filter(
        FollowUpActionItem.action_id==action_id).order_by(Client.client_short_name, FollowUpActionItem.id).all()
    return dict(id=str(action.id), revision=action.revision, current_user_id=str(user.id), current_user_name=user.full_name or user.username, plan=plan_data(db, action_id), **action_snapshot(action), items=[
        dict(id=str(row.id), client_id=str(client.id), client_name=client.client_name,
             client_short_name=client.client_short_name, client_code=client.client_code,
             revision=row.revision, **snapshot(row)) for row, client in rows])


@router.post('/{action_id}/clients/{client_id}', dependencies=[write_access])
def add_client(action_id: UUID, client_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    action = action_or_404(db, action_id, lock=True)
    if not db.get(Client, client_id):
        raise HTTPException(404, '客户不存在')
    row = db.query(FollowUpActionItem).filter_by(action_id=action_id, client_id=client_id).first()
    if row is None:
        now = business_now()
        row = FollowUpActionItem(action_id=action_id, client_id=client_id, customer_description='', content='',
                                 followed_on=now.date(), followed_by=user.full_name or user.username, revision=1)
        row.time_record = FollowUpItemTime(followed_at=now)
        db.add(row)
        db.flush()
        history(db, row, None, user)
    db.commit()
    return dict(id=str(row.id))


@router.put('/{action_id}/items/{item_id}', dependencies=[write_access])
def save_item(action_id: UUID, item_id: UUID, payload: ItemWrite,
              db=Depends(get_db), user=Depends(get_current_user)):
    action_or_404(db, action_id, lock=True)
    row = db.query(FollowUpActionItem).filter_by(id=item_id, action_id=action_id).with_for_update(of=FollowUpActionItem).first()
    if row is None:
        raise HTTPException(404, '本行动中没有此客户')
    values = payload.model_dump(exclude={'revision'}, mode='json')
    planned = staff(db, payload.planned_contact_id) if payload.planned_contact_id else None
    values['planned_contact_name'] = (planned.full_name or planned.username) if planned else None
    before = snapshot(row)
    content_changed = payload.content != row.content
    if content_changed:
        target_time = business_now()
        values['followed_by'] = user.full_name or user.username
    elif row.content.strip():
        # Once a note exists, its author/time describe the last actual note edit.
        target_time = business_datetime(row.time_record.followed_at) if row.time_record else datetime.combine(row.followed_on, time.min, BUSINESS_TIMEZONE)
        values['followed_by'] = row.followed_by
    else:
        target_time = payload.followed_at or datetime.combine(payload.followed_on, business_datetime(row.time_record.followed_at).timetz() if row.time_record else time.min, BUSINESS_TIMEZONE)
    values['followed_at'] = target_time.isoformat()
    values['followed_on'] = target_time.date().isoformat()
    if values == before:
        return dict(revision=row.revision, followed_by=row.followed_by, followed_on=row.followed_on.isoformat(), followed_at=target_time.isoformat())
    if payload.revision != row.revision:
        raise HTTPException(409, '此客户的跟进已被修改，请刷新后再保存')
    for field in ('customer_description', 'content'):
        setattr(row, field, getattr(payload, field))
    row.followed_by = values['followed_by']
    row.followed_on = target_time.date()
    if row.time_record is None:
        row.time_record = FollowUpItemTime(followed_at=target_time)
    else:
        row.time_record.followed_at = target_time
    row.planned_contact_id = payload.planned_contact_id
    row.planned_contact_name = values['planned_contact_name']
    row.revision += 1
    if row.content.strip():
        followup = db.get(ClientFollowUp, row.follow_up_id) if row.follow_up_id else None
        if followup is None:
            followup = ClientFollowUp(client_id=row.client_id, created_by=user.id,
                                      created_by_name=user.full_name or user.username, created_at=business_now(),
                                      content=row.content, followed_on=row.followed_on, followed_by=row.followed_by)
            db.add(followup)
            db.flush()
            row.follow_up_id = followup.id
        followup.content = row.content
        followup.followed_on = row.followed_on
        followup.followed_by = row.followed_by
    elif row.follow_up_id:
        followup = db.get(ClientFollowUp, row.follow_up_id)
        if followup:
            followup.content = ''
            followup.followed_on = row.followed_on
            followup.followed_by = row.followed_by
    history(db, row, before, user)
    db.commit()
    return dict(revision=row.revision, followed_by=row.followed_by, followed_on=row.followed_on.isoformat(), followed_at=target_time.isoformat())


@router.get('/{action_id}/items/{item_id}/history', dependencies=[read_access])
def read_item_history(action_id: UUID, item_id: UUID, db=Depends(get_db)):
    action_or_404(db, action_id)
    if not db.query(FollowUpActionItem.id).filter_by(id=item_id, action_id=action_id).first():
        raise HTTPException(404, '本行动中没有此客户')
    rows = db.query(FollowUpActionHistory).filter_by(item_id=item_id).order_by(
        FollowUpActionHistory.created_at.desc(), FollowUpActionHistory.id.desc()).all()
    return dict(items=[dict(id=str(row.id), before=row.before, after=row.after, actor_name=row.actor_name,
                           created_at=business_datetime(row.created_at).isoformat()) for row in rows])


@router.get('/{action_id}/history', dependencies=[read_access])
def read_action_history(action_id: UUID, db=Depends(get_db)):
    action_or_404(db, action_id)
    rows = db.query(FollowUpActionHistory).filter_by(action_id=action_id).order_by(
        FollowUpActionHistory.created_at.desc(), FollowUpActionHistory.id.desc()).all()
    return dict(items=[dict(id=str(row.id), before=row.before, after=row.after, actor_name=row.actor_name,
                           created_at=business_datetime(row.created_at).isoformat()) for row in rows])


@router.put('/{action_id}/plan', dependencies=[write_access])
def save_plan(action_id: UUID, payload: PlanWrite, db=Depends(get_db), user=Depends(get_current_user)):
    action_or_404(db, action_id, lock=True)
    old = plan_data(db, action_id)
    saved_nodes = validated_nodes(db, payload.nodes)
    nodes = {node.id: node for node in payload.nodes}
    item_ids = {item_id for item_id, in db.query(FollowUpActionItem.id).filter_by(action_id=action_id)}
    if any(item_id not in item_ids or target not in nodes for item_id, target in payload.assignments.items()):
        raise HTTPException(422, '只能分配本行动名单中的客户到本行动主负责人')
    assignments = {str(item_id): str(target) for item_id, target in payload.assignments.items()}
    if old['nodes'] == saved_nodes and old['assignments'] == assignments:
        return old
    if payload.revision != old['revision']:
        raise HTTPException(409, '负责人层级或客户分配已被修改，请刷新后再操作')
    row = db.get(FollowUpActionPlan, action_id)
    if row is None:
        row = FollowUpActionPlan(action_id=action_id)
        db.add(row)
    row.nodes = saved_nodes
    row.assignments = assignments
    row.revision = old['revision'] + 1
    after = dict(nodes=saved_nodes, assignments=assignments, revision=row.revision)
    # 保留客户名称快照，使历史分配关系不依赖后续改名。
    names = {str(item.id): client.client_short_name or client.client_name for item, client in db.query(
        FollowUpActionItem, Client).join(Client, Client.id == FollowUpActionItem.client_id).filter(FollowUpActionItem.action_id == action_id)}
    db.add(FollowUpActionHistory(action_id=action_id, before=dict(old, kind='plan', client_names=names),
        after=dict(after, kind='plan', client_names=names), actor_id=user.id,
        actor_name=user.full_name or user.username, created_at=business_now()))
    db.commit()
    return after


@router.post('/{action_id}/clear-clients', dependencies=[write_access])
def clear_clients(action_id: UUID, payload: ClearClientsWrite, db=Depends(get_db), user=Depends(get_current_user)):
    action_or_404(db, action_id, lock=True)
    plan = plan_data(db, action_id)
    rows = db.query(FollowUpActionItem, Client).join(Client, Client.id == FollowUpActionItem.client_id).filter(
        FollowUpActionItem.action_id == action_id).order_by(Client.client_short_name, FollowUpActionItem.id).with_for_update(of=FollowUpActionItem).all()
    nodes, assignments = plan['nodes'], plan['assignments']
    roots = [node for node in nodes if not node.get('parent_id')]
    ordered = [node for root in roots for node in [root, *[child for child in nodes if child.get('parent_id') == root['id']]]]
    half = (len(ordered) + 1) // 2
    lane_ids = {node['id'] for node in (ordered[:half] if payload.region == '2' else ordered[half:])}
    pool = [row.id for row, _ in rows if not assignments.get(str(row.id))]
    pool_half = (len(pool) + 1) // 2
    pool_ids = set(pool[:pool_half] if payload.region == '1' else pool[pool_half:])
    selected = [(row, client) for row, client in rows if payload.region == 'all'
                or (payload.region in ('1', '4') and row.id in pool_ids)
                or (payload.region in ('2', '3') and assignments.get(str(row.id)) in lane_ids)]
    if payload.plan_revision != plan['revision'] or payload.item_revisions != {row.id: row.revision for row, _ in selected}:
        raise HTTPException(409, '区域客户或跟进内容已发生变化，请刷新核对后重新清空')
    if not selected:
        return dict(removed_count=0, **read_action(action_id, db=db, user=user))
    item_ids = [row.id for row, _ in selected]
    snapshots = [dict(item_id=str(row.id), client_id=str(client.id), client_code=client.client_code,
                      client_name=client.client_name, client_short_name=client.client_short_name,
                      revision=row.revision, **snapshot(row)) for row, client in selected]
    # Keep prior note history in the action history before deleting its roster rows.
    for event in db.query(FollowUpActionHistory).filter(FollowUpActionHistory.item_id.in_(item_ids)).all():
        event.action_id = action_id
        event.item_id = None
    before = dict(kind='clear_clients', region=payload.region, clients=snapshots, count=len(selected))
    db.add(FollowUpActionHistory(action_id=action_id, before=before,
        after=dict(kind='clear_clients', region=payload.region, clients=[], count=0),
        actor_id=user.id, actor_name=user.full_name or user.username, created_at=business_now()))
    removed_ids = {str(item_id) for item_id in item_ids}
    saved_plan = db.get(FollowUpActionPlan, action_id)
    if saved_plan is None:
        saved_plan = FollowUpActionPlan(action_id=action_id, nodes=nodes)
        db.add(saved_plan)
    saved_plan.assignments = {item: target for item, target in assignments.items() if item not in removed_ids}
    saved_plan.revision = plan['revision'] + 1
    mirror_ids = {row.follow_up_id for row, _ in selected if row.follow_up_id}
    db.flush()
    for row, _ in selected:
        db.delete(row)
    db.flush()
    if mirror_ids:
        referenced = select(FollowUpActionItem.follow_up_id).where(FollowUpActionItem.follow_up_id.is_not(None))
        db.query(ClientFollowUp).filter(ClientFollowUp.id.in_(mirror_ids),
            ~ClientFollowUp.id.in_(referenced)).delete(synchronize_session=False)
    db.commit()
    return dict(removed_count=len(selected), **read_action(action_id, db=db, user=user))


@router.post('/{action_id}/match', dependencies=[write_access])
def match_clients(action_id: UUID, payload: MatchWrite, db=Depends(get_db)):
    action_or_404(db, action_id)
    # 名单导入专用的连续子串匹配，不使用分词/通配符规则，也不自动确认客户。
    conditions = [or_(func.lower(Client.client_name).contains(name.lower(), autoescape=True),
                      func.lower(Client.client_short_name).contains(name.lower(), autoescape=True)) for name in payload.names]
    candidates = db.query(Client.id, Client.client_code, Client.client_name, Client.client_short_name).filter(
        or_(*conditions)).order_by(Client.client_code, Client.id).all()
    existing = {str(client_id) for client_id, in db.query(FollowUpActionItem.client_id).filter_by(action_id=action_id)}
    return dict(items=[dict(input=name, candidates=[dict(id=str(client.id), client_code=client.client_code,
        client_name=client.client_name, client_short_name=client.client_short_name, already_added=str(client.id) in existing)
        for client in candidates if name.lower() in (client.client_name or '').lower()
        or name.lower() in (client.client_short_name or '').lower()]) for name in payload.names])
