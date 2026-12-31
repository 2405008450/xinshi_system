"""开发/AI 项目。项目与进度同事务保存，进度记录仅追加。"""
from uuid import uuid4
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import relationship

from annotation_progress_time import business_now
from models import AppUser, Base, Client, SubClient
from customer_contracts import contract_property


class DevelopmentProject(Base):
    __tablename__ = 'development_project'
    id = Column(Uuid, primary_key=True, default=uuid4)
    order_no = Column(String(30), unique=True, nullable=False)
    client_id = Column(Uuid, ForeignKey('client.id'), nullable=False, index=True)
    sub_client_id = Column(Uuid, ForeignKey('sub_client.id'), index=True)
    consultation_id = Column(Uuid, ForeignKey('consultation.id'), index=True)
    client_manager_id = Column(Uuid, ForeignKey('app_user.id'), nullable=False, index=True)
    project_manager_id = Column(Uuid, ForeignKey('app_user.id'), nullable=False, index=True)
    assignee_id = Column(Uuid, ForeignKey('app_user.id'), nullable=False, index=True)
    project_name = Column(String(255), nullable=False)
    project_subtype = Column(String(50), nullable=False, index=True)
    project_status = Column(String(30), nullable=False, index=True)
    customer_consultation_time = Column(DateTime(timezone=True), nullable=False, index=True)
    delivery_time = Column(DateTime(timezone=True), nullable=False, index=True)
    remarks = Column(Text)
    progress = Column(JSON, nullable=False, default=list)
    revision = Column(Integer, nullable=False, default=1)
    created_by = Column(Uuid, ForeignKey('app_user.id'), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now, onupdate=business_now)
    contract_path = contract_property('development', 'path')
    contract_files = contract_property('development', 'files')
    client = relationship(Client)
    sub_client = relationship(SubClient)
    client_manager = relationship(AppUser, foreign_keys=[client_manager_id])
    project_manager = relationship(AppUser, foreign_keys=[project_manager_id])
    assignee = relationship(AppUser, foreign_keys=[assignee_id])

    members = relationship('DevelopmentProjectMember', cascade='all, delete-orphan',
                           order_by='DevelopmentProjectMember.position')

    def team_ids(self, role):
        return [getattr(self, role + '_id'), *(m.user_id for m in self.members if m.role == role)]

    @classmethod
    def has_member(cls, role, ids):
        return getattr(cls, role + '_id').in_(ids) | cls.members.any(
            (DevelopmentProjectMember.role == role) & DevelopmentProjectMember.user_id.in_(ids)
        )

    @property
    def client_manager_name(self):
        return self.client_manager.full_name or self.client_manager.username


class DevelopmentProjectMember(Base):
    """首位人员沿用项目表外键，第二位起按选择顺序存入此表。"""
    __tablename__ = 'development_project_member'
    __table_args__ = (
        CheckConstraint("role IN ('project_manager', 'assignee')", name='ck_dp_member_role'),
        CheckConstraint('position >= 2', name='ck_dp_member_position'),
    )
    project_id = Column(Uuid, ForeignKey('development_project.id', ondelete='CASCADE'), primary_key=True)
    role = Column(String(20), primary_key=True)
    user_id = Column(Uuid, ForeignKey('app_user.id'), primary_key=True, index=True)
    position = Column(Integer, nullable=False)
    user = relationship(AppUser)
