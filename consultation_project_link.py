"""新咨询与已有业务项目（笔译/口译/标注/招聘）关联服务。"""
from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import case, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from annotation_models import AnnotationProject
from annotation_service import (
    is_annotation_type,
    is_translation_type,
    validate_consultation_annotation_type_change,
)
from business_time import business_iso, business_now
import consultation_work_report as report_capture
from crud import create_consultation, get_consultation, update_consultation
from database import get_db
from interpretation_models import InterpretationProject
from interpretation_service import (
    is_interpretation_type,
    validate_consultation_project_type_change,
)
from models import AppUser, Client, Consultation, SubClient, TranslationProject
from development_models import DevelopmentProject
from recruitment_models import RecruitmentProject
from recruitment_service import (
    is_recruitment_type,
    validate_consultation_recruitment_type_change,
)
from routers.auth import get_current_user, require_any_permission
from schemas import ConsultationCreate, ConsultationResponse, ConsultationUpdate

ProjectTypeKey = Literal["translation", "interpretation", "annotation", "recruitment",'development']

PROJECT_MODEL_BY_TYPE: dict[str, Any] = {
    "translation": TranslationProject,
    "interpretation": InterpretationProject,
    "annotation": AnnotationProject,
    "recruitment": RecruitmentProject, 'development': DevelopmentProject,
}

PROJECT_TYPE_LABELS: dict[str, str] = {
    "translation": "笔译项目",
    "interpretation": "口译项目",
    "annotation": "标注项目",
    "recruitment": "招聘项目", 'development': '开发/AI项目',
}

CONFIRMED_STATUS = "confirmed"


