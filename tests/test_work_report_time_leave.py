"""报告工作时间请假和晚餐必填；只使用隔离SQLite。"""
from datetime import date,datetime
from uuid import uuid4
from io import BytesIO
import pytest
from pydantic import ValidationError
from tests.test_chat_participant_access import environment
from tests.test_fixed_shift_types import configure
from task_schemas import ManualDailyReportSaveRequest
from work_report_dinner import DinnerWrite
from work_report_time_leave import TimeLeaveWrite,read_time_leave,sync_time_leave,DailyReportTimeLeave
from task_models import DailyReport
from models import EmployeeLeave
from attendance_models import AttendanceLeave
import task_service as reports

def value(start='10:00',end='12:30',key=None):
 return TimeLeaveWrite(enabled=True,entries=[dict(key=key or uuid4(),start=start,end=end,reason='处理个人事务')])

def payload(leave):return ManualDailyReportSaveRequest(dinner=DinnerWrite(eaten=False),work_time_leave=leave,idle_minutes=0,idle_declaration_confirmed=True,items=[])

def setup_report(environment,monkeypatch):
 db,users=environment;configure(db,users,'flexible',monkeypatch)
 monkeypatch.setattr(reports,'derive_daily_report_items',lambda *_:[])
 day=date(2026,10,26);stamp=datetime(2026,10,26,8)
 report=DailyReport(id=uuid4(),user_id=users[1].id,report_date=day,status='draft',generated_at=stamp,created_at=stamp,updated_at=stamp)
 db.add(report);db.commit();return db,users,report

def test_dinner_is_required_for_formal_confirmation():
 with pytest.raises(ValidationError):ManualDailyReportSaveRequest(idle_minutes=0,idle_declaration_confirmed=True,items=[])
 assert payload(None).dinner.eaten is False
 for data in [dict(enabled=True,entries=[]),dict(enabled=True,entries=[dict(key=uuid4(),start='12:00',end='11:00',reason='原因')]),dict(enabled=True,entries=[dict(key=uuid4(),start='10:00',end='11:00',reason=' ')])]:
  with pytest.raises(ValidationError):TimeLeaveWrite(**data)
 entries=[dict(key=uuid4(),start='10:00',end='12:00',reason='原因'),dict(key=uuid4(),start='11:00',end='13:00',reason='原因')]
 with pytest.raises(ValidationError):TimeLeaveWrite(enabled=True,entries=entries)

def test_draft_not_counted_final_confirmation_counts_once_and_amend_replaces(environment,monkeypatch):
 db,users,report=setup_report(environment,monkeypatch);user=users[1];leave=value()
 leave=TimeLeaveWrite(enabled=True,entries=[*leave.entries,*value('14:00','14:30').entries])
 reports.save_daily_report(db,user,report.report_date,payload(leave),finalize=False)
 assert db.query(EmployeeLeave).count()==0
 result=reports.save_daily_report(db,user,report.report_date,payload(leave),finalize=True)
 assert read_time_leave(db,result.id)['entries'][0]['minutes']==120
 assert db.query(EmployeeLeave).count()==db.query(AttendanceLeave).count()==2
 from attendance_service import attendance_report
 stats=attendance_report(db,user,report.report_date,'month')
 assert stats['totals']['requested_leave_minutes']==150
 sync_time_leave(db,result,user,leave);db.commit()
 assert db.query(EmployeeLeave).count()==2
 from attendance_annual_leave import sources
 assert sum(row['minutes'] for row in sources(db,[user.id],2026) if row['source_kind']=='application')==150
 updated=value('14:00','15:00',leave.entries[0].key)
 result=reports.save_daily_report(db,user,report.report_date,payload(updated),finalize=True,amend=True)
 assert read_time_leave(db,result.id)['entries'][0]['minutes']==60
 assert db.query(EmployeeLeave).count()==1
 assert attendance_report(db,user,report.report_date,'month')['totals']['requested_leave_minutes']==60

def test_invalid_or_overlapping_leave_rolls_back_report_and_can_remove_own_entry(environment,monkeypatch):
 db,users,report=setup_report(environment,monkeypatch);user=users[1]
 with pytest.raises(ValueError,match='不包含有效工作时段'):
  reports.save_daily_report(db,user,report.report_date,payload(value('12:00','13:30')),finalize=True)
 db.rollback();assert db.get(DailyReport,report.id).status=='draft';assert db.query(EmployeeLeave).count()==0
 leave=value('14:00','15:00')
 reports.save_daily_report(db,user,report.report_date,payload(leave),finalize=True)
 other=DailyReport(id=uuid4(),user_id=user.id,report_date=date(2026,10,27),status='draft',generated_at=datetime(2026,10,27),created_at=datetime(2026,10,27),updated_at=datetime(2026,10,27));db.add(other);db.commit()
 # 重复同步不追加；修订删除时同时清除属于该报告的考勤请假。
 sync_time_leave(db,report,user,leave);db.commit();assert db.query(EmployeeLeave).count()==1
 reports.save_daily_report(db,user,report.report_date,payload(TimeLeaveWrite(enabled=False)),finalize=True,amend=True)
 assert db.query(EmployeeLeave).count()==db.query(AttendanceLeave).count()==db.query(DailyReportTimeLeave).count()==0

def test_existing_leave_overlap_is_rejected_without_duplicate(environment,monkeypatch):
 db,users,report=setup_report(environment,monkeypatch);user=users[1]
 db.add(EmployeeLeave(id=uuid4(),employee_id=user.id,employee_name=user.full_name,start_date=datetime(2026,10,26,10),end_date=datetime(2026,10,26,11),reason='原有请假'));db.commit()
 with pytest.raises(ValueError,match='已有请假重叠'):reports.save_daily_report(db,user,report.report_date,payload(value()),finalize=True)
 db.rollback();assert db.query(EmployeeLeave).count()==1;assert db.get(DailyReport,report.id).status=='draft'


def test_migration_creates_only_report_leave_table_and_is_idempotent(environment):
 from sqlalchemy import inspect
 from tools.apply_work_report_time_leave_migration import apply_migration
 db,_=environment;engine=db.get_bind();DailyReportTimeLeave.__table__.drop(engine)
 before=set(inspect(engine).get_table_names())
 with engine.begin() as connection:apply_migration(connection);apply_migration(connection)
 assert set(inspect(engine).get_table_names())-before=={'daily_report_time_leave'}
