"""口译项目业务逻辑、查询与命名。"""

from __future__ import annotations
from interpretation_partial_cancellation import validate_reason as validate_partial_cancel_reason,preserve_screenshots as preserve_partial_cancel_screenshots,prepare_cancellation,store_cancellation
from search_matching import keyword_ilike, keyword_like, keyword_or

from datetime import datetime, time
from typing import Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import String, cast, func, or_, text
from sqlalchemy.orm import Session, joinedload, selectinload
from utils import normalize_email_subject_order_no
from project_audit_service import record_project_operation

from concurrency import VERSION_FIELD, assert_fresh
from annotation_progress_time import business_now, project_progress_datetime

import workflow_models  # noqa: F401  注册 TranslationProject 的既有工作流关系
from interpretation_models import (
    InterpretationLanguage,
    InterpretationLanguageAlias,
    InterpretationProject,
    InterpretationProjectStatusHistory,
    InterpretationProjectDirectionExtraLanguage,
    InterpretationProjectInterpreter,
    InterpretationProjectLanguageDirection,
    InterpretationProjectTimeRange,
)
from interpretation_interpreter_requirements import attach as attach_interpreter_requirements, save as save_interpreter_requirements
from interpretation_lifecycle import attach as attach_lifecycle, save_assignments as save_lifecycle, contract_signature, apply_contract_status, notify_contracts
from interpretation_client_selection import attach as attach_client_selection, save as save_client_selection
from interpretation_schedule_groups import attach as attach_schedule_groups, save as save_schedule_groups
from interpretation_schemas import (
    PROJECT_TYPE_LABELS,
    InterpretationNamePreviewRequest,
    InterpretationProjectCreate,
    InterpretationProjectUpdate,
)
from language_catalog import (
    LANGUAGE_ENGLISH_NAMES,
    LANGUAGE_SEARCH_SHORTCUTS,
    LANGUAGE_VARIANTS,
    normalize_language_search_text,
)
from models import AppUser, Client, Consultation, SubClient, TranslationProject, Translator
from field_filtering import apply_scalar_filter, apply_scalar_specs, blank_condition


INTERPRETATION_TYPE_VALUES = {"口译项目", "interpretation", "口译"}


def is_interpretation_type(value: Optional[str]) -> bool:
    return (value or "").strip() in INTERPRETATION_TYPE_VALUES


def ensure_default_interpretation_languages(db: Session) -> None:
    existing = {row.label: row for row in db.query(InterpretationLanguage).all()}
    changed = False
    for item in LANGUAGE_VARIANTS:
        language = existing.get(item["label"])
        if language is None:
            language = InterpretationLanguage(label=item["label"], is_custom=False)
            db.add(language)
            db.flush()
            existing[item["label"]] = language
            changed = True
        language.code = item["code"]
        language.name_zh = item["label"]
        language.name_en = LANGUAGE_ENGLISH_NAMES.get(item["code"])
        shortcuts = LANGUAGE_SEARCH_SHORTCUTS.get(item["code"], [])
        language.short_name_zh = shortcuts[0] if shortcuts else None
        language.short_name_en = item["code"].split("-", 1)[0].upper()
        alias_values = [
            *[(value, "zh_alias") for value in item.get("aliases", [])],
            *[(value, "business_shortcut") for value in shortcuts],
            (language.name_en, "en_name"),
            (language.short_name_en, "abbreviation"),
            (language.code, "code"),
        ]
        current_aliases = {value.normalized_alias for value in language.aliases}
        for alias, alias_type in alias_values:
            normalized = normalize_language_search_text(alias)
            if not normalized or normalized in current_aliases:
                continue
            language.aliases.append(InterpretationLanguageAlias(
                alias=alias, normalized_alias=normalized, alias_type=alias_type,
            ))
            current_aliases.add(normalized)
            changed = True
    if changed:
        db.commit()


def generate_interpretation_order_no(db: Session, current_time: Optional[datetime] = None) -> str:
    now = current_time or datetime.now(ZoneInfo("Asia/Hong_Kong"))
    date_text = now.strftime("%y%m%d")
    prefix = f"IP-{date_text}-"
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"interpretation-order:{date_text}"},
        )
    last_order_no = (
        db.query(InterpretationProject.order_no)
        .filter(keyword_like(InterpretationProject.order_no, f"{prefix}%"))
        .order_by(InterpretationProject.order_no.desc())
        .limit(1)
        .scalar()
    )
    sequence = 1
    if last_order_no:
        try:
            sequence = int(last_order_no.rsplit("-", 1)[-1]) + 1
        except ValueError:
            sequence = 1
    from business_numbering import allocate
    return allocate(db, 'interpretation', prefix, sequence)


def _time_period_label(start: datetime, end: datetime) -> str:
    if start.date() != end.date():
        return ""
    start_time, end_time = start.time(), end.time()
    if start_time >= time(8, 0) and end_time <= time(12, 0):
        return "上午"
    if start_time >= time(13, 0) and start_time < time(18, 0) and end_time <= time(18, 0):
        return "下午"
    if start_time >= time(18, 0) and end_time <= time(23, 59, 59, 999999):
        return "晚上"
    return ""


