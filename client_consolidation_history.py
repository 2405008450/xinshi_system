"""保留客户梳理时的编号、姓名与归属快照，不随客户改名或删除而改变。"""
from uuid import uuid4

from sqlalchemy import Column, DateTime, Index, JSON, String, Uuid, cast, func, inspect, literal, or_
from sqlalchemy.dialects.postgresql import JSONB

from annotation_progress_time import business_datetime, business_now
from client_name_history import ClientNameHistory
from models import Base


class ClientConsolidationHistory(Base):
    __tablename__ = 'client_consolidation_history'
    id = Column(Uuid, primary_key=True, default=uuid4)
    target_id = Column(Uuid, nullable=False)
    target_code = Column(String(50), nullable=False)
    target_name = Column(String(255), nullable=False)
    source_ids = Column(JSON().with_variant(JSONB(), 'postgresql'), nullable=False)
    sources = Column(JSON, nullable=False)
    changes = Column(JSON, nullable=False)
    actor_id = Column(Uuid, nullable=False)
    actor_name = Column(String(255), nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=business_now)
    __table_args__ = (
        Index('ix_client_consolidation_target_time', 'target_id', 'occurred_at'),
        Index('ix_client_consolidation_sources', 'source_ids', postgresql_using='gin'),
    )


def client_history_query(db, client_id):
    model = ClientConsolidationHistory
    if db.get_bind().dialect.name == 'postgresql':
        source = cast(model.source_ids, JSONB).contains([str(client_id)])
    else:
        ids = func.json_each(model.source_ids).table_valued('value')
        source = db.query(ids.c.value).filter(ids.c.value == str(client_id)).exists()
    return db.query(model).filter(or_(model.target_id == client_id, source))


def history_page(db, client_id, page, page_size):
    model = ClientConsolidationHistory
    query = client_history_query(db, client_id)
    # 早期整户合并只在名称记录中保存了客户编号和订单号。按原始时间展示，不回填或虚构资料明细。
    timeline = query.with_entities(model.id.label('id'), model.occurred_at.label('at'), literal(False).label('legacy'))
    old = ClientNameHistory
    if inspect(db.connection()).has_table(old.__tablename__):
        timeline = timeline.union_all(db.query(old.id, old.occurred_at, literal(True)).filter(
            old.client_id == client_id, old.operation == 'merge'))
    timeline = timeline.subquery()
    total = db.query(func.count()).select_from(timeline).scalar()
    page_rows = db.query(timeline).order_by(timeline.c.at.desc(), timeline.c.id.desc()).offset(
        (page - 1) * page_size).limit(page_size).all()
    ids = [row.id for row in page_rows if not row.legacy]
    previous = [row.id for row in page_rows if row.legacy]
    visible = db.info.get('client_contacts_visible', False)
    results = {}
    if ids:
        for r in query.filter(model.id.in_(ids)):
            results[r.id] = dict(id=str(r.id), occurred_at=business_datetime(r.occurred_at).isoformat(),
                                 actor_name=r.actor_name, target_code=r.target_code, target_name=r.target_name,
                                 sources=r.sources, changes=[public_change(item, visible) for item in r.changes])
    if previous:
        for r in db.query(old).filter(old.id.in_(previous)):
            before, after = r.before_names, r.after_names
            code = before.get('client_code', '')
            changes = [dict(section='历史整户合并', label='客户编号', source_code=code,
                            before=code, after=r.client_code)]
            changes.extend(dict(section='关联项目', label=order, source_code=code, before=code,
                                after=r.client_code) for order in after.get('orders', []))
            results[r.id] = dict(id=str(r.id), occurred_at=business_datetime(r.occurred_at).isoformat(),
                                 actor_name=r.actor_name, target_code=r.client_code,
                                 target_name=after.get('client_name', ''),
                                 sources=[dict(client_code=code, client_name=before.get('client_name', ''))],
                                 changes=changes)
    return {'total': total, 'items': [results[row.id] for row in page_rows]}


def public_change(item, visible):
    # 联系方式嵌在独立的 contact_details 中，以便系统修改记录也能沿用部门脱敏。
    values = {key: item[key] for key in ('section', 'label', 'source_code', 'before', 'after')}
    if visible and 'contact_details' in item:
        values.update(item['contact_details'])
    return values
