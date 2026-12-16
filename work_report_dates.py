"""工作报告日：UTC+8 每天 07:00 换日，显式选择的历史报告日期不重写。"""
from datetime import datetime,time,timedelta
from chat_time import now,BUSINESS_TIMEZONE


def report_business_date(value=None):
    value=value or now()
    local=value.replace(tzinfo=BUSINESS_TIMEZONE) if value.tzinfo is None else value.astimezone(BUSINESS_TIMEZONE)
    return (local-timedelta(hours=7)).date()


def report_day_range(day):
    start=datetime.combine(day,time(hour=7))
    return start,start+timedelta(days=1)


def makeup_deadline(workday):
    """下一出勤日的报告日结束时刻，截止点本身不再允许补填。"""
    return report_day_range(workday)[1].replace(tzinfo=BUSINESS_TIMEZONE)


def makeup_status(db, user_id, report_date):
    """首个后续打卡日才启动截止倒计时，连续休假不消耗补填机会。"""
    from sqlalchemy import func, inspect, select, union_all
    from attendance_models import AttendanceClockSession, AttendanceDay

    moment = now()
    if report_date >= moment.date():
        return {}
    inspector = inspect(db.connection())
    sources = [
        select(model.day).where(model.user_id == user_id, model.day > report_date,
                                model.day <= moment.date(), model.check_in.isnot(None))
        for model in (AttendanceClockSession, AttendanceDay) if inspector.has_table(model.__tablename__)
    ]
    if not sources:
        return {}
    days = union_all(*sources).subquery()
    next_day = db.scalar(select(func.min(days.c.day)))
    if next_day is None:
        return {}
    deadline = makeup_deadline(next_day)
    expired = moment >= deadline
    message = (f'已超过补填期限（香港时间 {deadline:%Y-%m-%d %H:%M}），该日工作报告仅可查看。'
               if expired else f'最迟须在本人下一个工作日结束前（香港时间 {deadline:%Y-%m-%d %H:%M} 前）补填并确认提交。')
    return dict(makeup_deadline=deadline, makeup_expired=expired, makeup_message=message)


def require_makeup_allowed(db, user_id, report_date):
    status = makeup_status(db, user_id, report_date)
    if status.get('makeup_expired'):
        raise ValueError(status['makeup_message'])
