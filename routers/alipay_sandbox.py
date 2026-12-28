"""支付宝电脑网站支付沙箱。与业务渠道、订单、通知、财务数据库隔离。"""
import json
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from chat_time import BUSINESS_TIMEZONE
from routers.auth import require_any_permission, require_super_admin

write = require_any_permission('finance:write')
router = APIRouter(prefix='/sandbox/alipay', dependencies=[Depends(write)])
GATEWAY = 'https://openapi-sandbox.dl.alipaydev.com/gateway.do'
ENV = ('PAY_ALIPAY_SANDBOX_APP_ID', 'PAY_ALIPAY_SANDBOX_PRIVATE_KEY', 'PAY_ALIPAY_SANDBOX_PUBLIC_KEY')


class Amount(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cents: int = Field(strict=True, ge=1, le=999999999)


class Reference(BaseModel):
    model_config = ConfigDict(extra='forbid')
    number: str = Field(pattern=r'^XSPCSB(?:[0-9]{13}|[a-f0-9]{32})$')


class Refund(Reference, Amount):
    pass


def credentials():
    values = [os.getenv(key, '').strip().replace('\\n', '\n') for key in ENV]
    # 不混用不同来源的应用和密钥。仅本机显式开启后读取当前用户的 DPAPI 文件。
    if any(values) or os.name != 'nt' or os.getenv('PAY_ALIPAY_SANDBOX_DPAPI') != '1':
        return values
    try:
        import win32crypt
        path = Path(os.environ['LOCALAPPDATA']) / 'Xinshi' / 'alipay-sandbox.dpapi'
        data = json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])
        if isinstance(data,list) and len(data)==3 and all(isinstance(v,str) and v for v in data):
            return data
    except Exception:
        pass
    raise HTTPException(503, '无法读取当前 Windows 用户的支付宝沙箱配置')


def missing():
    return [key for key, value in zip(ENV, credentials()) if not value]


def client():
    values = credentials()
    if not all(values):
        raise HTTPException(503, '请先在后端配置独立的支付宝沙箱参数')
    from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
    from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
    config = AlipayClientConfig()
    config.server_url, config.timeout = GATEWAY, 7
    config.app_id, config.app_private_key, config.alipay_public_key = values
    return DefaultAlipayClient(config)


def call(request, **params):
    sdk = client()
    try:
        req = request()
        req.biz_content = params
        return json.loads(sdk.execute(req))
    except Exception:
        # SDK 异常可能包含签名、请求及账户信息。退款超时不能判为失败。
        raise HTTPException(502, '沙箱响应无法确认，请检查密钥或稍后查询原单') from None


def check(data, number):
    if data.get('code')!='10000':
        raise HTTPException(502, '沙箱未返回成功结果，请核对订单及沙箱应用')
    if data.get('out_trade_no')!=number:
        raise HTTPException(409, '沙箱响应与收款单号不一致')


def cents(value):
    try:
        amount = Decimal(str(value))*100
        if amount.is_finite() and 0 < amount <= 999999999 and amount == amount.to_integral_value():
            return int(amount)
    except InvalidOperation:
        pass
    raise HTTPException(409, '沙箱金额无效')


def timestamp(value):
    # 支付宝协议的本地时间字段为北京时间。
    if value:
        return datetime.strptime(value, '%Y-%m-%d %H:%M:%S').replace(tzinfo=BUSINESS_TIMEZONE)


@router.get('/config')
def config():
    return dict(missing=missing())


@router.post('/checkout')
def checkout(data: Amount, response: Response):
    from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
    sdk = client()
    number = 'XSPCSB'+uuid4().hex
    order = dict(
        out_trade_no=number, total_amount=format(Decimal(data.cents)/100,'.2f'),
        subject='信实沙箱定额扫码测试', product_code='FAST_INSTANT_TRADE_PAY')
    request = AlipayTradePagePayRequest()
    request.biz_content = dict(order, qr_pay_mode='4', qrcode_width=256)
    response.headers['Cache-Control']='no-store'
    try:
        url = sdk.page_execute(request, 'GET')
        # 同一商户单号和金额。网页版在支付宝沙箱域名内提供买家登录入口。
        page = AlipayTradePagePayRequest()
        page.biz_content = dict(order, qr_pay_mode='2')
        page_url = sdk.page_execute(page, 'GET')
    except Exception:
        raise HTTPException(502, '无法签名，请核对沙箱应用私钥格式') from None
    return dict(number=number, cents=data.cents, url=url, page_url=page_url)


@router.post('/query')
def query(data: Reference):
    from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
    raw = call(AlipayTradeQueryRequest, out_trade_no=data.number)
    if raw.get('sub_code')=='ACQ.TRADE_NOT_EXIST':
        return dict(status='NOT_FOUND')
    check(raw, data.number)
    return dict(status=raw['trade_status'], cents=cents(raw['total_amount']),
                paid=timestamp(raw.get('send_pay_date')), serial=raw['trade_no'])


@router.post('/refund', dependencies=[Depends(require_super_admin)])
def refund(data: Refund):
    from alipay.aop.api.request.AlipayTradeRefundRequest import AlipayTradeRefundRequest
    trade = query(data)
    if trade['status']!='TRADE_SUCCESS' or trade['cents']!=data.cents:
        raise HTTPException(409, '原支付状态或金额已变化，请重新查单')
    request_id = data.number+'R01'
    raw = call(AlipayTradeRefundRequest, out_trade_no=data.number, out_request_no=request_id,
               refund_amount=format(Decimal(data.cents)/100,'.2f'), refund_reason='沙箱全额原路退款测试')
    check(raw, data.number)
    if raw.get('trade_no')!=trade['serial'] or cents(raw.get('refund_fee'))!=data.cents:
        raise HTTPException(409, '退款响应与原交易不一致，请查询退款结果')
    return dict(request_id=request_id, changed=raw.get('fund_change')=='Y',
                refunded_at=timestamp(raw.get('gmt_refund_pay')))


@router.post('/refund-query')
def refund_query(data: Reference):
    from alipay.aop.api.request.AlipayTradeFastpayRefundQueryRequest import AlipayTradeFastpayRefundQueryRequest
    request_id = data.number+'R01'
    raw = call(AlipayTradeFastpayRefundQueryRequest, out_trade_no=data.number, out_request_no=request_id)
    if raw.get('sub_code') in ('ACQ.TRADE_NOT_EXIST','ACQ.REFUND_NOT_EXIST'):
        return dict(request_id=request_id, status='NOT_FOUND')
    check(raw, data.number)
    if raw.get('out_request_no')!=request_id:
        raise HTTPException(409, '退款请求号不一致')
    if raw.get('refund_status')!='REFUND_SUCCESS':
        return dict(request_id=request_id, status='UNCONFIRMED')
    amount = cents(raw.get('refund_amount'))
    if amount!=cents(raw.get('total_amount')):
        raise HTTPException(409, '退款金额与原单总额不一致')
    return dict(request_id=request_id, status='REFUND_SUCCESS', cents=amount,
                refunded_at=timestamp(raw.get('gmt_refund_pay')))
