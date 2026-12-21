"""招聘项目查询、编号、命名及咨询联动。"""

from __future__ import annotations
from search_matching import keyword_ilike, keyword_like, keyword_or

from datetime import datetime, time
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, literal, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload
from utils import normalize_email_subject_order_no
from project_audit_service import record_project_operation

from concurrency import VERSION_FIELD, assert_fresh
from annotation_progress_time import project_progress_datetime, business_now

import workflow_models  # noqa: F401  注册 TranslationProject 的既有工作流关系
from annotation_models import AnnotationProject
from interpretation_models import InterpretationLanguage, InterpretationProject
from models import AppUser, Client, Consultation, SubClient, TranslationProject
from recruitment_models import (
    RecruitmentCandidate,
    RecruitmentCandidateCommunication,
    RecruitmentCandidateInterview,
    RecruitmentProject,
    RecruitmentProjectLanguageDirection,
    RecruitmentProjectProgress,
    RecruitmentResumeSource,
)
from recruitment_schemas import (
    RecruitmentCandidateCreate,
    RecruitmentCandidateCommunicationCreate,
    RecruitmentCandidateCommunicationUpdate,
    RecruitmentCandidatePatch,
    RecruitmentCandidateUpdate,
    RecruitmentNamePreviewRequest,
    RecruitmentProgressCreate,
    RecruitmentProgressUpdate,
    RecruitmentProjectCreate,
    RecruitmentProjectUpdate,
)
from field_filtering import apply_scalar_specs, blank_condition


RECRUITMENT_TYPE_VALUES = {"招聘项目", "recruitment", "招聘"}
DEFAULT_CLIENT_MANAGER_NAME = "欧阳靖琳"
DEFAULT_RESUME_SOURCES = ("BOSS", "智联", "小红书", "微信", "广外校友推荐")
NESTED_FIELDS = {"client_manager_change_reason", "language_directions", "role_assignments", "cancellation_reason"}
WRITE_ONLY_CLIENT_FIELDS = {"sub_client_short_name", "second_sub_client_short_name", "sub_client_name", "client_name", "client_short_name", "client_code", "manager_contact", "client_contact_method", "client_contact_description", "client_contact_version"}


def is_recruitment_type(value: Optional[str]) -> bool:
    return (value or "").strip() in RECRUITMENT_TYPE_VALUES


def generate_recruitment_order_no(db: Session, current_time: Optional[datetime] = None) -> str:
    now = current_time or datetime.now(ZoneInfo("Asia/Hong_Kong"))
    date_text = now.strftime("%y%m%d")
    prefix = f"HP-{date_text}-"
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"recruitment-order:{date_text}"},
        )
    last = (
        db.query(RecruitmentProject.order_no)
        .filter(keyword_like(RecruitmentProject.order_no, f"{prefix}%"))
        .order_by(RecruitmentProject.order_no.desc())
        .limit(1)
        .scalar()
    )
    sequence = 1
    if last:
        try:
            sequence = int(last.partition(".")[0].rsplit("-", 1)[-1]) + 1
        except ValueError:
            sequence = 1
    from business_numbering import allocate
    return allocate(db, 'recruitment', prefix, sequence)


def _project_list_options():
    return (
        joinedload(RecruitmentProject.client),
        joinedload(RecruitmentProject.sub_client),
        joinedload(RecruitmentProject.client_manager),
        selectinload(RecruitmentProject.language_directions).joinedload(RecruitmentProjectLanguageDirection.source_language),
        selectinload(RecruitmentProject.language_directions).joinedload(RecruitmentProjectLanguageDirection.target_language),
        selectinload(RecruitmentProject.workbench_responsibilities)
        .joinedload(workflow_models.ProjectWorkbenchResponsibility.assignee),
    )


def _project_detail_options():
    return (
        *_project_list_options(),
        selectinload(RecruitmentProject.progress_records).joinedload(RecruitmentProjectProgress.operator),
        selectinload(RecruitmentProject.candidates).joinedload(RecruitmentCandidate.owner),
        selectinload(RecruitmentProject.candidates).joinedload(RecruitmentCandidate.resume_source),
        selectinload(RecruitmentProject.candidates).selectinload(RecruitmentCandidate.communications),
    )


def get_recruitment_project(db: Session, project_id: UUID) -> Optional[RecruitmentProject]:
    return db.query(RecruitmentProject).options(*_project_detail_options()).filter(RecruitmentProject.id == project_id).first()


