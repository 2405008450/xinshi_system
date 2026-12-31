import logging
from typing import List, Optional
from uuid import uuid4
from uuid import UUID
from datetime import date, datetime
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
import consultation_work_report as report_capture
from translation_email_subject import build_translation_email_subject
from crud import (
    count_consultations, get_consultation, get_consultations,
    create_consultation, update_consultation, delete_consultation,
    build_auto_project_name, create_translation_project, get_translation_projects
)
from schemas import ConsultationCreate, ConsultationUpdate, ConsultationResponse, TranslationProjectCreate, TranslationProjectResponse
from models import AppUser, Client, Consultation, SubClient, TranslationProject
from routers import development_projects
from development_models import DevelopmentProject
from permission_service import user_has_permission
from utils import generate_order_no
from interpretation_models import InterpretationProject
from interpretation_service import (
    ensure_interpretation_project_for_consultation,
    generate_interpretation_order_no,
    is_interpretation_type,
    validate_consultation_project_type_change,
)
from annotation_models import AnnotationProject
from annotation_service import (
    ensure_annotation_project_for_consultation,
    generate_annotation_order_no,
    is_annotation_type,
    is_translation_type,
    validate_consultation_annotation_type_change,
)
from recruitment_models import RecruitmentProject
from recruitment_service import (
    ensure_recruitment_project_for_consultation,
    generate_recruitment_order_no,
    is_recruitment_type,
    validate_consultation_recruitment_type_change,
)
from routers.auth import get_current_user, require_any_permission, require_module_access
from business_mail_schemas import BusinessMailSendRequest
from business_mail_service import (
    build_preview as build_mail_preview,
    create_and_send,
    serialize_mail,
    validate_internal_users,
)
from consultation_intake import apply_intake, validated_intake
from concurrency import assert_fresh
from pagination_schemas import PageResponse, resolve_page_total
from inline_text_update import (
    TextFieldRule,
    TextFieldUpdate,
    apply_text_field_update,
    normalize_text_value,
)
from field_filtering import ensure_filter_fields, ensure_filter_operators, parse_field_filters

router = APIRouter(prefix="/consultations", tags=["consultations"], dependencies=[Depends(require_module_access("consultations:read", "consultations:write"))])
from consultation_follow_up import router as follow_up_router
from consultation_project_link import (
    _find_linked_project_for_consultation,
    attach_linked_project,
    attach_linked_projects,
    router as project_link_router,
)
router.include_router(follow_up_router)
router.include_router(project_link_router)


CONSULTATION_TEXT_FIELDS = {
    "client_source": TextFieldRule(max_length=100, required=True),
    "source_keyword": TextFieldRule(max_length=255),
    "consultation_description": TextFieldRule(required=True),
    "project_name": TextFieldRule(max_length=500),
    "customer_order_no": TextFieldRule(max_length=150),
    "contact_name": TextFieldRule(max_length=255),
    "handling_method": TextFieldRule(max_length=100),
    "follow_up_status": TextFieldRule(max_length=20),
    "follow_up_remarks": TextFieldRule(),
    "remarks": TextFieldRule(),
}

CONSULTATION_FILTER_FIELDS = {
    "managed_user_id",
    "consultation_code", "client_code", "client_name", "client_short_name", "status",
    "consultation_time", "consultation_method", "consultation_type", "client_source",
    "source_keyword", "handling_method", "customer_service_id", "sales_person_id",
    "editor_id", "follow_up_person_id", "follow_up_count", "follow_up_time",
    "follow_up_status", "consultation_description", "follow_up_remarks", "remarks",
    "created_at", "updated_at",
}


def _field_filters(raw: Optional[str]):
    value = parse_field_filters(raw)
    ensure_filter_fields(value, CONSULTATION_FILTER_FIELDS)
    ranges = {
        "consultation_time", "follow_up_count", "follow_up_time", "created_at", "updated_at",
    }
    enums = {"managed_user_id",
        "status", "consultation_method", "consultation_type", "customer_service_id",
        "sales_person_id", "editor_id", "follow_up_person_id",
    }
    ensure_filter_operators(value, {
        field: ({"between"} if field in ranges else {"in"} if field in enums else {"contains"})
        for field in CONSULTATION_FILTER_FIELDS
    })
    return value

CONSULTATION_INTAKE_TEXT_FIELDS = {
    "translation": {
        "service_content": TextFieldRule(max_length=255),
        "file_type_secondary": TextFieldRule(max_length=100),
        "project_contract_type": TextFieldRule(max_length=100),
        "project_contract_status": TextFieldRule(max_length=100),
        "quotation_status": TextFieldRule(max_length=100),
        "quotation_path": TextFieldRule(managed_path=True),
        "customer_requirement_professional": TextFieldRule(),
        "customer_requirement_special": TextFieldRule(),
    },
    "interpretation": {
        "task_description": TextFieldRule(),
    },
    "annotation": {
        "task_description": TextFieldRule(required=True),
        "potential_demand": TextFieldRule(),
    },
    "recruitment": {
        "position_title": TextFieldRule(max_length=255, required=True),
        "job_description": TextFieldRule(),
        "work_location": TextFieldRule(max_length=500, required=True),
    },
}


class CreateProjectFromConsultationRequest(BaseModel):
    project_name: Optional[str] = None


class DevelopmentConfirmation(development_projects.DevelopmentTeam):
    project_subtype: development_projects.Subtype
    client_manager_id: UUID
    customer_consultation_time: datetime
    delivery_time: datetime


class ConsultationConfirmationFields(BaseModel):
    development: Optional[DevelopmentConfirmation] = None
    supplementary_notes: Optional[str] = Field(default=None, max_length=20000)
    send_project_chat: bool = False
    chat_request_key: Optional[UUID] = None
    chat_audience: List[str] = Field(default_factory=list,max_length=1000)
    project_name: Optional[str] = Field(default=None, max_length=255)
    expected_order_no: str = Field(min_length=1, max_length=50)
    subject_prefix: Optional[str] = Field(default=None, max_length=50)
    manager_contact: Optional[str] = Field(default=None, max_length=100)
    customer_order_no: Optional[str] = Field(default=None, max_length=150)
    project_intake: dict = Field(default_factory=dict)
    to_user_ids: List[UUID] = Field(default_factory=list)
    cc_user_ids: List[UUID] = Field(default_factory=list)
    email_subject: Optional[str] = Field(default=None, max_length=1000)
    email_body: Optional[str] = Field(default=None, max_length=50000)
    email_body_html: Optional[str] = Field(default=None, max_length=100000)
    inline_image_ids: List[UUID] = Field(default_factory=list)
    idempotency_key: Optional[str] = Field(default=None, min_length=8, max_length=100)


class ConsultationConfirmationPreviewRequest(BaseModel):
    consultation_id: Optional[UUID] = None
    consultation_type: str = Field(min_length=1, max_length=50)
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    sub_client_name: Optional[str] = Field(default=None,max_length=255)
    sub_client_short_name: Optional[str] = Field(default=None,max_length=100)
    client_short_name: Optional[str] = Field(default=None, max_length=100)
    manager_contact: Optional[str] = Field(default=None, max_length=100)
    project_name: Optional[str] = Field(default=None, max_length=255)
    subject_prefix: Optional[str] = Field(default=None, max_length=50)
    customer_order_no: Optional[str] = Field(default=None, max_length=150)
    project_intake: dict = Field(default_factory=dict)
    consultation_description: Optional[str] = None
    remarks: Optional[str] = None


