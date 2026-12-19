"""标注项目数据库模型。"""

from __future__ import annotations
from tax_prices import TaxPriceMixin, TaxFieldsMixin

import datetime
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from interpretation_models import InterpretationLanguage
from models import AppUser, Base, Client, Consultation, SubClient, TranslationProject
from resource_models import ResourcePerson


class AnnotationProject(Base):
    __tablename__ = "annotation_project"

    from project_customer_sources import customer_source_property as _source_property
    client_source = _source_property('annotation')
    from customer_contracts import contract_property as _contract_property
    contract_files = _contract_property('annotation', 'files')

    __table_args__ = (
        PrimaryKeyConstraint("id", name="annotation_project_pkey"),
        UniqueConstraint("order_no", name="uq_annotation_project_order_no"),
        UniqueConstraint("parent_project_id", "child_sequence_no", name="uq_annotation_project_child_sequence"),
        ForeignKeyConstraint(["parent_project_id"], ["annotation_project.id"], ondelete="RESTRICT", name="fk_annotation_project_parent"),
        ForeignKeyConstraint(["area_id"], ["annotation_area.id"], ondelete="RESTRICT", name="fk_annotation_project_area"),
        Index("ix_annotation_project_area", "area_id"),
        CheckConstraint("(parent_project_id IS NULL AND child_sequence_no IS NULL) OR (parent_project_id IS NOT NULL AND child_sequence_no IS NOT NULL AND child_sequence_no > 0)", name="ck_annotation_project_child_sequence"),
        CheckConstraint("parent_project_id IS NULL OR parent_project_id <> id", name="ck_annotation_project_not_self"),
        Index("ix_annotation_project_parent", "parent_project_id"),
        UniqueConstraint("consultation_id", name="uq_annotation_project_consultation"),
        UniqueConstraint("idempotency_key", name="uq_annotation_project_idempotency_key"),
        UniqueConstraint(
            "legacy_translation_project_id",
            name="uq_annotation_project_legacy_translation",
        ),
        ForeignKeyConstraint(
            ["consultation_id"], ["consultation.id"], ondelete="SET NULL",
            name="fk_annotation_project_consultation",
        ),
        ForeignKeyConstraint(
            ["client_id"], ["client.id"], ondelete="RESTRICT",
            name="fk_annotation_project_client",
        ),
        ForeignKeyConstraint(
            ["sub_client_id"], ["sub_client.id"], ondelete="SET NULL",
            name="fk_annotation_project_sub_client",
        ),
        ForeignKeyConstraint(
            ["client_manager_id"], ["app_user.id"], ondelete="SET NULL",
            name="fk_annotation_project_client_manager",
        ),
        ForeignKeyConstraint(
            ["created_by"], ["app_user.id"], ondelete="SET NULL",
            name="fk_annotation_project_creator",
        ),
        ForeignKeyConstraint(
            ["legacy_translation_project_id"], ["translation_project.id"],
            ondelete="SET NULL", name="fk_annotation_project_legacy_translation",
        ),
        CheckConstraint(
            "task_submitted_at IS NULL OR task_dispatched_at IS NULL "
            "OR task_submitted_at >= task_dispatched_at",
            name="ck_annotation_project_task_times",
        ),
        CheckConstraint(
            "project_status IN ('assessment_preparation','assessment_in_progress','assessment_completed','initial_consultation','consultation_no_result',"
            "'resource_sourcing','resource_sourcing_cancelled','trial_preparation',"
            "'trial_in_progress','trial_submitted','trial_passed','trial_failed','trial_partially_passed',"
            "'project_in_progress','sent_to_client','client_feedback','cancelled',"
            "'partially_cancelled','paused','actively_abandoned','ended')",
            name="ck_annotation_project_status",
        ),
        CheckConstraint(
            "priority IN ('low','medium','high')",
            name="ck_annotation_project_priority",
        ),
        Index("ix_annotation_project_status", "project_status"),
        Index("ix_annotation_project_client", "client_id"),
        Index("ix_annotation_project_client_manager", "client_manager_id"),
        Index("ix_annotation_project_created_at", "created_at"),
    )

    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128))
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    order_no: Mapped[str] = mapped_column(String(50), nullable=False)
    parent_project_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    area_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, nullable=True)
    inheritance_overrides: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    child_sequence_no: Mapped[Optional[int]] = mapped_column(Integer)
    parent_project: Mapped[Optional["AnnotationProject"]] = relationship(
        "AnnotationProject", remote_side="AnnotationProject.id", foreign_keys=[parent_project_id],
    )

    @property
    def parent_order_no(self):
        return self.parent_project.order_no if self.parent_project else None

    @property
    def parent_project_name(self):
        return self.parent_project.project_name if self.parent_project else None

    @property
    def order_level(self):
        if not self.parent_project_id:
            return 0
        return 2 if self.parent_project and self.parent_project.parent_project_id else 1

    project_name: Mapped[Optional[str]] = mapped_column(String(500))
    project_types: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    task_description: Mapped[Optional[str]] = mapped_column(Text)
    task_image_upload_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"), deferred=True)
    consultation_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    client_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    sub_client_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    customer_order_no: Mapped[Optional[str]] = mapped_column(String(150))
    email_subject_preview: Mapped[Optional[str]] = mapped_column(String(1000))
    project_status: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'initial_consultation'")
    )
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'medium'")
    )
    language_region: Mapped[Optional[str]] = mapped_column(String(255))
    status_effective_on: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    custom_values: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    potential_demand: Mapped[Optional[str]] = mapped_column(Text)
    project_path: Mapped[Optional[str]] = mapped_column(Text)
    quotation_path: Mapped[Optional[str]] = mapped_column(Text)
    contract_path: Mapped[Optional[str]] = mapped_column(Text)
    task_dispatched_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    task_submitted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    client_manager_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    customer_consultation_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    customer_confirmation_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    legacy_translation_project_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    legacy_order_no: Mapped[Optional[str]] = mapped_column(String(50))
    legacy_status: Mapped[Optional[str]] = mapped_column(String(50))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    consultation: Mapped[Optional[Consultation]] = relationship(Consultation)
    client: Mapped[Optional[Client]] = relationship(Client)
    sub_client: Mapped[Optional[SubClient]] = relationship(SubClient)
    client_manager: Mapped[Optional[AppUser]] = relationship(
        AppUser, foreign_keys=[client_manager_id]
    )
    creator: Mapped[Optional[AppUser]] = relationship(
        AppUser, foreign_keys=[created_by]
    )
    legacy_translation_project: Mapped[Optional[TranslationProject]] = relationship(
        TranslationProject, foreign_keys=[legacy_translation_project_id]
    )
    language_items: Mapped[list["AnnotationProjectLanguageItem"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        order_by="AnnotationProjectLanguageItem.sequence_no",
    )
    price_items: Mapped[list["AnnotationProjectPriceItem"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        order_by="AnnotationProjectPriceItem.sequence_no",
    )
    assignees: Mapped[list["AnnotationProjectAssignee"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        order_by="AnnotationProjectAssignee.sequence_no",
    )
    workbench_responsibilities = relationship(
        "ProjectWorkbenchResponsibility",
        back_populates="annotation_project",
        cascade="all, delete-orphan",
    )
    arrangement_scope = relationship(
        "AnnotationProjectArrangementScope",
        back_populates="project",
        uselist=False,
        cascade="all, delete-orphan",
    )
    chat_messages = relationship(
        "ChatProjectMessage",
        back_populates="annotation_project",
        cascade="all, delete-orphan",
    )

    @property
    def arrangement_included(self) -> bool:
        return bool(self.arrangement_scope and self.arrangement_scope.is_active)

    @property
    def arrangement_membership_updated_at(self):
        return self.arrangement_scope.updated_at if self.arrangement_scope else None

    @property
    def arrangement_membership_note(self):
        return self.arrangement_scope.membership_note if self.arrangement_scope else None

    @property
    def role_assignments(self) -> list[dict]:
        from project_roles import PROJECT_ROLE_DEFINITIONS, effective_role_assignees
        by_role: dict[str, list] = {}
        for item in self.workbench_responsibilities or []:
            by_role.setdefault(item.role_code, []).append(item)
        result = []
        for definition in PROJECT_ROLE_DEFINITIONS:
            if definition["role_code"] not in {"project_manager", "project_specialist", "project_assistant"}:
                continue
            rows = effective_role_assignees(by_role.get(definition["role_code"], [])) or [None]
            for row in rows:
                result.append({
                "role_code": definition["role_code"],
                "role_name": definition["role_name"],
                "assignee_id": row.assignee_id if row else None,
                "assignee_name": (
                    (row.assignee.full_name or row.assignee.username)
                    if row and row.assignee else None
                ),
                "assignment_type": "direct" if row and row.assignee_id else "role_pool",
                })
        return result

    @property
    def selected_client(self):
        return self.sub_client or self.client

    @property
    def parent_client_short_name(self) -> Optional[str]:
        return (self.client.client_short_name or self.client.client_name) if self.client else None

    @property
    def sub_client_short_name(self):
        return self.sub_client.client_short_name if self.sub_client else None

    @property
    def sub_client_name(self) -> Optional[str]:
        return (self.sub_client.client_name or self.sub_client.client_short_name) if self.sub_client else None

    @property
    def client_short_name(self) -> Optional[str]:
        return self.selected_client.client_short_name if self.selected_client else None

    @property
    def client_code(self) -> Optional[str]:
        if self.sub_client:
            return self.sub_client.sub_client_code
        return self.client.client_code if self.client else None

    @property
    def client_full_name(self) -> Optional[str]:
        return self.selected_client.client_name if self.selected_client else None

    @property
    def client_manager_name(self) -> Optional[str]:
        if not self.client_manager:
            return None
        return self.client_manager.full_name or self.client_manager.username

    @property
    def created_by_name(self) -> Optional[str]:
        if not self.creator:
            return None
        return self.creator.full_name or self.creator.username

    @property
    def consultation_code(self) -> Optional[str]:
        return self.consultation.consultation_code if self.consultation else None

    @property
    def sub_client_contact(self) -> Optional[str]:
        values = []
        if self.sub_client:
            values.append(self.sub_client.client_short_name)
        if self.contact_name:
            values.append(self.contact_name)
        return " / ".join(values) or None

    @property
    def language_items_display(self) -> Optional[str]:
        values = [item.display for item in self.language_items]
        return "；".join(value for value in values if value) or None

    @property
    def customer_price_summary(self) -> Optional[str]:
        values = [item.amount_display for item in self.price_items]
        return "；".join(value for value in values if value) or None

    @property
    def assignee_summary(self) -> Optional[str]:
        status_labels = {
            "assigned": "已安排",
            "in_progress": "进行中",
            "completed": "已完成",
            "cancelled": "已取消",
        }
        values = [
            f"{item.person_name}（{status_labels.get(item.assignment_status, item.assignment_status)}）"
            for item in self.assignees
        ]
        return "；".join(values) or None


class AnnotationProjectAssignee(Base):
    __tablename__ = "annotation_project_assignee"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="annotation_project_assignee_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["annotation_project.id"], ondelete="CASCADE",
            name="fk_annotation_assignee_project",
        ),
        ForeignKeyConstraint(
            ["person_id"], ["resource_person.id"], ondelete="RESTRICT",
            name="fk_annotation_assignee_person",
        ),
        ForeignKeyConstraint(
            ["language_item_id"], ["annotation_project_language_item.id"], ondelete="RESTRICT",
            name="fk_annotation_assignee_language_item",
        ),
        UniqueConstraint("project_id", "sequence_no", name="uq_annotation_assignee_sequence"),
        CheckConstraint(
            "assignment_role IN ('annotator', 'quality_inspector')",
            name="ck_annotation_assignee_role",
        ),
        CheckConstraint(
            "audio_duration_value IS NULL OR audio_duration_value >= 0",
            name="ck_annotation_assignee_audio_duration_value",
        ),
        CheckConstraint(
            "audio_duration_unit IS NULL OR audio_duration_unit IN ('second', 'minute', 'hour')",
            name="ck_annotation_assignee_audio_duration_unit",
        ),
        Index(
            "uq_annotation_project_assignee_scope",
            "project_id", "person_id", "language_item_id", "assignment_role",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_annotation_assignee_person", "person_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    assignment_status: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'assigned'")
    )
    quality_score: Mapped[Optional[str]] = mapped_column(String(50))
    evaluation_note: Mapped[Optional[str]] = mapped_column(Text)
    assignment_role: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'annotator'")
    )
    language_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    audio_duration_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 3))
    audio_duration_unit: Mapped[Optional[str]] = mapped_column(String(20))
    custom_values: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    project: Mapped[AnnotationProject] = relationship(back_populates="assignees")
    person: Mapped[ResourcePerson] = relationship(ResourcePerson)
    language_item: Mapped[Optional["AnnotationProjectLanguageItem"]] = relationship(
        "AnnotationProjectLanguageItem", foreign_keys=[language_item_id]
    )
    rate = relationship(
        "AnnotationAssigneeRate", back_populates="assignee", uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def person_name(self) -> str:
        return self.person.full_name

    @property
    def resource_code(self) -> Optional[str]:
        return self.person.resource_code


class AnnotationArea(Base):
    """标注模块共享片区，标准化名称保证并发新增去重。"""
    __tablename__ = "annotation_area"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    name_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)


