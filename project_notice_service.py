"""项目须知树形栏目、正文与全文检索。"""

from __future__ import annotations
from search_matching import keyword_ilike, keyword_or, matches_keywords

from document_section_tree import section_depth, validate_section_depths, ordered_sections, section_breadcrumb
from collections import defaultdict
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from project_notice_models import ProjectNoticeSection
from project_notice_registry import notice_models, SUPPORTED_NOTICE_MODULES
from annotation_notice_service import build_notice_preview, extract_notice_text
from annotation_notice_schemas import (
    AnnotationNoticeReorder,
    AnnotationNoticeSectionCreate,
    AnnotationNoticeSectionEdit,
    AnnotationNoticeSectionUpdate,
)
from concurrency import StaleUpdateError
from fastapi import HTTPException
from sqlalchemy import inspect, text
from business_time import BUSINESS_TIMEZONE, business_iso

MODULES = {"translation", "interpretation", "recruitment"}

def require_ready(db: Session, module: str) -> None:
    if module not in SUPPORTED_NOTICE_MODULES:
        raise HTTPException(404, "项目须知板块不存在")
    inspector = inspect(db.connection())
    if not all(inspector.has_table(name) for name in tuple(model.__tablename__ for model in notice_models(module))):
        raise HTTPException(503, "项目须知尚未启用，请联系管理员完成数据库升级")

def _lock_structure(db: Session, module: str) -> None:
    require_ready(db, module)
    # 同一板块的结构操作串行，保护空树创建、重排及父子关系。
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": "project_notices:" + module})

def require_section(db: Session, module: str, section_id: UUID, *, lock: bool = False):
    Section, _ = notice_models(module)
    require_ready(db, module)
    query = db.query(Section).filter(
        Section.module == module,
        Section.id == section_id, Section.is_active.is_(True),
    )
    row = (query.with_for_update() if lock else query).first()
    if row is None:
        raise HTTPException(404, "项目须知栏目不存在")
    return row


def _ordered_rows(rows: list[ProjectNoticeSection]) -> list[ProjectNoticeSection]:
    children: dict[UUID | None, list[ProjectNoticeSection]] = defaultdict(list)
    for row in rows:
        children[row.parent_id].append(row)
    for siblings in children.values():
        siblings.sort(key=lambda item: (item.sort_order, str(item.id)))
    return ordered_sections(children)


def _display_titles(rows: list[ProjectNoticeSection]) -> dict[UUID, str]:
    """保留 display_title 响应字段，但不再附加与顺序绑定的字母编号。"""
    return {row.id: row.title for row in rows}


def _serialize(row: ProjectNoticeSection, labels: dict[UUID, str], *, include_content: bool) -> dict:
    editor = row.editor
    return {
        "id": row.id,
        "section_key": row.section_key,
        "title": row.title,
        "display_title": labels.get(row.id, row.title),
        "parent_id": row.parent_id,
        "sort_order": row.sort_order,
        "has_content": row.has_content,
        "is_active": row.is_active,
        "content_json": row.content_json if include_content else None,
        "updated_by": row.updated_by,
        "updated_by_name": (editor.full_name or editor.username) if editor else None,
        "updated_at": business_iso(row.updated_at),
        "structure_updated_at": business_iso(row.structure_updated_at),
    }


def _active_rows(db: Session, module: str) -> list[ProjectNoticeSection]:
    Section, _ = notice_models(module)
    require_ready(db, module)
    return (
        db.query(Section)
        .options(joinedload(Section.editor))
        .filter(Section.module == module, Section.is_active.is_(True))
        .all()
    )


def list_tree(db: Session, module: str) -> list[dict]:
    rows = _active_rows(db, module)
    labels = _display_titles(rows)
    children: dict[UUID | None, list[ProjectNoticeSection]] = defaultdict(list)
    for row in rows:
        children[row.parent_id].append(row)
    for siblings in children.values():
        siblings.sort(key=lambda item: (item.sort_order, str(item.id)))

    def node(row: ProjectNoticeSection) -> dict:
        payload = _serialize(row, labels, include_content=False)
        payload["preview"] = build_notice_preview(row) if row.has_content else ""
        payload["children"] = [node(child) for child in children[row.id]]
        return payload

    return [node(row) for row in children[None]]


