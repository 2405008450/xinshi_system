"""单价项目子类型附加信息；独立附表，不改变已有业务表结构。"""
from copy import deepcopy
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import Column, String, Uuid, JSON, DateTime, event, inspect
from sqlalchemy.orm import Session, object_session, attributes
from annotation_progress_time import business_now

RECRUITMENT_SUBTYPES = ('全职外派', '兼职猎头', '全职猎头')




def ready(db):
    if 'pricing_scope_metadata_ready' not in db.info:
        db.info['pricing_scope_metadata_ready'] = inspect(db.connection()).has_table(PricingScopeMetadata.__tablename__)
    return db.info['pricing_scope_metadata_ready']


def read_many(db, kind, ids):
    ids = {uid for uid in ids if uid}
    cache = db.info.setdefault('pricing_scope_metadata_reads', {})
    missing = {uid for uid in ids if (kind, uid) not in cache}
    if missing:
        cache.update({(kind, uid): {} for uid in missing})
        if ready(db):
            with db.no_autoflush:
                for row in db.query(PricingScopeMetadata).filter(PricingScopeMetadata.kind == kind, PricingScopeMetadata.entity_id.in_(missing)):
                    cache[kind, row.entity_id] = row.payload
    return {uid: deepcopy(cache[kind, uid]) for uid in ids}


def write(db, kind, uid, payload, *, rows=None):
    if not ready(db):
        if any(payload.values()):
            raise HTTPException(503, '单价关联信息附表尚未初始化')
        return
    row = rows.get(uid) if rows is not None else next((candidate for candidate in db.new
                if isinstance(candidate, PricingScopeMetadata)
                and candidate.kind == kind and candidate.entity_id == uid), None)
    if rows is None and row is None:
        row = db.get(PricingScopeMetadata, (kind, uid))
    if row is None:
        if not any(payload.values()):return
        row = PricingScopeMetadata(kind=kind, entity_id=uid, payload=deepcopy(payload))
        db.add(row)
        if rows is not None:
            rows[uid] = row
    elif row.payload != payload:
        row.payload = deepcopy(payload)
        row.updated_at = business_now()
    db.info.setdefault('pricing_scope_metadata_reads', {})[kind, uid] = deepcopy(payload)


def subtype_property(kind):
    def get(entity):
        if '_pending_pricing_subtype' in entity.__dict__:
            return entity.__dict__['_pending_pricing_subtype']
        db = object_session(entity)
        if not db or not entity.id:return None
        ids = {item.id for item in db.identity_map.values() if isinstance(item, type(entity)) and item.id}
        return read_many(db, kind, ids)[entity.id].get('project_subtype')
    def set_(entity, value):
        value = str(value or '').strip() or None
        if kind == 'recruitment_project' and value and value not in RECRUITMENT_SUBTYPES:
            raise ValueError('请选择有效的招聘项目子类型')
        entity.__dict__.update(_pending_pricing_subtype=value, _pricing_subtype_kind=kind)
        if inspect(entity).persistent:attributes.flag_dirty(entity)
    return property(get, set_)


from models import Base

class PricingScopeMetadata(Base):
    __tablename__ = 'pricing_scope_metadata'
    kind = Column(String(40), primary_key=True)
    entity_id = Column(Uuid, primary_key=True)
    payload = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now)



@event.listens_for(Session, 'before_flush')
def save_pending(db, *_):
    for entity in list(db.new) + list(db.dirty):
        if '_pending_pricing_subtype' not in entity.__dict__ or entity in db.deleted:continue
        if not entity.id:entity.id = uuid4()
        write(db, entity.__dict__['_pricing_subtype_kind'], entity.id, {'project_subtype': entity.__dict__['_pending_pricing_subtype']})


@event.listens_for(Session, 'after_flush_postexec')
@event.listens_for(Session, 'after_rollback')
def clear(db, *_):
    db.info.pop('pricing_scope_metadata_reads', None)
    for entity in db.identity_map.values():
        entity.__dict__.pop('_pending_pricing_subtype', None)
        entity.__dict__.pop('_pricing_subtype_kind', None)