def _apply_filters(
    query,
    *,
    keyword=None,
    project_status=None,
    client_id=None,
    sub_client_id=None,
    language_id=None,
    client_manager_id=None,
    employment_date_start=None,
    employment_date_end=None,
    target_onboard_date_start=None,
    target_onboard_date_end=None,
    created_date_start=None,
    created_date_end=None,
    field_filters=None,
):
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(RecruitmentProject.order_no, _search_part),
            keyword_ilike(RecruitmentProject.project_name, _search_part),
            keyword_ilike(RecruitmentProject.position_title, _search_part),
            keyword_ilike(RecruitmentProject.job_description, _search_part),
            keyword_ilike(RecruitmentProject.work_location, _search_part),
            keyword_ilike(RecruitmentProject.customer_order_no, _search_part),
            keyword_ilike(Client.client_name, _search_part),
            keyword_ilike(Client.client_short_name, _search_part),
            keyword_ilike(SubClient.client_name, _search_part),
            keyword_ilike(SubClient.client_short_name, _search_part),
        ), pattern))
    if project_status:
        query = query.filter(RecruitmentProject.project_status == project_status)
    if client_id:
        query = query.filter(RecruitmentProject.client_id == client_id)
    if sub_client_id:
        query = query.filter(RecruitmentProject.sub_client_id == sub_client_id)
    if language_id:
        query = query.join(
            RecruitmentProjectLanguageDirection,
            RecruitmentProjectLanguageDirection.project_id == RecruitmentProject.id,
        ).filter(or_(
            RecruitmentProjectLanguageDirection.source_language_id == language_id,
            RecruitmentProjectLanguageDirection.target_language_id == language_id,
        ))
    if client_manager_id:
        query = query.filter(RecruitmentProject.client_manager_id == client_manager_id)
    if employment_date_start:
        query = query.filter(RecruitmentProject.employment_end >= employment_date_start)
    if employment_date_end:
        query = query.filter(RecruitmentProject.employment_start <= employment_date_end)
    if target_onboard_date_start:
        query = query.filter(RecruitmentProject.target_onboard_date >= target_onboard_date_start)
    if target_onboard_date_end:
        query = query.filter(RecruitmentProject.target_onboard_date <= target_onboard_date_end)
    if created_date_start:
        query = query.filter(RecruitmentProject.created_at >= datetime.combine(created_date_start, time.min))
    if created_date_end:
        query = query.filter(RecruitmentProject.created_at <= datetime.combine(created_date_end, time.max))
    field_filters = field_filters or {}
    if "project_subtype" in field_filters:
        from pricing_scope_metadata import PricingScopeMetadata, ready
        subtype = literal(None)
        if ready(query.session):
            query = query.outerjoin(PricingScopeMetadata, and_(
                PricingScopeMetadata.kind == "recruitment_project",
                PricingScopeMetadata.entity_id == RecruitmentProject.id,
            ))
            subtype = PricingScopeMetadata.payload["project_subtype"].as_string()
        query = apply_scalar_specs(query, field_filters, {"project_subtype": (subtype, "string")})
    query = apply_scalar_specs(query, field_filters, {
        "order_no": (RecruitmentProject.order_no, "string"),
        "project_name": (RecruitmentProject.project_name, "string"),
        "job_description": (RecruitmentProject.job_description, "string"),
        "position_title": (RecruitmentProject.position_title, "string"),
        "client_manager_id": (RecruitmentProject.client_manager_id, "uuid"),
        "project_status": (RecruitmentProject.project_status, "string"),
        "contact_name": (RecruitmentProject.contact_name, "string"),
        "customer_order_no": (RecruitmentProject.customer_order_no, "string"),
        "target_onboard_date": (RecruitmentProject.target_onboard_date, "date"),
        "work_location": (RecruitmentProject.work_location, "string"),
        "service_fee_amount": (RecruitmentProject.service_fee_amount, "number"),
        "customer_consultation_time": (RecruitmentProject.customer_consultation_time, "datetime"),
        "customer_confirmation_time": (RecruitmentProject.customer_confirmation_time, "datetime"),
        "remarks": (RecruitmentProject.remarks, "string"),
        "created_at": (RecruitmentProject.created_at, "datetime"),
        "updated_at": (RecruitmentProject.updated_at, "datetime"),
    })
    for field, descriptor in field_filters.items():
        empty = descriptor.get("op") == "is_empty"
        if field in {"client_short_name", "client_code", "client_name", "client_domain"}:
            parent_column, sub_column = {
                "client_short_name": (Client.client_short_name, SubClient.client_short_name),
                "client_code": (Client.client_code, SubClient.sub_client_code),
                "client_name": (Client.client_name, SubClient.client_name),
                "client_domain": (func.concat_ws(" / ", func.nullif(Client.field_level1, ''), func.nullif(Client.field_level2, '')), func.concat_ws(" / ", func.nullif(SubClient.field_level1, ''), func.nullif(SubClient.field_level2, ''))),
            }[field]
            if empty:
                query = query.filter(blank_condition(func.coalesce(func.nullif(sub_column, ''), parent_column)))
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(keyword_or(lambda _search_part: or_(keyword_ilike(parent_column, _search_part), keyword_ilike(sub_column, _search_part)), pattern))
        elif field == "language_id":
            if empty:
                query = query.filter(~RecruitmentProject.language_directions.any())
                continue
            values = [UUID(str(value)) for value in descriptor.get("value") or []]
            query = query.join(RecruitmentProjectLanguageDirection, RecruitmentProjectLanguageDirection.project_id == RecruitmentProject.id).filter(or_(RecruitmentProjectLanguageDirection.source_language_id.in_(values), RecruitmentProjectLanguageDirection.target_language_id.in_(values)))
        elif field in {"headcount", "employment_period"}:
            lower = descriptor.get("min", descriptor.get("from"))
            upper = descriptor.get("max", descriptor.get("to"))
            if field == "headcount":
                if empty:
                    query = query.filter(RecruitmentProject.headcount_min.is_(None), RecruitmentProject.headcount_max.is_(None))
                if lower not in (None, ""):
                    query = query.filter(RecruitmentProject.headcount_max >= int(lower))
                if upper not in (None, ""):
                    query = query.filter(RecruitmentProject.headcount_min <= int(upper))
            else:
                if empty:
                    query = query.filter(RecruitmentProject.employment_start.is_(None), RecruitmentProject.employment_end.is_(None))
                if lower:
                    query = query.filter(RecruitmentProject.employment_end >= datetime.fromisoformat(str(lower)).date())
                if upper:
                    query = query.filter(RecruitmentProject.employment_start <= datetime.fromisoformat(str(upper)).date())
        elif field == "candidate_count":
            candidate_count = select(func.count(RecruitmentCandidate.id)).where(RecruitmentCandidate.project_id == RecruitmentProject.id).correlate(RecruitmentProject).scalar_subquery()
            if empty:
                query = query.filter(candidate_count.is_(None))
            if descriptor.get("min") not in (None, ""):
                query = query.filter(candidate_count >= int(descriptor["min"]))
            if descriptor.get("max") not in (None, ""):
                query = query.filter(candidate_count <= int(descriptor["max"]))
    return query


def get_recruitment_projects(db: Session, *, skip=0, limit=100, extra_options=(), project_ids=None, **filters) -> list[RecruitmentProject]:
    candidate_count = (
        select(func.count(RecruitmentCandidate.id))
        .where(RecruitmentCandidate.project_id == RecruitmentProject.id)
        .correlate(RecruitmentProject)
        .scalar_subquery()
    )
    query = (
        db.query(
            RecruitmentProject,
            candidate_count.label("candidate_count"),
            func.count(RecruitmentProject.id).over().label("_page_total"),
        )
        .options(*_project_list_options(), *extra_options)
        .outerjoin(Client, RecruitmentProject.client_id == Client.id)
        .outerjoin(SubClient, RecruitmentProject.sub_client_id == SubClient.id)
    )
    if project_ids is not None:
        query = query.filter(RecruitmentProject.id.in_(project_ids))
    rows = (
        _apply_filters(query, **filters)
        .distinct()
        .order_by(RecruitmentProject.created_at.desc(), RecruitmentProject.id.desc())
        .offset(skip).limit(limit).all()
    )
    projects = []
    for project, count, page_total in rows:
        project.__dict__["_candidate_count"] = int(count or 0)
        project.__dict__["_page_total"] = int(page_total or 0)
        projects.append(project)
    from project_client_name_path import attach_client_name_paths
    attach_client_name_paths(db, projects)
    return projects


