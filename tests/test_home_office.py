"""居家资格、自然周期限额、年度补录及通知原子性；仅隔离 SQLite。"""
from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_chat_participant_access import environment
from test_monthly_shift import setup
from test_attendance import at,request
from models import AppNotification
import employee_employment as employment
import home_office_service as service
import home_office_setup


@pytest.fixture
def office(environment,monkeypatch):
    db,users=environment;setup(db,users);admin,person,manager=users
    manager.full_name='赵震锋';db.commit();home_office_setup.configure(db);db.commit()
    monkeypatch.setattr(service,'now',lambda:at('2026-10-28T09:00'))
    employment.write(db,person,date(2025,1,1));db.commit()
    service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,used_days=0,revision=0))
    return db,users


def seed(db,user,dates):
    for day in dates:db.add(service.Application(id=uuid4(),client_id=uuid4(),user_id=user.id,requested_date=date.fromisoformat(day),reason='',status='pending',created_at=at('2026-10-28T09:00')))
    db.commit()


def apply(db,user,day='2026-10-28',client_id=None):return service.apply(db,user,service.ApplicationWrite(client_id=client_id or uuid4(),requested_date=day))


@pytest.mark.parametrize('hire,limit',[('2026-04-01',6),('2026-04-12',6),('2026-04-13',5),('2026-04-15',5),('2026-01-01',9),('2025-01-01',12),('2026-11-01',0)])
def test_calendar_year_proration_20_day_boundary(hire,limit):
    assert service.annual_limit(date.fromisoformat(hire),2026)==limit


def test_qualification_three_six_months_and_required_reason(office,monkeypatch):
    db,(admin,person,manager)=office
    employment.write(db,person,date(2026,7,28));db.commit()
    assert service.eligibility(db,person,date(2026,10,27))['can_apply_qualification'] is False
    assert service.eligibility(db,person)['can_apply_qualification'] is True
    with pytest.raises(ValidationError):service.QualificationWrite(client_id=uuid4(),reason='  ')
    client=uuid4();payload=service.QualificationWrite(client_id=client,reason='通勤时间较长')
    result=service.apply_qualification(db,person,payload);assert result['qualification_pending'] and not result['qualified']
    notices=db.query(AppNotification).filter_by(notification_type='home_office_application').all()
    assert {row.recipient_user_id for row in notices}=={admin.id,manager.id}
    from schemas import NotificationResponse
    assert NotificationResponse.model_validate(notices[0]).model_dump(mode='json')['created_at'].endswith('+08:00')
    service.apply_qualification(db,person,payload);assert db.query(service.Qualification).count()==1 and db.query(AppNotification).filter_by(notification_type='home_office_application').count()==2
    with pytest.raises(HTTPException):apply(db,person)
    assert service.eligibility(db,person,date(2027,1,28))['automatic'] is True


def test_monthly_cap_idempotence_and_notifications(office):
    db,(admin,person,manager)=office;client=uuid4()
    first=apply(db,person,client_id=client);assert first['month_used']==1
    apply(db,person,client_id=client);assert db.query(service.Application).count()==1
    service.apply(db,person,service.ApplicationWrite(client_id=uuid4(),requested_date='2026-10-29',minutes=240))
    service.apply(db,person,service.ApplicationWrite(client_id=uuid4(),requested_date='2026-10-30',minutes=240))
    with pytest.raises(HTTPException) as error:apply(db,person,'2026-10-31')
    assert db.query(service.Application).count()==3
    assert service.quota(db,person,date(2026,10,30))['month_hours']==16
    assert db.query(AppNotification).filter_by(notification_type='home_office_application').count()==6


@pytest.mark.parametrize('dates,target,messages',[
    (['2026-10-01','2026-10-02','2026-11-02','2026-11-03'],'2026-12-01',['本季度4天已满']),
    (['2026-07-01','2026-07-02','2026-08-03','2026-08-04','2026-10-01','2026-10-02','2026-11-02','2026-11-03'],'2026-12-01',['本季度4天已满','本半年8天已满']),
    (['2026-01-01','2026-01-02','2026-02-02','2026-02-03','2026-04-01','2026-04-02','2026-05-04','2026-05-05','2026-07-01','2026-07-02','2026-08-03','2026-08-04'],'2026-10-28',['年度额度12天已满']),
])
def test_quarter_half_and_annual_caps(office,dates,target,messages):
    db,(_,person,_)=office;seed(db,person,dates)
    with pytest.raises(HTTPException) as error:apply(db,person,target)
    for message in messages:assert message in error.value.detail