class CreateConfirmedConsultationRequest(BaseModel):
    consultation: ConsultationCreate
    confirmation: ConsultationConfirmationFields


class UpdateConfirmedConsultationRequest(BaseModel):
    consultation: Optional[ConsultationUpdate] = None
    confirmation: ConsultationConfirmationFields


class ConsultationConfirmationPreviewResponse(BaseModel):
    existing_project_id: Optional[UUID] = None
    project_type: str
    order_no: str
    client_short_name: Optional[str] = None
    manager_contact: Optional[str] = None
    project_name: str
    language_pair: Optional[str] = None
    customer_deadline_time: Optional[datetime] = None
    sub_order_count: int = 0
    customer_order_no: Optional[str] = None
    subject_prefix: Optional[str] = None
    subject_parts: List[str]
    email_subject_preview: str
    missing_fields: List[str]
    to_users: list[dict] = Field(default_factory=list)
    cc_users: list[dict] = Field(default_factory=list)
    email_body: str = ""
    email_body_html: Optional[str] = None
    inline_images: list[dict] = Field(default_factory=list)
    sender_mode: str = "system"
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    sender_verified: bool = False
    can_send: bool = False
    blocking_reasons: List[str] = Field(default_factory=list)


class ConsultationConfirmationResponse(BaseModel):
    consultation: ConsultationResponse
    project_type: str
    project_id: UUID
    order_no: str
    email_subject_preview: str
    mail: Optional[dict] = None


DEVELOPMENT_TYPES = ("开发/AI项目", "开发/AI", "development")
CONSULTATION_CONFIRMED_STATUS = "success"
PROJECT_CONFIRMED_STATUS = "confirmed"
SIMPLE_CONSULTATION_TYPE_VALUES = {"简单咨询", "simple"}
SIMPLE_CONSULTATION_ALLOWED_STATUSES = {"following", "emphasis", "failed"}
CORE_REQUIRED_PROJECT_TYPE_VALUES = {
    "口译项目", "interpretation", "口译",
    "招聘项目", "recruitment", "招聘",
    "标注项目", "annotation",
}


CONSULTATION_TASK_TYPE_LABELS = {
    "简单咨询": "简单咨询",
    "simple": "简单咨询",
    "笔译项目": "笔译项目",
    "translation": "笔译项目",
    "口译项目": "口译项目",
    "interpretation": "口译项目",
    "招聘项目": "招聘项目",
    "development": "开发/AI项目",
    "开发/AI项目": "开发/AI项目",
    "recruitment": "招聘项目",
    "标注项目": "标注项目",
    "annotation": "标注项目",
    "配音项目": "配音项目",
    "dubbing": "配音项目",
    "字幕项目": "字幕项目",
    "subtitle": "字幕项目",
    "公证项目": "公证项目",
    "notarization": "公证项目",
    "认证项目": "认证项目",
    "certification": "认证项目",
    "同传设备租赁": "同传设备租赁",
    "翻译耳机": "翻译耳机",
    "翻译软件/平台": "翻译软件/平台",
    "其他项目": "其他项目",
    "equipment_rental": "其他项目",
    "other": "其他项目",
    "笔译": "笔译项目",
    "口译": "口译项目",
    "招聘": "招聘项目",
    "其他": "其他项目",
}


def is_simple_consultation_type(value: Optional[str]) -> bool:
    return (value or "").strip() in SIMPLE_CONSULTATION_TYPE_VALUES


def consultation_task_type_label(value: Optional[str]) -> str:
    normalized = (value or "").strip()
    return CONSULTATION_TASK_TYPE_LABELS.get(normalized, normalized)


def _consultation_value(payload, field: str, existing=None):
    if field in payload.model_fields_set:
        return getattr(payload, field, None)
    return getattr(existing, field, None) if existing is not None else getattr(payload, field, None)


def validate_simple_consultation(payload, existing=None) -> None:
    consultation_type = _consultation_value(payload, "consultation_type", existing)
    if not is_simple_consultation_type(consultation_type):
        return

    required_fields = (
        ("客户简称", "client_short_name"),
        ("咨询时间", "consultation_time"),
        ("咨询方式", "consultation_method"),
        ("客户来源", "client_source"),
    )
    missing = []
    for label, field in required_fields:
        value = _consultation_value(payload, field, existing)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(label)
    if missing:
        raise ValueError(f"简单咨询请填写：{'、'.join(missing)}")

    consultation_status = _consultation_value(payload, "status", existing)
    if consultation_status not in SIMPLE_CONSULTATION_ALLOWED_STATUSES:
        raise ValueError("简单咨询不能直接设为已确认，请先选择具体项目类型")


def validate_consultation_required_fields(payload, existing=None) -> None:
    people=_consultation_value(payload,'contact_people',existing) or []
    if not _clean_text(_consultation_value(payload,'contact_name',existing)) and not any(_clean_text(person.get('name') if isinstance(person,dict) else getattr(person,'name',None)) for person in people):
        raise ValueError('请填写客户联系人姓名，联系方式可选填')
    consultation_type = (_consultation_value(payload, "consultation_type", existing) or "").strip()
    if consultation_type in CORE_REQUIRED_PROJECT_TYPE_VALUES:
        required_fields = (
            ("客户来源", "client_source"),
            ("咨询方式", "consultation_method"),
            ("咨询时间", "consultation_time"),
            ("来源关键词", "source_keyword"),
            ("咨询描述", "consultation_description"),
        )
    else:
        required_fields = (
            ("客户来源", "client_source"),
            ("咨询方式", "consultation_method"),
            ("咨询描述", "consultation_description"),
        )
    missing = []
    for label, field in required_fields:
        value = _consultation_value(payload, field, existing)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(label)
    if missing:
        project_label = consultation_task_type_label(consultation_type) or "咨询"
        raise ValueError(f"{project_label}请填写：{'、'.join(missing)}")

    method = (_consultation_value(payload, "consultation_method", existing) or "").strip()
    method_detail = (_consultation_value(payload, "consultation_method_detail", existing) or "").strip()
    if method == "other" and not method_detail:
        raise ValueError("选择其他咨询方式时，请填写具体咨询方式")

    validate_simple_consultation(payload, existing)

    # 咨询保存阶段就校验显式提交的售前数据，避免无效口译时段等数据直到确认建项时才暴露。
    if "project_intake" not in payload.model_fields_set:
        return
    project_type = (
        "interpretation" if is_interpretation_type(consultation_type) else
        "translation" if is_translation_type(consultation_type) else
        "annotation" if is_annotation_type(consultation_type) else
        "recruitment" if is_recruitment_type(consultation_type) else
        None
    )
    if project_type:
        validated_intake(project_type, _consultation_value(payload, "project_intake", existing) or {})


