"""服务端考勤时钟、班次快照、午休扣除与请假交集统计。"""
import logging,re,math
from datetime import date,datetime,time,timedelta
from uuid import UUID,uuid4
from fastapi import HTTPException
from pydantic import BaseModel,Field,model_validator
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from models import AppUser,EmployeeLeave
from attendance_models import AttendanceDay,AttendanceLeave
from chat_time import now,api_time,BUSINESS_TIMEZONE
from hr_access import require_hr
import monthly_shift as monthly
import weekly_shift as weekly
import fixed_shift
from work_report_calendar import is_workday,period_bounds
from attendance_recalculation import calculation_scope,project,project_rows,leave_days,prime_leaves

logger=logging.getLogger(__name__)
LATE_GRACE_SECONDS=15*60

def stamp(value):return api_time(value)
def midnight(day):return datetime.combine(day,time.min,tzinfo=BUSINESS_TIMEZONE)
def ready(db):
    inspector=inspect(db.connection())
    return all(inspector.has_table(name) for name in ('attendance_day','attendance_leave'))
def require_ready(db):
    if not ready(db):raise HTTPException(503,'考勤数据表尚未初始化，暂不能记录或查询')

def desktop_request(request):
    ua=request.headers.get('user-agent','')
    platform=request.headers.get('sec-ch-ua-platform','').strip('"').lower()
    return bool(ua and not re.search(r'Android|iPhone|iPad|iPod|Mobile',ua,re.I) and request.headers.get('sec-ch-ua-mobile')!='?1'
                and request.headers.get('x-client-type')!='mobile' and (platform in ('windows','macos','linux','chrome os') or re.search(r'Windows NT|Macintosh|X11|CrOS',ua)))

def shift_for(db,user,day):
    return shifts_for(db,[user],day).get(str(user.id))


