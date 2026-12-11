"""One acquisition source per client: linked consultation first, manual fallback only."""
from sqlalchemy import Column, DateTime, ForeignKey, String, Uuid, inspect, func
from fastapi import HTTPException
from models import Base, Consultation
from annotation_progress_time import business_now


class ClientAcquisitionSource(Base):
    __tablename__ = 'client_acquisition_source'
    client_id = Column(Uuid, ForeignKey('client.id', ondelete='CASCADE'), primary_key=True)
    manual_source = Column(String(500), nullable=False)
    updated_by = Column(Uuid)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now)


def consultation_source(db, client_id):
    from client_operator import ClientOperator
    if inspect(db.connection()).has_table('client_operator'):
        original = db.get(ClientOperator, client_id)
        if original and original.consultation_id:
            row = db.get(Consultation, original.consultation_id)
            if row and row.client_id == client_id and (row.client_source or '').strip():
                return row
    return db.query(Consultation).filter(Consultation.client_id == client_id,
        Consultation.client_source.is_not(None), func.trim(Consultation.client_source) != '').order_by(
        Consultation.consultation_time.asc().nullslast(), Consultation.created_at.asc().nullslast(), Consultation.id).first()


def resolve(db, client_id):
    consultation = consultation_source(db, client_id)
    if consultation:
        return dict(client_source=consultation.client_source.strip(), client_source_origin='consultation',
                    client_source_consultation_code=consultation.consultation_code)
    row = db.get(ClientAcquisitionSource, client_id) if inspect(db.connection()).has_table('client_acquisition_source') else None
    return dict(client_source=row.manual_source if row else '', client_source_origin='manual', client_source_consultation_code=None)


def attach(db, client):
    for key, value in resolve(db, client.id).items():
        setattr(client, key, value)


def save_manual(db, client_id, value, actor_id=None):
    value = (value or '').strip()
    current = resolve(db, client_id)
    if current['client_source_origin'] == 'consultation':
        if value and value != current['client_source']:
            raise HTTPException(409, '客户来源已由新咨询提供，请重新打开客户档案核对')
        return
    if not value and not inspect(db.connection()).has_table('client_acquisition_source'):
        return
    row = db.get(ClientAcquisitionSource, client_id)
    if not value:
        if row:
            db.delete(row)
    elif row is None:
        db.add(ClientAcquisitionSource(client_id=client_id, manual_source=value, updated_by=actor_id, updated_at=business_now()))
    elif row.manual_source != value:
        row.manual_source, row.updated_by, row.updated_at = value, actor_id, business_now()
