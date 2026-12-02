"""人员身份独立于权限角色；管培生身份用于考勤免扣。"""
from sqlalchemy import Uuid,Boolean,Date,DateTime,ForeignKey,UniqueConstraint,inspect,or_
from sqlalchemy.orm import mapped_column
from models import Base
from chat_time import now
from uuid import uuid4

class EmployeeIdentityPeriod(Base):
    __tablename__='employee_identity_period'
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    user_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False,index=True)
    start_date=mapped_column(Date,nullable=False)
    end_date=mapped_column(Date,nullable=False)
    is_management_trainee=mapped_column(Boolean,nullable=False)
    created_by=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=True)
    created_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(UniqueConstraint('user_id','start_date','end_date',name='uq_employee_identity_period_range'),)


class EmployeeIdentity(Base):
    __tablename__='employee_identity'
    user_id=mapped_column(Uuid,ForeignKey('app_user.id',ondelete='CASCADE'),primary_key=True)
    is_management_trainee=mapped_column(Boolean,nullable=False,default=False)
    updated_by=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=True)
    updated_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)


def trainee_ids(db,ids,day=None):
    if not ids or not inspect(db.connection()).has_table('employee_identity'):return set()
    result={uid for uid, in db.query(EmployeeIdentity.user_id).filter(EmployeeIdentity.user_id.in_(ids),EmployeeIdentity.is_management_trainee.is_(True)).all()}
    if day is not None and inspect(db.connection()).has_table(EmployeeIdentityPeriod.__tablename__):
        for row in db.query(EmployeeIdentityPeriod).filter(EmployeeIdentityPeriod.user_id.in_(ids),EmployeeIdentityPeriod.start_date<=day,EmployeeIdentityPeriod.end_date>day).order_by(EmployeeIdentityPeriod.start_date):
            if row.is_management_trainee:result.add(row.user_id)
            else:result.discard(row.user_id)
    return result


def write(db,person,enabled,actor_id=None):
    from fastapi import HTTPException
    if not inspect(db.connection()).has_table('employee_identity'):
        if enabled:raise HTTPException(503,'人员身份表尚未初始化')
        return
    db.flush();row=db.get(EmployeeIdentity,person.id)
    before=bool(row and row.is_management_trainee)
    if before==enabled:return
    if not row:row=EmployeeIdentity(user_id=person.id);db.add(row)
    row.is_management_trainee=enabled;row.updated_by=actor_id;row.updated_at=now()
    if actor_id:
        from attendance_recalculation import AttendanceRuleAudit
        db.add(AttendanceRuleAudit(entity_id=person.id,entity_type='employee_identity',actor_id=actor_id,reason='调整管培生身份',before={'is_management_trainee':before},after={'is_management_trainee':enabled}))
