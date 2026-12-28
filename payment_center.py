"""支付中心。独立元数据，常驻服务不得自动建表。"""
from datetime import timedelta
from decimal import Decimal
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, JSON, String, UniqueConstraint, Uuid, inspect
from sqlalchemy.orm import DeclarativeBase

from chat_time import api_time, now

REFUND_STATES = ('refunding', 'refund_closed', 'refund_abnormal')
REFUND_WARNINGS = {'refund_closed': '退款已关闭', 'refund_abnormal': '退款异常，请核实渠道账单'}


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = 'pay_order'
    number = Column(String(34), primary_key=True, default=lambda: 'XS'+uuid4().hex)
    token = Column(String(48), unique=True, nullable=False, default=lambda: token_urlsafe(32))
    creator = Column(Uuid, nullable=False)
    project = Column(Uuid, index=True)
    target = Column(JSON, nullable=False)
    stage = Column(String(16), nullable=False)
    cents = Column(BigInteger, nullable=False)
    state = Column(String(16), nullable=False, default='pending', index=True)
    created = Column(DateTime(timezone=True), nullable=False, default=now)
    expires = Column(DateTime(timezone=True), nullable=False)
    channel = Column(String(24))
    merchant = Column(String(100))
    serial = Column(String(128))
    paid = Column(DateTime(timezone=True))
    fee = Column(BigInteger)
    settlement = Column(String(128))
    refund = Column(String(34))

    @property
    def status(self):
        return 'expired' if self.state == 'pending' and api_time(self.expires) <= now() else self.state


