"""按业务截图存储由后端视觉服务直接返回的水单，不接收前端提交的识别结果。"""
from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Uuid, inspect
from models import Base
from editor_screenshot_models import EditorScreenshot
from chat_time import now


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


def save_read(db, image_id, digest, document, user_id):
    from fastapi import HTTPException
    image = db.query(EditorScreenshot).filter_by(id=image_id, blob_sha256=digest,
        retention_kind="business").with_for_update().first()
    if not image:
        raise HTTPException(409, "截图已改变，请重新读取")
    db.merge(PaymentProofRead(image_id=image_id, blob_sha256=digest, document=document,
                              read_by=user_id, read_at=now()))
    db.commit()


def documents(db, ids):
    if not ids:
        return {}
    return {str(uid): doc for uid,doc in db.query(PaymentProofRead.image_id, PaymentProofRead.document)
            .join(EditorScreenshot, EditorScreenshot.id==PaymentProofRead.image_id)
            .filter(PaymentProofRead.image_id.in_(ids), EditorScreenshot.retention_kind=="business",
                    EditorScreenshot.blob_sha256==PaymentProofRead.blob_sha256)}
