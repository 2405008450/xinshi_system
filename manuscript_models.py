"""稿件安排模块的数据模型。"""
from __future__ import annotations

import datetime
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models import Base


class ManuscriptDispatch(Base):
    """一次针对母订单或子订单的派稿批次。"""

    __tablename__ = "manuscript_dispatch"
    __table_args__ = (
        ForeignKeyConstraint(
            ["translation_project_id"],
            ["translation_project.id"],
            ondelete="CASCADE",
            name="fk_manuscript_dispatch_project",
        ),
        ForeignKeyConstraint(
            ["sub_order_id"],
            ["translation_sub_order.id"],
            ondelete="CASCADE",
            name="fk_manuscript_dispatch_sub_order",
        ),
        ForeignKeyConstraint(
            ["created_by"],
            ["app_user.id"],
            ondelete="SET NULL",
            name="fk_manuscript_dispatch_creator",
        ),
        PrimaryKeyConstraint("id", name="manuscript_dispatch_pkey"),
        CheckConstraint(
            "(entity_type = 'project' AND sub_order_id IS NULL) OR "
            "(entity_type = 'suborder' AND sub_order_id IS NOT NULL)",
            name="ck_manuscript_dispatch_entity",
        ),
        CheckConstraint(
            "status IN ('draft', 'ready', 'partially_sent', 'sent', 'cancelled')",
            name="ck_manuscript_dispatch_status",
        ),
        Index(
            "ix_manuscript_dispatch_project_status",
            "translation_project_id",
            "status",
        ),
        Index(
            "ix_manuscript_dispatch_order_created",
            "order_no_snapshot",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    translation_project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sub_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    order_no_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    project_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
    )
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    confirmed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    cancelled_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    previous_order_status: Mapped[Optional[str]] = mapped_column(String(50))

    arrangements: Mapped[list["ManuscriptArrangement"]] = relationship(
        "ManuscriptArrangement",
        back_populates="dispatch",
        cascade="all, delete-orphan",
        order_by="ManuscriptArrangement.created_at",
    )


class ManuscriptArrangement(Base):
    """派稿批次中的单个译员分配明细及独立邮件投递记录。"""

    __tablename__ = "manuscript_arrangement"
    __table_args__ = (
        ForeignKeyConstraint(
            ["dispatch_id"],
            ["manuscript_dispatch.id"],
            ondelete="CASCADE",
            name="fk_manuscript_arrangement_dispatch",
        ),
        ForeignKeyConstraint(
            ["translation_project_id"],
            ["translation_project.id"],
            ondelete="CASCADE",
            name="fk_manuscript_arrangement_project",
        ),
        ForeignKeyConstraint(
            ["sub_order_id"],
            ["translation_sub_order.id"],
            ondelete="CASCADE",
            name="fk_manuscript_arrangement_sub_order",
        ),
        ForeignKeyConstraint(
            ["translator_id"],
            ["translator.id"],
            ondelete="RESTRICT",
            name="fk_manuscript_arrangement_translator",
        ),
        ForeignKeyConstraint(
            ["created_by"],
            ["app_user.id"],
            ondelete="SET NULL",
            name="fk_manuscript_arrangement_creator",
        ),
        ForeignKeyConstraint(
            ["reassigned_from_arrangement_id"],
            ["manuscript_arrangement.id"],
            ondelete="SET NULL",
            name="fk_manuscript_arrangement_reassigned_from",
        ),
        ForeignKeyConstraint(
            ["reassigned_by"],
            ["app_user.id"],
            ondelete="SET NULL",
            name="fk_manuscript_arrangement_reassigned_by",
        ),
        PrimaryKeyConstraint("id", name="manuscript_arrangement_pkey"),
        UniqueConstraint(
            "reassigned_from_arrangement_id",
            name="uq_manuscript_arrangement_reassigned_from",
        ),
        CheckConstraint(
            "entity_type IN ('project', 'suborder')",
            name="ck_manuscript_arrangement_entity_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'ready', 'sent', 'failed', 'cancelled')",
            name="ck_manuscript_arrangement_status",
        ),
        CheckConstraint(
            "file_selection_mode IN ('legacy_all', 'selected')",
            name="ck_manuscript_arrangement_file_selection_mode",
        ),
        Index(
            "ix_manuscript_arrangement_project_status",
            "translation_project_id",
            "status",
        ),
        Index(
            "ix_manuscript_arrangement_translator_status",
            "translator_id",
            "status",
        ),
        Index(
            "uq_manuscript_arrangement_active_dispatch_translator",
            "dispatch_id",
            "translator_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
            sqlite_where=text("status <> 'cancelled'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    dispatch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    translation_project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    sub_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    translator_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)

    order_no_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    project_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    translator_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    cooperation_type_snapshot: Mapped[Optional[str]] = mapped_column(String(50))
    recipient_email: Mapped[Optional[str]] = mapped_column(String(255))

    translation_scope: Mapped[Optional[str]] = mapped_column(Text)
    settlement_method: Mapped[Optional[str]] = mapped_column(String(100))
    custom_settlement_method: Mapped[Optional[str]] = mapped_column(String(100))
    translator_pricing_method: Mapped[Optional[str]] = mapped_column(String(100))
    translator_unit_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 4))
    translator_total_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    file_selection_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'legacy_all'")
    )

    # 兼容旧接口；新批次的最终交稿时间由 final 类型节点同步到这里。
    planned_delivery_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    manuscript_source_path: Mapped[Optional[str]] = mapped_column(Text)
    email_subject: Mapped[Optional[str]] = mapped_column(String(500))
    email_body: Mapped[Optional[str]] = mapped_column(Text)
    email_body_html: Mapped[Optional[str]] = mapped_column(Text)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    completion_remarks: Mapped[Optional[str]] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
    )

    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    send_attempted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    sent_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    delivery_recipient: Mapped[Optional[str]] = mapped_column(String(255))
    delivery_mode: Mapped[Optional[str]] = mapped_column(String(20))
    smtp_message_id: Mapped[Optional[str]] = mapped_column(String(255))
    send_error: Mapped[Optional[str]] = mapped_column(Text)
    reassigned_from_arrangement_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    reassignment_reason: Mapped[Optional[str]] = mapped_column(String(500))
    reassigned_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    reassigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    reassigned_by_name: Mapped[Optional[str]] = mapped_column(String(255))

    dispatch: Mapped[Optional[ManuscriptDispatch]] = relationship(
        "ManuscriptDispatch",
        back_populates="arrangements",
    )
    # 编号记录独立于可删除的稿件明细。读取派稿信息时按需批量加载，禁止逐行查询。
    number_record: Mapped[Optional["ManuscriptDispatchNumber"]] = relationship(
        "ManuscriptDispatchNumber", uselist=False, viewonly=True
    )

    @property
    def dispatch_order_no(self) -> Optional[str]:
        return self.number_record.dispatch_order_no if self.number_record else None

    milestones: Mapped[list["ManuscriptDeliveryMilestone"]] = relationship(
        "ManuscriptDeliveryMilestone",
        back_populates="arrangement",
        cascade="all, delete-orphan",
        order_by="ManuscriptDeliveryMilestone.sequence_no",
    )
    selected_files: Mapped[list["ManuscriptArrangementFile"]] = relationship(
        "ManuscriptArrangementFile",
        back_populates="arrangement",
        cascade="all, delete-orphan",
        order_by="ManuscriptArrangementFile.relative_path",
    )


