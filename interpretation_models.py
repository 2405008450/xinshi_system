"""口译项目独立数据模型。"""

from __future__ import annotations

import datetime
import uuid
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models import AppUser, Base, Client, Consultation, SubClient, Translator


class InterpretationLanguage(Base):
    __tablename__ = "interpretation_language"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_language_pkey"),
        UniqueConstraint("label", name="uq_interpretation_language_label"),
        ForeignKeyConstraint(
            ["created_by"], ["app_user.id"], ondelete="SET NULL",
            name="fk_interpretation_language_creator",
        ),
        ForeignKeyConstraint(
            ["updated_by"], ["app_user.id"], ondelete="SET NULL",
            name="fk_interpretation_language_updater",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[Optional[str]] = mapped_column(String(30))
    name_zh: Mapped[Optional[str]] = mapped_column(String(100))
    name_en: Mapped[Optional[str]] = mapped_column(String(100))
    short_name_zh: Mapped[Optional[str]] = mapped_column(String(50))
    short_name_en: Mapped[Optional[str]] = mapped_column(String(50))
    language_type: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'language'")
    )
    talent_overview_key: Mapped[Optional[str]] = mapped_column(String(64))
    is_custom: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    creator: Mapped[Optional[AppUser]] = relationship(AppUser, foreign_keys=[created_by])
    updater: Mapped[Optional[AppUser]] = relationship(AppUser, foreign_keys=[updated_by])
    aliases: Mapped[list["InterpretationLanguageAlias"]] = relationship(
        back_populates="language", cascade="all, delete-orphan"
    )


class InterpretationLanguageAlias(Base):
    __tablename__ = "interpretation_language_alias"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_language_alias_pkey"),
        ForeignKeyConstraint(
            ["language_id"], ["interpretation_language.id"], ondelete="CASCADE",
            name="fk_interpretation_language_alias_language",
        ),
        UniqueConstraint("language_id", "normalized_alias", name="uq_interpretation_language_alias_value"),
        Index("ix_interpretation_language_alias_normalized", "normalized_alias"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    language_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    alias: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(100), nullable=False)
    alias_type: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'other'"))
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    language: Mapped[InterpretationLanguage] = relationship(back_populates="aliases")


