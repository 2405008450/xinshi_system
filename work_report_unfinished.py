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