def test_manual_usage_reflected_to_person_company_and_limits(office):
    db,(admin,person,manager)=office
    service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,used_days=11,revision=1,note='系统启用前累计'))
    assert service.overview(db,person)['manual_used_days']==11
    apply(db,person)
    assert service.overview(db,person)['annual_used']==12
    with pytest.raises(HTTPException):apply(db,person,'2026-10-29')
    company=service.company(db,admin);row=next(row for row in company['usage_people'] if row['user_id']==str(person.id))
    assert row['manual_used_days']==11 and row['system_used_days']==1 and len(row['history'])==2
    with pytest.raises(HTTPException):service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,used_days=0,revision=0))
    with pytest.raises(HTTPException):service.save_usage(db,person,service.UsageWrite(user_id=person.id,year=2026,used_days=0,revision=2))
    with pytest.raises(HTTPException):service.company(db,person)


def test_hr_restrictions_block_both_new_requests_and_can_be_lifted(office, monkeypatch):
    db, (admin, person, _) = office
    from tools.apply_home_office_restriction_migration import apply_migration
    events = []
    monkeypatch.setattr('notification_ws.dispatch_personal_message', lambda uid, event: events.append((uid, event)))
    service.Restriction.__table__.drop(db.connection(), checkfirst=True)
    assert service.overview(db, person)['application_restriction_message'] is None
    apply_migration(db.connection())
    apply_migration(db.connection())
    pause = service.RestrictionWrite(restricted=True)
    with pytest.raises(HTTPException) as denied:
        service.set_restriction(db, person, person.id, pause)
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException):
        service.list_restrictions(db, person)

    client = uuid4()
    apply(db, person, client_id=client)
    assert service.set_restriction(db, admin, person.id, pause) == {'restricted': True}
    assert service.set_restriction(db, admin, person.id, pause) == {'restricted': True}
    assert [(uid,event) for uid,event in events if event['type']=='home_office_restriction_changed'] == [
        (person.id, {'type': 'home_office_restriction_changed'}),
    ]
    state = service.overview(db, person)
    assert state['application_restriction_message'] == service.RESTRICTION_MESSAGE
    assert not state['quota_available'] and not state['can_apply_qualification']
    assert len(apply(db, person, client_id=client)['applications']) == 1
    with pytest.raises(HTTPException) as application:
        apply(db, person, '2026-10-29')
    with pytest.raises(HTTPException) as qualification:
        service.apply_qualification(db, person, service.QualificationWrite(client_id=uuid4(), reason='测试'))
    assert application.value.status_code == qualification.value.status_code == 403
    assert application.value.detail == qualification.value.detail == service.RESTRICTION_MESSAGE
    assert next(row for row in service.list_restrictions(db, admin)['people'] if row['user_id'] == str(person.id))['restricted']
    assert service.set_restriction(db, admin, person.id, service.RestrictionWrite(restricted=False)) == {'restricted': False}
    result = service.apply(db, person, service.ApplicationWrite(client_id=uuid4(), requested_date='2026-10-29', minutes=240))
    assert len(result['applications']) == 2