class LinkConflictError(Exception):
    def __init__(self, message: str, code: str = "LINK_CONFLICT", extra: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or {}


class LinkableProjectItem(BaseModel):
    project_type: ProjectTypeKey
    project_id: UUID
    order_no: str
    project_name: Optional[str] = None
    project_status: Optional[str] = None
    client_id: Optional[UUID] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    sub_client_id: Optional[UUID] = None
    sub_client_name: Optional[str] = None
    sub_client_short_name: Optional[str] = None
    contact_name: Optional[str] = None
    customer_order_no: Optional[str] = None
    created_at: Optional[str] = None
    is_same_client: bool = False
    backfill: dict[str, Any] = Field(default_factory=dict)


class LinkableProjectListResponse(BaseModel):
    project_type: ProjectTypeKey
    items: list[LinkableProjectItem] = Field(default_factory=list)


class LinkExistingProjectRequest(BaseModel):
    project_type: ProjectTypeKey
    project_id: UUID
    confirm_client_mismatch: bool = False
    mark_confirmed: bool = True


class CreateAndLinkConsultationRequest(BaseModel):
    consultation: ConsultationCreate
    project_type: ProjectTypeKey
    project_id: UUID
    confirm_client_mismatch: bool = False


class UpdateAndLinkConsultationRequest(BaseModel):
    consultation: Optional[ConsultationUpdate] = None
    project_type: ProjectTypeKey
    project_id: UUID
    confirm_client_mismatch: bool = False


class LinkProjectActionResponse(BaseModel):
    consultation: ConsultationResponse
    project_type: ProjectTypeKey
    project_id: UUID
    order_no: str
    project_name: Optional[str] = None


class LinkedConsultationSummary(BaseModel):
    id: UUID
    consultation_code: str
    status: Optional[str] = None
    consultation_type: Optional[str] = None
    consultation_time: Optional[str] = None
    client_short_name: Optional[str] = None
    client_name: Optional[str] = None
    project_name: Optional[str] = None
    consultation_description: Optional[str] = None


class ProjectConsultationLinkStatusResponse(BaseModel):
    project_type: ProjectTypeKey
    project_id: UUID
    order_no: str
    project_name: Optional[str] = None
    can_link: bool = True
    cannot_link_reason: Optional[str] = None
    linked_consultation: Optional[LinkedConsultationSummary] = None
    backfill_defaults: dict[str, Any] = Field(default_factory=dict)


class LinkableConsultationItem(BaseModel):
    id: UUID
    consultation_code: str
    status: Optional[str] = None
    consultation_type: Optional[str] = None
    consultation_time: Optional[str] = None
    client_id: Optional[UUID] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    sub_client_name: Optional[str] = None
    sub_client_short_name: Optional[str] = None
    project_name: Optional[str] = None
    consultation_description: Optional[str] = None
    created_at: Optional[str] = None
    is_same_client: bool = False


class LinkableConsultationListResponse(BaseModel):
    project_type: ProjectTypeKey
    items: list[LinkableConsultationItem] = Field(default_factory=list)


class QuickCreateConsultationForProjectRequest(BaseModel):
    consultation_time: datetime
    consultation_method: str = Field(..., min_length=1, max_length=50)
    consultation_method_detail: Optional[str] = Field(None, max_length=255)
    client_source: str = Field(..., min_length=1, max_length=100)
    source_keyword: Optional[str] = Field(None, max_length=255)
    consultation_description: str = Field(..., min_length=1)
    handling_method: Optional[str] = Field(None, max_length=100)
    customer_service_id: Optional[UUID] = None
    sales_person_id: Optional[UUID] = None
    follow_up_person_id: Optional[UUID] = None
    remarks: Optional[str] = None


def resolve_project_type(value: Optional[str]) -> str:
    raw = (value or "").strip()
    if raw in PROJECT_MODEL_BY_TYPE:
        return raw
    if is_translation_type(raw):
        return "translation"
    if is_interpretation_type(raw):
        return "interpretation"
    if is_annotation_type(raw):
        return "annotation"
    if raw in ("开发/AI项目", "开发/AI", "development"):
        return "development"
    if is_recruitment_type(raw):
        return "recruitment"
    raise ValueError("当前咨询类型不支持关联业务项目（仅支持笔译、口译、标注、招聘项目）")


def _find_linked_project_for_consultation(db: Session, consultation_id: UUID):
    for project_type, model in PROJECT_MODEL_BY_TYPE.items():
        row = db.query(model).filter(model.consultation_id == consultation_id).first()
        if row is not None:
            return project_type, row
    return None, None


def attach_linked_projects(db: Session, consultations: list[Consultation]) -> list[Consultation]:
    """批量挂载咨询已关联的业务项目 ID、订单号与名称，避免列表页 N+1 查询。"""
    if not consultations:
        return consultations
    ids = [item.id for item in consultations if getattr(item, "id", None)]
    if not ids:
        return consultations

    linked_map: dict[UUID, dict[str, Any]] = {}
    for project_type, model in PROJECT_MODEL_BY_TYPE.items():
        rows = (
            db.query(model.consultation_id, model.id, model.order_no, model.project_name)
            .filter(model.consultation_id.in_(ids))
            .all()
        )
        for consultation_id, project_id, order_no, project_name in rows:
            if consultation_id is None:
                continue
            entry = linked_map.setdefault(consultation_id, {})
            entry[f"{project_type}_project_id"] = project_id
            if "linked_project_id" not in entry:
                entry["linked_project_type"] = project_type
                entry["linked_project_id"] = project_id
                entry["linked_project_order_no"] = order_no
                entry["linked_project_name"] = project_name

    for consultation in consultations:
        entry = linked_map.get(consultation.id, {})
        consultation.translation_project_id = entry.get("translation_project_id")
        consultation.interpretation_project_id = entry.get("interpretation_project_id")
        consultation.annotation_project_id = entry.get("annotation_project_id")
        consultation.development_project_id = entry.get("development_project_id")
        consultation.recruitment_project_id = entry.get("recruitment_project_id")
        consultation.linked_project_type = entry.get("linked_project_type")
        consultation.linked_project_id = entry.get("linked_project_id")
        consultation.linked_project_order_no = entry.get("linked_project_order_no")
        consultation.linked_project_name = entry.get("linked_project_name")
    return consultations


def attach_linked_project(db: Session, consultation: Optional[Consultation]) -> Optional[Consultation]:
    if consultation is None:
        return None
    attach_linked_projects(db, [consultation])
    return consultation


def _build_backfill_payload(
    project_type: str,
    project: Any,
    client: Optional[Client],
    sub_client: Optional[SubClient],
) -> dict[str, Any]:
    backfill: dict[str, Any] = {
        "client_id": str(project.client_id) if getattr(project, "client_id", None) else None,
        "client_code": client.client_code if client else None,
        "client_name": client.client_name if client else None,
        "client_short_name": client.client_short_name if client else None,
        "manager_contact": (
            (sub_client.manager_contact if sub_client and sub_client.manager_contact else None)
            or (client.manager_contact if client else None)
        ),
        "sub_client_id": str(project.sub_client_id) if getattr(project, "sub_client_id", None) else None,
        "contact_name": getattr(project, "contact_name", None),
        "customer_order_no": getattr(project, "customer_order_no", None),
        "project_name": getattr(project, "project_name", None),
        "remarks": getattr(project, "remarks", None),
    }

    if project_type == "translation":
        backfill["consultation_description"] = (
            getattr(project, "service_content", None)
            or getattr(project, "project_name", None)
        )
        backfill["translation_intake"] = {
            "service_content": getattr(project, "service_content", None),
            "language_pair": getattr(project, "language_pair", None),
            "customer_deadline_time": business_iso(getattr(project, "customer_deadline_time", None)),
            "file_type_secondary": getattr(project, "file_type_secondary", None),
            "project_contract_type": getattr(project, "project_contract_type", None),
            "project_contract_status": getattr(project, "project_contract_status", None),
            "quotation_required": bool(getattr(project, "quotation_required", False)),
            "quotation_status": getattr(project, "quotation_status", None),
            "quotation_path": getattr(project, "quotation_path", None),
            "customer_requirement_professional": getattr(project, "customer_requirement_professional", None),
            "customer_requirement_special": getattr(project, "customer_requirement_special", None),
        }
    elif project_type == "interpretation":
        backfill["consultation_description"] = (
            getattr(project, "task_description", None)
            or getattr(project, "interpretation_content", None)
            or getattr(project, "project_name", None)
        )
    elif project_type == "annotation":
        backfill["consultation_description"] = (
            getattr(project, "task_description", None)
            or getattr(project, "project_name", None)
        )
    elif project_type == "recruitment":
        backfill["consultation_description"] = (
            getattr(project, "job_description", None)
            or getattr(project, "position_title", None)
            or getattr(project, "project_name", None)
        )

    return backfill


def list_linkable_projects(
    db: Session,
    *,
    project_type: str,
    client_id: Optional[UUID] = None,
    keyword: Optional[str] = None,
    limit: int = 30,
) -> list[LinkableProjectItem]:
    normalized_type = resolve_project_type(project_type)
    model = PROJECT_MODEL_BY_TYPE[normalized_type]

    query = (
        db.query(model, Client, SubClient)
        .outerjoin(Client, model.client_id == Client.id)
        .outerjoin(SubClient, model.sub_client_id == SubClient.id)
        .filter(model.consultation_id.is_(None))
    )

    if normalized_type == "translation":
        query = query.filter(TranslationProject.annotation_project_id.is_(None))
    elif normalized_type == "annotation":
        query = query.filter(AnnotationProject.parent_project_id.is_(None))

    if keyword and keyword.strip():
        for token in keyword.strip().split():
            pattern = f"%{token}%"
            clauses = [
                model.order_no.ilike(pattern),
                model.project_name.ilike(pattern),
                Client.client_name.ilike(pattern),
                Client.client_short_name.ilike(pattern),
                Client.client_code.ilike(pattern),
                SubClient.client_name.ilike(pattern),
                SubClient.client_short_name.ilike(pattern),
            ]
            if hasattr(model, "customer_order_no"):
                clauses.append(model.customer_order_no.ilike(pattern))
            query = query.filter(or_(*clauses))

    order_clauses = []
    if client_id is not None:
        order_clauses.append(case((model.client_id == client_id, 0), else_=1))
    order_clauses.append(model.created_at.desc())

    rows = query.order_by(*order_clauses).limit(max(1, min(limit, 100))).all()
    items: list[LinkableProjectItem] = []
    for project, client, sub_client in rows:
        items.append(
            LinkableProjectItem(
                project_type=normalized_type,
                project_id=project.id,
                order_no=project.order_no,
                project_name=getattr(project, "project_name", None),
                project_status=getattr(project, "project_status", None),
                client_id=getattr(project, "client_id", None),
                client_code=client.client_code if client else None,
                client_name=client.client_name if client else None,
                client_short_name=client.client_short_name if client else None,
                sub_client_id=getattr(project, "sub_client_id", None),
                sub_client_name=sub_client.client_name if sub_client else None,
                sub_client_short_name=sub_client.client_short_name if sub_client else None,
                contact_name=getattr(project, "contact_name", None),
                customer_order_no=getattr(project, "customer_order_no", None),
                created_at=business_iso(getattr(project, "created_at", None)),
                is_same_client=bool(client_id and getattr(project, "client_id", None) == client_id),
                backfill=_build_backfill_payload(normalized_type, project, client, sub_client),
            )
        )
    return items


def _lock_query(query, db: Session):
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "postgresql":
        return query.with_for_update()
    return query


def bind_existing_project_to_consultation(
    db: Session,
    consultation: Consultation,
    *,
    project_type: str,
    project_id: UUID,
    confirm_client_mismatch: bool = False,
    mark_confirmed: bool = True,
) -> tuple[str, Any]:
    normalized_type = resolve_project_type(project_type)
    consultation_project_type = resolve_project_type(consultation.consultation_type)
    if consultation_project_type != normalized_type:
        raise ValueError(
            f"当前咨询类型为“{PROJECT_TYPE_LABELS[consultation_project_type]}”，"
            f"只能关联同板块项目，不能关联“{PROJECT_TYPE_LABELS[normalized_type]}”"
        )

    existing_type, existing_project = _find_linked_project_for_consultation(db, consultation.id)
    if existing_project is not None:
        if existing_type == normalized_type and existing_project.id == project_id:
            if mark_confirmed and consultation.status != CONFIRMED_STATUS:
                consultation.status = CONFIRMED_STATUS
                consultation.updated_at = business_now()
            return normalized_type, existing_project
        raise LinkConflictError(
            f"当前咨询已关联项目 {existing_project.order_no}，请先解除原关联后再更换",
            code="CONSULTATION_ALREADY_LINKED",
        )

    model = PROJECT_MODEL_BY_TYPE[normalized_type]
    project = _lock_query(db.query(model).filter(model.id == project_id), db).first()
    if project is None:
        raise LookupError("目标项目不存在或已被删除")

    if normalized_type == "translation" and getattr(project, "annotation_project_id", None) is not None:
        raise ValueError("该笔译记录已迁移至标注项目，不能直接关联")
    if normalized_type == "annotation" and getattr(project, "parent_project_id", None) is not None:
        raise ValueError("只能关联标注母项目，不能直接关联子订单")

    if project.consultation_id is not None and project.consultation_id != consultation.id:
        other = db.query(Consultation.consultation_code).filter(Consultation.id == project.consultation_id).scalar()
        other_hint = f"（{other}）" if other else ""
        raise LinkConflictError(
            f"项目 {project.order_no} 已关联至其他咨询{other_hint}，不能重复关联",
            code="PROJECT_ALREADY_LINKED",
        )

    if (
        consultation.client_id is not None
        and getattr(project, "client_id", None) is not None
        and consultation.client_id != project.client_id
        and not confirm_client_mismatch
    ):
        consult_client = db.query(Client.client_short_name, Client.client_name).filter(Client.id == consultation.client_id).first()
        proj_client = db.query(Client.client_short_name, Client.client_name).filter(Client.id == project.client_id).first()
        consult_label = (consult_client[0] or consult_client[1]) if consult_client else "当前咨询客户"
        proj_label = (proj_client[0] or proj_client[1]) if proj_client else "所选项目客户"
        raise LinkConflictError(
            f"当前咨询客户（{consult_label}）与所选项目客户（{proj_label}）不一致，确认仍要关联吗？",
            code="CLIENT_MISMATCH",
            extra={
                "consultation_client_name": consult_label,
                "project_client_name": proj_label,
            },
        )

    now_value = business_now()
    project.consultation_id = consultation.id
    if hasattr(project, "updated_at"):
        project.updated_at = now_value

    if consultation.client_id is None and getattr(project, "client_id", None) is not None:
        consultation.client_id = project.client_id
        if consultation.sub_client_id is None and getattr(project, "sub_client_id", None) is not None:
            consultation.sub_client_id = project.sub_client_id

    if not (consultation.project_name or "").strip() and getattr(project, "project_name", None):
        consultation.project_name = project.project_name

    if mark_confirmed and consultation.status != CONFIRMED_STATUS:
        consultation.status = CONFIRMED_STATUS

    consultation.updated_at = now_value
    db.flush()
    return normalized_type, project


def unlink_project_from_consultation(db: Session, consultation: Consultation) -> Optional[dict[str, Any]]:
    linked_type, project = _find_linked_project_for_consultation(db, consultation.id)
    if project is None:
        return None
    now_value = business_now()
    info = {
        "project_type": linked_type,
        "project_id": project.id,
        "order_no": project.order_no,
        "project_name": getattr(project, "project_name", None),
    }
    project.consultation_id = None
    if hasattr(project, "updated_at"):
        project.updated_at = now_value
    consultation.updated_at = now_value
    db.flush()
    return info


def _project_can_link_check(project_type: str, project: Any) -> tuple[bool, Optional[str]]:
    if project_type == "translation" and getattr(project, "annotation_project_id", None) is not None:
        return False, "该笔译记录已迁移至标注项目，不能直接关联咨询"
    if project_type == "annotation" and getattr(project, "parent_project_id", None) is not None:
        return False, "标注子订单沿用母项目咨询关联，无需单独关联"
    return True, None


def get_project_consultation_link_status(
    db: Session,
    *,
    project_type: str,
    project_id: UUID,
) -> ProjectConsultationLinkStatusResponse:
    normalized_type = resolve_project_type(project_type)
    model = PROJECT_MODEL_BY_TYPE[normalized_type]
    row = (
        db.query(model, Client, SubClient)
        .outerjoin(Client, model.client_id == Client.id)
        .outerjoin(SubClient, model.sub_client_id == SubClient.id)
        .filter(model.id == project_id)
        .first()
    )
    if row is None:
        raise LookupError("目标项目不存在")
    project, client, sub_client = row
    can_link, reason = _project_can_link_check(normalized_type, project)

    linked_summary = None
    if project.consultation_id is not None:
        consult_row = (
            db.query(Consultation, Client)
            .outerjoin(Client, Consultation.client_id == Client.id)
            .filter(Consultation.id == project.consultation_id)
            .first()
        )
        if consult_row is not None:
            consult, consult_client = consult_row
            linked_summary = LinkedConsultationSummary(
                id=consult.id,
                consultation_code=consult.consultation_code,
                status=consult.status,
                consultation_type=consult.consultation_type,
                consultation_time=business_iso(consult.consultation_time),
                client_short_name=consult_client.client_short_name if consult_client else None,
                client_name=consult_client.client_name if consult_client else None,
                project_name=consult.project_name,
                consultation_description=consult.consultation_description,
            )

    backfill = _build_backfill_payload(normalized_type, project, client, sub_client)
    default_time = (
        getattr(project, "customer_consultation_time", None)
        or getattr(project, "customer_reception_time", None)
        or getattr(project, "created_at", None)
        or business_now()
    )
    backfill["consultation_type"] = PROJECT_TYPE_LABELS[normalized_type]
    backfill["consultation_time"] = business_iso(default_time)
    backfill["customer_service_id"] = (
        str(getattr(project, "client_manager_id", None) or getattr(project, "project_manager_id", None))
        if (getattr(project, "client_manager_id", None) or getattr(project, "project_manager_id", None))
        else None
    )

    return ProjectConsultationLinkStatusResponse(
        project_type=normalized_type,
        project_id=project.id,
        order_no=project.order_no,
        project_name=getattr(project, "project_name", None),
        can_link=can_link,
        cannot_link_reason=reason,
        linked_consultation=linked_summary,
        backfill_defaults=backfill,
    )


def _consultation_matches_project_type(consultation_type: Optional[str], project_type: str) -> bool:
    try:
        return resolve_project_type(consultation_type) == project_type
    except ValueError:
        return False


def list_linkable_consultations(
    db: Session,
    *,
    project_type: str,
    client_id: Optional[UUID] = None,
    keyword: Optional[str] = None,
    limit: int = 30,
) -> list[LinkableConsultationItem]:
    normalized_type = resolve_project_type(project_type)

    occupied_ids: set[UUID] = set()
    for model in PROJECT_MODEL_BY_TYPE.values():
        rows = db.query(model.consultation_id).filter(model.consultation_id.isnot(None)).all()
        occupied_ids.update(cid for (cid,) in rows if cid is not None)

    query = (
        db.query(Consultation, Client, SubClient)
        .outerjoin(Client, Consultation.client_id == Client.id)
        .outerjoin(SubClient, Consultation.sub_client_id == SubClient.id)
    )
    if occupied_ids:
        query = query.filter(~Consultation.id.in_(occupied_ids))

    if keyword and keyword.strip():
        for token in keyword.strip().split():
            pattern = f"%{token}%"
            query = query.filter(
                or_(
                    Consultation.consultation_code.ilike(pattern),
                    Consultation.project_name.ilike(pattern),
                    Consultation.consultation_description.ilike(pattern),
                    Client.client_name.ilike(pattern),
                    Client.client_short_name.ilike(pattern),
                    Client.client_code.ilike(pattern),
                    SubClient.client_name.ilike(pattern),
                    SubClient.client_short_name.ilike(pattern),
                )
            )

    order_clauses = []
    if client_id is not None:
        order_clauses.append(case((Consultation.client_id == client_id, 0), else_=1))
    order_clauses.append(Consultation.created_at.desc())

    # 先多取一批再按 Python 统一类型判定过滤，确保兼容所有历史别名
    max_limit = max(1, min(limit, 100))
    candidates = query.order_by(*order_clauses).limit(max_limit * 4).all()
    items: list[LinkableConsultationItem] = []
    for consult, client, sub_client in candidates:
        if not _consultation_matches_project_type(consult.consultation_type, normalized_type):
            continue
        items.append(
            LinkableConsultationItem(
                id=consult.id,
                consultation_code=consult.consultation_code,
                status=consult.status,
                consultation_type=consult.consultation_type,
                consultation_time=business_iso(consult.consultation_time),
                client_id=consult.client_id,
                client_code=client.client_code if client else None,
                client_name=client.client_name if client else None,
                client_short_name=client.client_short_name if client else None,
                sub_client_name=sub_client.client_name if sub_client else None,
                sub_client_short_name=sub_client.client_short_name if sub_client else None,
                project_name=consult.project_name,
                consultation_description=consult.consultation_description,
                created_at=business_iso(consult.created_at),
                is_same_client=bool(client_id and consult.client_id == client_id),
            )
        )
        if len(items) >= max_limit:
            break
    return items


def quick_create_consultation_for_project(
    db: Session,
    *,
    project_type: str,
    project_id: UUID,
    payload: QuickCreateConsultationForProjectRequest,
    actor: Optional[AppUser] = None,
) -> tuple[str, Any, Consultation]:
    normalized_type = resolve_project_type(project_type)
    model = PROJECT_MODEL_BY_TYPE[normalized_type]
    project = _lock_query(db.query(model).filter(model.id == project_id), db).first()
    if project is None:
        raise LookupError("目标项目不存在或已被删除")

    can_link, reason = _project_can_link_check(normalized_type, project)
    if not can_link:
        raise ValueError(reason or "当前项目不支持关联咨询")

    if project.consultation_id is not None:
        other = db.query(Consultation.consultation_code).filter(Consultation.id == project.consultation_id).scalar()
        other_hint = f"（{other}）" if other else ""
        raise LinkConflictError(
            f"项目 {project.order_no} 已关联咨询{other_hint}，无需重复补录",
            code="PROJECT_ALREADY_LINKED",
        )

    client = db.get(Client, project.client_id) if getattr(project, "client_id", None) else None
    sub_client = db.get(SubClient, project.sub_client_id) if getattr(project, "sub_client_id", None) else None
    backfill = _build_backfill_payload(normalized_type, project, client, sub_client)

    intake: dict[str, Any] = {}
    if normalized_type == "translation" and backfill.get("translation_intake"):
        intake = {k: v for k, v in backfill["translation_intake"].items() if v is not None}

    consult_time = payload.consultation_time
    if consult_time.tzinfo is not None:
        from business_time import BUSINESS_TIMEZONE
        consult_time = consult_time.astimezone(BUSINESS_TIMEZONE).replace(tzinfo=None)

    consult_create = ConsultationCreate(
        client_id=getattr(project, "client_id", None),
        sub_client_id=getattr(project, "sub_client_id", None),
        contact_name=getattr(project, "contact_name", None),
        customer_order_no=getattr(project, "customer_order_no", None),
        project_name=getattr(project, "project_name", None),
        project_intake=intake,
        consultation_time=consult_time,
        consultation_method=payload.consultation_method.strip(),
        consultation_method_detail=(payload.consultation_method_detail or "").strip() or None,
        client_source=payload.client_source.strip(),
        source_keyword=(payload.source_keyword or "").strip() or None,
        consultation_description=payload.consultation_description.strip(),
        remarks=(payload.remarks or "").strip() or None,
        customer_service_id=payload.customer_service_id,
        sales_person_id=payload.sales_person_id,
        follow_up_person_id=payload.follow_up_person_id or (actor.id if actor else None),
        editor_id=actor.id if actor else None,
        handling_method=(payload.handling_method or "").strip() or None,
        status=CONFIRMED_STATUS,
        consultation_type=PROJECT_TYPE_LABELS[normalized_type],
    )

    consultation = create_consultation(
        db,
        consult_create,
        commit=False,
        actor=actor,
    )
    if actor is not None:
        report_capture.mark_pending(consultation, actor)

    now_value = business_now()
    project.consultation_id = consultation.id
    if hasattr(project, "updated_at"):
        project.updated_at = now_value
    consultation.updated_at = now_value
    db.flush()
    return normalized_type, project, consultation


router = APIRouter()


def _raise_link_conflict(exc: LinkConflictError):
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": exc.code, "message": exc.message, **exc.extra},
    )


