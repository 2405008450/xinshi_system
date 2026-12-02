from datetime import date
from uuid import uuid4
from io import BytesIO
import pytest
from openpyxl import load_workbook
from tests.test_chat_participant_access import environment
from tests.test_fixed_shift_types import configure
from tests.test_attendance import at
from tests.test_attendance_clock import punch,out
import attendance_clock as clock
import attendance_service as attendance

@pytest.mark.parametrize('day,expected',[('2026-10-26',70),('2026-10-31',130)])
def test_flexible_daily_threshold_groups_and_export_consistent(environment,monkeypatch,day,expected):
 db,users=environment;configure(db,users,'flexible',monkeypatch);person=users[1]
 first=punch(db,person,monkeypatch,day+'T09:00');out(db,person,first,monkeypatch,day+'T12:00',early_work_confirmed=False)
 second=punch(db,person,monkeypatch,day+'T13:30',1);last=out(db,person,second,monkeypatch,day+'T20:00',early_work_confirmed=False,dinner_eaten=True)
 assert last['overtime_minutes']==expected and last['late_minutes']==0
 rows=db.query(clock.Clock).filter_by(user_id=person.id).all()
 assert sum(clock.serialize(row)['overtime_minutes'] for row in rows)==expected
 assert clock.monthly_balances(db,[person.id],date(2026,10,1),date(2026,10,31))[0]['overtime_minutes']==expected
 from attendance_export import workbook
 book=load_workbook(BytesIO(workbook(db,person,date(2026,10,1),'month')))
 assert book.sheetnames==['考勤汇总','打卡明细']
 assert book['打卡明细'].max_row==3 and book['考勤汇总'].freeze_panes=='A2'
 assert sum(book['打卡明细'].cell(index,11).value for index in (2,3))==expected

def test_flexible_leave_uses_interval_and_daily_cap(environment,monkeypatch):
 db,users=environment;configure(db,users,'flexible',monkeypatch)
 for start,end,expected in [('2026-10-26T15:25','2026-10-26T19:00',215),('2026-10-26T00:00','2026-10-27T00:00',480),('2026-10-31T00:00','2026-11-01T00:00',420),('2026-10-26T12:00','2026-10-26T13:30',0)]:
  assert attendance.preview_leave(db,users[1],attendance.LeaveWindow(start_at=at(start),end_at=at(end)))['minutes']==expected

def test_dated_trainee_weekend_rules_do_not_change_december_identity(environment,monkeypatch):
 from employee_identity import EmployeeIdentity,EmployeeIdentityPeriod,trainee_ids
 from weekend_duty_management import WeekendDutyPublication
 db,users=environment;configure(db,users,'management',monkeypatch);person=users[1]
 db.add(EmployeeIdentity(user_id=person.id,is_management_trainee=False))
 db.add(EmployeeIdentityPeriod(user_id=person.id,start_date=date(2026,11,1),end_date=date(2026,12,1),is_management_trainee=True))
 for month,day in [(date(2026,11,1),'2026-11-07'),(date(2026,12,1),'2026-12-05')]:
  db.add(WeekendDutyPublication(month=month,revision=1,assignments=[{'user_id':str(person.id),'department':'customer','date':day}],published_by=users[0].id,published_at=at('2026-10-26T10:00')))
 db.commit()
 november=attendance.shift_for(db,person,date(2026,11,7));december=attendance.shift_for(db,person,date(2026,12,5))
 assert november['periods']==['09:20–12:00','13:30–19:00'] and november['dinner_exempt'] is True
 assert december['code']!='trainee_weekend' and december['dinner_exempt'] is False
 assert trainee_ids(db,[person.id])==set()
