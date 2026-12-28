"""隔离 SQLite 与临时密钥。禁止请求真实微信。"""
import base64
import json
import re
import time

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

from tests.test_payment_center import setup, context, environment, api, Order
from wechat_native import Native


@pytest.fixture
def wx(monkeypatch):
    merchant = rsa.generate_private_key(65537, 2048)
    platform = rsa.generate_private_key(65537, 2048)
    client = Native('10001', 'AB', merchant, platform.public_key(), b'0'*32,
                    'wx'+'0'*16, 'PUB_KEY_ID_123', 'https://example.invalid/api/pay/notify/wechat')
    def signed(body, offset=0):
        stamp = str(int(time.time())+offset)
        signature = platform.sign((stamp+'\nexample\n').encode()+body+b'\n', padding.PKCS1v15(), hashes.SHA256())
        return {'wechatpay-timestamp':stamp, 'wechatpay-nonce':'example',
                'wechatpay-signature':base64.b64encode(signature).decode(), 'wechatpay-serial':client.kid}
    calls, replies = [], []
    def send(method, url, *, content, headers, **kwargs):
        assert url.startswith('https://api.mch.weixin.qq.com/v3/')
        auth = dict(re.findall(r'(\w+)="([^"]+)"', headers['Authorization']))
        path = httpx.URL(url).raw_path.decode()
        msg = '\n'.join([method,path,auth['timestamp'],auth['nonce_str'],'']).encode()+content+b'\n'
        merchant.public_key().verify(base64.b64decode(auth['signature']), msg, padding.PKCS1v15(), hashes.SHA256())
        calls.append((path, json.loads(content or b'{}')))
        reply=replies.pop(0)
        if isinstance(reply,Exception):
            raise reply
        status, data = reply if isinstance(reply,tuple) else (200,reply)
        body = json.dumps(data).encode()
        return httpx.Response(status, content=body, headers=signed(body), request=httpx.Request(method,url))
    monkeypatch.setattr(httpx, 'request', send)
    return client, signed, calls, replies


def notice(client, data, event):
    text = AESGCM(client.secret).encrypt(b'123456789012',json.dumps(data).encode(),b'example')
    return json.dumps(dict(event_type=event, resource=dict(algorithm='AEAD_AES_256_GCM',
        nonce='123456789012', associated_data='example', ciphertext=base64.b64encode(text).decode()))).encode()


def test_wechat_roundtrip(setup,wx,monkeypatch):
    h, db, *_ = setup
    client, signed, calls, replies = wx
    monkeypatch.setattr(api, 'channels', {'wechat':client})
    order=h.post('/pay/orders',json={'stage':'full','cents':1}).json()
    number=order['number']
    path='/pay/orders/'+number
    qr={'code_url':'weixin://wxpay/bizpayurl?pr=abc'}
    replies.extend([qr,qr])
    assert h.post(path+'/wechat-qr').content.startswith(b'\x89PNG')
    token=order['link'].split('#')[1]
    result=h.post('/pay/public/start',json=dict(channel='wechat',token=token))
    assert base64.b64decode(result.json()['qr']).startswith(b'\x89PNG')
    assert calls[0]==calls[1]
    params=calls[0][1]
    assert len(params['out_trade_no'])==32 and params['out_trade_no']==number[2:]
    assert params['time_expire'].endswith('+08:00') and params['notify_url']==client.notify
    payment=dict(mchid=client.merchant, appid=client.appid, out_trade_no=number[2:], transaction_id='123',
                 trade_state='SUCCESS', trade_type='NATIVE', amount={'total':1,'currency':'CNY'},
                 success_time='2026-12-25T10:00:00+08:00')
    replies.extend([dict(payment,trade_state='NOTPAY'),payment])
    assert h.post(path+'/payment-query').json()['status']=='pending'
    assert h.post(path+'/payment-query').json()['status']=='paid'
    body=notice(client,payment,'TRANSACTION.SUCCESS')
    assert h.post('/pay/notify/wechat',headers=signed(body),content=body).status_code==204
    assert h.post('/pay/notify/wechat',headers=signed(body),content=body+b' ').status_code==403
    assert h.post('/pay/notify/wechat',headers=signed(body,-500),content=body).status_code==403
    assert db.get(Order,number).serial=='123'
    refund=dict(mchid=client.merchant, out_trade_no=number[2:], transaction_id='123', refund_id='321',
                amount={'refund':1,'total':1}, success_time='2026-12-25T10:01:00+08:00')
    # 退款单号由本地生成，仿照微信在响应中回传。
    original=client.call
    def call(self,url,payload=None):
        if url=='/v3/refund/domestic/refunds':
            refund['out_refund_no']=payload['out_refund_no']
            replies.append(dict(refund,status='PROCESSING'))
        return original(url,payload)
    monkeypatch.setattr(Native,'call',call)
    assert h.post(path+'/refund').json()['status']=='refunding'
    assert calls[-1][1]['amount']==dict(total=1,refund=1,currency='CNY')
    replies.extend([dict(refund,status='PROCESSING'),dict(refund,status='SUCCESS')])
    assert h.post(path+'/refund-query').json()['status']=='refunding'
    assert h.post(path+'/refund-query').json()['status']=='refunded'
    body=notice(client,dict(refund,refund_status='SUCCESS'),'REFUND.SUCCESS')
    assert h.post('/pay/notify/wechat',headers=signed(body),content=body).status_code==204
    assert h.post(path+'/refund').status_code==409