def recruitment_project_families(db: Session, skip=0, limit=100, **filters):
    """先按命中项目的母单分页，再批量载入当前页的母单与命中子单。"""
    from sqlalchemy import String, cast
    from sqlalchemy.orm import aliased
    from pagination_schemas import resolve_page_total

    project = RecruitmentProject
    parent = aliased(project)
    key = project.idempotency_key
    # SQLite 存储无连字符 UUID，PostgreSQL 转成文本后带连字符。
    parent_key = func.replace(func.substr(key, len(DISPATCH_KEY) + 1, 36), '-', '')
    matches = (db.query(project.id.label('item_id'), func.coalesce(parent.id, project.id).label('root_id'))
               .select_from(project)
               .outerjoin(parent, and_(key.startswith(DISPATCH_KEY),
                          parent_key == func.replace(cast(parent.id, String), '-', '')))
               .outerjoin(Client, project.client_id == Client.id)
               .outerjoin(SubClient, project.sub_client_id == SubClient.id))
    matched = _apply_filters(matches, **filters).distinct().subquery()
    roots = select(matched.c.root_id)
    items = get_recruitment_projects(db, project_ids=roots, skip=skip, limit=limit)
    total = resolve_page_total(items, skip, lambda: db.query(func.count(func.distinct(matched.c.root_id))).scalar())
    if items:
        by_id = {p.id: p for p in items}
        for item in items:
            item.sub_orders = []
        child_ids = select(matched.c.item_id).where(matched.c.root_id.in_(list(by_id)),
                                                    matched.c.item_id != matched.c.root_id)
        children = get_recruitment_projects(db, project_ids=child_ids, limit=None)
        for child in sorted(children, key=lambda p: p.idempotency_key):
            by_id[UUID(child.idempotency_key.split(':')[1])].sub_orders.append(child)
    return dict(items=items, total=total)


def count_recruitment_projects(db: Session, **filters) -> int:
    query = (
        db.query(RecruitmentProject.id)
        .outerjoin(Client, RecruitmentProject.client_id == Client.id)
        .outerjoin(SubClient, RecruitmentProject.sub_client_id == SubClient.id)
    )
    return _apply_filters(query, **filters).distinct().count()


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
        registration_source="recruitment",
    )
    if client_id:
        data["client_id"] = client_id
    if sub_client_id:
        data["sub_client_id"] = sub_client_id


def _unique_active_user_by_name(db: Session, name: Optional[str]) -> Optional[AppUser]:
    if not name or not name.strip():
        return None
    rows = db.query(AppUser).filter(
        AppUser.is_active.is_(True),
        func.lower(func.trim(AppUser.full_name)) == name.strip().lower(),
    ).limit(2).all()
    return rows[0] if len(rows) == 1 else None


def _set_client_manager(db: Session, data: dict, existing: Optional[RecruitmentProject] = None) -> None:
    manager_id = data.get("client_manager_id")
    manager = None
    if manager_id:
        manager = db.query(AppUser).filter(AppUser.id == manager_id).first()
        if not manager:
            raise ValueError("所选现客户经理不存在")
    elif existing is None:
        manager = _unique_active_user_by_name(db, DEFAULT_CLIENT_MANAGER_NAME)
        data["client_manager_id"] = manager.id if manager else None
    if manager:
        data["client_manager_name_snapshot"] = manager.full_name or manager.username
    elif existing is not None and "client_manager_id" in data and not manager_id:
        data["client_manager_name_snapshot"] = None


def _sync_languages(db: Session, project: RecruitmentProject, payload) -> None:
    language_ids = {
        language_id
        for item in payload.language_directions
        for language_id in (item.source_language_id, item.target_language_id)
        if language_id
    }
    if language_ids:
        found = {
            language_id for (language_id,) in db.query(InterpretationLanguage.id)
            .filter(InterpretationLanguage.id.in_(language_ids)).all()
        }
        if found != language_ids:
            raise ValueError("所选语种不存在或已失效")
    project.language_directions.clear()
    db.flush()
    project.language_directions = [
        RecruitmentProjectLanguageDirection(sequence_no=index, **item.model_dump())
        for index, item in enumerate(payload.language_directions, start=1)
    ]


def _add_progress(
    db: Session,
    project: RecruitmentProject,
    *,
    operator_id: Optional[UUID],
    from_status: Optional[str] = None,
    to_status: Optional[str] = None,
    note: Optional[str] = None,
    is_system: bool = True,
    occurred_at: Optional[datetime] = None,
) -> RecruitmentProjectProgress:
    record = RecruitmentProjectProgress(
        project=project,
        operator_id=operator_id,
        from_status=from_status,
        to_status=to_status,
        note=note,
        is_system=is_system,
        occurred_at=occurred_at or datetime.now(),
    )
    db.add(record)
    return record


def _fallback_recruitment_project_name(db: Session, project: RecruitmentProject) -> str:
    existing = (project.project_name or "").strip()
    if existing:
        return existing
    client_label = ""
    if project.sub_client_id:
        sub = db.get(SubClient, project.sub_client_id)
        if sub:
            client_label = (sub.client_short_name or sub.client_name or "").strip()
    if not client_label and project.client_id:
        client = db.get(Client, project.client_id)
        if client:
            client_label = (client.client_short_name or client.client_name or "").strip()
    position = (project.position_title or "").strip()
    parts = [part for part in (client_label, position) if part]
    return "-".join(parts) if parts else project.order_no


