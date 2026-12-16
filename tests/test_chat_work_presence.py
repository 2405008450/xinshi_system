"""聊天工作状态复用排班，所有数据仅使用隔离 SQLite。"""
from datetime import date, datetime
from uuid import uuid4
import pytest
from test_chat_participant_access import environment
from attendance_models import AttendanceDelayStart
from attendance_temporary_shift import TemporaryShift
from chat_time import BUSINESS_TIMEZONE
from models import EmployeeLeave
from monthly_shift import MonthlyShiftPlan
from weekly_shift import WeeklyShiftPlan
from weekly_shift_publication import WeeklyShiftPublication
from weekend_duty_management import WeekendDutyPublication
from fixed_shift import FixedShiftConfig
from weekend_duty import WeekendDutyPlan
from chat_work_presence import work_presence


def at(value):
    return datetime.fromisoformat(value).replace(tzinfo=BUSINESS_TIMEZONE)


def arrange(db, person, shift='early', department='project'):
    db.add(MonthlyShiftPlan(month=date(2026,10,1), assignments=[dict(user_id=str(person.id),department=department,shift=shift)],revision=1,updated_by=person.id))
    db.commit()


@pytest.mark.parametrize('clock,state', [('08:59:59','off_hours'),('09:00:00','working'),('11:59:59','working'),('12:00:00','lunch_break'),('13:29:59','lunch_break'),('13:30:00','working'),('18:29:59','working'),('18:30:00','off_hours')])
def test_shift_boundaries_and_lunch(environment,clock,state):
    db,(_,person,_)=environment
    arrange(db,person)
    value=work_presence(db,[person],at('2026-10-28T'+clock))[str(person.id)]
    assert value['work_state']==state
    assert value['working_now']==(state=='working')
    assert value['shift_label']=='早班'


def test_monthly_shift_with_temporary_change_delay_and_leave(environment):
    db, (_, person, _) = environment
    arrange(db, person)

    def status(clock):
        return work_presence(db, [person], at('2026-10-28T' + clock))[str(person.id)]

    original = status('09:00')
    assert original['shift_label'] == '早班'
    db.add(TemporaryShift(
        user_id=person.id, day=date(2026, 10, 28), shift_code='late', revision=uuid4(),
        original_shift={'label': original['shift_label'], 'periods': original['shift_periods']},
        history=[{'reason': '私密调班事由'}],
    ))
    db.commit()
    assert status('10:30')['work_state'] == 'working'
    assert status('10:30')['shift_label'] == '晚班'

    # 以临时晚班的 10:30 为基准顺延半小时，午休不变。请假覆盖顺延后的工作时段。
    db.add_all([
        AttendanceDelayStart(
            client_id=uuid4(), user_id=person.id, requested_start=at('2026-10-28T11:00'),
            reason='私密顺延事由', created_at=at('2026-10-28T08:00'),
        ),
        EmployeeLeave(
            id=uuid4(), employee_id=person.id, employee_name=person.full_name,
            start_date=at('2026-10-28T20:05').replace(tzinfo=None),
            end_date=at('2026-10-28T20:20').replace(tzinfo=None),
            reason='私密请假事由', leave_type='请假',
        ),
    ])
    db.commit()
    assert status('10:30')['work_state'] == 'off_hours'
    assert status('11:00') == {
        'work_state': 'working', 'working_now': True, 'shift_label': '晚班',
        'shift_periods': ['11:00–12:00', '13:30–20:30'],
    }
    assert status('12:00')['work_state'] == 'lunch_break'
    assert status('20:04')['work_state'] == 'working'
    assert status('20:05') == {'work_state': 'on_leave', 'working_now': False}
    assert status('20:20')['work_state'] == 'working'
    assert status('20:30')['work_state'] == 'off_hours'
    assert work_presence(db, [person], at('2026-10-29T09:00'))[str(person.id)] == original