def shifts_for(db,users,day,*,schedule=None,include_temporary=True):
    """与单人考勤共用班次优先级，批量查询不随候选人数增加。"""
    # 自然工作日及显式安排周末值班的日期适用班次；不将报告 07:00 换日规则套到考勤。
    import weekend_duty
    lookup=schedule.get if schedule else db.get
    available=schedule.ready if schedule else lambda checker:checker(db)
    duty_entries={}
    if available(weekend_duty.management.ready):
        plan=lookup(weekend_duty.management.WeekendDutyPublication,day.replace(day=1))
        duty_entries={row['user_id']:row for row in (plan.assignments if plan else []) if row['date']==day.isoformat() and day.weekday()>=5}
    duty_ids=set(duty_entries)
    workday=is_workday(day)
    import weekend_night_duty as night
    night_plan=lookup(night.NightDutyPlan,day.replace(day=1)) if available(night.ready) else None
    night_entries={entry['user_id']:entry for entry in (night_plan.published if night_plan else []) if entry['date']==day.isoformat()}

    start=weekly.shift_week_start(day)
    from weekly_shift_publication import WeeklyShiftPublication,ready as publication_ready
    row=lookup(WeeklyShiftPublication,start) if available(publication_ready) else None
    values=row.assignments if row else []
    weekly_entries={value['user_id']:value for value in values}
    month_start=day.replace(day=1)
    row=lookup(monthly.MonthlyShiftPlan,month_start) if available(monthly.ready) else None
    values=fixed_shift.effective(db,row.assignments if row else [],month_start,context=schedule)
    monthly_entries={value['user_id']:value for value in values}
    fixed_entries={entry['user_id']:entry for entry in fixed_shift.effective(db,[],start,weekly=True,for_schedule=False,context=schedule)}
    shifts={row['code']:row for row in monthly.SHIFTS+fixed_shift.FIXED_ONLY_SHIFTS}
    from employee_identity import trainee_ids
    trainees=schedule.trainees([person.id for person in users], day) if schedule is not None else trainee_ids(db,[person.id for person in users],day)
    result={}
    for user in users:
        uid=str(user.id)
        setting=fixed_entries.get(uid)
        if not workday and uid not in duty_ids and uid not in night_entries and not (setting and setting['shift']=='flexible'):continue
        entry=setting if setting and setting['shift']!='home_rotation' else weekly_entries.get(uid) or monthly_entries.get(uid)
        if setting and setting['shift']=='home_rotation' and entry:entry={**entry,'home_office_day':True,'home_rotation':True}
        shift=shifts.get(entry['shift']) if entry else None
        if shift:result[uid]={**shift,'department':entry['department'],'weekend_duty':uid in duty_ids,'fixed':bool(entry.get('fixed')),'home_office_day':bool(entry.get('home_office_day')),'home_rotation':bool(entry.get('home_rotation')),**({'dinner_exempt':True} if user.id in trainees else {})}
        if uid in duty_entries:
            # 已同步的周末值班独立于常规排班；不继承早晚班的分段或弹性规则。
            duty=duty_entries[uid]
            result[uid]={'code':'weekend_duty','label':'周末值班','periods':['09:30–12:00','13:30–18:00'],
                         'department':duty['department'],'weekend_duty':True,'fixed':bool(duty.get('fixed')),
                         'home_office_day':bool(entry and entry.get('home_office_day')),
                         'home_rotation':bool(entry and entry.get('home_rotation')),'dinner_exempt':False}
        if uid in result and user.id in trainees:
            result[uid]['dinner_exempt'] = True
            if day.weekday() >= 5 and uid in duty_ids:
                result[uid].update(code='trainee_weekend', label='管培生周末值班',
                                   periods=['09:20–12:00', '13:30–19:00'])
    from attendance_temporary_shift import effective_shifts as temporary_shifts
    if include_temporary:
        rows = schedule.temporary_shifts.get(day, {}).values() if schedule is not None else None
        result = temporary_shifts(db, day, result, [person.id for person in users], rows=rows)
    for person in users:
        uid = str(person.id)
        if uid in night_entries:result[uid]=night.decorate(result.get(uid),night_entries[uid])
    from attendance_delay_start import apply_delay, effective_shifts
    if schedule is not None:
        return {uid: apply_delay(day, shift, schedule.delay_requests.get((uid, day))) for uid, shift in result.items()}
    return effective_shifts(db,day,result)

def intervals(day,shift):
    if shift and shift.get('effective_periods') is not None:return [(stamp(datetime.fromisoformat(a)),stamp(datetime.fromisoformat(b))) for a,b in shift['effective_periods']]
    result=[]
    for value in (shift or {}).get('periods',[]):
        start,end=re.split('[–—-]',value)
        left=datetime.combine(day,time.fromisoformat(start),tzinfo=BUSINESS_TIMEZONE)
        right=datetime.combine(day,time.fromisoformat(end),tzinfo=BUSINESS_TIMEZONE)
        if right<=left:right+=timedelta(days=1)
        result.append((left,right))
    return result

def overlap(left,right,start,end):return max(0,(min(right,end)-max(left,start)).total_seconds())
def merged(windows):
    values=[]
    for left,right in sorted(windows):
        if values and left<=values[-1][1]:values[-1]=(values[-1][0],max(right,values[-1][1]))
        else:values.append((left,right))
    return values