def _confirmation_project_type(value: Optional[str]) -> str:
    if value in DEVELOPMENT_TYPES:
        return "development"
    if is_simple_consultation_type(value):
        raise ValueError("简单咨询不能直接确认建项，请先选择具体项目类型")
    if is_interpretation_type(value):
        return "interpretation"
    if is_translation_type(value):
        return "translation"
    if is_annotation_type(value):
        return "annotation"
    if is_recruitment_type(value):
        return "recruitment"
    raise ValueError("请选择支持确认建项的项目类型")


def _clean_text(value: Optional[str]) -> str:
    return (value or "").strip()


OPTIONAL_CUSTOMER_IDENTIFIER_LABELS = {"客户单号/标识", "客户单号/项目标识"}


def _remove_customer_identifier_requirement(mail_preview: dict) -> dict:
    """兼容旧邮件策略返回的客户单号必填结果，该字段现在统一为选填。"""
    result = dict(mail_preview)
    result["missing_fields"] = [
        item for item in (mail_preview.get("missing_fields") or [])
        if item not in OPTIONAL_CUSTOMER_IDENTIFIER_LABELS
    ]

    core_prefix = "请先填写核心字段："
    blocking_reasons = []
    removed_requirement = False
    for reason in mail_preview.get("blocking_reasons") or []:
        if not reason.startswith(core_prefix):
            blocking_reasons.append(reason)
            continue
        original_fields = [item.strip() for item in reason.removeprefix(core_prefix).split("、") if item.strip()]
        remaining = [item for item in original_fields if item not in OPTIONAL_CUSTOMER_IDENTIFIER_LABELS]
        removed_requirement = removed_requirement or len(remaining) != len(original_fields)
        if remaining:
            blocking_reasons.append(f"{core_prefix}{'、'.join(remaining)}")
    result["blocking_reasons"] = blocking_reasons
    result["can_send"] = (
        not blocking_reasons if removed_requirement else bool(mail_preview.get("can_send"))
    )
    return result


def _build_subject_preview(
    *,
    project_type: str,
    subject_prefix: Optional[str],
    order_no: str,
    client_short_name: Optional[str],
    manager_contact: Optional[str],
    customer_order_no: Optional[str],
    project_name: Optional[str],
    sub_client_name: Optional[str] = None,
    service_content: Optional[str] = None,
    language_pair: Optional[str] = None,
    customer_deadline_time: Optional[datetime | str] = None,
    sub_order_count: int = 0,
) -> tuple[list[str], str, list[str]]:
    values = [
        ("标题前缀", subject_prefix),
        ("订单号", order_no),
        ("客户简称", client_short_name),
        ("客户联系人联系方式", manager_contact),
    ]
    if project_type != "translation":
        values.append(("客户单号/标识", customer_order_no))
    values.append(("项目名称", project_name))
    parts = [_clean_text(value) for _label, value in values if _clean_text(value)]
    optional_labels = {"标题前缀", "客户单号/标识"}
    if project_type == "translation":
        optional_labels.add("客户联系人联系方式")
    missing = [
        label for label, value in values
        if label not in optional_labels and not _clean_text(value)
    ]
    if project_type == "translation":
        result = build_translation_email_subject({
            "subject_prefix": subject_prefix, "order_no": order_no,
            "client_short_name": client_short_name, "sub_client_name": sub_client_name,
            "manager_contact": manager_contact, "service_content": service_content,
            "language_pair": language_pair, "customer_deadline_time": customer_deadline_time,
            "sub_order_count": sub_order_count,
        })
        return result["parts"], result["subject"], missing
    return parts, "，".join(parts), missing


