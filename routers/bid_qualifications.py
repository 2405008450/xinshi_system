"""招投标所需资质。"""
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, Uuid, func, or_
from sqlalchemy.orm import Mapped, Session, aliased, mapped_column

from business_time import business_now
from database import get_db
from models import AppUser, Base
from routers.auth import require_module_access
from search_matching import keyword_any, search_terms


class BidQualification(Base):
    __tablename__ = "bid_qualification"
    __table_args__ = (
        CheckConstraint("scenario IN ('翻译','翻译技术','通用技术','AI技术','其他')", name="ck_bid_qualification_scenario"),
        Index("ix_bid_qualification_created", "filled_on", "id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200))
    scenario: Mapped[str] = mapped_column(String(20))
    custom_scenario: Mapped[str | None] = mapped_column(String(100))
    arranger_id: Mapped[UUID | None] = mapped_column(ForeignKey("app_user.id"))
    implementer_id: Mapped[UUID | None] = mapped_column(ForeignKey("app_user.id"))
    planned_on: Mapped[date | None] = mapped_column(Date)
    completed_on: Mapped[date | None] = mapped_column(Date)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("app_user.id"))
    filled_on: Mapped[date] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, default=1)


class BidQualificationDetail(Base):
    __tablename__ = 'bid_qualification_detail'
    qualification_id: Mapped[UUID] = mapped_column(ForeignKey('bid_qualification.id', ondelete='CASCADE'), primary_key=True)
    details: Mapped[str] = mapped_column(Text, default='')


class BidQualificationImplementer(Base):
    __tablename__ = 'bid_qualification_implementer'
    qualification_id: Mapped[UUID] = mapped_column(ForeignKey('bid_qualification.id', ondelete='CASCADE'), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('app_user.id'), primary_key=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)


class QualificationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    scenario: Literal["翻译", "翻译技术", "通用技术", "AI技术", "其他"]
    custom_scenario: str | None = Field(None, max_length=100)
    arranger_id: UUID | None = None
    implementer_id: UUID | None = None
    implementer_ids: list[UUID] | None = Field(None, max_length=200)
    details: str | None = Field(None, max_length=100000)
    planned_on: date | None = None
    completed_on: date | None = None

    @model_validator(mode="after")
    def validate_scenario(self):
        if self.scenario == "其他":
            if not self.custom_scenario:
                raise ValueError("请填写自定义需求场景")
        else:
            self.custom_scenario = None
        return self


class QualificationEdit(QualificationInput):
    version: int = Field(ge=1)


access = require_module_access("projects:read", "projects:write")
router = APIRouter(prefix="/bid-qualifications", tags=["招投标所需资质"], dependencies=[Depends(access)])