class Event(Base):
    __tablename__ = 'pay_event'
    __table_args__ = (UniqueConstraint('channel','merchant','kind','serial'),)
    id = Column(Uuid, primary_key=True, default=uuid4)
    number = Column(ForeignKey('pay_order.number'), nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    channel = Column(String(24))
    merchant = Column(String(100))
    serial = Column(String(128))
    actor = Column(Uuid)
    cents = Column(BigInteger)
    note = Column(String(256))
    created = Column(DateTime(timezone=True), nullable=False, default=now)


def ready(db):
    schema = inspect(db.connection())
    return schema.has_table('pay_order') and schema.has_table('pay_event')


def money(cents):
    return format(Decimal(cents)/100, '.2f')


def project_target(db, actor, module, project):
    import incoming_payments as ledger
    model = ledger.project_models()[module]
    row = db.query(model).filter_by(id=project).first()
    if not row or not row.client_id:
        raise HTTPException(404, '项目或客户不存在')
    units = [u for u in ledger.candidates(db, actor, row.client_id, summary=True)
             if u['module']==module and str(project) in u['roots']]
    if len(units)!=1:
        raise HTTPException(409, '没有唯一的可用结算单元，请检查报价和结算方式')
    u = units[0]
    if (u['special'] or u['board'] or len(u['roots'])!=1 or u.get('missing_projects')
            or u['paymentMethod']!='individual' or u['full'] or u.get('dispatch_cycle')
            or len(u['balances'])!=1 or u['balances'][0]['currency']!='CNY'
            or Decimal(u['remaining'])<=0 or (u['paid'] and not Decimal(u['received']))):
        raise HTTPException(409, '仅支持应收明确、未结清的人民币单项目')
    return {k:u[k] for k in ('client','clientName','module','key','period','roots','orderNo',
                              'amount','remaining','received','label','date','created','id','paid','full')}


def create(db, actor, data):
    from incoming_payments import lock
    lock(db)
    target = {}
    if data.project:
        target = project_target(db, actor, data.module, data.project)
        active = db.query(Order).filter(Order.project==data.project)
        if active.filter(Order.state.in_([*REFUND_STATES,'review'])).first():
            raise HTTPException(409, '项目存在退款或待核实交易，请先处理')
        if active.filter(Order.state=='pending', Order.expires>now()).first():
            raise HTTPException(409, '项目已有待支付收款单，请先关闭原单')
        due = Decimal(target['remaining'])*100
        final = Decimal(target['received'])>0
        if (data.stage!=('final' if final else 'full') or data.cents!=due) and not (
                data.stage=='deposit' and not final and data.cents<due):
            raise HTTPException(422, '定金须低于应收，全款或尾款须与剩余应收一致')
    elif data.stage!='full' or data.module:
        raise HTTPException(422, '独立收款仅支持全款')
    order = Order(creator=actor.id, project=data.project, target=target, stage=data.stage,
                  cents=data.cents, expires=now()+timedelta(hours=data.hours))
    db.add(order)
    db.flush()
    db.add(Event(number=order.number, kind='created', actor=actor.id, note=data.note))
    return order


def locked(db, number):
    from incoming_payments import lock
    lock(db)
    order = db.query(Order).filter_by(number=number).populate_existing().with_for_update().first()
    if not order:
        raise HTTPException(404, '收款单不存在')
    return order


def inform(db, order, event, title):
    from models import AppNotification
    # app_notification.created_at 沿用进账核对的香港本地无时区字段。
    db.add(AppNotification(id=uuid4(), recipient_user_id=order.creator,
                           notification_type='payment_center', title=title,
                           content=f'收款单 {order.number} · ¥{money(event.cents)} · {event.note or title}',
                           created_at=now().replace(tzinfo=None), is_read=False))


def project_unchanged(db, order):
    from models import AppUser
    if not order.project:
        return True
    actor = db.get(AppUser, order.creator)
    if not actor or not actor.is_active:
        return False
    try:
        current = project_target(db, actor, order.target['module'], order.project)
    except HTTPException as exc:
        if exc.status_code not in (404,409,403):
            raise
        return False
    return all(current.get(k)==order.target[k] for k in ('key','client','amount','remaining','period'))


def apply_verified(db, channel, merchant, message):
    """仅接受渠道适配器验签、核对商户和币种后归一化的成功事件。"""
    order = locked(db, message.number)
    matches = (order.channel, order.merchant, order.cents)==(channel, merchant, message.cents)
    if message.kind != 'payment' and (
            not matches or not order.refund or message.refund!=order.refund or message.original!=order.serial):
        raise HTTPException(409, '退款与原交易不一致')
    existing = db.query(Event).filter_by(channel=channel, merchant=merchant, kind=message.kind,
                                        serial=message.serial).first()
    if existing:
        if existing.number!=order.number or existing.cents!=message.cents:
            raise HTTPException(409, '交易流水冲突')
        return
    event = Event(number=order.number, kind=message.kind, channel=channel, merchant=merchant,
                  serial=message.serial, cents=message.cents)
    db.add(event)
    if message.kind in REFUND_WARNINGS:
        # 迟到的异常通知不得覆盖已经核验的成功退款。
        if order.state=='refunded':
            event.note = '退款已成功，忽略迟到通知'
            return
        if order.state not in REFUND_STATES:
            raise HTTPException(409, '退款状态不一致')
        order.state = message.kind
        event.note = REFUND_WARNINGS[message.kind]
        inform(db, order, event, event.note)
        return
    if message.kind=='refund':
        if order.state not in REFUND_STATES:
            raise HTTPException(409, '退款与原交易不一致')
        order.state = 'refunded'
        inform(db, order, event, '原路退款成功')
        return
    if not matches or order.status!='pending':
        event.note = '金额、渠道或状态不符，请核查实际收款并处理重复支付'
        if order.state in ('pending','closed'):
            order.state = 'review'
        inform(db, order, event, '收款异常，请复核')
        return
    order.serial, order.paid = message.serial, api_time(message.paid)
    if not project_unchanged(db, order):
        order.state = 'review'
        event.note = '项目应收已变化，暂未登记'
        inform(db, order, event, '收款待核实')
        return
    order.state = 'paid'
    inform(db, order, event, '收款成功')


def entries(db, ids=None):
    """与截图进账共用财务视图，退款成功后撤销投影，保留交易日志。"""
    if not ready(db):
        return
    query = db.query(Order).filter(Order.project.isnot(None), Order.state.in_(['paid',*REFUND_STATES]))
    if ids is not None:
        query = query.filter(Order.project.in_([UUID(str(i)) for i in ids]))
    for o in query:
        yield dict(receipt=str(UUID(o.number[2:])), online=True, account='pay_'+o.channel,
                   serial=o.serial, fingerprint=o.number,
                   at=api_time(o.paid).isoformat(), processed_at=api_time(o.paid).isoformat(),
                   amount=money(o.cents), currency='CNY', stage=o.stage, target=dict(o.target),
                   payer=o.target.get('clientName') or '', match_note=o.number, line=1)