def test_delayed_shift_past_midnight_keeps_previous_label_until_end(environment):
    db, (_, person, _) = environment
    arrange(db, person)
    db.add_all([
        TemporaryShift(
            user_id=person.id, day=date(2026, 10, 28), shift_code='late_late', revision=uuid4(),
            original_shift={'label': '早班', 'periods': ['09:00–12:00', '13:30–18:30']},
            history=[{'reason': '临时晚晚班'}],
        ),
        AttendanceDelayStart(
            client_id=uuid4(), user_id=person.id, requested_start=at('2026-10-28T16:30'),
            reason='顺延三小时', created_at=at('2026-10-28T12:00'),
        ),
    ])
    db.commit()

    def status(moment):
        return work_presence(db, [person], at(moment))[str(person.id)]

    for moment in ('2026-10-28T23:59', '2026-10-29T00:00', '2026-10-29T00:29:59'):
        assert status(moment) == {
            'work_state': 'working', 'working_now': True, 'shift_label': '晚晚班',
            'shift_periods': ['16:30–00:30'],
        }
    assert status('2026-10-29T00:30') == {
        'work_state': 'off_hours', 'working_now': False, 'shift_label': '早班',
        'shift_periods': ['09:00–12:00', '13:30–18:30'],
    }
    assert status('2026-10-29T09:00')['work_state'] == 'working'


def test_weekly_overrides_monthly_and_fixed_overrides_weekly(environment):
    db,(_,person,_)=environment
    arrange(db,person)
    entry=dict(user_id=str(person.id),department='customer',shift='customer_remote')
    db.add(WeeklyShiftPlan(week_start=date(2026,10,26),assignments=[entry],revision=1,updated_by=person.id));db.commit()
    # 未同步的旧表/草稿不能改变公开工作状态。
    assert work_presence(db,[person],at('2026-10-28T21:30'))[str(person.id)]['work_state']=='off_hours'
    db.add(WeeklyShiftPublication(week_start=date(2026,10,26),assignments=[entry],revision=1,draft_revision=1,editing_enabled=False,published_by=person.id));db.commit()
    assert work_presence(db,[person],at('2026-10-28T21:30'))[str(person.id)]['work_state']=='working'
    assert work_presence(db,[person],at('2026-10-28T19:00'))[str(person.id)]['work_state']=='off_hours'
    entry=dict(user_id=str(person.id),department='project',shift='fixed_early_early')
    db.add(FixedShiftConfig(id=1,assignments={'versions':[{'week_start':'2026-10-26','month_start':'2026-10-01','assignments':[entry]}]},revision=1,updated_by=person.id));db.commit()
    value=work_presence(db,[person],at('2026-10-28T08:30'))[str(person.id)]
    assert value['work_state']=='working' and value['shift_label']=='早早班（固定）'


def test_lunch_uses_scheduled_gap_not_clock_alone(environment,monkeypatch):
    db,(_,person,_)=environment
    import chat_work_presence as module
    shift={'label':'当日班次','periods':['09:00–12:15','13:45–18:00','20:00–22:00']}
    monkeypatch.setattr(module,'shifts_for',lambda db,users,day:{str(person.id):shift})
    for clock,state in [('12:00','working'),('12:15','lunch_break'),('13:44','lunch_break'),('13:45','working'),('19:00','off_hours')]:
        assert work_presence(db,[person],at('2026-10-28T'+clock))[str(person.id)]['work_state']==state
    shift['periods']=['13:30–21:30']
    assert work_presence(db,[person],at('2026-10-28T12:30'))[str(person.id)]['work_state']=='off_hours'
    shift['periods']=['09:00–18:00']
    assert work_presence(db,[person],at('2026-10-28T12:30'))[str(person.id)]['work_state']=='working'


