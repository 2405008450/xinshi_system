"""客户跟进记录，业务日期与实际录入人分别保存。"""
from datetime import date
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Date, DateTime, ForeignKey, Index, String, Text, Uuid, literal
from sqlalchemy.exc import IntegrityError
from models import Base, Client
from database import get_db
from annotation_progress_time import business_now, business_datetime
from routers.auth import get_current_user, require_permission


class ClientFollowUp(Base):
    __tablename__ = 'client_follow_up'
    __table_args__ = (Index('ix_client_follow_up_client_date', 'client_id', 'followed_on', 'created_at'),)
    id = Column(Uuid, primary_key=True, default=uuid4)
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'), nullable=False)
    content = Column(Text, nullable=False)
    followed_on = Column(Date, nullable=False)
    followed_by = Column(String(100), nullable=False)
    created_by = Column(Uuid, nullable=False)
    created_by_name = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)


class FollowUpWrite(BaseModel):
    id: UUID
    content: str = Field(min_length=1, max_length=10000)
    followed_on: date = Field(default_factory=lambda: business_now().date())
    followed_by: str | None = Field(default=None, max_length=100)

    @field_validator('content', 'followed_by')
    @classmethod
    def trim_text(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError('请填写跟进情况和跟进人')
        return value


router = APIRouter(prefix='/{client_id}/follow-ups', tags=['客户跟进'])


def serialize(row):
    return dict(id=str(row.id), content=row.content, followed_on=row.followed_on.isoformat(),
                followed_by=row.followed_by, created_by_name=row.created_by_name,
                created_at=business_datetime(row.created_at).isoformat())


@router.get('', dependencies=[Depends(require_permission('clients:read'))])
def read_followups(client_id: UUID, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                   db=Depends(get_db), user=Depends(get_current_user)):
    if not db.get(Client, client_id):
        raise HTTPException(404, '客户不存在')
    # 直接读取行动名单：尚未填写跟进内容的客户也显示，旧的同步副本不重复展示。
    from client_followup_actions import FollowUpAction, FollowUpActionItem
    manual = db.query(ClientFollowUp.id.label('record_id'), literal('manual').label('source'),
                      ClientFollowUp.followed_on.label('followed_on'), ClientFollowUp.created_at.label('created_at')).filter(
        ClientFollowUp.client_id == client_id,
        ~db.query(FollowUpActionItem.id).filter(FollowUpActionItem.follow_up_id == ClientFollowUp.id).exists())
    actions = db.query(FollowUpActionItem.id.label('record_id'), literal('action').label('source'),
                       FollowUpActionItem.followed_on.label('followed_on'), FollowUpAction.created_at.label('created_at')).join(
        FollowUpAction, FollowUpAction.id == FollowUpActionItem.action_id).filter(FollowUpActionItem.client_id == client_id)
    combined = manual.union_all(actions).subquery()
    query = db.query(combined)
    total = query.count()
    rows = query.order_by(combined.c.followed_on.desc(), combined.c.created_at.desc(),
                          combined.c.record_id.desc(), combined.c.source).offset((page - 1) * page_size).limit(page_size).all()
    manual_ids = [row.record_id for row in rows if row.source == 'manual']
    action_ids = [row.record_id for row in rows if row.source == 'action']
    records = {row.id: dict(serialize(row), source='manual') for row in db.query(ClientFollowUp).filter(ClientFollowUp.id.in_(manual_ids))}
    action_records = {item.id: dict(id=str(item.id), source='action', action_id=str(action.id),
        action_date=action.action_date.isoformat(), responsible_name=action.responsible_name,
        customer_description=item.customer_description, content=item.content,
        planned_contact_name=item.planned_contact_name, followed_on=item.followed_on.isoformat(),
        followed_by=item.followed_by, created_by_name=action.created_by_name,
        created_at=business_datetime(action.created_at).isoformat())
        for item, action in db.query(FollowUpActionItem, FollowUpAction).join(
            FollowUpAction, FollowUpAction.id == FollowUpActionItem.action_id).filter(FollowUpActionItem.id.in_(action_ids))}
    return dict(items=[(action_records if row.source == 'action' else records)[row.record_id] for row in rows], total=total,
                defaults=dict(followed_on=business_now().date().isoformat(),
                              followed_by=user.full_name or user.username))


def existing_result(row, client_id, payload, user):
    if (row.client_id != client_id or row.created_by != user.id or row.content != payload.content
            or row.followed_on != payload.followed_on
            or row.followed_by != (payload.followed_by or user.full_name or user.username)):
        raise HTTPException(409, '这次跟进记录已经保存，请刷新后新增另一条记录')
    return serialize(row)


@router.post('', dependencies=[Depends(require_permission('clients:write'))])
def create_followup(client_id: UUID, payload: FollowUpWrite,
                    db=Depends(get_db), user=Depends(get_current_user)):
    if not db.get(Client, client_id):
        raise HTTPException(404, '客户不存在')
    previous = db.get(ClientFollowUp, payload.id)
    if previous:
        return existing_result(previous, client_id, payload, user)
    row = ClientFollowUp(id=payload.id, client_id=client_id, content=payload.content,
                         followed_on=payload.followed_on, followed_by=payload.followed_by or user.full_name or user.username,
                         created_by=user.id, created_by_name=user.full_name or user.username,
                         created_at=business_now())
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = db.get(ClientFollowUp, payload.id)
        if previous:
            return existing_result(previous, client_id, payload, user)
        raise
    db.refresh(row)
    return serialize(row)
