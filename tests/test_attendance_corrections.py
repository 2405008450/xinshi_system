"""补卡行政确认、权限及跨日顺延；仅隔离SQLite，不发送真实通知。"""
from datetime import date
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_chat_participant_access import environment
from test_attendance_clock import arrange,punch,out
from test_attendance import at
from attendance_models import AttendanceClockSession as Clock
from models import AppNotification
import attendance_clock as clock
import attendance_corrections as correction
import attendance_service as attendance
from editor_screenshot_service import signed_reference
from editor_screenshot_models import EditorScreenshot,EditorScreenshotBlob
EVIDENCE_ID=uuid4()


@pytest.fixture
def prepared(environment,monkeypatch):
 db,users=environment;arrange(db,users)
 db.add(EditorScreenshotBlob(sha256='test-proof',content=b'isolated screenshot bytes',content_type='image/png',byte_size=25));db.flush()
 db.add(EditorScreenshot(id=EVIDENCE_ID,blob_sha256='test-proof',uploaded_by=users[1].id,retention_kind='business'));db.commit()
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-28T10:00'))
 monkeypatch.setattr(clock,'now',lambda:at('2026-10-28T10:00'))
 monkeypatch.setattr(correction,'publish',lambda *args:None)
 return db,users


def request(**values):
 return correction.CorrectionWrite(client_id=uuid4(),day='2026-10-28',kind='in',requested_at=at('2026-10-28T09:00'),reason='忘记打卡，需要补充',evidence=signed_reference(EVIDENCE_ID),early_work_confirmed=False,breakfast_after_eating=True,**values)


def test_pending_checkin_no_clock_write_admin_confirmation_and_history(prepared):
 db,(admin,person,other)=prepared
 payload=request();result=correction.submit(db,person,payload);uid=result['record']['id']
 assert db.query(Clock).count()==0
 assert {notice.recipient_user_id for notice in db.query(AppNotification).filter_by(notification_type='attendance_clock_correction')}=={admin.id}
 assert correction.submit(db,person,payload)['record']['id']==uid
 with pytest.raises(HTTPException):correction.confirm(db,other,uid)
 with pytest.raises(HTTPException):correction.listing(db,other,True)
 result=correction.confirm(db,admin,uid)
 row=db.query(Clock).one();assert attendance.stamp(row.check_in)==at('2026-10-28T09:00')
 assert result['record']['status']=='confirmed' and len(result['record']['history'])==2
 assert result['record']['history'][-1]['actor_id']==str(admin.id)
 count=db.query(AppNotification).count();correction.confirm(db,admin,uid);assert db.query(AppNotification).count()==count
 assert correction.listing(db,other)['items']==[]


@pytest.mark.parametrize('evidence',['','只有文字说明','screenshot://00000000-0000-4000-8000-000000000000'])
def test_new_correction_requires_real_uploaded_screenshot(prepared,evidence):
 db,(_,person,_)=prepared
 with pytest.raises(HTTPException) as missing:correction.submit(db,person,request().model_copy(update={'evidence':evidence}))
 assert missing.value.status_code==422
 assert db.query(correction.ClockCorrection).count()==0


def test_missing_expired_and_nonimage_proofs_rejected(prepared):
 from datetime import timedelta
 from editor_screenshot_service import now
 db,(_,person,_)=prepared
 with pytest.raises(HTTPException):correction.submit(db,person,request().model_copy(update={'evidence':signed_reference(uuid4())}))
 image=db.get(EditorScreenshot,EVIDENCE_ID);image.expires_at=now()-timedelta(days=1);db.flush()
 with pytest.raises(HTTPException):correction.submit(db,person,request())
 image.expires_at=None;db.get(EditorScreenshotBlob,'test-proof').content_type='application/pdf';db.flush()
 with pytest.raises(HTTPException):correction.submit(db,person,request())


def test_admin_return_reason_resubmission_and_rejection_preserve_history(prepared):
 db,(admin,person,other)=prepared
 result=correction.submit(db,person,request())['record']
 with pytest.raises(HTTPException):correction.decide(db,other,result['id'],correction.DecisionWrite(action='returned',reason='补充证据'))
 returned=correction.decide(db,admin,result['id'],correction.DecisionWrite(action='returned',reason='时间需重新核对'))['record']
 assert returned['status']=='returned' and returned['history'][-1]['reason']=='时间需重新核对'
 revised=correction.submit(db,person,request().model_copy(update={'resubmitted_from_id':result['id']}))['record']
 assert db.get(correction.ClockCorrection,result['id']).status=='resubmitted'
 correction.decide(db,admin,revised['id'],correction.DecisionWrite(action='rejected',reason='申请不符合实际记录'))
 assert db.query(Clock).count()==0
 with pytest.raises(HTTPException):correction.confirm(db,admin,revised['id'])