def metrics(row,leaves=()):
    row=project(row)
    day=row.day;periods=intervals(day,row.shift_snapshot)
    if not periods:return {'late_count':0,'late_minutes':0,'overtime_minutes':0,'lunch_deducted_minutes':0}
    check_in=stamp(row.check_in);check_out=stamp(row.check_out) if row.check_out else None
    windows=merged([(stamp(leave.start_date),stamp(leave.end_date)) for leave in leaves])
    expected=[]
    for left,right in periods:
        pieces=[(left,right)]
        for start,end in windows:
            pieces=[item for a,b in pieces for item in ((a,min(b,start)),(max(a,end),b)) if item[1]>item[0]]
        expected.extend(pieces)
    expected_start=expected[0][0] if expected else None
    # 迟到只统计班次内、扣除请假和休息后的应出勤时间，并减去 15 分钟宽限。
    override=row.shift_snapshot.get('late_start_at')
    threshold=stamp(datetime.fromisoformat(override)) if override else None
    if threshold:expected=[(max(a,threshold),b) for a,b in expected if b>threshold];expected_start=expected[0][0] if expected else None
    missed=sum(overlap(a,b,a,min(b,check_in)) for a,b in expected)
    late=max(0,missed-LATE_GRACE_SECONDS) if expected_start and check_in>expected_start and not row.shift_snapshot.get('continuation') else 0
    result={'late_count':int(late>0),'late_minutes':round(late/60,2),'overtime_minutes':0,'lunch_deducted_minutes':0}
    if not check_out:return result
    breaks=[(midnight(day)+timedelta(hours=12),midnight(day)+timedelta(hours=13,minutes=30))]
    # 居家班等分段班次的其他休息区间也不计出勤，避免将空档算作加班。
    breaks+= [(periods[index][1],periods[index+1][0]) for index in range(len(periods)-1)]
    exclusions=merged(breaks+windows)
    actual=max(0,(check_out-check_in).total_seconds()-sum(overlap(check_in,check_out,a,b) for a,b in exclusions))
    required=sum((b-a).total_seconds() for a,b in expected)
    result.update(overtime_minutes=round(max(0,actual-required)/60,2),lunch_deducted_minutes=round(overlap(check_in,check_out,*breaks[0])/60,2))
    return result

def serialize_day(row,leaves=(),*,lunch_credit=None):
    row=project(row)
    values=metrics(row,leaves)
    if row.shift_snapshot.get('flexible') and row.check_out:
        from attendance_flexible import overtime
        result=overtime(row,leaves,[row],lunch_credit=lunch_credit)
        values.update(overtime_minutes=result['net'],raw_overtime_minutes=result['raw'],overtime_net_minutes=result['net'],effective_work_minutes=result['effective_minutes'],work_minutes=result['effective_minutes'],daily_overtime_threshold_minutes=result['threshold_minutes'])
    return api_time({'id':str(row.id),'user_id':str(row.user_id),'day':row.day.isoformat(),'check_in':row.check_in,'check_out':row.check_out,'shift':row.shift_snapshot,**values})

def auto_check_in(db,user,request):
    # 登录和旧客户端 arrival 只返回提示，不再代替本人完成上班打卡。
    return {'status':'manual_required' if desktop_request(request) else 'mobile','message':'请在工作台阅读早餐提示后点击上班打卡'}


def check_out(db,user,request,payload):
    from attendance_clock import check_out as clock_out
    return clock_out(db,user,request,payload)


def day_leaves(db,user_id,day):
    left=midnight(day).replace(tzinfo=None);right=left+timedelta(days=1)
    return db.query(EmployeeLeave).filter(EmployeeLeave.employee_id==user_id,EmployeeLeave.start_date<right,EmployeeLeave.end_date>left).all()

class LeaveWindow(BaseModel):
    start_at:datetime
    end_at:datetime
    @model_validator(mode='after')
    def valid(self):
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:raise ValueError('请假时间须包含 +08:00 时区')
        self.start_at=stamp(self.start_at);self.end_at=stamp(self.end_at)
        if self.end_at<=self.start_at or self.end_at-self.start_at>timedelta(days=31):raise ValueError('请假结束时间须晚于开始，单次最多 31 天')
        return self
class LeaveWrite(LeaveWindow):
    client_id:UUID
    reason:str=Field(min_length=1,max_length=500)

