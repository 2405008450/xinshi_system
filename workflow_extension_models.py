"""简历处理、开拓工作关联项目、技术任务附件；仅新增独立扩展表。"""
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import mapped_column
from models import Base
from chat_time import now


class ResumeProcessing(Base):
    __tablename__ = 'resume_processing'
    __table_args__ = (UniqueConstraint('source_kind', 'source_id', name='uq_resume_processing_source'),)
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    person_id = mapped_column(Uuid, ForeignKey('resource_person.id'), index=True)
    full_name = mapped_column(String(255), nullable=False)
    contacts = mapped_column(JSON, nullable=False, default=dict)
    resume_path = mapped_column(Text, nullable=False, default='')
    source_kind = mapped_column(String(40), nullable=False)
    source_other = mapped_column(String(255), nullable=False, default='')
    source_id = mapped_column(Uuid, nullable=False, default=uuid4)
    processed = mapped_column(Boolean, nullable=False, default=False)
    revision = mapped_column(Integer, nullable=False, default=1)
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_by = mapped_column(Uuid, ForeignKey('app_user.id'))


class DevelopmentWorkProjects(Base):
    __tablename__ = 'resource_development_work_projects'
    work_id = mapped_column(Uuid, ForeignKey('resource_development_work.id', ondelete='CASCADE'), primary_key=True)
    projects = mapped_column(JSON, nullable=False, default=list)


class ResumeProcessingAction(Base):
    __tablename__ = 'resume_processing_action'
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    resume_id = mapped_column(Uuid, ForeignKey('resume_processing.id', ondelete='CASCADE'), nullable=False, index=True)
    name = mapped_column(String(255), nullable=False)
    resume_path = mapped_column(Text, nullable=False, default='')
    notes = mapped_column(Text, nullable=False, default='')
    filled_by = mapped_column(Uuid, ForeignKey('app_user.id'), nullable=False)
    filled_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    processed = mapped_column(Boolean, nullable=False, default=False)
    processed_by = mapped_column(Uuid, ForeignKey('app_user.id'))
    processed_at = mapped_column(DateTime(timezone=True))
    revision = mapped_column(Integer, nullable=False, default=1)


class TechnicalTaskAttachment(Base):
    __tablename__ = 'technical_task_attachment'
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    task_id = mapped_column(Uuid, ForeignKey('technical_development_task.id', ondelete='CASCADE'), nullable=False, index=True)
    file_name = mapped_column(String(255), nullable=False)
    storage_name = mapped_column(String(80), nullable=False, unique=True)
    size = mapped_column(Integer, nullable=False)
    uploaded_by = mapped_column(Uuid, ForeignKey('app_user.id'), nullable=False)
    uploaded_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


class DevelopmentWorkCompletion(Base):
    """保留旧 completed 布尔字段，独立存储四种完成状态。"""
    __tablename__ = 'resource_development_work_completion'
    work_id = mapped_column(Uuid, ForeignKey('resource_development_work.id', ondelete='CASCADE'), primary_key=True)
    status = mapped_column(String(20), nullable=False, default='unset')
