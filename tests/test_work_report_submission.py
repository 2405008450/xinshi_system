"""提交次数及两次提交时刻均取实际记录；只使用隔离 SQLite。"""
from datetime import date,datetime
from uuid import uuid4
from tests.test_chat_participant_access import environment
from tests.test_work_report_access import report
from task_schemas import DailyReportSaveRequest
from task_models import DailyReportItem
from chat_time import BUSINESS_TIMEZONE
import task_service as service
from work_report_collaboration import ReportRevision


def test_draft_and_first_submission_time(environment):
    db,(user,_,_)=environment
    row=report(db,user,date(2026,12,2),'draft');row.finalized_at=None;db.commit()
    data=service.serialize_report(row)
    assert data['submission_count']==0 and data['submission_times']==[]
    row.status='finalized';row.finalized_at=datetime(2026,12,2,18,30);db.commit()
    data=service.serialize_report(row)
    assert data['submission_count']==1
    assert data['submission_times']==['2026-12-02T18:30:00+08:00']


def test_amendment_keeps_both_actual_submission_times_in_api_and_snapshot(environment,monkeypatch):
    db,(user,_,_)=environment
    row=report(db,user,date(2026,12,2));row.finalized_at=datetime(2026,12,2,18,30);db.commit()
    monkeypatch.setattr(service,'business_now',lambda:datetime(2026,12,2,19,45))
    monkeypatch.setattr(service,'DailyReportItem',lambda **values:DailyReportItem(id=uuid4(),**values))
    saved=service.save_daily_report(db,user,row.report_date,DailyReportSaveRequest(supplemental_note='第二次提交的修改'),finalize=True,amend=True)
    expected=['2026-12-02T18:30:00+08:00','2026-12-02T19:45:00+08:00']
    data=service.serialize_report(saved)
    assert data['submission_count']==2 and data['submission_times']==expected
    from task_schemas import DailyReportResponse
    api=DailyReportResponse.model_validate({**data,'generated_at':datetime(2026,12,2,18,30,tzinfo=BUSINESS_TIMEZONE)}).model_dump(mode='json')
    assert api['submission_count']==2 and api['submission_times']==expected
    revision=db.query(ReportRevision).filter_by(report_id=row.id).one()
    assert revision.before_data['submission_count']==1 and revision.after_data['submission_count']==2
    assert revision.after_data['submission_times']==expected


def test_missing_historical_time_is_not_invented(environment):
    db,(user,_,_)=environment
    row=report(db,user,date(2026,12,1));row.finalized_at=datetime(2026,12,2,9);db.commit()
    db.add(ReportRevision(id=uuid4(),report_id=row.id,created_by=user.id,before_data={},after_data={'finalized_at':'2026-12-02T09:00:00+08:00'}));db.commit()
    data=service.serialize_report(row)
    assert data['submission_count']==2 and data['submission_times']==[None,'2026-12-02T09:00:00+08:00']