def create_recruitment_project(
    db: Session, payload: RecruitmentProjectCreate, created_by: Optional[UUID],
    idempotency_key: Optional[str] = None,
    operation_source: str = "project_form",
) -> RecruitmentProject:
    if payload.project_status == 'cancelled' and not (payload.cancellation_reason or '').strip():
        raise ValueError('项目取消时请填写原因')
    data = payload.model_dump(exclude=NESTED_FIELDS | {'finance_draft'})
    _resolve_client(db, data)
    from project_client_contact_details import save_project_contact_details
    save_project_contact_details(db,data)
    for key in WRITE_ONLY_CLIENT_FIELDS:
        data.pop(key, None)
    data['client_manager_id'] = payload.client_manager_id or created_by
    _set_client_manager(db, data)
    order_no = generate_recruitment_order_no(db)
    data["email_subject_preview"] = normalize_email_subject_order_no(
        data.get("email_subject_preview"), order_no
    )
    project = RecruitmentProject(
        order_no=order_no, created_by=created_by,
        idempotency_key=idempotency_key, **data,
    )
    db.add(project)
    db.flush()
    if not (project.project_name or "").strip():
        project.project_name = _fallback_recruitment_project_name(db, project)
        db.flush()
    from project_client_manager import apply as apply_client_manager
    apply_client_manager(db, 'recruitment', project, payload.client_manager_id, payload.client_manager_change_reason, created_by, creating=True)
    from project_workbench_service import assignment_map_from_payload, ensure_project_responsibilities, validate_assignment_map
    assignments = assignment_map_from_payload(payload.role_assignments)
    validate_assignment_map(db, assignments)
    ensure_project_responsibilities(db, 'recruitment', project.id, assignments)
    _sync_languages(db, project, payload)
    _add_progress(db, project, operator_id=created_by, to_status=project.project_status, note=payload.cancellation_reason.strip() if project.project_status=='cancelled' else "创建招聘项目",is_system=project.project_status!='cancelled')
    record_project_operation(
        db, project_type="recruitment", operation_type="create", project=project,
        actor_user_id=created_by, operation_source=operation_source,
        snapshot_extra={'work_report_required': True} if operation_source == 'project_form' else None,
    )
    finance = getattr(payload, 'finance_draft', None)
    if finance is not None:
        from business_finance import save_finance
        db.flush()
        save_finance('recruitment', project.id, finance, db, db.get(AppUser, created_by))
    db.commit()
    return get_recruitment_project(db, project.id)


def update_recruitment_project(
    db: Session, project_id: UUID, payload: RecruitmentProjectUpdate, operator_id: Optional[UUID]
) -> Optional[RecruitmentProject]:
    project = get_recruitment_project(db, project_id)
    if not project:
        return None
    db.query(RecruitmentProject).filter(RecruitmentProject.id == project_id).with_for_update().populate_existing().one()
    assert_fresh(project, payload.expected_updated_at)
    if 'client_manager_id' in payload.model_fields_set:
        from project_client_manager import apply as apply_client_manager
        apply_client_manager(db, 'recruitment', project, payload.client_manager_id, payload.client_manager_change_reason, operator_id)
    old_status = project.project_status
    if old_status != payload.project_status and payload.project_status == 'cancelled' and not (payload.cancellation_reason or '').strip():
        raise ValueError('项目取消时请填写原因')
    data = payload.model_dump(exclude=NESTED_FIELDS | {VERSION_FIELD})
    for field in ('contract_path', 'project_subtype', 'social_post_request', 'resource_request',
                  'tax_prices', 'service_fee_type', 'service_fee_currency', 'service_fee_amount',
                  'service_fee_rate', 'service_fee_multiplier', 'service_fee_note'):
        if field not in payload.model_fields_set:
            data.pop(field, None)
    # 来源咨询一经建项即不可通过普通编辑解绑或换绑。
    data.pop("consultation_id", None)
    _resolve_client(db, data)
    from project_client_contact_details import save_project_contact_details
    save_project_contact_details(db,data)
    for key in WRITE_ONLY_CLIENT_FIELDS:
        data.pop(key, None)
    if 'client_manager_id' not in payload.model_fields_set:
        data.pop('client_manager_id', None)
    _set_client_manager(db, data, existing=project)
    for key, value in data.items():
        setattr(project, key, value)
    from project_workbench_service import assignment_map_from_payload, ensure_active_project_responsibilities, validate_assignment_map
    assignments = assignment_map_from_payload(payload.role_assignments) if 'role_assignments' in payload.model_fields_set else None
    validate_assignment_map(db, assignments)
    ensure_active_project_responsibilities(db, 'recruitment', project.id, project.project_status, assignments)
    _sync_languages(db, project, payload)
    if old_status != project.project_status:
        _add_progress(
            db, project, operator_id=operator_id, from_status=old_status,
            to_status=project.project_status, note=payload.cancellation_reason.strip() if project.project_status=='cancelled' else "项目状态变更",is_system=project.project_status!='cancelled',
        )
    project.updated_at = datetime.now()
    db.commit()
    return get_recruitment_project(db, project.id)


def update_recruitment_project_status(
    db: Session, project_id: UUID, project_status: str, operator_id: Optional[UUID],
    *, note: Optional[str] = None, occurred_at: Optional[datetime] = None,
    expected_updated_at: Optional[datetime] = None,
) -> Optional[RecruitmentProject]:
    project = get_recruitment_project(db, project_id)
    if not project:
        return None
    if expected_updated_at is not None:
        db.query(RecruitmentProject).filter_by(id=project_id).with_for_update().populate_existing().one()
        assert_fresh(project, expected_updated_at)
    old_status = project.project_status
    if old_status != project_status and project_status=='cancelled' and not (note or '').strip():
        raise ValueError('项目取消时请填写原因')
    if old_status == project_status and not note:
        return project
    project.project_status = project_status
    project.updated_at = project_progress_datetime(business_now())
    from project_workbench_service import ensure_active_project_responsibilities
    ensure_active_project_responsibilities(db, 'recruitment', project.id, project_status)
    _add_progress(
        db, project, operator_id=operator_id, from_status=old_status,
        to_status=project_status, note=note or "项目状态变更", is_system=not bool(note),
        occurred_at=project_progress_datetime(occurred_at) if occurred_at else project.updated_at,
    )
    db.commit()
    return get_recruitment_project(db, project.id)


DISPATCH_KEY = "dispatch-month:"


def dispatch_children(db, parent_id):
    return db.query(RecruitmentProject).filter(
        RecruitmentProject.idempotency_key.startswith(f"{DISPATCH_KEY}{parent_id}:")
    )


def dispatch_options(db, project_id, *, lock=False):
    from fastapi import HTTPException
    from business_numbering import lock_scope
    query = db.query(RecruitmentProject).filter_by(id=project_id)
    if lock:
        lock_scope(db, 'recruitment')
        query = query.with_for_update().populate_existing()
    parent = query.first()
    if not parent:
        raise HTTPException(404, '招聘项目不存在')
    if '.' in parent.order_no or parent.project_subtype != '全职外派':
        raise HTTPException(422, '仅全职外派主订单可以生成子订单')
    last = dispatch_children(db, parent.id).with_entities(RecruitmentProject.idempotency_key).order_by(
        RecruitmentProject.idempotency_key.desc()).first()
    current = business_now().strftime('%Y-%m')
    previous = last[0].rsplit(':', 1)[1] if last else None
    year, month = map(int, (previous or current).split('-'))
    following = f'{year + month // 12:04d}-{month % 12 + 1:02d}'
    return parent, {'months': [following] if previous else [current, following], 'previous': previous}


