"""AI 订阅账号、账单记录与套餐变更历史。

按用户要求，登录密码以明文保存；列表接口不返回密码，只有开发/IT 部成员或系统管理员
通过单独的接口查看。支付信息只记录支付方式和卡片归属人，不保存卡号或 CVV。

账单（ai_subscription_charge）每月可以有多笔：常规订阅、升级补差、按量计费、试用、退款，
每笔都保存当时的套餐名称，便于回看每个月实际用的是什么套餐。
套餐调整（ai_subscription_plan_change）记录生效日期和调整前后的套餐、费用。
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, Uuid, text
from sqlalchemy.orm import mapped_column

from chat_time import api_time, now
from models import AppUser, Base

PROVIDERS = ['OpenAI', 'Claude', 'Google', 'Grok Build', 'Kiro']
LOGIN_METHODS = ['邮箱密码', 'Google 登录', 'Microsoft 登录', 'Apple 登录', 'GitHub 登录', '手机验证码', '企业 SSO', '其他']
PAYMENT_METHODS = ['信用卡', '借记卡', 'PayPal', '对公转账', '应用商店', '礼品卡', '其他']
CURRENCIES = ['USD', 'CNY', 'HKD', 'EUR', 'JPY']
BILL_KINDS = ['订阅', '升级补差', '按量计费', '试用', '退款', '其他']
Currency = Literal['USD', 'CNY', 'HKD', 'EUR', 'JPY']
BillKind = Literal['订阅', '升级补差', '按量计费', '试用', '退款', '其他']
PlanEvent = Literal['开始订阅', '调整', '暂停', '恢复']


class AiSubscriptionAccount(Base):
    __tablename__ = 'ai_subscription_account'
    __table_args__ = (
        CheckConstraint("billing_cycle IN ('月付', '年付')", name='ck_ai_subscription_cycle'),
        CheckConstraint("status IN ('使用中', '已停用')", name='ck_ai_subscription_status'),
        CheckConstraint('fee IS NULL OR fee >= 0', name='ck_ai_subscription_fee'),
        CheckConstraint('seats >= 1', name='ck_ai_subscription_seats'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    provider = mapped_column(String(50), nullable=False)
    plan_name = mapped_column(String(100), nullable=False)
    account = mapped_column(String(255), nullable=False)
    password = mapped_column(Text, nullable=False, default='')
    login_method = mapped_column(String(30), nullable=False, default='邮箱密码')
    verification = mapped_column(String(255), nullable=False, default='')
    fee = mapped_column(Numeric(12, 2))
    currency = mapped_column(String(3), nullable=False, default='USD')
    billing_cycle = mapped_column(String(4), nullable=False, default='月付')
    renewal_day = mapped_column(Integer)
    payment_method = mapped_column(String(20), nullable=False, default='信用卡')
    payer_name = mapped_column(String(100), nullable=False, default='')
    seats = mapped_column(Integer, nullable=False, default=1)
    users = mapped_column(Text, nullable=False, default='')
    projects = mapped_column(Text, nullable=False, default='')
    start_date = mapped_column(Date)
    end_date = mapped_column(Date)
    status = mapped_column(String(4), nullable=False, default='使用中')
    notes = mapped_column(Text, nullable=False, default='')
    revision = mapped_column(Integer, nullable=False, default=1)
    created_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    updated_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


class AiSubscriptionCharge(Base):
    """一笔账单。同一账号同一月份可以有多笔。"""
    __tablename__ = 'ai_subscription_charge'
    __table_args__ = (
        CheckConstraint('amount >= 0', name='ck_ai_subscription_charge_amount'),
        CheckConstraint("kind IN ('订阅', '升级补差', '按量计费', '试用', '退款', '其他')", name='ck_ai_subscription_charge_kind'),
        CheckConstraint("status IN ('已付', '未结')", name='ck_ai_subscription_charge_status'),
        Index('ix_ai_subscription_charge_account_month', 'account_id', 'month'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id = mapped_column(Uuid, ForeignKey('ai_subscription_account.id', ondelete='CASCADE'), nullable=False, index=True)
    month = mapped_column(String(7), nullable=False, index=True)
    bill_date = mapped_column(Date)
    plan_name = mapped_column(String(100), nullable=False, default='', server_default=text("''"))
    kind = mapped_column(String(10), nullable=False, default='订阅', server_default=text("'订阅'"))
    invoice_no = mapped_column(String(100), nullable=False, default='', server_default=text("''"))
    status = mapped_column(String(4), nullable=False, default='已付', server_default=text("'已付'"))
    amount = mapped_column(Numeric(12, 2), nullable=False)
    currency = mapped_column(String(3), nullable=False)
    note = mapped_column(String(255), nullable=False, default='')
    created_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


class AiSubscriptionPlanChange(Base):
    __tablename__ = 'ai_subscription_plan_change'
    __table_args__ = (
        Index('ix_ai_subscription_plan_change_account_date', 'account_id', 'effective_date'),
        CheckConstraint("event IN ('开始订阅', '调整', '暂停', '恢复')", name='ck_ai_subscription_plan_change_event'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id = mapped_column(Uuid, ForeignKey('ai_subscription_account.id', ondelete='CASCADE'), nullable=False)
    event = mapped_column(String(10), nullable=False, default='调整', server_default=text("'调整'"))
    effective_date = mapped_column(Date, nullable=False)
    from_plan = mapped_column(String(100), nullable=False, default='')
    to_plan = mapped_column(String(100), nullable=False)
    from_fee = mapped_column(Numeric(12, 2))
    to_fee = mapped_column(Numeric(12, 2))
    currency = mapped_column(String(3), nullable=False)
    from_cycle = mapped_column(String(4), nullable=False, default='')
    to_cycle = mapped_column(String(4), nullable=False, default='')
    note = mapped_column(String(500), nullable=False, default='')
    created_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


TABLES = [AiSubscriptionAccount.__table__, AiSubscriptionCharge.__table__, AiSubscriptionPlanChange.__table__]
MONTH = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


def _month(value):
    if not MONTH.match(value or ''):
        raise ValueError('月份格式应为 YYYY-MM')
    return value


def _iso_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError('日期格式应为 YYYY-MM-DD')


class AccountWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    provider: str = Field(min_length=1, max_length=50)
    plan_name: str = Field(min_length=1, max_length=100)
    account: str = Field(min_length=1, max_length=255)
    password: str = Field(default='', max_length=500)
    login_method: str = Field(default='邮箱密码', min_length=1, max_length=30)
    verification: str = Field(default='', max_length=255)
    fee: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: Currency = 'USD'
    billing_cycle: Literal['月付', '年付'] = '月付'
    renewal_day: int | None = Field(default=None, ge=1, le=31)
    payment_method: str = Field(default='信用卡', min_length=1, max_length=20)
    payer_name: str = Field(default='', max_length=100)
    seats: int = Field(default=1, ge=1, le=10000)
    users: str = Field(default='', max_length=2000)
    projects: str = Field(default='', max_length=2000)
    start_date: str | None = None
    end_date: str | None = None
    status: Literal['使用中', '已停用'] = '使用中'
    notes: str = Field(default='', max_length=5000)

    @field_validator('start_date', 'end_date')
    @classmethod
    def _start(cls, value):
        return _iso_date(value)

    @model_validator(mode='after')
    def _range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError('结束订阅日期不能早于开始订阅日期')
        return self


class AccountUpdate(AccountWrite):
    revision: int = Field(ge=1)
    # 套餐、费用或计费周期变化时记录一条套餐调整；不填生效日期则按今天。
    change_effective_date: str | None = None
    change_note: str = Field(default='', max_length=500)

    @field_validator('change_effective_date')
    @classmethod
    def _change(cls, value):
        return _iso_date(value)


class BillWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    month: str
    bill_date: str | None = None
    plan_name: str = Field(default='', max_length=100)
    kind: BillKind = '订阅'
    invoice_no: str = Field(default='', max_length=100)
    status: Literal['已付', '未结'] = '已付'
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: Currency = 'USD'
    note: str = Field(default='', max_length=255)

    @field_validator('month')
    @classmethod
    def _m(cls, value):
        return _month(value)

    @field_validator('bill_date')
    @classmethod
    def _d(cls, value):
        return _iso_date(value)


class PlanChangeWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    event: PlanEvent = '调整'
    effective_date: str
    from_plan: str = Field(default='', max_length=100)
    to_plan: str = Field(min_length=1, max_length=100)
    from_fee: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    to_fee: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: Currency = 'USD'
    from_cycle: Literal['', '月付', '年付'] = ''
    to_cycle: Literal['', '月付', '年付'] = ''
    note: str = Field(default='', max_length=500)

    @field_validator('effective_date')
    @classmethod
    def _d(cls, value):
        if not value:
            raise ValueError('请填写生效日期')
        return _iso_date(value)


class ChargeBatch(BaseModel):
    month: str
    account_ids: list[UUID] = Field(min_length=1, max_length=500)

    @field_validator('month')
    @classmethod
    def _m(cls, value):
        return _month(value)


class BillBatch(BaseModel):
    items: list[BillWrite] = Field(min_length=1, max_length=500)


class PlanChangeBatch(BaseModel):
    replace: bool = False
    items: list[PlanChangeWrite] = Field(min_length=1, max_length=500)


def can_access(db, user):
    import technical_development
    if technical_development.can_enter(db, user):
        return True
    from annotation_chat_service import is_admin
    return bool(user and user.is_active and not user.is_deleted and is_admin(db, user))


def require_access(db, user):
    if not can_access(db, user):
        raise HTTPException(403, '仅开发/IT部成员和系统管理员可以查看 AI 订阅账号')
    from chat_metadata_cache import cached_has_table
    if not all(cached_has_table(db, table.name) for table in TABLES):
        raise HTTPException(503, 'AI 订阅账号数据表尚未初始化')


def _money(value):
    return None if value is None else float(value)


def monthly_fee(account):
    if account.fee is None:
        return None
    fee = Decimal(account.fee)
    return float((fee / 12).quantize(Decimal('0.01')) if account.billing_cycle == '年付' else fee)


def _names(db, ids):
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {u.id: u.full_name or u.username for u in db.query(AppUser).filter(AppUser.id.in_(ids))}


def serialize(account, names=None, with_password=False):
    names = names or {}
    data = {
        'id': account.id, 'provider': account.provider, 'plan_name': account.plan_name, 'account': account.account,
        'has_password': bool(account.password), 'login_method': account.login_method, 'verification': account.verification,
        'fee': _money(account.fee), 'currency': account.currency, 'billing_cycle': account.billing_cycle,
        'monthly_fee': monthly_fee(account), 'renewal_day': account.renewal_day,
        'payment_method': account.payment_method, 'payer_name': account.payer_name, 'seats': account.seats,
        'users': account.users, 'projects': account.projects,
        'start_date': account.start_date.isoformat() if account.start_date else None,
        'end_date': account.end_date.isoformat() if account.end_date else None,
        'status': account.status, 'notes': account.notes, 'revision': account.revision,
        'updated_by_name': names.get(account.updated_by, ''),
        'created_at': api_time(account.created_at), 'updated_at': api_time(account.updated_at),
    }
    if with_password:
        data['password'] = account.password
    return data


def _get(db, account_id):
    account = db.get(AiSubscriptionAccount, account_id)
    if not account:
        raise HTTPException(404, '订阅账号不存在或已删除')
    return account


ACCOUNT_FIELDS = list(AccountWrite.model_fields)


def _apply(account, data: AccountWrite):
    values = data.model_dump(include=set(ACCOUNT_FIELDS))
    values['start_date'] = date.fromisoformat(values['start_date']) if values['start_date'] else None
    values['end_date'] = date.fromisoformat(values['end_date']) if values['end_date'] else None
    for key, value in values.items():
        setattr(account, key, value)


def list_accounts(db, user):
    require_access(db, user)
    rows = db.query(AiSubscriptionAccount).order_by(AiSubscriptionAccount.status, AiSubscriptionAccount.provider, AiSubscriptionAccount.plan_name).all()
    names = _names(db, [r.updated_by for r in rows])
    return {'items': [serialize(r, names) for r in rows], 'options': {
        'providers': PROVIDERS, 'login_methods': LOGIN_METHODS, 'payment_methods': PAYMENT_METHODS,
        'currencies': CURRENCIES, 'bill_kinds': BILL_KINDS}}


def reveal_password(db, user, account_id):
    require_access(db, user)
    return {'password': _get(db, account_id).password}


def create_account(db, user, data: AccountWrite):
    require_access(db, user)
    account = AiSubscriptionAccount(id=uuid4(), created_by=user.id, updated_by=user.id, revision=1, created_at=now(), updated_at=now())
    _apply(account, data)
    db.add(account)
    db.flush()
    # 首次登记也写一条起点记录，套餐历史从这里开始。
    db.add(AiSubscriptionPlanChange(id=uuid4(), account_id=account.id, event='开始订阅', effective_date=account.start_date or now().date(),
                                    to_plan=account.plan_name, to_fee=account.fee, currency=account.currency,
                                    to_cycle=account.billing_cycle, note='开始订阅', created_by=user.id, created_at=now()))
    if account.end_date and account.status == '已停用':
        db.add(AiSubscriptionPlanChange(id=uuid4(), account_id=account.id, event='暂停', effective_date=account.end_date,
                                        from_plan=account.plan_name, to_plan=account.plan_name, from_fee=account.fee, to_fee=account.fee,
                                        currency=account.currency, from_cycle=account.billing_cycle, to_cycle=account.billing_cycle,
                                        note='结束订阅', created_by=user.id, created_at=now()))
    db.commit()
    return serialize(account, _names(db, [user.id]))


def update_account(db, user, account_id, data: AccountUpdate):
    require_access(db, user)
    account = _get(db, account_id)
    if account.revision != data.revision:
        raise HTTPException(409, '该账号已被其他人修改，请刷新后再保存')
    before = (account.plan_name, account.fee, account.billing_cycle, account.currency)
    after = (data.plan_name, data.fee, data.billing_cycle, data.currency)
    changed = before[0] != after[0] or (None if before[1] is None else Decimal(before[1])) != after[1] or before[2] != after[2] or before[3] != after[3]
    paused = account.status == '使用中' and data.status == '已停用'
    resumed = account.status == '已停用' and data.status == '使用中'
    if changed or paused or resumed:
        if data.change_effective_date:
            effective = date.fromisoformat(data.change_effective_date)
        elif paused and data.end_date:
            effective = date.fromisoformat(data.end_date)
        else:
            effective = now().date()
        db.add(AiSubscriptionPlanChange(
            id=uuid4(), account_id=account.id, event='暂停' if paused else '恢复' if resumed else '调整',
            effective_date=effective,
            from_plan=account.plan_name, to_plan=data.plan_name, from_fee=account.fee, to_fee=data.fee,
            currency=data.currency, from_cycle=account.billing_cycle, to_cycle=data.billing_cycle,
            note=data.change_note, created_by=user.id, created_at=now()))
    _apply(account, data)
    account.revision += 1
    account.updated_by = user.id
    account.updated_at = now()
    db.commit()
    return serialize(account, _names(db, [user.id]))


def delete_account(db, user, account_id, revision):
    require_access(db, user)
    account = _get(db, account_id)
    if account.revision != revision:
        raise HTTPException(409, '该账号已被其他人修改，请刷新后再删除')
    db.query(AiSubscriptionCharge).filter(AiSubscriptionCharge.account_id == account.id).delete(synchronize_session=False)
    db.query(AiSubscriptionPlanChange).filter(AiSubscriptionPlanChange.account_id == account.id).delete(synchronize_session=False)
    db.delete(account)
    db.commit()
    return {'ok': True}


# ---------- 账单 ----------

def _bill(c):
    return {'id': c.id, 'account_id': c.account_id, 'month': c.month, 'bill_date': c.bill_date.isoformat() if c.bill_date else None,
            'plan_name': c.plan_name, 'kind': c.kind, 'invoice_no': c.invoice_no, 'status': c.status,
            'amount': _money(c.amount), 'currency': c.currency, 'note': c.note, 'updated_at': api_time(c.updated_at)}


def _apply_bill(bill, data: BillWrite, account):
    values = data.model_dump()
    values['bill_date'] = date.fromisoformat(values['bill_date']) if values['bill_date'] else None
    values['plan_name'] = values['plan_name'] or account.plan_name
    for key, value in values.items():
        setattr(bill, key, value)
    bill.updated_at = now()


def list_charges(db, user, start, end):
    require_access(db, user)
    try:
        _month(start); _month(end)
    except ValueError as e:
        raise HTTPException(422, str(e))
    rows = db.query(AiSubscriptionCharge).filter(AiSubscriptionCharge.month >= start, AiSubscriptionCharge.month <= end).all()
    return {'items': [_bill(c) for c in rows]}


def create_bill(db, user, account_id, data: BillWrite):
    require_access(db, user)
    account = _get(db, account_id)
    bill = AiSubscriptionCharge(id=uuid4(), account_id=account.id, created_by=user.id, created_at=now())
    _apply_bill(bill, data, account)
    db.add(bill)
    db.commit()
    return _bill(bill)


def create_bills(db, user, account_id, data: BillBatch):
    """批量补录历史账单；同一账号下账单号已存在的跳过，避免重复导入。"""
    require_access(db, user)
    account = _get(db, account_id)
    seen = {no for (no,) in db.query(AiSubscriptionCharge.invoice_no).filter(
        AiSubscriptionCharge.account_id == account.id, AiSubscriptionCharge.invoice_no != '')}
    created, skipped = [], []
    for item in data.items:
        if item.invoice_no and item.invoice_no in seen:
            skipped.append(item.invoice_no)
            continue
        bill = AiSubscriptionCharge(id=uuid4(), account_id=account.id, created_by=user.id, created_at=now())
        _apply_bill(bill, item, account)
        db.add(bill)
        created.append(bill)
        if item.invoice_no:
            seen.add(item.invoice_no)
    db.commit()
    return {'created': len(created), 'skipped': skipped, 'items': [_bill(b) for b in created]}


def _get_bill(db, bill_id):
    bill = db.get(AiSubscriptionCharge, bill_id)
    if not bill:
        raise HTTPException(404, '账单不存在或已删除')
    return bill


def update_bill(db, user, bill_id, data: BillWrite):
    require_access(db, user)
    bill = _get_bill(db, bill_id)
    _apply_bill(bill, data, _get(db, bill.account_id))
    db.commit()
    return _bill(bill)


def delete_bill(db, user, bill_id):
    require_access(db, user)
    db.delete(_get_bill(db, bill_id))
    db.commit()
    return {'ok': True}


def record_expected(db, user, data: ChargeBatch):
    """按预估月费为本月还没有「订阅」账单的账号补记一笔；已有的不覆盖。"""
    require_access(db, user)
    accounts = db.query(AiSubscriptionAccount).filter(AiSubscriptionAccount.id.in_(data.account_ids)).all()
    existing = {c.account_id for c in db.query(AiSubscriptionCharge).filter(
        AiSubscriptionCharge.month == data.month, AiSubscriptionCharge.kind == '订阅',
        AiSubscriptionCharge.account_id.in_(data.account_ids))}
    created = []
    year, month = map(int, data.month.split('-'))
    for account in accounts:
        fee = monthly_fee(account)
        if account.id in existing or fee is None:
            continue
        bill_date = None
        if account.renewal_day:
            import calendar
            bill_date = date(year, month, min(account.renewal_day, calendar.monthrange(year, month)[1]))
        charge = AiSubscriptionCharge(id=uuid4(), account_id=account.id, month=data.month, bill_date=bill_date,
                                      plan_name=account.plan_name, kind='订阅', status='已付', invoice_no='',
                                      amount=Decimal(str(fee)), currency=account.currency, note='按预估月费记账',
                                      created_by=user.id, created_at=now(), updated_at=now())
        db.add(charge)
        created.append(charge)
    db.commit()
    return {'created': len(created), 'items': [_bill(c) for c in created]}


# ---------- 套餐变更 ----------

def _change(c):
    return {'id': c.id, 'account_id': c.account_id, 'event': c.event, 'effective_date': c.effective_date.isoformat(),
            'from_plan': c.from_plan, 'to_plan': c.to_plan, 'from_fee': _money(c.from_fee), 'to_fee': _money(c.to_fee),
            'currency': c.currency, 'from_cycle': c.from_cycle, 'to_cycle': c.to_cycle, 'note': c.note,
            'created_at': api_time(c.created_at)}


def history(db, user, account_id):
    require_access(db, user)
    account = _get(db, account_id)
    bills = db.query(AiSubscriptionCharge).filter_by(account_id=account.id).all()
    bills.sort(key=lambda b: (b.month, b.bill_date or date.min, b.created_at), reverse=True)
    changes = db.query(AiSubscriptionPlanChange).filter_by(account_id=account.id).all()
    changes.sort(key=lambda c: (c.effective_date, c.created_at), reverse=True)
    return {'bills': [_bill(b) for b in bills], 'changes': [_change(c) for c in changes]}


def create_plan_change(db, user, account_id, data: PlanChangeWrite):
    require_access(db, user)
    account = _get(db, account_id)
    change = _new_change(account, data, user)
    db.add(change)
    db.commit()
    return _change(change)


def _new_change(account, data, user):
    values = data.model_dump()
    values['effective_date'] = date.fromisoformat(values['effective_date'])
    return AiSubscriptionPlanChange(id=uuid4(), account_id=account.id, created_by=user.id, created_at=now(), **values)


def create_plan_changes(db, user, account_id, data: PlanChangeBatch):
    """按账单重建套餐历史：replace=True 时先清空该账号原有变更记录。"""
    require_access(db, user)
    account = _get(db, account_id)
    if data.replace:
        db.query(AiSubscriptionPlanChange).filter_by(account_id=account.id).delete(synchronize_session=False)
    changes = [_new_change(account, item, user) for item in data.items]
    db.add_all(changes)
    db.commit()
    return {'created': len(changes)}


def delete_plan_change(db, user, change_id):
    require_access(db, user)
    change = db.get(AiSubscriptionPlanChange, change_id)
    if not change:
        raise HTTPException(404, '套餐变更记录不存在或已删除')
    db.delete(change)
    db.commit()
    return {'ok': True}


# ---------- 结构 ----------

def create_tables(engine):
    for table in TABLES:
        table.create(bind=engine, checkfirst=True)
    upgrade_charge_table(engine)
    upgrade_plan_change_table(engine)
    upgrade_account_table(engine)
    import ai_api_usage
    ai_api_usage.create_tables(engine)


def upgrade_account_table(engine):
    """补充结束订阅日期列。可重复执行。"""
    from sqlalchemy import inspect
    columns = {c['name'] for c in inspect(engine).get_columns('ai_subscription_account')}
    statements = [] if 'end_date' in columns else ['ALTER TABLE ai_subscription_account ADD COLUMN end_date DATE']
    with engine.begin() as conn:
        for sql in statements:
            conn.execute(text(sql))
    return statements


def upgrade_plan_change_table(engine):
    """补充事件类型列（开始订阅/调整/暂停/恢复）。可重复执行。"""
    from sqlalchemy import inspect
    columns = {c['name'] for c in inspect(engine).get_columns('ai_subscription_plan_change')}
    statements = []
    if 'event' not in columns:
        statements += [
            "ALTER TABLE ai_subscription_plan_change ADD COLUMN event VARCHAR(10) NOT NULL DEFAULT '调整'",
            "UPDATE ai_subscription_plan_change SET event = '开始订阅' WHERE from_plan = ''",
        ]
    if engine.dialect.name == 'postgresql':
        statements.append(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_ai_subscription_plan_change_event') THEN "
            "ALTER TABLE ai_subscription_plan_change ADD CONSTRAINT ck_ai_subscription_plan_change_event CHECK (event IN ('开始订阅', '调整', '暂停', '恢复')); END IF; END $$")
    with engine.begin() as conn:
        for sql in statements:
            conn.execute(text(sql))
    return statements


def upgrade_charge_table(engine):
    """早期版本的账单表每月仅一笔；补充新列并移除「每月一笔」唯一约束。可重复执行。"""
    from sqlalchemy import inspect
    insp = inspect(engine)
    columns = {c['name'] for c in insp.get_columns('ai_subscription_charge')}
    statements = []
    additions = {
        'bill_date': 'DATE',
        'plan_name': "VARCHAR(100) NOT NULL DEFAULT ''",
        'kind': "VARCHAR(10) NOT NULL DEFAULT '订阅'",
        'invoice_no': "VARCHAR(100) NOT NULL DEFAULT ''",
        'status': "VARCHAR(4) NOT NULL DEFAULT '已付'",
    }
    for name, ddl in additions.items():
        if name not in columns:
            statements.append(f'ALTER TABLE ai_subscription_charge ADD COLUMN {name} {ddl}')
    is_pg = engine.dialect.name == 'postgresql'
    if is_pg:
        statements += [
            'ALTER TABLE ai_subscription_charge DROP CONSTRAINT IF EXISTS uq_ai_subscription_charge_month',
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_ai_subscription_charge_kind') THEN "
            "ALTER TABLE ai_subscription_charge ADD CONSTRAINT ck_ai_subscription_charge_kind CHECK (kind IN ('订阅', '升级补差', '按量计费', '试用', '退款', '其他')); END IF; END $$",
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_ai_subscription_charge_status') THEN "
            "ALTER TABLE ai_subscription_charge ADD CONSTRAINT ck_ai_subscription_charge_status CHECK (status IN ('已付', '未结')); END IF; END $$",
            'CREATE INDEX IF NOT EXISTS ix_ai_subscription_charge_account_month ON ai_subscription_charge (account_id, month)',
        ]
    if statements:
        with engine.begin() as conn:
            for sql in statements:
                conn.execute(text(sql))
    return statements
