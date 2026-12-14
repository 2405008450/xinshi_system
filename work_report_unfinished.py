"""未完成任务独立于实际工作明细，预计耗时不参与工作量及工时汇总。"""
from sqlalchemy import ForeignKey, Uuid, inspect
from sqlalchemy.orm import mapped_column
from sqlalchemy.types import JSON
from sqlalchemy.dialects.postgresql import JSONB
from models import Base

ESTIMATES=['10分钟内','10-30分钟','30-60分钟','1-1.5小时','1.5-2小时','2-3小时','3-5小时','5-7小时','7-10小时','10-20小时','20小时以上']

class DailyReportUnfinished(Base):
    __tablename__='daily_report_unfinished'
    report_id=mapped_column(Uuid,ForeignKey('daily_report.id',ondelete='CASCADE'),primary_key=True)
    tasks=mapped_column(JSON().with_variant(JSONB(),'postgresql'),nullable=False,default=list)

def ready(db):
    return bool(db and inspect(db.connection()).has_table(DailyReportUnfinished.__tablename__))

def read_tasks(db,report_id):
    if not ready(db):return []
    row=db.get(DailyReportUnfinished,report_id)
    return row.tasks if row else []


def carryover_source(db,user_id,target_date):
    """只读本人此前最近一份报告/草稿。明确清空的最近记录阻止更早任务复活。"""
    from datetime import date
    from editor_drafts import EditorDraft
    from task_models import DailyReport
    report=db.query(DailyReport).filter(DailyReport.user_id==user_id,DailyReport.report_date<target_date).order_by(DailyReport.report_date.desc()).first()
    report_date=report.report_date if report else None
    drafts=db.query(EditorDraft).filter(EditorDraft.user_id==user_id,EditorDraft.namespace=='work-report',EditorDraft.draft_key<target_date.isoformat(),EditorDraft.payload.isnot(None))
    if report_date:
        drafts=drafts.filter(EditorDraft.draft_key>=report_date.isoformat())
    for draft in drafts.order_by(EditorDraft.draft_key.desc()):
        try:
            day=date.fromisoformat(draft.draft_key)
        except ValueError:
            continue
        payload=draft.payload
        if day>=target_date or not isinstance(payload,dict) or payload.get('report_date')!=day.isoformat() or not isinstance(payload.get('unfinished_tasks'),list):
            continue
        # 已确认报告优先于遗留草稿，不把未提交的修订提前带入下一天。
        if report and day==report_date and report.status=='finalized':
            break
        return {'source_date':day,'tasks':payload['unfinished_tasks']}
    return {'source_date':report_date,'tasks':read_tasks(db,report.id) if report else []}

def save_tasks(db,report_id,tasks):
    if tasks is None:return
    if not ready(db):
        if tasks:raise ValueError('未完成任务存储尚未初始化，请联系管理员；当前草稿仍保留')
        return
    values=[task.model_dump(mode='json') for task in tasks]
    row=db.get(DailyReportUnfinished,report_id)
    if row:row.tasks=values
    elif values:db.add(DailyReportUnfinished(report_id=report_id,tasks=values))
    db.flush()