def get_section(db: Session, module: str, section_id: UUID) -> dict | None:
    rows = _active_rows(db, module)
    row = next((item for item in rows if item.id == section_id), None)
    if row is None:
        return None
    return _serialize(row, _display_titles(rows), include_content=True)


def create_section(
    db: Session, module: str, payload: AnnotationNoticeSectionCreate
) -> dict:
    Section, _ = notice_models(module)
    _lock_structure(db, module)
    parent = None
    if payload.parent_id:
        parent = require_section(db, module, payload.parent_id, lock=True)
        if not parent or not parent.is_active:
            raise ValueError("父级栏目不存在")
        if module == 'bids' and parent.parent_id is not None:
            raise ValueError('招投标资料仅支持类别和项目两级')
        ancestors = {row.id: row for row in db.query(Section).filter(Section.is_active.is_(True)).filter(Section.module == module).all()}
        if section_depth(parent.id, ancestors) >= 3:
            raise ValueError('最多支持三级栏目')
    siblings = db.query(Section).filter(
        Section.module == module,
        Section.parent_id == payload.parent_id,
        Section.is_active.is_(True),
    ).all()
    now = datetime.now(BUSINESS_TIMEZONE)
    row = Section(
        module=module,
        section_key=f"custom_{uuid4().hex}",
        title=payload.title,
        parent_id=payload.parent_id,
        sort_order=max((item.sort_order for item in siblings), default=0) + 1,
        has_content=payload.has_content,
        is_active=True,
        search_text="",
        structure_updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return get_section(db, module, row.id)


def update_structure(
    db: Session, module: str, section_id: UUID, payload: AnnotationNoticeSectionEdit
) -> dict | None:
    _lock_structure(db, module)
    row = require_section(db, module, section_id, lock=True)
    if not row or not row.is_active:
        return None
    _assert_version(row.structure_updated_at, payload.expected_structure_updated_at)
    row.title = payload.title
    row.has_content = payload.has_content
    row.structure_updated_at = datetime.now(BUSINESS_TIMEZONE)
    db.commit()
    return get_section(db, module, row.id)


def delete_section(db: Session, module: str, section_id: UUID) -> bool:
    Section, _ = notice_models(module)
    _lock_structure(db, module)
    # 与附件写操作共用父记录锁，避免上传与软删除同时通过校验。
    row = db.query(Section).filter(
        Section.module == module,
        Section.id == section_id
    ).with_for_update().first()
    if not row or not row.is_active:
        return False
    has_children = db.query(Section.id).filter(
        Section.module == module,
        Section.parent_id == row.id,
        Section.is_active.is_(True),
    ).first()
    if has_children:
        raise ValueError("该栏目下仍有子栏目，请先移动或删除子栏目")
    row.is_active = False
    row.structure_updated_at = datetime.now(BUSINESS_TIMEZONE)
    db.commit()
    return True


def reorder_sections(db: Session, module: str, payload: AnnotationNoticeReorder) -> list[dict]:
    Section, _ = notice_models(module)
    _lock_structure(db, module)
    rows = db.query(Section).filter(
        Section.module == module,
        Section.is_active.is_(True)
    ).with_for_update().all()
    by_id = {row.id: row for row in rows}
    placements = {item.id: item for item in payload.placements}
    if set(placements) != set(by_id):
        raise ValueError("栏目结构已变化，请刷新后重新排序")

    if module == 'bids' and any(item.parent_id != by_id[item.id].parent_id for item in payload.placements):
        raise ValueError('排序不能改变招投标资料的归属')
    validate_section_depths(placements)
    sibling_orders: dict[UUID | None, set[int]] = defaultdict(set)
    for item in payload.placements:
        row = by_id[item.id]
        _assert_version(row.structure_updated_at, item.expected_structure_updated_at)
        if item.parent_id == item.id:
            raise ValueError("栏目不能作为自己的父级")
        if item.sort_order in sibling_orders[item.parent_id]:
            raise ValueError("同级栏目排序不能重复")
        sibling_orders[item.parent_id].add(item.sort_order)

    for parent_id, orders in sibling_orders.items():
        if orders != set(range(1, len(orders) + 1)):
            raise ValueError("同级栏目排序必须连续")

    now = datetime.now(BUSINESS_TIMEZONE)
    for item in payload.placements:
        row = by_id[item.id]
        row.parent_id = item.parent_id
        row.sort_order = item.sort_order
        row.structure_updated_at = now
    db.commit()
    return list_tree(db, module)


def _assert_version(current: datetime | None, expected: datetime | None) -> None:
    parsed = expected
    if (current is None) != (parsed is None):
        raise StaleUpdateError()
    if current is not None and parsed is not None:
        normalized = current.replace(tzinfo=BUSINESS_TIMEZONE) if current.tzinfo is None else current
        parsed = parsed.replace(tzinfo=BUSINESS_TIMEZONE) if parsed.tzinfo is None else parsed
        if normalized != parsed:
            raise StaleUpdateError()


def _escape_like_keyword(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _snippet(text: str, keyword: str, size: int = 160) -> str:
    normalized = text or ""
    position = normalized.casefold().find(keyword.casefold())
    if position < 0:
        return normalized[:size]
    start = max(0, position - size // 3)
    end = min(len(normalized), start + size)
    prefix = "…" if start else ""
    suffix = "…" if end < len(normalized) else ""
    return f"{prefix}{normalized[start:end]}{suffix}"


def search_sections(
    db: Session, module: str, keyword: str, skip: int = 0, limit: int = 20
) -> dict:
    Section, _ = notice_models(module)
    require_ready(db, module)
    normalized = keyword.strip()
    query = db.query(Section).filter(Section.module == module, Section.is_active.is_(True))
    if normalized:
        pattern = f"%{_escape_like_keyword(normalized)}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(Section.title, _search_part, escape="\\"),
            keyword_ilike(Section.search_text, _search_part, escape="\\"),
        ), pattern))
    rows = query.all()
    all_rows = _active_rows(db, module)
    labels = _display_titles(all_rows)
    by_id = {row.id: row for row in all_rows}
    needle = normalized.casefold()
    matches = []
    order_index = {row.id: index for index, row in enumerate(_ordered_rows(all_rows))}
    for row in rows:
        display = labels[row.id]
        matched_title = matches_keywords(display.casefold(), needle) or matches_keywords(row.title.casefold(), needle)
        matched_content = row.has_content and matches_keywords((row.search_text or "").casefold(), needle)
        if not matches_keywords(" ".join([display, row.title, row.search_text or "" if row.has_content else ""]), needle):
            continue
        parent = by_id.get(row.parent_id)
        matches.append((not matched_title, order_index[row.id], {
            "id": row.id,
            "section_key": row.section_key,
            "display_title": display,
            "parent_title": parent.title if parent else None,
            "breadcrumb": section_breadcrumb(row, by_id),
            "snippet": _snippet(row.search_text, normalized) if matched_content else "栏目名称命中",
            "matched_title": matched_title,
            "matched_content": matched_content,
        }))
    matches.sort(key=lambda item: (item[0], item[1]))
    return {"items": [item[2] for item in matches[skip:skip + limit]], "total": len(matches)}


def _update_content(
    db: Session, module: str,
    row: ProjectNoticeSection,
    payload: AnnotationNoticeSectionUpdate,
    user_id: UUID,
) -> dict:
    if not row.has_content:
        raise ValueError("该栏目仅用于分组，不能编辑正文")
    _assert_version(row.updated_at, payload.expected_updated_at)
    row.content_json = payload.content_json
    row.search_text = extract_notice_text(payload.content_json)
    row.updated_by = user_id
    row.updated_at = datetime.now(BUSINESS_TIMEZONE)
    db.commit()
    return get_section(db, module, row.id)


def update_content(
    db: Session, module: str, section_id: UUID, payload: AnnotationNoticeSectionUpdate, user_id: UUID
) -> dict | None:
    row = require_section(db, module, section_id, lock=True)
    return _update_content(db, module, row, payload, user_id) if row else None