def _dispatch_number(db, parent, month, exclude=None):
    import re
    from fastapi import HTTPException
    if not re.fullmatch(r'[1-9][0-9]{3}-(0[1-9]|1[0-2])', month):
        raise HTTPException(422, '请选择有效的子订单月份')
    number = f'{parent.order_no}.{int(month[-2:]):03d}'
    query = db.query(RecruitmentProject.id).filter_by(order_no=number)
    if exclude:
        query = query.filter(RecruitmentProject.id != exclude)
    if query.first():
        raise HTTPException(409, f'子订单 {number} 已存在，不能重复使用同一月份编号')
    return number


def _remember_dispatch_order(db, parent_id, new_id=None):
    # 在首次调整月份之前记录原始生成顺序，避免修改月份或项目日期导致结算单元重排。
    from pricing_scope_metadata import read_many, write
    saved = read_many(db, 'dispatch_order', [parent_id])[parent_id].get('ids', [])
    ids = [str(uid) for uid, in dispatch_children(db, parent_id).with_entities(
        RecruitmentProject.id).order_by(RecruitmentProject.idempotency_key)]
    order = [uid for uid in saved if uid in ids]
    order.extend(uid for uid in ids if uid not in saved and uid != str(new_id))
    if new_id:
        order.append(str(new_id))
    write(db, 'dispatch_order', parent_id, {'ids': order})


DISPATCH_RESUME_FIELDS = (
    'person_id', 'candidate_name', 'contact_info', 'resume_path', 'resume_source_id',
    'stage', 'recommended_at', 'interview_at', 'offer_at', 'planned_onboard_date',
    'actual_onboard_date', 'first_interview_date', 'first_interview_details',
    'second_interview_date', 'second_interview_details', 'owner_id', 'next_follow_up_at', 'remarks',
)


def copy_dispatch_resumes(db, parent, child):
    """仅初始化空子单。共享人才档案，独立保存当月跟进、薪资和付款。"""
    from fastapi import HTTPException
    if (parent.project_subtype != '全职外派' or child.project_subtype != '全职外派'
            or not (child.idempotency_key or '').startswith(f'{DISPATCH_KEY}{parent.id}:')):
        raise HTTPException(422, '请核对全职外派母子订单关系')
    if db.query(RecruitmentCandidate.id).filter_by(project_id=child.id).first():
        raise HTTPException(409, '子订单已有简历，不能重复初始化')
    people = (db.query(RecruitmentCandidate).filter_by(project_id=parent.id)
              .options(selectinload(RecruitmentCandidate.interviews),
                       selectinload(RecruitmentCandidate.communications))
              .order_by(RecruitmentCandidate.created_at, RecruitmentCandidate.id).all())
    for source in people:
        now = project_progress_datetime(business_now())
        candidate = RecruitmentCandidate(
            id=uuid4(), project_id=child.id, created_at=now, updated_at=now,
            **{key: getattr(source, key) for key in DISPATCH_RESUME_FIELDS},
        )
        candidate.interviews = [
            RecruitmentCandidateInterview(id=uuid4(), round_no=item.round_no, interview_date=item.interview_date,
                                          details=item.details, created_at=now, updated_at=now)
            for item in source.interviews
        ]
        candidate.communications = [
            RecruitmentCandidateCommunication(id=uuid4(), sequence_no=item.sequence_no,
                communication_date=item.communication_date, details=item.details, created_at=now, updated_at=now)
            for item in source.communications
        ]
        db.add(candidate)
    db.flush()
    db.expire(child, ['candidates'])
    return len(people)


def create_dispatch_child(db, project_id, month, previous, actor_id, *, specified=False, commit=True):
    from fastapi import HTTPException
    from project_client_manager import apply as assign_manager
    from project_workbench_service import (
        assignment_map_from_payload, ensure_project_responsibilities, role_assignments_for_project,
    )
    parent, options = dispatch_options(db, project_id, lock=True)
    if previous != options['previous'] or (not specified and month not in options['months']):
        raise HTTPException(409, '可生成的月份已变化，请刷新后重试')
    number = _dispatch_number(db, parent, month)
    fields = (
        'project_name', 'job_description', 'position_title', 'headcount_min', 'headcount_max',
        'project_status', 'client_id', 'sub_client_id', 'contact_name', 'customer_order_no',
        'client_manager_id', 'client_manager_name_snapshot', 'target_onboard_type', 'target_onboard_date',
        'employment_start', 'employment_end', 'work_location', 'service_fee_type', 'service_fee_currency',
        'service_fee_amount', 'service_fee_rate', 'service_fee_multiplier', 'service_fee_note',
        'project_path', 'quotation_path', 'contract_path', 'tax_prices', 'client_source',
    )
    now = project_progress_datetime(business_now())
    child = RecruitmentProject(
        order_no=number, project_subtype='全职外派', created_by=actor_id, created_at=now, updated_at=now,
        idempotency_key=f'{DISPATCH_KEY}{parent.id}:{month}',
        email_subject_preview=normalize_email_subject_order_no(parent.email_subject_preview, number),
        **{key: getattr(parent, key) for key in fields},
    )
    child.language_directions = [
        RecruitmentProjectLanguageDirection(sequence_no=item.sequence_no, direction_type=item.direction_type,
            source_language_id=item.source_language_id, target_language_id=item.target_language_id)
        for item in parent.language_directions
    ]
    db.add(child)
    db.flush()
    _remember_dispatch_order(db, parent.id, child.id)
    copy_dispatch_resumes(db, parent, child)
    if child.client_manager_id:
        assign_manager(db, 'recruitment', child, child.client_manager_id, '沿用全职外派主单客户经理', actor_id, creating=True)
    assignments = assignment_map_from_payload(role_assignments_for_project(db, 'recruitment', parent.id))
    ensure_project_responsibilities(db, 'recruitment', child.id, assignments)
    _add_progress(db, parent, operator_id=actor_id, note=f'生成 {month} 子订单 {number}', occurred_at=now)
    _add_progress(db, child, operator_id=actor_id, to_status=child.project_status,
                  note=f'由主订单 {parent.order_no} 生成 {month} 子订单', occurred_at=now)
    record_project_operation(db, project_type='recruitment', operation_type='create', project=child,
        actor_user_id=actor_id, operation_source='dispatch_month', snapshot_extra={
            'parent_project_id': str(parent.id), 'order_month': month,
        })
    db.flush()
    result = {'id': child.id, 'order_no': number, 'month': month}
    if commit:
        db.commit()
    return result


