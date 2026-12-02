"""口译需求发布文案及上海三次/深圳一次的幂等轮换。"""
import re
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import Column, String, Integer, DateTime, Uuid, CheckConstraint, func, inspect, text
from sqlalchemy.orm import Session
from models import Base
from database import get_db
from annotation_progress_time import business_now
from interpretation_models import InterpretationLanguage
from interpretation_schemas import InterpretationNamePreviewRequest
from interpretation_service import format_interpretation_date_ranges
from interpretation_location_summary import interpretation_cities
from routers.auth import require_permission

class InterpretationDemandReleaseOffice(Base):
    __tablename__ = 'interpretation_demand_release_office'
    __table_args__ = (CheckConstraint("office IN ('上海','深圳')", name='ck_interpretation_demand_release_office'),)
    request_key = Column(Uuid, primary_key=True)
    sequence = Column(Integer, nullable=False, unique=True)
    office = Column(String(10), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)

class DemandReleaseRequest(InterpretationNamePreviewRequest):
    request_key: UUID
    project_name: str = Field(min_length=1, max_length=1000)
    interpretation_domain: str = Field(min_length=1, max_length=10000)
    task_description: str = Field(min_length=1, max_length=10000)

    @field_validator('project_name','interpretation_domain','task_description')
    @classmethod
    def required_text(cls, value):
        if not value.strip():raise ValueError('请填写项目名称、领域/行业/产品和工作内容')
        return value.strip()


def choose_office(db, request_key, locations):
    location = ' '.join(locations)
    if '深圳' in location:return '深圳'
    if '上海' in location:return '上海'
    if not inspect(db.connection()).has_table(InterpretationDemandReleaseOffice.__tablename__):
        raise HTTPException(503, '需求发布公司轮换表尚未初始化')
    if db.bind.dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(261125041)'))
    prior = db.get(InterpretationDemandReleaseOffice, request_key)
    if prior:return prior.office
    sequence = (db.query(func.max(InterpretationDemandReleaseOffice.sequence)).scalar() or 0) + 1
    office = '深圳' if sequence % 4 == 0 else '上海'
    db.add(InterpretationDemandReleaseOffice(request_key=request_key, sequence=sequence, office=office))
    db.flush()
    return office


def title_without_date(payload):
    name = payload.project_name.strip()
    prefix = format_interpretation_date_ranges(payload.time_ranges)
    if prefix and name.startswith(prefix):return name[len(prefix):].lstrip(' -—；:：')
    # 兼容手工填写的中文/数字日期前缀，保留名称中的其他数字和地点。
    date = r'(?:\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}(?:\s*[-—至]\s*\d{1,2})?\s*日|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})'
    return re.sub(r'^\s*'+date+r'(?:\s*[（(](?:上午|下午|全天|晚上|早上)[）)])?\s*[-—:：]?\s*', '', name).strip() or name


def build_release(payload, directions, office, lines=None):
    count = sum(item.required_count or 0 for item in payload.language_directions)
    cities = interpretation_cities(payload)
    city = '、'.join(cities) or 'XXXX'
    languages = '；'.join(directions)
    staffing = ('语言与人数：'+'；'.join(f'{label}方向，{item.required_count}人' for label,item in zip(directions,payload.language_directions))
                if len(payload.language_directions)>1 else f'需求人数：{count}人\n项目语言：{languages}')
    company = f'信实{office}翻译公司'
    from annotation_progress_time import business_datetime
    times=[]
    for period in payload.time_ranges:
        start,end=business_datetime(period.scheduled_start),business_datetime(period.scheduled_end)
        times.append(start.strftime('%Y年%m月%d日 %H:%M')+'—'+end.strftime('%H:%M' if start.date()==end.date() else '%Y年%m月%d日 %H:%M'))
    from interpretation_release_format import DEFAULT_ROWS, render_release
    multiple = len(payload.language_directions) > 1
    values = {
        '项目标题': title_without_date(payload), '完整项目名称': payload.project_name,
        '公司名称': company, '项目语言': languages,
        '需求人数行': '' if multiple else f'需求人数：{count}人',
        '项目语言行': '' if multiple else f'项目语言：{languages}',
        '多方向人数行': staffing if multiple else '',
        '项目时间': '；'.join(times), '项目地点': city,
        '领域行业产品': payload.interpretation_domain, '工作内容': payload.task_description,
    }
    return render_release(DEFAULT_ROWS if lines is None else lines, values)

router = APIRouter(prefix='/projects/interpretation-demand-release', tags=['interpretation-demand-release'])

@router.post('', dependencies=[Depends(require_permission('projects:write'))])
def generate(payload: DemandReleaseRequest, db: Session = Depends(get_db)):
    if not payload.locations or not payload.time_ranges or not payload.language_directions:
        raise HTTPException(422,'请先填写项目时间、项目地点和口译方向')
    if not interpretation_cities(payload):
        raise HTTPException(422,'请填写项目地点的城市')
    ids = {language for direction in payload.language_directions for language in direction.language_ids}
    catalog = {row.id:row.label for row in db.query(InterpretationLanguage).filter(InterpretationLanguage.id.in_(ids)).all()}
    if ids - catalog.keys():raise HTTPException(422,'所选口译语种不存在')
    if any(not direction.required_count for direction in payload.language_directions):
        raise HTTPException(422,'请填写各口译方向的需求人数')
    directions = [' ↔ '.join(catalog[language] for language in direction.language_ids) for direction in payload.language_directions]
    office = choose_office(db,payload.request_key,payload.locations)
    from interpretation_release_format import saved_lines
    content = build_release(payload,directions,office,saved_lines(db))
    db.commit()
    return {'content':content,'office':office}