@calculation_scope
def preview_leave(db,user,payload):
    left=payload.start_at;right=payload.end_at;days=[]
    day=left.date()
    while midnight(day)<right:
        shift=shift_for(db,user,day)
        periods=intervals(day,shift)
        minutes=round(sum(overlap(left,right,a,b) for a,b in periods)/60,2)
        if shift and shift.get('flexible'):
            a=max(left,midnight(day));b=min(right,midnight(day+timedelta(days=1)))
            lunch=(midnight(day)+timedelta(hours=12),midnight(day)+timedelta(hours=13,minutes=30))
            minutes=round(min(420 if day.weekday()>=5 else 480,max(0,((b-a).total_seconds()-overlap(a,b,*lunch))/60)),2)
        days.append({'day':day.isoformat(),'shift':shift,'minutes':minutes})
        day+=timedelta(days=1)
    return {'days':days,'minutes':round(sum(row['minutes'] for row in days),2),'note':'固定班次按班内时段扣除休息；灵活班次按所选区间扣除午休，工作日每天最多8小时、周末最多7小时。未安排有效班次的休息日不计时长。'}

def create_leave(db,user,payload):
    require_ready(db)
    if db.get_bind().dialect.name=='postgresql':
        from sqlalchemy import text
        db.execute(text('SELECT pg_advisory_xact_lock(784312901)'))
    # 同一人员的重试和并发请求串行，避免重复请假、重复群发通知。
    db.query(AppUser).filter_by(id=user.id).with_for_update().one()
    existing=db.query(AttendanceLeave).filter_by(client_id=payload.client_id).first()
    if existing:
        if existing.user_id!=user.id:raise HTTPException(409,'请求标识已使用，请重新提交')
        return {'id':str(existing.id),'minutes':sum(row['minutes'] for row in existing.days),'message':'请假记录已保存，全员通知已生成'}
    if not payload.reason.strip():raise HTTPException(422,'请填写请假原因')
    from attendance_models import AttendanceCompTimeRequest
    if inspect(db.connection()).has_table(AttendanceCompTimeRequest.__tablename__) and db.query(AttendanceCompTimeRequest.id).filter(AttendanceCompTimeRequest.user_id==user.id,AttendanceCompTimeRequest.status.in_(['pending','approved']),AttendanceCompTimeRequest.start_at<payload.end_at,AttendanceCompTimeRequest.end_at>payload.start_at).first():raise HTTPException(409,'所选时段与已有调休申请重叠，请先撤回待审批调休或调整时段')
    if db.query(EmployeeLeave.id).filter(EmployeeLeave.employee_id==user.id,EmployeeLeave.start_date<payload.end_at.replace(tzinfo=None),EmployeeLeave.end_date>payload.start_at.replace(tzinfo=None)).first():raise HTTPException(409,'所选时段与已有请假重叠')
    preview=preview_leave(db,user,payload)
    if preview['minutes']<=0:raise HTTPException(422,'所选时段没有有效班次，请调整时段或联系行政与财务部安排班次')
    uid=uuid4();moment=now()
    row=AttendanceLeave(id=uid,client_id=payload.client_id,user_id=user.id,start_at=payload.start_at,end_at=payload.end_at,reason=payload.reason.strip(),days=preview['days'],created_at=moment)
    db.add(row)
    db.add(EmployeeLeave(id=uid,employee_id=user.id,employee_name=user.full_name or user.username,start_date=payload.start_at.replace(tzinfo=None),end_date=payload.end_at.replace(tzinfo=None),reason=payload.reason.strip(),leave_type='请假',created_by=user.id,updated_by=user.id,created_at=moment.replace(tzinfo=None),updated_at=moment.replace(tzinfo=None)))
    from attendance_notifications import queue_leave_notifications,publish_leave_notifications
    events=queue_leave_notifications(db,user,row,preview['minutes'])
    db.commit()
    publish_leave_notifications(events)
    return {'id':str(uid),'minutes':preview['minutes'],'message':'请假记录已保存，全员通知已生成'}


