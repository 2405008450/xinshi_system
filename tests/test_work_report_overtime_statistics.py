"""隔离 SQLite，核对两种加班口径及排序范围。"""
from datetime import date, datetime
from uuid import uuid4

from attendance_models import AttendanceClockSession, AttendanceDay
from test_chat_participant_access import environment
from test_work_report_idle_statistics import add_report
from test_work_report_lunch import lunch
from task_models import DailyReportItem
from work_report_dinner import DailyReportDinner
from work_report_overtime_statistics import statistics
import work_report_access as access


def clock(person, day, start, end, segment=None):
    params = dict(id=uuid4(), user_id=person.id, day=day, shift_snapshot={},
                  check_in=datetime.fromisoformat(f'{day}T{start}'),
                  check_out=datetime.fromisoformat(f'{day}T{end}') if end else None)
    if segment is None:
        return AttendanceDay(**params)
    return AttendanceClockSession(**params, segment=segment, confirmations={}, created_at=params['check_in'])


def test_overtime_daily_thresholds_and_clock_sources(environment):
    db, (owner, viewer, other) = environment
    owner.username = 'williamzhao'
    db.commit()
    access.save_rule(db, owner, access.AccessRuleWrite(
        name='加班', viewer_ids=[viewer.id], sender_ids=[owner.id]))
    fri, sat, sun = [date(2026, 12, n) for n in (4, 5, 6)]
    report = add_report(db, owner, fri, 0)
    report.items[0].duration_minutes = 465
    report.items.append(DailyReportItem(id=uuid4(), **lunch().model_dump()))
    db.add(DailyReportDinner(report_id=report.id, eaten=True, start='18:00', end='18:30', minutes=30))
    add_report(db, owner, sat, 51).items[0].duration_minutes = 450
    add_report(db, owner, sun, None)
    db.add_all([clock(owner, fri, '08:00', '22:00'), clock(owner, fri, '09:00', '15:00', 1),
                clock(owner, fri, '14:00', '19:00', 2), clock(owner, sat, '09:00', '18:00'),
                clock(owner, sun, '09:00', None), clock(other, fri, '06:00', '23:00')])
    db.commit()
    result = statistics(db, viewer, fri, 'week')
    assert result['total'] == 1
    row = result['items'][0]
    assert row['task_minutes'] == 75 and row['average_task_minutes'] == 25
    assert row['clock_minutes'] == 90 and row['average_clock_minutes'] == 45
    assert row['average_idle_minutes'] == 25.5
    first, second, third = row['days']
    assert (first['clock_minutes'], first['lunch_minutes'], first['net_minutes']) == (600, 60, 540)
    assert second['standard_minutes'] == 420 and second['clock_overtime'] == 30
    assert third['clock_overtime'] is None and third['task_overtime'] == 0
    assert statistics(db, viewer, fri, 'day', sender_id=other.id)['total'] == 0


def test_overtime_sort_before_paging(environment):
    db, (owner, viewer, other) = environment
    owner.username = 'williamzhao'
    owner.department = viewer.department = 'A'
    other.department = 'B'
    db.commit()
    access.save_rule(db, owner, access.AccessRuleWrite(
        name='排序', viewer_ids=[viewer.id], sender_ids=[owner.id, viewer.id, other.id]))
    day = date(2026, 12, 4)
    for person, idle, task in [(owner, 20, 550), (viewer, 40, 500), (other, 60, 600)]:
        add_report(db, person, day, idle).items[0].duration_minutes = task
    db.add(clock(other, day, '09:00', '20:00'))
    db.commit()

    def first(metric, scope='department', order='desc', page=1):
        return statistics(db, viewer, day, 'month', page=page, page_size=1, metric=metric,
                          sort_scope=scope, average_order=order)['items'][0]['id']

    assert first('idle') == str(viewer.id)
    assert first('task') == str(owner.id)
    assert first('idle', 'all') == str(other.id)
    assert first('task', 'all', page=2) == str(owner.id)
    assert first('clock', 'all', 'asc') == str(other.id)
