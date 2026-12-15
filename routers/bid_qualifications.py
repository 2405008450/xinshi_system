"""招投标所需资质。"""
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, Session, aliased, mapped_column

from business_time import business_now
from database import get_db
from models import AppUser, Base
from routers.auth import require_module_access
from search_matching import keyword_any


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


class QualificationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    scenario: Literal["翻译", "翻译技术", "通用技术", "AI技术", "其他"]
    custom_scenario: str | None = Field(None, max_length=100)
    arranger_id: UUID | None = None
    implementer_id: UUID | None = None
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
    query = query.filter(keyword_any(columns, keyword))
    total = query.count()
    rows = query.order_by(q.filled_on.desc(), q.id.desc()).offset((page - 1) * size).limit(size)
    items = [{**{c.name: getattr(row, c.name) for c in q.__table__.columns},
              "arranger": arranger, "implementer": implementer, "creator": creator}
             for row, arranger, implementer, creator in rows]
    return {"items": items, "total": total}


def validate_people(db, payload, existing=None):
    ids = {value for key in ("arranger_id", "implementer_id")
           if (value := getattr(payload, key)) and value != getattr(existing, key, None)}
    if ids and db.query(AppUser.id).filter(AppUser.id.in_(ids), AppUser.is_active.is_(True),
                                          AppUser.is_deleted.is_(False)).count() != len(ids):
        raise HTTPException(422, "安排人或实施人不可用，请重新选择")


@router.post("", status_code=201)
def create_qualification(payload: QualificationInput, db: Session = Depends(get_db), user=Depends(access)):
    validate_people(db, payload)
    row = BidQualification(**payload.model_dump(), creator_id=user.id, filled_on=business_now().date())
    db.add(row)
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
    for key, value in payload.model_dump(exclude={"version"}).items():
        setattr(row, key, value)
    row.version += 1
    db.commit()
    return {"id": row.id}
