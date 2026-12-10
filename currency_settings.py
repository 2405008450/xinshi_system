"""全局人民币折算汇率与不可覆盖的修改记录。"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import Column, Integer, String, JSON, DateTime, Uuid, CheckConstraint, inspect, text
from models import Base
from database import get_db
from chat_time import now, api_time
from routers.auth import get_current_user, require_permission

SOURCE='https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do?COLLCC=1275801109'
BOC_SOURCE='https://www.boc.cn/sourcedb/whpj/'
# 2026-12-06为周日，采用当日可查的最新已公布数据，单位统一为1外币兑人民币。
DEFAULT_RATES={code:dict(name=name,rate=rate,reference_date='2026-12-04',source=source,manual=False)
 for code,name,rate,source in [
 ('CNY','人民币','1',SOURCE),('USD','美元','6.7050',SOURCE),('EUR','欧元','7.2255',SOURCE),
 ('HKD','港币','0.85596',SOURCE),('GBP','英镑','8.6661',SOURCE),('JPY','日元','0.0416',SOURCE),
 ('KRW','韩元','0.00506355',SOURCE),('AUD','澳元','4.4241',SOURCE),('CAD','加元','4.6815',SOURCE),
 ('SGD','新加坡元','5.1625',SOURCE),('NZD','新西兰元','3.6010',SOURCE),('CHF','瑞士法郎','7.8431',SOURCE),
 ('BRL','巴西雷亚尔','1.1752',BOC_SOURCE),('IDR','印尼盾','0.000362',BOC_SOURCE)]}
for code in ('BRL','IDR'):DEFAULT_RATES[code]['reference_date']='2026-12-06'

class CurrencyRateSettings(Base):
    __tablename__='currency_rate_settings'
    __table_args__=(CheckConstraint('id = 1',name='ck_currency_rate_settings_singleton'),)
    id=Column(Integer,primary_key=True)
    rates=Column(JSON,nullable=False)
    revision=Column(Integer,nullable=False)
    updated_at=Column(DateTime(timezone=True),nullable=False)
    updated_by=Column(Uuid,nullable=True)
    updated_by_name=Column(String(255),nullable=False)

class CurrencyRateAudit(Base):
    __tablename__='currency_rate_audit'
    id=Column(Uuid,primary_key=True,default=uuid4)
    revision=Column(Integer,nullable=False,unique=True)
    changes=Column(JSON,nullable=False)
    reason=Column(String(500),nullable=False)
    actor_id=Column(Uuid,nullable=True)
    actor_name=Column(String(255),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,index=True)

class RateWrite(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision:int=Field(ge=0)
    rates:dict[str,str]=Field(min_length=1,max_length=150)
    reason:str=Field(min_length=1,max_length=500)

def ready(db):
    return all(inspect(db.connection()).has_table(model.__tablename__) for model in (CurrencyRateSettings,CurrencyRateAudit))

def snapshot(db):
    row=db.get(CurrencyRateSettings,1) if ready(db) else None
    return dict(rates=deepcopy(row.rates if row else DEFAULT_RATES),revision=row.revision if row else 0,
                updated_at=api_time(row.updated_at) if row else None,updated_by_name=row.updated_by_name if row else '系统参考初值',ready=ready(db))

def save(db,actor,payload):
    if not ready(db):raise HTTPException(503,'汇率设置尚未初始化')
    if not payload.reason.strip():raise HTTPException(422,'请填写修改原因')
    cleaned={}
    for code,value in payload.rates.items():
        if len(code)!=3 or not code.isascii() or not code.isalpha() or code!=code.upper():raise HTTPException(422,'货币代码须为3位大写英文字母')
        try:rate=Decimal(value)
        except InvalidOperation:raise HTTPException(422,'请填写有效汇率')
        if not rate.is_finite() or rate<=0 or rate>1000000 or rate.as_tuple().exponent < -8:raise HTTPException(422,'汇率须大于0、最多8位小数')
        if code=='CNY' and rate!=1:raise HTTPException(422,'人民币汇率固定为1')
        cleaned[code]=format(rate,'f')
    if db.get_bind().dialect.name=='postgresql':db.execute(text('SELECT pg_advisory_xact_lock(261206001)'))
    row=db.query(CurrencyRateSettings).filter_by(id=1).with_for_update().first()
    if (row.revision if row else 0)!=payload.revision:raise HTTPException(409,'汇率已被其他人更新，请刷新后再修改')
    before=deepcopy(row.rates if row else DEFAULT_RATES);after=deepcopy(before);changes=[];at=now()
    for code,value in cleaned.items():
        previous=before.get(code)
        if previous and Decimal(previous['rate'])==Decimal(value):continue
        after[code]=dict(name=previous['name'] if previous else code,rate=value,reference_date=at.date().isoformat(),source='人工设置',manual=True)
        changes.append(dict(currency=code,before=previous,after=after[code]))
    if not changes:return snapshot(db)
    if row is None:row=CurrencyRateSettings(id=1,revision=0);db.add(row)
    row.rates=after;row.revision+=1;row.updated_at=at;row.updated_by=actor.id;row.updated_by_name=actor.full_name or actor.username
    db.add(CurrencyRateAudit(revision=row.revision,changes=changes,reason=payload.reason.strip(),actor_id=actor.id,actor_name=row.updated_by_name,created_at=at))
    db.commit()
    return snapshot(db)

def convert_to_cny(amounts,rates):
    """整组金额原子折算；缺失汇率不能得到貌似完整的部分合计。"""
    missing=sorted(code for code in amounts if code!='CNY' and not rates.get(code,{}).get('rate'))
    if missing:raise ValueError('缺少人民币汇率：'+'、'.join(missing))
    return sum((Decimal(str(value))*Decimal('1' if code=='CNY' else str(rates[code]['rate'])) for code,value in amounts.items()),Decimal(0))


def converted_amounts(orders,basis,rates):
    total=Decimal(0);complete_total=Decimal(0);complete_count=0;priced_count=0;missing=set()
    for order in orders:
        amounts=order.get('amounts_'+basis) or {};amount=Decimal(0);unknown=set()
        for code,value in amounts.items():
            try:amount+=convert_to_cny({code:value},rates)
            except ValueError:unknown.add(code)
        missing.update(unknown)
        if amounts:priced_count+=1
        total+=amount
        if amounts and not unknown and order.get('amount_complete_'+basis):complete_total+=amount;complete_count+=1
    return dict(currency='CNY',total_amount=None if missing or not priced_count else str(total),
                average_amount=str(complete_total/complete_count) if complete_count and not missing else None,
                complete_order_count=complete_count,missing_currencies=sorted(missing))

def attach_statistics(result,db):
    settings=snapshot(db);result['exchange_rates']=settings
    for key in ('customers','periods'):
        for row in result.get(key,[]):
            for basis in ('incl_tax','excl_tax'):row['converted_'+basis]=converted_amounts(row.get('orders',[]),basis,settings['rates'])
    orders=[order for row in result.get('periods',[]) for order in row.get('orders',[])]
    for basis,row in result.get('tax_summaries',{}).items():row['converted_'+basis]=converted_amounts(orders,basis,settings['rates'])

router=APIRouter(prefix='/currency-rates',tags=['人民币汇率'],dependencies=[Depends(get_current_user)])
@router.get('')
def read(db=Depends(get_db)):
    return snapshot(db)

@router.put('',dependencies=[Depends(require_permission('finance:write'))])
def write(payload:RateWrite,db=Depends(get_db),actor=Depends(get_current_user)):
    return save(db,actor,payload)

@router.get('/history')
def history(page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=50),db=Depends(get_db)):
    if not ready(db):return dict(items=[],total=0)
    query=db.query(CurrencyRateAudit)
    return dict(total=query.count(),items=[dict(id=str(row.id),revision=row.revision,changes=row.changes,reason=row.reason,
        actor_id=str(row.actor_id) if row.actor_id else None,actor_name=row.actor_name,created_at=api_time(row.created_at))
        for row in query.order_by(CurrencyRateAudit.revision.desc()).offset((page-1)*limit).limit(limit)])
