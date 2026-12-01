"""班次与确认项目调整审计；不改动原始打卡时刻。"""
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import Uuid, DateTime, JSON, String, ForeignKey, inspect
from sqlalchemy.orm import mapped_column
from fastapi.encoders import jsonable_encoder
from models import Base,AppUser
from chat_time import now


class AttendanceRuleAudit(Base):
    __tablename__='attendance_rule_audit'
    id=mapped_column(Uuid,primary_key=True,default=uuid4)
    entity_id=mapped_column(Uuid,nullable=False,index=True)
    entity_type=mapped_column(String(40),nullable=False)
    actor_id=mapped_column(Uuid,ForeignKey('app_user.id'),nullable=False)
    reason=mapped_column(String(500),nullable=False)
    before=mapped_column(JSON,nullable=False)
    after=mapped_column(JSON,nullable=False)
    created_at=mapped_column(DateTime(timezone=True),nullable=False,default=now)


def audit(db,user,row,before,after,reason):
    if before==after:return False
    if '_attendance_rule_audit_ready' not in db.info:db.info['_attendance_rule_audit_ready']=inspect(db.connection()).has_table('attendance_rule_audit')
    if db.info['_attendance_rule_audit_ready']:
        db.add(AttendanceRuleAudit(entity_id=row.id,entity_type=row.__tablename__,actor_id=user.id,reason=reason,before=jsonable_encoder(before),after=jsonable_encoder(after),created_at=now()))
    else:
        # 隔离测试和未初始化环境仍保留记录，不静默丢弃审计。
        if hasattr(row,'confirmations'):
            values=dict(row.confirmations or {})
            values['rule_adjustments']=[*values.get('rule_adjustments',[]),jsonable_encoder(dict(actor_id=user.id,reason=reason,before=before,after=after,created_at=now()))]
            row.confirmations=values
    return True


