"""只读延续来源：隔离SQLite，不访问业务数据库。"""
from datetime import date,datetime,timezone,timedelta
from uuid import uuid4
from test_chat_participant_access import environment


def test_latest_own_draft_and_explicit_empty_stop_carryover(environment):
    from editor_drafts import EditorDraft
    from work_report_unfinished import carryover_source
    db,users=environment[:2]
    owner,other=users[:2]
    def draft(user,day,tasks):
        return EditorDraft(user_id=user.id,namespace='work-report',draft_key=day,payload={'report_date':day,'unfinished_tasks':tasks},revision=1,updated_at=datetime.now(timezone(timedelta(hours=8))))
    db.add_all([draft(owner,'2026-12-12',[{'progress_content':'前一天'}]),draft(other,'2026-12-13',[{'progress_content':'他人任务'}])]);db.commit()
    before=db.query(EditorDraft).count()
    source=carryover_source(db,owner.id,date(2026,12,14))
    assert source['source_date']==date(2026,12,12)
    assert source['tasks'][0]['progress_content']=='前一天'
    assert db.query(EditorDraft).count()==before and not db.dirty and not db.new
    db.add(draft(owner,'2026-12-13',[]));db.commit()
    assert carryover_source(db,owner.id,date(2026,12,14))['tasks']==[]


def test_finalized_wins_over_stale_draft_and_future_is_excluded(environment):
    from editor_drafts import EditorDraft
    from task_models import DailyReport
    from work_report_unfinished import DailyReportUnfinished,carryover_source
    db,users=environment[:2];owner=users[0]
    report=DailyReport(id=uuid4(),user_id=owner.id,report_date=date(2026,12,13),status='finalized')
    db.add(report);db.flush()
    db.add(DailyReportUnfinished(report_id=report.id,tasks=[{'progress_content':'正式任务'}]))
    db.add_all([EditorDraft(user_id=owner.id,namespace='work-report',draft_key=day,payload={'report_date':day,'unfinished_tasks':[{'progress_content':'旧草稿'}]},revision=1,updated_at=datetime.now(timezone(timedelta(hours=8)))) for day in ['2026-12-13','2026-12-14','not-a-date']]);db.commit()
    assert carryover_source(db,owner.id,date(2026,12,14))=={'source_date':date(2026,12,13),'tasks':[{'progress_content':'正式任务'}]}