def format_interpretation_date_ranges(time_ranges) -> str:
    pieces = []
    previous_year = None
    for item in time_ranges:
        start = item.scheduled_start
        end = item.scheduled_end
        year_prefix = f"{start.year}年" if start.year != previous_year else ""
        if start.date() == end.date():
            piece = f"{year_prefix}{start.month}月{start.day}日{_time_period_label(start, end)}"
        elif start.year == end.year and start.month == end.month:
            piece = f"{year_prefix}{start.month}月{start.day}-{end.day}日"
        elif start.year == end.year:
            piece = f"{year_prefix}{start.month}月{start.day}日-{end.month}月{end.day}日"
        else:
            piece = (
                f"{year_prefix}{start.month}月{start.day}日-"
                f"{end.year}年{end.month}月{end.day}日"
            )
        pieces.append(piece)
        previous_year = end.year
    return "；".join(pieces)


def build_interpretation_project_name(
    payload: InterpretationNamePreviewRequest,
    direction_labels: list[str],
) -> str:
    missing = []
    if not payload.time_ranges:
        missing.append("预定时间")
    if not payload.locations:
        missing.append("项目地点")
    if not direction_labels:
        missing.append("口译方向")
    if not payload.project_types:
        missing.append("项目类型")
    if missing:
        raise ValueError(f"请先填写：{'、'.join(missing)}")

    date_text = format_interpretation_date_ranges(payload.time_ranges)
    from interpretation_location_summary import interpretation_cities
    location_text = "、".join(interpretation_cities(payload))
    if not location_text:
        raise ValueError('请填写项目地点的城市')
    direction_text = "；".join(direction_labels)
    type_text = "；".join(PROJECT_TYPE_LABELS[value] for value in payload.project_types)
    return f"{date_text}{location_text}，{direction_text}{type_text}项目"


def preview_interpretation_project_name(
    db: Session, payload: InterpretationNamePreviewRequest
) -> str:
    ids = {
        language_id
        for item in payload.language_directions
        for language_id in item.language_ids
    }
    languages = {
        item.id: item.label
        for item in db.query(InterpretationLanguage).filter(InterpretationLanguage.id.in_(ids)).all()
    } if ids else {}
    if len(languages) != len(ids):
        raise ValueError("所选口译语种不存在或已失效")
    labels = [
        " ↔ ".join(languages[language_id] for language_id in item.language_ids)
        for item in payload.language_directions
    ]
    return build_interpretation_project_name(payload, labels)


def _project_options():
    return (
        joinedload(InterpretationProject.client),
        joinedload(InterpretationProject.sub_client),
        selectinload(InterpretationProject.time_ranges),
        selectinload(InterpretationProject.language_directions)
        .joinedload(InterpretationProjectLanguageDirection.source_language),
        selectinload(InterpretationProject.language_directions)
        .joinedload(InterpretationProjectLanguageDirection.target_language),
        selectinload(InterpretationProject.language_directions)
        .joinedload(InterpretationProjectLanguageDirection.extra_languages)
        .joinedload(InterpretationProjectDirectionExtraLanguage.language),
        selectinload(InterpretationProject.interpreter_assignments)
        .joinedload(InterpretationProjectInterpreter.translator),
        selectinload(InterpretationProject.workbench_responsibilities)
        .joinedload(workflow_models.ProjectWorkbenchResponsibility.assignee),
    )


def get_interpretation_project(db: Session, project_id: UUID) -> Optional[InterpretationProject]:
    project = (
        db.query(InterpretationProject)
        .options(*_project_options())
        .filter(InterpretationProject.id == project_id)
        .first()
    )

    if project:
        project.status_change_id=None
        from project_client_manager import attach
        attach(db, 'interpretation', [project])
        attach_schedule_groups(db, [project])
        attach_client_selection(db, [project])
        attach_interpreter_requirements(db, [project])
        attach_lifecycle(db,[project])
    return project


def get_interpretation_projects(
    db: Session,
    *,
    skip: int = 0,
    limit: int = 100,
    keyword: Optional[str] = None,
    project_status: Optional[str] = None,
    project_type: Optional[str] = None,
    scheduled_date_start=None,
    scheduled_date_end=None,
    translator_id: Optional[UUID] = None,
    client_id: Optional[UUID] = None,
    sub_client_id: Optional[UUID] = None,
    language_id: Optional[UUID] = None,
    field_filters: Optional[dict] = None,
    extra_options=(),
) -> list[InterpretationProject]:
    query = (
        db.query(InterpretationProject)
        .options(*_project_options(), *extra_options)
        .outerjoin(Client, InterpretationProject.client_id == Client.id)
        .outerjoin(SubClient, InterpretationProject.sub_client_id == SubClient.id)
    )
    query = _apply_filters(
        query,
        keyword=keyword,
        project_status=project_status,
        project_type=project_type,
        scheduled_date_start=scheduled_date_start,
        scheduled_date_end=scheduled_date_end,
        translator_id=translator_id,
        client_id=client_id,
        sub_client_id=sub_client_id,
        language_id=language_id,
        field_filters=field_filters,
    )
    rows = (
        query.add_columns(func.count(InterpretationProject.id).over().label("_page_total")).distinct()
        .order_by(InterpretationProject.created_at.desc(), InterpretationProject.id.desc())
        .offset(skip).limit(limit).all()
    )
    projects = []
    for project, page_total in rows:
        project.__dict__["_page_total"] = int(page_total or 0)
        projects.append(project)
    from project_client_manager import attach
    attach(db, 'interpretation', projects)
    attach_schedule_groups(db, projects)
    attach_client_selection(db, projects)
    attach_lifecycle(db,projects)
    from project_client_name_path import attach_client_name_paths
    attach_client_name_paths(db, projects)
    return projects