def test_quota_reductions_apply_independently_for_current_and_next_year(office):
    db, (admin, person, _) = office
    with pytest.raises(ValidationError):
        service.QuotaReductionWrite(year=2026, days=2, reason=' ')

    def reduce(year, days, actor=admin):
        return service.set_quota_reduction(db, actor, person.id,
            service.QuotaReductionWrite(year=year, days=days, reason='  测试调整  '))

    with pytest.raises(HTTPException) as denied:
        reduce(2026, 2, person)
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException) as invalid_year:
        reduce(2028, 2)
    assert invalid_year.value.status_code == 422
    apply(db, person)
    reduce(2026, 12)
    reduce(2027, 3)
    current = service.overview(db, person)
    next_year = service.overview(db, person, date(2027, 1, 4))
    assert (current['annual_limit'], current['annual_used'], current['annual_remaining']) == (0, 1, 0)
    assert (next_year['annual_limit'], next_year['quota_reduction_reason']) == (9, '测试调整')
    assert service.list_restrictions(db, admin)['years'] == [2026, 2027]
    with pytest.raises(HTTPException, match='2026年度额度0天已满'):
        apply(db, person, '2026-10-29')
    reduce(2026, 0)
    assert service.overview(db, person)['annual_limit'] == 12
    result = service.apply(db, person, service.ApplicationWrite(client_id=uuid4(), requested_date='2026-10-29', minutes=240))
    assert len(result['applications']) == 2
    assert service.overview(db, person, date(2027, 1, 4))['annual_limit'] == 9


def test_no_baseline_is_not_assumed_zero_and_notify_failure_rolls_back(office,monkeypatch):
    db,(admin,person,manager)=office
    db.delete(db.get(service.AnnualUsage,(person.id,2026)));db.commit()
    assert not service.quota(db,person,date(2026,10,28))['manual_usage_ready']
    with pytest.raises(HTTPException):apply(db,person)
    service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,used_days=0,revision=0))
    monkeypatch.setattr(service,'notify',lambda *a:(_ for _ in ()).throw(RuntimeError('通知失败')))
    with pytest.raises(RuntimeError):apply(db,person)
    assert db.query(service.Application).count()==0


def test_ordinary_home_day_checkout_requires_statement_and_invalid_time(office,monkeypatch):
    import attendance_clock,weekly_shift
    from test_monthly_shift import payload,sync
    db,(admin,person,manager)=office
    weekly_shift.save_plan(db,admin,'2026-10-26',weekly_shift.WeeklyPlanWrite(revision=0,assignments=payload(person).assignments));sync(db,admin,'2026-10-26')
    apply(db,person)
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-28T08:00'))
    record=attendance_clock.check_in(db,person,request(),attendance_clock.CheckInWrite(breakfast_notice_accepted=True))['record']
    assert record['shift']['home_office_day'] and record['shift']['code']=='early'
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-28T19:30'))
    with pytest.raises(HTTPException):attendance_clock.check_out(db,person,request(),attendance_clock.CheckOutWrite(record_id=record['id'],early_work_confirmed=True,breakfast_after_eating=True,dinner_eaten=False))
    result=attendance_clock.check_out(db,person,request(),attendance_clock.CheckOutWrite(record_id=record['id'],early_work_confirmed=True,breakfast_after_eating=True,dinner_eaten=False,deduct_invalid_time=True,invalid_minutes=15,invalid_reason='处理私人事务'))
    assert result['record']['invalid_deduction_minutes']==15 and result['record']['overtime_minutes']==105


def test_setup_idempotent_preserves_other_memberships(office):
    from department_models import DepartmentMember
    db,(_,_,manager)=office;before=db.query(DepartmentMember).count()
    assert home_office_setup.configure(db)['changed'] is False
    db.commit();assert db.query(DepartmentMember).count()==before
    assert service.manager(db).id==manager.id


def test_create_tables_idempotent_without_touching_existing(office):
    from tools.apply_home_office_migration import apply_migration
    db,(_,person,_)=office;before=db.get(employment.EmployeeEmployment,person.id).hire_date
    for model in (service.Qualification,service.Application,service.AnnualUsage):model.__table__.drop(db.connection())
    db.commit();apply_migration(db.connection());apply_migration(db.connection());db.commit()
    assert db.get(employment.EmployeeEmployment,person.id).hire_date==before