@router.get(
    "/linkable-projects",
    response_model=LinkableProjectListResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def get_linkable_projects(
    consultation_type: str = Query(..., description="咨询类型或项目板块标识"),
    client_id: Optional[UUID] = Query(None, description="当前咨询客户 ID，用于同客户优先排序"),
    keyword: Optional[str] = Query(None, description="按订单号、项目名称或客户名称搜索"),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        project_type = resolve_project_type(consultation_type)
        items = list_linkable_projects(
            db,
            project_type=project_type,
            client_id=client_id,
            keyword=keyword,
            limit=limit,
        )
        return {"project_type": project_type, "items": items}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/linkable-consultations",
    response_model=LinkableConsultationListResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def get_linkable_consultations(
    project_type: str = Query(..., description="项目板块标识或咨询类型"),
    client_id: Optional[UUID] = Query(None, description="当前项目客户 ID，用于同客户优先排序"),
    keyword: Optional[str] = Query(None, description="按咨询编号、项目名称、描述或客户名称搜索"),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        normalized_type = resolve_project_type(project_type)
        items = list_linkable_consultations(
            db,
            project_type=normalized_type,
            client_id=client_id,
            keyword=keyword,
            limit=limit,
        )
        return {"project_type": normalized_type, "items": items}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/project-link/{project_type}/{project_id}",
    response_model=ProjectConsultationLinkStatusResponse,
    dependencies=[Depends(require_any_permission("consultations:read", "consultations:write"))],
)
def get_project_consultation_link(
    project_type: str,
    project_id: UUID,
    db: Session = Depends(get_db),
):
    try:
        return get_project_consultation_link_status(
            db,
            project_type=project_type,
            project_id=project_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/project-link/{project_type}/{project_id}/quick-create",
    response_model=LinkProjectActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def quick_create_project_consultation(
    project_type: str,
    project_id: UUID,
    body: QuickCreateConsultationForProjectRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """项目侧一键补录咨询并自动绑定当前项目，不重复建单、不发邮件、不建群。"""
    try:
        linked_type, project, consultation = quick_create_consultation_for_project(
            db,
            project_type=project_type,
            project_id=project_id,
            payload=body,
            actor=current_user,
        )
        db.commit()
        saved = attach_linked_project(db, get_consultation(db, consultation.id))
        return {
            "consultation": saved,
            "project_type": linked_type,
            "project_id": project.id,
            "order_no": project.order_no,
            "project_name": getattr(project, "project_name", None),
        }
    except LinkConflictError as exc:
        db.rollback()
        _raise_link_conflict(exc)
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目已被关联或存在并发冲突，请刷新重试")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/confirm-link",
    response_model=LinkProjectActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def create_consultation_and_link_project(
    body: CreateAndLinkConsultationRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(default=None, alias="X-Idempotency-Key", max_length=128),
):
    """原子创建已确认咨询并关联已有业务项目，不触发新建项目、发邮件或建群。"""
    from routers.consultations import validate_consultation_required_fields

    try:
        resolve_project_type(body.consultation.consultation_type)
        validate_consultation_required_fields(body.consultation)
        confirmed_payload = body.consultation.model_copy(update={"status": CONFIRMED_STATUS})
        existing = (
            db.query(Consultation).filter_by(idempotency_key=idempotency_key).first()
            if isinstance(idempotency_key, str) and idempotency_key
            else None
        )
        if existing is not None:
            consultation = existing
        else:
            consultation = create_consultation(
                db,
                confirmed_payload,
                idempotency_key=idempotency_key if isinstance(idempotency_key, str) else None,
                commit=False,
                actor=current_user,
            )
            report_capture.mark_pending(consultation, current_user)

        linked_type, project = bind_existing_project_to_consultation(
            db,
            consultation,
            project_type=body.project_type,
            project_id=body.project_id,
            confirm_client_mismatch=body.confirm_client_mismatch,
            mark_confirmed=True,
        )
        db.commit()
        saved = attach_linked_project(db, get_consultation(db, consultation.id))
        return {
            "consultation": saved,
            "project_type": linked_type,
            "project_id": project.id,
            "order_no": project.order_no,
            "project_name": getattr(project, "project_name", None),
        }
    except LinkConflictError as exc:
        db.rollback()
        _raise_link_conflict(exc)
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目已被其他咨询关联或存在并发冲突，请刷新重试")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/{consultation_id}/confirm-link",
    response_model=LinkProjectActionResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def update_consultation_and_link_project(
    consultation_id: UUID,
    body: UpdateAndLinkConsultationRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """原子更新咨询为已确认并关联已有业务项目，不触发新建项目、发邮件或建群。"""
    from routers.consultations import validate_consultation_required_fields

    existing = get_consultation(db, consultation_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")

    update_payload = body.consultation or ConsultationUpdate()
    target_type = (
        update_payload.consultation_type
        if "consultation_type" in update_payload.model_fields_set
        else existing.consultation_type
    )
    try:
        resolve_project_type(target_type)
        validate_consultation_required_fields(update_payload, existing)
        validate_consultation_project_type_change(db, consultation_id, target_type)
        validate_consultation_annotation_type_change(db, consultation_id, target_type)
        validate_consultation_recruitment_type_change(db, consultation_id, target_type)
        confirmed_payload = update_payload.model_copy(update={"status": CONFIRMED_STATUS})
        consultation = update_consultation(
            db,
            consultation_id,
            confirmed_payload,
            commit=False,
            actor=current_user,
        )
        linked_type, project = bind_existing_project_to_consultation(
            db,
            consultation,
            project_type=body.project_type,
            project_id=body.project_id,
            confirm_client_mismatch=body.confirm_client_mismatch,
            mark_confirmed=True,
        )
        db.commit()
        saved = attach_linked_project(db, get_consultation(db, consultation_id))
        return {
            "consultation": saved,
            "project_type": linked_type,
            "project_id": project.id,
            "order_no": project.order_no,
            "project_name": getattr(project, "project_name", None),
        }
    except LinkConflictError as exc:
        db.rollback()
        _raise_link_conflict(exc)
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目已被其他咨询关联或存在并发冲突，请刷新重试")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/{consultation_id}/link-project",
    response_model=LinkProjectActionResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def link_existing_project_endpoint(
    consultation_id: UUID,
    body: LinkExistingProjectRequest,
    db: Session = Depends(get_db),
):
    consultation = _lock_query(db.query(Consultation).filter(Consultation.id == consultation_id), db).first()
    if not consultation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")
    try:
        linked_type, project = bind_existing_project_to_consultation(
            db,
            consultation,
            project_type=body.project_type,
            project_id=body.project_id,
            confirm_client_mismatch=body.confirm_client_mismatch,
            mark_confirmed=body.mark_confirmed,
        )
        db.commit()
        saved = attach_linked_project(db, get_consultation(db, consultation_id))
        return {
            "consultation": saved,
            "project_type": linked_type,
            "project_id": project.id,
            "order_no": project.order_no,
            "project_name": getattr(project, "project_name", None),
        }
    except LinkConflictError as exc:
        db.rollback()
        _raise_link_conflict(exc)
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该项目已被其他咨询关联或存在并发冲突，请刷新重试")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete(
    "/{consultation_id}/link-project",
    response_model=ConsultationResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def unlink_existing_project_endpoint(
    consultation_id: UUID,
    db: Session = Depends(get_db),
):
    consultation = _lock_query(db.query(Consultation).filter(Consultation.id == consultation_id), db).first()
    if not consultation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")
    try:
        unlink_project_from_consultation(db, consultation)
        db.commit()
        return attach_linked_project(db, get_consultation(db, consultation_id))
    except Exception:
        db.rollback()
        raise
