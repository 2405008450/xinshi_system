"""保留客户编号与业务关联。档案转换与追溯调整分别确认、分别留痕。"""
import hashlib
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

import client_contact_people as contacts
import translation_customer_type as types
from annotation_progress_time import business_datetime, business_now
from client_contact_privacy import redact_client_contacts
from client_name_history import ClientNameHistory as History, NAME_FIELDS
from database import get_db
from models import Client
from routers.auth import get_current_user
from schemas import ClientContactPersonInput

router = APIRouter(prefix="/{client_id}/conversions", tags=["客户转换"])
PERSON = "个人客户"
PROFILE = (*NAME_FIELDS, "field_level1", "field_level2", "country", "province",
           "city", "district", "detailed_address", "full_address")


class Conversion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    version: str
    direction: Literal["person_to_entity", "entity_to_person", "entity_to_entity"]
    customer_type: types.CustomerType
    client_short_name: str = Field(min_length=1, max_length=100)
    client_name: str = Field(min_length=1, max_length=255)
    english_short_name: str = Field(default="", max_length=100)
    english_name: str = Field(default="", max_length=255)
    field_level1: str = Field(default="", max_length=100)
    field_level2: str = Field(default="", max_length=100)
    country: str = Field(default="", max_length=50)
    province: str = Field(default="", max_length=50)
    city: str = Field(default="", max_length=50)
    district: str = Field(default="", max_length=50)
    detailed_address: str = Field(default="", max_length=5000)
    full_address: str = Field(default="", max_length=5000)
    source_contact: str = Field(default="", max_length=100)
    contact_people: list[ClientContactPersonInput] = Field(default_factory=list, max_length=100)
    reason: str = Field(default="", max_length=1000)


def _client(db, client_id, *, lock=False):
    query = db.query(Client).filter_by(id=client_id)
    if lock:
        query = query.populate_existing().with_for_update(of=Client)
    owner = query.first()
    if not owner:
        raise HTTPException(404, "客户不存在")
    types.attach_clients(db, clients=[owner])
    contacts.attach(db, clients=[owner])
    return owner


def _snapshot(owner):
    return {
        **{key: getattr(owner, key) for key in PROFILE},
        "customer_type": owner.customer_type, "client_code": owner.client_code,
        "client_manager": owner.client_manager, "manager_contact": owner.manager_contact,
        "contact_people": owner.contact_people, "contact_names": owner.contact_names,
        "updated_at": business_datetime(owner.updated_at).isoformat() if owner.updated_at else None,
    }