def recalculate(db,actor,start,end,user_ids=None,reason='排班修改后重新计算考勤'):
    import attendance_service as service
    import attendance_clock as clock
    from attendance_models import AttendanceDay,AttendanceLeave
    if not service.ready(db):return dict(clocks=0,leaves=0)
    models=[AttendanceDay]+([clock.Clock] if clock.ready(db) else [])
    clock_rows={}
    for model in models:
        query=db.query(model).filter(model.day>=start,model.day<=end)
        if user_ids is not None:query=query.filter(model.user_id.in_(user_ids))
        clock_rows[model]=query.with_for_update().all()
    leave_query=db.query(AttendanceLeave).filter(AttendanceLeave.start_at<service.midnight(end+timedelta(days=1)),AttendanceLeave.end_at>service.midnight(start))
    if user_ids is not None:leave_query=leave_query.filter(AttendanceLeave.user_id.in_(user_ids))
    leave_rows=leave_query.with_for_update().all()
    affected={row.user_id for rows in clock_rows.values() for row in rows}|{row.user_id for row in leave_rows}
    if not affected:return dict(clocks=0,leaves=0)
    users=db.query(AppUser).filter(AppUser.id.in_(affected)).all()
    people={person.id:person for person in users}
    shifts={};day=start
    while day<=end:
        shifts[day]=service.shifts_for(db,users,day);day+=timedelta(days=1)
    from home_office_models import HomeOfficeApplication
    from home_office_service import durations
    applications=db.query(HomeOfficeApplication).filter(HomeOfficeApplication.user_id.in_(people),HomeOfficeApplication.requested_date>=start,HomeOfficeApplication.requested_date<=end,HomeOfficeApplication.status.in_(['pending','approved'])).all() if inspect(db.connection()).has_table(HomeOfficeApplication.__tablename__) else []
    lengths=durations(db,applications)
    homes={(row.user_id,row.requested_date):{'home_office_day':True,'home_office_approval_status':row.status,'home_office_hours':lengths.get(row.id,480)/60,**({'clock_pairs_unrestricted':True} if lengths.get(row.id,480)<480 else {})} for row in applications}
    from attendance_corrections import AttendanceStartAdjustment,adjustments_ready
    overrides={(row.user_id,row.day,row.segment):{'late_start_at':service.stamp(row.next_start).isoformat(),'start_adjustment_id':str(row.id)} for row in db.query(AttendanceStartAdjustment).filter(AttendanceStartAdjustment.user_id.in_(people),AttendanceStartAdjustment.day>=start,AttendanceStartAdjustment.day<=end).order_by(AttendanceStartAdjustment.next_start)} if adjustments_ready(db) else {}
    counts=dict(clocks=0,leaves=0)
    for model in models:
        rows=clock_rows[model]
        for row in rows:
            previous=dict(row.shift_snapshot or {})
            if previous.get('overtime_only') or previous.get('night_duty_session'):continue
            shift=shifts[row.day].get(str(row.user_id))
            if not shift:continue
            if isinstance(row,clock.Clock):
                shift=clock.clock_shift({**shift,**homes.get((row.user_id,row.day),{})})
                if row.segment>=len(clock.segments(shift)) and not clock.allows_multiple(shift):continue
                updated=clock.snapshot(shift,row.segment)
                updated.update(overrides.get((row.user_id,row.day,row.segment),{}))
            else:updated=shift
            # 保留原始确认、居家及特殊打卡配置；调班只替换排班相关快照。
            merged={**previous,**updated}
            if not updated.get('delay_start_id'):
                for key in ('effective_periods','delay_start_id','delay_minutes','delayed_start_at','delayed_end_at','original_start_at','original_end_at'):merged.pop(key,None)
            if not updated.get('temporary_shift_id'):
                for key in ('temporary_shift_id','temporary_shift_reason','temporary_original_label'):merged.pop(key,None)
            if audit(db,actor,row,previous,merged,reason):row.shift_snapshot=merged;counts['clocks']+=1
    for row in leave_rows:
        value=service.preview_leave(db,people[row.user_id],service.LeaveWindow(start_at=service.stamp(row.start_at),end_at=service.stamp(row.end_at)))['days']
        value=jsonable_encoder(value)
        if audit(db,actor,row,row.days,value,reason):row.days=value;counts['leaves']+=1
    db.flush()
    return counts


def delayed_early_leave(rows,leaves):
    """顺延后的未出勤尾段折算请假；多段打卡先求并集，扣除正式请假。"""
    import attendance_service as service
    grouped={}
    for row in rows:grouped.setdefault((row.user_id,row.day),[]).append(row)
    events=[]
    for (uid,day),entries in grouped.items():
        regular=[r for r in entries if r.shift_snapshot.get('delay_start_id') and not r.shift_snapshot.get('overtime_only')]
        if not regular or any(not r.check_out for r in regular):continue
        last=max(regular,key=lambda r:service.stamp(r.check_out))
        shift=last.shift_snapshot;periods=service.intervals(day,shift)
        windows=service.merged([(service.stamp(item.start_date),service.stamp(item.end_date)) for item in leaves if item.employee_id==uid])
        spans=[]
        for left,right in periods:
            pieces=[(max(left,service.stamp(last.check_out)),right)]
            for a,b in windows:pieces=[part for c,d in pieces for part in ((c,min(d,a)),(max(c,b),d)) if part[1]>part[0]]
            spans.extend((a,b) for a,b in pieces if b>a)
        minutes=round(sum((b-a).total_seconds()/60 for a,b in service.merged(spans)),2)
        if minutes:events.append(dict(id=f'delay-early:{last.id}',clock_id=str(last.id),user_id=str(uid),day=day.isoformat(),source='delay_start_early_leave',source_label='延迟上班顺延后提前下班折算请假',start_at=spans[0][0],end_at=spans[-1][1],minutes=minutes,reason=f"延迟上班后应于 {shift['delayed_end_at']} 下班；未出勤尾段按请假统计，已扣除正式请假及班间休息"))
    return events
