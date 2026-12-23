"""标注项目 API 数据契约。"""
from tax_prices import TaxPrices

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Optional
from uuid import UUID
from annotation_progress_time import business_now, business_datetime, project_progress_datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, field_serializer, model_validator
from path_security import validate_managed_path
from schemas import ProjectRoleAssignmentInput, ProjectRoleAssignmentResponse
from annotation_material_schemas import MaterialChanges
from annotation_progress_chat import CreationChatDelivery, ProgressChatDelivery


ANNOTATION_PROJECT_TYPE_LABELS = {
    "paired_collection_annotation": "双人采标",
    "single_collection_annotation": "单人采标",
    "multi_collection_annotation": "多人采标",
    "single_audio_collection": "单人音频采集",
    "paired_audio_collection": "双人音频采集",
    "multi_audio_collection": "多人音频采集",
    "online_dispatch": "线上派遣",
    "onsite_dispatch": "驻场派遣",
    "audio_collection": "音频采集",
    "audio_annotation": "音频标注",
    "audio_evaluation": "音频评测",
    "text_evaluation": "文本评测",
    "text_annotation": "文本标注",
    "quality_inspection": "质检",
    "listening_test": "测听",
    "slot_deduction": "扣槽",
    "generalization": "泛化",
    "translation": "翻译",
    "ai_evaluation": "ai评测",
}
ANNOTATION_PROJECT_STATUS_LABELS = {
    "assessment_preparation": "准备考核",
    "assessment_in_progress": "考核中",
    "assessment_completed": "考核结束",
    "initial_consultation": "初步咨询",
    "consultation_no_result": "初步咨询后无结果",
    "resource_sourcing": "资源开拓",
    "resource_sourcing_cancelled": "取消资源开拓",
    "trial_preparation": "试标准备",
    "trial_in_progress": "试标中",
    "trial_submitted": "试标已提交",
    "trial_passed": "试标通过",
    "trial_failed": "试标未通过",
    "trial_partially_passed": "部分试标通过",
    "project_in_progress": "项目进行中",
    "sent_to_client": "已发客户",
    "client_feedback": "客户反馈",
    "cancelled": "已取消",
    "partially_cancelled": "已部分取消",
    "paused": "暂停",
    "actively_abandoned": "主动放弃",
    "ended": "已结束",
}
ANNOTATION_PROJECT_PRIORITY_LABELS = {
    "low": "低",
    "medium": "中",
    "high": "高",
}
ANNOTATION_PROJECT_STATUSES = set(ANNOTATION_PROJECT_STATUS_LABELS)
ANNOTATION_PROJECT_PRIORITIES = set(ANNOTATION_PROJECT_PRIORITY_LABELS)
ANNOTATION_ORDER_NO_PATTERN = re.compile(r"^AP-[A-Z0-9][A-Z0-9._-]*$")
CURRENCY_SYMBOLS = {
    "CNY": "￥",
    "USD": "$",
    "HKD": "HK$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
}


