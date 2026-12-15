"""工作报告加班对照统计，只读取已授权人员的每日汇总。"""
from collections import defaultdict

from sqlalchemy import func

import attendance_service as attendance
import work_report_access as access
import work_report_lunch as lunch
from attendance_policy import clock_records
from models import AppUser
from task_models import DailyReport, DailyReportIdleDeclaration, DailyReportItem
from work_report_calendar import period_bounds
from work_report_dinner import DailyReportDinner
from work_report_ordering import department_order, person_order


def daily_values(day, report, clocks, claim):
    standard = 420 if day.weekday() >= 5 else 480
    task = report.task_minutes if report else None
    dinner = report.dinner_minutes if report else None
    span = credit = net = None
    if clocks and all(r.check_out and r.check_out > r.check_in for r in clocks):
        windows = attendance.merged([(attendance.stamp(r.check_in), attendance.stamp(r.check_out)) for r in clocks])
        span = round(sum((b - a).total_seconds() for a, b in windows) / 60, 2)
        credit = lunch.credited(claim, day, clocks)[1] if claim else 0
        net = round(max(0, span - 90 + credit - (dinner or 0)), 2)
    return {
        'date': day, 'standard_minutes': standard,
        'task_minutes': task, 'task_overtime': max(0, task - standard) if task is not None else None,
        'clock_minutes': span, 'lunch_minutes': credit, 'dinner_minutes': dinner,
        'net_minutes': net, 'clock_overtime': round(max(0, net - standard), 2) if net is not None else None,
        'idle_minutes': report.idle_minutes if report and report.confirmed else None,
    }


def summarize(days):
    result = {}
    for metric, key in [('task', 'task_overtime'), ('clock', 'clock_overtime'), ('idle', 'idle_minutes')]:
        values = [day[key] for day in days if day[key] is not None]
        total = round(sum(values), 2) if values else None
        result[metric + '_days'] = len(values)
        result[metric + '_minutes'] = total
        result['average_' + metric + '_minutes'] = total / len(values) if values else None
    return result


def statistics(db, user, anchor, period, department_id=None, keyword=None, sender_id=None,
               page=1, page_size=20, *, sort_scope='department', average_order='default', metric='task'):
    start, end = period_bounds(anchor, period)
    ids = access.sender_ids_for_rules(db, access.receiving_rules(db, user))
    ids = access.filter_people_ids(db, ids, department_id, keyword)
    if sender_id:
        ids.intersection_update({sender_id})
    people = db.query(AppUser.id, AppUser.full_name, AppUser.username,
                      department_order(db).label('department_name')).filter(
        AppUser.id.in_(ids)
    ).order_by(*person_order(db)).all()
    offset = (page - 1) * page_size
    total = len(people)
    if average_order == 'default':
        people = people[offset:offset + page_size]
        ids = [p.id for p in people]

    reports = db.query(
        DailyReport.user_id, DailyReport.report_date, DailyReportDinner.minutes.label('dinner_minutes'),
        DailyReportIdleDeclaration.confirmed, DailyReportIdleDeclaration.idle_minutes,
        func.coalesce(func.sum(DailyReportItem.duration_minutes), 0).label('task_minutes'),
    ).outerjoin(DailyReportItem, DailyReportItem.report_id == DailyReport.id).outerjoin(
        DailyReportDinner, DailyReportDinner.report_id == DailyReport.id
    ).outerjoin(DailyReportIdleDeclaration, DailyReportIdleDeclaration.report_id == DailyReport.id).filter(
        DailyReport.status == 'finalized', DailyReport.user_id.in_(ids), DailyReport.report_date.between(start, end)
    ).group_by(DailyReport.user_id, DailyReport.report_date, DailyReportDinner.minutes,
               DailyReportIdleDeclaration.confirmed, DailyReportIdleDeclaration.idle_minutes)
    by_day = {(r.user_id, r.report_date): r for r in reports}
    clocks = defaultdict(list)
    for record in clock_records(db, ids, start, end):
        clocks[record.user_id, record.day].append(record)
    claims = lunch.reports(db, ids, start, end) if clocks else {}
    days = defaultdict(list)
    for key in by_day.keys() | clocks.keys():
        uid, day = key
        days[uid].append(daily_values(day, by_day.get(key), clocks.get(key), claims.get(key)))

    items = [{
        'id': str(p.id), 'name': p.full_name or p.username, 'department_name': p.department_name,
        'days': sorted(days[p.id], key=lambda d: d['date']), **summarize(days[p.id]),
    } for p in people]
    if average_order != 'default':
        def order(row):
            value = row['average_' + metric + '_minutes']
            department = row['department_name'] if sort_scope == 'department' else ''
            return department, value is None, (value or 0) * (-1 if average_order == 'desc' else 1)

        items.sort(key=order)
        items = items[offset:offset + page_size]
    return {
        'date_from': start, 'date_to': end, 'period': period, 'total': total, 'items': items,
        'basis': '逐日扣除标准工时（周一至周五 8 小时，周六日 7 小时），不足按 0 计。'
                 '任务按已确认报告，打卡按完整记录，日均分别按有效天数计算。日均休息仅统计已填日期。'
                 '晚餐未登记时暂不扣减，中午加班仅计已确认且与打卡重合的时段。',
    }
