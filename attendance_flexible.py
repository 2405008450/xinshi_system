"""灵活班次按考勤日合并有效工时，工作日8小时、周末7小时以上计加班。"""
from datetime import timedelta
from sqlalchemy.orm import object_session
from sqlalchemy.orm.exc import UnmappedInstanceError

def overtime(row,leaves=(),sessions=None):
    import attendance_service as service
    from attendance_clock import Clock,dinner_confirmation_required
    try:db=object_session(row)
    except UnmappedInstanceError:db=None
    rows=sessions if sessions is not None else db.query(Clock).filter_by(user_id=row.user_id,day=row.day).all() if db else [row]
    rows=sorted([item for item in rows if item.shift_snapshot.get('flexible') and not item.shift_snapshot.get('overtime_only') and item.check_out],key=lambda item:(service.stamp(item.check_in),str(item.id)))
    if not leaves and db:leaves=service.day_leaves(db,row.user_id,row.day)
    lunch=(service.midnight(row.day)+timedelta(hours=12),service.midnight(row.day)+timedelta(hours=13,minutes=30))
    excluded=service.merged([lunch,*[(service.stamp(item.start_date),service.stamp(item.end_date)) for item in leaves]])
    credited=0
    if db and rows:
        from work_report_lunch import reports,credited as lunch_credited
        report=reports(db,[row.user_id],row.day,row.day).get((row.user_id,row.day))
        if report:_,credited=lunch_credited(report,row.day,rows)
    threshold=420 if row.day.weekday()>=5 else 480
    raw_before=net_before=0;covered=[]
    for item in rows:
        a,b=service.stamp(item.check_in),service.stamp(item.check_out)
        windows=service.merged([*excluded,*covered])
        work=max(0,((b-a).total_seconds()-sum(service.overlap(a,b,c,d) for c,d in windows))/60)
        covered=service.merged([*covered,(a,b)])
        if item is rows[-1]:work+=credited
        values=getattr(item,'confirmations',{}) or {}
        breakfast=0 if values.get('breakfast_after_eating',not hasattr(item,'confirmations')) else 15
        dinner=20 if not item.shift_snapshot.get('dinner_exempt') and not item.shift_snapshot.get('dinner_already_deducted') and dinner_confirmation_required(item.day,b) and values.get('dinner_eaten') is True else 0
        invalid=values.get('invalid_minutes',0) if item.shift_snapshot.get('home_office_day') or item.shift_snapshot.get('home_rotation') else 0
        effective=max(0,work-breakfast-dinner-invalid)
        raw=max(0,raw_before+work-threshold)-max(0,raw_before-threshold)
        net=max(0,net_before+effective-threshold)-max(0,net_before-threshold)
        if item.id==row.id:return dict(raw=round(raw,2),net=round(net,2),effective_minutes=round(effective,2),threshold_minutes=threshold)
        raw_before+=work;net_before+=effective
    return dict(raw=0,net=0,effective_minutes=0,threshold_minutes=threshold)