def _confirmation_preview_values(
    db: Session,
    payload: ConsultationConfirmationPreviewRequest,
    current_user: Optional[AppUser] = None,
) -> dict:
    consultation = None
    if payload.consultation_id:
        consultation = get_consultation(db, payload.consultation_id)
        if not consultation:
            raise ValueError("咨询记录不存在")

    consultation_type = payload.consultation_type or (
        consultation.consultation_type if consultation else None
    )
    project_type = _confirmation_project_type(consultation_type)
    client_id = payload.client_id or (consultation.client_id if consultation else None)
    client = db.query(Client).filter(Client.id == client_id).first() if client_id else None
    if client:
        client_short_name = client.client_short_name
    elif payload.client_short_name:
        client_short_name = payload.client_short_name
    else:
        client_short_name = getattr(consultation, "client_short_name", None)
    manager_contact = (
        payload.manager_contact
        if "manager_contact" in payload.model_fields_set
        else client.manager_contact if client else None
    )

    existing_project = None
    if consultation:
        project_model = {
            "translation": TranslationProject,
            "interpretation": InterpretationProject,
            "annotation": AnnotationProject,
            "recruitment": RecruitmentProject,
            "development": DevelopmentProject,
        }[project_type]
        existing_project = db.query(project_model).filter(
            project_model.consultation_id == consultation.id
        ).first()

    order_no = (
        existing_project.order_no if existing_project else
        generate_interpretation_order_no(db) if project_type == "interpretation" else
        generate_annotation_order_no(db) if project_type == "annotation" else
        development_projects.generate_development_order_no(db) if project_type == "development" else
        generate_recruitment_order_no(db) if project_type == "recruitment" else
        generate_order_no(db)
    )
    if project_type == "development":
        return dict(
            project_type=project_type, order_no=order_no, client_short_name=client_short_name,
            existing_project_id=str(existing_project.id) if existing_project else None,
            manager_contact=manager_contact, subject_parts=[], email_subject_preview="", missing_fields=[],
            project_name=existing_project.project_name if existing_project else (
                payload.project_name or getattr(consultation, "project_name", None) or ""
            ),
        )
    intake_values = validated_intake(project_type, payload.project_intake)
    translation_mail_values = {}
    draft_mail_values = {}
    if project_type == "translation":
        sub_client_id = payload.sub_client_id or getattr(consultation, "sub_client_id", None) or getattr(existing_project, "sub_client_id", None)
        sub_client = (
            db.query(SubClient).filter(SubClient.id == sub_client_id).first()
            if (isinstance(db, Session) and sub_client_id)
            else None
        )
        sub_client_name = (
            _clean_text(payload.sub_client_name)
            or (getattr(sub_client, "client_name", None) if sub_client else None)
            or getattr(consultation, "sub_client_name", None)
            or (getattr(getattr(existing_project, "sub_client", None), "client_name", None) if existing_project else None)
        )
        translation_mail_values = {
            "sub_client_name": _clean_text(sub_client_name) or None,
            "service_content": intake_values.get("service_content") or getattr(existing_project, "service_content", None),
            "language_pair": intake_values.get("language_pair", getattr(existing_project, "language_pair", None)),
            "customer_deadline_time": intake_values.get("customer_deadline_time", getattr(existing_project, "customer_deadline_time", None)),
            "sub_order_count": len(getattr(existing_project, "sub_orders", []) or []),
        }
    project_name = _clean_text(payload.project_name) or _clean_text(
        getattr(existing_project, "project_name", None)
    ) or build_auto_project_name(
        client_short_name,
        language_pair=intake_values.get("language_pair") if project_type == "translation" else None,
        customer_deadline_time=intake_values.get("customer_deadline_time") if project_type == "translation" else None,
    )
    if project_type == "translation":
        # 首次打开读取已有文件名；显式传值（包括清空）时尊重当前输入。
        project_name = (
            _clean_text(payload.project_name) or ""
            if "project_name" in payload.model_fields_set
            else getattr(existing_project, "source_file_name", None)
            or getattr(existing_project, "project_name", None) or ""
        )
        from consultation_translation_draft import KEY, mail_values
        draft = intake_values.get(KEY) or {}
        if draft:
            project_name = getattr(existing_project, 'source_file_name', None) or draft.get('source_file_name') or project_name
            draft_mail_values = mail_values(
                db, intake_values, sub_client_id=payload.sub_client_id or getattr(consultation, 'sub_client_id', None),
            )
            # 首次建项尚无正式子订单。仅目录母单可凭临时子订单免除扩展名校验。
            if existing_project is None and draft.get('folder_import'):
                translation_mail_values['sub_order_count'] = draft_mail_values['sub_order_count']
    customer_order_no = (
        _clean_text(payload.customer_order_no)
        if project_type != "translation"
        else ""
    )
    if project_type != "translation" and not customer_order_no:
        customer_order_no = _clean_text(getattr(existing_project, "customer_order_no", None))

    parts, subject, missing = _build_subject_preview(
        project_type=project_type,
        subject_prefix=payload.subject_prefix,
        order_no=order_no,
        client_short_name=client_short_name,
        manager_contact=manager_contact,
        customer_order_no=customer_order_no,
        project_name=project_name,
        **translation_mail_values,
    )
    source = {
        **intake_values,
        "order_no": order_no,
        "project_name": project_name,
        "client_short_name": client_short_name,
        "manager_contact": manager_contact,
        "customer_order_no": customer_order_no,
        "subject_prefix": payload.subject_prefix,
        "consultation_description": payload.consultation_description,
        "remarks": payload.remarks,
        **translation_mail_values,
    }
    from consultation_project_supplement import with_new_customer
    source['remarks'] = with_new_customer(source.get('remarks') or intake_values.get('remarks'))
    if project_type == "translation":
        # 咨询可以先建项目，未提交真实文件名时正文不使用业务摘要冒充文件名。
        if draft_mail_values:
            source.update(draft_mail_values)
            if not source.get('sub_client_name'):source['sub_client_name']=payload.sub_client_name
            if not source.get('sub_client_short_name'):source['sub_client_short_name']=payload.sub_client_short_name
        source["source_file_name"] = project_name or None
        source["customer_order_no"] = (
            _clean_text(payload.customer_order_no) or getattr(existing_project, "customer_order_no", None)
            or getattr(consultation, "customer_order_no", None)
        )
    # 正式接口始终传入 SQLAlchemy Session；保留轻量级纯函数回退，便于主题生成单元测试。
    if isinstance(db, Session):
        mail_preview = build_mail_preview(
            db,
            project_type,
            source=source,
            current_user=current_user,
        )
    else:
        mail_preview = {
            "subject": subject,
            "body": "",
            "missing_fields": missing,
            "to_users": [],
            "cc_users": [],
            "can_send": False,
            "blocking_reasons": [],
            "sender_mode": "system",
            "sender_name": None,
            "sender_email": None,
            "sender_verified": False,
        }
    mail_preview = _remove_customer_identifier_requirement(mail_preview)
    return {
        "project_type": project_type,
        "order_no": order_no,
        "existing_project_id": str(existing_project.id) if getattr(existing_project,'id',None) else None,
        "client_short_name": _clean_text(client_short_name) or None,
        "manager_contact": _clean_text(manager_contact) or None,
        "project_name": project_name,
        **translation_mail_values,
        "customer_order_no": customer_order_no or None,
        "subject_prefix": _clean_text(payload.subject_prefix) or None,
        "subject_parts": parts,
        "email_subject_preview": mail_preview["subject"] or subject,
        "missing_fields": mail_preview["missing_fields"] or missing,
        "to_users": mail_preview["to_users"],
        "cc_users": mail_preview["cc_users"],
        "email_body": mail_preview["body"],
        "email_body_html": mail_preview.get("body_html"),
        "inline_images": mail_preview.get("inline_images", []),
        "sender_mode": mail_preview["sender_mode"],
        "sender_name": mail_preview["sender_name"],
        "sender_email": mail_preview["sender_email"],
        "sender_verified": mail_preview["sender_verified"],
        "can_send": mail_preview["can_send"],
        "blocking_reasons": mail_preview["blocking_reasons"],
    }


def _validate_development_link(db, existing, payload, target_type):
    if existing.consultation_type not in DEVELOPMENT_TYPES:
        return
    linked = db.query(DevelopmentProject).filter_by(consultation_id=existing.id).first()
    if not linked:
        return
    if target_type not in DEVELOPMENT_TYPES:
        raise ValueError("已关联开发/AI项目，不能修改为其他咨询类型")
    if any(_consultation_value(payload, key, existing) != getattr(linked, key)
           for key in ("client_id", "sub_client_id")):
        raise ValueError("已关联开发/AI项目，不能更换客户或子客户")


def _confirm_development(db, consultation, confirmation, actor):
    if confirmation.send_project_chat or confirmation.to_user_ids or confirmation.cc_user_ids:
        raise ValueError("开发/AI项目暂不支持在确认时发送通知")
    db.query(Consultation.id).filter_by(id=consultation.id).with_for_update().one()
    kind, project = _find_linked_project_for_consultation(db, consultation.id)
    if kind and kind != "development":
        raise ValueError("该咨询已关联其他类型项目")
    if project and (project.client_id, project.sub_client_id) != (consultation.client_id, consultation.sub_client_id):
        raise ValueError("已关联项目与咨询客户不一致")
    if not project and not user_has_permission(db, actor.id, "projects:write"):
        raise HTTPException(403, "缺少权限：projects:write")
    if project:
        return project, dict(project_type="development", order_no=project.order_no, email_subject_preview="")
    preview = _confirmation_preview_values(db, ConsultationConfirmationPreviewRequest(
        consultation_type=consultation.consultation_type, client_id=consultation.client_id,
        project_name=confirmation.project_name,
    ), actor)
    if preview["order_no"] != confirmation.expected_order_no:
        raise HTTPException(409, detail={"message": "订单号已变化，请核对后重新确认", "preview": preview})
    if not consultation.client_id:
        raise ValueError("请先填写客户简称或选择客户")
    if not confirmation.development or not _clean_text(confirmation.project_name):
        raise ValueError("请填写开发/AI项目名称和建项信息")
    data = development_projects.ProjectWrite(
        **confirmation.development.model_dump(), project_name=confirmation.project_name,
        client_id=consultation.client_id, sub_client_id=consultation.sub_client_id,
        project_status="待启动", remarks=confirmation.supplementary_notes or "",
    )
    consultation.project_name = data.project_name
    project = development_projects.save(
        db, actor, data, DevelopmentProject(consultation_id=consultation.id),
        order_no=preview["order_no"], commit=False,
    )
    return project, preview


