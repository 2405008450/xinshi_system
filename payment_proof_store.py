"""按业务截图存储由后端视觉服务直接返回的水单，不接收前端提交的识别结果。"""
from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Uuid, inspect
from models import Base
from editor_screenshot_models import EditorScreenshot
from chat_time import api_time, now
from payment_proof_qwen import correct_receiver


class PaymentProofRead(Base):
    __tablename__ = "finance_payment_proof_read"
    image_id = Column(Uuid, ForeignKey("editor_screenshot.id", ondelete="CASCADE"), primary_key=True)
    blob_sha256 = Column(String(64), nullable=False)
    document = Column(JSON, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=False, default=now)
    read_by = Column(Uuid, ForeignKey("app_user.id"), nullable=False)


TABLES = [PaymentProofRead.__table__]


def available(db):
    return db is not None and hasattr(db, "connection") and inspect(db.connection()).has_table(PaymentProofRead.__tablename__)


def save_read(db, image_id, digest, document, user_id, *, duration_ms=None, error=None, attempts=None):
    from fastapi import HTTPException
    image = db.query(EditorScreenshot).filter_by(id=image_id, blob_sha256=digest,
        retention_kind="business").with_for_update().first()
    if not image:
        raise HTTPException(409, "截图已改变，请重新读取")
    stamp = now()
    metadata = dict(at=stamp.isoformat(), duration_ms=duration_ms, error=error)
    if attempts:
        metadata["attempts"] = attempts
    if error:
        previous = db.query(PaymentProofRead).filter_by(image_id=image_id,blob_sha256=digest).first()
        document = dict(previous.document) if previous else {}
        if 'transactions' in document:
            metadata['previous_at'] = document.get('_extraction',{}).get('previous_at') or api_time(previous.read_at).isoformat()
    db.merge(PaymentProofRead(image_id=image_id, blob_sha256=digest, document={**document,'_extraction':metadata},
                              read_by=user_id, read_at=stamp))
    db.commit()
    return metadata


def saved_read(db, image_id):
    record = db.query(PaymentProofRead).join(EditorScreenshot, EditorScreenshot.id==PaymentProofRead.image_id).filter(
        PaymentProofRead.image_id==image_id, EditorScreenshot.retention_kind=="business",
        EditorScreenshot.blob_sha256==PaymentProofRead.blob_sha256).first()
    if not record:
        return None
    document = dict(record.document)
    metadata = document.pop('_extraction',None) or dict(at=api_time(record.read_at).isoformat())
    return dict(correct_receiver(document),extraction=metadata)


def documents(db, ids, *, with_digest=False):
    if not ids:
        return {}
    return {str(uid): {**{k:v for k,v in correct_receiver(doc).items() if k!='_extraction'},
                       **({'_digest':digest} if with_digest else {})}
            for uid,doc,digest in db.query(PaymentProofRead.image_id, PaymentProofRead.document, PaymentProofRead.blob_sha256)
            .join(EditorScreenshot, EditorScreenshot.id==PaymentProofRead.image_id)
            .filter(PaymentProofRead.image_id.in_(ids), EditorScreenshot.retention_kind=="business",
                    EditorScreenshot.blob_sha256==PaymentProofRead.blob_sha256)
            if 'transactions' in doc or not doc.get('_extraction',{}).get('error')}