class AnnotationProjectLanguageItem(Base):
    __tablename__ = "annotation_project_language_item"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="annotation_project_language_item_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["annotation_project.id"], ondelete="CASCADE",
            name="fk_annotation_language_item_project",
        ),
        ForeignKeyConstraint(
            ["source_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_annotation_language_item_source",
        ),
        ForeignKeyConstraint(
            ["target_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_annotation_language_item_target",
        ),
        UniqueConstraint(
            "project_id", "sequence_no", name="uq_annotation_language_item_sequence"
        ),
        CheckConstraint(
            "target_language_id IS NULL OR source_language_id <> target_language_id",
            name="ck_annotation_language_item_distinct",
        ),
        CheckConstraint("jsonb_typeof(regions) = 'array'", name="ck_annotation_language_regions_array"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_language_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    target_language_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    regions: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    project: Mapped[AnnotationProject] = relationship(back_populates="language_items")
    source_language: Mapped[InterpretationLanguage] = relationship(
        InterpretationLanguage, foreign_keys=[source_language_id]
    )
    target_language: Mapped[Optional[InterpretationLanguage]] = relationship(
        InterpretationLanguage, foreign_keys=[target_language_id]
    )

    @property
    def source_language_label(self) -> str:
        return self.source_language.label

    @property
    def target_language_label(self) -> Optional[str]:
        return self.target_language.label if self.target_language else None

    @property
    def display(self) -> str:
        if self.target_language_label:
            return f"{self.source_language_label}→{self.target_language_label}"
        return self.source_language_label


class AnnotationProjectPriceItem(TaxPriceMixin, Base):
    __tablename__ = "annotation_project_price_item"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="annotation_project_price_item_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["annotation_project.id"], ondelete="CASCADE",
            name="fk_annotation_price_item_project",
        ),
        ForeignKeyConstraint(
            ["source_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_annotation_price_item_source",
        ),
        ForeignKeyConstraint(
            ["target_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_annotation_price_item_target",
        ),
        UniqueConstraint(
            "project_id", "sequence_no", name="uq_annotation_price_item_sequence"
        ),
        CheckConstraint("amount > 0", name="ck_annotation_price_item_amount"),
        CheckConstraint(
            "target_language_id IS NULL OR source_language_id IS NOT NULL",
            name="ck_annotation_price_item_language_scope",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    project_type: Mapped[Optional[str]] = mapped_column(String(50))
    source_language_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    target_language_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[Optional[str]] = mapped_column(String(3))
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    project: Mapped[AnnotationProject] = relationship(back_populates="price_items")
    source_language: Mapped[Optional[InterpretationLanguage]] = relationship(
        InterpretationLanguage, foreign_keys=[source_language_id]
    )
    target_language: Mapped[Optional[InterpretationLanguage]] = relationship(
        InterpretationLanguage, foreign_keys=[target_language_id]
    )

    @property
    def source_language_label(self) -> Optional[str]:
        return self.source_language.label if self.source_language else None

    @property
    def target_language_label(self) -> Optional[str]:
        return self.target_language.label if self.target_language else None

    @property
    def language_display(self) -> Optional[str]:
        if not self.source_language_label:
            return None
        if self.target_language_label:
            return f"{self.source_language_label}→{self.target_language_label}"
        return self.source_language_label

    def _normalize_display_unit(self) -> str:
        """去除单位中与币种名称重复的前缀，如 '元/条' -> '条'"""
        _CURRENCY_PREFIXES = ("元/", "美元/", "港币/", "欧元/", "英镑/", "日元/")
        unit = self.unit
        for prefix in _CURRENCY_PREFIXES:
            if unit.startswith(prefix):
                return unit[len(prefix):]
        return unit

    @property
    def amount_display(self) -> str:
        from annotation_schemas import currency_symbol

        amount_text = format(self.amount.normalize(), "f")
        display_unit = self._normalize_display_unit()
        tax = self.tax_prices
        if tax and any(value is not None for value in tax.values()):
            labels = {'unit_price_excl_tax':'不含税单价','unit_price_incl_tax':'含税单价','total_excl_tax':'不含税总价','total_incl_tax':'含税总价'}
            return '；'.join(f"{labels[key]} {currency_symbol(self.currency)}{value}" + (f"/{display_unit}" if key.startswith('unit_') else '') for key,value in tax.items() if value is not None)
        return f"原单价（税口径未确认）{currency_symbol(self.currency)}{amount_text}/{display_unit}"

    @property
    def display(self) -> str:
        from annotation_schemas import ANNOTATION_PROJECT_TYPE_LABELS

        scope = [
            ANNOTATION_PROJECT_TYPE_LABELS.get(self.project_type, self.project_type),
            self.language_display,
        ]
        scope_text = "/".join(value for value in scope if value)
        return f"{scope_text}：{self.amount_display}" if scope_text else self.amount_display


class AnnotationProjectPriceItemTax(TaxFieldsMixin, Base):
    __tablename__ = 'annotation_project_price_item_tax'
    from sqlalchemy import Column as _Column, Uuid as _Uuid, ForeignKey as _ForeignKey
    id = _Column(_Uuid, _ForeignKey('annotation_project_price_item.id', ondelete='CASCADE'), primary_key=True)
