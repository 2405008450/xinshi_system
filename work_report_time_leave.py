"""工作报告中的工作时间请假；正式提交时与现有考勤请假同事务同步。"""
from datetime import datetime,time
from uuid import UUID,uuid5,NAMESPACE_URL
from pydantic import BaseModel,Field,model_validator
from sqlalchemy import Uuid,DateTime,String,Float,ForeignKey,Index,inspect,select
from sqlalchemy.orm import mapped_column
from models import Base,EmployeeLeave,AppUser
from chat_time import now,api_time,BUSINESS_TIMEZONE


class TimeLeaveEntry(BaseModel):
    key:UUID
    start:str=Field(pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    end:str=Field(pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    reason:str=Field(min_length=1,max_length=500)

    @model_validator(mode='after')
    def valid(self):
        self.reason=self.reason.strip()
        if not self.reason:raise ValueError('请填写工作时间请假理由')
        if self.end<=self.start:raise ValueError('请假结束时间须晚于开始时间，时段归属所选报告日期')
        return self


class TimeLeaveWrite(BaseModel):
    enabled:bool=Field(strict=True)
    entries:list[TimeLeaveEntry]=Field(default_factory=list,max_length=20)

    @model_validator(mode='before')
    @classmethod
    def disabled(cls,value):
        return {**value,'entries':[]} if isinstance(value,dict) and value.get('enabled') is False else value

    @model_validator(mode='after')
    def valid(self):
        if self.enabled and not self.entries:raise ValueError('请登记工作时间请假时段及理由')
        ordered=sorted(self.entries,key=lambda row:row.start)
        if len({row.key for row in ordered})!=len(ordered):raise ValueError('请假时段标识重复')
        if any(a.end>b.start for a,b in zip(ordered,ordered[1:])):raise ValueError('工作时间请假时段不能重叠')
        return self


class DailyReportTimeLeave(Base):
    __tablename__='daily_report_time_leave'
    __table_args__=(Index('ix_report_time_leave_report','report_id'),)
    id=mapped_column(Uuid,primary_key=True)
    report_id=mapped_column(Uuid,ForeignKey('daily_report.id',ondelete='CASCADE'),nullable=False)
    entry_key=mapped_column(Uuid,nullable=False)
    leave_id=mapped_column(Uuid,ForeignKey('employee_leave.id'),unique=True,nullable=False)
    start_at=mapped_column(DateTime(timezone=True),nullable=False)
    end_at=mapped_column(DateTime(timezone=True),nullable=False)
    reason=mapped_column(String(500),nullable=False)
    minutes=mapped_column(Float,nullable=False)


def ready(db):return bool(db and inspect(db.connection()).has_table(DailyReportTimeLeave.__tablename__))

def content(value):
    if not value or not value.get('enabled'):return {'enabled':False,'entries':[]}
    return {'enabled':True,'entries':sorted([{key:str(row.get(key) or '') for key in ('key','start','end','reason')} for row in value.get('entries',[])],key=lambda row:(row['start'],row['key']))}


def read_time_leave(db,report_id):
    if not ready(db):return {'enabled':False,'entries':[]}
    rows=db.query(DailyReportTimeLeave).filter_by(report_id=report_id).order_by(DailyReportTimeLeave.start_at).all()
    return {'enabled':bool(rows),'entries':[{'key':str(row.entry_key),'start':api_time(row.start_at).strftime('%H:%M'),'end':api_time(row.end_at).strftime('%H:%M'),'reason':row.reason,'minutes':row.minutes} for row in rows]}


def sync_time_leave(db,report,user,value):
    if value is None:return
    if not ready(db):
        if value.enabled:raise ValueError('工作时间请假存储尚未初始化，草稿已保留，请联系管理员')
        return
    from attendance_models import AttendanceLeave,AttendanceCompTimeRequest
    from attendance_service import LeaveWindow,preview_leave,require_ready
    from attendance_annual_leave import LeaveSettlement,LeaveSettlementAudit
    require_ready(db)
    # 报告保存已先锁本人账号；不能再反向取得 create_leave 使用的全局锁。
    db.execute(select(AppUser.id).where(AppUser.id==user.id).with_for_update()).first()
    existing={row.entry_key:row for row in db.query(DailyReportTimeLeave).filter_by(report_id=report.id).all()}
    proposed={row.key:row for row in value.entries}
    owned={row.leave_id for row in existing.values()}
    # 行政已调整或处理过的来源不得通过报告修订绕开其处理结果。
    for key,row in existing.items():
        item=proposed.get(key)
        unchanged=item and (item.start,item.end,item.reason)==(api_time(row.start_at).strftime('%H:%M'),api_time(row.end_at).strftime('%H:%M'),row.reason)
        if unchanged:continue
        source=f'application:{row.leave_id}'
        for model in (LeaveSettlement,LeaveSettlementAudit):
            if inspect(db.connection()).has_table(model.__tablename__) and db.query(model).filter_by(source_key=source).first():raise ValueError('该请假已由行政处理，请联系行政核对，不能通过报告修改或删除')
        leave=db.get(EmployeeLeave,row.leave_id)
        if leave and leave.updated_by and leave.updated_by!=user.id:raise ValueError('该请假已由其他人员调整，请联系行政核对')
    planned=[]
    for item in value.entries:
        start=datetime.combine(report.report_date,time.fromisoformat(item.start),tzinfo=BUSINESS_TIMEZONE)
        end=datetime.combine(report.report_date,time.fromisoformat(item.end),tzinfo=BUSINESS_TIMEZONE)
        overlap=db.query(EmployeeLeave.id).filter(EmployeeLeave.employee_id==user.id,EmployeeLeave.start_date<end.replace(tzinfo=None),EmployeeLeave.end_date>start.replace(tzinfo=None),EmployeeLeave.id.notin_(owned)).first()
        if overlap:raise ValueError('该时段与已有请假重叠，请勿重复登记；已登记的请假会正常计入月度统计')
        if inspect(db.connection()).has_table(AttendanceCompTimeRequest.__tablename__) and db.query(AttendanceCompTimeRequest.id).filter(AttendanceCompTimeRequest.user_id==user.id,AttendanceCompTimeRequest.status.in_(['pending','approved']),AttendanceCompTimeRequest.start_at<end,AttendanceCompTimeRequest.end_at>start).first():raise ValueError('该时段与已有调休重叠，请调整工作时间请假时段')
        preview=preview_leave(db,user,LeaveWindow(start_at=start,end_at=end))
        if preview['minutes']<=0:raise ValueError(f'{item.start}—{item.end}不包含有效工作时段，请核对当天班次')
        planned.append((item,start,end,preview))
    for key,row in existing.items():
        if key not in proposed:
            leave_id=row.leave_id;db.delete(row);db.flush()
            clock=db.get(AttendanceLeave,leave_id)
            if clock:db.delete(clock)
            leave=db.get(EmployeeLeave,leave_id)
            if leave:db.delete(leave)
    moment=now()
    for item,start,end,preview in planned:
        row=existing.get(item.key)
        if row and (api_time(row.start_at),api_time(row.end_at),row.reason)==(start,end,item.reason):continue
        leave_id=row.leave_id if row else uuid5(NAMESPACE_URL,f'report-work-time-leave:{report.id}:{item.key}')
        leave=db.get(EmployeeLeave,leave_id)
        if leave is None:
            leave=EmployeeLeave(id=leave_id,employee_id=user.id,employee_name=user.full_name or user.username,created_by=user.id,created_at=moment.replace(tzinfo=None));db.add(leave)
        leave.start_date=start.replace(tzinfo=None);leave.end_date=end.replace(tzinfo=None);leave.reason=item.reason;leave.leave_type='工作时间请假';leave.updated_by=user.id;leave.updated_at=moment.replace(tzinfo=None)
        db.flush()
        clock=db.get(AttendanceLeave,leave_id)
        if clock is None:
            clock=AttendanceLeave(id=leave_id,client_id=leave_id,user_id=user.id,created_at=moment);db.add(clock)
        clock.start_at=start;clock.end_at=end;clock.reason=item.reason;clock.days=preview['days']
        if row is None:row=DailyReportTimeLeave(id=leave_id,report_id=report.id,entry_key=item.key,leave_id=leave_id);db.add(row)
        row.start_at=start;row.end_at=end;row.reason=item.reason;row.minutes=preview['minutes']
    db.flush()
