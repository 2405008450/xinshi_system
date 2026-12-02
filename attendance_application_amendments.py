"""考勤申请本人一次修改；复用现有审计表，同事务保存原值、新值及重算。"""
from datetime import datetime
from typing import Literal
from uuid import UUID,uuid4
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,ConfigDict,Field,field_validator,ValidationError
from sqlalchemy import inspect
from attendance_models import AttendanceDelayStart,AttendanceLeave,AttendanceCompTimeRequest
from attendance_recalculation import AttendanceRuleAudit
from chat_time import now,api_time

KINDS={'delay':AttendanceDelayStart,'leave':AttendanceLeave,'comp_time':AttendanceCompTimeRequest}
LABELS={'delay':'延迟上班申请','leave':'请假申请','comp_time':'调休申请'}
Kind=Literal['delay','leave','comp_time']

class AmendmentWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    client_id:UUID
    expected_revision:int=Field(default=0,ge=0)
    requested_start:datetime|None=None
    start_at:datetime|None=None
    end_at:datetime|None=None
    reason:str=Field(min_length=1,max_length=1000)
    @field_validator('reason')
    @classmethod
    def nonempty(cls,value):
        if not value.strip():raise ValueError('请填写申请事由')
        return value.strip()


def audits(db,kind,identity):
    if not inspect(db.connection()).has_table(AttendanceRuleAudit.__tablename__):return []
    return db.query(AttendanceRuleAudit).filter_by(entity_id=identity,entity_type='application_amendment_'+kind).order_by(AttendanceRuleAudit.created_at,AttendanceRuleAudit.id).all()


def snapshot(kind,row):
    fields=['id','user_id','reason','created_at']+(['requested_start'] if kind=='delay' else ['start_at','end_at'])
    if kind=='leave':fields+=['days']
    if kind=='comp_time':fields+=['minutes','status','allocation_snapshot']
    return jsonable_encoder(api_time({name:getattr(row,name) for name in fields}))


def record(db,kind,row):
    changes=audits(db,kind,row.id)
    history=[{'actor_id':str(item.actor_id),'actor_name':item.after.get('_actor_name',''),
              'created_at':api_time(item.created_at),'before':item.before,
              'after':{key:value for key,value in item.after.items() if not key.startswith('_')}} for item in changes]
    return {**snapshot(kind,row),'kind':kind,'amendment_used':bool(changes),'revision':len(changes),
            'can_amend':not changes and (kind!='comp_time' or row.status=='pending'), 'history':history}


def mine(db,user,kind,company=False):
    from attendance_delay_start import active
    active(user)
    if company:
        from hr_access import require_hr
        require_hr(db,user)
    model=KINDS[kind]
    if not inspect(db.connection()).has_table(model.__tablename__):return {'items':[]}
    query=db.query(model)
    if not company:query=query.filter_by(user_id=user.id)
    from models import AppUser
    rows=query.order_by(model.created_at.desc(),model.id).limit(100).all()
    names={person.id:person.full_name or person.username for person in db.query(AppUser).filter(AppUser.id.in_({row.user_id for row in rows})).all()}
    return {'items':[{**record(db,kind,row),'user_name':names.get(row.user_id,'-')} for row in rows]}


