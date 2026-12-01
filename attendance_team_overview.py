"""沟通导航公开排班概览，只返回姓名和排班时段，不返回请假事由。"""
from datetime import timedelta
from sqlalchemy import inspect
from fastapi import HTTPException
from models import AppUser,EmployeeLeave
from attendance_models import AttendanceDelayStart
from chat_time import now,api_time
import attendance_service as service


def overview(db,user):
    if not user.is_active or user.is_deleted:raise HTTPException(403,'账号不可用')
    day=now().date();start=day-timedelta(days=day.weekday());end=start+timedelta(days=7)
    people=db.query(AppUser).filter(AppUser.is_active.is_(True),AppUser.is_deleted.is_(False)).order_by(AppUser.full_name,AppUser.id).all()
    names={person.id:person.full_name or person.username for person in people}
    department_labels={row['code']:row['label'] for row in service.monthly.DEPARTMENTS}
    people_by_id={str(person.id):person for person in people}
    current=service.shifts_for(db,people,day)
    leaves=db.query(EmployeeLeave).filter(EmployeeLeave.employee_id.in_(names),EmployeeLeave.start_date<service.midnight(day+timedelta(days=1)).replace(tzinfo=None),EmployeeLeave.end_date>service.midnight(day).replace(tzinfo=None)).all()
    leave_values=[dict(name=names[row.employee_id],start_at=service.stamp(row.start_date),end_at=service.stamp(row.end_date)) for row in leaves]
    delays=[]
    for person in people:
        shift=current.get(str(person.id)) or {}
        if shift.get('delay_start_id'):delays.append(dict(name=names[person.id],original_start_at=shift['original_start_at'],requested_start=shift['delayed_start_at'],end_at=shift['delayed_end_at']))
    home={str(person.id):dict(name=names[person.id],status='已排居家班次') for person in people if current.get(str(person.id),{}).get('home_office_day')}
    from home_office_models import HomeOfficeApplication
    if inspect(db.connection()).has_table(HomeOfficeApplication.__tablename__):
        for row in db.query(HomeOfficeApplication).filter(HomeOfficeApplication.user_id.in_(names),HomeOfficeApplication.requested_date==day,HomeOfficeApplication.status.in_(['pending','approved'])):
            home[str(row.user_id)]=dict(name=names[row.user_id],status='已申请，待审批' if row.status=='pending' else '已批准')
    weekly=[];weekend=[]
    for offset in range(7):
        date=start+timedelta(days=offset)
        for uid,shift in service.shifts_for(db,people,date).items():
            from uuid import UUID
            person=people_by_id[str(uid)]
            department=getattr(person,'department',None) or department_labels.get(shift.get('department')) or '未分配部门'
            value=dict(day=date.isoformat(),user_id=str(uid),name=names[UUID(uid)],department=department,shift=shift['label'],periods=shift['periods'],night_duty=bool(shift.get('night_duty')))
            if offset<5:weekly.append(value)
            elif shift.get('weekend_duty') or shift.get('night_duty'):weekend.append(value)
    weekly.sort(key=lambda row:(row['department'],row['day'],row['name'],row['user_id']))
    weekend.sort(key=lambda row:(row['night_duty'],row['department'],row['day'],row['name'],row['user_id']))
    return api_time(dict(day=day,week_start=start,week_end=end-timedelta(days=1),leaves=leave_values,delays=delays,home=list(home.values()),weekly=weekly,weekend=weekend))
