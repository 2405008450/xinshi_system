"""人员身份独立于权限角色；管培生身份用于考勤免扣。"""
from sqlalchemy import Uuid,Boolean,DateTime,ForeignKey,inspect
from sqlalchemy.orm import mapped_column
from models import Base
from chat_time import now


class EmployeeIdentity(Base):
    __tablename__='employee_identity'
    user_id=mapped_column(Uuid,ForeignKey('app_user.id',ondelete='CASCADE'),primary_key=True)
    is_management_trainee=mapped_column(Boolean,nullable=False,default=False)
    updated_by=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=True)
    updated_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)


def trainee_ids(db,ids):
    if not ids or not inspect(db.connection()).has_table('employee_identity'):return set()
    return {uid for uid, in db.query(EmployeeIdentity.user_id).filter(EmployeeIdentity.user_id.in_(ids),EmployeeIdentity.is_management_trainee.is_(True)).all()}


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