def _confirm_consultation_project(
    db: Session,
    consultation,
    confirmation: ConsultationConfirmationFields,
    created_by: UUID,
    current_user: Optional[AppUser] = None,
):
    confirmation_project_type = _confirmation_project_type(consultation.consultation_type)
    if confirmation_project_type == "development":
        return _confirm_development(db, consultation, confirmation, current_user)
    if confirmation.send_project_chat and not confirmation.chat_request_key:
        raise ValueError('缺少本次会话发送标识，请重新确认')
    next_project_name = _clean_text(confirmation.project_name) or getattr(consultation, "project_name", None)
    next_customer_order_no = _clean_text(confirmation.customer_order_no) or getattr(consultation, "customer_order_no", None)
    next_project_intake = (
        validated_intake(confirmation_project_type, confirmation.project_intake)
        if confirmation.project_intake
        else (
            validated_intake(confirmation_project_type, getattr(consultation, "project_intake", None) or {})
            if confirmation_project_type == "interpretation"
            else (getattr(consultation, "project_intake", None) or {})
        )
    )
    if confirmation_project_type == 'translation':
        from consultation_translation_draft import preserve
        next_project_intake=preserve(getattr(consultation,'project_intake',None),next_project_intake)
        next_project_name=(next_project_intake.get('translation_draft') or {}).get('source_file_name') or next_project_name
    preview_request_data = dict(
        consultation_id=consultation.id,
        consultation_type=consultation.consultation_type,
        client_id=consultation.client_id,
        sub_client_id=getattr(consultation,'sub_client_id',None),
        client_short_name=getattr(consultation, "client_short_name", None),
        project_name=next_project_name,
        subject_prefix=confirmation.subject_prefix,
        customer_order_no=next_customer_order_no,
        project_intake=next_project_intake,
        consultation_description=getattr(consultation, "consultation_description", None),
        remarks=getattr(consultation, "remarks", None),
    )
    if "manager_contact" in confirmation.model_fields_set:
        preview_request_data["manager_contact"] = confirmation.manager_contact
    if confirmation_project_type == "translation" and "project_name" not in confirmation.model_fields_set:
        preview_request_data.pop("project_name", None)
    preview_request = ConsultationConfirmationPreviewRequest(**preview_request_data)
    preview = (
        _confirmation_preview_values(db, preview_request, current_user)
        if current_user is not None
        else _confirmation_preview_values(db, preview_request)
    )
    if confirmation.to_user_ids:
        validate_internal_users(db, confirmation.to_user_ids)
        validate_internal_users(
            db,
            [user_id for user_id in confirmation.cc_user_ids if user_id not in set(confirmation.to_user_ids)],
        )
    if preview["project_type"] != "translation":
        # 确认请求中的空值表示用户主动清空，不再回退到项目历史值。
        preview["customer_order_no"] = _clean_text(confirmation.customer_order_no) or None
        parts, subject, missing = _build_subject_preview(
            project_type=preview["project_type"],
            subject_prefix=confirmation.subject_prefix,
            order_no=preview["order_no"],
            client_short_name=preview["client_short_name"],
            manager_contact=preview["manager_contact"],
            customer_order_no=preview["customer_order_no"],
            project_name=preview["project_name"],
        )
        preview.update(
            subject_parts=parts,
            email_subject_preview=subject,
        )
    if preview["order_no"] != confirmation.expected_order_no:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "订单号已被其他项目占用，主题预览已刷新，请重新确认",
                "preview": preview,
            },
        )

    translation_project = None
    if preview["project_type"] == "translation":
        from translation_project_identity import normalize_translation_file_name
        translation_project = db.query(TranslationProject).filter(
            TranslationProject.consultation_id == consultation.id
        ).first()
        draft = next_project_intake.get('translation_draft') or {}
        try:
            next_project_name = normalize_translation_file_name(
                (getattr(translation_project, 'source_file_name', None) or draft.get('source_file_name')) if draft
                else confirmation.project_name if "project_name" in confirmation.model_fields_set
                else getattr(translation_project, "source_file_name", None) or preview["project_name"],
                allow_missing_extension=bool(draft.get('folder_import') or getattr(translation_project, "sub_orders", [])),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={
                "message": str(exc),
                "fieldErrors": [{"path": "project_name", "message": str(exc)}],
            }) from exc
        preview["project_name"] = next_project_name

    if confirmation.to_user_ids and not preview.get("can_send", False):
        raise ValueError("；".join(preview.get("blocking_reasons") or ["邮件发送条件不完整"]))

    if preview["project_type"] == "translation" and _clean_text(confirmation.email_subject):
        preview["email_subject_preview"] = _clean_text(confirmation.email_subject)

    # 只有订单号校验通过后才写回咨询，避免并发冲突留下半成品状态。
    consultation.project_name = next_project_name
    consultation.customer_order_no = next_customer_order_no
    if "manager_contact" in confirmation.model_fields_set and consultation.client_id:
        client = db.query(Client).filter(Client.id == consultation.client_id).first()
        if client:
            client.manager_contact = _clean_text(confirmation.manager_contact) or None
    if confirmation.project_intake or confirmation_project_type == "interpretation":
        consultation.project_intake = report_capture.preserve_capture(consultation.project_intake, next_project_intake)
        if confirmation_project_type == "interpretation":
            consultation.project_intake_version = 2

    if preview["project_type"] == "interpretation":
        project, _created = ensure_interpretation_project_for_consultation(
            db,
            consultation,
            created_by,
            order_no=preview["order_no"],
            project_name=preview["project_name"],
            customer_order_no=preview["customer_order_no"],
            email_subject_preview=preview["email_subject_preview"],
        )
        project.customer_order_no = preview["customer_order_no"]
        db.flush()
    elif preview["project_type"] == "translation":
        project = translation_project
        if project:
            from translation_project_identity import sync_translation_file_name
            sync_translation_file_name(project, next_project_name)
            project.email_subject_preview = (
                _clean_text(confirmation.email_subject) or project.email_subject_preview
                or preview["email_subject_preview"]
            )
            project.task_type = consultation_task_type_label(consultation.consultation_type)
            project.client_id = consultation.client_id
            project.sub_client_id = consultation.sub_client_id
            if project.project_status in (None, "", "pending", "pending_confirmation"):
                project.project_status = PROJECT_CONFIRMED_STATUS
            db.flush()
        else:
            from consultation_translation_draft import project_values
            project_data = TranslationProjectCreate(
                **project_values(next_project_intake),
                task_type=consultation_task_type_label(consultation.consultation_type),
                consultation_id=consultation.id,
                client_id=consultation.client_id,
                sub_client_id=consultation.sub_client_id,
                customer_order_no=consultation.customer_order_no,
                customer_reception_time=consultation.consultation_time,
                project_status=PROJECT_CONFIRMED_STATUS,
                email_subject_preview=preview["email_subject_preview"],
                created_by=created_by,
                submission_mode='draft',
                sub_orders_reviewed=True,
            )
            project = create_translation_project(
                db,
                project_data,
                commit=False,
                order_no=preview["order_no"],
                operation_source="consultation_confirmation",
                folder_root=True,
            )
    elif preview["project_type"] == "annotation":
        project, _created = ensure_annotation_project_for_consultation(
            db, consultation, created_by, order_no=preview["order_no"],
            project_name=preview["project_name"], email_subject_preview=preview["email_subject_preview"],
        )
    else:
        project, _created = ensure_recruitment_project_for_consultation(
            db, consultation, created_by, order_no=preview["order_no"],
            project_name=preview["project_name"], email_subject_preview=preview["email_subject_preview"],
        )
    already_converted=preview['project_type']=='translation' and bool((consultation.project_intake.get('translation_draft') or {}).get('conversion'))
    if not already_converted:
        apply_intake(
            db, project_type=preview["project_type"], project=project,
            intake=confirmation.project_intake or consultation.project_intake,
            sub_client_id=consultation.sub_client_id, contact_name=consultation.contact_name,
            customer_order_no=consultation.customer_order_no or confirmation.customer_order_no,
            updated_by=created_by,
        )
    if preview['project_type']=='translation':
        from consultation_translation_draft import attach_conversion
        attach_conversion(db,consultation,project,created_by)
        consultation.project_name=project.source_file_name
    from consultation_project_supplement import KEY, with_new_customer
    supplied = confirmation.supplementary_notes
    if supplied is None:
        supplied = getattr(project, 'remarks', None) or next_project_intake.get(KEY) or (next_project_intake.get('translation_draft') or {}).get('remarks') or next_project_intake.get('remarks')
    note = with_new_customer(supplied)
    if hasattr(type(project), 'remarks'):
        project.remarks = note
    consultation.project_intake = {**(consultation.project_intake or {}), KEY: note}
    db.flush()
    return project, preview


