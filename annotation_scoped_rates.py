"""按项目子类型、语种、币种和单位保存标注参考价；复用客户财务 JSON，不迁移既有表。"""
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace
from uuid import UUID,uuid4
from fastapi import HTTPException
from annotation_progress_time import business_now

KEY='_annotation_scoped_reference_rates'

from sqlalchemy import event
from sqlalchemy.orm import Session
@event.listens_for(Session,'after_commit')
@event.listens_for(Session,'after_rollback')
def clear_cache(session):
    session.info.pop('annotation_scoped_rate_cache',None)

def scope_key(value):
    return tuple(str(value.get(key) or '') for key in ('project_type','source_language_id','target_language_id','currency','unit'))

def state(db,client_id):
    import interpretation_customer_finance as oral
    cache=db.info.setdefault('annotation_scoped_rate_cache',{})
    if client_id not in cache:
        row=oral.record(db,'client',client_id)
        cache[client_id]=deepcopy((row.payload if row else {}).get(KEY,{}) or {})
    return deepcopy(cache[client_id])

def rows(db,client_id):
    from customer_annotation_rates import CustomerAnnotationRate
    overrides=state(db,client_id)
    return merge_rows(client_id,db.query(CustomerAnnotationRate).filter_by(client_id=client_id).all(),overrides)


def merge_rows(client_id, base, overrides):
    result=[row for row in base if str(row.id) not in overrides]
    for value in overrides.values():
        if value.get('deleted'):continue
        data=deepcopy(value)
        data['id']=UUID(data['id']);data['client_id']=client_id
        data['updated_at']=datetime.fromisoformat(data['updated_at'])
        result.append(SimpleNamespace(**data))
    return result

def language_fields(db,row):
    from interpretation_models import InterpretationLanguage
    source=getattr(row,'source_language_id',None);target=getattr(row,'target_language_id',None)
    cache=db.info.setdefault('annotation_rate_language_labels',{})
    missing={UUID(str(uid)) for uid in (source,target) if uid and str(uid) not in cache}
    if missing:cache.update({str(uid):label for uid,label in db.query(InterpretationLanguage.id,InterpretationLanguage.label).filter(InterpretationLanguage.id.in_(missing))})
    labels=[cache.get(str(uid),'') for uid in (source,target) if uid]
    return dict(source_language_id=str(source) if source else None,target_language_id=str(target) if target else None,language_display='→'.join(labels) if labels else '未限定语种（历史参考价）')

def save(db,user,client_id,values,rate_id=None,revision=None,delete=False):
    import interpretation_customer_finance as oral
    from customer_finance_sync import store_oral
    from customer_annotation_rates import RateInput,ensure_client
    from tax_prices import reference_tax_prices
    ensure_client(db,client_id,lock=True)
    stored=db.query(oral.InterpretationCustomerFinance).filter_by(client_id=client_id).with_for_update().populate_existing().first()
    payload=deepcopy(stored.payload if stored else {})
    db.info.setdefault('annotation_scoped_rate_cache',{}).pop(client_id,None)
    all_rows=rows(db,client_id)
    previous=next((row for row in all_rows if str(row.id)==str(rate_id)),None) if rate_id else None
    if rate_id and not previous:raise HTTPException(404,'客户单价不存在')
    if previous and previous.revision!=revision:raise HTTPException(409,'客户单价已被其他人修改，请刷新后重试')
    if delete:value=dict(id=str(rate_id),deleted=True)
    else:
        value=RateInput.model_validate(values).model_dump(mode='json')
        value['tax_prices']=reference_tax_prices(value.get('tax_prices'))
        if value['target_language_id'] and not value['source_language_id']:raise HTTPException(422,'请先选择源语种')
        from interpretation_models import InterpretationLanguage
        ids={UUID(uid) for uid in (value['source_language_id'],value['target_language_id']) if uid}
        if len(db.query(InterpretationLanguage.id).filter(InterpretationLanguage.id.in_(ids)).all())!=len(ids):raise HTTPException(422,'关联语种不存在，请重新选择')
        for row in all_rows:
            if previous and row.id==previous.id:continue
            other={key:getattr(row,key,None) for key in ('project_type','source_language_id','target_language_id','currency','unit')}
            if scope_key(other)==scope_key(value):raise HTTPException(409,'该项目子类型、语种、币种和单位的参考价已存在')
        value.update(id=str(previous.id if previous else uuid4()),revision=previous.revision+1 if previous else 1,updated_at=business_now().isoformat(),updated_by=str(user.id))
    payload.setdefault(KEY,{})[value['id']]=value
    store_oral(db,user,'client',client_id,payload,stored)
    db.info.setdefault('annotation_scoped_rate_cache',{})[client_id]=deepcopy(payload[KEY])
    return value