def test_wechat_reject_invalid_notice(wx):
    client, signed, *_=wx
    body=notice(client,dict(mchid='other'),'TRANSACTION.SUCCESS')
    with pytest.raises(HTTPException):
        client.verify(signed(body),body)
    with pytest.raises(HTTPException):
        client.authenticate({**signed(body),'wechatpay-serial':'other'},body)
    with pytest.raises(HTTPException):
        client.refunded({'amount':{'refund':1,'total':2}})


@pytest.mark.parametrize('previous', ['none','success','timeout'])
def test_checkout_binding_after_rejection(setup,wx,monkeypatch,previous):
    h,db,*_=setup
    client,_,_,replies=wx
    monkeypatch.setattr(api,'channels',{'wechat':client})
    number=h.post('/pay/orders',json={'stage':'full','cents':1}).json()['number']
    path='/pay/orders/'+number
    if previous=='success':
        replies.append({'code_url':'weixin://wxpay/bizpayurl?pr=ok'})
        assert h.post(path+'/wechat-qr').is_success
    elif previous=='timeout':
        replies.append(httpx.ReadTimeout('timeout'))
        assert h.post(path+'/wechat-qr').status_code==502
    replies.append((400,{'code':'PARAM_ERROR'}))
    assert h.post(path+'/wechat-qr').status_code==409
    assert db.get(Order,number).channel==(None if previous=='none' else 'wechat')
    assert h.post(path+'/close').status_code==(200 if previous=='none' else 409)


@pytest.mark.parametrize('status',['CLOSED','ABNORMAL','SUCCESS'])
def test_refund_status_and_out_of_order_notices(setup,wx,monkeypatch,status):
    from payment_center import Event
    h,db,*_=setup
    client,signed,_,replies=wx
    monkeypatch.setattr(api,'channels',{'wechat':client})
    number=h.post('/pay/orders',json={'stage':'full','cents':1}).json()['number']
    path='/pay/orders/'+number
    replies.append({'code_url':'weixin://wxpay/bizpayurl?pr=ok'})
    assert h.post(path+'/wechat-qr').is_success
    stamp='2026-12-25T10:00:00+08:00'
    trade=dict(mchid=client.merchant,out_trade_no=number[2:],transaction_id='123')
    replies.append(dict(trade,appid=client.appid,trade_state='SUCCESS',trade_type='NATIVE',
                        amount={'total':1,'currency':'CNY'},success_time=stamp))
    assert h.post(path+'/payment-query').json()['status']=='paid'
    refund=dict(trade,amount={'total':1,'refund':1},refund_id='321')
    original=client.call
    def call(self,url,payload=None):
        if payload:
            refund['out_refund_no']=payload['out_refund_no']
            replies.append(dict(refund,status='SUCCESS',success_time=stamp) if status=='SUCCESS'
                           else dict(refund,status='PROCESSING'))
        return original(url,payload)
    monkeypatch.setattr(Native,'call',call)
    result=h.post(path+'/refund').json()['status']
    def push(state):
        data=dict(refund,refund_status=state)
        if state=='SUCCESS':
            data['success_time']=stamp
        body=notice(client,data,'REFUND.'+state)
        assert h.post('/pay/notify/wechat',headers=signed(body),content=body).status_code==204
    if status=='SUCCESS':
        assert result=='refunded'
    else:
        assert result=='refunding'
        replies.append(dict(refund,status=status))
        expected='refund_'+status.lower()
        assert h.post(path+'/refund-query').json()['status']==expected
        push(status)
        assert db.query(Event).filter_by(kind=expected).count()==1
        assert h.post(path+'/refund').status_code==409
    push('SUCCESS')
    push('ABNORMAL')
    push('CLOSED')
    assert db.get(Order,number).state=='refunded'
    assert db.query(Event).filter_by(kind='refund').count()==1