def _send_confirmation_deliveries(db,consultation,project,preview,confirmation,actor):
    """建项已经提交；发送失败单独返回，不能误报建项失败或诱发重复建项。"""
    mail=None;chat=None;errors=[]
    try:mail=_send_confirmation_mail(db,consultation,project,preview,confirmation,actor)
    except Exception:
        logging.getLogger(__name__).exception('咨询确认建项后发送邮件失败')
        db.rollback();errors.append('项目已生成，邮件发送尚未确认，请在项目中查看发送记录后重试')
    if confirmation.send_project_chat:
        try:
            raw_mail_id = mail.get('id') if mail and mail.get('status')=='sent' else None
            mail_id = raw_mail_id if isinstance(raw_mail_id, UUID) else (UUID(str(raw_mail_id)) if raw_mail_id else None)
            if preview['project_type'] == 'translation':
                from translation_chat_delivery import send
                chat=send(db,actor,project.id,confirmation.chat_request_key,confirmation.chat_audience,mail_id)
            else:
                from project_delivery import send
                chat=send(db,actor,preview['project_type'],project.id,confirmation.chat_request_key,audience=confirmation.chat_audience,mail_id=mail_id)
        except Exception as exc:
            logging.getLogger(__name__).exception('咨询确认建项后发送会话失败')
            db.rollback();errors.append('项目已生成，会话发送未完成：'+str(getattr(exc,'detail','请到对应项目中重试发送')))
    return mail,chat,errors


def _send_confirmation_mail(
    db: Session,
    consultation,
    project,
    preview: dict,
    confirmation,
    actor: AppUser,
):
    if not confirmation.to_user_ids:
        return None
    payload = BusinessMailSendRequest(
        project_type=preview["project_type"], project_id=project.id,
        consultation_id=consultation.id, source_kind="consultation_confirmation",
        to_user_ids=confirmation.to_user_ids, cc_user_ids=confirmation.cc_user_ids,
        subject=(confirmation.email_subject or preview["email_subject_preview"]).strip(),
        body=(confirmation.email_body or preview.get("email_body") or "").strip(),
        body_html=confirmation.email_body_html,
        inline_image_ids=confirmation.inline_image_ids,
        idempotency_key=confirmation.idempotency_key or f"consultation-{consultation.id}-{uuid4()}",
    )
    return serialize_mail(create_and_send(db, payload, actor))


def _attach_linked_project_ids(db: Session, consultation):
    return attach_linked_project(db, consultation)


@router.get('/translation-folder/tree',dependencies=[Depends(require_any_permission('consultations:write'))])
def inspect_consultation_translation_folder(storage_path:str):
    from translation_folder_orders import inspect_tree
    try:return inspect_tree(storage_path)
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc)) from exc


@router.get('/translation-chat/audience',dependencies=[Depends(require_any_permission('consultations:write'))])
def consultation_chat_audience(db:Session=Depends(get_db)):
    from project_delivery import audience_catalog
    return audience_catalog(db)


