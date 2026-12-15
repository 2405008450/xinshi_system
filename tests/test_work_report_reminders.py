"""隔离 SQLite 和模拟推送，不接触真实员工。"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from attendance_models import AttendanceDay, AttendanceClockSession
from models import AppNotification, RolePermission, UserRole
from notification_channels import filter_notification_channel
from test_chat_participant_access import environment
from test_work_report_access import report
import work_report_reminders as reminders


def check_in(db, person, moment, segment=None):
    values = dict(id=uuid4(), user_id=person.id, day=moment.date(), check_in=moment, shift_snapshot={})
    db.add(AttendanceDay(**values) if segment is None else
           AttendanceClockSession(**values, segment=segment, confirmations={}, created_at=moment))


def test_next_attendance_day_only_once_and_private(environment, monkeypatch):
    db, (person, submitted, absent) = environment
    sent = []
    monkeypatch.setattr(reminders, 'dispatch_personal_message', lambda *args: sent.append(args))
    role = db.query(UserRole).filter_by(user_id=person.id).one().role_id
    db.add(RolePermission(id=uuid4(), role_id=role, permission_code='reports:read'))
    monday = datetime.fromisoformat('2026-12-14T16:00:00+08:00')
    friday = monday - timedelta(days=3)
    for employee in (person, submitted, absent):
        employee.created_at = datetime(2026, 1, 1)
        check_in(db, employee, friday)
    check_in(db, submitted, monday)
    check_in(db, person, monday, 1)
    check_in(db, person, monday, 2)
    report(db, person, friday.date(), 'draft')
    report(db, submitted, friday.date())
    assert reminders.send_due(db, monday - timedelta(days=1)) == 0
    assert reminders.send_due(db, monday - timedelta(seconds=1)) == 0
    assert reminders.send_due(db, monday.astimezone(timezone.utc)) == 1
    assert len(sent) == 1 and sent[0][0] == person.id
    payload = sent[0][1]['notification']
    assert payload['created_at'] == monday.isoformat()
    assert payload['notification_type'] == 'work_report_reminder'
    assert payload['title'].endswith('2026-12-11')
    assert '补填' in payload['content'] and '今天' in payload['content']
    query = db.query(AppNotification)
    assert filter_notification_channel(query, AppNotification, 'system').count() == 0
    row = filter_notification_channel(query, AppNotification, 'business').one()
    assert row.recipient_user_id == person.id and not row.is_read
    row.is_read = True
    db.commit()
    assert reminders.send_due(db, monday + timedelta(hours=1)) == 0
    assert len(sent) == 1


def test_weekend_shift_permission_and_first_day(environment, monkeypatch):
    db, (person, new, inactive) = environment
    sent = []
    monkeypatch.setattr(reminders, 'dispatch_personal_message', lambda uid, event: sent.append(uid))
    saturday = datetime.fromisoformat('2026-12-12T16:00:00+08:00')
    inactive.is_active = False
    for employee in (person, new, inactive):
        employee.created_at = datetime(2026, 1, 1)
        if employee != new:
            check_in(db, employee, saturday - timedelta(days=1), 1)
        check_in(db, employee, saturday)
    db.commit()
    assert reminders.send_due(db, saturday) == 0
    role = db.query(UserRole).filter_by(user_id=person.id).one().role_id
    db.add(RolePermission(id=uuid4(), role_id=role, permission_code='reports:read'))
    db.commit()
    assert reminders.send_due(db, saturday) == 1
    assert sent == [person.id]
