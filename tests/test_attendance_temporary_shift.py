"""临时调班、打卡重算及权限；仅内存 SQLite，不修改业务排班。"""
from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException,FastAPI
from fastapi.testclient import TestClient
from tests.test_chat_participant_access import environment
from tests.test_attendance_clock import arrange,punch,out
from tests.test_attendance import at
from attendance_models import AttendanceClockSession as Clock
import attendance_service as attendance
import attendance_temporary_shift as temporary

@pytest.fixture
def prepared(environment,monkeypatch):
 db,users=environment;arrange(db,users)
 monkeypatch.setattr(temporary,'now',lambda:at('2026-10-26T22:00'))
 monkeypatch.setattr('attendance_notifications.publish_leave_notifications',lambda *args:None)
 return db,users

def change(**values):
 return temporary.ShiftWrite(client_id=uuid4(),day=date(2026,10,26),shift_code='late',reason='本人当日临时调班',**values)

def test_changes_shift_and_existing_metrics_without_moving_punches_and_restores(prepared,monkeypatch):
 import attendance_clock as clock
 db,(admin,person,other)=prepared
 source=punch(db,person,monkeypatch,'2026-10-26T10:45')
 out(db,person,source,monkeypatch,'2026-10-26T21:00',early_work_confirmed=False)
 row=db.query(Clock).one();before=clock.serialize(row);times=(row.check_in,row.check_out)
 request=change();result=temporary.submit(db,person,request)
 after=clock.serialize(row)
 assert result['current_shift']['code']=='late'
 assert after['late_minutes']==0 and before['late_minutes']>0
 assert after['overtime_minutes']!=before['overtime_minutes']
 assert (row.check_in,row.check_out)==times
 assert result['recalculated']['clocks']>=1
 assert attendance.shift_for(db,person,date(2026,10,27))['code']=='early'
 assert temporary.overview(db,other,date(2026,10,26))['history']==[]
 assert temporary.submit(db,person,request)['revision']==result['revision']
 restored=temporary.submit(db,person,change(expected_revision=result['revision']).model_copy(update={'shift_code':None}))
 assert restored['current_shift']['code']=='early' and not restored['active']
 assert 'temporary_shift_id' not in row.shift_snapshot
 assert clock.serialize(row)['late_minutes']==before['late_minutes']
 assert len(restored['history'])==2

def test_revision_dates_same_shift_and_unknown_codes_are_rejected(prepared):
 db,(_,person,_)=prepared
 for changes in [{'day':date(2026,10,25)},{'shift_code':'unknown'},{'shift_code':'early'},{'expected_revision':uuid4()}]:
  with pytest.raises(HTTPException):temporary.submit(db,person,change().model_copy(update=changes))
 result=temporary.submit(db,person,change())
 with pytest.raises(HTTPException) as conflict:temporary.submit(db,person,change().model_copy(update={'shift_code':'early'}))
 assert conflict.value.status_code==409
 assert len(result['history'])==1

def test_multi_clock_sessions_do_not_silently_keep_old_incompatible_rules(prepared,monkeypatch):
 db,(_,person,_)=prepared
 temporary.submit(db,person,change().model_copy(update={'shift_code':'fixed_early_early'}))
 first=punch(db,person,monkeypatch,'2026-10-26T09:00')
 out(db,person,first,monkeypatch,'2026-10-26T12:00')
 punch(db,person,monkeypatch,'2026-10-26T13:30',segment=1)
 revision=temporary.overview(db,person,date(2026,10,26))['revision']
 with pytest.raises(HTTPException) as incompatible:temporary.submit(db,person,change(expected_revision=revision))
 assert incompatible.value.status_code==409
 assert attendance.shift_for(db,person,date(2026,10,26))['code']=='fixed_early_early'

def test_http_cannot_change_other_user_or_write_from_mobile(prepared):
 from routers.attendance import router
 from database import get_db
 from routers.auth import get_current_user
 db,(_,person,other)=prepared
 app=FastAPI();app.include_router(router)
 app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[get_current_user]=lambda:person
 with TestClient(app) as client:
  body=change().model_dump(mode='json')
  assert client.post('/attendance/temporary-shift',json={**body,'user_id':str(other.id)},headers={'user-agent':'Windows NT'}).status_code==422
  assert client.post('/attendance/temporary-shift',json=body,headers={'user-agent':'iPhone Mobile'}).status_code==403
  assert client.post('/attendance/temporary-shift',json=body,headers={'user-agent':'Windows NT'}).status_code==200

def test_migration_creates_only_its_table_idempotently(prepared):
 from sqlalchemy import inspect
 from tools.apply_attendance_temporary_shift_migration import apply_migration
 db,_=prepared
 temporary.TemporaryShift.__table__.drop(db.connection());db.commit()
 before=set(inspect(db.connection()).get_table_names())
 apply_migration(db.connection());apply_migration(db.connection())
 assert set(inspect(db.connection()).get_table_names())==before|{'attendance_temporary_shift','employee_identity_period','system_change_audit'}
