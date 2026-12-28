"""真实渠道仅通过服务端注册。没有模拟付款 HTTP 接口。"""
from base64 import b64encode
from io import BytesIO
from os import getenv
from typing import Literal, Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import desc
from starlette.concurrency import run_in_threadpool

from database import get_db
from routers.auth import require_any_permission, require_super_admin
from routers import alipay_sandbox
from chat_time import api_time, now
import payment_center as core
import wechat_native
from payment_center import Order, Event

router = APIRouter(prefix='/pay', tags=['支付中心'])
router.include_router(alipay_sandbox.router)
write = require_any_permission('finance:write')
read = require_any_permission('finance:read','finance:write')
Module = Literal['translation','interpretation','annotation','recruitment']


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Create(Strict):
    module: Module | None = None
    project: UUID | None = None
    stage: Literal['full','deposit','final']
    cents: int = Field(strict=True, gt=0, le=999999999)
    hours: int = Field(default=24, ge=1, le=168)
    note: str = Field(default='', max_length=200)


class Verified(Strict):
    kind: Literal['payment','refund','refund_closed','refund_abnormal']
    number: str
    serial: str = Field(min_length=1, max_length=128)
    cents: int = Field(strict=True, gt=0)
    currency: Literal['CNY']
    paid: AwareDatetime | None
    original: str | None = None
    refund: str | None = None

    @model_validator(mode='after')
    def check_success_time(self):
        if self.kind in ('payment','refund') and self.paid is None:
            raise ValueError('成功交易缺少渠道时间')
        return self


class Channel(Protocol):
    merchant: str
    label: str
    def checkout(self, number, cents, expires) -> str: ...
    def verify(self, headers, body: bytes) -> Verified: ...
    def acknowledge(self) -> Response: ...
    def refund(self, number, serial, request_id, cents) -> dict | None: ...


channels: dict[str, Channel] = {}
wechat = wechat_native.configured()
if wechat:
    channels['wechat'] = wechat


def gateway(name, merchant=None):
    provider = channels.get(name)
    if not provider or (merchant and provider.merchant!=merchant):
        raise HTTPException(503,'支付渠道尚未开通或商户配置已变更')
    return provider


def database(db=Depends(get_db)):
    if not core.ready(db):
        raise HTTPException(503,'支付中心尚未初始化')
    return db


def link(order):
    origin = getenv('PAY_PUBLIC_ORIGIN','').rstrip('/')
    if origin.startswith('https://'):
        return origin+'/checkout.html#'+order.token
    return None


def summary(o):
    return dict(number=o.number, cents=o.cents, stage=o.stage, status=o.status,
                expires=api_time(o.expires))


def internal(o):
    return dict(**summary(o), created=api_time(o.created), project=o.target.get('orderNo'),
                client=o.target.get('clientName'), channel=o.channel, serial=o.serial,
                paid=api_time(o.paid), fee=o.fee, settlement=o.settlement, refund=o.refund,
                can_query_payment=o.state=='pending' and callable(getattr(channels.get(o.channel),'query_payment',None)),
                can_wechat=o.status=='pending' and o.channel in (None,'wechat') and 'wechat' in channels,
                can_query_refund=o.state in core.REFUND_STATES and callable(getattr(channels.get(o.channel),'query_refund',None)),
                link=link(o) if o.status=='pending' and channels else None)


@router.get('/orders')
def orders(response: Response, page:int=Query(1,ge=1), db=Depends(get_db), actor=Depends(read)):
    response.headers['Cache-Control']='no-store'
    enabled = core.ready(db)
    query = db.query(Order)
    rows = query.order_by(desc(Order.created),Order.number).offset((page-1)*20).limit(20).all() if enabled else []
    return dict(ready=enabled, public_ready=getenv('PAY_PUBLIC_ORIGIN','').startswith('https://'), channels=[p.label for p in channels.values()],
                total=query.count() if enabled else 0, items=[internal(o) for o in rows])


@router.get('/project/{module}/{project}')
def preview(module:Module, project:UUID, db=Depends(database), actor=Depends(write)):
    return core.project_target(db,actor,module,project)


