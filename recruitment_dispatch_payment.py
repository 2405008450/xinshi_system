"""外派子单按候选人申请付款，金额取自已保存的月薪。"""
import logging
import re
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Column, Uuid, String, Numeric, Date, DateTime, Text, Integer, ForeignKey, JSON, UniqueConstraint, inspect

from annotation_progress_time import business_now, business_datetime
from database import get_db
from models import Base, AppNotification
from recruitment_models import RecruitmentCandidate, RecruitmentProject
from routers.auth import get_current_user, require_any_permission
from hr_access import require_hr

router = APIRouter()

class DispatchPayment(Base):
    __tablename__='recruitment_dispatch_payment'
    __table_args__=(UniqueConstraint('candidate_id','month'),)
    id=Column(Uuid,primary_key=True,default=uuid4)
    project_id=Column(Uuid,ForeignKey('recruitment_project.id'),nullable=False,index=True)
    candidate_id=Column(Uuid,ForeignKey('recruitment_candidate.id'),nullable=False)
    month=Column(String(7),nullable=False)
    order_no=Column(String(80),nullable=False)
    project_name=Column(String(500))
    candidate_name=Column(String(255),nullable=False)
    currency=Column(String(3),nullable=False)
    amount=Column(Numeric(16,2),nullable=False)
    due=Column(Date,nullable=False,index=True)
    requester_id=Column(Uuid,ForeignKey('app_user.id'),nullable=False)
    requester=Column(String(255),nullable=False)
    requested_at=Column(DateTime(timezone=True),nullable=False,default=business_now)
    paid_by=Column(Uuid,ForeignKey('app_user.id'))
    payer=Column(String(255))
    paid_at=Column(DateTime(timezone=True))
    proof=Column(Text,nullable=False,default='')
    revision=Column(Integer,nullable=False,default=1)
    history=Column(JSON,nullable=False,default=list)

def month_of(project):
    if not project or project.project_subtype!='全职外派':return None
    match=re.fullmatch(r'dispatch-month:([0-9a-f-]{36}):(\d{4}-(0[1-9]|1[0-2]))',project.idempotency_key or '')
    if match and project.order_no.endswith('.0'+match[3]):return match[2]

def find(db,candidate_id,lock=False):
    if not inspect(db.connection()).has_table(DispatchPayment.__tablename__):
        if lock:raise HTTPException(503,'外派付款表尚未初始化')
        return None
    q=db.query(DispatchPayment).filter_by(candidate_id=candidate_id)
    return (q.with_for_update() if lock else q).first()

def view(row):
    if row is None:return None
    return dict(id=str(row.id),order_no=row.order_no,project_name=row.project_name,candidate_name=row.candidate_name,
                month=row.month,amount=str(row.amount),currency=row.currency,due=row.due.isoformat(),requester=row.requester,
                paid=bool(row.paid_at),payer=row.payer,paid_at=business_datetime(row.paid_at).isoformat() if row.paid_at else None,
                proof=row.proof,revision=row.revision)

class Request(BaseModel):
    due:date
    revision:int=Field(ge=1)
    amount:Decimal=Field(gt=0,decimal_places=2,max_digits=16)

class Status(BaseModel):
    revision:int=Field(ge=1)
    paid:bool
    proof:str=Field(default='',max_length=50000)

@router.post('/candidates/{candidate_id}/payment-request',dependencies=[Depends(require_any_permission('projects:write'))])
def request_payment(candidate_id:UUID,data:Request,db=Depends(get_db),user=Depends(get_current_user)):
    from recruitment_candidate_salary import RecruitmentCandidateSalary
    person=db.query(RecruitmentCandidate).filter_by(id=candidate_id).with_for_update().one_or_none()
    if not person:raise HTTPException(404,'人选不存在')
    project=db.query(RecruitmentProject).filter_by(id=person.project_id).with_for_update().populate_existing().one()
    month=month_of(project)
    if not month:raise HTTPException(422,'仅全职外派月度子订单可申请付款')
    salary=db.get(RecruitmentCandidateSalary,person.id)
    if not salary or data.revision!=salary.revision or salary.monthly_salary!=data.amount:
        raise HTTPException(409,'人选月薪已变化，请重新读取后申请')
    if find(db,person.id,True):raise HTTPException(409,'该人选本月已申请付款')
    row=DispatchPayment(project_id=project.id,candidate_id=person.id,month=month,order_no=project.order_no,
        project_name=project.project_name,candidate_name=person.candidate_name,amount=salary.monthly_salary,
        currency=salary.currency,due=data.due,requester_id=user.id,requester=user.full_name or user.username)
    db.add(row)
    db.flush()
    result=view(row)
    db.commit()
    return result

@router.get('/dispatch-payments/list')
def payments(db=Depends(get_db),user=Depends(get_current_user)):
    require_hr(db,user)
    return [view(row) for row in db.query(DispatchPayment).order_by(DispatchPayment.paid_at.isnot(None),DispatchPayment.due,DispatchPayment.requested_at.desc())]

@router.put('/dispatch-payments/{uid}')
def update_payment(uid:UUID,data:Status,db=Depends(get_db),user=Depends(get_current_user)):
    from business_finance_payment import promote_payment_proofs
    require_hr(db,user)
    row=db.query(DispatchPayment).filter_by(id=uid).with_for_update().one_or_none()
    if not row:raise HTTPException(404,'付款请求不存在')
    if row.revision!=data.revision:raise HTTPException(409,'付款记录已更新，请刷新')
    promote_payment_proofs(db,{'proofs':data.proof})
    now=business_now()
    notify=data.paid and not row.paid_at
    row.history=[*row.history,dict(before=view(row),actor=str(user.id),at=now.isoformat())]
    row.proof=data.proof
    row.revision+=1
    if notify:
        row.payer=user.full_name or user.username
        row.paid_by=user.id
        row.paid_at=now
        notice=AppNotification(id=uuid4(),recipient_user_id=row.requester_id,notification_type='dispatch_paid',related_entity_id=row.id,
            title=f'外派月薪已付款 · {row.order_no}',content=f'{row.project_name or ""} · {row.candidate_name} · {row.month} 月薪已由{row.payer}支付，请在简历人选跟进情况表查看付款详情。',
            is_read=False,created_at=now.replace(tzinfo=None))
        db.add(notice)
    elif not data.paid:
        row.payer=row.paid_by=row.paid_at=None
    db.flush()
    result=view(row)
    if notify:
        from schemas import NotificationResponse
        recipient=row.requester_id
        message=NotificationResponse.model_validate(notice).model_dump(mode='json')
    db.commit()
    if notify:
        from notification_ws import dispatch_personal_message
        try:dispatch_personal_message(recipient,{'type':'notification','notification':message})
        except Exception:logging.getLogger(__name__).exception('付款提醒已保存，实时推送失败')
    return result
