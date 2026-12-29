"""项目和客户使用同一合同附件格式。项目归属以订单为准，转交客户无需迁移附件。"""
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session, attributes, object_session

from annotation_progress_time import business_now
from path_security import validate_managed_path


def contract_property(module, field):
    """笔译的路径和四类项目的附件由附表提供。其余三类路径沿用原列。"""
    def read(project):
        pending = project.__dict__.get('_pending_contract', {})
        if field in pending:
            return pending[field]
        db = object_session(project)
        if db and project.id and available(db):
            with db.no_autoflush:
                cache = db.info.setdefault('contract_reads', {})
                key = (module, project.id)
                if key not in cache:
                    ids = {item.id for item in db.identity_map.values()
                           if isinstance(item, type(project)) and item.id and (module, item.id) not in cache}
                    ids.add(project.id)
                    cache.update({(module, uid): {} for uid in ids})
                    col = project_column(module)
                    for uid, path, files in db.query(col, contract_model(module).path, contract_model(module).files).filter(col.in_(ids)):
                        cache[module, uid] = {'path': path, 'files': files}
                value = cache[key].get(field)
                return list(value or []) if field == 'files' else value
        return [] if field == 'files' else None

    def write(project, value):
        if field == 'files' and value is None:
            return
        pending = project.__dict__.setdefault('_pending_contract', {'module': module})
        pending[field] = value
        if inspect(project).persistent:
            attributes.flag_dirty(project)

    return property(read, write)


# models 在声明 TranslationProject 时会导入上面的属性工厂。
from models import Base
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid

MODULES = ('translation', 'interpretation', 'annotation', 'recruitment')


def _project_id(module):
    return Column(Uuid, ForeignKey(f'{module}_project.id', ondelete='CASCADE',
                                   deferrable=True, initially='DEFERRED'), unique=True)


class CustomerContract(Base):
    __tablename__ = 'customer_contract'
    id = Column(Uuid, primary_key=True, default=uuid4)
    module = Column(String(20), nullable=False)
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'))
    translation_id = _project_id('translation')
    interpretation_id = _project_id('interpretation')
    annotation_id = _project_id('annotation')
    recruitment_id = _project_id('recruitment')
    path = Column(Text)
    files = Column(JSON, nullable=False, default=list)
    revision = Column(Integer, nullable=False, default=1)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now, onupdate=business_now)
    __table_args__ = (
        UniqueConstraint('client_id', 'module', name='uq_customer_contract_module'),
        CheckConstraint("module IN ('translation','interpretation','annotation','recruitment')", name='ck_contract_module'),
        CheckConstraint(' + '.join(f'CASE WHEN {key}_id IS NULL THEN 0 ELSE 1 END'
                                   for key in ('client', *MODULES)) + ' = 1', name='ck_contract_owner'),
        CheckConstraint(' AND '.join(f"({m}_id IS NULL OR module = '{m}')" for m in MODULES),
                        name='ck_contract_project_module'),
        CheckConstraint("path IS NULL OR client_id IS NOT NULL OR module = 'translation'", name='ck_contract_path'),
    )


class DevelopmentContract(Base):
    """开发/AI 的客户合同与项目合同，沿用客户合同接口和附件权限。"""
    __tablename__ = 'development_contract'
    id = Column(Uuid, primary_key=True, default=uuid4)
    module = Column(String(20), nullable=False, default='development')
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'), unique=True)
    development_id = _project_id('development')
    path = Column(Text)
    files = Column(JSON, nullable=False, default=list)
    revision = Column(Integer, nullable=False, default=1)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now, onupdate=business_now)
    __table_args__ = (
        CheckConstraint("module = 'development'", name='ck_development_contract_module'),
        CheckConstraint("(client_id IS NULL) <> (development_id IS NULL)", name='ck_development_contract_owner'),
    )


def contract_model(module):
    return DevelopmentContract if module == 'development' else CustomerContract


def project_column(module):
    return getattr(contract_model(module), module + '_id')


def available(db):
    if 'contract_ready' not in db.info:
        db.info['contract_ready'] = inspect(db.connection()).has_table(CustomerContract.__tablename__)
    return db.info['contract_ready']


def clean_path(value):
    try:
        return validate_managed_path(value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@event.listens_for(Session, 'before_flush')
def save_project_contracts(db, context, instances):
    for project in [*db.new, *db.dirty]:
        pending = project.__dict__.get('_pending_contract')
        if not pending or project in db.deleted:
            continue
        db.info.setdefault('pending_contract_projects', []).append(project)
        if project in db.new and not (pending.get('path') or pending.get('files')):
            continue
        if not available(db):
            if pending.get('path') or pending.get('files'):
                raise HTTPException(503, '客户合同表尚未初始化')
            continue
        module = pending['module']
        column = project_column(module)
        if not project.id:
            project.id = uuid4()
        row = db.query(contract_model(module)).filter(column == project.id).with_for_update().first()
        path, files = (row.path, row.files) if row else (None, [])
        if 'path' in pending:
            path = clean_path(pending['path'])
        if 'files' in pending and pending['files'] != files:
            from contract_attachments import validate_contract_files
            files = validate_contract_files(db, pending['files'], actor_id=db.info.get('number_actor'), existing=files)
        if row is None:
            if files or path:
                db.add(contract_model(module)(module=module, path=path, files=files, **{column.key: project.id}))
        elif not path and not files:
            db.delete(row)
        elif (row.path, row.files) != (path, files):
            row.path, row.files = path, files
            row.revision += 1


@event.listens_for(Session, 'after_flush_postexec')
@event.listens_for(Session, 'after_rollback')
def clear_contract_cache(db, *args):
    db.info.pop('contract_reads', None)
    for project in db.info.pop('pending_contract_projects', []):
        project.__dict__.pop('_pending_contract', None)
