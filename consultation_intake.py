"""咨询售前数据校验及确认建项时的一次性映射。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from annotation_models import AnnotationProjectAssignee, AnnotationProjectLanguageItem, AnnotationProjectPriceItem
from annotation_schemas import AnnotationProjectUpdate
from annotation_service import _sync_nested as sync_annotation_nested
from interpretation_models import InterpretationProjectInterpreter, InterpretationProjectLanguageDirection, InterpretationProjectTimeRange
from interpretation_schemas import InterpretationProjectUpdate
from interpretation_service import _sync_nested as sync_interpretation_nested
from models import TranslationProject
from recruitment_schemas import RecruitmentProjectUpdate
from recruitment_service import _sync_languages as sync_recruitment_languages
from word_count_schemas import WordCountCreateMatrix
from word_count_service import save_created_entity_matrix


SCALAR_FIELDS = {
    "translation": (
        "service_content", "file_type_secondary", "language_pair", "customer_deadline_time",
        "priority", "project_contract_type", "project_contract_status", "quotation_required",
        "quotation_status", "quotation_path", "customer_requirement_professional",
        "customer_requirement_special",
    ),
    "interpretation": (
        "project_types", "task_description", "locations", "customer_budget",
        "required_interpreter_count", "required_interpreter_gender", "required_interpretation_level",
        "interpreter_special_requirements", "interpreter_height_requirement",
        "interpreter_appearance_requirement", "interpreter_dress_requirement",
        "interpretation_domain", "interpretation_content", "file_path", "quotation_path",
        "contract_path", "social_post_request", "resource_request", "remarks",
    ),
    "annotation": (
        "project_types", "task_description", "potential_demand", "project_path",
        "quotation_path", "contract_path",
    ),
    "recruitment": (
        "job_description", "position_title", "headcount_min", "headcount_max",
        "target_onboard_type", "target_onboard_date", "employment_start", "employment_end",
        "work_location", "service_fee_type", "service_fee_currency", "service_fee_amount",
        "service_fee_rate", "service_fee_note", "project_path", "quotation_path", "contract_path",
        "social_post_request", "resource_request", "remarks",
    ),
}

PROJECT_TYPE_LABELS = {
    "translation": "笔译项目",
    "interpretation": "口译项目",
    "annotation": "标注项目",
    "recruitment": "招聘项目",
}

INTAKE_FIELD_LABELS = {
    "project_types": "项目类型",
    "time_ranges": "预定时段",
    "language_directions": "口译方向",
    "language_items": "语言范围",
    "price_items": "价格信息",
    "employment_start": "履职开始日期",
    "employment_end": "履职结束日期",
    "word_count_matrix": "工作量统计",
}


def _friendly_intake_validation_error(project_type: str, exc: ValidationError) -> ValueError:
    """把 Pydantic 的技术性错误转换为可直接展示给业务人员的中文提示。"""
    messages = []
    for item in exc.errors():
        message = str(item.get("msg") or "").removeprefix("Value error, ").strip()
        if not any("\u4e00" <= char <= "\u9fff" for char in message):
            field = str((item.get("loc") or [""])[0])
            message = f"{INTAKE_FIELD_LABELS.get(field, '售前信息')}格式不正确"
        if message and message not in messages:
            messages.append(message)
    project_label = PROJECT_TYPE_LABELS.get(project_type, "项目")
    return ValueError(f"{project_label}信息有误：{'；'.join(messages) or '请检查售前信息'}")


def normalize_legacy_interpretation_intake(intake: Optional[dict]) -> dict:
    """安全升级旧版“多个方向 + 一个总人数”，不猜测无法确定的拆分。"""
    data = dict(intake or {})
    directions = [dict(item) for item in (data.get("language_directions") or [])]
    if not directions:
        data["language_directions"] = directions
        data["required_interpreter_count"] = None
        return data

    missing = [item for item in directions if not item.get("required_count")]
    legacy_total = data.get("required_interpreter_count")
    if len(directions) == 1 and len(missing) == 1 and isinstance(legacy_total, int) and legacy_total > 0:
        directions[0]["required_count"] = legacy_total
    elif (
        len(directions) > 1
        and len(missing) == len(directions)
        and isinstance(legacy_total, int)
        and legacy_total == len(directions)
    ):
        for item in directions:
            item["required_count"] = 1

    counts = [item.get("required_count") for item in directions]
    data["language_directions"] = directions
    data["required_interpreter_count"] = (
        sum(counts) if counts and all(isinstance(value, int) and value > 0 for value in counts)
        else legacy_total
    )
    return data


def validated_intake(project_type: str, intake: Optional[dict]) -> dict:
    data = dict(intake or {})
    try:
        # JSONB 与邮件预览都需要可 json.dumps 的结构；mode="json" 会把 date/datetime/UUID 转成字符串。
        if project_type == "interpretation":
            data = normalize_legacy_interpretation_intake(data)
            return InterpretationProjectUpdate(**data).model_dump(mode="json", exclude={"interpreter_assignments", "expected_updated_at"})
        if project_type == "annotation":
            # 旧版咨询表单共用笔译优先级字段，未填写时会提交空值；按未提供处理，沿用标注默认值。
            priority = data.get("priority")
            if priority is None or (isinstance(priority, str) and not priority.strip()):
                data.pop("priority", None)
            return AnnotationProjectUpdate(**data).model_dump(mode="json", exclude={"assignees", "expected_updated_at"})
        if project_type == "recruitment":
            return RecruitmentProjectUpdate(**data).model_dump(mode="json", exclude={"expected_updated_at"})
        if project_type == "translation":
            from consultation_translation_draft import KEY,normalize
            if KEY in data:data[KEY]=normalize(data[KEY])
            # 前端日期选择器清空后会提交空字符串。咨询表的 JSONB 可以保存该值，
            # 但确认建项时不能把空字符串写入项目表的 timestamp 字段。
            if "customer_deadline_time" in data and not str(data["customer_deadline_time"] or "").strip():
                data["customer_deadline_time"] = None
            if "word_count_matrix" in data:
                data["word_count_matrix"] = WordCountCreateMatrix.model_validate(data["word_count_matrix"]).model_dump(mode="json")
            return {key: value for key, value in data.items() if key in {*SCALAR_FIELDS[project_type], "word_count_matrix",KEY}}
        raise ValueError("不支持的项目类型")
    except ValidationError as exc:
        raise _friendly_intake_validation_error(project_type, exc) from exc


def apply_intake(
    db: Session,
    *,
    project_type: str,
    project,
    intake: Optional[dict],
    sub_client_id: Optional[UUID],
    contact_name: Optional[str],
    customer_order_no: Optional[str],
    updated_by: Optional[UUID],
) -> None:
    data = validated_intake(project_type, intake)
    if hasattr(project, "sub_client_id"):
        project.sub_client_id = sub_client_id
    if hasattr(project, "contact_name"):
        project.contact_name = contact_name
    if hasattr(project, "customer_order_no"):
        project.customer_order_no = customer_order_no
    for field in SCALAR_FIELDS[project_type]:
        if field in data:
            setattr(project, field, data[field])

    if project_type == "translation" and "word_count_matrix" in data:
        save_created_entity_matrix(
            db, "project", project.id,
            WordCountCreateMatrix.model_validate(data["word_count_matrix"]),
            updated_by=updated_by,
        )
    elif project_type == "interpretation":
        payload = InterpretationProjectUpdate(**data)
        payload.interpreter_assignments = []
        sync_interpretation_nested(db, project, payload)
    elif project_type == "annotation":
        payload = AnnotationProjectUpdate(**data)
        payload.assignees = []
        sync_annotation_nested(db, project, payload)
    elif project_type == "recruitment":
        sync_recruitment_languages(db, project, RecruitmentProjectUpdate(**data))
    if hasattr(project, "updated_at"):
        project.updated_at = datetime.now()
    db.flush()
