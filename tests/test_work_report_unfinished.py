"""隔离 SQLite：未完成任务持久化、校验、独立统计与可重复迁移。"""
from datetime import date
from uuid import uuid4
from io import BytesIO
import pytest
from pydantic import ValidationError
from openpyxl import load_workbook
from work_report_unfinished import DailyReportUnfinished,read_tasks
from task_schemas import DailyReportSaveRequest,UnfinishedDailyReportTask
from test_chat_participant_access import environment

def pending(**metadata):
    return UnfinishedDailyReportTask(task_type='非项目工作',progress_content='待核对资料',display_metadata={'report_types':['非项目工作::行政工作'],'estimated_duration':'10-30分钟',**metadata})

def test_pending_schema_has_no_actual_quantity_or_duration():
    item=pending(quantity=5,quantity_unit='页',lunch_overtime=True)
    assert 'quantity' not in item.display_metadata
    assert 'quantity_unit' not in item.display_metadata
    assert 'lunch_overtime' not in item.display_metadata
    with pytest.raises(ValidationError):pending(estimated_duration='8小时')
    with pytest.raises(ValidationError):pending(report_types=['笔译项目'])

def test_pending_saved_separately_and_exported_without_actual_time(environment,monkeypatch):
    import task_service as service
    from task_models import DailyReport,DailyReportItem
    from task_schemas import DailyReportItemInput
    db,(owner,_,_)=environment
    report=DailyReport(id=uuid4(),user_id=owner.id,report_date=date(2026,11,29),status='draft')
    db.add(report);db.commit()
    monkeypatch.setattr(service,'derive_daily_report_items',lambda *a:[])
    original=DailyReportItem
    monkeypatch.setattr(service,'DailyReportItem',lambda **kw:original(id=uuid4(),**kw))
    actual=DailyReportItemInput(source_type='manual',task_type='非项目工作',task_name='',progress_content='已完成工作',duration_minutes=20,display_metadata={'report_types':['非项目工作::行政工作'],'quantity':1,'quantity_unit':'次'})
    saved=service.save_daily_report(db,owner,report.report_date,DailyReportSaveRequest(items=[actual],unfinished_tasks=[pending()]))
    result=service.serialize_report(saved)
    assert len(result['items'])==1 and sum(i['duration_minutes'] for i in result['items'])==20
    assert result['unfinished_tasks'][0]['display_metadata']['estimated_duration']=='10-30分钟'
    assert db.get(DailyReportUnfinished,saved.id)
    book=load_workbook(BytesIO(service.report_to_xlsx(saved)))
    assert book['未完成任务'].cell(2,6).value=='10-30分钟'
    # Omitted field preserves pending work for older callers; explicit [] clears it.
    service.save_daily_report(db,owner,report.report_date,DailyReportSaveRequest(items=[actual]))
    assert len(read_tasks(db,saved.id))==1
    service.save_daily_report(db,owner,report.report_date,DailyReportSaveRequest(items=[actual],unfinished_tasks=[]))
    assert read_tasks(db,saved.id)==[]

def test_only_unfinished_change_uses_one_amendment_and_keeps_history(environment,monkeypatch):
    import task_service as service
    from task_models import DailyReport
    from work_report_collaboration import revision_history
    db,(owner,_,_)=environment
    report=DailyReport(id=uuid4(),user_id=owner.id,report_date=date(2026,11,28),status='draft')
    db.add(report);db.commit()
    monkeypatch.setattr(service,'derive_daily_report_items',lambda *a:[])
    service.save_daily_report(db,owner,report.report_date,DailyReportSaveRequest(items=[],unfinished_tasks=[pending()],dinner={'eaten':False}),finalize=True)
    service.save_daily_report(db,owner,report.report_date,DailyReportSaveRequest(unfinished_tasks=[pending(estimated_duration='1-1.5小时')],dinner={'eaten':False}),finalize=True,amend=True)
    history=revision_history(db,owner,report.id)
    assert history[0]['before']['unfinished_tasks'][0]['display_metadata']['estimated_duration']=='10-30分钟'
    assert history[0]['after']['unfinished_tasks'][0]['display_metadata']['estimated_duration']=='1-1.5小时'
    assert history[0]['before']['items']==history[0]['after']['items']==[]

def test_migration_only_creates_new_table_and_is_repeatable(environment):
    from tools.apply_work_report_unfinished_migration import apply_migration
    from sqlalchemy import inspect
    db,_=environment
    before=set(inspect(db.connection()).get_table_names())
    apply_migration(db.connection());apply_migration(db.connection())
    assert set(inspect(db.connection()).get_table_names())==before
