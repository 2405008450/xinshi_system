"""补卡申请、行政确认及跨日签退的后续上班基准；所有过程留记录。"""
from department_utils import ADMIN_DEPARTMENT_NAMES
from attendance_recalculation import calculation_scope,project
from datetime import date,datetime,timedelta
from uuid import UUID,uuid4
from typing import Literal
from types import SimpleNamespace
from fastapi import APIRouter,Depends,HTTPException,Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,Field,StrictBool,ConfigDict,field_validator,model_validator
from sqlalchemy import Uuid,Date,DateTime,String,Text,JSON,ForeignKey,Integer,Index,inspect,or_
from sqlalchemy.orm import Mapped,mapped_column
from models import Base,AppUser,AppNotification
from attendance_models import AttendanceClockSession as Clock
from database import get_db
from routers.auth import get_current_user
from chat_time import now,api_time
from hr_access import require_hr


class ClockCorrection(Base):
    __tablename__='attendance_clock_correction'
    id:Mapped[UUID]=mapped_column(Uuid,primary_key=True,default=uuid4)
    client_id:Mapped[UUID]=mapped_column(Uuid,unique=True,nullable=False)
    user_id:Mapped[UUID]=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    day:Mapped[date]=mapped_column(Date,nullable=False)
    kind:Mapped[str]=mapped_column(String(10),nullable=False)
    record_id:Mapped[UUID|None]=mapped_column(Uuid,ForeignKey('attendance_clock_session.id'))
    segment:Mapped[int]=mapped_column(Integer,nullable=False,default=0)
    requested_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    reason:Mapped[str]=mapped_column(Text,nullable=False)
    evidence:Mapped[str]=mapped_column(Text,nullable=False,default='')
    declarations:Mapped[dict]=mapped_column(JSON,nullable=False,default=dict)
    status:Mapped[str]=mapped_column(String(20),nullable=False,default='pending')
    original:Mapped[dict]=mapped_column(JSON,nullable=False,default=dict)
    history:Mapped[list]=mapped_column(JSON,nullable=False,default=list)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,default=now)
    confirmed_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    confirmed_by:Mapped[UUID|None]=mapped_column(Uuid,ForeignKey('app_user.id'))
    __table_args__=(Index('ix_clock_correction_user_day','user_id','day'),)


class AttendanceStartAdjustment(Base):
    __tablename__='attendance_start_adjustment'
    id:Mapped[UUID]=mapped_column(Uuid,primary_key=True,default=uuid4)
    source_clock_id:Mapped[UUID]=mapped_column(Uuid,ForeignKey('attendance_clock_session.id'),unique=True,nullable=False)
    user_id:Mapped[UUID]=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    day:Mapped[date]=mapped_column(Date,nullable=False)
    segment:Mapped[int]=mapped_column(Integer,nullable=False,default=0)
    next_start:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    reason:Mapped[str]=mapped_column(Text,nullable=False)
    history:Mapped[list]=mapped_column(JSON,nullable=False,default=list)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,default=now)
    __table_args__=(Index('ix_attendance_start_adjustment_user_day','user_id','day'),)


class CorrectionWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    client_id:UUID
    day:date
    kind:Literal['in','out']
    record_id:UUID|None=None
    check_in_correction_id:UUID|None=None
    resubmitted_from_id:UUID|None=None
    segment:int=Field(default=0,ge=0)
    requested_at:datetime
    reason:str=Field(min_length=1,max_length=2000)
    evidence:str=Field(default='',max_length=16000)
    early_work_confirmed:StrictBool
    breakfast_after_eating:StrictBool
    dinner_eaten:StrictBool|None=None
    deduct_invalid_time:StrictBool|None=None
    invalid_minutes:float=Field(default=0,ge=0,le=1440,allow_inf_nan=False)
    invalid_reason:str=Field(default='',max_length=500)
    cross_day_reason:str=Field(default='',max_length=2000)
    next_start:datetime|None=None
    @model_validator(mode='after')
    def require_next_start(self):
        if self.check_in_correction_id and (self.kind!='out' or self.record_id):raise ValueError('关联补上班申请仅用于补下班，不能同时指定打卡记录')
        if self.kind=='out' and self.next_start is None:raise ValueError('补下班打卡须填写下次/第二天上班时间')
        if self.next_start is not None:
            if self.next_start.tzinfo is None:raise ValueError('后续上班时间须包含时区')
            self.next_start=api_time(self.next_start)
            if self.next_start<=self.requested_at:raise ValueError('后续上班时间须晚于补填下班时间')
        return self
    @field_validator('reason')
    @classmethod
    def reason_required(cls,value):
        if not value.strip():raise ValueError('请向行政与财务部说明补卡原因')
        return value.strip()
    @field_validator('requested_at')
    @classmethod
    def local(cls,value):
        if value.tzinfo is None:raise ValueError('补卡时间须携带时区')
        return api_time(value)


