"""经核实的客户档案与公司员工关联，独立于联系人、主负责人及项目登记。"""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from annotation_progress_time import business_now
from models import Base


class ClientAccountManager(Base):
    __tablename__ = 'client_account_manager'
    __table_args__ = (
        CheckConstraint(
            '(client_id IS NOT NULL AND sub_client_id IS NULL) OR '
            '(client_id IS NULL AND sub_client_id IS NOT NULL)',
            name='ck_client_account_manager_owner',
        ),
        CheckConstraint("source IN ('legacy_name', 'contact')", name='ck_client_account_manager_source'),
        CheckConstraint("trim(source_name) <> '' AND trim(reason) <> ''", name='ck_client_account_manager_evidence'),
        UniqueConstraint('client_id', 'manager_id', name='uq_client_account_manager_client'),
        UniqueConstraint('sub_client_id', 'manager_id', name='uq_client_account_manager_sub_client'),
        Index('ix_client_account_manager_manager_id', 'manager_id'),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    client_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey('client.id', ondelete='CASCADE'))
    sub_client_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey('sub_client.id', ondelete='CASCADE'))
    manager_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('app_user.id'))
    source: Mapped[str] = mapped_column(String(20))
    source_name: Mapped[str] = mapped_column(String(255))
    # 原联系人可能已被移除，保留原始标识以便核对。
    source_contact_id: Mapped[UUID | None] = mapped_column(Uuid)
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=business_now)
