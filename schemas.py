from typing import Optional
from datetime import datetime, date, time
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator, field_serializer
from path_security import validate_managed_path

from language_catalog import normalize_language_pairs
from department_utils import normalize_department
from word_count_schemas import DirectionWordCount, WordCountCreateMatrix, WordCountValues
from translation_customer_type import CustomerType
from translation_document_requirements import QuotationDraft,DocumentNotes
from translation_payment_service import ProjectPayment
from translation_payment_confirmation import PaymentConfirmationWrite
import re

WORD_COUNT_METRIC_TYPES = {
    'words', 'characters_no_spaces', 'cjk_chars_korean_words',
    'foreign_words', 'documents', 'pages',
}

_PROGRESS_PERCENT_RE = re.compile(r"^(?:100|[0-9]|[1-9][0-9])%$")


def normalize_progress_percent(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        number = int(text)
        if 0 <= number <= 100:
            return f"{number}%"
        raise ValueError("进度必须是 0% 到 100%")
    if not _PROGRESS_PERCENT_RE.fullmatch(text):
        raise ValueError("进度必须是 0% 到 100% 的百分比")
    return text


# Auth Schemas
class Token(BaseModel):
    attendance: Optional[dict] = None
    access_token: str
    token_type: str
    user_id: Optional[str] = None
    username: Optional[str] = None
    full_name: Optional[str] = None
    roles: Optional[list[str]] = None
    permissions: Optional[list[str]] = None


class AuthSession(BaseModel):
    can_manage_hr: bool = False
    can_receive_incoming: bool = False
    user_id: str
    username: str
    full_name: str
    roles: list[str]
    permissions: list[str]


class LoginRequest(BaseModel):
    username: str
    password: str
    # 仅在账号或来源 IP 已连续失败若干次时才由前端回传。
    captcha_id: Optional[str] = None
    captcha_code: Optional[str] = None


class CaptchaRequirement(BaseModel):
    required: bool


class CaptchaChallenge(BaseModel):
    captcha_id: str
    image: str
    expires_in: int


# AppUser Schemas
class AppUserBase(BaseModel):
    username: str
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    is_active: Optional[bool] = True
    department: Optional[str] = None
    hire_date: Optional[date] = None
    is_management_trainee: bool = False
    office_city_id: Optional[UUID] = None

    @field_validator('email', mode='before')
    @classmethod
    def normalize_optional_email(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator('department', mode='before')
    @classmethod
    def normalize_department_name(cls, value):
        return normalize_department(value)


class AppUserCreate(AppUserBase):
    password: str


class AppUserUpdate(BaseModel):
    username: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    is_active: Optional[bool] = None
    department: Optional[str] = None
    hire_date: Optional[date] = None
    is_management_trainee: bool = False
    office_city_id: Optional[UUID] = None

    @field_validator('email', mode='before')
    @classmethod
    def normalize_optional_email(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator('department', mode='before')
    @classmethod
    def normalize_department_name(cls, value):
        return normalize_department(value)


class AppUserPasswordReset(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class PersonalPasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class AppUserResponse(AppUserBase):
    id: UUID
    city: Optional[str] = None
    office_name: Optional[str] = None
    annual_leave_year: Optional[int] = None
    annual_leave_days: Optional[int] = None
    annual_leave_next_increase: Optional[date] = None
    mail_profile_configured: bool = False
    mail_display_name: Optional[str] = None
    mail_signature_enabled: bool = False
    mail_account_bound: bool = False
    mail_account_verified: bool = False
    mail_account_verified_at: Optional[datetime] = None
    is_on_leave: bool = False
    leave_start: Optional[datetime] = None
    leave_end: Optional[datetime] = None
    assignment_disabled_reason: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# Role Schemas
class RoleBase(BaseModel):
    role_name: str
    description: Optional[str] = None


class RoleCreate(RoleBase):
    pass


class RoleUpdate(BaseModel):
    role_name: Optional[str] = None
    description: Optional[str] = None


class RoleResponse(RoleBase):
    id: UUID
    permissions: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class RolePermissionsUpdate(BaseModel):
    permissions: list[str] = Field(default_factory=list)


class PermissionItem(BaseModel):
    code: str
    name: str


class PermissionGroup(BaseModel):
    group: str
    permissions: list[PermissionItem]


def _validate_client_name(value, info):
    text = str(value or "").strip()
    label = "客户全称" if info.field_name == "client_name" else "客户简称"
    if not text:
        raise ValueError(f"请填写{label}")
    limit = 255 if info.field_name == "client_name" else 100
    if len(text) > limit:
        raise ValueError(f"{label}不能超过{limit}个字符")
    return text


# Client Schemas
class ClientContactPersonInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    job_title: Optional[str] = Field(default=None, max_length=100)
    department: Optional[str] = Field(default=None, max_length=100)
    company: Optional[str] = Field(default=None, max_length=200)
    company_wechat: Optional[str] = Field(default=None, max_length=200)
    contact_method: str = Field(default='', max_length=5000)
    description: str = Field(default='', max_length=5000)

    @field_validator('name')
    @classmethod
    def nonblank_name(cls, value):
        if not value.strip():raise ValueError('请填写联系人姓名')
        return value.strip()


class ClientBase(BaseModel):
    client_source: Optional[str] = Field(default=None, max_length=500)
    customer_type: Optional[CustomerType] = None
    client_code: Optional[str] = None
    client_name: str
    client_short_name: str
    english_name: Optional[str] = None
    english_short_name: Optional[str] = None
    contact_names: Optional[list[str]] = Field(default=None, max_length=100)
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    manager_contact: Optional[str] = None
    field_level1: Optional[str] = None
    field_level2: Optional[str] = None
    country: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    client_status: Optional[str] = "pending"
    cooperation_start_date: Optional[datetime] = None
    remarks: Optional[str] = None
    cooperation_info: Optional[str] = None

class ClientCreate(ClientBase):
    detailed_address: Optional[str] = Field(default=None, max_length=5000)
    full_address: Optional[str] = Field(default=None, max_length=5000)
    @field_validator("client_name", "client_short_name", mode="before")
    @classmethod
    def validate_client_names(cls, value, info):
        return _validate_client_name(value, info)

    pass

class ClientUpdate(BaseModel):
    client_source: Optional[str] = Field(default=None, max_length=500)
    detailed_address: Optional[str] = Field(default=None, max_length=5000)
    full_address: Optional[str] = Field(default=None, max_length=5000)
    @field_validator("client_name", "client_short_name", mode="before")
    @classmethod
    def validate_client_names(cls, value, info):
        return _validate_client_name(value, info)

    customer_type: Optional[CustomerType] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    english_name: Optional[str] = None
    english_short_name: Optional[str] = None
    contact_names: Optional[list[str]] = Field(default=None, max_length=100)
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    manager_contact: Optional[str] = None
    field_level1: Optional[str] = None
    field_level2: Optional[str] = None
    country: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    client_status: Optional[str] = None
    cooperation_start_date: Optional[datetime] = None
    remarks: Optional[str] = None
    cooperation_info: Optional[str] = None
    expected_updated_at: Optional[datetime] = None

class ClientProjectManagerResponse(BaseModel):
    key: str
    name: str
    account_source: Optional[str] = None


class ClientResponse(ClientBase):
    unverified_legacy_name: Optional[str] = None
    client_source_origin: str = 'manual'
    client_source_consultation_code: Optional[str] = None
    operator_name: Optional[str] = None
    operator_source: Optional[str] = None
    operator_consultation_code: Optional[str] = None
    customer_cohort: str = "new"
    order_count: int = 0
    cohort_info: dict = Field(default_factory=dict)
    registration_source: str = "历史数据（未记录）"
    project_managers: list[ClientProjectManagerResponse] = Field(default_factory=list)
    detailed_address: Optional[str] = Field(default=None, max_length=5000)
    full_address: Optional[str] = None
    client_status: Optional[str] = Field(default="pending",validation_alias=AliasChoices("_auto_client_status","client_status"))
    cooperation_start_date: Optional[datetime] = Field(default=None,validation_alias=AliasChoices("_auto_cooperation_start_date","cooperation_start_date"))
    id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    sub_clients: list['SubClientResponse'] = Field(default_factory=list)

    @field_serializer('cooperation_start_date',when_used='json')
    def serialize_cooperation_date(self,value):
        from annotation_progress_time import business_datetime
        return business_datetime(value).isoformat() if value else None

    model_config = ConfigDict(from_attributes=True)


class ClientContactBase(BaseModel):
    client_id: Optional[UUID] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    contact_name: Optional[str] = None
    manager_contact: Optional[str] = None
    visit_count: Optional[int] = 0
    visit_date: Optional[date] = None
    visit_type: Optional[str] = None
    client_attitude: Optional[str] = None
    description: Optional[str] = None
    follow_up_count: Optional[int] = 0
    follow_up_date: Optional[date] = None
    follow_up_status: Optional[str] = None
    remarks: Optional[str] = None


class ClientContactCreate(ClientContactBase):
    pass


class ClientContactUpdate(BaseModel):
    client_id: Optional[UUID] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    contact_name: Optional[str] = None
    manager_contact: Optional[str] = None
    visit_count: Optional[int] = None
    visit_date: Optional[date] = None
    visit_type: Optional[str] = None
    client_attitude: Optional[str] = None
    description: Optional[str] = None
    follow_up_count: Optional[int] = None
    follow_up_date: Optional[date] = None
    follow_up_status: Optional[str] = None
    remarks: Optional[str] = None


class ClientContactResponse(ClientContactBase):
    id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# SubClient Schemas
class SubClientBase(BaseModel):
    full_address: Optional[str] = Field(default=None, max_length=5000)
    detailed_address: Optional[str] = Field(default=None, max_length=5000)
    customer_type: Optional[CustomerType] = None
    sub_client_code: Optional[str] = None
    client_name: str
    client_short_name: str
    english_name: Optional[str] = None
    english_short_name: Optional[str] = None
    contact_names: Optional[list[str]] = Field(default=None, max_length=100)
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    manager_contact: Optional[str] = None
    field_level1: Optional[str] = None
    field_level2: Optional[str] = None
    country: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    client_status: Optional[str] = "pending"
    cooperation_start_date: Optional[datetime] = None
    remarks: Optional[str] = None

class SubClientCreate(SubClientBase):
    parent_sub_client_id: Optional[UUID] = None
    client_name: Optional[str] = Field(default=None, max_length=255)

    @field_validator("client_short_name", mode="before")
    @classmethod
    def validate_client_names(cls, value, info):
        return _validate_client_name(value, info)

    @field_validator("client_name", mode="before")
    @classmethod
    def normalize_optional_full_name(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    parent_client_id: UUID

class SubClientUpdate(BaseModel):
    parent_sub_client_id: Optional[UUID] = None
    full_address: Optional[str] = Field(default=None, max_length=5000)
    detailed_address: Optional[str] = Field(default=None, max_length=5000)
    @field_validator("client_short_name", mode="before")
    @classmethod
    def validate_client_names(cls, value, info):
        return _validate_client_name(value, info)

    @field_validator("client_name", mode="before")
    @classmethod
    def normalize_optional_full_name(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    customer_type: Optional[CustomerType] = None
    sub_client_code: Optional[str] = None
    client_name: Optional[str] = Field(default=None, max_length=255)
    client_short_name: Optional[str] = None
    english_name: Optional[str] = None
    english_short_name: Optional[str] = None
    contact_names: Optional[list[str]] = Field(default=None, max_length=100)
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    manager_contact: Optional[str] = None
    field_level1: Optional[str] = None
    field_level2: Optional[str] = None
    country: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    client_status: Optional[str] = None
    cooperation_start_date: Optional[datetime] = None
    remarks: Optional[str] = None
    expected_updated_at: Optional[datetime] = None

class SubClientResponse(SubClientBase):
    unverified_legacy_name: Optional[str] = None
    parent_sub_client_id: Optional[UUID] = None
    client_status: Optional[str] = Field(default="pending",validation_alias=AliasChoices("_auto_client_status","client_status"))
    cooperation_start_date: Optional[datetime] = Field(default=None,validation_alias=AliasChoices("_auto_cooperation_start_date","cooperation_start_date"))
    id: UUID
    parent_client_id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_serializer('cooperation_start_date',when_used='json')
    def serialize_cooperation_date(self,value):
        from annotation_progress_time import business_datetime
        return business_datetime(value).isoformat() if value else None

    model_config = ConfigDict(from_attributes=True)


# Consultation Schemas
from consultation_outcome import FailureReasonInput

class ConsultationBase(BaseModel):
    consultation_code: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    contact_name: Optional[str] = Field(default=None, max_length=255)
    customer_order_no: Optional[str] = Field(default=None, max_length=150)
    project_name: Optional[str] = Field(default=None, max_length=500)
    project_intake: dict = Field(default_factory=dict)
    project_intake_version: int = 2
    consultation_time: Optional[datetime] = None
    consultation_method: Optional[str] = Field(default=None, max_length=50)
    consultation_method_detail: Optional[str] = Field(default=None, max_length=255)
    client_source: Optional[str] = None
    source_keyword: Optional[str] = None
    consultation_description: Optional[str] = None
    remarks: Optional[str] = None
    customer_service_id: Optional[UUID] = None
    sales_person_id: Optional[UUID] = None
    status: Optional[str] = "pending"
    consultation_type: Optional[str] = None
    handling_method: Optional[str] = None
    editor_id: Optional[UUID] = None
    follow_up_count: Optional[int] = 0
    follow_up_time: Optional[datetime] = None
    follow_up_status: Optional[str] = None
    follow_up_remarks: Optional[str] = None
    follow_up_person_id: Optional[UUID] = None

class ConsultationCreate(ConsultationBase):
    sub_client_name: Optional[str] = Field(default=None,max_length=255)
    sub_client_short_name: Optional[str] = Field(default=None,max_length=100)
    failure_reason: Optional[FailureReasonInput] = None
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    contact_people_updated_at: Optional[datetime] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    manager_contact: Optional[str] = None

class ConsultationUpdate(BaseModel):
    sub_client_name: Optional[str] = Field(default=None,max_length=255)
    sub_client_short_name: Optional[str] = Field(default=None,max_length=100)
    failure_reason: Optional[FailureReasonInput] = None
    contact_people: Optional[list[ClientContactPersonInput]] = Field(default=None, max_length=100)
    contact_people_updated_at: Optional[datetime] = None
    consultation_code: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    contact_name: Optional[str] = Field(default=None, max_length=255)
    customer_order_no: Optional[str] = Field(default=None, max_length=150)
    project_name: Optional[str] = Field(default=None, max_length=500)
    project_intake: Optional[dict] = None
    project_intake_version: Optional[int] = None
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    manager_contact: Optional[str] = None
    consultation_time: Optional[datetime] = None
    consultation_method: Optional[str] = Field(default=None, max_length=50)
    consultation_method_detail: Optional[str] = Field(default=None, max_length=255)
    client_source: Optional[str] = None
    source_keyword: Optional[str] = None
    consultation_description: Optional[str] = None
    remarks: Optional[str] = None
    customer_service_id: Optional[UUID] = None
    sales_person_id: Optional[UUID] = None
    status: Optional[str] = None
    consultation_type: Optional[str] = None
    handling_method: Optional[str] = None
    editor_id: Optional[UUID] = None
    follow_up_count: Optional[int] = None
    follow_up_time: Optional[datetime] = None
    follow_up_status: Optional[str] = None
    follow_up_remarks: Optional[str] = None
    follow_up_person_id: Optional[UUID] = None
    expected_updated_at: Optional[datetime] = None

class ConsultationResponse(ConsultationBase):
    failure_reason: Optional[FailureReasonInput] = None
    contact_people: list[ClientContactPersonInput] = Field(default_factory=list)
    contact_people_updated_at: Optional[datetime] = None
    id: UUID
    client_code: Optional[str] = None
    client_name: Optional[str] = None
    client_short_name: Optional[str] = None
    manager_contact: Optional[str] = None
    translation_project_id: Optional[UUID] = None
    interpretation_project_id: Optional[UUID] = None
    annotation_project_id: Optional[UUID] = None
    development_project_id: Optional[UUID] = None
    recruitment_project_id: Optional[UUID] = None
    linked_project_type: Optional[str] = None
    linked_project_id: Optional[UUID] = None
    linked_project_order_no: Optional[str] = None
    linked_project_name: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    sub_client_code: Optional[str] = None
    sub_client_name: Optional[str] = None
    sub_client_short_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# Translator Schemas
class TranslatorFieldsBase(BaseModel):
    translator_code: Optional[str] = None
    translator_name: str
    cooperation_type: Optional[str] = None
    contact_info: Optional[str] = None
    translation_type: Optional[str] = None
    interpretation_level: Optional[Literal['初级', '中级', '高级']] = None
    quality_score: Optional[str] = None
    direction: Optional[str] = None
    default_priority: Optional[int] = 0
    schedule_remarks: Optional[str] = None
    languages: Optional[str] = None
    gender: Optional[str] = None
    height: Optional[str] = None
    appearance: Optional[str] = None
    nationality: Optional[str] = None
    ethnicity: Optional[str] = None
    phone: Optional[str] = None
    phone2: Optional[str] = None
    email1: Optional[str] = None
    email2: Optional[str] = None
    resume_path: Optional[str] = None
    other_contact: Optional[str] = None
    overdue_count: Optional[int] = 0
    overall_rating: Optional[str] = None
    first_contact_date: Optional[datetime] = None
    remarks: Optional[str] = None
    status: Optional[str] = "standby"
    available_time_slot: Optional[str] = None
    daily_accept_count: Optional[int] = None
    hourly_speed: Optional[int] = None
    daily_word_capacity: Optional[int] = None
    can_cloud_edit: Optional[bool] = None
    can_revision: Optional[bool] = None
    domain_skills: Optional[list] = []
    availability_updated_at: Optional[datetime] = None

    @field_validator('first_contact_date', 'availability_updated_at', mode='before')
    @classmethod
    def normalize_optional_datetime(cls, value):
        """兼容旧客户端将空日期字段提交为空字符串的情况。"""
        if isinstance(value, str) and not value.strip():
            return None
        return value

class TranslatorCreate(TranslatorFieldsBase):
    cloud_revision: Optional[str] = None
    daily_rate: Optional[str] = None
    pass

class TranslatorUpdate(BaseModel):
    translator_code: Optional[str] = None
    translator_name: Optional[str] = None
    cooperation_type: Optional[str] = None
    contact_info: Optional[str] = None
    translation_type: Optional[str] = None
    interpretation_level: Optional[Literal['初级', '中级', '高级']] = None
    quality_score: Optional[str] = None
    cloud_revision: Optional[str] = None
    daily_rate: Optional[str] = None
    direction: Optional[str] = None
    default_priority: Optional[int] = None
    schedule_remarks: Optional[str] = None
    languages: Optional[str] = None
    gender: Optional[str] = None
    height: Optional[str] = None
    appearance: Optional[str] = None
    nationality: Optional[str] = None
    ethnicity: Optional[str] = None
    phone: Optional[str] = None
    phone2: Optional[str] = None
    email1: Optional[str] = None
    email2: Optional[str] = None
    resume_path: Optional[str] = None
    other_contact: Optional[str] = None
    overdue_count: Optional[int] = None
    overall_rating: Optional[str] = None
    first_contact_date: Optional[datetime] = None
    remarks: Optional[str] = None
    status: Optional[str] = None
    available_time_slot: Optional[str] = None
    daily_accept_count: Optional[int] = None
    hourly_speed: Optional[int] = None
    daily_word_capacity: Optional[int] = None
    can_cloud_edit: Optional[bool] = None
    can_revision: Optional[bool] = None
    domain_skills: Optional[list] = None
    availability_updated_at: Optional[datetime] = None

    @field_validator('first_contact_date', 'availability_updated_at', mode='before')
    @classmethod
    def normalize_optional_datetime(cls, value):
        """兼容旧客户端将空日期字段提交为空字符串的情况。"""
        if isinstance(value, str) and not value.strip():
            return None
        return value

class TranslatorResponse(TranslatorFieldsBase):
    id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    contact_restricted: bool = False

    model_config = ConfigDict(from_attributes=True)


class TranslatorScheduleBase(BaseModel):
    translator_id: UUID
    schedule_date: date
    availability_status: Literal['available', 'unavailable', 'cycle_blocked'] = 'available'
    available_time_slot: Optional[str] = None
    remaining_capacity: Optional[int] = None
    source_type: Optional[str] = "manual"
    source_ref: Optional[str] = None
    last_confirmed_at: Optional[datetime] = None
    remarks: Optional[str] = None


class TranslatorScheduleCreate(TranslatorScheduleBase):
    pass


class TranslatorScheduleUpdate(BaseModel):
    availability_status: Optional[Literal['available', 'unavailable', 'cycle_blocked']] = None
    available_time_slot: Optional[str] = None
    remaining_capacity: Optional[int] = None
    source_type: Optional[str] = None
    source_ref: Optional[str] = None
    last_confirmed_at: Optional[datetime] = None
    remarks: Optional[str] = None


class TranslatorScheduleResponse(TranslatorScheduleBase):
    id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


SHIFT_CODES = {
    'early_early', 'early', 'late', 'late_late',
    'weekend_duty', 'custom', 'off', 'unassigned',
}


class EmployeeShiftValue(BaseModel):
    shift_code: str
    start_time: Optional[time] = None
    end_time: Optional[time] = None

    @model_validator(mode='after')
    def validate_shift_value(self):
        if self.shift_code not in SHIFT_CODES:
            raise ValueError('不支持的班次编码')
        if self.shift_code == 'custom':
            if not self.start_time or not self.end_time:
                raise ValueError('自定义班次必须填写开始和结束时间')
            if self.end_time <= self.start_time:
                raise ValueError('结束时间必须晚于开始时间，暂不支持跨午夜班次')
        return self


class EmployeeShiftTemplateDay(EmployeeShiftValue):
    weekday: int = Field(ge=1, le=7)

    @model_validator(mode='after')
    def validate_weekend_duty(self):
        if self.shift_code == 'weekend_duty' and self.weekday not in (6, 7):
            raise ValueError('周末值班只能设置在周六或周日')
        return self


class EmployeeShiftTemplateUpdate(BaseModel):
    effective_from: date
    days: list[EmployeeShiftTemplateDay]

    @model_validator(mode='after')
    def validate_template(self):
        if self.effective_from.weekday() != 0:
            raise ValueError('周模板生效日期必须是周一')
        if sorted(day.weekday for day in self.days) != list(range(1, 8)):
            raise ValueError('周模板必须完整包含周一至周日且不能重复')
        return self


class EmployeeShiftOverrideItem(EmployeeShiftValue):
    user_id: UUID
    schedule_date: date
    action: Literal['set', 'clear'] = 'set'
    note: Optional[str] = None
    override_locked: bool = False

    @model_validator(mode='after')
    def validate_override(self):
        if self.action == 'set' and self.shift_code == 'weekend_duty' and self.schedule_date.weekday() < 5:
            raise ValueError('周末值班只能设置在周六或周日')
        return self


class EmployeeShiftOverrideBatchUpdate(BaseModel):
    items: list[EmployeeShiftOverrideItem]


class EmployeeShiftLockUpdate(BaseModel):
    effective_from: date
    is_locked: bool
    reason: str = Field(min_length=1, max_length=500)

    @field_validator('reason')
    @classmethod
    def validate_reason(cls, value: str):
        normalized = value.strip()
        if not normalized:
            raise ValueError('锁定或解锁原因不能为空')
        return normalized

    @model_validator(mode='after')
    def validate_effective_week(self):
        if self.effective_from.weekday() != 0:
            raise ValueError('锁定状态生效日期必须是周一')
        return self


# Translation Project Schemas
class ProjectRoleAssignmentInput(BaseModel):
    role_code: Literal[
        'project_manager',
        'project_specialist',
        'project_assistant',
        'layout_specialist',
    ]
    assignee_id: Optional[UUID] = None


class ProjectRoleAssignmentResponse(ProjectRoleAssignmentInput):
    role_name: str
    assignee_name: Optional[str] = None
    assignment_type: Literal['direct', 'role_pool']


class TranslationSubOrderChargeItemInput(BaseModel):
    """母/子订单共用的客户收费项；旧字段保留用于兼容既有调用方。"""

    project_subtype: Optional[str] = Field(default=None,max_length=100)
    id: Optional[UUID] = None
    language_pair: Optional[str] = Field(default=None, max_length=255)
    quantity_basis: Optional[str] = Field(default=None, max_length=40)
    sequence_no: int = Field(default=1, ge=1)
    item_name: str = Field(min_length=1, max_length=100)
    pricing_mode: Literal['metric', 'fixed'] = 'metric'
    metric_type: Optional[str] = None
    unit_size: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    billing_month: Optional[str] = Field(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$')
    unit_price_excl_tax: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    unit_price_incl_tax: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    total_excl_tax: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    total_incl_tax: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency: str = Field(default='CNY', min_length=3, max_length=3)
    remarks: Optional[str] = Field(default=None, max_length=5000)
    # 兼容旧版前端：分别映射为不含税单价和不含税总价。
    unit_price: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    amount_override: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)

    @field_validator('item_name', 'remarks', mode='before')
    @classmethod
    def normalize_charge_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator('billing_month', mode='before')
    @classmethod
    def normalize_billing_month(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator('currency', mode='before')
    @classmethod
    def normalize_charge_currency(cls, value):
        return str(value or 'CNY').strip().upper()

    @model_validator(mode='after')
    def validate_pricing_mode(self):
        if self.unit_price_excl_tax is None and self.unit_price_incl_tax is None:
            self.unit_price_excl_tax = self.unit_price
        if self.total_excl_tax is None:
            self.total_excl_tax = self.amount_override
        self.unit_price = self.unit_price_excl_tax
        self.amount_override = self.total_excl_tax
        if self.pricing_mode == 'metric':
            if self.metric_type not in WORD_COUNT_METRIC_TYPES:
                raise ValueError('计量计价必须选择有效的客户工作量口径')
            if self.unit_size is None:
                self.unit_size = Decimal('1') if self.metric_type in {'documents', 'pages'} else Decimal('1000')
        else:
            self.metric_type = None
            self.unit_size = None
            self.unit_price = None
            self.unit_price_excl_tax = None
            self.unit_price_incl_tax = None
        return self


class TranslationSubOrderChargeItemResponse(TranslationSubOrderChargeItemInput):
    id: UUID
    translation_project_id: Optional[UUID] = None
    sub_order_id: Optional[UUID] = None
    quantity: Optional[int] = None
    calculated_amount: Optional[Decimal] = None
    final_amount: Optional[Decimal] = None
    calculated_total_excl_tax: Optional[Decimal] = None
    calculated_total_incl_tax: Optional[Decimal] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TranslationProjectBase(BaseModel):
    second_sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    client_contact_method: Optional[str] = Field(default=None, max_length=5000)
    client_contact_description: Optional[str] = Field(default=None, max_length=5000)
    client_contact_job_title: Optional[str] = Field(default=None, max_length=100)
    client_contact_department: Optional[str] = Field(default=None, max_length=100)
    client_contact_company: Optional[str] = Field(default=None, max_length=200)
    client_contact_version: Optional[str] = Field(default=None, max_length=64)

    client_source: Optional[str] = Field(default=None, max_length=500)
    payment_confirmation: Optional[PaymentConfirmationWrite] = None
    statement_required: Optional[bool] = None
    quotation_draft: Optional[QuotationDraft] = None
    document_notes: Optional[DocumentNotes] = None
    customer_type: Optional[CustomerType] = None
    client_manager_id: Optional[UUID] = None
    client_manager_change_reason: Optional[str] = Field(default=None, max_length=500)
    project_name: str
    source_file_name: Optional[str] = Field(default=None, max_length=255)
    task_type: Optional[str] = None
    consultation_id: Optional[UUID] = None
    file_type_secondary: Optional[str] = None
    project_contract_type: Optional[str] = None
    project_contract_status: Optional[str] = None
    contract_path: Optional[str] = None
    contract_files: Optional[list[str]] = None
    quotation_required: bool = False
    quotation_status: Optional[str] = None
    quotation_path: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    remarks: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    contact_name: Optional[str] = Field(default=None, max_length=255)
    client_name: Optional[str] = Field(default=None, max_length=255)
    sub_client_name: Optional[str] = Field(default=None, max_length=255)
    sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    client_short_name: Optional[str] = None
    client_code: Optional[str] = None
    manager_contact: Optional[str] = Field(default=None, max_length=100)
    customer_order_no: Optional[str] = None
    email_subject_preview: Optional[str] = None
    service_content: Optional[str] = None
    customer_reception_time: Optional[datetime] = None
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: WordCountCreateMatrix = Field(default_factory=WordCountCreateMatrix)
    customer_charge_items: list[TranslationSubOrderChargeItemInput] = Field(default_factory=list)
    project_status: Optional[str] = None
    project_manager_id: Optional[UUID] = None
    pm_confirmed_by: Optional[UUID] = None
    major_project_manager_confirmation: Optional[str] = None
    translator_id: Optional[UUID] = None
    translator_assignment_time: Optional[datetime] = None
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    network_file_path: Optional[str] = None
    reference_file_path_one: Optional[str] = None

    @field_validator('language_pair')
    @classmethod
    def validate_language_pair(cls, value: Optional[str]) -> Optional[str]:
        return normalize_language_pairs(value)

    @field_validator(
        'translator_delivery_progress', 'pre_review_qc_progress', 'review1_progress',
        'review2_progress', 'post_review_qc_progress', 'layout_progress', 'consolidation_progress',
    )
    @classmethod
    def validate_progress(cls, value: Optional[str]) -> Optional[str]:
        return normalize_progress_percent(value)

class SelectedTranslationSourceFile(BaseModel):
    name: str
    path: str

    @field_validator('name')
    @classmethod
    def validate_name(cls, value):
        from translation_file_name_rules import normalize_single_file_name
        return normalize_single_file_name(value)

    @field_validator('path')
    @classmethod
    def validate_path(cls, value):
        from project_file_service import normalize_source_directory
        return normalize_source_directory(value)


from translation_folder_orders import FolderDraft
from translation_certificates import BankVariant, Certificate

class TranslationProjectCreate(TranslationProjectBase):
    identity_certificate: Optional[Certificate] = Field(default=None, exclude=True)
    selected_source_files: list[SelectedTranslationSourceFile] = Field(default_factory=list, max_length=100)
    initial_folder_import: Optional[FolderDraft] = None
    submission_mode: Optional[Literal['normal','normal_children','draft','emergency_notice']] = None
    sub_orders_reviewed: bool = False
    initial_sub_order_details: dict[str, dict] = Field(default_factory=dict)
    payment_draft: Optional[list[ProjectPayment]] = Field(default=None, max_length=100)
    payment_version: Optional[str] = None
    created_by: Optional[UUID] = None
    role_assignments: list[ProjectRoleAssignmentInput] = Field(default_factory=list)
    initial_sub_order_names: list[str] = Field(default_factory=list, max_length=500)

    @model_validator(mode='before')
    @classmethod
    def use_selected_folder_root(cls, values):
        if isinstance(values, dict):
            plan = values.get('initial_folder_import')
            root = plan.get('root_path') if isinstance(plan, dict) else getattr(plan, 'root_path', None)
            if root:
                # 校验当前选定的导入路径，避免旧表单隐藏字段残留上一次 UNC 路径。
                values = {**values, 'network_file_path': root}
        return values

    @field_validator('initial_sub_order_names')
    @classmethod
    def validate_initial_sub_order_names(cls, values):
        from translation_file_name_rules import normalize_single_file_name
        names = [normalize_single_file_name(value) for value in values]
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError('子订单文件名称不能重复')
        return names

    @field_validator('contract_path', 'quotation_path', 'network_file_path', 'reference_file_path_one')
    @classmethod
    def validate_network_paths(cls, value):
        return validate_managed_path(value)

class AssignedTranslatorCompletionUpdate(BaseModel):
    """笔译项目回写稿件安排中的单个译员交付及结算信息。"""

    arrangement_id: UUID
    translator_return_time: Optional[datetime] = None
    completion_remarks: Optional[str] = Field(default=None, max_length=255)
    translator_unit_price: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=4,
    )
    translator_total_price: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )


class TranslationProjectUpdate(BaseModel):
    identity_certificate: Optional[Certificate] = Field(default=None, exclude=True)
    second_sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    selected_source_files: list[SelectedTranslationSourceFile] = Field(default_factory=list, max_length=100)
    client_contact_method: Optional[str] = Field(default=None, max_length=5000)
    client_contact_description: Optional[str] = Field(default=None, max_length=5000)
    client_contact_job_title: Optional[str] = Field(default=None, max_length=100)
    client_contact_department: Optional[str] = Field(default=None, max_length=100)
    client_contact_company: Optional[str] = Field(default=None, max_length=200)
    client_contact_version: Optional[str] = Field(default=None, max_length=64)

    client_source: Optional[str] = Field(default=None, max_length=500)
    mother_split_reviewed: bool = False
    submission_mode: Optional[Literal['normal','normal_children','draft','emergency_notice']] = None
    sub_orders_reviewed: bool = False
    payment_draft: Optional[list[ProjectPayment]] = Field(default=None, max_length=100)
    payment_version: Optional[str] = None
    payment_confirmation: Optional[PaymentConfirmationWrite] = None
    statement_required: Optional[bool] = None
    quotation_draft: Optional[QuotationDraft] = None
    document_notes: Optional[DocumentNotes] = None
    customer_type: Optional[CustomerType] = None
    client_manager_id: Optional[UUID] = None
    client_manager_change_reason: Optional[str] = Field(default=None, max_length=500)
    project_name: Optional[str] = None
    source_file_name: Optional[str] = Field(default=None, max_length=255)
    task_type: Optional[str] = None
    consultation_id: Optional[UUID] = None
    file_type_secondary: Optional[str] = None
    project_contract_type: Optional[str] = None
    project_contract_status: Optional[str] = None
    contract_path: Optional[str] = None
    contract_files: Optional[list[str]] = None
    quotation_required: bool = False
    quotation_status: Optional[str] = None
    quotation_path: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    remarks: Optional[str] = None
    client_id: Optional[UUID] = None
    sub_client_id: Optional[UUID] = None
    contact_name: Optional[str] = Field(default=None, max_length=255)
    client_name: Optional[str] = Field(default=None, max_length=255)
    sub_client_name: Optional[str] = Field(default=None, max_length=255)
    sub_client_short_name: Optional[str] = Field(default=None, max_length=100)
    client_short_name: Optional[str] = None
    client_code: Optional[str] = None
    manager_contact: Optional[str] = Field(default=None, max_length=100)
    customer_order_no: Optional[str] = None
    email_subject_preview: Optional[str] = None
    service_content: Optional[str] = None
    customer_reception_time: Optional[datetime] = None
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: Optional[WordCountCreateMatrix] = None
    customer_charge_items: Optional[list[TranslationSubOrderChargeItemInput]] = None
    project_status: Optional[str] = None
    project_manager_id: Optional[UUID] = None
    pm_confirmed_by: Optional[UUID] = None
    major_project_manager_confirmation: Optional[str] = None
    translator_id: Optional[UUID] = None
    translator_assignment_time: Optional[datetime] = None
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    network_file_path: Optional[str] = None
    reference_file_path_one: Optional[str] = None
    role_assignments: Optional[list[ProjectRoleAssignmentInput]] = None
    assigned_translator_completions: Optional[list[AssignedTranslatorCompletionUpdate]] = None
    expected_updated_at: Optional[datetime] = None

    @field_validator('contract_path', 'quotation_path', 'network_file_path', 'reference_file_path_one')
    @classmethod
    def validate_network_paths(cls, value):
        return validate_managed_path(value)

    @field_validator('language_pair')
    @classmethod
    def validate_language_pair(cls, value: Optional[str]) -> Optional[str]:
        return normalize_language_pairs(value)

    @field_validator(
        'translator_delivery_progress', 'pre_review_qc_progress', 'review1_progress',
        'review2_progress', 'post_review_qc_progress', 'layout_progress', 'consolidation_progress',
    )
    @classmethod
    def validate_progress(cls, value: Optional[str]) -> Optional[str]:
        return normalize_progress_percent(value)

class ProjectAssignedTranslatorResponse(BaseModel):
    arrangement_id: UUID
    dispatch_id: Optional[UUID] = None
    dispatch_order_no: Optional[str] = None
    translator_id: UUID
    translator_name: str
    cooperation_type: Optional[str] = None
    status: Optional[str] = None
    planned: WordCountValues = Field(default_factory=WordCountValues)
    actual: WordCountValues = Field(default_factory=WordCountValues)
    translation_scope: Optional[str] = None
    # 与稿件安排的“译员交稿全稿预定时间”共用同一数据源。
    translator_return_time: Optional[datetime] = None
    # 译员回稿后的本次任务完成情况，由稿件安排模块维护。
    completion_remarks: Optional[str] = None
    # 与稿件安排中的译员结算价格共用同一数据源。
    translator_unit_price: Optional[Decimal] = None
    translator_total_price: Optional[Decimal] = None


# TranslationSubOrderResponse 鍓嶇疆澹版槑锛圱ranslationProjectResponse 渚濊禆瀹冿級


class TranslationSubOrderResponse(BaseModel):
    certificate: Optional[Certificate] = None
    page_split: Optional[dict] = None
    parent_split_notice: Optional[dict] = None
    mother_split_review: Optional[dict] = None
    original_project_information: Optional[dict] = None
    service_content: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    inherited_fields: list[str] = Field(default_factory=list)
    child_field_differences: dict = Field(default_factory=dict)
    folder_info: Optional[dict] = None
    auto_created_child_count: int = 0
    id: UUID
    parent_project_id: UUID
    sub_order_no: str
    sub_project_name: Optional[str] = None
    # 鏂囦欢/璇█/瀛楁暟
    file_type_secondary: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: WordCountCreateMatrix = Field(default_factory=WordCountCreateMatrix)
    word_count_matrix_source: Literal['suborder', 'suborder_aggregate'] = 'suborder'
    word_count_sub_order_count: int = 0
    word_count_by_direction: list[DirectionWordCount] = Field(default_factory=list)
    word_count_parent_order_no: Optional[str] = None
    word_count_matches_parent: bool = False
    customer_charge_items: list[TranslationSubOrderChargeItemResponse] = Field(default_factory=list)
    # 鏃堕棿鑺傜偣
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    # 璇戝憳
    translator_id: Optional[UUID] = None
    translator_name: Optional[str] = None
    translator_assignment_time: Optional[datetime] = None
    assigned_translators: list[ProjectAssignedTranslatorResponse] = Field(default_factory=list)
    # 杩涘害
    status: Optional[str] = None
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    # 鍏朵粬
    network_file_path: Optional[str] = None
    remarks: Optional[str] = None
    created_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectStatementStatus(BaseModel):
    client_id:UUID
    board_id:str
    board_name:str
    months:list[str]


class TranslationProjectResponse(TranslationProjectBase):
    page_split: Optional[dict] = None
    ai_sync: dict = Field(default_factory=lambda: {"synced": False, "ai_project_id": None, "ai_project_url": None, "sync_status": None, "last_synced_at": None})
    simple_requirement_word_count_matrix: dict = Field(default_factory=dict)
    mother_split_review: Optional[dict] = None
    child_field_differences: dict = Field(default_factory=dict)
    folder_root: bool = False
    auto_created_child_count: int = 0
    statement_required_explicit: bool = False
    statement_status:list[ProjectStatementStatus]=Field(default_factory=list)
    id: UUID
    order_no: str
    client_name: Optional[str] = None
    client_manager: Optional[str] = None
    manager_contact: Optional[str] = None
    sub_client_name: Optional[str] = None
    sub_client_short_name: Optional[str] = None
    sub_client_code: Optional[str] = None
    project_manager_name: Optional[str] = None
    role_assignments: list[ProjectRoleAssignmentResponse] = Field(default_factory=list)
    translator_name: Optional[str] = None
    created_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    sub_orders: list['TranslationSubOrderResponse'] = Field(default_factory=list)
    assigned_translators: list[ProjectAssignedTranslatorResponse] = Field(default_factory=list)
    customer_charge_items: list[TranslationSubOrderChargeItemResponse] = Field(default_factory=list)
    project_file_name: Optional[str] = None
    project_file_translation_domain_level1: Optional[str] = None
    project_file_translation_domain_level2: Optional[str] = None
    project_file_type_level1: Optional[str] = None
    project_file_type_level2: Optional[str] = None
    project_file_format: Optional[str] = None
    project_file_attribute_level1: Optional[str] = None
    project_file_attribute_level2: Optional[str] = None
    project_file_attribute_level3: Optional[str] = None
    project_file_difficulty: Optional[str] = None
    word_count_matrix_source: Literal['project', 'suborder_aggregate'] = 'project'
    word_count_sub_order_count: int = 0
    word_count_by_direction: list[DirectionWordCount] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# TranslationSubOrder Schemas
class TranslationSubOrderCreate(BaseModel):
    certificate: Optional[Certificate] = None
    preserve_original_file: bool = False
    service_content: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    parent_sub_order_id: Optional[UUID] = None
    folder_info: Optional[dict] = None
    parent_project_id: UUID
    sub_order_no: Optional[str] = None  # 若不传则由后端自动生成
    sub_project_name: Optional[str] = None
    # 鏂囦欢/璇█/瀛楁暟
    file_type_secondary: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: WordCountCreateMatrix = Field(default_factory=WordCountCreateMatrix)
    customer_charge_items: list[TranslationSubOrderChargeItemInput] = Field(default_factory=list)
    # 鏃堕棿鑺傜偣
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    # 璇戝憳
    translator_id: Optional[UUID] = None
    translator_assignment_time: Optional[datetime] = None
    # 杩涘害
    status: Optional[str] = 'pending'
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    # 鍏朵粬
    network_file_path: Optional[str] = None
    remarks: Optional[str] = None
    created_by: Optional[UUID] = None

    @field_validator('language_pair')
    @classmethod
    def validate_language_pair(cls, value: Optional[str]) -> Optional[str]:
        return normalize_language_pairs(value)

    @field_validator(
        'translator_delivery_progress', 'pre_review_qc_progress', 'review_progress', 'review1_progress',
        'review2_progress', 'post_review_qc_progress', 'layout_progress', 'consolidation_progress',
    )
    @classmethod
    def validate_progress(cls, value: Optional[str]) -> Optional[str]:
        return normalize_progress_percent(value)


class TranslationSubOrderUpdate(BaseModel):
    certificate: Optional[Certificate] = None
    service_content: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    inherit_fields: list[str] = Field(default_factory=list)
    sub_project_name: Optional[str] = None
    file_type_secondary: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: Optional[WordCountCreateMatrix] = None
    customer_charge_items: Optional[list[TranslationSubOrderChargeItemInput]] = None
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    translator_id: Optional[UUID] = None
    translator_assignment_time: Optional[datetime] = None
    status: Optional[str] = None
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    network_file_path: Optional[str] = None
    remarks: Optional[str] = None
    assigned_translator_completions: Optional[list[AssignedTranslatorCompletionUpdate]] = None

    @field_validator('language_pair')
    @classmethod
    def validate_language_pair(cls, value: Optional[str]) -> Optional[str]:
        return normalize_language_pairs(value)

    @field_validator(
        'translator_delivery_progress', 'pre_review_qc_progress', 'review_progress', 'review1_progress',
        'review2_progress', 'post_review_qc_progress', 'layout_progress', 'consolidation_progress',
    )
    @classmethod
    def validate_progress(cls, value: Optional[str]) -> Optional[str]:
        return normalize_progress_percent(value)


class TranslationSubOrderBulkDefaults(BaseModel):
    service_content: Optional[str] = None
    customer_requirement_professional: Optional[str] = None
    customer_requirement_special: Optional[str] = None
    file_type_secondary: Optional[str] = None
    language_pair: Optional[str] = None
    priority: Optional[str] = None
    word_count_matrix: WordCountCreateMatrix = Field(default_factory=WordCountCreateMatrix)
    customer_deadline_time: Optional[datetime] = None
    sent_to_client_time: Optional[datetime] = None
    client_feedback: Optional[str] = None
    translator_id: Optional[UUID] = None
    translator_assignment_time: Optional[datetime] = None
    status: Optional[str] = 'pending'
    translator_delivery_progress: Optional[str] = None
    pre_review_qc_progress: Optional[str] = None
    review_progress: Optional[str] = None
    review1_progress: Optional[str] = None
    review2_progress: Optional[str] = None
    post_review_qc_progress: Optional[str] = None
    layout_progress: Optional[str] = None
    consolidation_progress: Optional[str] = None
    network_file_path: Optional[str] = None
    remarks: Optional[str] = None

    @field_validator('language_pair')
    @classmethod
    def validate_language_pair(cls, value: Optional[str]) -> Optional[str]:
        return normalize_language_pairs(value)

    @field_validator(
        'translator_delivery_progress', 'pre_review_qc_progress', 'review_progress', 'review1_progress',
        'review2_progress', 'post_review_qc_progress', 'layout_progress', 'consolidation_progress',
    )
    @classmethod
    def validate_progress(cls, value: Optional[str]) -> Optional[str]:
        return normalize_progress_percent(value)


class TranslationSubOrderBulkCreate(BaseModel):
    preserve_original_file: bool = False
    source_folder_path: Optional[str] = Field(default=None, max_length=2000)
    parent_project_id: UUID
    sub_project_names: list[str] = Field(min_length=1, max_length=500)
    defaults: TranslationSubOrderBulkDefaults = Field(default_factory=TranslationSubOrderBulkDefaults)
    source_directory: Optional[str] = None

    @field_validator('source_directory')
    @classmethod
    def validate_source_directory(cls, value):
        if value is None:
            return None
        from project_file_service import normalize_source_directory
        return normalize_source_directory(value)

    @field_validator('sub_project_names')
    @classmethod
    def validate_sub_project_names(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for index, value in enumerate(values, start=1):
            name = str(value or '').lstrip('\ufeff').strip()
            if not name:
                raise ValueError(f'第 {index} 条文件名称不能为空')
            if len(name) > 255:
                raise ValueError(f'第 {index} 条文件名称不能超过 255 个字符')
            from translation_file_name_rules import normalize_single_file_name
            try:
                name = normalize_single_file_name(name)
            except ValueError as exc:
                raise ValueError(f'第 {index} 条：{exc}') from exc
            cleaned.append(name)
        return cleaned


class TranslationSubOrderBulkSkipped(BaseModel):
    name: str
    reason: str


class TranslationSubOrderBulkResponse(BaseModel):
    created_count: int
    skipped_count: int
    created: list[TranslationSubOrderResponse] = Field(default_factory=list)
    skipped: list[TranslationSubOrderBulkSkipped] = Field(default_factory=list)


class TranslationFolderImportResponse(TranslationSubOrderBulkResponse):
    project_name: Optional[str] = None
    network_file_path: Optional[str] = None
    project_id: UUID
    order_no: str
    created_root: bool = False


# UserRole Schemas
class UserRoleBase(BaseModel):
    user_id: UUID
    role_id: UUID


class UserRoleCreate(UserRoleBase):
    pass


class UserRoleResponse(UserRoleBase):
    id: UUID
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserRoleDetailResponse(UserRoleResponse):
    username: str
    user_full_name: Optional[str] = None
    role_name: str


# ProjectFile Schemas
class ProjectFileBase(BaseModel):
    bank_variant: Optional[BankVariant] = None
    translation_project_id: UUID
    file_name: str
    storage_path: str
    dispatch_path: Optional[str] = None
    translation_path: Optional[str] = None
    translator_return_path: Optional[str] = None
    client_delivery_path: Optional[str] = None
    project_feedback_path: Optional[str] = None
    feedback_delivery_path: Optional[str] = None
    translation_domain_level1: Optional[str] = None
    translation_domain_level2: Optional[str] = None
    file_type: Optional[str] = None
    file_type_secondary: Optional[str] = None
    file_format: Optional[str] = None
    file_attribute_level1: Optional[str] = None
    file_attribute_level2: Optional[str] = None
    file_attribute_level3: Optional[str] = None
    file_difficulty: Optional[str] = None
    file_ext: Optional[str] = None
    file_size: Optional[int] = None
    storage_type: Optional[str] = None


class ProjectFileCreate(ProjectFileBase):
    certificate: Optional[Certificate] = None
    uploaded_by: Optional[UUID] = None

    @field_validator(
        "storage_path", "dispatch_path", "translation_path", "translator_return_path",
        "client_delivery_path", "project_feedback_path", "feedback_delivery_path",
    )
    @classmethod
    def validate_network_paths(cls, value):
        return validate_managed_path(value)


class ProjectFileUpdate(BaseModel):
    certificate: Optional[Certificate] = None
    bank_variant: Optional[BankVariant] = None
    file_name: Optional[str] = None
    storage_path: Optional[str] = None
    dispatch_path: Optional[str] = None
    translation_path: Optional[str] = None
    translator_return_path: Optional[str] = None
    client_delivery_path: Optional[str] = None
    project_feedback_path: Optional[str] = None
    feedback_delivery_path: Optional[str] = None
    translation_domain_level1: Optional[str] = None
    translation_domain_level2: Optional[str] = None
    file_type: Optional[str] = None
    file_type_secondary: Optional[str] = None
    file_format: Optional[str] = None
    file_attribute_level1: Optional[str] = None
    file_attribute_level2: Optional[str] = None
    file_attribute_level3: Optional[str] = None
    file_difficulty: Optional[str] = None
    file_ext: Optional[str] = None
    file_size: Optional[int] = None
    storage_type: Optional[str] = None

    @field_validator(
        "storage_path", "dispatch_path", "translation_path", "translator_return_path",
        "client_delivery_path", "project_feedback_path", "feedback_delivery_path",
    )
    @classmethod
    def validate_network_paths(cls, value):
        return validate_managed_path(value)


class ProjectFileResponse(ProjectFileBase):
    certificate: Optional[Certificate] = None
    id: UUID
    uploaded_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    order_no: Optional[str] = None
    project_name: Optional[str] = None
    project_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectSourcePathInspectRequest(BaseModel):
    storage_path: str


class SubOrderSourceFile(BaseModel):
    name: str
    path: str
    selectable: bool
    reason: str = ''


class SubOrderSourceFilesResponse(BaseModel):
    storage_path: str
    files: list[SubOrderSourceFile]


class ProjectSourcePathInspectResponse(BaseModel):
    storage_path: str
    file_names: list[str]
    file_count: int
    source_file_name: str


# WorkSchedule Schemas
from datetime import date as date_type
from typing import Any

class WorkScheduleBase(BaseModel):
    schedule_date: date_type
    shift_table: Optional[Any] = None
    leave_notes: Optional[Any] = None
    urgent_table_zh_en: Optional[Any] = None
    urgent_table_en_zh: Optional[Any] = None
    dept_person_data: Optional[Any] = None
    not_scheduled_tasks: Optional[Any] = None
    pm_rotation_order: Optional[str] = None


class WorkScheduleCreate(WorkScheduleBase):
    updated_by: Optional[UUID] = None


class WorkScheduleUpdate(BaseModel):
    shift_table: Optional[Any] = None
    leave_notes: Optional[Any] = None
    urgent_table_zh_en: Optional[Any] = None
    urgent_table_en_zh: Optional[Any] = None
    dept_person_data: Optional[Any] = None
    not_scheduled_tasks: Optional[Any] = None
    pm_rotation_order: Optional[str] = None
    updated_by: Optional[UUID] = None


class WorkScheduleResponse(WorkScheduleBase):
    id: UUID
    updated_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ========== 璇峰亣 Schemas ==========

class EmployeeLeaveCreate(BaseModel):
    employee_id: UUID
    employee_name: Optional[str] = None
    start_date: datetime
    end_date: datetime
    leave_type: Optional[str] = None
    reason: Optional[str] = None


class EmployeeLeaveUpdate(BaseModel):
    employee_id: Optional[UUID] = None
    employee_name: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    leave_type: Optional[str] = None
    reason: Optional[str] = None


class EmployeeLeaveResponse(BaseModel):
    id: UUID
    employee_id: UUID
    employee_name: str
    department: Optional[str] = None
    start_date: datetime
    end_date: datetime
    leave_type: Optional[str] = None
    reason: Optional[str] = None
    status: Literal['active', 'upcoming', 'past'] = 'upcoming'
    is_current_user: bool = False
    created_by: Optional[UUID] = None
    updated_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ========== 璐㈠姟 Schemas ==========

class FinancePaymentBase(BaseModel):
    stage_type: str  # deposit, mid, final
    stage_no: int = 1
    planned_amount: Optional[float] = None
    actual_amount: Optional[float] = None
    payment_time: Optional[datetime] = None
    payment_method: Optional[str] = None


class FinancePaymentCreate(FinancePaymentBase):
    pass


class FinancePaymentUpdate(BaseModel):
    stage_type: Optional[str] = None
    stage_no: Optional[int] = None
    planned_amount: Optional[float] = None
    actual_amount: Optional[float] = None
    payment_time: Optional[datetime] = None
    payment_method: Optional[str] = None


class FinancePaymentResponse(FinancePaymentBase):
    id: UUID
    finance_id: UUID
    confirmed_by: Optional[UUID] = None
    confirmed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class FinanceRecordBase(BaseModel):
    project_id: UUID
    sales_person_id: Optional[UUID] = None
    follow_up_person_id: Optional[UUID] = None
    settlement_method: Optional[str] = None
    unit_price_excl_tax: Optional[float] = None
    unit_price_incl_tax: Optional[float] = None
    total_excl_tax: Optional[float] = None
    total_incl_tax: Optional[float] = None
    invoice_status: Optional[str] = 'unissued'
    remarks: Optional[str] = None
    edited_by: Optional[UUID] = None


class FinanceRecordCreate(FinanceRecordBase):
    payments: Optional[list[FinancePaymentCreate]] = []


class FinanceRecordUpdate(BaseModel):
    sales_person_id: Optional[UUID] = None
    follow_up_person_id: Optional[UUID] = None
    settlement_method: Optional[str] = None
    unit_price_excl_tax: Optional[float] = None
    unit_price_incl_tax: Optional[float] = None
    total_excl_tax: Optional[float] = None
    total_incl_tax: Optional[float] = None
    invoice_status: Optional[str] = None
    remarks: Optional[str] = None
    edited_by: Optional[UUID] = None
    payments: Optional[list[FinancePaymentCreate]] = None


class FinanceRecordResponse(FinanceRecordBase):
    id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    payments: list[FinancePaymentResponse] = []

    model_config = ConfigDict(from_attributes=True)


class FinanceEntryPayload(BaseModel):
    """4姝ョ患鍚堣〃鍗曚竴娆℃€ф彁浜ょ殑鑱斿悎 payload"""
    # 绗?姝ワ細鍜ㄨ鍩烘湰鎯呭喌锛堝彲閫夛紝鑻ュ凡鏈夊挩璇㈠垯浼?consultation_id锛?    consultation_id: Optional[UUID] = None
    consultation: Optional[ConsultationCreate] = None

    # 绗?姝ワ細椤圭洰璇︽儏锛堝彲閫夛紝鑻ュ凡鏈夐」鐩垯浼?project_id锛?    project_id: Optional[UUID] = None
    project: Optional[TranslationProjectCreate] = None

    # 绗?姝ワ細鍘熸枃璺緞锛堟枃鏈矾寰勶紝瀛樺叆椤圭洰澶囨敞鎴栧崟鐙瓧娈碉級
    source_file_path: Optional[str] = None

    # 绗?姝ワ細璐㈠姟淇℃伅
    finance: Optional[FinanceRecordCreate] = None


class FinanceEntryResponse(BaseModel):
    """Combined entry response."""
    consultation_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    finance_id: Optional[UUID] = None
    detail: str = "鎿嶄綔鎴愬姛"


class FinanceRecordDisplayResponse(BaseModel):
    """Response model for view v_finance_record_display."""
    finance_id: UUID
    project_id: UUID
    order_no: Optional[str] = None
    client_short_name: Optional[str] = None
    project_name: Optional[str] = None
    project_status: Optional[str] = None
    customer_reception_time: Optional[datetime] = None
    settlement_method: Optional[str] = None
    unit_price_excl_tax: Optional[float] = None
    unit_price_incl_tax: Optional[float] = None
    total_excl_tax: Optional[float] = None
    total_incl_tax: Optional[float] = None
    invoice_status: Optional[str] = None
    remarks: Optional[str] = None
    edited_by: Optional[UUID] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # 宓屽娆鹃」鏄庣粏
    payments: list[FinancePaymentResponse] = []
    # 浜哄憳 ID锛堢紪杈戝洖濉敤锛?    sales_person_id: Optional[UUID] = None
    follow_up_person_id: Optional[UUID] = None
    # 浜哄憳鍚嶇О锛堝墠绔睍绀虹敤锛?    sales_person_name: Optional[str] = None
    follow_up_person_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)




class NotificationResponse(BaseModel):
    id: UUID
    recipient_user_id: UUID
    title: str
    content: str
    notification_type: str
    is_read: bool
    read_at: Optional[datetime] = None
    related_project_id: Optional[UUID] = None
    related_project_type: Optional[str] = None
    related_entity_id: Optional[UUID] = None
    created_at: Optional[datetime] = None

    can_open_resource_request: bool = False

    model_config = ConfigDict(from_attributes=True)

    @field_serializer('read_at', when_used='json')
    def simple_requirement_read_time(self, value):
        if self.notification_type in ('incoming_thread','incoming_review','dispatch_paid','work_report_reminder','translation_simple_requirement','translation_simple_requirement_receipt','translation_simple_dispatch','translation_simple_dispatch_receipt') and value:
            from datetime import timezone
            from annotation_progress_time import business_datetime
            return business_datetime(value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).isoformat()
        return value

    @field_serializer('created_at',when_used='json')
    def summary_notification_time(self,value):
        if self.notification_type in ('incoming_thread','incoming_review','dispatch_paid','work_report_reminder','chat_summary','attendance_leave','attendance_delay_start','home_office_application','translation_simple_requirement','translation_simple_requirement_receipt','translation_simple_dispatch','translation_simple_dispatch_receipt') and value:
            from business_time import business_iso
            return business_iso(value)
        return value

class ProjectChatSettingsUpdateRequest(BaseModel):
    enabled: bool


class ProjectChatSettingsResponse(BaseModel):
    project_id: UUID
    enabled: bool
    enabled_by: Optional[UUID] = None
    enabled_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    can_manage: bool = False


class ProjectChatMessageCreate(BaseModel):
    topic_id: Optional[UUID] = None
    client_message_id: Optional[UUID] = None
    reply_to_message_id: Optional[UUID] = None
    content: str = Field(default='', max_length=10000)
    content_json: Optional[dict] = None
    mentioned_user_id: Optional[UUID] = None
    mentioned_user_ids: list[UUID] = Field(default_factory=list, max_length=20)
    mention_all: bool = False
    mention_managers: bool = False
    mention_departments: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(default_factory=list, max_length=100)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=9)


class AnnotationProjectChatMessageCreate(BaseModel):
    """标注沟通支持文字、白名单文字格式和图片附件。"""

    content: str = Field(default='', max_length=10000)
    content_json: Optional[dict] = None
    topic_id: Optional[UUID] = None
    client_message_id: Optional[UUID] = None
    reply_to_message_id: Optional[UUID] = None
    mentioned_user_id: Optional[UUID] = None
    mentioned_user_ids: list[UUID] = Field(default_factory=list, max_length=20)
    mention_all: bool = False
    mention_managers: bool = False
    mention_departments: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(default_factory=list, max_length=100)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=9)
    model_config = ConfigDict(extra='forbid')

    @model_validator(mode='after')
    def require_content_or_attachment(self):
        if not self.content.strip() and not self.attachment_ids:
            raise ValueError('消息内容和附件不能同时为空')
        return self


class ProjectChatMessageEditRequest(BaseModel):
    """编辑已发送的聊天消息正文；保留原引用、附件和提及关系。"""

    content: str = Field(default='', max_length=10000)
    content_json: Optional[dict] = None
    model_config = ConfigDict(extra='forbid')


class ProjectChatAttachmentResponse(BaseModel):
    id: UUID
    original_name: str
    content_type: str
    file_size: int
    created_at: Optional[datetime] = None


class ProjectChatMentionResponse(BaseModel):
    mentioned_user_id: UUID
    mentioned_user_name: str


class ProjectChatFavoriteResponse(BaseModel):
    message_id: UUID
    is_favorited: bool
    favorited_at: Optional[datetime] = None


class ProjectChatAcknowledgementItemResponse(BaseModel):
    user_id: UUID
    user_name: str
    acknowledged_at: Optional[datetime] = None


class ProjectChatAcknowledgementResponse(BaseModel):
    message_id: UUID
    is_acknowledged: bool
    acknowledgement_count: int = 0
    acknowledgements: list[ProjectChatAcknowledgementItemResponse] = Field(default_factory=list)


class ProjectChatMessageResponse(BaseModel):
    topic_id: Optional[UUID] = None
    topic_path: Optional[str] = None
    topic_revision: int = 0
    can_classify: bool = False
    sequence_no: Optional[int] = None
    client_message_id: Optional[UUID] = None
    recalled_at: Optional[datetime] = None
    recall_label: Optional[str] = None
    can_recall: bool = False
    edited_at: Optional[datetime] = None
    can_edit: bool = False
    reply: Optional[dict] = None
    id: UUID
    project_id: UUID
    project_type: str = 'translation'
    sender_user_id: Optional[UUID] = None
    sender_name: str
    content: str
    content_json: Optional[dict] = None
    message_type: str = 'user'
    metadata: dict = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    mentioned_user_id: Optional[UUID] = None
    mentioned_user_name: Optional[str] = None
    mentions: list[ProjectChatMentionResponse] = Field(default_factory=list)
    is_favorited: bool = False
    favorited_at: Optional[datetime] = None
    acknowledgements: list[ProjectChatAcknowledgementItemResponse] = Field(default_factory=list)
    acknowledgement_count: int = 0
    is_acknowledged: bool = False
    attachments: list[ProjectChatAttachmentResponse] = Field(default_factory=list)


class ProjectChatMessageQueryResponse(BaseModel):
    first_unread_id: UUID | None = None
    items: list[ProjectChatMessageResponse] = Field(default_factory=list)
    total: int = 0
    enabled: bool = False
    can_manage: bool = False
    anchored: bool = False
    has_older: bool = False
    has_newer: bool = False
