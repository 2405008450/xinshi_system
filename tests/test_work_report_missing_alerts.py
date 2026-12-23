"""工作日缺报提醒，仅用隔离 SQLite。"""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

import work_report_access as access
from attendance_models import AttendanceDay, AttendanceClockSession
from test_chat_participant_access import environment
from test_work_report_access import configure_user, report


@pytest.mark.parametrize('department,secondary', [('行政与财务部', False), ('行政与财务部', False), ('行政与财务部', True)])
def test_admin_members_can_see_alerts_without_report_role(environment, monkeypatch, department, secondary):
    from department_models import Department, DepartmentMember
    from permission_service import user_has_permission
    db, (viewer, person, outsider) = environment
    viewer.department = 'IT部' if secondary else department
    if secondary:
        dept = Department(id=uuid4(), name=department)
        db.add(dept)
        db.add(DepartmentMember(department_id=dept.id, user_id=viewer.id))
    moment = datetime.fromisoformat('2026-12-15T16:00:00+08:00')
    monkeypatch.setattr(access, 'now', lambda: moment)
    person.created_at = datetime(2026, 1, 1)
    for i in range(1, 6):
        day = moment - timedelta(days=i)
        db.add(AttendanceDay(id=uuid4(), user_id=person.id, day=day.date(), check_in=day, shift_snapshot={}))
    db.commit()
    assert not user_has_permission(db, viewer.id, 'reports:read')
    assert access.access_context(db, viewer)['can_statistics']
    assert access.review_directory(db, viewer)['can_statistics']
    assert [p['id'] for p in access.missing_alerts(db, viewer)['people']] == [str(person.id)]
    assert not access.can_statistics(db, outsider)
    viewer.is_active = False
    db.commit()
    assert not access.can_statistics(db, viewer)


def test_personal_windows_and_unique_people(environment, monkeypatch):
    db, (viewer, first, second) = environment
    configure_user(db, viewer)
    moment = datetime.fromisoformat('2026-12-15T00:01:00+08:00')
    monkeypatch.setattr(access, 'now', lambda: moment)
    first.created_at = second.created_at = datetime(2026, 8, 1)
    days = [(moment - timedelta(days=i)).date() for i in range(1, 47, 2)]
    for person, missing in [(first, {0, 4}), (second, {6, 21})]:
        for index, day in enumerate(days):
            db.add(AttendanceDay(id=uuid4(), user_id=person.id, day=day,
                                 check_in=datetime.combine(day, datetime.min.time()), shift_snapshot={}))
            if index not in missing and index < 22:
                report(db, person, day)
    for segment in [1, 2]:
        db.add(AttendanceClockSession(id=uuid4(), user_id=first.id, day=days[0], segment=segment,
                                      check_in=moment - timedelta(days=1), shift_snapshot={}, confirmations={}))
    db.add(AttendanceDay(id=uuid4(), user_id=first.id, day=moment.date(), check_in=moment, shift_snapshot={}))
    draft = report(db, first, days[0], 'draft')
    result = access.missing_alerts(db, viewer)
    assert result['cutoff'] == days[0]
    assert len(result['people']) == 2
    people = {p['id']: p for p in result['people']}
    both = people[str(first.id)]
    assert both['alerts'] == [{'size': 5, 'written': 3}, {'size': 22, 'written': 20}]
    assert [d['date'] for d in both['days']] == days[:22]
    assert [d['date'] for d in both['days'] if not d['written']] == [days[0], days[4]]
    assert people[str(second.id)]['alerts'] == [{'size': 22, 'written': 20}]
    draft.status = 'finalized'
    db.commit()
    assert not access.missing_alerts(db, viewer, sender_id=first.id)['people']
    assert len(access.missing_alerts(db, viewer, keyword=second.username)['people']) == 1
    with pytest.raises(HTTPException) as exc:
        access.missing_alerts(db, second)
    assert exc.value.status_code == 403


def test_require_full_window_and_active_account(environment, monkeypatch):
    db, (viewer, person, _) = environment
    configure_user(db, viewer)
    moment = datetime.fromisoformat('2026-12-15T12:00:00+08:00')
    monkeypatch.setattr(access, 'now', lambda: moment)
    person.created_at = datetime(2026, 12, 11)
    for i in range(1, 6):
        start = moment - timedelta(days=i)
        db.add(AttendanceDay(id=uuid4(), user_id=person.id, day=start.date(), check_in=start, shift_snapshot={}))
    db.commit()
    assert not access.missing_alerts(db, viewer)['people']
    person.created_at = datetime(2026, 12, 10)
    db.commit()
    assert access.missing_alerts(db, viewer)['people'][0]['alerts'] == [{'size': 5, 'written': 0}]
    person.is_active = False
    db.commit()
    assert not access.missing_alerts(db, viewer)['people']
