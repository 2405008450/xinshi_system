"""按公司主体保存对账单 Logo；不改变账户或印章表结构。"""
from sqlalchemy import Column,String,Text,Integer,Uuid,DateTime,ForeignKey,inspect
from fastapi import HTTPException
from models import Base
from annotation_progress_time import business_now


class StatementBranding(Base):
    __tablename__='customer_statement_branding'
    subject_key=Column(String(30),primary_key=True)
    logo_image=Column(Text,nullable=True)
    revision=Column(Integer,nullable=False,default=0)
    updated_by=Column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    updated_at=Column(DateTime(timezone=True),nullable=False,default=business_now)


def read(db,subject_key):
    ready=db is not None and inspect(db.connection()).has_table(StatementBranding.__tablename__)
    row=db.get(StatementBranding,subject_key) if ready else None
    return dict(logo_image=row.logo_image if row else None,logo_revision=row.revision if row else 0,logo_settings_available=bool(ready))


def write(db,subject_key,image,revision,user):
    if not inspect(db.connection()).has_table(StatementBranding.__tablename__):raise HTTPException(503,'对账单Logo设置尚未初始化')
    from customer_statements import clean_stamp
    try:clean=clean_stamp(image)
    except HTTPException:raise HTTPException(422,'Logo请上传不超过2MB的PNG、JPG或WebP图片，建议使用透明底PNG')
    row=db.query(StatementBranding).filter_by(subject_key=subject_key).with_for_update().populate_existing().first()
    if revision!=(row.revision if row else 0):raise HTTPException(409,'Logo已更新，请重新打开设置后编辑')
    if row is None:row=StatementBranding(subject_key=subject_key,revision=0);db.add(row)
    row.logo_image=clean;row.revision+=1;row.updated_by=user.id;row.updated_at=business_now()