def test_weekend_duty_holiday_missing_schedule_and_timezone(environment):
    db,(_,person,other)=environment
    arrange(db,person)
    assert work_presence(db,[person],at('2026-10-31T10:00'))[str(person.id)]['work_state']=='off_hours'
    entries=[{'user_id':str(person.id),'date':'2026-10-31','department':'project'}]
    db.add(WeekendDutyPlan(month=date(2026,10,1),assignments=entries,revision=1,updated_by=person.id));db.commit()
    assert work_presence(db,[person],at('2026-10-31T10:00'))[str(person.id)]['work_state']=='off_hours'
    db.add(WeekendDutyPublication(month=date(2026,10,1),assignments=entries,revision=1,draft_revision=1,editing_enabled=False,published_by=person.id));db.commit()
    assert work_presence(db,[person],at('2026-10-31T10:00'))[str(person.id)]['work_state']=='working'
    assert work_presence(db,[person],at('2026-10-01T10:00'))[str(person.id)]['work_state']=='off_hours'
    result=work_presence(db,[person,other],datetime.fromisoformat('2026-10-28T01:00:00+00:00'))
    assert result[str(person.id)]['work_state']=='working'
    assert result[str(other.id)]['work_state']=='unscheduled'
    assert result[str(other.id)]['working_now'] is None


def test_cross_midnight_shift_and_unknown_calendar(environment,monkeypatch):
    db,(_,person,_)=environment
    import chat_work_presence as module
    night={'label':'夜班','periods':['22:00–02:00']}
    monkeypatch.setattr(module,'shifts_for',lambda db,users,day:{str(person.id):night} if day==date(2026,10,27) else {})
    assert work_presence(db,[person],at('2026-10-28T01:00'))[str(person.id)]['working_now'] is True
    assert work_presence(db,[person],at('2026-10-28T02:00'))[str(person.id)]['working_now'] is None
    assert work_presence(db,[person],at('2030-01-01T10:00'))[str(person.id)]['work_state']=='unknown'


def test_leave_overrides_working_with_exact_boundaries_and_no_private_details(environment):
    db,(_,person,other)=environment
    arrange(db,person)
    db.add(EmployeeLeave(id=uuid4(),employee_id=person.id,employee_name=person.full_name,
        start_date=at('2026-10-28T10:00').replace(tzinfo=None),end_date=at('2026-10-28T11:00').replace(tzinfo=None),reason='private reason',leave_type='请假'))
    db.commit()
    assert work_presence(db,[person],at('2026-10-28T09:59:59'))[str(person.id)]['work_state']=='working'
    value=work_presence(db,[person,other],at('2026-10-28T10:00'))
    assert value[str(person.id)]=={'work_state':'on_leave','working_now':False}
    assert value[str(other.id)]['work_state']!='on_leave'
    assert work_presence(db,[person],datetime.fromisoformat('2026-10-28T02:30:00+00:00'))[str(person.id)]['work_state']=='on_leave'
    assert work_presence(db,[person],at('2026-10-28T11:00'))[str(person.id)]['work_state']=='working'


def test_flexible_shift_is_known_and_leave_has_priority(environment,monkeypatch):
    import chat_work_presence as module
    db,(_,person,_)=environment
    monkeypatch.setattr(module,'shifts_for',lambda db,users,day:{str(person.id):{'label':'灵活班次','periods':[],'flexible':True}})
    assert work_presence(db,[person],at('2026-10-28T10:30'))[str(person.id)]['work_state']=='flexible'
    leave=EmployeeLeave(id=uuid4(),employee_id=person.id,employee_name=person.full_name,
        start_date=at('2026-10-28T10:00').replace(tzinfo=None),end_date=at('2026-10-28T11:00').replace(tzinfo=None))
    db.add(leave);db.commit()
    assert work_presence(db,[person],at('2026-10-28T10:30'))[str(person.id)]['work_state']=='on_leave'
    db.delete(leave);db.commit()
    assert work_presence(db,[person],at('2026-10-28T10:30'))[str(person.id)]['work_state']=='flexible'