def count_interpretation_projects(db: Session, **filters) -> int:
    query = (
        db.query(InterpretationProject.id)
        .outerjoin(Client, InterpretationProject.client_id == Client.id)
        .outerjoin(SubClient, InterpretationProject.sub_client_id == SubClient.id)
    )
    query = _apply_filters(query, **filters)
    return query.distinct().count()


def _apply_filters(
    query,
    *,
    keyword=None,
    project_status=None,
    project_type=None,
    scheduled_date_start=None,
    scheduled_date_end=None,
    translator_id=None,
    client_id=None,
    sub_client_id=None,
    language_id=None,
    field_filters=None,
):
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(InterpretationProject.order_no, _search_part),
            keyword_ilike(InterpretationProject.project_name, _search_part),
            keyword_ilike(InterpretationProject.task_description, _search_part),
            keyword_ilike(InterpretationProject.customer_order_no, _search_part),
            keyword_ilike(Client.client_name, _search_part),
            keyword_ilike(Client.client_short_name, _search_part),
            keyword_ilike(SubClient.client_name, _search_part),
            keyword_ilike(SubClient.client_short_name, _search_part),
        ), pattern))
    if project_status:
        query = query.filter(InterpretationProject.project_status == project_status)
    if project_type:
        query = query.filter(InterpretationProject.project_types.contains([project_type]))
    if scheduled_date_start or scheduled_date_end:
        query = query.join(
            InterpretationProjectTimeRange,
            InterpretationProjectTimeRange.project_id == InterpretationProject.id,
        )
        if scheduled_date_start:
            query = query.filter(
                InterpretationProjectTimeRange.scheduled_end >= datetime.combine(scheduled_date_start, time.min)
            )
        if scheduled_date_end:
            query = query.filter(
                InterpretationProjectTimeRange.scheduled_start <= datetime.combine(scheduled_date_end, time.max)
            )
    if translator_id:
        query = query.join(
            InterpretationProjectInterpreter,
            InterpretationProjectInterpreter.project_id == InterpretationProject.id,
        ).filter(InterpretationProjectInterpreter.translator_id == translator_id)
    if client_id:
        query = query.filter(InterpretationProject.client_id == client_id)
    if sub_client_id:
        query = query.filter(InterpretationProject.sub_client_id == sub_client_id)
    if language_id:
        query = query.outerjoin(
            InterpretationProjectLanguageDirection,
            InterpretationProjectLanguageDirection.project_id == InterpretationProject.id,
        ).outerjoin(
            InterpretationProjectDirectionExtraLanguage,
            InterpretationProjectDirectionExtraLanguage.direction_id == InterpretationProjectLanguageDirection.id,
        ).filter(or_(
            InterpretationProjectLanguageDirection.source_language_id == language_id,
            InterpretationProjectLanguageDirection.target_language_id == language_id,
            InterpretationProjectDirectionExtraLanguage.language_id == language_id,
        ))
    field_filters = field_filters or {}
    from managed_project_filters import apply_managed_filter
    query = apply_managed_filter(query, 'interpretation', field_filters)
    query = apply_scalar_specs(query, field_filters, {
        "order_no": (InterpretationProject.order_no, "string"),
        "project_name": (InterpretationProject.project_name, "string"),
        "task_description": (InterpretationProject.task_description, "string"),
        "project_status": (InterpretationProject.project_status, "string"),
        "contact_name": (InterpretationProject.contact_name, "string"),
        "customer_order_no": (InterpretationProject.customer_order_no, "string"),
        "customer_budget": (InterpretationProject.customer_budget, "string"),
        "customer_consultation_time": (InterpretationProject.customer_consultation_time, "datetime"),
        "customer_confirmation_time": (InterpretationProject.customer_confirmation_time, "datetime"),
        "interpretation_domain": (InterpretationProject.interpretation_domain, "string"),
        "interpretation_content": (InterpretationProject.interpretation_content, "string"),
        "required_interpreter_count": (InterpretationProject.required_interpreter_count, "integer"),
        "required_interpreter_gender": (InterpretationProject.required_interpreter_gender, "string"),
        "required_interpretation_level": (InterpretationProject.required_interpretation_level, "string"),
        "interpreter_special_requirements": (InterpretationProject.interpreter_special_requirements, "string"),
        "interpreter_height_requirement": (InterpretationProject.interpreter_height_requirement, "string"),
        "interpreter_appearance_requirement": (InterpretationProject.interpreter_appearance_requirement, "string"),
        "interpreter_dress_requirement": (InterpretationProject.interpreter_dress_requirement, "string"),
        "client_rating": (InterpretationProject.client_rating, "string"),
        "client_rating_note": (InterpretationProject.client_rating_note, "string"),
        "remarks": (InterpretationProject.remarks, "string"),
        "created_at": (InterpretationProject.created_at, "datetime"),
        "updated_at": (InterpretationProject.updated_at, "datetime"),
    })
    for field, descriptor in field_filters.items():
        empty = descriptor.get("op") == "is_empty"
        if field == "current_client_manager":
            from project_client_manager import manager_name_expression
            expression = manager_name_expression("interpretation", InterpretationProject.id, func.coalesce(SubClient.client_manager, Client.client_manager))
            query = apply_scalar_filter(query, expression, descriptor)
        elif field == "project_types":
            values = descriptor.get("value") or []
            query = query.filter(blank_condition(InterpretationProject.project_types, "collection") if empty else or_(*(InterpretationProject.project_types.contains([value]) for value in values)))
        elif field in {"client_short_name", "client_code", "client_full_name", "client_domain", "current_client_manager", "manager_contact"}:
            parent_column, sub_column = {
                "client_short_name": (Client.client_short_name, SubClient.client_short_name),
                "client_code": (Client.client_code, SubClient.sub_client_code),
                "client_full_name": (Client.client_name, SubClient.client_name),
                "client_domain": (func.concat_ws(" / ", func.nullif(Client.field_level1, ''), func.nullif(Client.field_level2, '')), func.concat_ws(" / ", func.nullif(SubClient.field_level1, ''), func.nullif(SubClient.field_level2, ''))),
                "current_client_manager": (Client.client_manager, SubClient.client_manager),
                "manager_contact": (Client.manager_contact, SubClient.manager_contact),
            }[field]
            if empty:
                query = query.filter(blank_condition(func.coalesce(func.nullif(sub_column, ''), parent_column)))
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(keyword_or(lambda _search_part: or_(keyword_ilike(parent_column, _search_part), keyword_ilike(sub_column, _search_part)), pattern))
        elif field == "locations":
            query = query.filter(blank_condition(InterpretationProject.locations, "collection") if empty else keyword_ilike(cast(InterpretationProject.locations, String), f"%{str(descriptor.get('value') or '').strip()}%"))
        elif field == "translator_codes":
            keyword = str(descriptor.get("value") or "").strip()
            if empty:
                query = query.filter(~InterpretationProject.interpreter_assignments.any(
                    InterpretationProjectInterpreter.translator.has(~blank_condition(Translator.translator_code))))
            elif keyword:
                query = query.filter(InterpretationProject.interpreter_assignments.any(
                    InterpretationProjectInterpreter.translator.has(
                        keyword_ilike(Translator.translator_code, f"%{keyword}%")
                    )
                ))
        elif field in {"scheduled_date", "language_id", "translator_id"}:
            if empty:
                relationship = {"scheduled_date": InterpretationProject.time_ranges,
                                "language_id": InterpretationProject.language_directions,
                                "translator_id": InterpretationProject.interpreter_assignments}[field]
                query = query.filter(~relationship.any())
                continue
            if field == "scheduled_date":
                start, end = descriptor.get("from"), descriptor.get("to")
                query = query.join(InterpretationProjectTimeRange, InterpretationProjectTimeRange.project_id == InterpretationProject.id)
                if start:
                    query = query.filter(InterpretationProjectTimeRange.scheduled_end >= datetime.combine(datetime.fromisoformat(start).date(), time.min))
                if end:
                    query = query.filter(InterpretationProjectTimeRange.scheduled_start <= datetime.combine(datetime.fromisoformat(end).date(), time.max))
            elif field == "language_id":
                values = [UUID(str(value)) for value in descriptor.get("value") or []]
                query = query.outerjoin(InterpretationProjectLanguageDirection, InterpretationProjectLanguageDirection.project_id == InterpretationProject.id).outerjoin(InterpretationProjectDirectionExtraLanguage, InterpretationProjectDirectionExtraLanguage.direction_id == InterpretationProjectLanguageDirection.id).filter(or_(InterpretationProjectLanguageDirection.source_language_id.in_(values), InterpretationProjectLanguageDirection.target_language_id.in_(values), InterpretationProjectDirectionExtraLanguage.language_id.in_(values)))
            else:
                values = [UUID(str(value)) for value in descriptor.get("value") or []]
                query = query.join(InterpretationProjectInterpreter, InterpretationProjectInterpreter.project_id == InterpretationProject.id).filter(InterpretationProjectInterpreter.translator_id.in_(values))
    return query