def require_evidence_screenshot(db,value):
    from editor_screenshot_service import references,valid_references,ready,api_time,now as screenshot_now,promote_business_references
    from editor_screenshot_models import EditorScreenshot,EditorScreenshotBlob
    ids=references(value)
    if not ids or ids!=valid_references(value):raise HTTPException(422,'补卡必须上传至少一张有效证据截图，不能只填写文字')
    if not ready(db):raise HTTPException(503,'截图存储尚未初始化')
    rows=db.query(EditorScreenshot,EditorScreenshotBlob.content_type).join(EditorScreenshotBlob,EditorScreenshotBlob.sha256==EditorScreenshot.blob_sha256).filter(EditorScreenshot.id.in_(ids)).all()
    if len(rows)!=len(ids) or any(not mime.startswith('image/') or image.expires_at and api_time(image.expires_at)<=screenshot_now() for image,mime in rows):raise HTTPException(422,'证据截图不存在、已过期或不是图片，请重新上传')
    promote_business_references(db,ids)


def ready(db):return inspect(db.connection()).has_table(ClockCorrection.__tablename__)
def adjustments_ready(db):return inspect(db.connection()).has_table(AttendanceStartAdjustment.__tablename__)
def require_ready(db):
    if not ready(db):raise HTTPException(503,'补卡记录表尚未初始化')


def clock_state(row):
    return jsonable_encoder({'id':row.id,'check_in':api_time(row.check_in),'check_out':api_time(row.check_out) if row.check_out else None,'shift':row.shift_snapshot,'confirmations':getattr(row,'confirmations',{})}) if row else {}


def notify(db,person,entity_id,title,content,owner_only=False):
    from organization_service import department_condition
    recipients=[person] if owner_only else db.query(AppUser).filter(AppUser.is_active.is_(True),AppUser.is_deleted.is_(False),department_condition(db,ADMIN_DEPARTMENT_NAMES)).all()
    if not recipients:raise HTTPException(503,'行政与财务部没有在用人员，记录尚未提交')
    events=[];moment=now()
    for target in recipients:
        notice=AppNotification(id=uuid4(),recipient_user_id=target.id,title=title,content=content,notification_type='attendance_clock_correction',related_entity_id=entity_id,is_read=False,created_at=moment.replace(tzinfo=None));db.add(notice)
        events.append((target.id,{'type':'attendance_clock_changed'}))
        events.append((target.id,{'type':'notification','notification':jsonable_encoder({'id':notice.id,'title':title,'content':content,'notification_type':notice.notification_type,'related_entity_id':entity_id,'is_read':False,'created_at':moment})}))
    return events


def publish(events):
    from attendance_notifications import publish_leave_notifications
    publish_leave_notifications(events)


def serialize(db,row):
    person=db.get(AppUser,row.user_id)
    return api_time({**{key:getattr(row,key) for key in ('id','client_id','user_id','day','kind','record_id','segment','requested_at','reason','evidence','status','original','history','declarations','created_at','confirmed_at','confirmed_by')},'check_in_correction_id':(row.declarations or {}).get('check_in_correction_id'),'name':person.full_name or person.username})


def linked_check_in(db,user,uid,day):
    source=db.query(ClockCorrection).filter_by(id=uid,user_id=user.id,day=day,kind='in').first()
    if not source:raise HTTPException(422,'未找到本人所选日期的补上班申请，请刷新后重新选择')
    if source.status not in ('pending','confirmed'):raise HTTPException(409,'关联的补上班申请已撤回或退回／驳回，请重新选择或重新申请')
    return source


