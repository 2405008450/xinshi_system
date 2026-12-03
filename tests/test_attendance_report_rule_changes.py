"""调班、延迟、早餐和管培生规则；仅隔离 SQLite。"""
from datetime import date
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
from test_attendance_clock import arrange,punch,out
from test_attendance import at,request
from attendance_models import AttendanceDelayStart,AttendanceClockSession
from attendance_recalculation import AttendanceRuleAudit,recalculate,delayed_early_leave
from workflow_extension_models import DevelopmentWorkCompletion
import attendance_clock as clock
import attendance_service as service


def test_new_tables_migration_is_repeatable(environment):
    db,users=environment
    from tools.apply_attendance_report_rules_migration import apply_migration
    apply_migration(db.connection());apply_migration(db.connection())
    from sqlalchemy import inspect
    assert inspect(db.connection()).has_table('attendance_rule_audit')
    assert inspect(db.connection()).has_table('resource_development_work_completion')


def test_delay_moves_end_and_counts_missing_tail_without_duplicate_leave(environment,monkeypatch):
    db,users=environment;arrange(db,users);person=users[1]
    record=punch(db,person,monkeypatch,'2026-10-26T10:00')
    assert record['late_minutes']==45
    db.add(AttendanceDelayStart(id=uuid4(),client_id=uuid4(),user_id=person.id,requested_start=at('2026-10-26T10:00'),reason='调整',created_at=at('2026-10-26T08:00')));db.flush()
    counts=recalculate(db,users[0],date(2026,10,26),date(2026,10,26));db.commit()
    assert counts['clocks']==1
    record=out(db,person,record,monkeypatch,'2026-10-26T19:00')
    assert record['late_minutes']==0 and record['overtime_minutes']==0
    row=db.get(AttendanceClockSession,UUID(record['id']))
    events=delayed_early_leave([row],[])
    assert events[0]['minutes']==30 and events[0]['source']=='delay_start_early_leave'
    from types import SimpleNamespace
    assert delayed_early_leave([row],[SimpleNamespace(employee_id=person.id,start_date=at('2026-10-26T19:00'),end_date=at('2026-10-26T19:30'))])==[]
    assert recalculate(db,users[0],row.day,row.day)['clocks']==0


def test_shift_recalculation_retains_clock_and_audit(environment,monkeypatch):
    db,users=environment;arrange(db,users);person=users[1]
    record=punch(db,person,monkeypatch,'2026-10-26T08:59')
    row=db.get(AttendanceClockSession,UUID(record['id']));original=row.check_in
    row.shift_snapshot={**row.shift_snapshot,'periods':['08:30–12:00','13:30–18:00'],'full_periods':['08:30–12:00','13:30–18:00'],'code':'early_early'};db.commit()
    old_shift = dict(row.shift_snapshot)
    assert clock.serialize(row)['late_minutes'] == 0
    recalculate(db,users[0],row.day,row.day);db.commit()
    assert row.check_in == original and row.shift_snapshot == old_shift
    assert clock.serialize(row)['late_minutes'] == 0
    assert db.query(AttendanceRuleAudit).filter_by(entity_id=row.id).count()==1


def test_breakfast_historical_revision_and_permissions(environment,monkeypatch):
    db,users=environment;arrange(db,users);person=users[1]
    record=punch(db,person,monkeypatch,'2026-10-26T09:00');record=out(db,person,record,monkeypatch,'2026-10-26T19:00',breakfast_after_eating=False)
    assert record['breakfast_deduction_minutes']==15 and record['violation_count']==1
    payload=clock.BreakfastAdjustmentWrite(breakfast_after_eating=True,revision=0,reason='选错了')
    with pytest.raises(HTTPException):clock.adjust_breakfast(db,users[2],UUID(record['id']),payload)
    value=clock.adjust_breakfast(db,person,UUID(record['id']),payload)
    assert value['breakfast_deduction_minutes']==0 and value['violation_count']==0
    assert value['confirmations']['breakfast_adjustments'][0]['before'] is False
    with pytest.raises(HTTPException):clock.adjust_breakfast(db,person,UUID(record['id']),payload)
    value=clock.adjust_breakfast(db,person,UUID(record['id']),clock.BreakfastAdjustmentWrite(breakfast_after_eating=False,revision=1,reason='复核更正'))
    assert len(value['confirmations']['breakfast_adjustments'])==2


def test_management_leave_counts_full_end_and_dinner_exempt(environment,monkeypatch):
    db,users=environment;arrange(db,users);person=users[1]
    shift={'code':'management','dinner_exempt':True,'label':'管理/管培生','periods':['08:50–12:00','13:30–20:00']}
    monkeypatch.setattr(service,'shift_for',lambda *args:shift)
    preview=service.preview_leave(db,person,service.LeaveWindow(start_at=at('2026-10-27T16:00'),end_at=at('2026-10-27T20:00')))
    assert preview['minutes']==240
    row=AttendanceClockSession(id=uuid4(),user_id=person.id,day=date(2026,10,27),segment=0,check_in=at('2026-10-27T08:50'),check_out=at('2026-10-27T20:00'),shift_snapshot=shift,confirmations={'breakfast_after_eating':True,'dinner_eaten':True})
    assert clock.serialize(row)['dinner_deduction_minutes']==0


def test_trainee_identity_independent_from_permissions_and_controls_dinner(environment,monkeypatch):
    from employee_identity import EmployeeIdentity,write,trainee_ids
    from models import UserRole
    db,users=environment;arrange(db,users);person=users[1]
    from tools.apply_attendance_report_rules_migration import apply_migration
    apply_migration(db.connection())
    roles=db.query(UserRole).filter_by(user_id=person.id).count()
    write(db,person,True,users[0].id);db.commit()
    assert trainee_ids(db,[person.id])=={person.id}
    assert db.query(UserRole).filter_by(user_id=person.id).count()==roles
    row=punch(db,person,monkeypatch,'2026-10-26T09:00');row=out(db,person,row,monkeypatch,'2026-10-26T19:00',dinner_eaten=True)
    assert row['dinner_deduction_minutes']==0
    from employee_employment import attach
    assert attach(db,[person])[0].is_management_trainee is True
    write(db,person,False,users[0].id);db.commit()
    assert trainee_ids(db,[person.id])==set()
    assert db.query(AttendanceRuleAudit).filter_by(entity_id=person.id,entity_type='employee_identity').count()==2