def _resolve_client(db: Session, data: dict) -> None:
    _resolve_client_identity(db, data)
    from project_sub_client_input import resolve
    resolve(db, data)


def _resolve_client_identity(db: Session, data: dict) -> None:
    client_id = data.get("client_id")
    sub_client_id = data.get("sub_client_id")
    if sub_client_id:
        sub_client = db.query(SubClient).filter(SubClient.id == sub_client_id).first()
        if not sub_client:
            raise ValueError("所选子客户不存在")
        if client_id and sub_client.parent_client_id != client_id:
            raise ValueError("所选子客户不属于当前客户")
        data["client_id"] = sub_client.parent_client_id
        return
    if client_id:
        if not db.query(Client.id).filter(Client.id == client_id).first():
            raise ValueError("所选客户不存在")
        return

    from crud import _resolve_or_create_project_client

    client_id, sub_client_id, _created = _resolve_or_create_project_client(
        db,
        data.get("client_short_name"),
        data.get("client_code"),
        data.get("client_name"),
        data.get("manager_contact"),
        registration_source="interpretation",
    )
    if client_id:
        data["client_id"] = client_id
    if sub_client_id:
        data["sub_client_id"] = sub_client_id


WRITE_ONLY_CLIENT_FIELDS = {"sub_client_short_name", "second_sub_client_short_name", "sub_client_name", "client_name", "client_short_name", "client_code", "manager_contact", "client_contact_method", "client_contact_description", "client_contact_version", "current_client_manager"}
NESTED_FIELDS = {"cancellation_details","status_change_reason", "client_manager_id", "client_manager_change_reason", "time_ranges", "language_directions", "interpreter_assignments", "interpreter_requirements", "role_assignments", "finance_draft"}