@router.post('/orders')
def create(data:Create, db=Depends(database), actor=Depends(write)):
    if data.project and not data.module:
        raise HTTPException(422,'请指定项目类型')
    order = core.create(db, actor, data)
    result = internal(order)
    db.commit()
    return result


@router.get('/orders/{number}/events')
def events(number:str, db=Depends(database), actor=Depends(read)):
    return [dict(kind=e.kind, serial=e.serial, actor=e.actor, note=e.note, cents=e.cents,
                 created=api_time(e.created), channel=e.channel) for e in
            db.query(Event).filter_by(number=number).order_by(Event.created)]


@router.get('/orders/{number}/qr')
def qr(number:str, db=Depends(database), actor=Depends(read)):
    import qrcode
    o = db.get(Order,number)
    if not o or o.status!='pending' or not channels or not link(o):
        raise HTTPException(409,'付款链接不可用')
    stream = BytesIO()
    qrcode.make(link(o)).save(stream,format='PNG')
    return Response(stream.getvalue(),media_type='image/png',headers={'Cache-Control':'no-store'})


@router.post('/orders/{number}/payment-query')
def payment_query(number:str, db=Depends(database), actor=Depends(write)):
    order = db.get(Order, number)
    if not order or order.state!='pending':
        raise HTTPException(409,'订单已变更，请刷新')
    channel, merchant = order.channel, order.merchant
    query = getattr(gateway(channel,merchant),'query_payment',None)
    if not callable(query):
        raise HTTPException(409,'该渠道不支持主动查单')
    db.commit()
    result = query(number)
    if result is not None:
        event = Verified.model_validate(result)
        if event.kind!='payment' or event.number!=number:
            raise HTTPException(409,'查单结果与原订单不一致')
        core.apply_verified(db,channel,merchant,event)
        db.commit()
    db.refresh(order)
    return {'status':order.status}


@router.post('/orders/{number}/wechat-qr')
def wechat_qr(number:str, db=Depends(database), actor=Depends(write)):
    provider = gateway('wechat')
    order = core.locked(db,number)
    code = checkout(db,order,'wechat',provider)
    return Response(provider.png(code),media_type='image/png',headers={'Cache-Control':'no-store'})


@router.post('/orders/{number}/close')
def close(number:str, db=Depends(database), actor=Depends(write)):
    o = core.locked(db,number)
    if o.status!='pending' or o.channel:
        raise HTTPException(409,'只能关闭尚未调起渠道的待支付订单')
    o.state='closed'
    db.add(Event(number=number,kind='closed',actor=actor.id))
    db.commit()
    return {'status':'closed'}


@router.post('/orders/{number}/refund')
def refund(number:str, actor=Depends(require_super_admin), db=Depends(database)):
    o = core.locked(db,number)
    if o.state not in ('paid','refunding'):
        raise HTTPException(409,'当前状态无法退款')
    provider = gateway(o.channel,o.merchant)
    if o.project and db.query(Order).filter(Order.project==o.project, Order.created>o.created,
            ((Order.state=='pending') & (Order.expires>now())) |
            Order.state.in_(['paid',*core.REFUND_STATES,'review'])).first():
        raise HTTPException(409,'请先处理后续收款单')
    if not o.refund:
        o.refund='RF'+uuid4().hex
        o.state='refunding'
        db.add(Event(number=number,kind='refund_requested',actor=actor.id,cents=o.cents))
    args = (number,o.serial,o.refund,o.cents)
    channel, merchant = o.channel, o.merchant
    db.commit()
    result = provider.refund(*args)
    return refund_result(db, o, channel, merchant, args, result)


@router.post('/orders/{number}/refund-query')
def refund_query(number:str, db=Depends(database), actor=Depends(write)):
    order = db.get(Order, number)
    if not order or not order.refund or order.state not in (*core.REFUND_STATES,'refunded'):
        raise HTTPException(409,'没有可查询的退款')
    if order.state=='refunded':
        return {'status':'refunded'}
    channel, merchant, serial, request_id, amount = (
        order.channel, order.merchant, order.serial, order.refund, order.cents)
    query = getattr(gateway(channel,merchant),'query_refund',None)
    if not callable(query):
        raise HTTPException(503,'该渠道暂不支持主动查询退款')
    db.commit()  # 不跨渠道请求持有数据库连接或行锁。
    args = (number, serial, request_id, amount)
    return refund_result(db, order, channel, merchant, args, query(*args))