@calculation_scope
def attendance_report(db,user,anchor,period,*,admin=False,keyword='',department='',page=1,limit=50,date_start=None,date_end=None,user_ids=None):
    require_ready(db)
    if admin:require_hr(db,user)
    if period not in ('day','week','month'):raise HTTPException(422,'请选择按日、周或月统计')
    if (date_start is None)!=(date_end is None):raise HTTPException(422,'请选择完整的考勤日期范围')
    if date_start is not None:
        start,end=date_start,date_end
    else:
        if anchor is None:raise HTTPException(422,'请选择查询日期')
        start,end=(anchor,anchor) if period=='day' else period_bounds(anchor,period)
    if start>end or end.year>9998:raise HTTPException(422,'考勤日期范围无效')
    end_exclusive=end+timedelta(days=1)
    from organization_service import directory
    # 名册及主部门、跨部门使用同一过滤范围；本人接口绝不接受其他人员选择。
    catalog=directory(db,user) if admin else directory(db,user,person_id=user.id)
    candidates=catalog['people'] if admin else [person for person in catalog['people'] if person['id']==str(user.id)]
    terms=keyword.casefold().split()
    people={person['id']:person for person in candidates if all(term in f"{person['name']} {person['username']}".casefold() for term in terms)
            and (not department or any(str(item['id'])==department for item in person['departments']))
            and (not user_ids or person['id'] in {str(value) for value in user_ids})}
    ids=[UUID(uid) for uid in people]
    punches=db.query(AttendanceDay).filter(AttendanceDay.user_id.in_(ids),AttendanceDay.day>=start,AttendanceDay.day<=end).all() if ids else []
    leaves=db.query(EmployeeLeave).filter(EmployeeLeave.employee_id.in_(ids),EmployeeLeave.start_date<midnight(end_exclusive).replace(tzinfo=None),EmployeeLeave.end_date>midnight(start).replace(tzinfo=None)).all() if ids else []
    snapshots={row.id:row for row in db.query(AttendanceLeave).filter(AttendanceLeave.id.in_([leave.id for leave in leaves])).all()} if leaves else {}
    daily={};leave_items=[]
    def item(uid,day):
        key=(str(uid),day)
        if key not in daily:
            person=people[str(uid)]
            daily[key]={'user_id':str(uid),'name':person['name'],'username':person['username'],'department':'、'.join(row['name'] for row in person['departments']),'day':day.isoformat(),'check_in':None,'check_out':None,'shift':None,'late_count':0,'late_minutes':0,'overtime_minutes':0,'lunch_deducted_minutes':0,'leave_minutes':0,'leaves':[]}
        return daily[key]
    prime_leaves(db,leaves)
    for leave in leaves:
        days=leave_days(db,leave,snapshots[leave.id].days if leave.id in snapshots else None)
        selected=[row for row in days if start.isoformat()<=row['day']<=end.isoformat() and row['minutes']>0]
        total=round(sum(row['minutes'] for row in selected),2)
        leave_items.append({'id':str(leave.id),'user_id':str(leave.employee_id),'name':people[str(leave.employee_id)]['name'],'start_at':stamp(leave.start_date),'end_at':stamp(leave.end_date),'reason':leave.reason,'minutes':total,'days':selected})
        for value in selected:
            current=item(leave.employee_id,date.fromisoformat(value['day']))
            current['leave_minutes']+=value['minutes'];current['shift']=value['shift']
            current['leaves'].append({'id':str(leave.id),'start_at':stamp(leave.start_date),'end_at':stamp(leave.end_date),'reason':leave.reason,'minutes':value['minutes']})
    from attendance_clock import Clock,ready as clock_ready,serialize as serialize_clock
    sessions=db.query(Clock).filter(Clock.user_id.in_(ids),Clock.day>=start,Clock.day<=end).order_by(Clock.day,Clock.segment).all() if ids and clock_ready(db) else []
    projected=project_rows(db,[*sessions,*punches])
    sessions=[row for row in projected if hasattr(row,'segment')]
    punches=[row for row in projected if not hasattr(row,'segment')]
    session_keys={(row.user_id,row.day) for row in sessions}
    from work_report_lunch import reports as lunch_reports,credited as lunch_credited
    groups={}
    for row in sessions:groups.setdefault((row.user_id,row.day),[]).append(row)
    for row in punches:
        if (row.user_id,row.day) not in session_keys:groups[(row.user_id,row.day)]=[row]
    lunch_values=lunch_reports(db,ids,start,end)
    lunch_minutes={key:lunch_credited(value,key[1],groups.get(key,[])) for key,value in lunch_values.items()}
    for row in punches:
        if (row.user_id,row.day) in session_keys:continue
        current=item(row.user_id,row.day)
        current.update(serialize_day(row,[leave for leave in leaves if leave.employee_id==row.user_id],lunch_credit=lunch_minutes.get((row.user_id,row.day),(0,0))[1]))
    for row in sessions:
        current=item(row.user_id,row.day)
        day_key=(row.user_id,row.day)
        value=serialize_clock(row,[leave for leave in leaves if leave.employee_id==row.user_id],groups[day_key],lunch_credit=lunch_minutes.get(day_key,(0,0))[1])
        entries=current.setdefault('sessions',[]);entries.append(value);entries.sort(key=lambda entry:entry['check_in'])
        current['check_in']=entries[0]['check_in'];current['check_out']=max(entry['check_out'] for entry in entries) if all(entry['check_out'] for entry in entries) else None
        regular=next((entry for entry in entries if not entry['shift'].get('overtime_only')),entries[0])
        current['shift']={**regular['shift'],'periods':regular['shift'].get('full_periods',regular['shift']['periods'])}
        warnings=list(dict.fromkeys(entry['shift']['recalculation_warning'] for entry in entries if entry['shift'].get('recalculation_warning')))
        if warnings:current['shift']['recalculation_warning']='；'.join(warnings)
        keys=('late_count','late_minutes','overtime_minutes','lunch_deducted_minutes','raw_overtime_minutes','breakfast_deduction_minutes','dinner_deduction_minutes','invalid_deduction_minutes','violation_count')
        for key in keys:current[key]=round(sum(entry.get(key,0) for entry in entries),2)
        current['deduction_details']=[detail for entry in entries for detail in entry.get('deduction_details',[])]
    from attendance_models import AttendanceDelayStart
    if ids and inspect(db.connection()).has_table(AttendanceDelayStart.__tablename__):
        delays=db.query(AttendanceDelayStart).filter(AttendanceDelayStart.user_id.in_(ids),AttendanceDelayStart.requested_start>=midnight(start),AttendanceDelayStart.requested_start<midnight(end_exclusive)).all()
        for delay in delays:
            current=item(delay.user_id,stamp(delay.requested_start).date())
            current.setdefault('delay_start_requests',[]).append({'requested_start':stamp(delay.requested_start),'reason':delay.reason,'created_at':stamp(delay.created_at)})
    for (uid,day),value in lunch_values.items():
        current=item(uid,day)
        reported,credited=lunch_minutes[(uid,day)]
        original_lunch=current.get('lunch_deducted_minutes',0)
        if not current.get('shift',{}).get('flexible'):
            current['raw_overtime_minutes']=current.get('raw_overtime_minutes',current['overtime_minutes'])+credited
            current['overtime_minutes']+=credited
        current.update(lunch_reported_minutes=reported,lunch_overtime_minutes=credited,lunch_original_deducted_minutes=original_lunch,lunch_deducted_minutes=max(0,original_lunch-credited),lunch_projects=value['projects'])
    from attendance_clock import monthly_balances
    balances=[{**value,'name':people[value['user_id']]['name']} for value in monthly_balances(db,ids,start,end)]
    from attendance_policy import attach_report
    monthly_policy=attach_report(db,daily,leave_items,people,start,end,balances)
    for value in daily.values():value.setdefault('requested_leave_minutes',value['leave_minutes'])
    totals={key:0 for key in ('late_count','late_minutes','overtime_minutes','leave_minutes','requested_leave_minutes','late_leave_minutes','raw_overtime_minutes','breakfast_deduction_minutes','dinner_deduction_minutes','invalid_deduction_minutes','violation_count','lunch_overtime_minutes')}
    summaries={uid:{'user_id':uid,'name':person['name'],'department':'、'.join(row['name'] for row in person['departments']),**totals} for uid,person in people.items()}
    for row in daily.values():
        for key in totals:
            totals[key]+=row.get(key,0);summaries[row['user_id']][key]+=row.get(key,0)
    period_months={}
    for row in daily.values():
        key=(row['user_id'],row['day'][:7]);period_months[key]=period_months.get(key,0)+row['overtime_minutes']
    for uid,summary in summaries.items():
        summary['overtime_net_minutes']=round(summary['overtime_minutes'],2);summary['overtime_minutes']=round(sum(max(0,value) for (person_id,_),value in period_months.items() if person_id==uid),2)
    totals['overtime_net_minutes']=round(totals['overtime_minutes'],2)
    totals['overtime_minutes']=round(sum(summary['overtime_minutes'] for summary in summaries.values()),2)
    from attendance_clock import monthly_balances
    from employee_employment import allowances
    annual_allowances=allowances(db,ids,start.year)
    for uid,summary in summaries.items():summary.update(annual_allowances.get(uid,{}))
    rows=sorted(daily.values(),key=lambda row:(row['day'],row['name']),reverse=True)
    department_names={person['id']:person.get('primaryDepartment') or '未分配部门' for person in catalog['people'] if person['id'] in people or admin}
    name_counts={}
    for person in catalog['people']:
        if person['id'] in department_names:name_counts.setdefault(person['name'],[]).append(person['id'])
    for name,members in name_counts.items():
        if len(members)==1:department_names['name:'+name]=department_names[members[0]]
    for row in rows:row['department_name']=department_names.get(row['user_id'],'未分配部门')
    if admin:rows.sort(key=lambda row:(row['department_name'],row['name'],row['user_id']))
    return api_time({'start':start,'end':end,'period':period,'annual_leave':annual_allowances.get(str(user.id)) if not admin else None,'monthly_policy':monthly_policy,'monthly_balances':balances,'department_names':department_names,'totals':{key:round(value,2) for key,value in totals.items()},'people':list(summaries.values()),'records':rows[(page-1)*limit:page*limit],'total':len(rows),'leaves':leave_items,'departments':catalog['items'] if admin else [],'note':'迟到从宽限15分钟后累计，全部折算请假，与申请请假分开记录；加班按自然月真实工作净额计算，月度追责档位随本月加班累计更新，当前月为暂计。'})

