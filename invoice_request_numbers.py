"""Reserve daily IR numbers using existing transactional invoice settings rows."""
import re
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from annotation_progress_time import business_now,business_datetime


def reserve(db,actor,*,prefix='IR',commit=False,at=None):
    from invoice_workflow import InvoiceSettings
    if prefix not in ('IR','IV','RI'):raise HTTPException(422,'需求编号类型无效')
    day=business_datetime(at or business_now()).strftime('%y%m%d');key=prefix.lower()+'-sequence:'+day
    row=db.query(InvoiceSettings).filter_by(key=key).with_for_update().first()
    if row is None:
        try:
            with db.begin_nested():
                db.add(InvoiceSettings(key=key,user_ids=[],revision=0));db.flush()
        except IntegrityError:pass
        row=db.query(InvoiceSettings).filter_by(key=key).with_for_update().populate_existing().one()
    row.revision+=1
    number=f'{prefix}-{day}-{row.revision:03d}'
    db.add(InvoiceSettings(key=number,user_ids=[str(actor.id)] if actor.id else [],revision=1,updated_by=actor.id))
    db.flush()
    if commit:db.commit()
    return number


def consume(db,actor,number,request_id,*,prefix='IR'):
    from invoice_workflow import InvoiceSettings
    number=number or reserve(db,actor,prefix=prefix)
    if not re.fullmatch(prefix+r'-\d{6}-\d{3,}',number):raise HTTPException(422,'需求编号无效')
    row=db.query(InvoiceSettings).filter_by(key=number).with_for_update().populate_existing().first()
    if not row or row.updated_by!=actor.id:raise HTTPException(403,'开票需求编号不属于当前发送人')
    if row.revision!=1:raise HTTPException(409,'该开票需求编号已发送，请重新打开需求窗口')
    row.revision=2;row.user_ids=[str(actor.id),str(request_id)]
    return number
