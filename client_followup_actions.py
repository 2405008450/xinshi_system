"""按行动组织多客户跟进，修改时保留前后版本。"""
from datetime import date
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid, func
from models import Base, Client, AppUser
from database import get_db
from annotation_progress_time import business_now, business_datetime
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


class ActionWrite(BaseModel):
    id: UUID
    action_date: date = Field(default_factory=lambda: business_now().date())
    responsible_id: UUID | None = None


class ActionUpdate(BaseModel):
    revision: int = Field(ge=1)
    responsible_id: UUID


class ItemWrite(BaseModel):
    revision: int = Field(ge=1)
    customer_description: str = Field(default='', max_length=10000)
    content: str = Field(default='', max_length=10000)
    followed_on: date
    followed_by: str = Field(min_length=1, max_length=100)
    planned_contact_id: UUID | None = None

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
    row = query.with_for_update().first() if lock else query.first()
    if row is None:
        raise HTTPException(404, '跟进行动不存在')
    return row


def snapshot(row):
    return dict(customer_description=row.customer_description, content=row.content,
                followed_on=row.followed_on.isoformat(), followed_by=row.followed_by,
                planned_contact_id=str(row.planned_contact_id) if row.planned_contact_id else None,
                planned_contact_name=row.planned_contact_name)


def staff(db, user_id):
    row = db.query(AppUser).filter(AppUser.id==user_id, AppUser.is_deleted.is_(False)).first()
    if row is None:
        raise HTTPException(422, '请选择公司人员名单中的有效人员')
    return row


def action_snapshot(row):
    return dict(action_date=row.action_date.isoformat(), responsible_id=str(row.responsible_id) if row.responsible_id else None,
                responsible_name=row.responsible_name)


def history(db, row, before, user):
    db.add(FollowUpActionHistory(item_id=row.id, before=before, after=snapshot(row),
                                actor_id=user.id, actor_name=user.full_name or user.username,
                                created_at=business_now()))


@router.get('', dependencies=[read_access])
def list_actions(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                 db=Depends(get_db), user=Depends(get_current_user)):
    query = db.query(FollowUpAction)
    total = query.count()
    rows = query.order_by(FollowUpAction.action_date.desc(), FollowUpAction.created_at.desc(),
                          FollowUpAction.id.desc()).offset((page-1)*page_size).limit(page_size).all()
    counts = dict(db.query(FollowUpActionItem.action_id, func.count(FollowUpActionItem.id)).filter(
        FollowUpActionItem.action_id.in_([row.id for row in rows])).group_by(FollowUpActionItem.action_id).all())
    return dict(total=total, items=[dict(id=str(row.id), action_date=row.action_date.isoformat(),
                client_count=counts.get(row.id, 0), created_by_name=row.created_by_name, responsible_name=row.responsible_name,
                created_at=business_datetime(row.created_at).isoformat()) for row in rows],
                defaults=dict(action_date=business_now().date().isoformat(), followed_by=user.full_name or user.username,
                              responsible_id=str(user.id)),
                staff_options=[dict(id=str(person.id), name=person.full_name or person.username,
                                    department=person.department, is_active=person.is_active)
                               for person in db.query(AppUser).filter(AppUser.is_deleted.is_(False)).order_by(
                                   AppUser.full_name, AppUser.username, AppUser.id).all()])


@router.post('', dependencies=[write_access])
def create_action(payload: ActionWrite, db=Depends(get_db), user=Depends(get_current_user)):
    row = db.get(FollowUpAction, payload.id)
    if not row:
        owner = staff(db, payload.responsible_id or user.id)
        row = FollowUpAction(id=payload.id, action_date=payload.action_date,
                             responsible_id=owner.id, responsible_name=owner.full_name or owner.username, revision=1,
                             created_by_name=user.full_name or user.username, created_at=business_now())
        db.add(row)
        try:
            db.flush()
            db.add(FollowUpActionHistory(action_id=row.id, before=None, after=action_snapshot(row),
                                        actor_id=user.id, actor_name=user.full_name or user.username, created_at=business_now()))
            db.commit()
        except Exception:
            db.rollback()
            if db.get(FollowUpAction, payload.id) is None:
                raise
    return dict(id=str(payload.id))


@router.put('/{action_id}', dependencies=[write_access])
def update_action(action_id: UUID, payload: ActionUpdate, db=Depends(get_db), user=Depends(get_current_user)):
    row = action_or_404(db, action_id, lock=True)
    if row.responsible_id == payload.responsible_id:
        return dict(revision=row.revision)
    if row.revision != payload.revision:
        raise HTTPException(409, '行动负责人已被修改，请刷新后再保存')
    owner = staff(db, payload.responsible_id)
    before = action_snapshot(row)
    row.responsible_id = owner.id
    row.responsible_name = owner.full_name or owner.username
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
    return dict(id=str(action.id), revision=action.revision, **action_snapshot(action), items=[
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
        row = FollowUpActionItem(action_id=action_id, client_id=client_id, customer_description='', content='',
                                 followed_on=action.action_date, followed_by=user.full_name or user.username, revision=1)
        db.add(row)
        db.flush()
        history(db, row, None, user)
    db.commit()
    return dict(id=str(row.id))


@router.put('/{action_id}/items/{item_id}', dependencies=[write_access])
def save_item(action_id: UUID, item_id: UUID, payload: ItemWrite,
              db=Depends(get_db), user=Depends(get_current_user)):
    row = db.query(FollowUpActionItem).filter_by(id=item_id, action_id=action_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, '本行动中没有此客户')
    values = payload.model_dump(exclude={'revision'}, mode='json')
    planned = staff(db, payload.planned_contact_id) if payload.planned_contact_id else None
    values['planned_contact_name'] = (planned.full_name or planned.username) if planned else None
    before = snapshot(row)
    if values == before:
        return dict(revision=row.revision)
    if payload.revision != row.revision:
        raise HTTPException(409, '此客户的跟进已被修改，请刷新后再保存')
    for field in ('customer_description', 'content', 'followed_by'):
        setattr(row, field, getattr(payload, field))
    row.followed_on = payload.followed_on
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
    return dict(revision=row.revision)


@router.get('/{action_id}/items/{item_id}/history', dependencies=[read_access])
def read_item_history(action_id: UUID, item_id: UUID, db=Depends(get_db)):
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