def pending_check_in_clock(db,user,source):
    import attendance_clock as clock
    shift=source.original.get('planned_shift')
    if source.record_id or not shift:raise HTTPException(422,'该上班记录正在修正，请先由行政确认后再补下班')
    policy=clock.clock_shift({**shift,**clock.home_office_day(db,user,source.day)})
    return SimpleNamespace(id=source.id,day=source.day,segment=source.segment,check_in=source.requested_at,check_out=None,shift_snapshot=clock.snapshot(policy,source.segment),confirmations={})


@calculation_scope
def submit(db,user,payload,editing=None):
    import attendance_clock as clock
    import attendance_service as service
    require_ready(db);clock.require_ready(db);clock.lock(db,user)
    if payload.requested_at>now():raise HTTPException(422,'补卡时间不能晚于当前时间')
    if payload.kind=='in' and payload.requested_at.date()!=payload.day:raise HTTPException(422,'上班补卡时间须属于所选考勤日期')
    if payload.segment==2 and not payload.record_id and not payload.check_in_correction_id:raise HTTPException(422,'居家加班补卡请指定已有打卡记录')
    values=payload.model_dump(mode='json')
    for key in ('check_in_correction_id','resubmitted_from_id'):
        if values.get(key) is None:values.pop(key,None)
    old=db.query(ClockCorrection).filter_by(client_id=payload.client_id).first()
    if old and editing is None:
        if old.user_id!=user.id or old.history[0].get('request')!=values:raise HTTPException(409,'申请标识已使用，请重新打开表单')
        return {'message':'补卡申请已提交','record':serialize(db,old)}
    require_evidence_screenshot(db,payload.evidence)
    returned=db.query(ClockCorrection).filter_by(id=payload.resubmitted_from_id,user_id=user.id,status='returned').first() if payload.resubmitted_from_id else None
    if payload.resubmitted_from_id and not returned:raise HTTPException(409,'原申请不是本人待修改的退回申请，请刷新后核对')
    source=linked_check_in(db,user,payload.check_in_correction_id,payload.day) if payload.check_in_correction_id else None
    if source:
        if payload.segment!=source.segment:raise HTTPException(422,'打卡组次与关联补上班申请不符')
        row=db.query(Clock).filter_by(id=source.record_id,user_id=user.id).first() if source.record_id else None
        if source.status=='pending':
            if db.query(Clock.id).filter_by(user_id=user.id,day=source.day,segment=source.segment).first():raise HTTPException(409,'该组已产生上班记录，请刷新后选择实际记录')
            row=pending_check_in_clock(db,user,source)
        elif not row:raise HTTPException(409,'已确认的补上班申请缺少有效打卡记录，请重新核对')
    else:row=db.query(Clock).filter_by(id=payload.record_id,user_id=user.id).first() if payload.record_id else db.query(Clock).filter_by(user_id=user.id,day=payload.day,segment=payload.segment).first()
    if payload.record_id and not row:
        from attendance_models import AttendanceDay
        old_clock=db.query(AttendanceDay).filter_by(id=payload.record_id,user_id=user.id).first()
        if old_clock:row=next((item for item in clock.import_legacy(db,user,old_clock.day) if item.segment==0),None)
        if not row:raise HTTPException(404,'未找到本人的打卡记录')
    if row and row.day!=payload.day:raise HTTPException(422,'记录与所选考勤日期不符')
    if payload.kind=='out' and not row:raise HTTPException(422,'请先补上班打卡，或选择已有的上班记录')
    if row and (payload.kind=='out' and payload.requested_at<service.stamp(row.check_in) or payload.kind=='in' and row.check_out and payload.requested_at>service.stamp(row.check_out)):raise HTTPException(422,'上班时间不能晚于下班时间')
    shift=row.shift_snapshot if row else service.shift_for(db,user,payload.day)
    if not shift:raise HTTPException(422,'该日期没有有效班次，无法补卡')
    if not row:
        policy=clock.clock_shift({**shift,**clock.home_office_day(db,user,payload.day)})
        previous=db.query(Clock).filter(Clock.user_id==user.id,Clock.day==payload.day,Clock.segment!=2).all()
        if clock.allows_multiple(policy):
            if payload.segment!=clock.next_multi_segment(previous):raise HTTPException(422,'请按实际组次补卡，不得跳过前一组')
        elif payload.segment>=len(clock.segments(policy)):raise HTTPException(422,'该班次没有所选打卡组')
        if payload.segment>0 and not any(item.segment==0 and item.check_out for item in previous):raise HTTPException(422,'请先完成第一组上下班打卡')
    pending_query=db.query(ClockCorrection.id).filter_by(user_id=user.id,day=payload.day,kind=payload.kind,segment=row.segment if row else payload.segment,status='pending')
    if editing is not None:pending_query=pending_query.filter(ClockCorrection.id!=editing.id)
    pending=pending_query.first()
    if pending:raise HTTPException(409,'本组已有待行政确认的补卡申请')
    declarations=payload.model_dump(mode='json',exclude={'client_id','day','kind','record_id','segment','requested_at','reason','evidence','check_in_correction_id','resubmitted_from_id'})
    if source:declarations['check_in_correction_id']=str(source.id)
    if payload.kind=='out':declarations['cross_day_reason']=payload.reason
    if payload.kind=='out':clock.validate_checkout(db,user,row,clock.CheckOutWrite(record_id=row.id,**declarations),payload.requested_at)
    record=ClockCorrection(id=uuid4(),client_id=payload.client_id,user_id=user.id,day=payload.day,kind=payload.kind,record_id=None if source and source.status=='pending' else row.id if row else None,segment=row.segment if row else payload.segment,requested_at=payload.requested_at,reason=payload.reason,evidence=payload.evidence,declarations=declarations,original=clock_state(row) if row else {'planned_shift':jsonable_encoder(shift)},status='pending',history=[{'action':'submitted','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'request':values}],created_at=now())
    if editing is not None:
        before=editing.history[-1].get('request',editing.history[0]['request'])
        for key in ('day','kind','record_id','segment','requested_at','reason','evidence','declarations','original'):
            setattr(editing,key,getattr(record,key))
        editing.history=[*editing.history,{'action':'updated','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'before_request':before,'request':values}]
        record=editing
    else:db.add(record)
    if returned:
        returned.status='resubmitted'
        returned.history=[*returned.history,{'action':'resubmitted','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'new_request_id':str(record.id)}]
    try:
        events=notify(db,user,record.id,f'{"补卡申请已修改" if editing is not None else "待确认补卡"} · {user.full_name or user.username}',f'{payload.day} 补{"上班" if payload.kind=="in" else "下班"}打卡，申请时间：{payload.requested_at.isoformat()}。原因：{payload.reason}。请到人事管理－考勤管理－补卡与跨日记录确认。')
        db.commit()
    except Exception:db.rollback();raise
    publish(events)
    return {'message':'补卡申请已通知行政与财务部，确认后生效','record':serialize(db,record)}


class CorrectionUpdate(CorrectionWrite):
    expected_history_length:int=Field(ge=1)


def update(db,user,uid,payload):
    require_ready(db)
    row=db.query(ClockCorrection).filter_by(id=uid,user_id=user.id).with_for_update().populate_existing().first()
    if not row:raise HTTPException(404,'申请不存在')
    if row.status!='pending':raise HTTPException(409,'只有待确认申请可修改')
    if len(row.history)!=payload.expected_history_length:raise HTTPException(409,'申请已变化，请刷新记录后重新修改')
    if row.client_id!=payload.client_id:raise HTTPException(409,'申请标识不符，请刷新记录')
    values=CorrectionWrite(**payload.model_dump(exclude={'expected_history_length'}))
    return submit(db,user,values,editing=row)


def shift_policy(value):
    value=value or {}
    return {key:value.get(key,False if key in ('flexible','home_office_day','home_rotation','multiple_clock_sessions','clock_pairs_unrestricted') else None) for key in ('code','periods','effective_periods','flexible','home_office_day','home_rotation','multiple_clock_sessions','clock_pairs_unrestricted','night_duty')}


class ConfirmationWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_current_shift:dict|None=None


def require_unchanged_clock(row,original,expected_shift):
    current=clock_state(row) if row else {}
    if not row or any(current.get(key)!=original.get(key) for key in ('id','check_in','check_out','confirmations')):raise HTTPException(409,'原打卡时间或确认信息已变化，请退回核对后重新申请，未覆盖现有记录')
    if shift_policy(current.get('shift'))!=shift_policy(original.get('shift')):
        if current['shift']!=expected_shift:raise HTTPException(409,{'code':'shift_changed','message':'打卡时间未变，但班次核算规则已变化，请核对当前班次或退回修改','current_shift':current['shift'],'original_shift':original.get('shift')})


class DecisionWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['returned','rejected']
    reason:str=Field(min_length=1,max_length=2000)
    @field_validator('reason')
    @classmethod
    def nonempty(cls,value):
        if not value.strip():raise ValueError('请填写退回／驳回原因')
        return value.strip()


def decide(db,user,uid,payload):
    require_hr(db,user);require_ready(db)
    row=db.query(ClockCorrection).filter_by(id=uid).with_for_update().populate_existing().first()
    if not row:raise HTTPException(404,'补卡申请不存在')
    if row.status!='pending':raise HTTPException(409,'只能处理待确认申请，请刷新记录')
    row.status=payload.action
    row.history=[*row.history,{'action':payload.action,'actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'before':{'status':'pending'},'after':{'status':payload.action},'reason':payload.reason}]
    person=db.get(AppUser,row.user_id)
    try:
        events=notify(db,person,row.id,'补卡已退回修改' if payload.action=='returned' else '补卡已驳回',f'{row.day} 补卡处理结果：{payload.reason}。请到我的补卡与跨日记录查看。',True)
        db.commit()
    except Exception:db.rollback();raise
    publish(events)
    return {'message':'已退回修改' if payload.action=='returned' else '已驳回','record':serialize(db,row)}


@calculation_scope
def confirm(db,user,uid,expected_current_shift=None):
    import attendance_clock as clock
    import attendance_service as service
    require_hr(db,user);require_ready(db)
    request=db.query(ClockCorrection).filter_by(id=uid).with_for_update().populate_existing().first()
    if not request:raise HTTPException(404,'补卡申请不存在')
    if request.status=='cancelled':raise HTTPException(409,'该申请已撤回')
    if request.status=='confirmed':return {'message':'已有行政人员确认，请勿重复确认','record':serialize(db,request)}
    if request.status!='pending':raise HTTPException(409,'该申请已处理，不能再确认')
    person=db.get(AppUser,request.user_id);clock.lock(db,person)
    source_id=(request.declarations or {}).get('check_in_correction_id')
    source=linked_check_in(db,person,UUID(source_id),request.day) if source_id else None
    if source:
        if source.status!='confirmed':raise HTTPException(409,'请先确认关联的补上班申请，再确认本次补下班申请')
        if not source.record_id or source.segment!=request.segment:raise HTTPException(409,'关联上班记录已变化，请重新核对并申请')
        row=db.query(Clock).filter_by(id=source.record_id,user_id=person.id).with_for_update().populate_existing().first()
        expected=request.original if request.record_id else next((event['after'] for event in reversed(source.history) if event.get('action')=='confirmed'),None)
        require_unchanged_clock(row,expected or {},expected_current_shift)
    else:row=None
    if not source:row=db.query(Clock).filter_by(id=request.record_id).with_for_update().populate_existing().first() if request.record_id else None
    if request.record_id and not source:require_unchanged_clock(row,request.original,expected_current_shift)
    if not row:
        if db.query(Clock.id).filter_by(user_id=person.id,day=request.day,segment=request.segment).first():raise HTTPException(409,'该组已产生打卡，请重新核对并申请')
        shift=service.shift_for(db,person,request.day)
        if not shift:raise HTTPException(409,'原日期已无有效班次，请退回申请并由行政核对排班')
        if shift_policy(shift)!=shift_policy(request.original.get('planned_shift')):
            if jsonable_encoder(shift)!=expected_current_shift:raise HTTPException(409,{'code':'shift_changed','message':'原日期班次已变化，请核对当前班次并明确确认按新班次计算，或退回修改','current_shift':jsonable_encoder(shift),'original_shift':request.original.get('planned_shift')})
            request.history=[*request.history,{'action':'shift_reviewed','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'before':request.original.get('planned_shift'),'after':jsonable_encoder(shift)}]
        completed=db.query(Clock).filter(Clock.user_id==person.id,Clock.day==request.day,Clock.check_out.isnot(None)).all()
        policy=clock.clock_shift({**shift,**clock.home_office_day(db,person,request.day),**start_override(db,person,request.day,request.segment),'dinner_already_deducted':any(clock.serialize(item).get('dinner_deduction_minutes',0)>0 for item in completed)})
        row=Clock(id=uuid4(),user_id=person.id,day=request.day,segment=request.segment,check_in=request.requested_at,shift_snapshot=clock.snapshot(policy,request.segment),confirmations={});db.add(row);db.flush()
    # 不允许补卡与本人的其他工作组重叠，避免重复累计加班。
    left=service.stamp(request.requested_at) if request.kind=='in' else service.stamp(row.check_in)
    right=service.stamp(row.check_out) if request.kind=='in' and row.check_out else service.stamp(request.requested_at) if request.kind=='out' else None
    if request.kind=='in' and right is None:
        linked=db.query(ClockCorrection).filter_by(user_id=person.id,day=request.day,kind='out',status='pending',segment=request.segment).all()
        ends=[service.stamp(item.requested_at) for item in linked if (item.declarations or {}).get('check_in_correction_id')==str(request.id)]
        if ends:right=min(ends)
    for other in db.query(Clock).filter(Clock.user_id==person.id,Clock.id!=row.id,Clock.check_in<=(right or left),or_(Clock.check_out.is_(None),Clock.check_out>left)).all():
        a=service.stamp(other.check_in);b=service.stamp(other.check_out) if other.check_out else None
        overlap=(left<b and right>a if b is not None else left<=a<right) if right is not None else (a<=left<b if b is not None else a==left)
        if overlap:raise HTTPException(409,f'补卡时段与其他打卡组重叠：{other.day} 第{other.segment+1}组。请核对后退回修改；漏打上下班时请先提交关联的补下班申请。')
    extra_events=[]
    if request.kind=='in':row.check_in=request.requested_at;row.confirmations={**row.confirmations,**{key:value for key,value in request.declarations.items() if key in ('early_work_confirmed','breakfast_after_eating')},'correction_id':str(request.id),'breakfast_notice_accepted':True}
    else:
        extra_events=clock.apply_checkout(db,person,row,clock.CheckOutWrite(record_id=row.id,**request.declarations),api_time(request.requested_at))
        row.confirmations={**row.confirmations,'confirmed_at':now().isoformat(),'correction_id':str(request.id)}
    request.record_id=row.id;request.status='confirmed';request.confirmed_at=now();request.confirmed_by=user.id
    request.history=[*request.history,{'action':'confirmed','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat(),'before':request.original,'after':clock_state(row)}]
    try:
        events=notify(db,person,request.id,'补卡已确认',f'{request.day} 补卡已由 {user.full_name or user.username} 确认，可在本人工作台查看全程记录。',True);db.commit()
    except Exception:db.rollback();raise
    publish([*extra_events,*events])
    return {'message':'已确认补卡，考勤已更新','record':serialize(db,request)}


def listing(db,user,company=False):
    if company:require_hr(db,user)
    require_ready(db)
    query=db.query(ClockCorrection)
    if not company:query=query.filter_by(user_id=user.id)
    rows=query.order_by(ClockCorrection.created_at.desc()).limit(500).all()
    clocks=db.query(Clock).filter_by(user_id=user.id).order_by(Clock.day.desc(),Clock.segment).limit(100).all() if not company else []
    from attendance_models import AttendanceDay
    legacy=db.query(AttendanceDay).filter_by(user_id=user.id).order_by(AttendanceDay.day.desc()).limit(100).all() if not company else []
    occupied={row.day for row in clocks}
    record_values=[clock_state(row)|{'day':row.day,'segment':row.segment} for row in clocks]+[clock_state(row)|{'day':row.day,'segment':0} for row in legacy if row.day not in occupied]
    if not company:
        occupied_groups={(row.day,row.segment) for row in clocks}|{(row.day,0) for row in legacy}
        record_values.extend({'id':f'correction:{row.id}','correction_id':row.id,'pending_correction':True,'day':row.day,'segment':row.segment,'check_in':row.requested_at,'check_out':None,'shift':pending_check_in_clock(db,user,row).shift_snapshot} for row in rows if row.kind=='in' and row.status=='pending' and not row.record_id and row.original.get('planned_shift') and (row.day,row.segment) not in occupied_groups)
    adjustments=db.query(AttendanceStartAdjustment,AppUser.full_name,AppUser.username,Clock.check_in,Clock.check_out).join(AppUser,AppUser.id==AttendanceStartAdjustment.user_id).join(Clock,Clock.id==AttendanceStartAdjustment.source_clock_id).order_by(AttendanceStartAdjustment.created_at.desc()) if adjustments_ready(db) else None
    if adjustments is not None and not company:adjustments=adjustments.filter(AttendanceStartAdjustment.user_id==user.id)
    return api_time({'items':[serialize(db,row) for row in rows],'clock_records':record_values,'adjustments':[{'id':row.id,'user_id':row.user_id,'name':name or username,'check_in':check_in,'check_out':check_out,'day':row.day,'next_start':row.next_start,'reason':row.reason,'history':row.history,'created_at':row.created_at} for row,name,username,check_in,check_out in adjustments.limit(500).all()] if adjustments is not None else []})


@calculation_scope
def next_scheduled_start(db,user,row,moment):
    import attendance_service as service
    import attendance_clock as clock
    shift=clock.clock_shift(project(row,db).shift_snapshot)
    if shift.get('flexible'):return None,0
    if (shift.get('code')=='customer_remote' or shift.get('night_duty')=='continuation') and getattr(row,'segment',0)==0 and not shift.get('clock_pairs_unrestricted'):
        periods=service.intervals(row.day,{'periods':clock.segments(shift)[1]})
        if periods:return periods[0][0],1
    for offset in range(1,min((moment.date()-row.day).days+1,32)+1):
        day=row.day+timedelta(days=offset)
        try:following=service.shift_for(db,user,day)
        except HTTPException:continue
        periods=service.intervals(day,following)
        if periods:return periods[0][0],0
    return None,0


def apply_late_checkout(db,user,row,payload,moment):
    import attendance_service as service
    threshold,segment=next_scheduled_start(db,user,row,moment)
    if (not threshold or moment<threshold) and payload.next_start is None:return
    if not payload.cross_day_reason.strip() or payload.next_start is None:raise HTTPException(422,'已超过下次预定上班时间，请说明签退原因并填写第二天/第二次上班时间')
    if payload.next_start.date()>row.day:segment=0
    if payload.next_start<=moment:raise HTTPException(422,'后续上班时间须晚于本次下班打卡时间，避免时间重叠')
    if not adjustments_ready(db):raise HTTPException(503,'后续上班时间调整表尚未初始化')
    adjustment=db.query(AttendanceStartAdjustment).filter_by(source_clock_id=row.id).first()
    if adjustment is None:adjustment=AttendanceStartAdjustment(id=uuid4(),source_clock_id=row.id,user_id=user.id,history=[],created_at=now());db.add(adjustment)
    # 重新确认同一来源时，先撤销仅由该来源带入的旧基准，避免两个日期重复免迟到。
    old_rows=db.query(Clock).filter(Clock.user_id==user.id,Clock.shift_snapshot['start_adjustment_id'].as_string()==str(adjustment.id)).all()
    for previous in old_rows:
        baseline={}
        for entry in adjustment.history or []:
            found=next((change.get('before',{}).get('shift',{}) for change in entry.get('updated_records',[]) if change.get('record_id')==str(previous.id)),None)
            if found is not None:baseline=found;break
        snapshot=dict(previous.shift_snapshot)
        for key in ('late_start_at','start_adjustment_id'):
            if key in baseline:snapshot[key]=baseline[key]
            else:snapshot.pop(key,None)
        previous.shift_snapshot=snapshot
    audit={'at':now().isoformat(),'source_check_in':api_time(row.check_in).isoformat(),'source_check_out':moment.isoformat(),'next_start':payload.next_start.isoformat(),'reason':payload.cross_day_reason.strip(),'updated_records':[]}
    if adjustment.next_start:audit['previous_next_start']=api_time(adjustment.next_start).isoformat()
    adjustment.day=payload.next_start.date();adjustment.segment=segment;adjustment.next_start=payload.next_start;adjustment.reason=payload.cross_day_reason.strip()
    for following in db.query(Clock).filter_by(user_id=user.id,day=adjustment.day,segment=segment).all():
        audit['updated_records'].append({'record_id':str(following.id),'before':clock_state(following)})
        following.shift_snapshot={**following.shift_snapshot,'late_start_at':payload.next_start.isoformat(),'start_adjustment_id':str(adjustment.id)}
        audit['updated_records'][-1]['after']=clock_state(following)
    adjustment.history=[*(adjustment.history or []),audit]
    events=notify(db,user,adjustment.id,f'跨日/跨组签退记录 · {user.full_name or user.username}',f'原考勤日 {row.day}，本次签退 {moment.isoformat()}；后续上班基准 {payload.next_start.isoformat()}（仍保留15分钟宽限）。原因：{payload.cross_day_reason}。行政与财务部可在考勤管理查看全程记录。')
    return events


def start_override(db,user,day,segment):
    if not adjustments_ready(db):return {}
    row=db.query(AttendanceStartAdjustment).filter_by(user_id=user.id,day=day,segment=segment).order_by(AttendanceStartAdjustment.next_start.desc()).first()
    return {'late_start_at':api_time(row.next_start).isoformat(),'start_adjustment_id':str(row.id)} if row else {}


def cancel(db,user,uid):
    require_ready(db)
    row=db.query(ClockCorrection).filter_by(id=uid,user_id=user.id).with_for_update().first()
    if not row:raise HTTPException(404,'申请不存在')
    if row.status!='pending':raise HTTPException(409,'只有待确认申请可撤回')
    row.status='cancelled';row.history=[*row.history,{'action':'cancelled','actor_id':str(user.id),'actor_name':user.full_name or user.username,'at':now().isoformat()}];db.commit()
    return {'message':'已撤回，可重新申请'}


router=APIRouter(prefix='/attendance/clock-corrections',tags=['attendance'])
@router.get('')
def get_records(company:bool=False,db=Depends(get_db),user=Depends(get_current_user)):return listing(db,user,company)
@router.post('')
def request_correction(payload:CorrectionWrite,request:Request,db=Depends(get_db),user=Depends(get_current_user)):
    from attendance_service import desktop_request
    if not desktop_request(request):raise HTTPException(403,'补卡请使用电脑端')
    return submit(db,user,payload)
@router.post('/{uid}/confirm')
def confirm_correction(uid:UUID,request:Request,payload:ConfirmationWrite|None=None,db=Depends(get_db),user=Depends(get_current_user)):
    from attendance_service import desktop_request
    if not desktop_request(request):raise HTTPException(403,'确认补卡请使用电脑端')
    return confirm(db,user,uid,payload.expected_current_shift if payload else None)

@router.post('/{uid}/decision')
def decide_correction(uid:UUID,payload:DecisionWrite,request:Request,db=Depends(get_db),user=Depends(get_current_user)):
    from attendance_service import desktop_request
    if not desktop_request(request):raise HTTPException(403,'处理补卡请使用电脑端')
    return decide(db,user,uid,payload)

@router.put('/{uid}')
def update_correction(uid:UUID,payload:CorrectionUpdate,request:Request,db=Depends(get_db),user=Depends(get_current_user)):
    from attendance_service import desktop_request
    if not desktop_request(request):raise HTTPException(403,'修改补卡请使用电脑端')
    return update(db,user,uid,payload)

@router.post('/{uid}/cancel')
def cancel_correction(uid:UUID,request:Request,db=Depends(get_db),user=Depends(get_current_user)):
    from attendance_service import desktop_request
    if not desktop_request(request):raise HTTPException(403,'撤回补卡请使用电脑端')
    return cancel(db,user,uid)