def test_linked_end_prevents_false_overlap_with_following_day(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 source,payload=linked_checkout(prepared,monkeypatch)
 correction.submit(db,person,payload)
 punch(db,person,monkeypatch,'2026-10-29T09:00')
 correction.confirm(db,admin,source['id'])
 assert db.query(Clock).filter_by(day=date(2026,10,28)).one().check_in is not None


def test_changed_schedule_can_be_confirmed_only_after_admin_reviews_exact_current_shift(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 source=correction.submit(db,person,request())['record']
 original=attendance.shift_for(db,person,date(2026,10,28))
 changed={**original,'code':'late','label':'晚班','periods':['10:30–12:00','13:30–20:00']}
 monkeypatch.setattr(attendance,'shift_for',lambda *args:changed)
 with pytest.raises(HTTPException) as review:correction.confirm(db,admin,source['id'])
 assert review.value.detail['code']=='shift_changed'
 correction.confirm(db,admin,source['id'],review.value.detail['current_shift'])
 assert db.query(Clock).one().shift_snapshot['code']=='late'
 assert any(event['action']=='shift_reviewed' for event in db.get(correction.ClockCorrection,source['id']).history)


def test_correct_checkin_keeps_old_values_and_conflict_cannot_overwrite(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 row=punch(db,person,monkeypatch,'2026-10-28T09:30')
 payload=request(record_id=row['id'])
 result=correction.submit(db,person,payload)
 out(db,person,row,monkeypatch,'2026-10-28T18:30')
 with pytest.raises(HTTPException) as changed:correction.confirm(db,admin,result['record']['id'])
 assert changed.value.status_code==409
 correction.cancel(db,person,result['record']['id'])
 new=correction.submit(db,person,payload.model_copy(update={'client_id':uuid4()}));confirmed=correction.confirm(db,admin,new['record']['id'])
 assert confirmed['record']['history'][-1]['before']['check_in']!=confirmed['record']['history'][-1]['after']['check_in']


@pytest.mark.parametrize('checkin,late',[('10:11',0),('10:15',0),('10:16',1)])
def test_checkout_correction_requires_next_start_then_updates_next_day(prepared,monkeypatch,checkin,late):
 db,(admin,person,_)=prepared
 source=punch(db,person,monkeypatch,'2026-10-28T09:00')
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-29T11:00'))
 payload=request().model_dump();payload.update(client_id=uuid4(),kind='out',record_id=source['id'],requested_at=at('2026-10-28T18:30'),next_start=at('2026-10-29T10:00'))
 result=correction.submit(db,person,correction.CorrectionWrite(**payload))
 assert db.query(Clock).one().check_out is None
 correction.confirm(db,admin,result['record']['id'])
 row=punch(db,person,monkeypatch,'2026-10-29T'+checkin)
 assert row['late_minutes']==late and row['shift']['late_start_at'].startswith('2026-10-29T10:00')
 assert len(correction.listing(db,person)['adjustments'])==1


def test_late_checkout_requires_explanation_and_next_start(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 source=punch(db,person,monkeypatch,'2026-10-28T09:00')
 with pytest.raises(HTTPException):out(db,person,source,monkeypatch,'2026-10-29T09:30')
 db.rollback()
 completed=out(db,person,source,monkeypatch,'2026-10-29T09:30',cross_day_reason='跨日工作，后续顺延',next_start=at('2026-10-29T11:00'))
 assert completed['check_out']==at('2026-10-29T09:30')
 assert db.query(correction.AttendanceStartAdjustment).one().reason=='跨日工作，后续顺延'
 following=punch(db,person,monkeypatch,'2026-10-29T11:10');assert following['late_minutes']==0


def test_next_start_required_for_supplemental_checkout(prepared):
 with pytest.raises(ValidationError):correction.CorrectionWrite(**{**request().model_dump(),'kind':'out'})


def test_migration_only_new_tables_and_idempotent(prepared):
 from tools.apply_attendance_corrections_migration import apply_migration
 from home_office_models import HomeOfficeApplicationDuration
 from sqlalchemy import inspect
 db,_=prepared
 for model in [correction.ClockCorrection,correction.AttendanceStartAdjustment,HomeOfficeApplicationDuration]:model.__table__.drop(db.connection())
 db.commit();before=[row['name'] for row in inspect(db.connection()).get_columns('attendance_clock_session')]
 apply_migration(db.connection());apply_migration(db.connection());db.commit()
 assert before==[row['name'] for row in inspect(db.connection()).get_columns('attendance_clock_session')]


def test_http_scope_and_mobile_writes_rejected(prepared):
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from database import get_db
 from routers.auth import get_current_user
 db,(admin,person,other)=prepared
 app=FastAPI();app.include_router(correction.router);app.dependency_overrides[get_db]=lambda:db;app.dependency_overrides[get_current_user]=lambda:person
 payload=request().model_dump(mode='json')
 with TestClient(app) as client:
  assert client.get('/attendance/clock-corrections?company=true').status_code==403
  assert client.post('/attendance/clock-corrections',json=payload,headers={'user-agent':'Mozilla/5.0 (iPhone; Mobile)'}).status_code==403
  result=client.post('/attendance/clock-corrections',json=payload,headers={'user-agent':'Mozilla/5.0 (Windows NT 10.0)'})
  assert result.status_code==200
  uid=result.json()['record']['id']
  edit_payload={**payload,'expected_history_length':1,'reason':'修改原因'}
  assert client.put(f'/attendance/clock-corrections/{uid}',json=edit_payload,headers={'user-agent':'Mozilla/5.0 (iPhone; Mobile)'}).status_code==403
  assert client.put(f'/attendance/clock-corrections/{uid}',json=edit_payload,headers={'user-agent':'Mozilla/5.0 (Windows NT 10.0)'}).status_code==200
  assert client.post(f'/attendance/clock-corrections/{uid}/confirm',headers={'user-agent':'Mozilla/5.0 (Windows NT 10.0)'}).status_code==403
  assert client.post('/attendance/clock-corrections',json={**payload,'user_id':str(other.id)},headers={'user-agent':'Mozilla/5.0 (Windows NT 10.0)'}).status_code==422


def test_checkin_correction_preserves_existing_checkout_deductions(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 source=punch(db,person,monkeypatch,'2026-10-28T09:30')
 out(db,person,source,monkeypatch,'2026-10-28T18:30')
 row=db.query(Clock).one();row.confirmations={**row.confirmations,'dinner_eaten':True,'invalid_minutes':10,'invalid_reason':'已有无效时间'};db.commit()
 result=correction.submit(db,person,request(record_id=row.id));correction.confirm(db,admin,result['record']['id'])
 assert row.confirmations['dinner_eaten'] is True and row.confirmations['invalid_minutes']==10 and row.confirmations['invalid_reason']=='已有无效时间'


def test_flexible_shift_does_not_invent_a_midnight_start_time(prepared):
 from types import SimpleNamespace
 db,(_,person,_)=prepared
 row=SimpleNamespace(day=date(2026,10,28),segment=0,shift_snapshot={'code':'flexible','flexible':True,'periods':[]})
 assert correction.next_scheduled_start(db,person,row,at('2026-10-29T10:00'))==(None,0)


def test_update_pending_preserves_audit_and_confirms_latest_values(prepared):
 db,(admin,person,other)=prepared
 payload=request();uid=correction.submit(db,person,payload)['record']['id']
 changed=correction.CorrectionUpdate(**{**payload.model_dump(),'requested_at':at('2026-10-28T09:15'),'reason':'更正实际时间','evidence':f'修改后的证据\n{signed_reference(EVIDENCE_ID)}','expected_history_length':1})
 with pytest.raises(HTTPException) as denied:correction.update(db,other,uid,changed)
 assert denied.value.status_code==404
 result=correction.update(db,person,uid,changed)['record']
 assert result['status']=='pending' and db.query(Clock).count()==0
 assert result['client_id']==payload.client_id and result['declarations']['breakfast_after_eating'] is True
 audit=result['history'][-1]
 assert audit['action']=='updated' and audit['before_request']['reason']==payload.reason
 assert audit['request']['reason']=='更正实际时间' and audit['at'].endswith('+08:00')
 with pytest.raises(HTTPException) as stale:correction.update(db,person,uid,changed)
 assert stale.value.status_code==409
 correction.confirm(db,admin,uid)
 assert attendance.stamp(db.query(Clock).one().check_in)==at('2026-10-28T09:15')
 with pytest.raises(HTTPException) as confirmed:correction.update(db,person,uid,changed)
 assert confirmed.value.status_code==409


def test_update_validates_future_times_and_cancelled_status(prepared):
 db,(_,person,_)=prepared
 payload=request();uid=correction.submit(db,person,payload)['record']['id']
 changed=correction.CorrectionUpdate(**payload.model_dump(),expected_history_length=1)
 with pytest.raises(HTTPException) as future:correction.update(db,person,uid,changed.model_copy(update={'requested_at':at('2026-10-28T11:00')}))
 assert future.value.status_code==422
 assert len(db.get(correction.ClockCorrection,uid).history)==1
 correction.cancel(db,person,uid)
 with pytest.raises(HTTPException) as cancelled:correction.update(db,person,uid,changed)
 assert cancelled.value.status_code==409


def test_update_checkout_preserves_declarations_and_next_start(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 source=punch(db,person,monkeypatch,'2026-10-28T09:00')
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-29T11:00'))
 values={**request().model_dump(),'kind':'out','record_id':source['id'],'requested_at':at('2026-10-28T18:30'),'next_start':at('2026-10-29T10:00')}
 payload=correction.CorrectionWrite(**values);uid=correction.submit(db,person,payload)['record']['id']
 changed=correction.CorrectionUpdate(**{**values,'next_start':at('2026-10-29T10:30'),'reason':'更正后续上班时间'},expected_history_length=1)
 result=correction.update(db,person,uid,changed)['record']
 assert result['declarations']['next_start'].startswith('2026-10-29T10:30')
 correction.confirm(db,admin,uid)
 adjustment=db.query(correction.AttendanceStartAdjustment).one()
 assert attendance.stamp(adjustment.next_start)==at('2026-10-29T10:30')
 assert adjustment.reason=='更正后续上班时间'


def test_confirm_checkin_ignores_prior_unclosed_and_later_completed_sessions(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 # 历史日期存在未签退记录时，当日补上班应可正常确认
 punch(db,person,monkeypatch,'2026-10-26T09:00')
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-28T10:00'))
 today_uid=correction.submit(db,person,correction.CorrectionWrite(**{**request().model_dump(),'day':'2026-10-28','requested_at':at('2026-10-28T08:58')}))['record']['id']
 assert correction.confirm(db,admin,today_uid)['record']['status']=='confirmed'
 # 补过去日期上班卡且后续日期已有已完成打卡时，也应可正常确认
 out(db,person,{'id':str(db.query(Clock).filter_by(day=date(2026,10,28)).one().id)},monkeypatch,'2026-10-28T18:30')
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-29T10:00'))
 past_uid=correction.submit(db,person,correction.CorrectionWrite(**{**request().model_dump(),'day':'2026-10-27','requested_at':at('2026-10-27T09:00')}))['record']['id']
 assert correction.confirm(db,admin,past_uid)['record']['status']=='confirmed'


def test_confirm_still_rejects_real_interval_overlaps(prepared,monkeypatch):
 db,(admin,person,_)=prepared
 first=punch(db,person,monkeypatch,'2026-10-26T09:00')
 second=punch(db,person,monkeypatch,'2026-10-27T09:00')
 # 补下班跨越后一日未签退打卡组的上班时间时应拦截
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-28T10:00'))
 bad_out=correction.submit(db,person,correction.CorrectionWrite(**{**request().model_dump(),'day':'2026-10-26','kind':'out','record_id':first['id'],'requested_at':at('2026-10-27T10:00'),'next_start':at('2026-10-27T11:00'),'dinner_eaten':False}))['record']['id']
 with pytest.raises(HTTPException) as overlap_unclosed:correction.confirm(db,admin,bad_out)
 assert overlap_unclosed.value.status_code==409
 # 补下班跨越后一日已完成打卡组时也应拦截
 out(db,person,second,monkeypatch,'2026-10-27T18:30')
 with pytest.raises(HTTPException) as overlap_out:correction.confirm(db,admin,bad_out)
 assert overlap_out.value.status_code==409
 # 补上班时间落入已有已完成工作组时段内部时应拦截
 third=punch(db,person,monkeypatch,'2026-10-28T09:00')
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-28T12:00'))
 db.query(Clock).filter_by(id=UUID(second['id'])).update({'check_out':at('2026-10-28T11:00')});db.commit()
 bad_in=correction.submit(db,person,correction.CorrectionWrite(**{**request().model_dump(),'day':'2026-10-28','record_id':third['id'],'requested_at':at('2026-10-28T10:00')}))['record']['id']
 with pytest.raises(HTTPException) as overlap_in:correction.confirm(db,admin,bad_in)
 assert overlap_in.value.status_code==409
def linked_checkout(prepared,monkeypatch):
 db,(admin,person,other)=prepared
 source=correction.submit(db,person,request())['record']
 monkeypatch.setattr(correction,'now',lambda:at('2026-10-29T11:00'))
 payload=request().model_dump()
 payload.update(client_id=uuid4(),kind='out',record_id=None,check_in_correction_id=source['id'],requested_at=at('2026-10-28T18:30'),next_start=at('2026-10-29T10:00'))
 return source,correction.CorrectionWrite(**payload)


def test_checkout_can_link_pending_checkin_but_must_confirm_in_order(prepared,monkeypatch):
 db,(admin,person,other)=prepared
 source,payload=linked_checkout(prepared,monkeypatch)
 options=correction.listing(db,person)['clock_records']
 assert len(options)==1 and options[0]['pending_correction'] is True
 assert str(options[0]['correction_id'])==str(source['id'])
 assert correction.listing(db,other)['clock_records']==[]
 result=correction.submit(db,person,payload)['record']
 assert db.query(Clock).count()==0
 assert correction.submit(db,person,payload)['record']['id']==result['id']
 with pytest.raises(HTTPException,match='') as waiting:correction.confirm(db,admin,result['id'])
 assert waiting.value.status_code==409 and '先确认' in waiting.value.detail
 correction.confirm(db,admin,source['id'])
 confirmed=correction.confirm(db,admin,result['id'])['record']
 row=db.query(Clock).one()
 assert attendance.stamp(row.check_in)==at('2026-10-28T09:00')
 assert attendance.stamp(row.check_out)==at('2026-10-28T18:30')
 assert confirmed['status']=='confirmed' and confirmed['record_id']==row.id
 assert str(confirmed['check_in_correction_id'])==str(source['id'])
 assert correction.listing(db,person)['adjustments'][0]['next_start'].isoformat().startswith('2026-10-29T10:00')


def test_linked_checkout_rejects_other_owner_day_segment_and_earlier_checkout(prepared,monkeypatch):
 db,(admin,person,other)=prepared
 source,payload=linked_checkout(prepared,monkeypatch)
 for actor,changes in [(other,{}),(person,{'day':date(2026,10,27)}),(person,{'segment':1}),(person,{'requested_at':at('2026-10-28T08:00')})]:
  with pytest.raises(HTTPException):correction.submit(db,actor,payload.model_copy(update=changes))
 assert db.query(Clock).count()==0
 assert db.query(correction.ClockCorrection).count()==1


def test_cancelled_source_and_changed_confirmed_clock_block_linked_checkout(prepared,monkeypatch):
 db,(admin,person,other)=prepared
 source,payload=linked_checkout(prepared,monkeypatch)
 result=correction.submit(db,person,payload)['record']
 correction.cancel(db,person,source['id'])
 with pytest.raises(HTTPException) as cancelled:correction.confirm(db,admin,result['id'])
 assert cancelled.value.status_code==409 and '撤回' in cancelled.value.detail
 correction.cancel(db,person,result['id'])
 new_source=correction.submit(db,person,request())['record']
 new_payload=payload.model_copy(update={'client_id':uuid4(),'check_in_correction_id':new_source['id']})
 new_result=correction.submit(db,person,new_payload)['record']
 correction.confirm(db,admin,new_source['id'])
 row=db.query(Clock).one();row.check_in=at('2026-10-28T09:05');db.commit()
 with pytest.raises(HTTPException) as changed:correction.confirm(db,admin,new_result['id'])
 assert changed.value.status_code==409 and '已变化' in changed.value.detail
 assert row.check_out is None