def amend(db,user,kind,identity,payload):
    from attendance_delay_start import active,DelayWrite
    from attendance_clock import lock
    from attendance_service import LeaveWrite,preview_leave,stamp
    from attendance_recalculation import recalculate
    from attendance_notifications import queue_attendance_notifications,publish_leave_notifications
    from models import EmployeeLeave
    active(user)
    if not inspect(db.connection()).has_table(AttendanceRuleAudit.__tablename__):raise HTTPException(503,'考勤修改记录表尚未初始化，不能丢失修改记录')
    lock(db,user)
    row=db.query(KINDS[kind]).filter_by(id=identity,user_id=user.id).with_for_update().first()
    if not row:raise HTTPException(404,'未找到本人的申请')
    request=payload.model_dump(mode='json')
    history=audits(db,kind,row.id)
    previous=next((item for item in history if item.after.get('_client_id')==str(payload.client_id)),None)
    if previous:
        if previous.after.get('_request')!=request:raise HTTPException(409,'提交标识已使用，请重新打开申请')
        return {'record':record(db,kind,row),'message':'本次修改已保存，请勿重复提交'}
    if history:raise HTTPException(409,'本申请的一次修改机会已使用，不能再次修改')
    if payload.expected_revision!=len(history):raise HTTPException(409,'申请已变更，请刷新后核对')
    if kind=='comp_time' and row.status!='pending':raise HTTPException(409,'只能修改待审批的调休申请')
    before=snapshot(kind,row)
    try:
        if kind=='delay':
            value=DelayWrite(client_id=payload.client_id,requested_start=payload.requested_start,reason=payload.reason)
            if value.requested_start.date()<now().date():raise HTTPException(422,'不能申请过去日期的延迟上班')
            if stamp(row.requested_start)==value.requested_start and row.reason==value.reason:raise HTTPException(422,'申请内容未变化，不消耗修改机会')
            old_day=stamp(row.requested_start).date()
            row.requested_start=value.requested_start;row.reason=value.reason
            db.flush()
            for day in {old_day,value.requested_start.date()}:recalculate(db,user,day,day,[user.id],reason='延迟上班申请一次修改')
        else:
            value=LeaveWrite(client_id=payload.client_id,start_at=payload.start_at,end_at=payload.end_at,reason=payload.reason)
            if stamp(row.start_at)==value.start_at and stamp(row.end_at)==value.end_at and row.reason==value.reason:raise HTTPException(422,'申请内容未变化，不消耗修改机会')
            leaves=db.query(EmployeeLeave.id).filter(EmployeeLeave.employee_id==user.id,EmployeeLeave.start_date<value.end_at.replace(tzinfo=None),EmployeeLeave.end_date>value.start_at.replace(tzinfo=None))
            if kind=='leave':leaves=leaves.filter(EmployeeLeave.id!=row.id)
            if leaves.first():raise HTTPException(409,'所选时段与已有请假重叠')
            requests=db.query(AttendanceCompTimeRequest.id).filter(AttendanceCompTimeRequest.user_id==user.id,AttendanceCompTimeRequest.status.in_(['pending','approved']),AttendanceCompTimeRequest.start_at<value.end_at,AttendanceCompTimeRequest.end_at>value.start_at)
            if kind=='comp_time':requests=requests.filter(AttendanceCompTimeRequest.id!=row.id)
            if requests.first():raise HTTPException(409,'所选时段与已有调休申请重叠')
            preview=preview_leave(db,user,value)
            if preview['minutes']<=0:raise HTTPException(422,'所选时段没有有效出勤班次')
            if kind=='leave':
                old=(stamp(row.start_at).date(),stamp(row.end_at).date())
                employee=db.get(EmployeeLeave,row.id)
                if not employee or employee.employee_id!=user.id:raise HTTPException(409,'请假关联记录不一致，请联系行政核对')
                row.start_at=value.start_at;row.end_at=value.end_at;row.reason=value.reason;row.days=jsonable_encoder(preview['days'])
                employee.start_date=value.start_at.replace(tzinfo=None);employee.end_date=value.end_at.replace(tzinfo=None)
                employee.reason=value.reason;employee.updated_by=user.id;employee.updated_at=now().replace(tzinfo=None)
                db.flush()
                for start,end in {old,(value.start_at.date(),value.end_at.date())}:recalculate(db,user,start,end,[user.id],reason='请假申请一次修改')
            else:
                import math
                from attendance_comp_time import balances
                if value.start_at<now():raise HTTPException(422,'请选择未来的调休时段')
                balance=balances(db,[user],now().date(),exclude_request_id=row.id)[0]
                minutes=math.ceil(preview['minutes'])
                if not balance['eligible'] or minutes>balance['available_minutes']:raise HTTPException(422,'补班及其他调休占用后，剩余调休额度不足')
                row.start_at=value.start_at;row.end_at=value.end_at;row.reason=value.reason;row.minutes=minutes
                row.allocation_snapshot=jsonable_encoder(api_time({'balance':balance,'days':preview['days'],'policy':'makeup-first-v1'}))
        after=snapshot(kind,row)
        if before==after:raise HTTPException(422,'申请内容未变化，不消耗修改机会')
        db.add(AttendanceRuleAudit(id=uuid4(),entity_id=row.id,entity_type='application_amendment_'+kind,actor_id=user.id,
               reason='本人申请一次修改',before=before,after={**after,'_client_id':str(payload.client_id),'_request':request,'_actor_name':user.full_name or user.username},created_at=now()))
        events=[]
        if kind in ('delay','leave'):
            def summary(value):
                return ('预计上班：'+value['requested_start'] if kind=='delay' else value['start_at']+' 至 '+value['end_at'])+'；事由：'+value['reason']
            events=queue_attendance_notifications(db,user,row.id,LABELS[kind]+'修改 · '+(user.full_name or user.username),
                    '修改前：'+summary(before)+'\n修改后：'+summary(after),'attendance_delay_start' if kind=='delay' else 'attendance_leave')
        db.commit()
    except ValidationError:
        db.rollback();raise HTTPException(422,'请填写有效的申请时间（UTC+8）和事由，结束时间须晚于开始时间，单次最多31天')
    except Exception:
        db.rollback();raise
    publish_leave_notifications([*events,(user.id,{'type':'attendance_clock_changed'}),(user.id,{'type':'annual_leave_changed'})])
    return {'record':record(db,kind,row),'message':'申请已修改，修改前后内容已留档；本次修改机会已使用'}