@router.post(
    "/confirmation-preview",
    response_model=ConsultationConfirmationPreviewResponse,
)
def preview_consultation_confirmation(
    payload: ConsultationConfirmationPreviewRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    try:
        return _confirmation_preview_values(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/confirm",
    response_model=ConsultationConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_confirmed_consultation(
    body: CreateConfirmedConsultationRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(default=None,alias='X-Idempotency-Key',max_length=128),
):
    try:
        _confirmation_project_type(body.consultation.consultation_type)
        validate_consultation_required_fields(body.consultation)
        confirmed_payload = body.consultation.model_copy(
            update={"status": CONSULTATION_CONFIRMED_STATUS}
        )
        existing = db.query(Consultation).filter_by(idempotency_key=idempotency_key).first() if isinstance(idempotency_key, str) else None
        if existing is not None:
            capture = (existing.project_intake or {}).get(report_capture.CAPTURE_KEY, {})
            owner_id = capture.get('owner_id') or (str(existing.editor_id) if existing.editor_id else None)
            if owner_id != str(current_user.id) or existing.consultation_type != confirmed_payload.consultation_type:
                raise HTTPException(status_code=409, detail='咨询提交标识已被使用')
            consultation = existing
        else:
            consultation = create_consultation(
                db, confirmed_payload, commit=False, actor=current_user,
                idempotency_key=idempotency_key if isinstance(idempotency_key, str) else None,
            )
        project, preview = _confirm_consultation_project(
            db,
            consultation,
            body.confirmation,
            current_user.id,
            current_user=current_user,
        )
        if not existing:report_capture.mark_pending(consultation, current_user)
        db.commit()
        mail, chat, delivery_errors = _send_confirmation_deliveries(
            db, consultation, project, preview, body.confirmation, current_user
        )
        saved = _attach_linked_project_ids(
            db, get_consultation(db, consultation.id)
        )
        return {
            "consultation": saved,
            "project_type": preview["project_type"],
            "project_id": project.id,
            "order_no": project.order_no,
            "email_subject_preview": preview["email_subject_preview"],
            "mail": mail,
            "chat": chat,
            "delivery_errors": delivery_errors,
        }
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post(
    "/{consultation_id}/confirm",
    response_model=ConsultationConfirmationResponse,
)
def update_confirmed_consultation(
    consultation_id: UUID,
    body: UpdateConfirmedConsultationRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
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
        _confirmation_project_type(target_type)
        validate_consultation_required_fields(update_payload, existing)
        _validate_development_link(db, existing, update_payload, target_type)
        validate_consultation_project_type_change(db, consultation_id, target_type)
        validate_consultation_annotation_type_change(db, consultation_id, target_type)
        validate_consultation_recruitment_type_change(db, consultation_id, target_type)
        confirmed_payload = update_payload.model_copy(
            update={"status": CONSULTATION_CONFIRMED_STATUS}
        )
        consultation = update_consultation(
            db,
            consultation_id,
            confirmed_payload,
            commit=False,
            actor=current_user,
        )
        project, preview = _confirm_consultation_project(
            db,
            consultation,
            body.confirmation,
            current_user.id,
            current_user=current_user,
        )
        db.commit()
        mail, chat, delivery_errors = _send_confirmation_deliveries(
            db, consultation, project, preview, body.confirmation, current_user
        )
        saved = _attach_linked_project_ids(
            db, get_consultation(db, consultation_id)
        )
        return {
            "consultation": saved,
            "project_type": preview["project_type"],
            "project_id": project.id,
            "order_no": project.order_no,
            "email_subject_preview": preview["email_subject_preview"],
            "mail": mail,
            "chat": chat,
            "delivery_errors": delivery_errors,
        }
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/", response_model=ConsultationResponse, status_code=status.HTTP_201_CREATED)
def create_consultation_endpoint(
    consultation: ConsultationCreate,
    idempotency_key: Optional[str] = Header(default=None, alias="X-Idempotency-Key", max_length=128),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    try:
        validate_consultation_required_fields(consultation)
        if consultation.consultation_type in DEVELOPMENT_TYPES and consultation.status == CONSULTATION_CONFIRMED_STATUS:
            raise ValueError("请通过确认建项窗口提交开发/AI项目")
        db_consultation = create_consultation(
            db=db, consultation=consultation, idempotency_key=idempotency_key, commit=False,
            actor=current_user,
        )
        if (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_interpretation_type(db_consultation.consultation_type)
        ):
            ensure_interpretation_project_for_consultation(
                db, db_consultation, current_user.id
            )
        elif (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_annotation_type(db_consultation.consultation_type)
        ):
            ensure_annotation_project_for_consultation(
                db, db_consultation, current_user.id
            )
        elif (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_recruitment_type(db_consultation.consultation_type)
        ):
            ensure_recruitment_project_for_consultation(
                db, db_consultation, current_user.id
            )
        report_capture.mark_pending(db_consultation, current_user)
        db.commit()
        return _attach_linked_project_ids(
            db, get_consultation(db, db_consultation.id)
        )
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            existing = db.query(Consultation).filter(
                Consultation.idempotency_key == idempotency_key
            ).first()
            if existing:
                return _attach_linked_project_ids(db, get_consultation(db, existing.id))
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/count", deprecated=True)
def read_consultation_count(
    keyword: Optional[str] = None,
    consultation_code: Optional[str] = None,
    client_name: Optional[str] = None,
    status: Optional[str] = None,
    consultation_date_start: Optional[date] = None,
    consultation_date_end: Optional[date] = None,
    consultation_method: Optional[str] = None,
    consultation_type: Optional[str] = None,
    client_source: Optional[str] = None,
    customer_service_id: Optional[UUID] = None,
    sales_person_id: Optional[UUID] = None,
    follow_up_person_id: Optional[UUID] = None,
    follow_up_status: Optional[str] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return {
        "total": count_consultations(
            db,
            keyword=keyword,
            consultation_code=consultation_code,
            client_name=client_name,
            status=status,
            consultation_date_start=consultation_date_start,
            consultation_date_end=consultation_date_end,
            consultation_method=consultation_method,
            consultation_type=consultation_type,
            client_source=client_source,
            customer_service_id=customer_service_id,
            sales_person_id=sales_person_id,
            follow_up_person_id=follow_up_person_id,
            follow_up_status=follow_up_status,
            field_filters=_field_filters(field_filters),
        )
    }


@router.get("/page", response_model=PageResponse[ConsultationResponse])
def read_consultation_page(
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    keyword: Optional[str] = None,
    consultation_code: Optional[str] = None,
    client_name: Optional[str] = None,
    status: Optional[str] = None,
    consultation_date_start: Optional[date] = None,
    consultation_date_end: Optional[date] = None,
    consultation_method: Optional[str] = None,
    consultation_type: Optional[str] = None,
    client_source: Optional[str] = None,
    customer_service_id: Optional[UUID] = None,
    sales_person_id: Optional[UUID] = None,
    follow_up_person_id: Optional[UUID] = None,
    follow_up_status: Optional[str] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    filters = dict(
        keyword=keyword, consultation_code=consultation_code,
        client_name=client_name, status=status,
        consultation_date_start=consultation_date_start,
        consultation_date_end=consultation_date_end,
        consultation_method=consultation_method,
        consultation_type=consultation_type, client_source=client_source,
        customer_service_id=customer_service_id, sales_person_id=sales_person_id,
        follow_up_person_id=follow_up_person_id,
        follow_up_status=follow_up_status,
        field_filters=_field_filters(field_filters),
    )
    items = attach_linked_projects(db, get_consultations(db, skip=skip, limit=limit, **filters))
    return {
        "items": items,
        "total": resolve_page_total(
            items, skip, lambda: count_consultations(db, **filters),
        ),
    }


@router.get("/", response_model=List[ConsultationResponse], deprecated=True)
def read_consultations(
    skip: int = 0, 
    limit: int = Query(100, ge=1, le=500), 
    keyword: Optional[str] = None,
    consultation_code: Optional[str] = None,
    client_name: Optional[str] = None,
    status: Optional[str] = None,
    consultation_date_start: Optional[date] = None,
    consultation_date_end: Optional[date] = None,
    consultation_method: Optional[str] = None,
    consultation_type: Optional[str] = None,
    client_source: Optional[str] = None,
    customer_service_id: Optional[UUID] = None,
    sales_person_id: Optional[UUID] = None,
    follow_up_person_id: Optional[UUID] = None,
    follow_up_status: Optional[str] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return attach_linked_projects(db, get_consultations(
        db, 
        skip=skip, 
        limit=limit,
        keyword=keyword,
        consultation_code=consultation_code,
        client_name=client_name,
        status=status,
        consultation_date_start=consultation_date_start,
        consultation_date_end=consultation_date_end,
        consultation_method=consultation_method,
        consultation_type=consultation_type,
        client_source=client_source,
        customer_service_id=customer_service_id,
        sales_person_id=sales_person_id,
        follow_up_person_id=follow_up_person_id,
        follow_up_status=follow_up_status,
        field_filters=_field_filters(field_filters),
    ))


@router.get("/work-report/pending")
def pending_consultation_reports(db: Session = Depends(get_db), current_user: AppUser = Depends(get_current_user)):
    return report_capture.pending(db, current_user)


@router.get("/{consultation_id}/work-report")
def consultation_report_context(consultation_id: UUID, db: Session = Depends(get_db), current_user: AppUser = Depends(get_current_user)):
    return report_capture.capture_context(db, current_user, consultation_id)


@router.post("/{consultation_id}/work-report")
def save_consultation_report(consultation_id: UUID, payload: report_capture.ConsultationReportWrite, db: Session = Depends(get_db), current_user: AppUser = Depends(require_any_permission("consultations:write"))):
    return report_capture.submit(db, current_user, consultation_id, payload)


@router.get("/{consultation_id}", response_model=ConsultationResponse)
def read_consultation(consultation_id: UUID, db: Session = Depends(get_db)):
    db_consultation = get_consultation(db, consultation_id=consultation_id)
    if not db_consultation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")
    return _attach_linked_project_ids(db, db_consultation)


@router.patch(
    "/{consultation_id}/text-field",
    response_model=ConsultationResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def update_consultation_text_field(
    consultation_id: UUID,
    payload: TextFieldUpdate,
    db: Session = Depends(get_db),
):
    consultation = db.get(Consultation, consultation_id)
    if not consultation:
        raise HTTPException(status_code=404, detail="咨询记录不存在")
    try:
        changed = apply_text_field_update(
            consultation,
            payload,
            CONSULTATION_TEXT_FIELDS,
        )
        if changed:
            db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    return _attach_linked_project_ids(
        db,
        get_consultation(db, consultation_id=consultation_id),
    )


@router.patch(
    "/{consultation_id}/intake-text-field",
    response_model=ConsultationResponse,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def update_consultation_intake_text_field(
    consultation_id: UUID,
    payload: TextFieldUpdate,
    db: Session = Depends(get_db),
):
    consultation = db.get(Consultation, consultation_id)
    if not consultation:
        raise HTTPException(status_code=404, detail="咨询记录不存在")
    try:
        project_type = _confirmation_project_type(consultation.consultation_type)
        rules = CONSULTATION_INTAKE_TEXT_FIELDS.get(project_type, {})
        rule = rules.get(payload.field)
        if rule is None:
            raise ValueError("该售前字段不支持快捷编辑")
        assert_fresh(consultation, payload.expected_updated_at)
        value = normalize_text_value(payload.value, rule)
        merged = dict(consultation.project_intake or {})
        merged[payload.field] = value
        normalized = validated_intake(project_type, merged)
        if normalized != (consultation.project_intake or {}):
            consultation.project_intake = report_capture.preserve_capture(consultation.project_intake, normalized)
            consultation.updated_at = datetime.now()
            db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    return _attach_linked_project_ids(
        db,
        get_consultation(db, consultation_id=consultation_id),
    )


@router.put("/{consultation_id}", response_model=ConsultationResponse)
def update_consultation_endpoint(
    consultation_id: UUID,
    consultation_update: ConsultationUpdate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    existing = get_consultation(db, consultation_id=consultation_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")
    target_type = (
        consultation_update.consultation_type
        if "consultation_type" in consultation_update.model_fields_set
        else existing.consultation_type
    )
    try:
        validate_consultation_required_fields(consultation_update, existing)
        _validate_development_link(db, existing, consultation_update, target_type)
        if (target_type in DEVELOPMENT_TYPES
                and _consultation_value(consultation_update, "status", existing) == CONSULTATION_CONFIRMED_STATUS
                and not db.query(DevelopmentProject.id).filter_by(consultation_id=consultation_id).first()):
            raise ValueError("请通过确认建项窗口提交开发/AI项目")
        validate_consultation_project_type_change(db, consultation_id, target_type)
        validate_consultation_annotation_type_change(db, consultation_id, target_type)
        validate_consultation_recruitment_type_change(db, consultation_id, target_type)
        db_consultation = update_consultation(
            db,
            consultation_id=consultation_id,
            consultation_update=consultation_update,
            commit=False,
            actor=current_user,
        )
        if (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_interpretation_type(db_consultation.consultation_type)
        ):
            ensure_interpretation_project_for_consultation(
                db, db_consultation, current_user.id
            )
        elif (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_annotation_type(db_consultation.consultation_type)
        ):
            ensure_annotation_project_for_consultation(
                db, db_consultation, current_user.id
            )
        elif (
            db_consultation.status == CONSULTATION_CONFIRMED_STATUS
            and is_recruitment_type(db_consultation.consultation_type)
        ):
            ensure_recruitment_project_for_consultation(
                db, db_consultation, current_user.id
            )
        db.commit()
        return _attach_linked_project_ids(
            db, get_consultation(db, consultation_id)
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{consultation_id}/create-project", response_model=TranslationProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project_from_consultation(
    consultation_id: UUID,
    body: CreateProjectFromConsultationRequest,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """
    基于已确认的咨询记录创建翻译项目。
    项目名称默认复用笔译项目详情的自动命名规则。
    避免重复：同一条咨询只能生成一个翻译项目。
    """
    db_consultation = get_consultation(db, consultation_id=consultation_id)
    if not db_consultation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")

    if db_consultation.status != CONSULTATION_CONFIRMED_STATUS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="只有已确认的咨询才能生成项目详情")

    if is_interpretation_type(db_consultation.consultation_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="口译咨询在确认时自动生成口译项目，无需再次生成",
        )

    if not is_translation_type(db_consultation.consultation_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该咨询类型不生成笔译项目，请使用对应的专用项目模块",
        )

    existing_project = (
        db.query(TranslationProject)
        .filter(TranslationProject.consultation_id == consultation_id)
        .first()
    )
    if existing_project:
        if existing_project.project_status in (None, "", "pending", "pending_confirmation"):
            existing_project.project_status = PROJECT_CONFIRMED_STATUS
            db.commit()
            db.refresh(existing_project)
        return existing_project

    intake_values = validated_intake(
        "translation", getattr(db_consultation, "project_intake", None) or {}
    )
    project_name = (body.project_name or "").strip() or build_auto_project_name(
        getattr(db_consultation, "client_short_name", None),
        language_pair=intake_values.get("language_pair"),
        customer_deadline_time=intake_values.get("customer_deadline_time"),
    )
    if not project_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="客户简称缺失，无法按规则生成项目名称",
        )

    from consultation_translation_draft import project_values
    project_data = TranslationProjectCreate(
        **project_values(intake_values),
        task_type=CONSULTATION_TASK_TYPE_LABELS.get(
            db_consultation.consultation_type,
            db_consultation.consultation_type,
        ),
        consultation_id=db_consultation.id,
        client_id=db_consultation.client_id,
        sub_client_id=db_consultation.sub_client_id,
        customer_reception_time=db_consultation.consultation_time,
        project_status=PROJECT_CONFIRMED_STATUS,
        created_by=current_user.id,
        submission_mode='draft',
        sub_orders_reviewed=True,
    )

    new_project = create_translation_project(
        db, project_data, operation_source="consultation_confirmation",commit=False,folder_root=True,
    )
    from consultation_translation_draft import attach_conversion
    attach_conversion(db,db_consultation,new_project,current_user.id)
    db.commit()
    return new_project


@router.delete(
    "/{consultation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_any_permission("consultations:write"))],
)
def delete_consultation_endpoint(consultation_id: UUID, db: Session = Depends(get_db)):
    try:
        success = delete_consultation(db, consultation_id=consultation_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该咨询仍被其他业务数据引用，不能删除")
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="咨询记录不存在")
    return None
