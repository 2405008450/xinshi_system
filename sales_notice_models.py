"""销售/营销须知与招投标资料分别存储栏目和附件；不改变原项目须知表。"""
from __future__ import annotations

import datetime
import uuid

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, declared_attr

from models import AppUser, Base


class _SectionFields:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    module: Mapped[str] = mapped_column(String(20), nullable=False)
    section_key: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    has_content: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    content_json: Mapped[dict | None] = mapped_column(JSONB().with_variant(JSON(), "sqlite"))
    search_text: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("app_user.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    structure_updated_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))

    @declared_attr
    def editor(cls) -> Mapped[AppUser | None]:
        return relationship(AppUser, foreign_keys=[cls.updated_by])


class _AttachmentFields:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("app_user.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @declared_attr
    def uploader(cls) -> Mapped[AppUser | None]:
        return relationship(AppUser, foreign_keys=[cls.uploaded_by])


class SalesNoticeSection(_SectionFields, Base):
    __tablename__ = "sales_notice_section"
    __table_args__ = (
        CheckConstraint("module = 'sales'", name="ck_sales_notice_module"),
        UniqueConstraint("module", "id", name="uq_sales_notice_module_id"),
        ForeignKeyConstraint(["module", "parent_id"], ["sales_notice_section.module", "sales_notice_section.id"], ondelete="RESTRICT"),
        Index("ix_sales_notice_module_parent_order", "module", "parent_id", "sort_order"),
    )


class SalesNoticeAttachment(_AttachmentFields, Base):
    __tablename__ = "sales_notice_attachment"
    __table_args__ = (CheckConstraint("file_size > 0 AND file_size <= 20971520", name="ck_sales_notice_attachment_size"),)
    section_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("sales_notice_section.id"), nullable=False, index=True)


class BidMaterialSection(_SectionFields, Base):
    __tablename__ = "bid_material_section"
    __table_args__ = (
        CheckConstraint("module = 'bids'", name="ck_bid_material_module"),
        UniqueConstraint("module", "id", name="uq_bid_material_module_id"),
        ForeignKeyConstraint(["module", "parent_id"], ["bid_material_section.module", "bid_material_section.id"], ondelete="RESTRICT"),
        Index("ix_bid_material_module_parent_order", "module", "parent_id", "sort_order"),
    )


class BidMaterialAttachment(_AttachmentFields, Base):
    __tablename__ = "bid_material_attachment"
    __table_args__ = (CheckConstraint("file_size > 0 AND file_size <= 20971520", name="ck_bid_material_attachment_size"),)
    section_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("bid_material_section.id"), nullable=False, index=True)
