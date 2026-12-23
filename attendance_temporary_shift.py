"""本人单日临时调班；保留长期排班及原始打卡，统一重算考勤。"""
from datetime import date
from uuid import UUID,uuid4
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import Uuid,Date,DateTime,JSON,String,ForeignKey,UniqueConstraint,inspect
from sqlalchemy.orm import mapped_column
from models import Base
from chat_time import now,api_time


class TemporaryShift(Base):
    __tablename__='attendance_temporary_shift'
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    user_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    day=mapped_column(Date,nullable=False)
    shift_code=mapped_column(String(40),nullable=False)
    original_shift=mapped_column(JSON,nullable=False)
    revision=mapped_column(Uuid,nullable=False)
    history=mapped_column(JSON,nullable=False,default=list)
    updated_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(UniqueConstraint('user_id','day',name='uq_attendance_temporary_shift_user_day'),)


class ShiftWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    client_id:UUID
    day:date
    shift_code:str|None=None
    reason:str=Field(min_length=1,max_length=500)
    expected_revision:UUID|None=None
    @field_validator('reason')
    @classmethod
    def nonempty(cls,value):
        if not value.strip():raise ValueError('请填写临时调班原因')
        return value.strip()


def ready(db):return inspect(db.connection()).has_table(TemporaryShift.__tablename__)


def choices():
    from monthly_shift import SHIFTS
    from fixed_shift import FIXED_ONLY_SHIFTS
    return [*SHIFTS,*FIXED_ONLY_SHIFTS]


def effective_shifts(db,day,shifts,user_ids,*,rows=None):
    if rows is None:
        if not ready(db):return shifts
        rows = db.query(TemporaryShift).filter(TemporaryShift.user_id.in_(user_ids), TemporaryShift.day == day)
    values=dict(shifts);catalog={item['code']:item for item in choices()}
    for row in rows:
        target=catalog.get(row.shift_code)
        if not target:continue
        old=values.get(str(row.user_id)) or row.original_shift
        # 身份及夜间值班保留，清除旧班型的互斥开关和延迟派生值。
        clean={key:value for key,value in old.items() if key not in ('effective_periods','full_periods','clock_segments','delay_start_id','delay_minutes','delayed_start_at','delayed_end_at','original_start_at','original_end_at')}
        values[str(row.user_id)]={**clean,'flexible':False,'multiple_clock_sessions':False,'clock_pairs_unrestricted':False,'home_rotation':False,'home_office_day':False,'fixed':False,'continuation':False,**target,'temporary_shift_id':str(row.id),'temporary_shift_reason':row.history[-1]['reason'],'temporary_original_label':row.original_shift.get('label')}
    return values


def overview(db,user,day):
    from attendance_delay_start import active
    import attendance_service as service
    active(user)
    row=db.query(TemporaryShift).filter_by(user_id=user.id,day=day).first() if ready(db) else None
    shift=service.shift_for(db,user,day)
    return api_time({'ready':ready(db),'day':day,'current_shift':shift,'original_shift':row.original_shift if row else shift,'revision':row.revision if row else None,'active':bool(row and row.shift_code),'choices':choices(),'history':row.history if row else [],'amendment_used':bool(row and len(row.history)>=2),'can_amend':not row or len(row.history)<2})


def submit(db,user,payload):
    from attendance_delay_start import active
    import attendance_clock as clock
    import attendance_service as service
    from attendance_recalculation import recalculate
    active(user)
    if not ready(db):raise HTTPException(503,'临时调班记录表尚未初始化')
    clock.lock(db,user)
    row=db.query(TemporaryShift).filter_by(user_id=user.id,day=payload.day).with_for_update().first()
    if row and any(item['client_id']==str(payload.client_id) for item in row.history):
        previous=next(item for item in row.history if item['client_id']==str(payload.client_id))
        if previous['shift_code']!=payload.shift_code or previous['reason']!=payload.reason:raise HTTPException(409,'提交标识已使用，请重新打开窗口')
        return {'message':'该次调整已处理，请勿重复提交',**overview(db,user,payload.day)}
    if payload.day<now().date():raise HTTPException(422,'本人临时调班仅限今天或未来日期，历史考勤调整请联系行政与财务部')
    if (row.revision if row else None)!=payload.expected_revision:raise HTTPException(409,'班次已被调整，请刷新后重新核对')
    if row and len(row.history)>=2:raise HTTPException(409,'本日临时调班的一次修改机会已使用，不能再次修改')
    catalog={item['code']:item for item in choices()}
    if payload.shift_code is not None and payload.shift_code not in catalog:raise HTTPException(422,'目标班次无效')
    before=service.shift_for(db,user,payload.day)
    if not before:raise HTTPException(422,'所选日期没有有效原班次，请先由行政安排班次')
    if not row and payload.shift_code is None:raise HTTPException(422,'该日期尚无临时调班，无需恢复')
    target=catalog[payload.shift_code] if payload.shift_code else service.shifts_for(db,[user],payload.day,include_temporary=False).get(str(user.id))
    if not target:raise HTTPException(409,'当前正式排班已取消，请联系行政核对后恢复')
    if before['code']==target['code'] and not (row and (payload.shift_code is None or payload.reason!=row.history[-1]['reason'])):raise HTTPException(422,'目标与当前班次相同，无需调整')
    # 不能遗留新班型无法承载的既有组；加班专用组不受普通调班覆盖。
    policy=clock.clock_shift(target)
    sessions=db.query(clock.Clock).filter_by(user_id=user.id,day=payload.day).all() if clock.ready(db) else []
    if any(not item.shift_snapshot.get('overtime_only') and not item.shift_snapshot.get('night_duty_session') and not clock.allows_multiple(policy) and item.segment>=len(clock.segments(policy)) for item in sessions):raise HTTPException(409,'当天已有多组打卡，与目标班次不兼容，请联系行政核对，未调整任何记录')
    if row is None:
        row=TemporaryShift(id=uuid4(),user_id=user.id,day=payload.day,original_shift=jsonable_encoder(before),history=[])
        db.add(row)
    row.shift_code=payload.shift_code or ''
    row.revision=payload.client_id;row.updated_at=now()
    row.history=[*row.history,{'client_id':str(payload.client_id),'shift_code':payload.shift_code,'before':before['label'],'after':target['label'],'before_snapshot':jsonable_encoder(before),'after_snapshot':jsonable_encoder(target),'reason':payload.reason,'actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat()}]
    try:
        db.flush()
        counts=recalculate(db,user,payload.day,payload.day,[user.id],reason=f'本人临时调班：{payload.reason}')
        db.commit()
    except Exception:db.rollback();raise
    # 重用考勤刷新事件，不额外生成聊天消息或全员通知。
    from attendance_notifications import publish_leave_notifications
    publish_leave_notifications([(user.id,{'type':'attendance_clock_changed'})])
    return {'message':'临时班次已生效，考勤已按新班次重算','recalculated':counts,**overview(db,user,payload.day)}