@router.get("")
def list_qualifications(keyword: str = Query("", max_length=200), page: int = Query(1, ge=1),
                        size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    q = BidQualification
    query = db.query(q)
    columns = [q.name, q.scenario, q.custom_scenario]
    for role in ("arranger", "implementer", "creator"):
        user = aliased(AppUser)
        label = func.coalesce(func.nullif(user.full_name, ""), user.username)
        query = query.outerjoin(user, user.id == getattr(q, role + "_id")).add_columns(label.label(role))
        columns.extend([label, user.username])
    extra_user = aliased(AppUser)
    for term in search_terms(keyword):
        extra_match = db.query(BidQualificationImplementer.qualification_id).join(extra_user, extra_user.id == BidQualificationImplementer.user_id).filter(
            BidQualificationImplementer.qualification_id == q.id,
            keyword_any([extra_user.full_name, extra_user.username], term)).exists()
        query = query.filter(or_(keyword_any(columns, term), extra_match))
    total = query.count()
    rows = query.order_by(q.filled_on.desc(), q.id.desc()).offset((page - 1) * size).limit(size)
    items = [{**{c.name: getattr(row, c.name) for c in q.__table__.columns},
              "arranger": arranger, "implementer": implementer, "creator": creator}
             for row, arranger, implementer, creator in rows]
    ids = [item['id'] for item in items]
    details = {row.qualification_id: row.details for row in db.query(BidQualificationDetail).filter(BidQualificationDetail.qualification_id.in_(ids))} if ids else {}
    selected = {}
    if ids:
        for link, person in db.query(BidQualificationImplementer, AppUser).join(AppUser, AppUser.id == BidQualificationImplementer.user_id).filter(BidQualificationImplementer.qualification_id.in_(ids)).order_by(BidQualificationImplementer.sort_order):
            selected.setdefault(link.qualification_id, []).append({'id':person.id,'display_name':person.full_name or person.username})
    for item in items:
        people = selected.get(item['id'], [])
        if not people and item['implementer_id']:
            people = [{'id':item['implementer_id'],'display_name':item['implementer'] or '-'}]
        item.update(details=details.get(item['id'], ''), implementer_ids=[p['id'] for p in people], implementers=people)
        item['implementer'] = '、'.join(p['display_name'] for p in people) or None
    return {"items": items, "total": total}


def selected_people(payload):
    return list(dict.fromkeys(payload.implementer_ids if payload.implementer_ids is not None else ([payload.implementer_id] if payload.implementer_id else [])))


def validate_people(db, payload, existing=None):
    old = {existing.implementer_id} if existing else set()
    if existing:
        old.update(link.user_id for link in db.query(BidQualificationImplementer).filter_by(qualification_id=existing.id))
    ids = set(selected_people(payload)) - old
    if payload.arranger_id and payload.arranger_id != getattr(existing, 'arranger_id', None):
        ids.add(payload.arranger_id)
    if ids and db.query(AppUser.id).filter(AppUser.id.in_(ids), AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).count() != len(ids):
        raise HTTPException(422, '安排人或实施人不可用，请重新选择')


def save_extra(db, row, payload, creating=False):
    replace_people = creating or 'implementer_ids' in payload.model_fields_set or 'implementer_id' in payload.model_fields_set
    if not creating and payload.implementer_ids is None and payload.implementer_id:
        previous = db.query(BidQualificationImplementer).filter_by(qualification_id=row.id).order_by(BidQualificationImplementer.sort_order).all()
        if previous and previous[0].user_id == payload.implementer_id:
            replace_people = False  # 旧客户端回传首位实施人时保留其他成员。
    if replace_people:
        people = selected_people(payload)
        db.query(BidQualificationImplementer).filter_by(qualification_id=row.id).delete(synchronize_session=False)
        for index, person in enumerate(people):
            db.add(BidQualificationImplementer(qualification_id=row.id,user_id=person,sort_order=index))
        row.implementer_id = people[0] if people else None
    if creating or 'details' in payload.model_fields_set:
        detail = db.get(BidQualificationDetail, row.id)
        if not detail:
            detail = BidQualificationDetail(qualification_id=row.id);db.add(detail)
        detail.details = payload.details or ''


@router.post("", status_code=201)
def create_qualification(payload: QualificationInput, db: Session = Depends(get_db), user=Depends(access)):
    validate_people(db, payload)
    row = BidQualification(**payload.model_dump(exclude={"implementer_ids","details"}), creator_id=user.id, filled_on=business_now().date())
    db.add(row)
    db.flush()
    save_extra(db, row, payload, creating=True)
    db.commit()
    return {"id": row.id}


@router.put("/{record_id}")
def edit_qualification(record_id: UUID, payload: QualificationEdit, db: Session = Depends(get_db)):
    row = db.get(BidQualification, record_id, with_for_update=True)
    if not row:
        raise HTTPException(404, "资质记录不存在")
    if row.version != payload.version:
        raise HTTPException(409, "资质已被其他人修改，请重新查询后编辑")
    validate_people(db, payload, row)
    for key, value in payload.model_dump(exclude={"version", "implementer_ids", "details"}, exclude_unset=True).items():
        setattr(row, key, value)
    save_extra(db, row, payload)
    row.version += 1
    db.commit()
    return {"id": row.id}


class QualificationDetailsEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    details: str = Field(max_length=100000)
    version: int = Field(ge=1)


@router.put('/{record_id}/details')
def edit_details(record_id: UUID, payload: QualificationDetailsEdit, db: Session = Depends(get_db)):
    row = db.get(BidQualification, record_id, with_for_update=True)
    if not row:
        raise HTTPException(404, '资质记录不存在')
    if row.version != payload.version:
        raise HTTPException(409, '资质已被其他人修改，请重新查询后编辑')
    detail = db.get(BidQualificationDetail, row.id)
    if not detail:
        detail = BidQualificationDetail(qualification_id=row.id);db.add(detail)
    detail.details = payload.details
    row.version += 1
    db.commit()
    return {'id':row.id, 'version':row.version, 'details':detail.details}