def _nullable_text(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def currency_symbol(code=None) -> str:
    if not code or not str(code).strip():
        return CURRENCY_SYMBOLS["CNY"]
    normalized = str(code).strip().upper()
    return CURRENCY_SYMBOLS.get(normalized, normalized)


class AnnotationLanguageRegion(BaseModel):
    """当前订单语言项的地区要求，不依赖行政区划目录。"""
    city: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    street: Optional[str] = Field(default=None, max_length=100)

    @field_validator("city", "district", "street", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return _nullable_text(value)


class AnnotationLanguageItemInput(BaseModel):
    id: Optional[UUID] = None
    source_language_id: UUID
    target_language_id: Optional[UUID] = None
    regions: list[AnnotationLanguageRegion] = Field(default_factory=list)

    @field_validator("regions")
    @classmethod
    def remove_empty_regions(cls, values):
        return [row for row in values if row.city or row.district or row.street]

    @model_validator(mode="after")
    def validate_distinct(self):
        if self.target_language_id == self.source_language_id:
            raise ValueError("语言方向的两个语种不能相同")
        return self

    @property
    def key(self):
        return self.source_language_id, self.target_language_id


class AnnotationLanguageItemResponse(AnnotationLanguageItemInput):
    id: UUID
    sequence_no: int
    source_language_label: str
    target_language_label: Optional[str] = None
    display: str
    model_config = ConfigDict(from_attributes=True)


class AnnotationPriceItemInput(BaseModel):
    tax_prices: TaxPrices | None = None
    id: Optional[UUID] = None
    project_type: Optional[str] = None
    source_language_id: Optional[UUID] = None
    target_language_id: Optional[UUID] = None
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    unit: str = Field(min_length=1, max_length=50)
    remarks: Optional[str] = None

    @field_validator("project_type", "remarks", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        return _nullable_text(value)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value):
        value = _nullable_text(value)
        if value is None:
            return None
        value = value.upper()
        if len(value) != 3:
            raise ValueError("报价币种必须为三位代码")
        return value

    @field_validator("unit")
    @classmethod
    def normalize_unit(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("计价单位不能为空")
        return value

    @model_validator(mode="after")
    def validate_language_scope(self):
        if self.target_language_id is not None and self.source_language_id is None:
            raise ValueError("价格语言范围缺少源语种")
        return self

    @property
    def language_key(self):
        if self.source_language_id is None:
            return None
        return self.source_language_id, self.target_language_id


class AnnotationPriceItemResponse(AnnotationPriceItemInput):
    id: UUID
    sequence_no: int
    source_language_label: Optional[str] = None
    target_language_label: Optional[str] = None
    language_display: Optional[str] = None
    display: str
    model_config = ConfigDict(from_attributes=True)


class AnnotationAssigneeRateInput(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    unit: str
    remarks: Optional[str] = None

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value):
        if value not in {"item", "second", "minute", "hour"}:
            raise ValueError("不支持的计价单位")
        return value


class AnnotationAssigneeInput(BaseModel):
    id: Optional[UUID] = None
    person_id: UUID
    assignment_role: str = "annotator"
    language_item_id: Optional[UUID] = None
    audio_duration_value: Optional[Decimal] = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    audio_duration_unit: Optional[str] = None
    custom_values: dict = Field(default_factory=dict)
    assignment_status: str = "assigned"
    quality_score: Optional[str] = None
    evaluation_note: Optional[str] = None
    # 未提交保留原值；显式 null 删除；对象在项目事务内保存。
    rate: Optional[AnnotationAssigneeRateInput] = None

    @field_validator("assignment_status")
    @classmethod
    def validate_status(cls, value):
        if value not in {"assigned", "in_progress", "completed", "cancelled"}:
            raise ValueError("不支持的标注人员安排状态")
        return value

    @field_validator("assignment_role")
    @classmethod
    def validate_role(cls, value):
        if value not in {"annotator", "quality_inspector"}:
            raise ValueError("不支持的正式安排角色")
        return value

    @field_validator("audio_duration_unit")
    @classmethod
    def validate_duration_unit(cls, value):
        if value is not None and value not in {"second", "minute", "hour"}:
            raise ValueError("不支持的音频时长单位")
        return value

    @field_validator("quality_score", "evaluation_note", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        return _nullable_text(value)


class AnnotationAssigneeRateInline(BaseModel):
    id: UUID
    amount: Decimal
    currency: Optional[str] = None
    unit: str
    remarks: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class AnnotationAssigneeResponse(AnnotationAssigneeInput):
    id: UUID
    sequence_no: int
    person_name: str
    resource_code: Optional[str] = None
    rate: Optional[AnnotationAssigneeRateInline] = None
    model_config = ConfigDict(from_attributes=True)


class AnnotationProjectWrite(BaseModel):
    client_source: Optional[str] = Field(default=None, max_length=500)
    task_image_upload_ids: list[UUID] | None = Field(default=None, max_length=9)
    area_id: Optional[UUID] = None
    material_changes: Optional[MaterialChanges] = None
    project_name: Optional[str] = None
    project_types: list[str] = Field(default_factory=list, max_length=11)
    task_description: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    second_sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    sub_client_name: Optional[str] = Field(default=None, max_length=255)
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    client_code: Optional[str] = None
    manager_contact: Optional[str] = None
    client_contact_method: Optional[str] = Field(default=None,max_length=5000)
    client_contact_description: Optional[str] = Field(default=None,max_length=5000)
    client_contact_job_title: Optional[str] = Field(default=None, max_length=100)
    client_contact_department: Optional[str] = Field(default=None, max_length=100)
    client_contact_company: Optional[str] = Field(default=None, max_length=200)
    client_contact_version: Optional[str] = Field(default=None,max_length=64)
    contact_name: Optional[str] = None
    customer_order_no: Optional[str] = None
    email_subject_preview: Optional[str] = Field(default=None, max_length=1000)
    project_status: str = "initial_consultation"
    priority: str = "medium"
    language_region: Optional[str] = None
    status_effective_on: datetime = Field(default_factory=lambda: project_progress_datetime(business_now()))
    custom_values: dict = Field(default_factory=dict)
    potential_demand: Optional[str] = None
    project_path: Optional[str] = None
    quotation_path: Optional[str] = None
    contract_path: Optional[str] = None
    contract_files: Optional[list[str]] = None
    task_dispatched_at: Optional[datetime] = None
    task_submitted_at: Optional[datetime] = None
    client_manager_id: Optional[UUID] = None
    customer_consultation_time: Optional[datetime] = None
    customer_confirmation_time: Optional[datetime] = None
    language_items: list[AnnotationLanguageItemInput] = Field(default_factory=list)
    price_items: list[AnnotationPriceItemInput] = Field(default_factory=list)
    assignees: list[AnnotationAssigneeInput] = Field(default_factory=list)
    role_assignments: list[ProjectRoleAssignmentInput] = Field(default_factory=list)

    @field_validator('status_effective_on', 'task_dispatched_at', 'task_submitted_at',
                     'customer_consultation_time', 'customer_confirmation_time')
    @classmethod
    def normalize_business_time(cls, value):
        return project_progress_datetime(value) if value is not None else None

    @field_validator("project_path", "quotation_path", "contract_path")
    @classmethod
    def validate_network_paths(cls, value):
        return validate_managed_path(value)

    @field_validator(
        "project_name", "task_description", "client_name", "client_short_name",
        "client_code", "manager_contact", "contact_name", "customer_order_no", "email_subject_preview", "potential_demand",
        "project_path", "quotation_path", "contract_path", "language_region",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value):
        return _nullable_text(value)

    @field_validator("project_types")
    @classmethod
    def validate_project_types(cls, values):
        normalized = []
        for value in values:
            if value not in ANNOTATION_PROJECT_TYPE_LABELS:
                raise ValueError(f"不支持的项目子类型：{value}")
            if value not in normalized:
                normalized.append(value)
        return normalized

    @field_validator("project_status")
    @classmethod
    def validate_status(cls, value):
        if value not in ANNOTATION_PROJECT_STATUSES:
            raise ValueError("不支持的标注项目状态")
        return value

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, value):
        if value not in ANNOTATION_PROJECT_PRIORITIES:
            raise ValueError("不支持的标注项目优先次序")
        return value

    @model_validator(mode="after")
    def validate_project(self):
        if (
            self.task_dispatched_at and self.task_submitted_at
            and self.task_submitted_at < self.task_dispatched_at
        ):
            raise ValueError("任务提交时间不能早于任务派发时间")

        language_keys = [item.key for item in self.language_items]
        if len(set(language_keys)) != len(language_keys):
            raise ValueError("同一语言或语言方向不能重复")

        project_types = set(self.project_types)
        language_key_set = set(language_keys)
        for item in self.price_items:
            if item.project_type and item.project_type not in project_types:
                raise ValueError("价格明细引用了当前项目未选择的项目子类型")
            if item.language_key and item.language_key not in language_key_set:
                raise ValueError("价格明细引用了当前项目未选择的语言项")
        assignee_keys = [
            (item.person_id, item.language_item_id, item.assignment_role)
            for item in self.assignees
        ]
        if len(assignee_keys) != len(set(assignee_keys)):
            raise ValueError("同一人员、语种与角色不能重复安排")
        return self


class AnnotationProjectCreate(AnnotationProjectWrite):
    manager_change_reason: Optional[str] = Field(default=None, max_length=500)
    chat_delivery: Optional[CreationChatDelivery] = None
    parent_project_id: Optional[UUID] = None
    copy_source_language_item_id: Optional[UUID] = None
    expected_parent_updated_at: Optional[datetime] = None
    copy_parent_materials: bool = True

    @field_validator('expected_parent_updated_at')
    @classmethod
    def normalize_parent_version(cls, value):
        return project_progress_datetime(value) if value is not None else None


class AnnotationChildBatchCreate(BaseModel):
    items: list[AnnotationProjectCreate] = Field(min_length=1, max_length=100)


class AnnotationProjectUpdate(AnnotationProjectWrite):
    manager_change_reason: Optional[str] = Field(default=None, max_length=500)
    expected_updated_at: Optional[datetime] = None
    restore_inheritance: list[str] = Field(default_factory=list)

    @field_validator('expected_updated_at')
    @classmethod
    def normalize_version(cls, value):
        return project_progress_datetime(value) if value is not None else None


def normalize_annotation_order_no(value: str) -> str:
    normalized = str(value or "").strip().upper()
    if not normalized:
        raise ValueError("请输入新订单号")
    if len(normalized) > 50:
        raise ValueError("订单号不能超过 50 个字符")
    if not ANNOTATION_ORDER_NO_PATTERN.fullmatch(normalized):
        raise ValueError("标注订单号必须以 AP- 开头，且只能包含字母、数字、点、横线和下划线")
    return normalized


class AnnotationProjectOrderNoUpdate(BaseModel):
    new_order_no: str
    reason: str = Field(max_length=500)
    expected_updated_at: Optional[datetime] = None

    @field_validator("new_order_no", mode="before")
    @classmethod
    def validate_order_no(cls, value):
        return normalize_annotation_order_no(value)

    @field_validator("reason", mode="before")
    @classmethod
    def validate_reason(cls, value):
        normalized = str(value or "").strip()
        if not normalized:
            raise ValueError("请填写修改原因")
        return normalized


from chat_saved_sources import ChatSourceWrite

class AnnotationProjectStatusUpdate(BaseModel):
    chat_sources: list[ChatSourceWrite] = Field(default_factory=list,max_length=20)
    chat_delivery: ProgressChatDelivery | None = None
    project_status: str
    effective_on: datetime = Field(default_factory=lambda: project_progress_datetime(business_now()))
    change_note: str = Field(min_length=1, max_length=10000)
    progress_only: bool = False

    expected_updated_at: Optional[datetime] = None

    @field_validator("effective_on", "expected_updated_at")
    @classmethod
    def normalize_progress_time(cls, value):
        return project_progress_datetime(value)

    @field_validator("project_status")
    @classmethod
    def validate_status(cls, value):
        if value not in ANNOTATION_PROJECT_STATUSES:
            raise ValueError("不支持的标注项目状态")
        return value

    @field_validator("change_note", mode="before")
    @classmethod
    def normalize_note(cls, value):
        normalized = _nullable_text(value)
        if not normalized:
            raise ValueError("请填写变更说明或进度说明")
        return normalized

    @model_validator(mode="after")
    def validate_note_length(self):
        max_length = 10000
        if len(self.change_note) > max_length:
            label = "进度/说明"
            raise ValueError(f"{label}不能超过 {max_length} 字")
        return self


class AnnotationProjectPriorityUpdate(BaseModel):
    priority: str

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, value):
        if value not in ANNOTATION_PROJECT_PRIORITIES:
            raise ValueError("不支持的标注项目优先次序")
        return value


class AnnotationProjectManagersUpdate(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)
    expected_updated_at: datetime
    client_manager_id: Optional[UUID] = None
    project_manager_ids: Optional[list[UUID]] = None
    # 兼容旧版客户端；新客户端统一提交 project_manager_ids。
    project_manager_id: Optional[UUID] = None

    @field_validator('expected_updated_at')
    @classmethod
    def normalize_manager_version(cls, value):
        return project_progress_datetime(value)

    @field_validator("project_manager_ids")
    @classmethod
    def deduplicate_project_managers(cls, values):
        return list(dict.fromkeys(values)) if values is not None else None


class AnnotationProjectListResponse(BaseModel):
    paired_workspace_available: bool = False
    manager_assignment_history: dict[str, bool] = Field(default_factory=dict)
    @field_serializer('*', when_used='json')
    def serialize_business_time(self, value):
        return business_datetime(value).isoformat() if isinstance(value, datetime) else value

    id: UUID
    order_no: str
    parent_project_id: Optional[UUID] = None
    order_level: int = 0
    area_id: Optional[UUID] = None
    area_labels: list[str] = Field(default_factory=list)
    inheritance_overrides: Optional[list[str]] = None
    child_sequence_no: Optional[int] = None
    parent_order_no: Optional[str] = None
    parent_project_name: Optional[str] = None
    child_count: int = 0
    material_file_count: int = 0
    child_progress_count: int = 0
    child_progress_keys: list[str] = Field(default_factory=list)
    auto_created_child_count: int = 0
    child_status_counts: dict[str, int] = Field(default_factory=dict)
    project_name: Optional[str] = None
    project_types: list[str] = Field(default_factory=list)
    task_description: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    contact_name: Optional[str] = None
    customer_order_no: Optional[str] = None
    email_subject_preview: Optional[str] = None
    project_status: str
    priority: str
    language_region: Optional[str] = None
    status_effective_on: datetime
    custom_values: dict = Field(default_factory=dict)
    role_assignments: list[ProjectRoleAssignmentResponse] = Field(default_factory=list)
    language_items: list[AnnotationLanguageItemResponse] = Field(default_factory=list)
    potential_demand: Optional[str] = None
    project_path: Optional[str] = None
    quotation_path: Optional[str] = None
    contract_path: Optional[str] = None
    task_dispatched_at: Optional[datetime] = None
    task_submitted_at: Optional[datetime] = None
    client_manager_id: Optional[UUID] = None
    client_short_name: Optional[str] = None
    client_code: Optional[str] = None
    client_full_name: Optional[str] = None
    client_manager_name: Optional[str] = None
    sub_client_contact: Optional[str] = None
    parent_client_short_name: Optional[str] = None
    client_name_path: list[str] = Field(default_factory=list)
    sub_client_name: Optional[str] = None
    sub_client_short_name: Optional[str] = None
    language_items_display: Optional[str] = None
    customer_price_summary: Optional[str] = None
    assignee_summary: Optional[str] = None
    arrangement_included: bool = False
    arrangement_membership_updated_at: Optional[datetime] = None
    arrangement_membership_note: Optional[str] = None
    latest_customer_progress_note: Optional[str] = None
    latest_customer_progress_effective_on: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AnnotationDirectionSummary(BaseModel):
    automatic_enabled: bool = False
    direction_count: int = 0
    missing_directions: list[str] = Field(default_factory=list)
    extra_directions: list[str] = Field(default_factory=list)
    invalid_child_order_nos: list[str] = Field(default_factory=list)


class AnnotationProjectDetailResponse(AnnotationProjectListResponse):
    contract_files: list[str] = Field(default_factory=list)
    client_source: Optional[str] = Field(default=None, max_length=500)
    task_image_upload_ids: list[UUID] = Field(default_factory=list)
    direction_summary: Optional[AnnotationDirectionSummary] = None
    consultation_id: Optional[UUID] = None
    consultation_code: Optional[str] = None
    customer_consultation_time: Optional[datetime] = None
    customer_confirmation_time: Optional[datetime] = None
    created_by_name: Optional[str] = None
    legacy_order_no: Optional[str] = None
    legacy_status: Optional[str] = None
    language_items: list[AnnotationLanguageItemResponse] = Field(default_factory=list)
    price_items: list[AnnotationPriceItemResponse] = Field(default_factory=list)
    assignees: list[AnnotationAssigneeResponse] = Field(default_factory=list)


class AnnotationNamePreviewRequest(BaseModel):
    client_short_name: Optional[str] = None
    project_types: list[str] = Field(default_factory=list)
    language_items: list[AnnotationLanguageItemInput] = Field(default_factory=list)
    name_date: Optional[date] = None

    @field_validator("client_short_name", mode="before")
    @classmethod
    def normalize_client_name(cls, value):
        return _nullable_text(value)

    @field_validator("project_types")
    @classmethod
    def validate_types(cls, values):
        for value in values:
            if value not in ANNOTATION_PROJECT_TYPE_LABELS:
                raise ValueError(f"不支持的项目子类型：{value}")
        return list(dict.fromkeys(values))


class AnnotationNamePreviewResponse(BaseModel):
    project_name: str
