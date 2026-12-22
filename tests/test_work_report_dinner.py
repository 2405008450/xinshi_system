"""晚餐填写、同事务保存及行政统计；仅使用隔离内存 SQLite。"""
from datetime import date
from io import BytesIO
from uuid import uuid4
import pytest
from pydantic import ValidationError
from fastapi import HTTPException
from openpyxl import load_workbook
from task_schemas import DailyReportSaveRequest
from work_report_dinner import DinnerWrite,DailyReportDinner,read_dinner,save_dinner,statistics
from test_chat_participant_access import environment


@pytest.mark.parametrize('data',[
    {'eaten':True}, {'eaten':True,'start':'19:00','end':'18:30'},
    {'eaten':True,'start':'18:30','end':'18:30'},
    {'eaten':True,'start':'24:00','end':'24:30'},
    {'eaten':True,'start':'18:30:00','end':'19:00'}, {'eaten':'true'},
])
def test_dinner_invalid_fields(data):
    with pytest.raises(ValidationError):DinnerWrite(**data)


def test_dinner_minutes_server_computed_and_no_eating_clears_times():
    dinner=DinnerWrite(eaten=True,start='18:40',end='19:15',minutes=999)
    assert dinner.minutes==35
    dinner=DinnerWrite(eaten=False,start='18:40',end='19:15')
    assert dinner.start is dinner.end is None and dinner.minutes==0


def test_save_amend_history_and_export_keep_work_totals_separate(environment,monkeypatch):
    import task_service as service
    from task_models import DailyReport
    from work_report_collaboration import revision_history
    db,(owner,_,_)=environment
    row=DailyReport(id=uuid4(),user_id=owner.id,report_date=date(2026,11,24),status='draft')
    db.add(row);db.commit()
    monkeypatch.setattr(service,'derive_daily_report_items',lambda *a:[])
    saved=service.save_daily_report(db,owner,row.report_date,DailyReportSaveRequest(items=[],dinner=DinnerWrite(eaten=True,start='18:30',end='19:00')))
    assert service.serialize_report(saved)['dinner']['minutes']==30
    service.save_daily_report(db,owner,row.report_date,DailyReportSaveRequest(items=[]))
    assert read_dinner(db,row.id)['minutes']==30  # 旧调用省略不能擦除。
    service.save_daily_report(db,owner,row.report_date,DailyReportSaveRequest(items=[],dinner=DinnerWrite(eaten=True,start='18:30',end='19:00')),finalize=True)
    saved=service.save_daily_report(db,owner,row.report_date,DailyReportSaveRequest(dinner=DinnerWrite(eaten=True,start='18:30',end='19:10')),finalize=True,amend=True)
    assert sum(item.duration_minutes for item in saved.items)==0
    history=revision_history(db,owner,row.id)
    assert history[0]['before']['dinner']['minutes']==30
    assert history[0]['after']['dinner']['minutes']==40
    book=load_workbook(BytesIO(service.report_to_xlsx(saved)))
    assert book['晚餐记录'].cell(2,4).value==40 and book['晚餐记录'].cell(2,5).value==1
    with pytest.raises(ValueError,match='修改机会已使用'):
        service.save_daily_report(db,owner,row.report_date,DailyReportSaveRequest(dinner=DinnerWrite(eaten=False)),finalize=True,amend=True)


def test_admin_week_month_counts_permissions_pagination_and_missing(environment):
    from task_models import DailyReport
    from models import AppUser
    db,(admin,person,outsider)=environment
    admin.department='行政与财务部';person.department='IT部';db.commit()
    def report(day,value=None,status='finalized'):
        row=DailyReport(id=uuid4(),user_id=person.id,report_date=day,status=status)
        db.add(row);db.flush()
        if value is not None:save_dinner(db,row.id,DinnerWrite(**value))
        return row
    report(date(2026,11,23),{'eaten':True,'start':'18:30','end':'19:00'})
    report(date(2026,11,24),{'eaten':True,'start':'18:30','end':'19:10'})
    report(date(2026,11,25),{'eaten':False})
    report(date(2026,11,26))  # 历史未填写。
    report(date(2026,11,27),{'eaten':True,'start':'18:00','end':'20:00'},'draft')
    report(date(2026,11,16),{'eaten':True,'start':'18:00','end':'18:20'})
    db.commit()
    result=statistics(db,admin,date(2026,11,24),'week',sender_id=person.id)
    row=result['items'][0]
    assert result['total']==1 and row['eaten_days']==2 and row['dinner_minutes']==70
    assert row['missing_count']==1 and len(row['days'])==4
    row=statistics(db,admin,date(2026,11,24),'month',sender_id=person.id)['items'][0]
    assert row['eaten_days']==3 and row['dinner_minutes']==90
    assert statistics(db,admin,date(2026,11,24),'month',keyword='不存在')['total']==0
    assert statistics(db,admin,date(2026,11,24),'month',sender_id=person.id,page=2,page_size=1)['items']==[]
    with pytest.raises(HTTPException) as error:statistics(db,outsider,date(2026,11,24),'week')
    assert error.value.status_code==403
    save_dinner(db,db.query(DailyReport).filter_by(user_id=person.id,report_date=date(2026,11,24)).one().id,DinnerWrite(eaten=False));db.commit()
    assert statistics(db,admin,date(2026,11,24),'week',sender_id=person.id)['items'][0]['eaten_days']==1


def test_migration_creates_only_dinner_table_and_is_idempotent(environment):
    from sqlalchemy import inspect
    from tools.apply_work_report_dinner_migration import apply_migration
    db,_=environment
    DailyReportDinner.__table__.drop(db.connection())
    before=set(inspect(db.connection()).get_table_names())
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())-before=={'daily_report_dinner'}