def adjust_dispatch_month(db, project_id, month, previous, actor_id):
    from fastapi import HTTPException
    from sqlalchemy import inspect
    from dispatch_settlement import parent_id, cycle
    from recruitment_dispatch_payment import month_of, DispatchPayment
    from business_reference_prices import client_id
    from models import Client
    from incoming_payments import index
    from business_finance import record

    child = db.get(RecruitmentProject, project_id)
    if not month_of(child):
        raise HTTPException(422, '仅全职外派月度子订单可以调整月份')
    cid = client_id(child)
    if cid:
        db.query(Client.id).filter_by(id=cid).with_for_update().one()
    parent, _ = dispatch_options(db, parent_id(child), lock=True)
    child = db.query(RecruitmentProject).filter_by(id=project_id).with_for_update().populate_existing().one()
    if month_of(child) != previous or parent_id(child) != parent.id:
        raise HTTPException(409, '子订单月份已变化，请刷新后重试')
    number = _dispatch_number(db, parent, month, child.id)
    if month == previous:
        return dict(id=child.id, order_no=child.order_no, month=month)
    unit = cycle(db, child)
    if not unit or unit['units'][0]['issued']:
        raise HTTPException(409, '请先在对账窗口处理原对账单，再调整月份')
    if inspect(db.connection()).has_table(DispatchPayment.__tablename__) and db.query(
            DispatchPayment.id).filter_by(project_id=project_id).first():
        raise HTTPException(409, '该子订单已有付款请求，不能调整月份')
    payload = record(db, 'recruitment', project_id).payload
    if (str(project_id) in index(db) or payload['settlement'].get('payments')
            or (payload.get('invoice') or {}).get('invoice_status') not in (None, 'unissued')):
        raise HTTPException(409, '该子订单已有收款或开票记录，不能调整月份')
    _remember_dispatch_order(db, parent.id)
    old = child.order_no
    child.order_no = number
    child.idempotency_key = f'{DISPATCH_KEY}{parent.id}:{month}'
    child.updated_at = project_progress_datetime(business_now())
    if child.email_subject_preview:
        child.email_subject_preview = child.email_subject_preview.replace(old, number, 1)
    note = f'调整子订单月份 {previous} → {month}，订单号 {old} → {number}'
    for project in (parent, child):
        _add_progress(db, project, operator_id=actor_id, note=note, occurred_at=child.updated_at)
    record_project_operation(db, project_type='recruitment', operation_type='order_no_change', project=child,
        actor_user_id=actor_id, operation_source='dispatch_month', previous_order_no=old, change_reason=note)
    db.commit()
    return dict(id=project_id, order_no=number, month=month)


def delete_recruitment_project(
    db: Session, project_id: UUID, *, actor_user_id: Optional[UUID] = None,
    operation_source: str = "project_delete",
) -> bool:
    from business_numbering import lock_scope
    from fastapi import HTTPException
    lock_scope(db, 'recruitment')
    project = db.query(RecruitmentProject).filter(RecruitmentProject.id == project_id).with_for_update().first()
    if not project:
        return False
    from recruitment_dispatch_payment import DispatchPayment
    from sqlalchemy import inspect
    if inspect(db.connection()).has_table(DispatchPayment.__tablename__) and db.query(DispatchPayment.id).filter_by(project_id=project_id).first():
        raise HTTPException(409,'该项目已有付款请求，不能删除')
    if dispatch_children(db, project_id).first():
        raise HTTPException(409, '请先处理该招聘项目下的月度子订单')
    from project_workbench_service import cancel_pending_project_handovers
    cancel_pending_project_handovers(db, 'recruitment', project_id)
    record_project_operation(
        db, project_type="recruitment", operation_type="delete", project=project,
        actor_user_id=actor_user_id, operation_source=operation_source,
    )
    db.delete(project)
    db.commit()
    return True


def _direction_labels(db: Session, directions) -> list[str]:
    ids = {
        language_id for item in directions
        for language_id in (item.source_language_id, item.target_language_id) if language_id
    }
    languages = {
        row.id: row.label for row in db.query(InterpretationLanguage).filter(InterpretationLanguage.id.in_(ids)).all()
    } if ids else {}
    if len(languages) != len(ids):
        raise ValueError("所选语种不存在或已失效")
    return [
        languages[item.source_language_id]
        if item.direction_type == "single"
        else f"{languages[item.source_language_id]}翻译成{languages[item.target_language_id]}"
        for item in directions
    ]


def build_recruitment_project_name(payload: RecruitmentNamePreviewRequest, labels: list[str]) -> str:
    period = f"{payload.employment_start:%Y年%m月%d日}—{payload.employment_end:%Y年%m月%d日}"
    direction = "、".join(labels[:3]) + ("等方向" if len(labels) > 3 else "")
    return f"{period}{payload.work_location.strip()}{direction}{payload.position_title.strip()}"


def preview_recruitment_project_name(db: Session, payload: RecruitmentNamePreviewRequest) -> str:
    return build_recruitment_project_name(payload, _direction_labels(db, payload.language_directions))


def add_manual_progress(
    db: Session, project_id: UUID, payload: RecruitmentProgressCreate, operator_id: Optional[UUID]
) -> Optional[RecruitmentProjectProgress]:
    project = db.query(RecruitmentProject).filter(RecruitmentProject.id == project_id).first()
    if not project:
        return None
    record = _add_progress(
        db, project, operator_id=operator_id, note=payload.note,
        is_system=False, occurred_at=payload.occurred_at,
    )
    db.commit()
    db.refresh(record)
    return record


def update_manual_progress(
    db: Session,
    project_id: UUID,
    progress_id: UUID,
    payload: RecruitmentProgressUpdate,
) -> Optional[RecruitmentProjectProgress]:
    """修改人工进度；系统状态流转记录必须保持只读。"""
    record = (
        db.query(RecruitmentProjectProgress)
        .filter(
            RecruitmentProjectProgress.id == progress_id,
            RecruitmentProjectProgress.project_id == project_id,
        )
        .first()
    )
    if not record:
        return None
    if record.is_system:
        raise ValueError("系统进度记录不能修改")
    record.note = payload.note
    if payload.occurred_at is not None:
        record.occurred_at = payload.occurred_at
    db.commit()
    db.refresh(record)
    return record