class InterpretationProject(Base):
    __tablename__ = "interpretation_project"

    from project_customer_sources import customer_source_property as _source_property
    client_source = _source_property('interpretation')
    from customer_contracts import contract_property as _contract_property
    contract_files = _contract_property('interpretation', 'files')

    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_project_pkey"),
        UniqueConstraint("order_no", name="uq_interpretation_project_order_no"),
        UniqueConstraint("consultation_id", name="uq_interpretation_project_consultation"),
        UniqueConstraint("idempotency_key", name="uq_interpretation_project_idempotency_key"),
        ForeignKeyConstraint(
            ["consultation_id"], ["consultation.id"], ondelete="SET NULL",
            name="fk_interpretation_project_consultation",
        ),
        ForeignKeyConstraint(
            ["client_id"], ["client.id"], ondelete="RESTRICT",
            name="fk_interpretation_project_client",
        ),
        ForeignKeyConstraint(
            ["sub_client_id"], ["sub_client.id"], ondelete="SET NULL",
            name="fk_interpretation_project_sub_client",
        ),
        ForeignKeyConstraint(
            ["created_by"], ["app_user.id"], ondelete="SET NULL",
            name="fk_interpretation_project_creator",
        ),
        CheckConstraint(
            "required_interpreter_count IS NULL OR required_interpreter_count >= 0",
            name="ck_interpretation_required_interpreter_count",
        ),
        Index("ix_interpretation_project_status", "project_status"),
        Index("ix_interpretation_project_client", "client_id"),
        Index("ix_interpretation_project_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128))
    order_no: Mapped[str] = mapped_column(String(50), nullable=False)
    project_name: Mapped[Optional[str]] = mapped_column(String(500))
    project_types: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    task_description: Mapped[Optional[str]] = mapped_column(Text)
    consultation_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    client_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    sub_client_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    customer_order_no: Mapped[Optional[str]] = mapped_column(String(150))
    project_status: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'initial_follow_up'")
    )
    locations: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    customer_budget: Mapped[Optional[str]] = mapped_column(String(500))
    required_interpreter_count: Mapped[Optional[int]] = mapped_column(Integer)
    required_interpreter_gender: Mapped[Optional[str]] = mapped_column(String(20))
    required_interpretation_level: Mapped[Optional[str]] = mapped_column(String(20))
    interpreter_special_requirements: Mapped[Optional[str]] = mapped_column(Text)
    interpreter_height_requirement: Mapped[Optional[str]] = mapped_column(String(100))
    interpreter_appearance_requirement: Mapped[Optional[str]] = mapped_column(String(255))
    interpreter_dress_requirement: Mapped[Optional[str]] = mapped_column(String(255))
    customer_consultation_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    customer_confirmation_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    interpretation_domain: Mapped[Optional[str]] = mapped_column(Text)
    interpretation_content: Mapped[Optional[str]] = mapped_column(Text)
    file_path: Mapped[Optional[str]] = mapped_column(Text)
    quotation_path: Mapped[Optional[str]] = mapped_column(Text)
    contract_path: Mapped[Optional[str]] = mapped_column(Text)
    client_rating: Mapped[Optional[str]] = mapped_column(String(50))
    client_rating_note: Mapped[Optional[str]] = mapped_column(Text)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    email_subject_preview: Mapped[Optional[str]] = mapped_column(Text)
    social_post_request: Mapped[Optional[str]] = mapped_column(Text)
    resource_request: Mapped[Optional[str]] = mapped_column(Text)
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
    creator: Mapped[Optional[AppUser]] = relationship(AppUser, foreign_keys=[created_by])
    time_ranges: Mapped[list["InterpretationProjectTimeRange"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InterpretationProjectTimeRange.sequence_no",
    )
    language_directions: Mapped[list["InterpretationProjectLanguageDirection"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InterpretationProjectLanguageDirection.sequence_no",
    )
    interpreter_assignments: Mapped[list["InterpretationProjectInterpreter"]] = relationship(
        back_populates="project", cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InterpretationProjectInterpreter.sequence_no",
    )
    workbench_responsibilities = relationship(
        "ProjectWorkbenchResponsibility",
        back_populates="interpretation_project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def role_assignments(self) -> list[dict]:
        from project_roles import PROJECT_ROLE_DEFINITIONS
        by_role = {item.role_code: item for item in (self.workbench_responsibilities or [])}
        return [
            {
                "role_code": definition["role_code"],
                "role_name": definition["role_name"],
                "assignee_id": by_role.get(definition["role_code"]).assignee_id if by_role.get(definition["role_code"]) else None,
                "assignee_name": (
                    (by_role[definition["role_code"]].assignee.full_name or by_role[definition["role_code"]].assignee.username)
                    if by_role.get(definition["role_code"]) and by_role[definition["role_code"]].assignee else None
                ),
                "assignment_type": "direct" if by_role.get(definition["role_code"]) and by_role[definition["role_code"]].assignee_id else "role_pool",
            }
            for definition in PROJECT_ROLE_DEFINITIONS
            if definition["role_code"] in {"project_manager", "project_specialist", "project_assistant"}
        ]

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
        selected = self.sub_client or self.client
        return selected.client_short_name if selected else None

    @property
    def client_code(self) -> Optional[str]:
        if self.sub_client:
            return self.sub_client.sub_client_code
        return self.client.client_code if self.client else None

    @property
    def client_full_name(self) -> Optional[str]:
        selected = self.sub_client or self.client
        return selected.client_name if selected else None

    @property
    def client_domain(self) -> Optional[str]:
        selected = self.sub_client or self.client
        if not selected:
            return None
        values = [selected.field_level1, selected.field_level2]
        return " / ".join(value for value in values if value) or None

    @property
    def current_client_manager(self) -> Optional[str]:
        selected = self.sub_client or self.client
        from project_client_manager import interpretation_manager_name
        return interpretation_manager_name(self, selected.client_manager if selected else None)

    @property
    def manager_contact(self) -> Optional[str]:
        selected = self.sub_client or self.client
        return selected.manager_contact if selected else None

    @property
    def sub_client_contact(self) -> Optional[str]:
        values = []
        if self.sub_client:
            values.append(self.sub_client.client_short_name)
        if self.contact_name:
            values.append(self.contact_name)
        return " / ".join(values) or None

    @property
    def language_directions_display(self) -> Optional[str]:
        values = [item.display for item in self.language_directions]
        return "；".join(value for value in values if value) or None

    @property
    def language_direction_counts_complete(self) -> bool:
        return bool(self.language_directions) and all(
            item.required_count is not None and item.required_count > 0
            for item in self.language_directions
        )

    @property
    def assigned_interpreters_display(self) -> Optional[str]:
        values = [item.translator_name for item in self.interpreter_assignments]
        return "；".join(value for value in values if value) or None

    @property
    def assigned_interpreter_count(self) -> int:
        return len({row.translator_id for row in self.interpreter_assignments})

    @property
    def translator_codes(self) -> Optional[str]:
        values = [item.translator_code for item in self.interpreter_assignments]
        return "；".join(value for value in values if value) or None


class InterpretationProjectStatusHistory(Base):
    """口译项目状态节点及节点下的具体进度。"""

    __tablename__ = "interpretation_project_status_history"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_project_status_history_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["interpretation_project.id"], ondelete="CASCADE",
            name="fk_interpretation_status_history_project",
        ),
        ForeignKeyConstraint(
            ["changed_by"], ["app_user.id"], ondelete="SET NULL",
            name="fk_interpretation_status_history_user",
        ),
        Index(
            "ix_interpretation_status_history_timeline",
            "project_id", text("effective_on DESC"), text("changed_at DESC"),
        ),
        Index("ix_interpretation_status_history_status_date", "to_status", "effective_on"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(50))
    to_status: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_on: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    changed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    changed_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    change_note: Mapped[Optional[str]] = mapped_column(Text)


class InterpretationProjectTimeRange(Base):
    __tablename__ = "interpretation_project_time_range"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_project_time_range_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["interpretation_project.id"], ondelete="CASCADE",
            name="fk_interpretation_time_range_project",
        ),
        UniqueConstraint("project_id", "sequence_no", name="uq_interpretation_time_range_sequence"),
        CheckConstraint("scheduled_end >= scheduled_start", name="ck_interpretation_scheduled_range"),
        CheckConstraint(
            "actual_end IS NULL OR (actual_start IS NOT NULL AND actual_end >= actual_start)",
            name="ck_interpretation_actual_range",
        ),
        Index("ix_interpretation_time_range_scheduled", "scheduled_start", "scheduled_end"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduled_start: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    scheduled_end: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    actual_start: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    actual_end: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)

    project: Mapped[InterpretationProject] = relationship(back_populates="time_ranges")


class InterpretationProjectLanguageDirection(Base):
    __tablename__ = "interpretation_project_language_direction"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_project_language_direction_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["interpretation_project.id"], ondelete="CASCADE",
            name="fk_interpretation_direction_project",
        ),
        ForeignKeyConstraint(
            ["source_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_interpretation_direction_source",
        ),
        ForeignKeyConstraint(
            ["target_language_id"], ["interpretation_language.id"], ondelete="RESTRICT",
            name="fk_interpretation_direction_target",
        ),
        UniqueConstraint("project_id", "sequence_no", name="uq_interpretation_direction_sequence"),
        CheckConstraint("source_language_id <> target_language_id", name="ck_interpretation_direction_distinct"),
        CheckConstraint(
            "required_count IS NULL OR required_count > 0",
            name="ck_interpretation_direction_required_count",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_language_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    target_language_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    required_count: Mapped[Optional[int]] = mapped_column(Integer)

    project: Mapped[InterpretationProject] = relationship(back_populates="language_directions")
    source_language: Mapped[InterpretationLanguage] = relationship(
        InterpretationLanguage, foreign_keys=[source_language_id]
    )
    target_language: Mapped[InterpretationLanguage] = relationship(
        InterpretationLanguage, foreign_keys=[target_language_id]
    )
    extra_languages: Mapped[list["InterpretationProjectDirectionExtraLanguage"]] = relationship(
        back_populates="direction",
        cascade="all, delete-orphan",
        order_by="InterpretationProjectDirectionExtraLanguage.sequence_no",
    )

    @property
    def language_ids(self) -> list[uuid.UUID]:
        return [
            self.source_language_id,
            self.target_language_id,
            *(item.language_id for item in self.extra_languages),
        ]

    @property
    def language_labels(self) -> list[str]:
        return [
            self.source_language_label,
            self.target_language_label,
            *(item.language_label for item in self.extra_languages),
        ]

    @property
    def source_language_label(self) -> str:
        return self.source_language.label

    @property
    def target_language_label(self) -> str:
        return self.target_language.label

    @property
    def display(self) -> str:
        count_text = f"{self.required_count}人" if self.required_count else "人数待补充"
        return f"{' ↔ '.join(self.language_labels)}（{count_text}）"


class InterpretationProjectDirectionExtraLanguage(Base):
    __tablename__ = "interpretation_project_direction_extra_language"
    __table_args__ = (
        PrimaryKeyConstraint(
            "direction_id", "sequence_no",
            name="interpretation_project_direction_extra_language_pkey",
        ),
        ForeignKeyConstraint(
            ["direction_id"], ["interpretation_project_language_direction.id"],
            ondelete="CASCADE", name="fk_interpretation_direction_extra_direction",
        ),
        ForeignKeyConstraint(
            ["language_id"], ["interpretation_language.id"],
            ondelete="RESTRICT", name="fk_interpretation_direction_extra_language",
        ),
        UniqueConstraint(
            "direction_id", "language_id",
            name="uq_interpretation_direction_extra_language",
        ),
        CheckConstraint(
            "sequence_no BETWEEN 3 AND 5",
            name="ck_interpretation_direction_extra_sequence",
        ),
        Index("ix_interpretation_direction_extra_language", "language_id"),
    )

    direction_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    language_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)

    direction: Mapped[InterpretationProjectLanguageDirection] = relationship(
        back_populates="extra_languages"
    )
    language: Mapped[InterpretationLanguage] = relationship(InterpretationLanguage)

    @property
    def language_label(self) -> str:
        return self.language.label


class InterpretationProjectInterpreter(Base):
    __tablename__ = "interpretation_project_interpreter"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="interpretation_project_interpreter_pkey"),
        ForeignKeyConstraint(
            ["project_id"], ["interpretation_project.id"], ondelete="CASCADE",
            name="fk_interpretation_interpreter_project",
        ),
        ForeignKeyConstraint(
            ["translator_id"], ["translator.id"], ondelete="RESTRICT",
            name="fk_interpretation_interpreter_translator",
        ),
        UniqueConstraint("project_id", "translator_id", name="uq_interpretation_project_translator"),
        UniqueConstraint("project_id", "sequence_no", name="uq_interpretation_interpreter_sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    translator_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    customer_rating: Mapped[Optional[str]] = mapped_column(String(50))
    evaluation_note: Mapped[Optional[str]] = mapped_column(Text)

    project: Mapped[InterpretationProject] = relationship(back_populates="interpreter_assignments")
    translator: Mapped[Translator] = relationship(Translator)

    @property
    def translator_name(self) -> str:
        return self.translator.translator_name

    @property
    def translator_code(self) -> Optional[str]:
        return self.translator.translator_code

    @property
    def translator_gender(self) -> Optional[str]:
        return self.translator.gender

    @property
    def translator_height(self) -> Optional[str]:
        return self.translator.height

    @property
    def translator_appearance(self) -> Optional[str]:
        return self.translator.appearance

    @property
    def translator_interpretation_level(self) -> Optional[str]:
        return self.translator.interpretation_level

    @property
    def translator_languages(self) -> Optional[str]:
        return self.translator.languages

    @property
    def translator_translation_type(self) -> Optional[str]:
        return self.translator.translation_type

    @property
    def translator_direction(self) -> Optional[str]:
        return self.translator.direction

    @property
    def translator_resume_path(self) -> Optional[str]:
        return self.translator.resume_path