def _save_finance_draft(db, project, draft, actor_id):
    if draft is None:
        return
    from interpretation_customer_finance import save
    from fastapi import HTTPException
    actor = db.get(AppUser, actor_id)
    if actor is None:
        raise HTTPException(403, '无权保存口译财务信息')
    db.flush()
    # Rebuilt directions use foreign keys and are loaded after the flush.
    db.expire(project, ['language_directions'])
    save(db, actor, 'project', project.id, draft, commit=False)


def update_interpretation_client_manager(db: Session, client_id, sub_client_id, value) -> bool:
    """沿用客户档案语义，子客户优先；历史人员可保留，新选择限启用客户专员。"""
    from business_time import business_now
    from workflow_crud import get_client_manager_candidates

    model, selected_id = (SubClient, sub_client_id) if sub_client_id else (Client, client_id)
    selected = db.query(model).filter(model.id == selected_id).with_for_update().first() if selected_id else None
    if selected is None:
        if value:
            raise ValueError("请先选择或填写客户，再设置现客户经理")
        return False
    value = value.strip() or None if isinstance(value, str) else value
    if (selected.client_manager or None) == value:
        return False
    if value is not None and not any(
        (user.full_name or user.username) == value for user in get_client_manager_candidates(db)
    ):
        raise ValueError("现客户经理请选择系统中启用的客户专员")
    selected.client_manager = value
    selected.updated_at = business_now()
    return True


def _direction_required_total(payload) -> Optional[int]:
    if not payload.language_directions:
        return None
    return sum(item.required_count for item in payload.language_directions)


def _sync_nested(db: Session, project: InterpretationProject, payload) -> None:
    existing_translator_ids = {item.translator_id for item in project.interpreter_assignments}
    language_ids = {
        value
        for item in payload.language_directions
        for value in item.language_ids
    }
    if language_ids:
        found = {
            value for (value,) in db.query(InterpretationLanguage.id)
            .filter(InterpretationLanguage.id.in_(language_ids)).all()
        }
        if found != language_ids:
            raise ValueError("所选口译语种不存在或已失效")
    translator_ids = {item.translator_id for item in payload.interpreter_assignments}
    from interpretation_resource_selection import resolve_interpreter_resources
    translator_ids_by_resource = resolve_interpreter_resources(db,translator_ids,existing_translator_ids)

    save_interpreter_requirements(db,project,getattr(payload,'interpreter_requirements',None))
    save_client_selection(db,project,payload.interpreter_assignments,translator_ids_by_resource)

    # 先删除并落库旧关系，再按相同 sequence_no 重建，避免唯一约束下
    # SQLAlchemy 先 INSERT 后 DELETE 导致编辑已有项目时冲突。
    project.time_ranges.clear()
    project.language_directions.clear()
    project.interpreter_assignments.clear()
    db.flush()

    project.time_ranges = [
        InterpretationProjectTimeRange(sequence_no=index, **item.model_dump(exclude={'locations','location_details','language_directions'}))
        for index, item in enumerate(payload.time_ranges, start=1)
    ]
    directions = []
    for index, item in enumerate(payload.language_directions, start=1):
        direction = InterpretationProjectLanguageDirection(
            sequence_no=index,
            source_language_id=item.language_ids[0],
            target_language_id=item.language_ids[1],
            required_count=item.required_count,
        )
        direction.extra_languages = [
            InterpretationProjectDirectionExtraLanguage(
                sequence_no=language_index,
                language_id=language_id,
            )
            for language_index, language_id in enumerate(item.language_ids[2:], start=3)
        ]
        directions.append(direction)
    project.language_directions = directions
    save_schedule_groups(db, project, payload.time_ranges)
    translators={row.id:row for row in db.query(Translator).filter(Translator.id.in_(set(translator_ids_by_resource.values())))} if translator_ids_by_resource else {}
    if set(translator_ids_by_resource.values())-translators.keys():
        raise ValueError('所选译员关联已失效，请重新选择')
    project.interpreter_assignments = [
        InterpretationProjectInterpreter(sequence_no=index,translator=translators[translator_ids_by_resource[item.translator_id]], **{**item.model_dump(exclude={'client_selected','contract_path','language_ids','rates','has_overtime','overtime'}),'translator_id':translator_ids_by_resource[item.translator_id]})
        for index, item in enumerate(payload.interpreter_assignments, start=1)
    ]
    save_lifecycle(db,project,payload.interpreter_assignments,translator_ids_by_resource)
    attach_lifecycle(db,[project])
    # 实际服务 autoflush=False；状态及通知读取姓名、客户选定前必须完成本事务内的同步。
    # flush 不提交事务，后续校验失败时仍与项目资料一起回滚。
    db.flush()


