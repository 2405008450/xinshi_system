"""每次技术进度更新的测试情况快照，沿用原进度权限和事务。"""
import copy
import re
from uuid import UUID
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import ForeignKey, JSON, Uuid, inspect
from sqlalchemy.orm import mapped_column
from models import Base

class TestProjectResult(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    model_name:str=Field(default='',max_length=300)
    vendor:str=Field(default='',max_length=300)
    parameters:str=Field(default='',max_length=10000)
    description:str=Field(default='',max_length=30000)
    test_project:str=Field(default='',max_length=1000)
    performance:dict|None=None

    @field_validator('performance')
    @classmethod
    def validate_performance(cls,value):
        if value is None:return None
        from annotation_notice_schemas import validate_tiptap_document
        checked=copy.deepcopy(value)
        def visit(node,depth=0):
            if depth>30:raise ValueError('测试表现内容层级过多')
            if not isinstance(node,dict):raise ValueError('测试表现格式无效')
            marks=[]
            if not isinstance(node.get('marks',[]),list):raise ValueError('测试表现文字格式无效')
            for mark in node.get('marks',[]):
                if isinstance(mark,dict) and mark.get('type') in ('underline','highlight'):
                    attrs=mark.get('attrs') or {}
                    if not isinstance(attrs,dict) or set(attrs)-{'color'} or not re.fullmatch(r'#[0-9a-fA-F]{6}',str(attrs.get('color') or '#fff59d')):raise ValueError('文字颜色格式无效')
                else:marks.append(mark)
            if 'marks' in node:node['marks']=marks
            if not isinstance(node.get('content',[]),list):raise ValueError('测试表现内容格式无效')
            for child in node.get('content',[]):visit(child,depth+1)
        visit(checked)
        validate_tiptap_document(checked)
        return value

class ProgressTestDetails(Base):
    __tablename__='technical_progress_test_details'
    progress_id=mapped_column(Uuid,ForeignKey('technical_development_progress.id'),primary_key=True)
    rows=mapped_column(JSON,nullable=False,default=list)

def ready(db):return inspect(db.connection()).has_table(ProgressTestDetails.__tablename__)

def save(db,progress_id,rows):
    if not rows:return
    if not ready(db):raise HTTPException(503,'技术进度测试情况表尚未初始化')
    values=[row.model_dump() for row in rows]
    db.add(ProgressTestDetails(progress_id=progress_id,rows=values))
    from editor_screenshot_service import valid_references,promote_business_references
    refs=valid_references(values)
    if refs:promote_business_references(db,refs)

def snapshots(db,ids):
    if not ids or not ready(db):return {}
    return {str(row.progress_id):row.rows for row in db.query(ProgressTestDetails).filter(ProgressTestDetails.progress_id.in_([UUID(str(uid)) for uid in ids]))}
