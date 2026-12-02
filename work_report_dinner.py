"""报告晚餐记录及行政统计，与打卡的固定晚餐抵扣分别保存。"""
from collections import defaultdict
from datetime import time
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Uuid, inspect
from sqlalchemy.orm import mapped_column
from fastapi import HTTPException
from models import Base


class DinnerWrite(BaseModel):
    eaten: bool = Field(strict=True)
    start: str | None = None
    end: str | None = None

    @model_validator(mode='after')
    def validate_times(self):
        import re
        if not self.eaten:
            self.start = self.end = None
            return self
        if not all(isinstance(value,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',value) for value in (self.start,self.end)):
            raise ValueError('请填写晚餐开始和结束时间（HH:mm）')
        if self.end <= self.start:
            raise ValueError('晚餐结束时间须晚于开始时间，时间归属所选报告日期')
        return self

    @property
    def minutes(self):
        if not self.eaten:return 0
        a,b=time.fromisoformat(self.start),time.fromisoformat(self.end)
        return (b.hour-a.hour)*60+b.minute-a.minute


class DailyReportDinner(Base):
    __tablename__='daily_report_dinner'
    __table_args__=(CheckConstraint('minutes >= 0 AND minutes < 1440',name='ck_report_dinner_minutes'),)
    report_id=mapped_column(Uuid,ForeignKey('daily_report.id',ondelete='CASCADE'),primary_key=True)
    eaten=mapped_column(Boolean,nullable=False)
    start=mapped_column(String(5))
    end=mapped_column(String(5))
    minutes=mapped_column(Integer,nullable=False)


def ready(db):
    return bool(db and inspect(db.connection()).has_table(DailyReportDinner.__tablename__))


def read_dinner(db,report_id):
    row=db.get(DailyReportDinner,report_id) if ready(db) else None
    return {'eaten':row.eaten,'start':row.start,'end':row.end,'minutes':row.minutes} if row else None


def save_dinner(db,report_id,value):
    if value is None:return
    if not ready(db):raise ValueError('晚餐记录存储尚未初始化，当前草稿仍保留，请联系管理员')
    row=db.get(DailyReportDinner,report_id)
    if row is None:
        row=DailyReportDinner(report_id=report_id);db.add(row)
    row.eaten,row.start,row.end,row.minutes=value.eaten,value.start,value.end,value.minutes
    db.flush()


def statistics(db,user,anchor,period,department_id=None,keyword=None,sender_id=None,page=1,page_size=20):
    from hr_access import require_hr
    require_hr(db,user)
    if period not in ('week','month'):raise HTTPException(422,'请选择每周或每月统计')
    if not ready(db):raise HTTPException(503,'晚餐记录存储尚未初始化')
    from work_report_calendar import period_bounds
    from work_report_access import active_people,filter_people_ids
    from task_models import DailyReport
    from department_service import alias_map
    start,end=period_bounds(anchor,period)
    from models import AppUser
    ids=filter_people_ids(db,{uid for uid, in active_people(db).with_entities(AppUser.id)},department_id,keyword)
    if sender_id:ids.intersection_update({sender_id})
    people=active_people(db).filter(AppUser.id.in_(ids))
    total=people.count()
    from work_report_ordering import person_order
    people=people.order_by(*person_order(db)).offset((page-1)*page_size).limit(page_size).all()
    records=db.query(DailyReport,DailyReportDinner).outerjoin(DailyReportDinner,DailyReportDinner.report_id==DailyReport.id).filter(
        DailyReport.user_id.in_([p.id for p in people]),DailyReport.status=='finalized',DailyReport.report_date.between(start,end)
    ).order_by(DailyReport.report_date).all()
    by_person=defaultdict(list)
    for report,dinner in records:
        by_person[report.user_id].append({'date':report.report_date,'report_id':report.id,'eaten':dinner.eaten if dinner else None,'start':dinner.start if dinner else None,'end':dinner.end if dinner else None,'minutes':dinner.minutes if dinner else None})
    aliases=alias_map(db)
    return {'date_from':start,'date_to':end,'period':period,'total':total,'items':[
        {'id':p.id,'name':p.full_name or p.username,'department_name':aliases.get((p.department or '').strip(),(p.department or '').strip()) or '未分配部门',
         'dinner_minutes':sum(d['minutes'] or 0 for d in by_person[p.id]),
         'eaten_days':sum(d['eaten'] is True for d in by_person[p.id]),
         'missing_count':sum(d['eaten'] is None for d in by_person[p.id]),'days':by_person[p.id]} for p in people
    ],'basis':'按报告归属日期汇总已确认报告；每周为周一至周日，每月为自然月。历史未记录不视为未用餐。实际用餐时间与打卡中的晚餐抵扣分别列示，避免重复扣除。'}