def create_interpretation_project(
    db: Session, payload: InterpretationProjectCreate, created_by: Optional[UUID],
    idempotency_key: Optional[str] = None,
    operation_source: str = "project_form",
) -> InterpretationProject:
    data = payload.model_dump(exclude=NESTED_FIELDS)
    data["required_interpreter_count"] = _direction_required_total(payload)
    _resolve_client(db, data)
    if "current_client_manager" in payload.model_fields_set:
        update_interpretation_client_manager(db, data.get("client_id"), data.get("sub_client_id"), data.get("current_client_manager"))
    from project_client_contact_details import save_project_contact_details
    save_project_contact_details(db,data)
    for key in WRITE_ONLY_CLIENT_FIELDS:
        data.pop(key, None)
    order_no = generate_interpretation_order_no(db)
    data["email_subject_preview"] = normalize_email_subject_order_no(
        data.get("email_subject_preview"), order_no
    )
    project = InterpretationProject(
        order_no=order_no,
        created_by=created_by,
        idempotency_key=idempotency_key,
        **data,
    )
    db.add(project)
    db.flush()
    from project_client_manager import apply as apply_client_manager
    apply_client_manager(db, 'interpretation', project, payload.client_manager_id, payload.client_manager_change_reason, created_by, creating=True)
    initial_status_event=InterpretationProjectStatusHistory(
        project_id=project.id,
        from_status=None,
        to_status=project.project_status,
        effective_on=project_progress_datetime(business_now()),
        changed_at=project_progress_datetime(business_now()),
        changed_by=created_by,
        change_note=payload.status_change_reason if project.project_status in {'partially_cancelled','cancelled'} else None,
    )
    db.add(initial_status_event)
    from project_workbench_service import assignment_map_from_payload, ensure_project_responsibilities, validate_assignment_map
    assignments = assignment_map_from_payload(payload.role_assignments)
    validate_assignment_map(db, assignments)
    ensure_project_responsibilities(db, 'interpretation', project.id, assignments)
    _sync_nested(db, project, payload)
    if project.project_status in {'partially_cancelled','cancelled'}:
        initial_status_event.change_note=prepare_cancellation(db,project,project.project_status,payload.cancellation_details,payload.status_change_reason)
        store_cancellation(db,project,initial_status_event,payload.cancellation_details,payload.status_change_reason)
    from interpretation_candidate_status import apply as apply_candidate_status
    old_status=project.project_status
    apply_candidate_status(db,project,set())
    attach_client_selection(db,[project])
    apply_contract_status(project,(False,False))
    if project.project_status!=old_status:
        db.add(InterpretationProjectStatusHistory(project_id=project.id,from_status=old_status,
            to_status=project.project_status,effective_on=project_progress_datetime(business_now()),changed_by=created_by,
            changed_at=project_progress_datetime(business_now()),
            change_note='保存译员安排后自动调整项目状态'))
    _save_finance_draft(db, project, payload.finance_draft, created_by)
    project.updated_at = project_progress_datetime(business_now())
    record_project_operation(
        db, project_type="interpretation", operation_type="create", project=project,
        actor_user_id=created_by, operation_source=operation_source,
        snapshot_extra={'work_report_required': True} if operation_source == 'project_form' else None,
    )
    db.commit()
    return get_interpretation_project(db, project.id)


