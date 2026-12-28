"""离职交接手续 Pydantic Schema 定义。"""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


InitiateSource = Literal['self_apply', 'hr_direct']
ResignationType = Literal['voluntary', 'involuntary', 'contract_end', 'probation_fail', 'retirement', 'other']
OffboardingStatus = Literal[
    'pending_manager',
    'pending_hr',
    'handover_in_progress',
    'deactivated',
    'completed',
    'rejected',
    'cancelled',
]
ChecklistCategory = Literal['admin_asset', 'it_account', 'business', 'finance', 'hr']
ChecklistItemStatus = Literal['pending', 'completed', 'not_applicable']
DefaultAssigneeType = Literal['hr_owner', 'manager', 'specific_user']
AttachmentType = Literal['resignation_letter', 'handover_form', 'asset_return', 'certificate', 'other']


class OffboardingCaseCreate(BaseModel):
    initiate_source: InitiateSource = 'hr_direct'
    employee_id: Optional[UUID] = None
    manager_approver_id: Optional[UUID] = None
    hr_owner_id: Optional[UUID] = None
    resignation_type: ResignationType = 'voluntary'
    resignation_reason: Optional[str] = Field(default=None, max_length=2000)
    apply_date: Optional[date] = None
    last_working_date: date
    scheduled_deactivate_at: Optional[datetime] = None
    auto_deactivate_enabled: bool = True
    deactivate_immediately: bool = False
    release_email_on_deactivate: bool = True
    clean_future_shifts_on_deactivate: bool = True
    remarks: Optional[str] = Field(default=None, max_length=2000)


class OffboardingCaseUpdate(BaseModel):
    manager_approver_id: Optional[UUID] = None
    hr_owner_id: Optional[UUID] = None
    resignation_type: Optional[ResignationType] = None
    resignation_reason: Optional[str] = Field(default=None, max_length=2000)
    last_working_date: Optional[date] = None
    scheduled_deactivate_at: Optional[datetime] = None
    auto_deactivate_enabled: Optional[bool] = None
    release_email_on_deactivate: Optional[bool] = None
    clean_future_shifts_on_deactivate: Optional[bool] = None
    remarks: Optional[str] = Field(default=None, max_length=2000)


class OffboardingDecisionPayload(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)
    last_working_date: Optional[date] = None
    scheduled_deactivate_at: Optional[datetime] = None
    hr_owner_id: Optional[UUID] = None


class OffboardingCancelPayload(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class OffboardingDeactivatePayload(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)
    force_ignore_blockers: bool = False
    complete_immediately: bool = False
    release_email: Optional[bool] = None
    clean_future_shifts: Optional[bool] = None


class OffboardingReleaseEmailPayload(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


class OffboardingCompletePayload(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)
    force_ignore_optional: bool = False


class ChecklistTemplateCreate(BaseModel):
    category: ChecklistCategory
    title: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    default_assignee_type: DefaultAssigneeType = 'hr_owner'
    default_assignee_user_id: Optional[UUID] = None
    is_required_before_complete: bool = True
    is_required_before_deactivate: bool = False
    sort_order: int = 0
    is_active: bool = True


class ChecklistTemplateUpdate(BaseModel):
    category: Optional[ChecklistCategory] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    default_assignee_type: Optional[DefaultAssigneeType] = None
    default_assignee_user_id: Optional[UUID] = None
    is_required_before_complete: Optional[bool] = None
    is_required_before_deactivate: Optional[bool] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class ChecklistItemCreate(BaseModel):
    category: ChecklistCategory
    title: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    assignee_user_id: Optional[UUID] = None
    is_required_before_complete: bool = True
    is_required_before_deactivate: bool = False
    sort_order: int = 100


class ChecklistItemUpdate(BaseModel):
    status: Optional[ChecklistItemStatus] = None
    note: Optional[str] = Field(default=None, max_length=1000)
    assignee_user_id: Optional[UUID] = None
    is_required_before_complete: Optional[bool] = None
    is_required_before_deactivate: Optional[bool] = None


class ChecklistItemsBatchCompletePayload(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


class TransferWorkflowTasksPayload(BaseModel):
    target_user_id: UUID
    workflow_instance_ids: list[UUID] = Field(default_factory=list)
    responsibility_ids: list[UUID] = Field(default_factory=list)
    non_project_task_ids: list[UUID] = Field(default_factory=list)
    disable_recurrence_ids: list[UUID] = Field(default_factory=list)
    transfer_all: bool = False
    note: Optional[str] = Field(default=None, max_length=500)


class ManagerTransferTarget(BaseModel):
    module: Literal['translation', 'annotation', 'interpretation', 'recruitment']
    role: Literal['project_manager', 'client_manager']
    project_id: UUID


class TransferManagersPayload(BaseModel):
    target_user_id: UUID
    translation_project_ids: list[UUID] = Field(default_factory=list)
    annotation_project_ids: list[UUID] = Field(default_factory=list)
    interpretation_project_ids: list[UUID] = Field(default_factory=list)
    recruitment_project_ids: list[UUID] = Field(default_factory=list)
    items: list[ManagerTransferTarget] = Field(default_factory=list)
    transfer_all: bool = False
    include_terminal: bool = False
    note: Optional[str] = Field(default=None, max_length=500)


class CleanFutureShiftsPayload(BaseModel):
    after_date: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=500)
