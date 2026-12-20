"""候选人薪资独立存储，不改写既有人选或面试字段。"""
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import Column,Uuid,ForeignKey,Numeric,String,Integer,DateTime,JSON,inspect
from sqlalchemy.orm import Session
from models import Base,AppUser
from recruitment_models import RecruitmentCandidate
from database import get_db
from routers.auth import get_current_user,require_any_permission
from annotation_progress_time import business_now,business_datetime

class RecruitmentCandidateSalary(Base):
    __tablename__='recruitment_candidate_salary'
    candidate_id=Column(Uuid,ForeignKey('recruitment_candidate.id',ondelete='CASCADE'),primary_key=True)
    monthly_salary=Column(Numeric(16,2))
    annual_salary=Column(Numeric(16,2))
    currency=Column(String(3),nullable=False,default='CNY')
    revision=Column(Integer,nullable=False,default=0)
    updated_by=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    updated_at=Column(DateTime(timezone=True),nullable=False,default=business_now)
    history=Column(JSON,nullable=False,default=list)

from dispatch_salary import DispatchSalary
from recruitment_dispatch_payment import find, month_of, view

class SalaryWrite(BaseModel):
    dispatch_salary:DispatchSalary|None=None
    revision:int=Field(ge=0)
    monthly_salary:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=2)
    annual_salary:Decimal|None=Field(default=None,ge=0,max_digits=16,decimal_places=2)
    currency:str=Field(default='CNY',pattern='^[A-Z]{3}$')

router=APIRouter()
def ready(db):
    if not inspect(db.connection()).has_table(RecruitmentCandidateSalary.__tablename__):raise HTTPException(503,'候选人薪资存储尚未初始化')

def serialize(row):
    return dict(monthly_salary=str(row.monthly_salary) if row and row.monthly_salary is not None else None,annual_salary=str(row.annual_salary) if row and row.annual_salary is not None else None,currency=row.currency if row else 'CNY',revision=row.revision if row else 0,updated_at=business_datetime(row.updated_at).isoformat() if row else None)

@router.get('/candidates/{candidate_id}/salary')
def read(candidate_id:UUID,db:Session=Depends(get_db)):
    ready(db)
    person=db.get(RecruitmentCandidate,candidate_id)
    if not person:raise HTTPException(404,'候选人不存在')
    return details(db,person,db.get(RecruitmentCandidateSalary,candidate_id))

def details(db,person,row):
    result=serialize(row)
    project=person.project
    if project and project.project_subtype=='全职外派':
        plan=(row.history[-1].get('after') or {}).get('dispatch_salary') if row and row.history else None
        result.update(dispatch=True,dispatch_salary=plan,month=month_of(project),order_no=project.order_no,
                      project_name=project.project_name,payment=view(find(db,person.id)))
    return result

@router.put('/candidates/{candidate_id}/salary',dependencies=[Depends(require_any_permission('projects:write'))])
def save(candidate_id:UUID,payload:SalaryWrite,db:Session=Depends(get_db),user:AppUser=Depends(get_current_user)):
    ready(db)
    candidate=db.query(RecruitmentCandidate).filter_by(id=candidate_id).with_for_update().one_or_none()
    if not candidate:raise HTTPException(404,'候选人不存在')
    row=db.get(RecruitmentCandidateSalary,candidate_id)
    if payload.revision!=(row.revision if row else 0):raise HTTPException(409,'薪资已由其他人修改，请刷新后再填写')
    if candidate.project and candidate.project.project_subtype=='全职外派':
        if not payload.dispatch_salary:raise HTTPException(422,'请填写外派月薪')
        if find(db,candidate_id,True):raise HTTPException(409,'已申请付款，不能修改该月薪资')
        payload.monthly_salary=payload.dispatch_salary.amount()
        payload.annual_salary=row.annual_salary if row else None
    elif payload.dispatch_salary:
        raise HTTPException(422,'仅全职外派使用外派月薪')
    before=serialize(row)
    if row is None:row=RecruitmentCandidateSalary(candidate_id=candidate_id,revision=0,history=[]);db.add(row)
    row.monthly_salary=payload.monthly_salary;row.annual_salary=payload.annual_salary;row.currency=payload.currency
    row.revision+=1;row.updated_by=user.id;row.updated_at=business_now()
    row.history=[*(row.history or []),dict(before=before,after=payload.model_dump(mode='json'),actor_id=str(user.id),at=row.updated_at.isoformat())]
    db.commit()
    db.info.pop('recruitment_pricing_candidates',None)
    return details(db,candidate,row)
