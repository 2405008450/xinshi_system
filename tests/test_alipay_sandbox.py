"""隔离沙箱测试，不连接支付宝、生产数据库或真实账户。"""
import json
from urllib.parse import parse_qs, urlsplit
from fastapi import FastAPI
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization as fmt
import pytest
from routers import alipay_sandbox as sb
from routers import payment_center as api
from payment_center import Event, Order
from tests.test_payment_center import setup, context, environment, make, notify

ROOT = '/pay/sandbox/alipay/'
NUMBER = 'XSPCSB1798183644610'
REF = dict(number=NUMBER)


@pytest.fixture
def http(monkeypatch):
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[sb.write] = lambda: True
    app.dependency_overrides[sb.require_super_admin] = lambda: True
    monkeypatch.delenv('PAY_ALIPAY_SANDBOX_DPAPI', raising=False)
    for key in sb.ENV:
        monkeypatch.delenv(key, raising=False)
    return TestClient(app)


def test_sandbox_checkout(http, monkeypatch):
    assert len(http.get(ROOT+'config').json()['missing'])==3
    assert http.post(ROOT+'checkout',json={'cents':1}).status_code==503
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv(sb.ENV[0], '1234567890123456')
    monkeypatch.setenv(sb.ENV[1],key.private_bytes(fmt.Encoding.PEM,fmt.PrivateFormat.TraditionalOpenSSL,
                                                  fmt.NoEncryption()).decode())
    monkeypatch.setenv(sb.ENV[2],key.public_key().public_bytes(fmt.Encoding.PEM,fmt.PublicFormat.SubjectPublicKeyInfo).decode())
    r = http.post(ROOT+'checkout',json={'cents':1})
    assert r.status_code==200,r.text
    url=r.json()['url']
    assert url.startswith(sb.GATEWAY+'?')
    params=parse_qs(urlsplit(url).query)
    assert params['method']==['alipay.trade.page.pay'] and params['sign_type']==['RSA2']
    biz=json.loads(params['biz_content'][0])
    assert biz['qr_pay_mode']=='4' and biz['qrcode_width']==256 and biz['total_amount']=='0.01'
    assert biz['out_trade_no']==r.json()['number']
    page_url=r.json()['page_url']
    assert page_url.startswith(sb.GATEWAY+'?')
    page=json.loads(parse_qs(urlsplit(page_url).query)['biz_content'][0])
    assert page==dict({k:v for k,v in biz.items() if k!='qrcode_width'}, qr_pay_mode='2')
    assert http.post(ROOT+'query',json={'number':'XS123'}).status_code==422


def test_sandbox_flow(http,monkeypatch):
    orig=dict(code='10000',trade_no='trade',out_trade_no=NUMBER,total_amount='0.01')
    responses={
        'alipay.trade.query':dict(orig,trade_status='TRADE_SUCCESS',receipt_amount='0.00',
                                  send_pay_date='2026-12-25 15:43:17'),
        'alipay.trade.refund':dict(orig,fund_change='Y',refund_fee='0.01',gmt_refund_pay='2026-12-25 16:01:03'),
        'alipay.trade.fastpay.refund.query':dict(orig,out_request_no=NUMBER+'R01',refund_amount='0.01',
                                                 refund_status='REFUND_SUCCESS')}
    calls=[]
    class SDK:
        def execute(self, req):
            params=req.get_params()
            calls.append(json.loads(params['biz_content']))
            return json.dumps(responses[params['method']])
    monkeypatch.setattr(sb,'client',SDK)
    assert http.post(ROOT+'query',json=REF).json()['paid'].endswith('15:43:17+08:00')
    assert http.post(ROOT+'refund',json=dict(REF,cents=2)).status_code==409
    receipt=http.post(ROOT+'refund',json=dict(REF,cents=1)).json()
    assert receipt['changed'] and receipt['refunded_at'].endswith('16:01:03+08:00')
    assert calls[-1]['refund_amount']=='0.01' and calls[-1]['out_request_no']==NUMBER+'R01'
    assert http.post(ROOT+'refund-query',json=REF).json()['status']=='REFUND_SUCCESS'
    assert calls[-1]['out_request_no']==NUMBER+'R01'
    responses['alipay.trade.query']['trade_status']='TRADE_CLOSED'
    assert http.post(ROOT+'refund',json=dict(REF,cents=1)).status_code==409
    result=responses['alipay.trade.fastpay.refund.query']
    result['refund_amount']='0.02'
    assert http.post(ROOT+'refund-query',json=REF).status_code==409
    result['out_request_no']='other'
    assert http.post(ROOT+'refund-query',json=REF).status_code==409
    result.update(out_request_no=NUMBER+'R01',refund_status='')
    assert http.post(ROOT+'refund-query',json=REF).json()['status']=='UNCONFIRMED'
    responses['alipay.trade.query']=dict(code='40004',sub_code='ACQ.TRADE_NOT_EXIST')
    assert http.post(ROOT+'query',json=REF).json()['status']=='NOT_FOUND'


def test_refund_query_only_verified(setup,monkeypatch):
    h,db,_,_=setup
    m=make(h,cents=1)
    assert notify(h,m).is_success
    path='/pay/orders/'+m['number']
    assert h.post(path+'/refund').is_success
    channel=api.channels['test']
    event=dict(m,kind='refund',original=m['serial'],refund=channel.last_refund[2],serial='R1')
    assert h.post(path+'/refund-query').status_code==503
    monkeypatch.setattr(channel,'query_refund',lambda *args:None,raising=False)
    assert h.post(path+'/refund-query').json()['status']=='refunding'
    channel.query_refund=lambda *args:dict(event,cents=2)
    assert h.post(path+'/refund-query').status_code==409
    assert db.get(Order,m['number']).state=='refunding'
    channel.query_refund=lambda *args:event
    for _ in range(2):
        assert h.post(path+'/refund-query').json()['status']=='refunded'
    assert notify(h,event).is_success
    assert db.query(Event).filter_by(kind='refund').count()==1