def _version(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def _protect(db, value):
    return value if db.info.get("client_contacts_visible", True) else redact_client_contacts(value)


def _personal_contact(profile):
    """优先复用本人已登记的联系方式，其余联系人继续保留。"""
    people = profile["contact_people"]
    short = profile["client_short_name"].strip()
    primary = next((p for p in people if p["name"].casefold() == short.casefold()), None)
    if not primary:
        primary = next((p for p in people if p["name"] == profile["client_name"]), None)
    source = primary or (people[0] if people else {})
    first = {**source, "name": short, "company_wechat": source.get("company_wechat") or "",
             "contact_method": source.get("contact_method") or profile["manager_contact"] or ""}
    return [first, *(p for p in people if p is not primary)]


def _target_contacts(before, data):
    if not before["customer_type"]:
        raise HTTPException(422, "请先在基本信息中填写原客户类型并保存")
    if ((before["customer_type"] == PERSON) != (data.direction == "person_to_entity")
            or (data.customer_type == PERSON) != (data.direction == "entity_to_person")):
        raise HTTPException(422, "转换方式与客户类型不符")
    if data.direction == "person_to_entity":
        return [ClientContactPersonInput(**p) for p in _personal_contact(before)]
    if data.direction == "entity_to_person":
        person = next((p for p in before["contact_people"] if p["name"] == data.source_contact), None)
        if not person:
            raise HTTPException(422, "请先登记并选择要转为个人客户的联系人")
        return [ClientContactPersonInput(**person)]
    if all(getattr(data, field) == before[field] for field in ("customer_type", "client_short_name", "client_name")):
        raise HTTPException(422, "请填写实际委托方的名称或类型")
    if not data.contact_people:
        raise HTTPException(422, "请填写新实体的联系人")
    # 新实体恰好有同名联系人时，不复用旧实体的职位、部门等信息。
    return [p.model_copy(update={key: getattr(p, key) or "" for key in (
        "company", "department", "job_title", "company_wechat")}) for p in data.contact_people]


def _history(db, client_id):
    return db.query(History).filter_by(client_id=client_id, parent_client_id=None).order_by(
        History.occurred_at.desc(), History.id.desc())


def _log(db, owner, user, operation, before, after):
    entry = History(client_id=owner.id, client_code=owner.client_code, operation=operation,
                    before_names=before, after_names=after, actor_id=user.id,
                    actor_name=user.full_name or user.username, occurred_at=business_now())
    db.add(entry)
    db.flush()
    return entry


def _audit(row):
    return {"actor_name": row.actor_name, "occurred_at": business_datetime(row.occurred_at).isoformat()}


def _matches(owner, row):
    return (owner.client_short_name == row.after_names["client_short_name"]
            and owner.customer_type == row.after_names["customer_type"])


def _overview(db, owner):
    profile = _snapshot(owner)
    rows = _history(db, owner.id).filter(History.operation.in_(("convert", "convert_sync"))).all()
    syncs = {r.after_names["conversion_id"]: {**_audit(r), **r.after_names["result"]}
             for r in rows if r.operation == "convert_sync"}
    items = []
    for row in rows:
        if row.operation != "convert":
            continue
        key = str(row.id)
        items.append({
            "id": key, **_audit(row), "direction": row.after_names["direction"],
            "reason": row.after_names.get("reason"),
            "before": row.before_names["client_short_name"], "after": row.after_names["client_short_name"],
            "adjustment": syncs.get(key),
            "can_adjust": not items and key not in syncs and _matches(owner, row),
        })
    return _protect(db, {
        "version": _version(profile), "current": profile, "items": items,
        "suggested_contacts": _personal_contact(profile) if owner.customer_type == PERSON else [],
        "contacts_visible": db.info.get("client_contacts_visible", True),
    })


@router.get("")
def overview(client_id: UUID, db=Depends(get_db)):
    return _overview(db, _client(db, client_id))


@router.get("/{conversion_id}")
def detail(client_id: UUID, conversion_id: UUID, db=Depends(get_db)):
    row = _history(db, client_id).filter_by(id=conversion_id, operation="convert").first()
    if not row or not db.get(Client, client_id):
        raise HTTPException(404, "未找到客户转换记录")
    return _protect(db, {"before": row.before_names, "after": row.after_names, **_audit(row)})


@router.post("")
def convert(client_id: UUID, data: Conversion, db=Depends(get_db), user=Depends(get_current_user)):
    try:
        owner = _client(db, client_id, lock=True)
        before = _snapshot(owner)
        if _version(before) != data.version:
            raise HTTPException(409, "客户资料已变更，请重新打开客户档案再转换")
        people = _target_contacts(before, data)
        # 前两种转换的联系人完全来自锁定的档案，禁止借新实体表单写入受限联系方式。
        if data.direction == "entity_to_entity" and not db.info.get("client_contacts_visible", True):
            if any(p.contact_method or p.company_wechat for p in people):
                raise HTTPException(403, "当前账号不能填写联系方式")
        for field in PROFILE:
            setattr(owner, field, getattr(data, field))
        types.save_client(db, owner, data.customer_type)
        contacts.replace_details(db, owner, people, system_transfer=True)
        db.flush()
        contacts.attach(db, clients=[owner])
        _log(db, owner, user, "convert", before, {
            **_snapshot(owner), "direction": data.direction, "reason": data.reason,
            "source_contact": data.source_contact if data.direction == "entity_to_person" else "",
        })
        result = _overview(db, owner)
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.post("/{conversion_id}/adjust")
def adjust(client_id: UUID, conversion_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    from client_conversion_sync import adjust_business_names
    from client_conversion_chat import adjust_client_chats, publish_client_chat_adjustment

    try:
        owner = _client(db, client_id, lock=True)
        history = _history(db, client_id)
        row = history.filter_by(operation="convert").first()
        if not row or row.id != conversion_id or not _matches(owner, row):
            raise HTTPException(409, "客户已再次变更，请重新核对最新转换记录")
        # 同一客户加行锁后再检查，防止两次点击或请求重试重复发送通知。
        if history.filter_by(operation="convert_sync").filter(
                History.after_names["conversion_id"].as_string() == str(row.id)).first():
            response = _overview(db, owner)
            db.commit()
            return response
        previous = tuple(dict.fromkeys(old for (old,) in history.filter(
            History.operation.in_(("rename", "convert"))).with_entities(
            History.before_names["client_short_name"].as_string()) if old and old != owner.client_short_name))
        old = row.before_names["client_short_name"]
        new = owner.client_short_name
        counts = adjust_business_names(db, client_id, old, new, previous_names=previous)
        chats = adjust_client_chats(db, user, client_id, old, new, previous_names=previous)
        result = {"business_counts": counts, "chat_count": chats["chat_count"],
                  "notified_chat_kind": chats.get("notified_chat_kind"),
                  "notified_chat_id": str(chats["notified_chat_id"]) if chats.get("notified_chat_id") else None}
        _log(db, owner, user, "convert_sync",
             {key: row.before_names.get(key) for key in (*NAME_FIELDS, "customer_type")},
             {**{key: row.after_names.get(key) for key in (*NAME_FIELDS, "customer_type")},
              "conversion_id": str(row.id), "converted_by": row.actor_name,
              "converted_at": business_datetime(row.occurred_at).isoformat(), "result": result})
        response = _overview(db, owner)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        db.rollback()
        raise
    publish_client_chat_adjustment(db)
    return response