def _sync_candidate_resource(db, candidate, actor_id=None):
    from resource_models import ResourcePerson
    from resource_service import extract_contact_identifiers
    from resume_processing_service import sync_person
    person = db.get(ResourcePerson, candidate.person_id) if candidate.person_id else None
    if person is None:
        person = ResourcePerson(full_name=candidate.candidate_name, status='standby')
        db.add(person); db.flush(); candidate.person_id=person.id
    person.full_name=candidate.candidate_name
    person.contact_info=candidate.contact_info
    person.resume_path=candidate.resume_path
    phone,email=extract_contact_identifiers(candidate.contact_info)
    if phone: person.primary_phone=phone
    if email: person.primary_email=email
    db.flush()
    sync_person(db,person,'招聘项目',candidate.id,actor_id=actor_id,contact_info=candidate.contact_info)


def create_candidate(
    db: Session, project_id: UUID, payload: RecruitmentCandidateCreate, actor_id=None
) -> Optional[RecruitmentCandidate]:
    if not db.query(RecruitmentProject.id).filter(RecruitmentProject.id == project_id).first():
        return None
    data = payload.model_dump()
    allow_duplicate = data.pop("allow_duplicate", False)
    interviews = data.pop("interviews", None)
    from resource_models import ResourcePerson
    from resource_service import (
        TalentDuplicateError,
        extract_contact_identifiers,
        find_duplicate_talents,
    )

    person_id = data.get("person_id")
    if person_id:
        if not db.query(ResourcePerson.id).filter(ResourcePerson.id == person_id).first():
            raise ValueError("所选人才档案不存在")
    else:
        phone, email = extract_contact_identifiers(data.get("contact_info"))
        duplicates = find_duplicate_talents(db, phone=phone, email=email)
        if duplicates and not allow_duplicate:
            raise TalentDuplicateError(duplicates)
        person = ResourcePerson(
            full_name=data["candidate_name"],
            contact_info=data.get("contact_info"),
            primary_phone=phone,
            primary_email=email,
            resume_path=data.get("resume_path"),
            status="standby",
            duplicate_review_required=bool(duplicates),
        )
        db.add(person)
        db.flush()
        data["person_id"] = person.id
    if data.get("owner_id") and not db.query(AppUser.id).filter(AppUser.id == data["owner_id"]).first():
        raise ValueError("所选跟进人不存在")
    _validate_resume_source(db, data.get("resume_source_id"))
    candidate = RecruitmentCandidate(project_id=project_id, **data)
    db.add(candidate)
    db.flush()
    if interviews is not None:
        _sync_candidate_interviews(db, candidate, interviews)
    _sync_candidate_resource(db, candidate, actor_id)
    db.commit()
    return get_candidate(db, candidate.id)


def update_candidate(
    db: Session, candidate_id: UUID, payload: RecruitmentCandidateUpdate, actor_id=None
) -> Optional[RecruitmentCandidate]:
    candidate = db.query(RecruitmentCandidate).filter(RecruitmentCandidate.id == candidate_id).first()
    if not candidate:
        return None
    data = payload.model_dump()
    interviews = data.pop("interviews", None)
    if not data.get("person_id"):
        data["person_id"] = candidate.person_id
    if data.get("person_id"):
        from resource_models import ResourcePerson
        if not db.query(ResourcePerson.id).filter(ResourcePerson.id == data["person_id"]).first():
            raise ValueError("所选人才档案不存在")
    if data.get("owner_id") and not db.query(AppUser.id).filter(AppUser.id == data["owner_id"]).first():
        raise ValueError("所选跟进人不存在")
    _validate_resume_source(db, data.get("resume_source_id"))
    for key, value in data.items():
        setattr(candidate, key, value)
    if interviews is not None:
        _sync_candidate_interviews(db, candidate, interviews)
    candidate.updated_at = datetime.now()
    _sync_candidate_resource(db, candidate, actor_id)
    db.commit()
    return get_candidate(db, candidate_id)


def _candidate_options():
    return (
        selectinload(RecruitmentCandidate.person),
        selectinload(RecruitmentCandidate.owner),
        selectinload(RecruitmentCandidate.resume_source),
        selectinload(RecruitmentCandidate.communications),
        selectinload(RecruitmentCandidate.interviews),
    )


def get_candidate(db: Session, candidate_id: UUID) -> Optional[RecruitmentCandidate]:
    return (
        db.query(RecruitmentCandidate)
        .options(*_candidate_options())
        .filter(RecruitmentCandidate.id == candidate_id)
        .first()
    )


def _validate_resume_source(db: Session, source_id: Optional[UUID]) -> None:
    if source_id and not db.query(RecruitmentResumeSource.id).filter(RecruitmentResumeSource.id == source_id).first():
        raise ValueError("所选简历来源不存在")


def _sync_candidate_interviews(db: Session, candidate: RecruitmentCandidate, interviews) -> None:
    """按连续轮次同步面试记录，并保留固定一面/二面字段用于旧接口兼容。"""
    existing_by_round = {item.round_no: item for item in candidate.interviews}
    retained_rounds = set()
    now = datetime.now()
    for item in interviews:
        values = item.model_dump() if hasattr(item, "model_dump") else dict(item)
        round_no = values["round_no"]
        retained_rounds.add(round_no)
        record = existing_by_round.get(round_no)
        if record is None:
            record = RecruitmentCandidateInterview(
                candidate=candidate,
                round_no=round_no,
            )
            db.add(record)
        record.interview_date = values.get("interview_date")
        record.details = values.get("details")
        record.updated_at = now

    for round_no, record in existing_by_round.items():
        if round_no not in retained_rounds:
            db.delete(record)

    values_by_round = {
        (item.round_no if hasattr(item, "round_no") else item["round_no"]): item
        for item in interviews
    }
    for round_no, prefix in ((1, "first_interview"), (2, "second_interview")):
        item = values_by_round.get(round_no)
        values = item.model_dump() if hasattr(item, "model_dump") else (dict(item) if item else {})
        setattr(candidate, f"{prefix}_date", values.get("interview_date"))
        setattr(candidate, f"{prefix}_details", values.get("details"))


