"""笔译项目与 AI 平台的独立绑定，不改变存量项目表。"""
from uuid import uuid4
from sqlalchemy import Column, DateTime, ForeignKey, String, Text, Uuid
from annotation_progress_time import business_now
from models import Base


class TranslationProjectAiSync(Base):
    __tablename__ = 'translation_project_ai_sync'
    id = Column(Uuid, primary_key=True, default=uuid4)
    translation_project_id = Column(Uuid, ForeignKey('translation_project.id', ondelete='CASCADE'), nullable=False, unique=True)
    ai_project_id = Column(Uuid, nullable=False, unique=True)
    ai_project_name = Column(String(255), nullable=False)
    source_language = Column(String(20), nullable=False)
    target_language = Column(String(20), nullable=False)
    sync_status = Column(String(30), nullable=False, default='synced')
    last_sync_error = Column(Text, nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_by = Column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=business_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now, onupdate=business_now)
