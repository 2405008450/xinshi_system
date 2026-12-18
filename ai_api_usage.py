"""LLM API 接口（OpenRouter、Vertex AI、官方 API、中转站等）的月度用量与充值记录。

接口账号登记一次；用量按「月份 × 项目 × 模型」逐月记录费用、Token 与请求数；
预充值类接口另记充值 / 赠金 / 退款，用于计算余额。本模块不保存 API Key，只记 Key 名称或后几位。
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, Uuid, func
from sqlalchemy.orm import mapped_column

from ai_subscriptions import CURRENCIES, Currency, _iso_date, _money, _month, _names, can_access
from chat_time import api_time, now
from models import Base

API_PROVIDERS = ['OpenRouter', 'Google Vertex AI', 'Azure OpenAI', 'Google AI Studio', 'OpenAI API', 'Anthropic API', 'xAI API', 'DeepSeek', '中转站']
USAGE_SOURCES = ['手动', '粘贴', 'CSV']


class AiApiEndpoint(Base):
    __tablename__ = 'ai_api_endpoint'
    __table_args__ = (
        CheckConstraint("billing_mode IN ('预充值', '后付费')", name='ck_ai_api_endpoint_billing'),
        CheckConstraint("status IN ('使用中', '已停用')", name='ck_ai_api_endpoint_status'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    provider = mapped_column(String(50), nullable=False)
    name = mapped_column(String(100), nullable=False)
    channel = mapped_column(String(100), nullable=False, default='官方')
    account = mapped_column(String(255), nullable=False, default='')
    key_hint = mapped_column(String(100), nullable=False, default='')
    billing_mode = mapped_column(String(4), nullable=False, default='后付费')
    currency = mapped_column(String(3), nullable=False, default='USD')
    payment_method = mapped_column(String(20), nullable=False, default='信用卡')
    payer_name = mapped_column(String(100), nullable=False, default='')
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


class AiApiUsage(Base):
    __tablename__ = 'ai_api_usage'
    __table_args__ = (
        Index('ix_ai_api_usage_endpoint_month', 'endpoint_id', 'month'),
        CheckConstraint('input_tokens IS NULL OR input_tokens >= 0', name='ck_ai_api_usage_input'),
        CheckConstraint('output_tokens IS NULL OR output_tokens >= 0', name='ck_ai_api_usage_output'),
        CheckConstraint('requests IS NULL OR requests >= 0', name='ck_ai_api_usage_requests'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    endpoint_id = mapped_column(Uuid, ForeignKey('ai_api_endpoint.id', ondelete='CASCADE'), nullable=False)
    month = mapped_column(String(7), nullable=False, index=True)
    project = mapped_column(String(100), nullable=False, default='')
    model = mapped_column(String(150), nullable=False, default='')
    input_tokens = mapped_column(BigInteger)
    output_tokens = mapped_column(BigInteger)
    requests = mapped_column(BigInteger)
    cost = mapped_column(Numeric(14, 4))
    currency = mapped_column(String(3), nullable=False, default='USD')
    source = mapped_column(String(10), nullable=False, default='手动')
    note = mapped_column(String(255), nullable=False, default='')
    created_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


class AiApiTopup(Base):
    __tablename__ = 'ai_api_topup'
    __table_args__ = (
        CheckConstraint("kind IN ('充值', '赠金', '退款')", name='ck_ai_api_topup_kind'),
        CheckConstraint('amount >= 0', name='ck_ai_api_topup_amount'),
    )
    id = mapped_column(Uuid, primary_key=True, default=uuid4)
    endpoint_id = mapped_column(Uuid, ForeignKey('ai_api_endpoint.id', ondelete='CASCADE'), nullable=False, index=True)
    topup_date = mapped_column(Date, nullable=False)
    kind = mapped_column(String(4), nullable=False, default='充值')
    amount = mapped_column(Numeric(14, 2), nullable=False)
    currency = mapped_column(String(3), nullable=False, default='USD')
    expires_on = mapped_column(Date)
    note = mapped_column(String(255), nullable=False, default='')
    created_by = mapped_column(Uuid, ForeignKey('app_user.id', ondelete='SET NULL'))
    created_at = mapped_column(DateTime(timezone=True), nullable=False, default=now)


TABLES = [AiApiEndpoint.__table__, AiApiUsage.__table__, AiApiTopup.__table__]


class EndpointWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    provider: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=100)
    channel: str = Field(default='官方', min_length=1, max_length=100)
    account: str = Field(default='', max_length=255)
    key_hint: str = Field(default='', max_length=100)
    billing_mode: Literal['预充值', '后付费'] = '后付费'
    currency: Currency = 'USD'
    payment_method: str = Field(default='信用卡', min_length=1, max_length=20)
    payer_name: str = Field(default='', max_length=100)
    projects: str = Field(default='', max_length=2000)
    start_date: str | None = None
    end_date: str | None = None
    status: Literal['使用中', '已停用'] = '使用中'
    notes: str = Field(default='', max_length=5000)

    @field_validator('start_date', 'end_date')
    @classmethod
    def _date(cls, value):
        return _iso_date(value)

    @field_validator('key_hint')
    @classmethod
    def _no_secret(cls, value):
        # 只记 Key 名称或后几位；疑似完整密钥直接拒绝，避免误存。
        if len(value) > 24 and ' ' not in value and any(value.startswith(p) for p in ('sk-', 'AIza', 'sk_', 'or-')):
            raise ValueError('请只填写 Key 名称或后 4 位，不要保存完整 API Key')
        return value

    @model_validator(mode='after')
    def _range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError('结束日期不能早于开始日期')
        return self


class EndpointUpdate(EndpointWrite):
    revision: int = Field(ge=1)


class UsageWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    month: str
    project: str = Field(default='', max_length=100)
    model: str = Field(default='', max_length=150)
    input_tokens: int | None = Field(default=None, ge=0, le=10**15)
    output_tokens: int | None = Field(default=None, ge=0, le=10**15)
    requests: int | None = Field(default=None, ge=0, le=10**15)
    cost: Decimal | None = Field(default=None, max_digits=14, decimal_places=4)
    currency: Currency = 'USD'
    source: Literal['手动', '粘贴', 'CSV'] = '手动'
    note: str = Field(default='', max_length=255)

    @field_validator('month')
    @classmethod
    def _m(cls, value):
        return _month(value)


class UsageBatch(BaseModel):
    replace_months: bool = True
    items: list[UsageWrite] = Field(min_length=1, max_length=5000)


class TopupWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    topup_date: str
    kind: Literal['充值', '赠金', '退款'] = '充值'
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    currency: Currency = 'USD'
    expires_on: str | None = None
    note: str = Field(default='', max_length=255)

    @field_validator('topup_date')
    @classmethod
    def _d(cls, value):
        if not value:
            raise ValueError('请填写日期')
        return _iso_date(value)

    @field_validator('expires_on')
    @classmethod
    def _e(cls, value):
        return _iso_date(value)


def require_access(db, user):
    if not can_access(db, user):
        raise HTTPException(403, '仅开发/IT部成员和系统管理员可以查看 AI 接口用量')
    from chat_metadata_cache import cached_has_table
    if not all(cached_has_table(db, table.name) for table in TABLES):
        raise HTTPException(503, 'AI 接口用量数据表尚未初始化')


def _get(db, endpoint_id):
    endpoint = db.get(AiApiEndpoint, endpoint_id)
    if not endpoint:
        raise HTTPException(404, '接口不存在或已删除')
    return endpoint


def _by_currency(rows):
    totals = {}
    for currency, amount in rows:
        if amount is None:
            continue
        totals[currency] = totals.get(currency, Decimal(0)) + Decimal(amount)
    return [{'currency': c, 'amount': float(round(v, 4))} for c, v in sorted(totals.items())]


def serialize(endpoint, names=None, spent=None, funded=None, last_month=None):
    spent, funded = spent or [], funded or []
    balance = None
    if endpoint.billing_mode == '预充值':
        merged = {i['currency']: i['amount'] for i in funded}
        for i in spent:
            merged[i['currency']] = merged.get(i['currency'], 0) - i['amount']
        balance = [{'currency': c, 'amount': round(v, 4)} for c, v in sorted(merged.items())]
    return {
        'id': endpoint.id, 'provider': endpoint.provider, 'name': endpoint.name, 'channel': endpoint.channel,
        'account': endpoint.account, 'key_hint': endpoint.key_hint, 'billing_mode': endpoint.billing_mode,
        'currency': endpoint.currency, 'payment_method': endpoint.payment_method, 'payer_name': endpoint.payer_name,
        'projects': endpoint.projects, 'status': endpoint.status, 'notes': endpoint.notes, 'revision': endpoint.revision,
        'start_date': endpoint.start_date.isoformat() if endpoint.start_date else None,
        'end_date': endpoint.end_date.isoformat() if endpoint.end_date else None,
        'total_cost': spent, 'total_funded': funded, 'balance': balance, 'last_month': last_month,
        'updated_by_name': (names or {}).get(endpoint.updated_by, ''),
        'created_at': api_time(endpoint.created_at), 'updated_at': api_time(endpoint.updated_at),
    }


def _apply(endpoint, data: EndpointWrite):
    values = data.model_dump(include=set(EndpointWrite.model_fields))
    for key in ('start_date', 'end_date'):
        values[key] = date.fromisoformat(values[key]) if values[key] else None
    for key, value in values.items():
        setattr(endpoint, key, value)


def _aggregates(db, ids):
    spent, funded, last = {}, {}, {}
    if not ids:
        return spent, funded, last
    for eid, currency, total in db.query(AiApiUsage.endpoint_id, AiApiUsage.currency, func.sum(AiApiUsage.cost)).filter(
            AiApiUsage.endpoint_id.in_(ids)).group_by(AiApiUsage.endpoint_id, AiApiUsage.currency):
        spent.setdefault(eid, []).append((currency, total))
    sign = {'充值': 1, '赠金': 1, '退款': -1}
    for eid, kind, currency, total in db.query(AiApiTopup.endpoint_id, AiApiTopup.kind, AiApiTopup.currency, func.sum(AiApiTopup.amount)).filter(
            AiApiTopup.endpoint_id.in_(ids)).group_by(AiApiTopup.endpoint_id, AiApiTopup.kind, AiApiTopup.currency):
        funded.setdefault(eid, []).append((currency, Decimal(total) * sign[kind]))
    for eid, month in db.query(AiApiUsage.endpoint_id, func.max(AiApiUsage.month)).filter(AiApiUsage.endpoint_id.in_(ids)).group_by(AiApiUsage.endpoint_id):
        last[eid] = month
    return spent, funded, last


def _one(db, endpoint, names=None):
    spent, funded, last = _aggregates(db, [endpoint.id])
    return serialize(endpoint, names, _by_currency(spent.get(endpoint.id, [])), _by_currency(funded.get(endpoint.id, [])), last.get(endpoint.id))


def list_endpoints(db, user):
    require_access(db, user)
    rows = db.query(AiApiEndpoint).order_by(AiApiEndpoint.status, AiApiEndpoint.provider, AiApiEndpoint.name).all()
    spent, funded, last = _aggregates(db, [r.id for r in rows])
    names = _names(db, [r.updated_by for r in rows])
    return {'items': [serialize(r, names, _by_currency(spent.get(r.id, [])), _by_currency(funded.get(r.id, [])), last.get(r.id)) for r in rows],
            'options': {'providers': API_PROVIDERS, 'currencies': CURRENCIES}}


def create_endpoint(db, user, data: EndpointWrite):
    require_access(db, user)
    endpoint = AiApiEndpoint(id=uuid4(), created_by=user.id, updated_by=user.id, revision=1, created_at=now(), updated_at=now())
    _apply(endpoint, data)
    db.add(endpoint)
    db.commit()
    return _one(db, endpoint, _names(db, [user.id]))


def update_endpoint(db, user, endpoint_id, data: EndpointUpdate):
    require_access(db, user)
    endpoint = _get(db, endpoint_id)
    if endpoint.revision != data.revision:
        raise HTTPException(409, '该接口已被其他人修改，请刷新后再保存')
    _apply(endpoint, data)
    endpoint.revision += 1
    endpoint.updated_by = user.id
    endpoint.updated_at = now()
    db.commit()
    return _one(db, endpoint, _names(db, [user.id]))


def delete_endpoint(db, user, endpoint_id, revision):
    require_access(db, user)
    endpoint = _get(db, endpoint_id)
    if endpoint.revision != revision:
        raise HTTPException(409, '该接口已被其他人修改，请刷新后再删除')
    db.query(AiApiUsage).filter_by(endpoint_id=endpoint.id).delete(synchronize_session=False)
    db.query(AiApiTopup).filter_by(endpoint_id=endpoint.id).delete(synchronize_session=False)
    db.delete(endpoint)
    db.commit()
    return {'ok': True}


def _usage(u):
    return {'id': u.id, 'endpoint_id': u.endpoint_id, 'month': u.month, 'project': u.project, 'model': u.model,
            'input_tokens': u.input_tokens, 'output_tokens': u.output_tokens, 'requests': u.requests,
            'cost': _money(u.cost), 'currency': u.currency, 'source': u.source, 'note': u.note, 'updated_at': api_time(u.updated_at)}


def list_usage(db, user, start, end, endpoint_id=None):
    require_access(db, user)
    try:
        _month(start); _month(end)
    except ValueError as e:
        raise HTTPException(422, str(e))
    query = db.query(AiApiUsage).filter(AiApiUsage.month >= start, AiApiUsage.month <= end)
    if endpoint_id:
        query = query.filter(AiApiUsage.endpoint_id == endpoint_id)
    return {'items': [_usage(u) for u in query.order_by(AiApiUsage.month, AiApiUsage.project, AiApiUsage.model)]}


def save_usage_batch(db, user, endpoint_id, data: UsageBatch):
    """批量写入月度用量；replace_months=True 时先删除该接口在这些月份的原有记录，便于每月重复导入。"""
    require_access(db, user)
    endpoint = _get(db, endpoint_id)
    months = sorted({i.month for i in data.items})
    deleted = 0
    if data.replace_months:
        deleted = db.query(AiApiUsage).filter(AiApiUsage.endpoint_id == endpoint.id, AiApiUsage.month.in_(months)).delete(synchronize_session=False)
    rows = [AiApiUsage(id=uuid4(), endpoint_id=endpoint.id, created_by=user.id, created_at=now(), updated_at=now(), **i.model_dump()) for i in data.items]
    db.add_all(rows)
    db.commit()
    return {'created': len(rows), 'deleted': deleted, 'months': months, 'items': [_usage(r) for r in rows]}


def update_usage(db, user, usage_id, data: UsageWrite):
    require_access(db, user)
    row = db.get(AiApiUsage, usage_id)
    if not row:
        raise HTTPException(404, '用量记录不存在或已删除')
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.updated_at = now()
    db.commit()
    return _usage(row)


def delete_usage(db, user, usage_id):
    require_access(db, user)
    row = db.get(AiApiUsage, usage_id)
    if row:
        db.delete(row)
        db.commit()
    return {'ok': True}


def _topup(t):
    return {'id': t.id, 'endpoint_id': t.endpoint_id, 'topup_date': t.topup_date.isoformat(), 'kind': t.kind,
            'amount': _money(t.amount), 'currency': t.currency, 'expires_on': t.expires_on.isoformat() if t.expires_on else None,
            'note': t.note, 'created_at': api_time(t.created_at)}


def list_topups(db, user, endpoint_id):
    require_access(db, user)
    _get(db, endpoint_id)
    rows = db.query(AiApiTopup).filter_by(endpoint_id=endpoint_id).order_by(AiApiTopup.topup_date.desc(), AiApiTopup.created_at.desc())
    return {'items': [_topup(t) for t in rows]}


def create_topup(db, user, endpoint_id, data: TopupWrite):
    require_access(db, user)
    _get(db, endpoint_id)
    values = data.model_dump()
    values['topup_date'] = date.fromisoformat(values['topup_date'])
    values['expires_on'] = date.fromisoformat(values['expires_on']) if values['expires_on'] else None
    row = AiApiTopup(id=uuid4(), endpoint_id=endpoint_id, created_by=user.id, created_at=now(), **values)
    db.add(row)
    db.commit()
    return _topup(row)


def delete_topup(db, user, topup_id):
    require_access(db, user)
    row = db.get(AiApiTopup, topup_id)
    if row:
        db.delete(row)
        db.commit()
    return {'ok': True}


def create_tables(engine):
    for table in TABLES:
        table.create(bind=engine, checkfirst=True)