def update_interpretation_project(
    db: Session, project_id: UUID, payload: InterpretationProjectUpdate,
    changed_by: Optional[UUID] = None,
) -> Optional[InterpretationProject]:
    project = get_interpretation_project(db, project_id)
    if not project:
        return None
    data = payload.model_dump(exclude=NESTED_FIELDS | {VERSION_FIELD})
    if 'contract_path' not in payload.model_fields_set:
        data.pop('contract_path', None)
    if payload.finance_draft is not None:
        _resolve_client(db, data)
        client_ids = {value for value in (project.client_id, data.get('client_id')) if value}
        if client_ids:
            db.query(Client).filter(Client.id.in_(client_ids)).order_by(Client.id).with_for_update().all()
    db.query(InterpretationProject).filter(InterpretationProject.id == project_id).with_for_update().populate_existing().one()
    assert_fresh(project, payload.expected_updated_at)
    if 'client_manager_id' in payload.model_fields_set:
        from project_client_manager import apply as apply_client_manager
        apply_client_manager(db, 'interpretation', project, payload.client_manager_id, payload.client_manager_change_reason, changed_by)
    data["required_interpreter_count"] = _direction_required_total(payload)
    if payload.finance_draft is None:
        _resolve_client(db, data)
    if "current_client_manager" in payload.model_fields_set:
        target_client_id = data.get("client_id") or project.client_id
        target_sub_client_id = data.get("sub_client_id") if data.get("client_id") else project.sub_client_id
        if target_client_id:
            update_interpretation_client_manager(db, target_client_id, target_sub_client_id, data.get("current_client_manager"))
    from project_client_contact_details import save_project_contact_details
    save_project_contact_details(db,data)
    for key in WRITE_ONLY_CLIENT_FIELDS:
        data.pop(key, None)
    previous_status = project.project_status
    before_contract=contract_signature(project)
    previous_contract_path=project.contract_path
    previous_interpreter_paths={str(row.translator_id):getattr(row,'contract_path','') for row in project.interpreter_assignments}
    status_event=None
    from interpretation_candidate_status import selected_ids,roster,apply as apply_candidate_status
    previous_selected=selected_ids(db,project)
    previous_roster=roster(project)
    previous_roster_names=[row.translator_name for row in project.interpreter_assignments]
    previous_selected_names=[row.translator_name for row in project.interpreter_assignments if row.translator_id in previous_selected]
    for key, value in data.items():
        setattr(project, key, value)
    _sync_nested(db, project, payload)
    roster_change=apply_candidate_status(db,project,previous_selected,previous_roster)
    current_selected=selected_ids(db,project)
    selection_changed=current_selected!=previous_selected
    contract_changed=previous_contract_path!=project.contract_path or any(getattr(row,'contract_path','')!=previous_interpreter_paths.get(str(row.translator_id),'') for row in project.interpreter_assignments)
    contract_reason=apply_contract_status(project,before_contract,force=True) if contract_changed else None
    if project.project_status != previous_status or roster_change or selection_changed:
        from interpretation_status_notice import automatic_reason
        reason=prepare_cancellation(db,project,project.project_status,payload.cancellation_details,payload.status_change_reason) if project.project_status in {'partially_cancelled','cancelled'} and previous_status!=project.project_status else contract_reason or (automatic_reason(project,roster_change,previous_roster_names,previous_selected_names) if roster_change or selection_changed else (payload.status_change_reason or '').strip() or automatic_reason(project))
        status_event=InterpretationProjectStatusHistory(
            project_id=project.id,
            from_status=previous_status,
            to_status=project.project_status,
            effective_on=project_progress_datetime(business_now()),
            changed_at=project_progress_datetime(business_now()),
            changed_by=changed_by,
            change_note=reason,
        )
        db.add(status_event)
        if project.project_status in {'partially_cancelled','cancelled'} and previous_status!=project.project_status:store_cancellation(db,project,status_event,payload.cancellation_details,payload.status_change_reason)
    from project_workbench_service import assignment_map_from_payload, ensure_active_project_responsibilities, validate_assignment_map
    assignments = assignment_map_from_payload(payload.role_assignments) if 'role_assignments' in payload.model_fields_set else None
    validate_assignment_map(db, assignments)
    ensure_active_project_responsibilities(db, 'interpretation', project.id, project.project_status, assignments)
    _save_finance_draft(db, project, payload.finance_draft, changed_by)
    project.updated_at = project_progress_datetime(business_now())
    db.flush()
    contract_notifications=notify_contracts(db,project,previous_selected,current_selected,status_event.id if status_event else project.updated_at.isoformat())
    if project.project_status=='client_interpreter_connected' and previous_status!=project.project_status:
        from interpretation_lifecycle import recipients,notify
        manager,_=recipients(db,project)
        contract_notifications+=notify(db,project,[manager],str(status_event.id)+':handoff','请提供项目资料及译员联系方式，双方确认时间、地点；项目待执行、进行中和结束后均需持续跟进。')
    db.commit()
    if contract_notifications:
        from project_chat_crud import _push_notifications
        _push_notifications(contract_notifications)
    result=get_interpretation_project(db, project.id)
    result.status_change_id=status_event.id if status_event else None
    return result


def update_interpretation_project_status(
    db: Session,
    project_id: UUID,
    project_status: str,
    effective_on: Optional[datetime] = None,
    change_note: Optional[str] = None,
    changed_by: Optional[UUID] = None,
    progress_only: bool = False,
    cancellation_details=None,
    commit=True,
    status_event_id=None,
) -> Optional[InterpretationProject]:
    project = get_interpretation_project(db, project_id)
    if not project:
        return None
    original_note=change_note
    if not progress_only and project_status in {'partially_cancelled','cancelled'} and project.project_status!=project_status:
        change_note=prepare_cancellation(db,project,project_status,cancellation_details,change_note)
    if progress_only and project_status != project.project_status:
        reached_status = db.query(InterpretationProjectStatusHistory.id).filter(
            InterpretationProjectStatusHistory.project_id == project.id,
            InterpretationProjectStatusHistory.to_status == project_status,
        ).first()
        if reached_status is None:
            raise ValueError("只能为项目已经流转到的状态补充具体进度")
    if not progress_only and project.project_status == project_status and not change_note:
        return project
    previous_status = project.project_status
    if not progress_only:
        project.project_status = project_status
    project.updated_at = project_progress_datetime(business_now())
    status_event=InterpretationProjectStatusHistory(
        **({'id':status_event_id} if status_event_id else {}),
        project_id=project.id,
        from_status=project_status if progress_only else previous_status,
        to_status=project_status,
        effective_on=project_progress_datetime(effective_on or business_now()),
        changed_at=project_progress_datetime(business_now()),
        changed_by=changed_by,
        change_note=change_note,
    )
    db.add(status_event)
    if not progress_only and project_status in {'partially_cancelled','cancelled'} and previous_status!=project_status:store_cancellation(db,project,status_event,cancellation_details,original_note)
    if not progress_only:
        from project_workbench_service import ensure_active_project_responsibilities
        ensure_active_project_responsibilities(db, 'interpretation', project.id, project_status)
    db.flush()
    handoff_notes=[]
    if not progress_only and project_status=='client_interpreter_connected' and previous_status!=project_status:
        from interpretation_lifecycle import recipients,notify
        manager,_=recipients(db,project)
        handoff_notes=notify(db,project,[manager],str(status_event.id)+':handoff','请提供项目资料及译员联系方式，双方确认时间、地点；项目待执行、进行中和结束后均需持续跟进。')
    if not commit:
        db.flush()
        return project
    db.commit()
    if handoff_notes:
        from project_chat_crud import _push_notifications
        _push_notifications(handoff_notes)
    result=get_interpretation_project(db, project.id)
    result.status_change_id=status_event.id if not progress_only and previous_status!=project_status else None
    return result