def patch_candidate(
    db: Session, candidate_id: UUID, payload: RecruitmentCandidatePatch
) -> Optional[RecruitmentCandidate]:
    candidate = db.query(RecruitmentCandidate).filter(RecruitmentCandidate.id == candidate_id).first()
    if not candidate:
        return None
    data = payload.model_dump(exclude_unset=True)
    interviews = data.pop("interviews", None)
    if "resume_source_id" in data:
        _validate_resume_source(db, data["resume_source_id"])
    for key, value in data.items():
        setattr(candidate, key, value)
    if interviews is not None:
        _sync_candidate_interviews(db, candidate, interviews)
    candidate.updated_at = datetime.now()
    db.commit()
    return get_candidate(db, candidate_id)


def get_resume_sources(db: Session) -> list[RecruitmentResumeSource]:
    return db.query(RecruitmentResumeSource).order_by(
        RecruitmentResumeSource.is_custom.asc(), RecruitmentResumeSource.label.asc()
    ).all()


def ensure_default_resume_sources(db: Session) -> None:
    existing = {label.lower() for (label,) in db.query(RecruitmentResumeSource.label).all()}
    for label in DEFAULT_RESUME_SOURCES:
        if label.lower() not in existing:
            db.add(RecruitmentResumeSource(label=label, is_custom=False))
    db.commit()


def create_or_get_resume_source(
    db: Session, label: str, created_by: Optional[UUID]
) -> RecruitmentResumeSource:
    normalized = label.strip()
    existing = db.query(RecruitmentResumeSource).filter(
        func.lower(func.trim(RecruitmentResumeSource.label)) == normalized.lower()
    ).first()
    if existing:
        return existing
    source = RecruitmentResumeSource(label=normalized, is_custom=True, created_by=created_by)
    db.add(source)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(RecruitmentResumeSource).filter(
            func.lower(func.trim(RecruitmentResumeSource.label)) == normalized.lower()
        ).first()
        if existing:
            return existing
        raise
    db.refresh(source)
    return source


def create_candidate_communication(
    db: Session, candidate_id: UUID, payload: RecruitmentCandidateCommunicationCreate
) -> Optional[RecruitmentCandidateCommunication]:
    if not db.query(RecruitmentCandidate.id).filter(RecruitmentCandidate.id == candidate_id).first():
        return None
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"recruitment-candidate-communication:{candidate_id}"},
        )
    last_sequence = db.query(func.max(RecruitmentCandidateCommunication.sequence_no)).filter(
        RecruitmentCandidateCommunication.candidate_id == candidate_id
    ).scalar() or 0
    record = RecruitmentCandidateCommunication(
        candidate_id=candidate_id,
        sequence_no=last_sequence + 1,
        **payload.model_dump(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def update_candidate_communication(
    db: Session, communication_id: UUID, payload: RecruitmentCandidateCommunicationUpdate
) -> Optional[RecruitmentCandidateCommunication]:
    record = db.query(RecruitmentCandidateCommunication).filter(
        RecruitmentCandidateCommunication.id == communication_id
    ).first()
    if not record:
        return None
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    record.updated_at = datetime.now()
    db.commit()
    db.refresh(record)
    return record


def delete_candidate(db: Session, candidate_id: UUID) -> bool:
    candidate = db.query(RecruitmentCandidate).filter(RecruitmentCandidate.id == candidate_id).first()
    if not candidate:
        return False
    from recruitment_dispatch_payment import find
    from fastapi import HTTPException
    if find(db,candidate_id):raise HTTPException(409,'该人选已有付款请求，不能删除')
    db.delete(candidate)
    db.commit()
    return True


def ensure_recruitment_project_for_consultation(
    db: Session, consultation: Consultation, created_by: Optional[UUID],
    *, order_no: Optional[str] = None, project_name: Optional[str] = None,
    email_subject_preview: Optional[str] = None,
) -> tuple[RecruitmentProject, bool]:
    existing = db.query(RecruitmentProject).filter(RecruitmentProject.consultation_id == consultation.id).first()
    if existing:
        if project_name is not None:
            existing.project_name = project_name
        if email_subject_preview is not None:
            existing.email_subject_preview = email_subject_preview
        return existing, False
    if db.query(TranslationProject.id).filter(TranslationProject.consultation_id == consultation.id).first():
        raise ValueError("该咨询已生成笔译项目，不能再生成招聘项目")
    if db.query(InterpretationProject.id).filter(InterpretationProject.consultation_id == consultation.id).first():
        raise ValueError("该咨询已生成口译项目，不能再生成招聘项目")
    if db.query(AnnotationProject.id).filter(AnnotationProject.consultation_id == consultation.id).first():
        raise ValueError("该咨询已生成标注项目，不能再生成招聘项目")
    manager = db.get(AppUser, created_by) if created_by else None
    now = datetime.now()
    project = RecruitmentProject(
        order_no=order_no or generate_recruitment_order_no(db),
        project_name=project_name,
        consultation_id=consultation.id,
        client_id=consultation.client_id,
        client_manager_id=manager.id if manager else None,
        client_manager_name_snapshot=(manager.full_name or manager.username) if manager else None,
        project_status="pending_setup",
        target_onboard_type="date",
        customer_consultation_time=consultation.consultation_time,
        customer_confirmation_time=now,
        email_subject_preview=email_subject_preview,
        created_by=created_by,
    )
    db.add(project)
    db.flush()
    from project_client_manager import apply as apply_client_manager
    apply_client_manager(db, 'recruitment', project, None, None, created_by, creating=True)
    _add_progress(db, project, operator_id=created_by, to_status="pending_setup", note="咨询确认后自动建项")
    record_project_operation(
        db, project_type="recruitment", operation_type="create", project=project,
        actor_user_id=created_by, operation_source="consultation_confirmation",
    )
    return project, True


def validate_consultation_recruitment_type_change(
    db: Session, consultation_id: UUID, target_type: Optional[str]
) -> None:
    has_recruitment = db.query(RecruitmentProject.id).filter(RecruitmentProject.consultation_id == consultation_id).first()
    if has_recruitment and not is_recruitment_type(target_type):
        raise ValueError("该咨询已生成招聘项目，不能修改为其他咨询类型")
    if is_recruitment_type(target_type):
        conflicts = (
            db.query(TranslationProject.id).filter(TranslationProject.consultation_id == consultation_id).first()
            or db.query(InterpretationProject.id).filter(InterpretationProject.consultation_id == consultation_id).first()
            or db.query(AnnotationProject.id).filter(AnnotationProject.consultation_id == consultation_id).first()
        )
        if conflicts:
            raise ValueError("该咨询已生成其他类型项目，不能修改为招聘项目")
