"""模型与 Agent 任务附加信息；其余协作能力复用技术任务。"""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, JSON, Uuid, inspect
from sqlalchemy.orm import mapped_column
from models import Base
from typing import Literal

NAMES = ('模型研究与测试','模型研究','模型测试','Agent研究与测试','Agent研究','Agent测试')

class ResearchModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    vendor: str = Field(default='', max_length=300)
    subject_name: str = Field(default='', max_length=300)
    parameters: str = Field(default='', max_length=10000)
    description: str = Field(default='', max_length=30000)

class ResearchInfo(ResearchModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    category: Literal['research', 'other'] = 'research'
    vendor: str = Field(default='', max_length=300)
    subject_name: str = Field(default='', max_length=300)
    parameters: str = Field(default='', max_length=10000)
    description: str = Field(default='', max_length=30000)
    subtask: str = Field(default='', max_length=300)
    task_type: str = Field(default='', max_length=300)
    test_environment: str = Field(default='', max_length=30000)
    test_notes: str = Field(default='', max_length=30000)
    models: list[ResearchModel] | None = Field(default=None, max_length=100)

class ResearchTask(Base):
    __tablename__ = 'technical_research_task'
    task_id = mapped_column(Uuid, ForeignKey('technical_development_task.id'), primary_key=True)
    info = mapped_column(JSON, nullable=False, default=dict)

def ready(db): return inspect(db.connection()).has_table(ResearchTask.__tablename__)

def snapshots(db):
    return {row.task_id:dict(row.info) for row in db.query(ResearchTask)} if ready(db) else {}

def is_research(db, task_id):
    return bool(task_id and ready(db) and db.get(ResearchTask,task_id))

def prefix(db, task_id): return 'TT' if is_research(db,task_id) else 'DT'

def category(db, task_id):
    row = db.get(ResearchTask, task_id) if task_id and ready(db) else None
    return row.info.get('category', 'research') if row else 'development'

def validate_parent(db,parent_id,research):
    scope = ('research' if research else 'development') if isinstance(research, bool) else research
    if parent_id and category(db,parent_id)!=scope:
        raise HTTPException(422,'不同选项卡的任务不能混合调整层级或互换位置')

def save(db,task_id,name,value):
    if value is None: return
    if not ready(db): raise HTTPException(503,'模型与Agent数据表尚未初始化')
    info=value.model_dump() if isinstance(value,ResearchInfo) else ResearchInfo(**value).model_dump()
    row=db.get(ResearchTask,task_id)
    if row and info.get('models') is None and isinstance(row.info.get('models'),list):
        info['models']=[dict(item) for item in row.info['models']]
        if info['models']:
            for field in ('vendor','subject_name','parameters','description'): info['models'][0][field]=info[field]
    if row and row.info.get('category','research') != info['category']: raise HTTPException(422,'不能更改任务所属选项卡')
    if info['category']=='research':
        from technical_development import DevelopmentTask
        task=db.get(DevelopmentTask,task_id)
        parent=db.get(ResearchTask,task.parent_id) if task and task.parent_id else None
        inherited=(parent.info.get('task_type') or db.get(DevelopmentTask,task.parent_id).name) if parent else ''
        if name not in NAMES and not parent and not (row and row.info.get('task_type') in NAMES):
            raise HTTPException(422,'请选择模型或Agent任务类型')
        task_type=name if name in NAMES else info.get('task_type') or inherited or (row.info.get('task_type') if row else '')
        if task_type not in NAMES: raise HTTPException(422,'请选择模型或Agent任务类型')
        info['task_type']=task_type
    if info['category']=='research' and info['task_type'].startswith('Agent'): info['parameters']=''
    if info.get('models') is not None:
        if info['category']=='research' and info['task_type'].startswith('Agent'):
            for model in info['models']: model['parameters']=''
        first = info['models'][0] if info['models'] else {}
        for field in ('vendor','subject_name','parameters','description'): info[field]=first.get(field,'')
    if row: row.info=info
    else: db.add(ResearchTask(task_id=task_id,info=info))
    db.flush()

def inherit(db,source_id,target_id):
    if is_research(db,source_id):
        db.add(ResearchTask(task_id=target_id,info=dict(db.get(ResearchTask,source_id).info)));db.flush()
