"""离职交接手续与账号自动停用数据库模型。

所有业务时间字段统一按 UTC+8（香港时间）生成与存储。
"""
from __future__ import annotations

import datetime
import uuid
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from chat_time import now as hk_now
from models import AppUser, Base


OFFBOARDING_STATUSES = (
    'pending_manager',
    'pending_hr',
    'handover_in_progress',
    'deactivated',
    'completed',
    'rejected',
    'cancelled',
)

ACTIVE_OFFBOARDING_STATUSES = (
    'pending_manager',
    'pending_hr',
    'handover_in_progress',
    'deactivated',
)

RESIGNATION_TYPES = (
    'voluntary',
    'involuntary',
    'contract_end',
    'probation_fail',
    'retirement',
    'other',
)

CHECKLIST_CATEGORIES = (
    'admin_asset',
    'it_account',
    'business',
    'finance',
    'hr',
)

CHECKLIST_ITEM_STATUSES = (
    'pending',
    'completed',
    'not_applicable',
)

ATTACHMENT_TYPES = (
    'resignation_letter',
    'handover_form',
    'asset_return',
    'certificate',
    'other',
)

DEFAULT_CHECKLIST_TEMPLATES = [
    # 行政与办公资产
    {
        'category': 'admin_asset',
        'title': '工牌与门禁卡回收',
        'description': '确认收回员工工牌、门禁卡及办公区通行凭证。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 10,
    },
    {
        'category': 'admin_asset',
        'title': '办公电脑及外设归还',
        'description': '核对并收回公司配发的电脑、显示器、键鼠、耳机、办公钥匙等资产。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': True,
        'sort_order': 20,
    },
    {
        'category': 'admin_asset',
        'title': '工作手机及工作号码归还',
        'description': '核对并收回公司配发的工作手机、工作SIM卡及配件，确认工作微信与客户联系资料已移交（未配发可标记为不涉及）。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 25,
    },
    # IT 与外部账号
    {
        'category': 'it_account',
        'title': '企业邮箱密码重置与数据备份',
        'description': '备份重要历史往来邮件、重置企业邮箱密码，确保释放后可供新员工复用。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': True,
        'sort_order': 30,
    },
    {
        'category': 'it_account',
        'title': '企业微信/钉钉/第三方平台账号回收',
        'description': '移出公司通讯录、业务微信群及外部翻译/标注/客户平台权限。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 40,
    },
    # 业务与文档交接
    {
        'category': 'business',
        'title': '在途项目与客户资源移交确认',
        'description': '确认系统内在途项目任务、项目主责、客户负责人及非项目任务已全部转交。',
        'default_assignee_type': 'manager',
        'is_required_before_complete': True,
        'is_required_before_deactivate': True,
        'sort_order': 50,
    },
    {
        'category': 'business',
        'title': '工作文档与共享目录资料归档',
        'description': '确认本地及共享目录中的业务文件、客户资料、交接说明已归档签收。',
        'default_assignee_type': 'manager',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 60,
    },
    # 财务与薪资
    {
        'category': 'finance',
        'title': '备用金、报销与费用核销',
        'description': '核对是否存在未冲销借款、待审批报销或未结业务款项。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 70,
    },
    {
        'category': 'finance',
        'title': '考勤核对与最后薪资结算确认',
        'description': '核对最后工作日考勤、请假及年假余额，确认离职薪资结算口径。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 80,
    },
    # 人事手续
    {
        'category': 'hr',
        'title': '离职交接单签字与离职证明开具',
        'description': '归档签字版离职交接单并开具离职证明。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': True,
        'is_required_before_deactivate': False,
        'sort_order': 90,
    },
    {
        'category': 'hr',
        'title': '社保与公积金减员办理',
        'description': '按离职生效月份办理社保、公积金减员停缴手续。',
        'default_assignee_type': 'hr_owner',
        'is_required_before_complete': False,
        'is_required_before_deactivate': False,
        'sort_order': 100,
    },
]


