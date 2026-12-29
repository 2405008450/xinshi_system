from uuid import UUID
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException,Query
from sqlalchemy.exc import IntegrityError
from database import get_db
from models import TranslationProject
from routers.auth import require_any_permission
import translation_payment_service as payments
import translation_settlement_number as settlement_numbers

router=APIRouter(prefix='/translation-payments',tags=['笔译付款情况'])


def project(db, project_id, lock=False):
    query=db.query(TranslationProject).filter(TranslationProject.id==project_id,TranslationProject.annotation_migrated_at.is_(None))
    row=(query.with_for_update() if lock else query).first()
    if row is None:raise HTTPException(404,'项目不存在')
    return row


@router.get('/transfer/projects')
def transfer_projects(module: Literal['translation', 'interpretation', 'annotation', 'recruitment','development'],
                      keyword: str = Query('', max_length=300), offset: int = Query(0, ge=0),
                      db=Depends(get_db), actor=Depends(require_any_permission(
                          'projects:read', 'projects:write', 'finance:read', 'finance:write'))):
    from sqlalchemy import String, cast
    from models import Client
    from incoming_payments import project_models
    from annotation_progress_time import business_datetime
    from search_matching import keyword_any

    model = project_models()[module]
    stamp = model.customer_reception_time if module == 'translation' else model.customer_confirmation_time
    query = db.query(model.id, model.order_no, Client.client_name, model.project_name, stamp).select_from(
        model).outerjoin(Client, Client.id == model.client_id)
    if module == 'translation':
        query = query.filter(model.annotation_migrated_at.is_(None))
    fields = (Client.client_name, Client.client_short_name, model.order_no, model.project_name, cast(stamp, String))
    rows = query.filter(keyword_any(fields, keyword)).order_by(
        stamp.desc().nullslast(), model.id).offset(offset).limit(21).all()
    return dict(has_more=len(rows) > 20, items=[
        dict(module=module, project_id=str(key), order_no=number, client_name=client or '',
             project_name=name or '', received_at=business_datetime(at).isoformat() if at else None)
        for key, number, client, name, at in rows[:20]])


@router.get('/{project_id}')
def read(project_id:UUID,db=Depends(get_db),actor=Depends(require_any_permission('projects:read','finance:read'))):
    return payments.read(db,project(db,project_id))


@router.put('/{project_id}')
def write(project_id:UUID,payload:payments.PaymentWrite,db=Depends(get_db),actor=Depends(require_any_permission('projects:write','finance:write'))):
    row=project(db,project_id,True)
    try:
        result=payments.save(db,row,payload.payments,payload.version,actor.id,payload.confirmation)
        db.commit()
        return result
    except IntegrityError:
        db.rollback();raise HTTPException(409,'付款记录发生冲突，请重新打开后编辑')
    except Exception:
        db.rollback();raise


@router.get('/{project_id}/confirmation-history')
def confirmation_history(project_id:UUID,page:int=Query(1,ge=1),db=Depends(get_db),actor=Depends(require_any_permission('projects:read','finance:read')), page_size: Annotated[int, Query(ge=1, le=100)] = 10):
    project(db,project_id)
    return payments.confirmations.history(db,project_id,page,page_size)


@router.get('/{project_id}/totals')
def totals(project_id:UUID,db=Depends(get_db),actor=Depends(require_any_permission('projects:read','finance:read'))):
    project(db,project_id)
    return payments.confirmations.project_totals(db,project_id)


@router.get('/{project_id}/settlement-numbers')
def numbered_payments(project_id:UUID,db=Depends(get_db),actor=Depends(require_any_permission('projects:read','finance:read'))):
    project(db,project_id)
    from annotation_progress_time import business_datetime
    return {'ready':settlement_numbers.ready(db),'items':[
        {'payment_key':entry.payment_key,'number':entry.number,'issued_at':business_datetime(entry.issued_at).isoformat()}
        for entry in sorted(settlement_numbers.records(db,project_id).values(),key=lambda row:(row.date_code,row.sequence,row.installment or 0))
    ]}


@router.get('/{project_id}/settlement-numbers/{number}')
def numbered_payment_history(project_id:UUID,number:str,db=Depends(get_db),
                             actor=Depends(require_any_permission('projects:read','finance:read'))):
    project(db,project_id)
    entry=next((item for item in settlement_numbers.records(db,project_id).values() if item.number==number),None)
    if entry is None:
        raise HTTPException(404,'结算编号不存在')
    return settlement_numbers.history(db,project_id,entry)
