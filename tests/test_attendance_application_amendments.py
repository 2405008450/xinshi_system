"""四种申请一次修改、原子审计、权限及额度，全部使用隔离 SQLite。"""
from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_attendance_clock import arrange
from tests.test_attendance import at
from attendance_models import AttendanceDelayStart,AttendanceLeave,AttendanceCompTimeRequest
from attendance_recalculation import AttendanceRuleAudit
from models import EmployeeLeave
import attendance_application_amendments as amendments
import attendance_temporary_shift as temporary

@pytest.fixture
def prepared(environment,monkeypatch):
    db,users=environment;arrange(db,users)
    monkeypatch.setattr(amendments,'now',lambda:at('2026-10-26T07:00'))
    monkeypatch.setattr(temporary,'now',lambda:at('2026-10-26T07:00'))
    monkeypatch.setattr('attendance_notifications.publish_leave_notifications',lambda *_:None)
    return db,users


def seed(db,user,kind):
    base=dict(id=uuid4(),client_id=uuid4(),user_id=user.id,reason='原事由',created_at=at('2026-10-26T06:00'))
    if kind=='delay':row=AttendanceDelayStart(**base,requested_start=at('2026-10-26T10:00'))
    elif kind=='leave':
        row=AttendanceLeave(**base,start_at=at('2026-10-26T09:00'),end_at=at('2026-10-26T10:00'),days=[])
        db.add(EmployeeLeave(id=row.id,employee_id=user.id,employee_name=user.username,start_date=at('2026-10-26T09:00').replace(tzinfo=None),end_date=at('2026-10-26T10:00').replace(tzinfo=None),reason='原事由',leave_type='请假',created_by=user.id,updated_by=user.id))
    else:row=AttendanceCompTimeRequest(**base,start_at=at('2026-10-26T09:00'),end_at=at('2026-10-26T10:00'),minutes=60,status='pending',allocation_snapshot={})
    db.add(row);db.commit();return row


def payload(kind):
    return amendments.AmendmentWrite(client_id=uuid4(),reason='修改后的事由',**({'requested_start':at('2026-10-26T11:00')} if kind=='delay' else {'start_at':at('2026-10-26T10:00'),'end_at':at('2026-10-26T11:00')}))


@pytest.mark.parametrize('kind',['delay','leave','comp_time'])
def test_one_amendment_preserves_before_after_retries_and_blocks_second(prepared,monkeypatch,kind):
    db,(_,user,other)=prepared;row=seed(db,user,kind)
    if kind=='comp_time':monkeypatch.setattr('attendance_comp_time.balances',lambda db,users,cutoff,exclude_request_id=None:[{'eligible':True,'available_minutes':60}])
    value=payload(kind)
    result=amendments.amend(db,user,kind,row.id,value)
    assert result['record']['amendment_used'] and not result['record']['can_amend']
    history=result['record']['history'];assert len(history)==1
    assert history[0]['before']['reason']=='原事由' and history[0]['after']['reason']=='修改后的事由'
    assert history[0]['created_at'].utcoffset().total_seconds()==28800
    amendments.amend(db,user,kind,row.id,value)
    with pytest.raises(HTTPException):amendments.amend(db,user,kind,row.id,value.model_copy(update={'reason':'相同标识不同内容'}))
    assert len(amendments.audits(db,kind,row.id))==1
    with pytest.raises(HTTPException) as error:amendments.amend(db,user,kind,row.id,payload(kind))
    assert error.value.status_code==409
    with pytest.raises(HTTPException) as error:amendments.amend(db,other,kind,row.id,payload(kind))
    assert error.value.status_code==404
    if kind=='leave':
        employee=db.get(EmployeeLeave,row.id)
        assert employee.reason=='修改后的事由' and employee.start_date.hour==10
    assert amendments.mine(db,other,kind)['items']==[]


def test_comp_amendment_excludes_own_reservation_and_insufficient_does_not_consume(prepared,monkeypatch):
    db,(_,user,_)=prepared;row=seed(db,user,'comp_time');seen=[]
    def balance(db,users,cutoff,exclude_request_id=None):
        seen.append(exclude_request_id);return [{'eligible':True,'available_minutes':10}]
    monkeypatch.setattr('attendance_comp_time.balances',balance)
    with pytest.raises(HTTPException):amendments.amend(db,user,'comp_time',row.id,payload('comp_time'))
    assert seen==[row.id] and not amendments.audits(db,'comp_time',row.id)
    assert row.reason=='原事由' and row.minutes==60
    row.status='cancelled';db.commit()
    with pytest.raises(HTTPException):amendments.amend(db,user,'comp_time',row.id,payload('comp_time'))


def test_failure_to_notify_rolls_back_leave_and_history(prepared,monkeypatch):
    db,(_,user,_)=prepared;row=seed(db,user,'leave')
    monkeypatch.setattr('attendance_notifications.queue_attendance_notifications',lambda *args:(_ for _ in ()).throw(RuntimeError('notification failure')))
    with pytest.raises(RuntimeError):amendments.amend(db,user,'leave',row.id,payload('leave'))
    assert row.reason=='原事由' and db.get(EmployeeLeave,row.id).reason=='原事由'
    assert not amendments.audits(db,'leave',row.id)


def test_unchanged_and_invalid_requests_do_not_use_amendment(prepared):
    db,(_,user,_)=prepared;row=seed(db,user,'delay')
    for value in [amendments.AmendmentWrite(client_id=uuid4(),reason=row.reason,requested_start=at('2026-10-26T10:00')),amendments.AmendmentWrite(client_id=uuid4(),reason='修改',requested_start='2026-10-26T11:00')]:
        with pytest.raises(HTTPException) as error:amendments.amend(db,user,'delay',row.id,value)
        assert error.value.status_code==422
    assert not amendments.audits(db,'delay',row.id)


def test_temporary_shift_allows_initial_plus_exactly_one_change(prepared):
    db,(_,user,_)=prepared
    initial=temporary.submit(db,user,temporary.ShiftWrite(client_id=uuid4(),day=date(2026,10,26),shift_code='late',reason='首次申请'))
    request=temporary.ShiftWrite(client_id=uuid4(),day=date(2026,10,26),shift_code=None,reason='恢复原班次',expected_revision=initial['revision'])
    amended=temporary.submit(db,user,request)
    assert amended['amendment_used'] and len(amended['history'])==2
    assert amended['history'][1]['before_snapshot'] and amended['history'][1]['after_snapshot']
    assert temporary.submit(db,user,request)['revision']==amended['revision']
    with pytest.raises(HTTPException):temporary.submit(db,user,temporary.ShiftWrite(client_id=uuid4(),day=date(2026,10,26),shift_code='late',reason='第三次',expected_revision=amended['revision']))


def test_missing_audit_table_refuses_change_instead_of_losing_history(prepared):
    db,(_,user,_)=prepared;row=seed(db,user,'delay')
    AttendanceRuleAudit.__table__.drop(db.connection());db.commit()
    with pytest.raises(HTTPException) as error:amendments.amend(db,user,'delay',row.id,payload('delay'))
    assert error.value.status_code==503 and row.reason=='原事由'