def list_interpretation_project_status_history(db: Session, project_id: UUID) -> list[dict]:
    rows = (
        db.query(InterpretationProjectStatusHistory)
        .filter(InterpretationProjectStatusHistory.project_id == project_id)
        .order_by(
            InterpretationProjectStatusHistory.effective_on.desc(),
            InterpretationProjectStatusHistory.changed_at.desc(),
        )
        .all()
    )
    users = {row.changed_by: db.get(AppUser, row.changed_by) for row in rows if row.changed_by}
    return [{
        "id": row.id,
        "project_id": row.project_id,
        "from_status": row.from_status,
        "to_status": row.to_status,
        "effective_on": row.effective_on,
        "changed_at": row.changed_at,
        "changed_by": row.changed_by,
        "changed_by_name": (
            getattr(users.get(row.changed_by), "full_name", None)
            or getattr(users.get(row.changed_by), "username", None)
        ),
        "change_note": row.change_note,
    } for row in rows]


def delete_interpretation_project(
    db: Session, project_id: UUID, *, actor_user_id: Optional[UUID] = None,
    operation_source: str = "project_delete",
) -> bool:
    project = db.query(InterpretationProject).filter(InterpretationProject.id == project_id).first()
    if not project:
        return False
    from project_workbench_service import cancel_pending_project_handovers
    cancel_pending_project_handovers(db, 'interpretation', project_id)
    record_project_operation(
        db, project_type="interpretation", operation_type="delete", project=project,
        actor_user_id=actor_user_id, operation_source=operation_source,
    )
    db.delete(project)
    db.commit()
    return True


def ensure_interpretation_project_for_consultation(
    db: Session,
    consultation: Consultation,
    created_by: Optional[UUID],
    *,
    order_no: Optional[str] = None,
    project_name: Optional[str] = None,
    customer_order_no: Optional[str] = None,
    email_subject_preview: Optional[str] = None,
) -> tuple[InterpretationProject, bool]:
    existing = db.query(InterpretationProject).filter(
        InterpretationProject.consultation_id == consultation.id
    ).first()
    if existing:
        if project_name is not None:
            existing.project_name = project_name
        if customer_order_no is not None:
            existing.customer_order_no = customer_order_no
        if email_subject_preview is not None:
            existing.email_subject_preview = email_subject_preview
        db.flush()
        return existing, False
    translation_project = db.query(TranslationProject.id).filter(
        TranslationProject.consultation_id == consultation.id
    ).first()
    if translation_project:
        raise ValueError("该咨询已生成笔译项目，不能再生成口译项目")
    project = InterpretationProject(
        order_no=order_no or generate_interpretation_order_no(db),
        project_name=project_name,
        consultation_id=consultation.id,
        client_id=consultation.client_id,
        project_status="initial_follow_up",
        customer_consultation_time=consultation.consultation_time,
        customer_confirmation_time=datetime.now(),
        customer_order_no=customer_order_no,
        email_subject_preview=email_subject_preview,
        created_by=created_by,
    )
    db.add(project)
    db.flush()
    from project_client_manager import apply as apply_client_manager
    apply_client_manager(db, 'interpretation', project, None, None, created_by, creating=True)
    record_project_operation(
        db, project_type="interpretation", operation_type="create", project=project,
        actor_user_id=created_by, operation_source="consultation_confirmation",
    )
    return project, True


def validate_consultation_project_type_change(
    db: Session, consultation_id: UUID, target_type: Optional[str]
) -> None:
    has_interpretation = db.query(InterpretationProject.id).filter(
        InterpretationProject.consultation_id == consultation_id
    ).first()
    has_translation = db.query(TranslationProject.id).filter(
        TranslationProject.consultation_id == consultation_id
    ).first()
    if has_interpretation and not is_interpretation_type(target_type):
        raise ValueError("该咨询已生成口译项目，不能修改为其他咨询类型")
    if has_translation and is_interpretation_type(target_type):
        raise ValueError("该咨询已生成笔译项目，不能修改为口译项目")