def test_company_home_overtime_no_qualification_application_or_quota_consumption(office,monkeypatch):
    import attendance_clock
    db,(admin,person,manager)=office
    employment.write(db,person,date(2026,10,1));db.commit()
    service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,used_days=12,revision=1))
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-31T09:00'))
    before=service.quota(db,person,date(2026,10,31))
    assert not service.eligibility(db,person)['qualified']
    record=attendance_clock.check_in(db,person,request(),attendance_clock.CheckInWrite(breakfast_notice_accepted=True,work_mode='company_home_overtime'))['record']
    assert record['shift']['overtime_only'] and record['segment']==2
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-31T11:00'))
    result=attendance_clock.check_out(db,person,request(),attendance_clock.CheckOutWrite(record_id=record['id'],breakfast_after_eating=True,dinner_eaten=False,deduct_invalid_time=True,invalid_minutes=15,invalid_reason='个人事务'))
    assert result['record']['overtime_minutes']==105
    assert db.query(service.Application).count()==0
    assert service.quota(db,person,date(2026,10,31))==before
    assert attendance_clock.today_status(db,person)['can_home_overtime_check_in'] is False


def test_company_overtime_never_overlaps_open_normal_shift(office,monkeypatch):
    import attendance_clock,weekly_shift
    from test_monthly_shift import payload,sync
    db,(admin,person,manager)=office
    weekly_shift.save_plan(db,admin,'2026-10-26',weekly_shift.WeeklyPlanWrite(revision=0,assignments=payload(person).assignments));sync(db,admin,'2026-10-26')
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-28T09:00'))
    record=attendance_clock.check_in(db,person,request(),attendance_clock.CheckInWrite(breakfast_notice_accepted=True))['record']
    with pytest.raises(HTTPException):attendance_clock.check_in(db,person,request(),attendance_clock.CheckInWrite(breakfast_notice_accepted=True,work_mode='company_home_overtime'))
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-28T18:30'))
    attendance_clock.check_out(db,person,request(),attendance_clock.CheckOutWrite(record_id=record['id'],early_work_confirmed=True,breakfast_after_eating=True,dinner_eaten=False))
    assert attendance_clock.today_status(db,person)['can_home_overtime_check_in']
    overtime=attendance_clock.check_in(db,person,request(),attendance_clock.CheckInWrite(breakfast_notice_accepted=True,work_mode='company_home_overtime'))['record']
    monkeypatch.setattr(attendance_clock,'now',lambda:at('2026-10-28T20:00'))
    attendance_clock.check_out(db,person,request(),attendance_clock.CheckOutWrite(record_id=overtime['id'],breakfast_after_eating=True,dinner_eaten=False,deduct_invalid_time=False))
    import attendance_service
    report=attendance_service.attendance_report(db,person,date(2026,10,28),'month')
    assert report['records'][0]['shift']['code']=='early' and report['totals']['overtime_minutes']==90

def test_monthly_usage(office,monkeypatch):
    db,(admin,person,_)=office
    monkeypatch.setattr(service,'now',lambda:at('2026-12-27T10:00'))
    hours=[0,0,3,0,0,3,3,3,8,0,8,0]
    def save(rev,values):
        service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,revision=rev,monthly_hours=values))
    save(1,hours)
    view=service.overview(db,person,date(2026,9,1))
    assert (view['month_hours'],view['quarter_used'],view['half_used'])==(8,1.75,2.75)
    assert (view['annual_used'],view['annual_remaining'])==(3.5,8.5)
    assert view['monthly_hours']==hours and view['quota_available']
    with pytest.raises(HTTPException):save(1,hours)
    save(2,[16,12]+[0]*10)
    assert not service.quota(db,person,date(2026,1,1))['quota_available']
    row=db.get(service.AnnualUsage,(person.id,2026))
    assert row.revision==3 and row.history[-1]['before_monthly_hours']==hours
    with pytest.raises(HTTPException):
        service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,revision=3,used_days=0))
    for bad in [[0]*11,[-1]*12,[1.5]*12,[True]*12,[31*8]*12]:
        with pytest.raises(ValidationError):save(3,bad)


def test_legacy_and_monthly(office):
    db,(admin,person,_)=office
    def save(hours):
        service.save_usage(db,admin,service.UsageWrite(user_id=person.id,year=2026,revision=1,monthly_hours=hours,unallocated_days=2))
    with pytest.raises(HTTPException):save([0]*11+[1])
    save([0]*9+[3,0,0])
    view=service.overview(db,person)
    assert view['annual_used']==2.375 and view['month_hours']==3 and view['unallocated_days']==2