class OffboardingCase(Base):
    """离职办理主表。"""

    __tablename__ = 'offboarding_case'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='offboarding_case_pkey'),
        UniqueConstraint('case_no', name='uq_offboarding_case_no'),
        ForeignKeyConstraint(['employee_id'], ['app_user.id'], ondelete='RESTRICT', name='fk_offboarding_employee'),
        ForeignKeyConstraint(['initiator_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_initiator'),
        ForeignKeyConstraint(['manager_approver_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_manager'),
        ForeignKeyConstraint(['hr_owner_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_hr_owner'),
        ForeignKeyConstraint(['hr_approved_by'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_hr_approver'),
        ForeignKeyConstraint(['account_deactivated_by'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_deactivator'),
        ForeignKeyConstraint(['email_released_by'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_email_releaser'),
        CheckConstraint(
            "initiate_source IN ('self_apply', 'hr_direct')",
            name='ck_offboarding_initiate_source',
        ),
        CheckConstraint(
            "status IN ('pending_manager', 'pending_hr', 'handover_in_progress', 'deactivated', 'completed', 'rejected', 'cancelled')",
            name='ck_offboarding_status',
        ),
        CheckConstraint(
            "resignation_type IN ('voluntary', 'involuntary', 'contract_end', 'probation_fail', 'retirement', 'other')",
            name='ck_offboarding_resignation_type',
        ),
        Index('ix_offboarding_case_status_schedule', 'status', 'scheduled_deactivate_at'),
        Index('ix_offboarding_case_employee', 'employee_id'),
        Index(
            'uq_offboarding_active_employee',
            'employee_id',
            unique=True,
            postgresql_where=text("status IN ('pending_manager', 'pending_hr', 'handover_in_progress', 'deactivated')"),
            sqlite_where=text("status IN ('pending_manager', 'pending_hr', 'handover_in_progress', 'deactivated')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_no: Mapped[str] = mapped_column(String(40), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    employee_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    username_snapshot: Mapped[str] = mapped_column(String(100), nullable=False, default='')
    department_snapshot: Mapped[Optional[str]] = mapped_column(String(100))
    position_snapshot: Mapped[Optional[str]] = mapped_column(String(100))
    hire_date_snapshot: Mapped[Optional[datetime.date]] = mapped_column(Date)

    initiate_source: Mapped[str] = mapped_column(String(20), nullable=False, default='hr_direct')
    initiator_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    manager_approver_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    hr_owner_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    resignation_type: Mapped[str] = mapped_column(String(30), nullable=False, default='voluntary')
    resignation_reason: Mapped[Optional[str]] = mapped_column(Text)
    apply_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    last_working_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    scheduled_deactivate_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    auto_deactivate_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    release_email_on_deactivate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    clean_future_shifts_on_deactivate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))

    status: Mapped[str] = mapped_column(String(30), nullable=False, default='handover_in_progress')

    manager_approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    manager_decision_note: Mapped[Optional[str]] = mapped_column(String(500))
    hr_approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    hr_approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    hr_decision_note: Mapped[Optional[str]] = mapped_column(String(500))

    account_deactivated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    account_deactivated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    deactivation_mode: Mapped[Optional[str]] = mapped_column(String(20))

    released_email: Mapped[Optional[str]] = mapped_column(String(255))
    email_released_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    email_released_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    future_shifts_cleaned_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    business_scan_snapshot: Mapped[Optional[dict]] = mapped_column(JSON)
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))

    employee = relationship(AppUser, foreign_keys=[employee_id])
    initiator = relationship(AppUser, foreign_keys=[initiator_id])
    manager_approver = relationship(AppUser, foreign_keys=[manager_approver_id])
    hr_owner = relationship(AppUser, foreign_keys=[hr_owner_id])
    hr_approver = relationship(AppUser, foreign_keys=[hr_approved_by])
    account_deactivator = relationship(AppUser, foreign_keys=[account_deactivated_by])
    email_releaser = relationship(AppUser, foreign_keys=[email_released_by])

    checklist_items: Mapped[list['OffboardingChecklistItem']] = relationship(
        'OffboardingChecklistItem',
        back_populates='case',
        cascade='all, delete-orphan',
        order_by='OffboardingChecklistItem.sort_order, OffboardingChecklistItem.created_at',
    )
    attachments: Mapped[list['OffboardingAttachment']] = relationship(
        'OffboardingAttachment',
        back_populates='case',
        cascade='all, delete-orphan',
        order_by='OffboardingAttachment.uploaded_at.desc()',
    )
    action_logs: Mapped[list['OffboardingActionLog']] = relationship(
        'OffboardingActionLog',
        back_populates='case',
        cascade='all, delete-orphan',
        order_by='OffboardingActionLog.created_at.desc()',
    )


class OffboardingChecklistTemplate(Base):
    """可配置的离职交接清单模板。"""

    __tablename__ = 'offboarding_checklist_template'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='offboarding_checklist_template_pkey'),
        ForeignKeyConstraint(['default_assignee_user_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_tpl_assignee'),
        CheckConstraint(
            "category IN ('admin_asset', 'it_account', 'business', 'finance', 'hr')",
            name='ck_offboarding_tpl_category',
        ),
        CheckConstraint(
            "default_assignee_type IN ('hr_owner', 'manager', 'specific_user')",
            name='ck_offboarding_tpl_assignee_type',
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    default_assignee_type: Mapped[str] = mapped_column(String(30), nullable=False, default='hr_owner')
    default_assignee_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    is_required_before_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    is_required_before_deactivate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text('false'))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)

    default_assignee = relationship(AppUser, foreign_keys=[default_assignee_user_id])


class OffboardingChecklistItem(Base):
    """离职单交接核销项。"""

    __tablename__ = 'offboarding_checklist_item'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='offboarding_checklist_item_pkey'),
        ForeignKeyConstraint(['case_id'], ['offboarding_case.id'], ondelete='CASCADE', name='fk_offboarding_item_case'),
        ForeignKeyConstraint(['template_id'], ['offboarding_checklist_template.id'], ondelete='SET NULL', name='fk_offboarding_item_tpl'),
        ForeignKeyConstraint(['assignee_user_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_item_assignee'),
        ForeignKeyConstraint(['completed_by'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_item_completer'),
        CheckConstraint(
            "category IN ('admin_asset', 'it_account', 'business', 'finance', 'hr')",
            name='ck_offboarding_item_category',
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'not_applicable')",
            name='ck_offboarding_item_status',
        ),
        Index('ix_offboarding_item_case', 'case_id'),
        Index('ix_offboarding_item_assignee_status', 'assignee_user_id', 'status'),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    template_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    assignee_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    is_required_before_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    is_required_before_deactivate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text('false'))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='pending')
    completed_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(timezone=True))
    note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)

    case: Mapped['OffboardingCase'] = relationship('OffboardingCase', back_populates='checklist_items')
    assignee = relationship(AppUser, foreign_keys=[assignee_user_id])
    completer = relationship(AppUser, foreign_keys=[completed_by])


class OffboardingAttachment(Base):
    """离职凭证附件（离职申请书、交接确认单、设备归还单、离职证明等）。"""

    __tablename__ = 'offboarding_attachment'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='offboarding_attachment_pkey'),
        UniqueConstraint('storage_name', name='uq_offboarding_attachment_storage'),
        ForeignKeyConstraint(['case_id'], ['offboarding_case.id'], ondelete='CASCADE', name='fk_offboarding_att_case'),
        ForeignKeyConstraint(['checklist_item_id'], ['offboarding_checklist_item.id'], ondelete='SET NULL', name='fk_offboarding_att_item'),
        ForeignKeyConstraint(['uploaded_by'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_att_uploader'),
        CheckConstraint(
            "attachment_type IN ('resignation_letter', 'handover_form', 'asset_return', 'certificate', 'other')",
            name='ck_offboarding_att_type',
        ),
        Index('ix_offboarding_att_case', 'case_id'),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    checklist_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    attachment_type: Mapped[str] = mapped_column(String(30), nullable=False, default='other')
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False, default='application/octet-stream')
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    uploaded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)

    case: Mapped['OffboardingCase'] = relationship('OffboardingCase', back_populates='attachments')
    uploader = relationship(AppUser, foreign_keys=[uploaded_by])


class OffboardingActionLog(Base):
    """离职流程操作与审计时间轴日志。"""

    __tablename__ = 'offboarding_action_log'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='offboarding_action_log_pkey'),
        ForeignKeyConstraint(['case_id'], ['offboarding_case.id'], ondelete='CASCADE', name='fk_offboarding_log_case'),
        ForeignKeyConstraint(['actor_id'], ['app_user.id'], ondelete='SET NULL', name='fk_offboarding_log_actor'),
        Index('ix_offboarding_log_case_time', 'case_id', 'created_at'),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    actor_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default='')
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=hk_now)

    case: Mapped['OffboardingCase'] = relationship('OffboardingCase', back_populates='action_logs')
    actor = relationship(AppUser, foreign_keys=[actor_id])