def refund_result(db, order, channel, merchant, args, result):
    if result is not None:
        event = Verified.model_validate(result)
        if event.kind=='payment' or (event.number,event.original,event.refund,event.cents)!=args:
            raise HTTPException(409,'退款结果与原申请不一致')
        core.apply_verified(db,channel,merchant,event)
        db.commit()
    db.refresh(order)
    return {'status':order.state}


class Settlement(Strict):
    serial: str = Field(min_length=1,max_length=128)
    net: int = Field(strict=True,ge=0)
    fee: int = Field(strict=True,ge=0)


@router.post('/orders/{number}/settle')
def settle(number:str, data:Settlement, db=Depends(database), actor=Depends(write)):
    o=core.locked(db,number)
    if o.state!='paid' or o.settlement or data.net+data.fee!=o.cents:
        raise HTTPException(409,'请核实订单状态、净额和手续费')
    o.fee, o.settlement = data.fee,data.serial
    db.add(Event(number=number,kind='settled',actor=actor.id,cents=data.net,note=data.serial))
    db.commit()
    return {'status':'settled'}


class Ticket(Strict):
    token:str=Field(min_length=43,max_length=43)


class Start(Ticket):
    channel:str


@router.post('/public/status')
def status(ticket:Ticket, response:Response, db=Depends(database)):
    response.headers['Cache-Control']='no-store'
    o=db.query(Order).filter_by(token=ticket.token).first()
    if not o:
        raise HTTPException(404,'链接无效')
    return dict(**summary(o),channels=[dict(key=k,label=v.label) for k,v in channels.items()
                if not o.channel or (k==o.channel and o.merchant==v.merchant)])


@router.post('/public/start')
def start(data:Start, response:Response, db=Depends(database)):
    provider=gateway(data.channel)
    o=db.query(Order).filter_by(token=data.token).with_for_update().first()
    url=checkout(db,o,data.channel,provider)
    response.headers['Cache-Control']='no-store'
    if data.channel=='wechat':
        return dict(qr=b64encode(provider.png(url)).decode('ascii'))
    return dict(url=url)


def checkout(db,o,channel,provider):
    if not o or o.status!='pending' or (o.channel and (o.channel,o.merchant)!=(channel,provider.merchant)):
        raise HTTPException(409,'订单状态或支付渠道已变更')
    if not core.project_unchanged(db, o):
        raise HTTPException(409,'项目应收已变化，请联系业务员核实后重新开单')
    first = not o.channel
    o.channel,o.merchant=channel,provider.merchant
    args=(o.number,o.cents,api_time(o.expires))
    attempt = uuid4()
    db.add(Event(id=attempt, number=o.number, kind='checkout', channel=channel, merchant=o.merchant))
    db.commit()
    try:
        return provider.checkout(*args)
    except wechat_native.CheckoutRejected:
        # 其他请求可能已拿到付款码。仅首次明确拒单且无并发尝试时解除绑定。
        current = core.locked(db,args[0])
        entry = db.get(Event,attempt)
        entry.kind='checkout_rejected'
        if (first and current.state=='pending' and current.channel==channel
                and current.merchant==provider.merchant and not db.query(Event).filter(
                    Event.number==args[0], Event.kind=='checkout', Event.id!=attempt).first()):
            current.channel=current.merchant=None
        db.commit()
        raise


@router.post('/notify/{channel}')
async def notify(channel:str, request:Request, db=Depends(database)):
    provider=gateway(channel)
    body=await request.body()
    def process():
        message=Verified.model_validate(provider.verify(request.headers,body))
        core.apply_verified(db,channel,provider.merchant,message)
        db.commit()
        return provider.acknowledge()
    return await run_in_threadpool(process)
