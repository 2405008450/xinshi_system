"""新咨询的独立、多次跟进记录；保留首次新增前的历史汇总。"""
from uuid import UUID, uuid4
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Uuid, ForeignKey, String, Text, DateTime, JSON, inspect
from models import Base, AppUser, Consultation
from database import get_db
from routers.auth import get_current_user, require_any_permission
from chat_time import now, api_time
from annotation_progress_time import business_datetime


class ConsultationFollowUp(Base):
    __tablename__ = 'consultation_follow_up'
    id = Column(Uuid, primary_key=True, default=uuid4)
    consultation_id = Column(Uuid, ForeignKey('consultation.id', ondelete='CASCADE'), nullable=False, index=True)
    request_id = Column(Uuid, nullable=False, unique=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(100), nullable=False)
    remarks = Column(Text, nullable=False, default='')
    person_id = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    actor_id = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    legacy_snapshot = Column(JSON)


class FollowUpWrite(BaseModel):
    request_id: UUID
    occurred_at: datetime
    status: str = Field(min_length=1, max_length=20)
    remarks: str = Field(default='', max_length=10000)
    person_id: UUID | None = None

    @field_validator('status')
    @classmethod
    def status_text(cls, value):
        if not value.strip(): raise ValueError('请填写跟进状态')
        return value.strip()

    @field_validator('occurred_at')
    @classmethod
    def time_zone(cls, value):
        if value.tzinfo is None: raise ValueError('跟进时间须包含 +08:00 时区')
        return business_datetime(value)


router = APIRouter()


def ready(db):
    return inspect(db.connection()).has_table(ConsultationFollowUp.__tablename__)


def legacy_value(row):
    return dict(count=row.follow_up_count or 0, occurred_at=business_datetime(row.follow_up_time).isoformat() if row.follow_up_time else None,
                status=row.follow_up_status or '', remarks=row.follow_up_remarks or '', person_id=str(row.follow_up_person_id) if row.follow_up_person_id else None)


def serialize(db, row, people=None):
    if people is None:
        people = {person.id: person.full_name or person.username for person in db.query(AppUser).filter(AppUser.id.in_([uid for uid in [row.person_id, row.actor_id] if uid]))}
    return api_time(dict(id=str(row.id), occurred_at=business_datetime(row.occurred_at), status=row.status, remarks=row.remarks,
                         person_name=people.get(row.person_id, '-'), actor_name=people.get(row.actor_id, '-'), created_at=business_datetime(row.created_at)))


@router.get('/{consultation_id}/follow-ups')
def listing(consultation_id: UUID, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=50), db=Depends(get_db)):
    consultation = db.get(Consultation, consultation_id)
    if not consultation: raise HTTPException(404, '咨询不存在')
    if not ready(db): return dict(ready=False, items=[], total=0, legacy=legacy_value(consultation), total_follow_up_count=consultation.follow_up_count or 0)
    query = db.query(ConsultationFollowUp).filter_by(consultation_id=consultation_id)
    first = query.order_by(ConsultationFollowUp.created_at, ConsultationFollowUp.id).first()
    rows = query.order_by(ConsultationFollowUp.occurred_at.desc(), ConsultationFollowUp.created_at.desc(), ConsultationFollowUp.id).offset((page-1)*page_size).limit(page_size).all()
    people_ids = {uid for row in rows for uid in [row.person_id, row.actor_id] if uid}
    people = {person.id: person.full_name or person.username for person in db.query(AppUser).filter(AppUser.id.in_(people_ids))} if people_ids else {}
    return dict(ready=True, total=query.count(), items=[serialize(db, row, people) for row in rows], legacy=first.legacy_snapshot if first else legacy_value(consultation), total_follow_up_count=consultation.follow_up_count or 0)


@router.post('/{consultation_id}/follow-ups', dependencies=[Depends(require_any_permission('consultations:write'))])
def create(consultation_id: UUID, payload: FollowUpWrite, db=Depends(get_db), actor=Depends(get_current_user)):
    return save_follow_up(consultation_id,payload,db,actor)


def save_follow_up(consultation_id,payload,db,actor,*,commit=True):
    if not ready(db): raise HTTPException(503, '跟进记录表尚未初始化，请联系管理员')
    consultation = db.query(Consultation).filter_by(id=consultation_id).with_for_update().first()
    if not consultation: raise HTTPException(404, '咨询不存在')
    existing = db.query(ConsultationFollowUp).filter_by(request_id=payload.request_id).first()
    if existing:
        if existing.consultation_id != consultation_id or existing.actor_id != actor.id: raise HTTPException(409, '请求标识已使用，请重新提交')
        if (existing.status, existing.remarks, existing.person_id, business_datetime(existing.occurred_at)) != (payload.status, payload.remarks.strip(), payload.person_id or actor.id, payload.occurred_at):
            raise HTTPException(409, '此请求已保存其他内容，请重新登记本次跟进')
        return serialize(db, existing)
    person_id = payload.person_id or actor.id
    if not db.query(AppUser).filter(AppUser.id==person_id, AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).first(): raise HTTPException(422, '请选择有效的跟进人')
    first = not db.query(ConsultationFollowUp.id).filter_by(consultation_id=consultation_id).first()
    row = ConsultationFollowUp(consultation_id=consultation_id, request_id=payload.request_id, occurred_at=payload.occurred_at, status=payload.status,
                              remarks=payload.remarks.strip(), person_id=person_id, actor_id=actor.id, legacy_snapshot=legacy_value(consultation) if first else None)
    db.add(row)
    consultation.follow_up_count = (consultation.follow_up_count or 0) + 1
    consultation.follow_up_time = payload.occurred_at.replace(tzinfo=None)
    consultation.follow_up_status = payload.status
    consultation.follow_up_remarks = payload.remarks.strip()
    consultation.follow_up_person_id = person_id
    consultation.updated_at = now().replace(tzinfo=None)
    if commit:db.commit()
    else:db.flush()
    return serialize(db, row)


class FollowUpBatch(BaseModel):
    items:list[FollowUpWrite]=Field(min_length=1,max_length=100)


@router.post('/{consultation_id}/follow-ups/batch',dependencies=[Depends(require_any_permission('consultations:write'))])
def create_batch(consultation_id:UUID,payload:FollowUpBatch,db=Depends(get_db),actor=Depends(get_current_user)):
    if len({item.request_id for item in payload.items})!=len(payload.items):raise HTTPException(422,'同一批次的行标识不能重复')
    try:
        items=[save_follow_up(consultation_id,item,db,actor,commit=False) for item in payload.items]
        db.commit()
        return dict(items=items,saved=True)
    except Exception:
        db.rollback()
        raise