def today_status(db,user):
    from attendance_clock import today_status as clock_status
    return clock_status(db,user)


@calculation_scope
def leave_badges(db,assignments,start,weekly_period=False):
    if not assignments or not ready(db):return assignments
    if weekly_period:
        bounds=weekly.week_coverage(start)
        range_start,end=bounds['effective_start'],bounds['effective_end']
    else:
        range_start,end=start,(start.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
    rows=db.query(AttendanceLeave).filter(AttendanceLeave.user_id.in_([UUID(row['user_id']) for row in assignments]),AttendanceLeave.start_at<midnight(end+timedelta(days=1)),AttendanceLeave.end_at>midnight(range_start)).all()
    prime_leaves(db,rows)
    output=[]
    for assignment in assignments:
        leaves=[]
        for row in rows:
            if str(row.user_id)!=assignment['user_id']:continue
            minutes=sum(day['minutes'] for day in leave_days(db,row,row.days) if range_start.isoformat()<=day['day']<=end.isoformat())
            if minutes:leaves.append({'id':str(row.id),'start_at':stamp(row.start_at),'end_at':stamp(row.end_at),'minutes':minutes})
        output.append({**assignment,'leave_minutes':round(sum(row['minutes'] for row in leaves),2),'leaves':leaves})
    return output
