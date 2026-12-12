"""非中英笔译研究：方向范围条件及项目情况分析。"""
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Integer, Text, Uuid, DateTime, CheckConstraint, exists, or_, select, func, literal
from sqlalchemy.orm import Session

from annotation_progress_time import business_now
from business_time import business_iso
from database import get_db
from models import Base, TranslationProject, TranslationSubOrder, AppUser
from routers.auth import get_current_user, require_module_access, require_any_permission

# 仅按箭头两边的完整语种判断，不能把“中非语”“印度英语”等包含字样的语种误认成中英。
CHINESE = r'^(中文|汉语|普通话|简中|繁中|中|简体中文|繁体中文|zh([-_][a-z0-9]+)*)([（(].*[）)])?$'
ENGLISH = r'^(英语|英文|英|美英|英英|美式英语|英式英语|english|en([-_][a-z0-9]+)*)([（(].*[）)])?$'


def has_non_chinese_english_direction(value):
    for pair in re.split(r'[；;,，、\n]+', str(value or '')):
        parts = re.split(r'\s*(?:→|->|=>|—+|–+)\s*', pair.strip())
        if len(parts) != 2 or not all(parts):
            continue
        a, b = (part.strip().lower() for part in parts)
        if not ((re.fullmatch(CHINESE, a) and re.fullmatch(ENGLISH, b)) or
                (re.fullmatch(ENGLISH, a) and re.fullmatch(CHINESE, b))):
            return True
    return False


def non_chinese_english_condition(column, dialect):
    if dialect != 'postgresql':
        # 隔离 SQLite 回归通过只读函数运行同一判断。
        return func.translation_non_zh_en(column) == 1
    pairs = func.regexp_split_to_table(func.coalesce(column, ''), '[；;,，、\n]+').table_valued('value').render_derived(name='research_pair')
    normalized = func.regexp_replace(pairs.c.value, '(->|=>|—+|–+)', '→', 'g')
    left = func.lower(func.trim(func.split_part(normalized, '→', 1)))
    right = func.lower(func.trim(func.split_part(normalized, '→', 2)))
    zh_en = or_(left.op('~')(CHINESE) & right.op('~')(ENGLISH), left.op('~')(ENGLISH) & right.op('~')(CHINESE))
    return exists(select(literal(1)).select_from(pairs).where(
        normalized.contains('→'), left != '', right != '', func.split_part(normalized, '→', 3) == '', ~zh_en))


def research_project_condition(db):
    dialect = db.get_bind().dialect.name
    child = exists(select(literal(1)).select_from(TranslationSubOrder).where(
        TranslationSubOrder.parent_project_id == TranslationProject.id,
        non_chinese_english_condition(TranslationSubOrder.language_pair, dialect)))
    return or_(non_chinese_english_condition(TranslationProject.language_pair, dialect), child)


class TranslationProjectResearch(Base):
    __tablename__ = 'translation_project_research'
    __table_args__ = (CheckConstraint('rating BETWEEN 1 AND 10', name='ck_translation_research_rating'),)
    project_id = Column(Uuid, primary_key=True)
    rating = Column(Integer, nullable=False)
    analysis = Column(Text, nullable=False, default='')
    revision = Column(Integer, nullable=False, default=1)
    updated_by = Column(Uuid, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now)


class ResearchWrite(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rating: int = Field(ge=1, le=10, strict=True)
    analysis: str = Field(default='', max_length=50000)
    revision: int = Field(ge=0, strict=True)


def project(db, project_id, lock=False):
    query = db.query(TranslationProject).filter(TranslationProject.id == project_id, TranslationProject.annotation_migrated_at.is_(None))
    if lock:
        query = query.with_for_update()
    row = query.first()
    if not row:
        raise HTTPException(404, '笔译项目不存在')
    return row


def suborder(db, order_id, lock=False):
    query = db.query(TranslationSubOrder).join(
        TranslationProject, TranslationProject.id == TranslationSubOrder.parent_project_id,
    ).filter(TranslationSubOrder.id == order_id, TranslationProject.annotation_migrated_at.is_(None))
    if lock:
        query = query.with_for_update(of=TranslationSubOrder)
    row = query.first()
    if not row:
        raise HTTPException(404, '笔译子订单不存在')
    return row


def response(row):
    if not row:
        return dict(rating=None, analysis='', revision=0, updated_at=None)
    return dict(rating=row.rating, analysis=row.analysis, revision=row.revision,
                updated_by=row.updated_by, updated_at=business_iso(row.updated_at))


router = APIRouter(prefix='/projects/translation', tags=['translation_research'])


@router.get('/{project_id}/research', dependencies=[Depends(require_module_access('projects:read', 'projects:write'))])
def read_research(project_id: UUID, db: Session = Depends(get_db)):
    project(db, project_id)
    return response(db.get(TranslationProjectResearch, project_id))


@router.put('/{project_id}/research', dependencies=[Depends(require_any_permission('projects:write'))])
def save_research(project_id: UUID, payload: ResearchWrite, db: Session = Depends(get_db), current_user: AppUser = Depends(get_current_user)):
    project(db, project_id, lock=True)
    return save_analysis(project_id, payload, db, current_user)


def save_analysis(project_id, payload, db, current_user):
    row = db.get(TranslationProjectResearch, project_id)
    if payload.revision != (row.revision if row else 0):
        raise HTTPException(409, '情况分析已被其他人修改，请重新打开后核对再保存')
    if not row:
        row = TranslationProjectResearch(project_id=project_id)
        db.add(row)
    row.rating = payload.rating
    row.analysis = payload.analysis
    row.revision = payload.revision + 1
    row.updated_by = current_user.id
    row.updated_at = business_now()
    db.commit()
    return response(row)


@router.get('/sub-orders/{order_id}/research', dependencies=[Depends(require_module_access('projects:read', 'projects:write'))])
def read_suborder_research(order_id: UUID, db: Session = Depends(get_db)):
    suborder(db, order_id)
    return response(db.get(TranslationProjectResearch, order_id))


@router.put('/sub-orders/{order_id}/research', dependencies=[Depends(require_any_permission('projects:write'))])
def save_suborder_research(order_id: UUID, payload: ResearchWrite, db: Session = Depends(get_db), current_user: AppUser = Depends(get_current_user)):
    suborder(db, order_id, lock=True)
    return save_analysis(order_id, payload, db, current_user)