class ManuscriptDispatchNumber(Base):
    """每条已确认派稿一条永久编号凭据，兼作历史改号记录。"""

    __tablename__ = "manuscript_dispatch_number"
    __table_args__ = (
        ForeignKeyConstraint(
            ["arrangement_id"], ["manuscript_arrangement.id"],
            ondelete="SET NULL", name="fk_manuscript_number_arrangement",
        ),
        UniqueConstraint("arrangement_id", name="uq_manuscript_number_active_line"),
        UniqueConstraint("dispatch_order_no", name="uq_manuscript_number_value"),
        UniqueConstraint("resource_code", "project_day", "sequence_no",
                         name="uq_manuscript_number_resource_day_seq"),
        CheckConstraint("arrangement_id IS NULL OR arrangement_id = original_arrangement_id",
                        name="ck_manuscript_number_line"),
        CheckConstraint("sequence_no > 0", name="ck_manuscript_number_seq"),
        CheckConstraint("reason IN ('confirm', 'reassign', 'backfill')",
                        name="ck_manuscript_number_reason"),
        Index("ix_manuscript_number_project", "translation_project_id", "sub_order_id"),
        Index("ix_manuscript_number_previous", "previous_order_no"),
    )

    # 外键可随原业务删除置空，快照永久保留，防止已使用的编号被重新分配。
    original_arrangement_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    arrangement_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    dispatch_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    translation_project_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    sub_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    translator_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    resource_code: Mapped[str] = mapped_column(String(50))
    project_day: Mapped[datetime.date] = mapped_column(Date)
    sequence_no: Mapped[int] = mapped_column(Integer)
    previous_order_no: Mapped[str] = mapped_column(String(80))
    dispatch_order_no: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(20))
    assigned_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    migration_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)


class ManuscriptArrangementFile(Base):
    """单个译员安排选中的派稿文件快照。"""

    __tablename__ = "manuscript_arrangement_file"
    __table_args__ = (
        ForeignKeyConstraint(
            ["arrangement_id"], ["manuscript_arrangement.id"],
            ondelete="CASCADE", name="fk_manuscript_arrangement_file_arrangement",
        ),
        PrimaryKeyConstraint("id", name="manuscript_arrangement_file_pkey"),
        UniqueConstraint(
            "arrangement_id", "relative_path",
            name="uq_manuscript_arrangement_file_path",
        ),
        Index("ix_manuscript_arrangement_file_arrangement", "arrangement_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    arrangement_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    modified_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    arrangement: Mapped["ManuscriptArrangement"] = relationship(
        "ManuscriptArrangement", back_populates="selected_files"
    )


class ManuscriptDeliveryMilestone(Base):
    """单个译员的阶段或全稿预定交付节点。"""

    __tablename__ = "manuscript_delivery_milestone"
    __table_args__ = (
        ForeignKeyConstraint(
            ["arrangement_id"],
            ["manuscript_arrangement.id"],
            ondelete="CASCADE",
            name="fk_manuscript_milestone_arrangement",
        ),
        PrimaryKeyConstraint("id", name="manuscript_delivery_milestone_pkey"),
        UniqueConstraint(
            "arrangement_id",
            "sequence_no",
            name="uq_manuscript_milestone_sequence",
        ),
        CheckConstraint(
            "milestone_type IN ('phase', 'final')",
            name="ck_manuscript_milestone_type",
        ),
        CheckConstraint(
            "sequence_no >= 1",
            name="ck_manuscript_milestone_sequence",
        ),
        Index(
            "ix_manuscript_milestone_planned_at",
            "planned_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    arrangement_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    milestone_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    arrangement: Mapped[ManuscriptArrangement] = relationship(
        "ManuscriptArrangement",
        back_populates="milestones",
    )
