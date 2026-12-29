"""微信支付 API v3 直连商户 Native 支付，正式渠道需显式开启。"""
import base64
import json
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

import httpx
import qrcode
from cryptography import x509
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException, Response

from chat_time import now


class CheckoutRejected(HTTPException):
    """渠道已明确拒绝本次下单，区别于超时或结果未知。"""


def require(ok):
    if not ok:
        raise HTTPException(502, '微信支付返回信息不匹配，请核对渠道订单')


def credentials(archive, public, secret):
    with ZipFile(archive) as z:
        def read(name):
            if z.getinfo(name).file_size > 65536:
                raise ValueError('证书文件过大')
            return z.read(name)
        cert = x509.load_pem_x509_certificate(read('apiclient_cert.pem'))
        key = serialization.load_pem_private_key(read('apiclient_key.pem'), password=None)
    platform = serialization.load_pem_public_key(Path(public).read_bytes())
    merchant = cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
    if not (isinstance(key, rsa.RSAPrivateKey) and isinstance(platform, rsa.RSAPublicKey)
            and key.key_size == platform.key_size == 2048
            and key.public_key().public_numbers() == cert.public_key().public_numbers()
            and platform.public_numbers() != key.public_key().public_numbers()
            and cert.not_valid_before_utc <= now() < cert.not_valid_after_utc
            and merchant.isdigit() and re.fullmatch(rb'[a-zA-Z0-9]{32}', secret)):
        raise ValueError('微信支付证书或密钥配置无效')
    return merchant, format(cert.serial_number, 'X'), key, platform, secret


def configured():
    if os.getenv('PAY_WECHAT_ENABLED') != '1':
        return None
    origin = os.environ['PAY_PUBLIC_ORIGIN'].rstrip('/')
    parsed = urlsplit(origin)
    appid = os.environ['PAY_WECHAT_APP_ID']
    kid = os.environ['PAY_WECHAT_PUBLIC_KEY_ID']
    if not (parsed.scheme == 'https' and parsed.hostname and not parsed.username
            and not parsed.password and not parsed.path and not parsed.query and not parsed.fragment
            and re.fullmatch(r'wx[A-Za-z0-9]{16}', appid) and re.fullmatch(r'PUB_KEY_ID_\d+', kid)):
        raise ValueError('请核对微信支付回调域名、AppID 和公钥 ID')
    if os.getenv('PAY_WECHAT_DPAPI_FILE'):
        import win32crypt
        secret = win32crypt.CryptUnprotectData(Path(os.environ['PAY_WECHAT_DPAPI_FILE']).read_bytes(),
                                               None, None, None, 1)[1]
    elif os.getenv('PAY_WECHAT_API_V3_FILE'):
        secret = Path(os.environ['PAY_WECHAT_API_V3_FILE']).read_bytes()
    else:
        secret = os.environ['PAY_WECHAT_API_V3_KEY'].encode('ascii')
    material = credentials(os.environ['PAY_WECHAT_CERT_ZIP'], os.environ['PAY_WECHAT_PUBLIC_KEY_FILE'], secret)
    if material[0] != os.environ['PAY_WECHAT_MCH_ID']:
        raise ValueError('微信支付商户号与证书不匹配')
    return Native(*material, appid, kid, origin + '/api/pay/notify/wechat')


@dataclass(frozen=True)
class Native:
    merchant: str
    serial: str
    private: rsa.RSAPrivateKey = field(repr=False)
    public: rsa.RSAPublicKey = field(repr=False)
    secret: bytes = field(repr=False)
    appid: str
    kid: str
    notify: str
    label = '微信支付（扫码）'

    def authenticate(self, headers, body):
        try:
            stamp, nonce = headers['wechatpay-timestamp'], headers['wechatpay-nonce']
            if (headers['wechatpay-serial'] != self.kid or abs(time.time()-int(stamp)) > 300
                    or not nonce or not stamp.isdecimal()):
                raise ValueError
            msg = f'{stamp}\n{nonce}\n'.encode() + body + b'\n'
            self.public.verify(base64.b64decode(headers['wechatpay-signature'], validate=True),
                               msg, padding.PKCS1v15(), hashes.SHA256())
        except (KeyError, ValueError, InvalidSignature):
            raise HTTPException(403, '微信支付验签失败') from None

    def call(self, path, payload=None):
        method = 'GET' if payload is None else 'POST'
        body = b'' if payload is None else json.dumps(payload, separators=(',', ':')).encode()
        stamp, nonce = int(time.time()), secrets.token_hex(16)
        msg = f'{method}\n{path}\n{stamp}\n{nonce}\n'.encode() + body + b'\n'
        sig = base64.b64encode(self.private.sign(msg, padding.PKCS1v15(), hashes.SHA256())).decode()
        auth = (f'WECHATPAY2-SHA256-RSA2048 mchid="{self.merchant}",nonce_str="{nonce}",'
                f'timestamp="{stamp}",serial_no="{self.serial}",signature="{sig}"')
        try:
            res = httpx.request(method, 'https://api.mch.weixin.qq.com'+path, content=body,
                                headers={'Authorization':auth, 'Wechatpay-Serial':self.kid,
                                         'Content-Type':'application/json', 'Accept':'application/json'},
                                timeout=8, follow_redirects=False, trust_env=False)
            if path == '/v3/pay/transactions/native' and res.status_code in (400, 403):
                self.authenticate(res.headers, res.content)
                error = res.json()
                if isinstance(error, dict) and error.get('code') in (
                        'PARAM_ERROR', 'INVALID_REQUEST', 'APPID_MCHID_NOT_MATCH', 'NO_AUTH'):
                    raise CheckoutRejected(409, '微信拒绝下单，请核实商户配置和订单参数')
            res.raise_for_status()
            self.authenticate(res.headers, res.content)
            data = res.json()
            require(isinstance(data, dict))
            return data
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, '微信支付请求未确认，请先查询渠道状态') from None

    def checkout(self, number, cents, expires):
        require(re.fullmatch('XS[0-9a-f]{32}', number))
        data = self.call('/v3/pay/transactions/native', dict(
            appid=self.appid, mchid=self.merchant, description='信实翻译服务',
            out_trade_no=number[2:], notify_url=self.notify, time_expire=expires.isoformat(timespec='seconds'),
            amount=dict(total=cents, currency='CNY')))
        code = data.get('code_url')
        require(isinstance(code, str) and code.startswith('weixin://wxpay/bizpayurl?') and len(code)<=512)
        return code

    @staticmethod
    def png(code):
        out = BytesIO()
        qrcode.make(code).save(out, format='PNG')
        return out.getvalue()

    def payment(self, data):
        require(data.get('mchid') == self.merchant and data.get('appid') == self.appid
                and data.get('trade_state') == 'SUCCESS' and data.get('trade_type') == 'NATIVE')
        amount = data['amount']
        require(amount.get('currency') == 'CNY' and type(amount['total']) is int)
        return dict(kind='payment', number='XS'+data['out_trade_no'], serial=data['transaction_id'],
                    cents=amount['total'], currency='CNY', paid=data['success_time'])

    def query_payment(self, number):
        require(re.fullmatch('XS[0-9a-f]{32}', number))
        data = self.call('/v3/pay/transactions/out-trade-no/'+number[2:]+'?mchid='+self.merchant)
        require(data.get('out_trade_no') == number[2:] and data.get('mchid') == self.merchant
                and data.get('appid') == self.appid)
        if data.get('trade_state') != 'SUCCESS':
            return None
        return self.payment(data)

    def refund(self, number, serial, request_id, cents):
        data = self.call('/v3/refund/domestic/refunds', dict(transaction_id=serial, out_refund_no=request_id,
                         notify_url=self.notify,
                         amount=dict(total=cents, refund=cents, currency='CNY')))
        require(data.get('out_trade_no') == number[2:] and data.get('transaction_id') == serial
                and data.get('out_refund_no') == request_id)
        return self.refund_result(data)

    @classmethod
    def refund_result(cls, data):
        status = data.get('status')
        if status == 'PROCESSING':
            return None
        require(status in ('SUCCESS', 'ABNORMAL', 'CLOSED'))
        return cls.refunded(data, status)

    @staticmethod
    def refunded(data, status='SUCCESS'):
        amount = data['amount']
        require(type(amount.get('refund')) is int and type(amount.get('total')) is int
                and amount['total'] == amount['refund']
                and amount.get('currency', 'CNY') == 'CNY')
        kind = {'SUCCESS':'refund','CLOSED':'refund_closed','ABNORMAL':'refund_abnormal'}[status]
        return dict(kind=kind, number='XS'+data['out_trade_no'], original=data['transaction_id'],
                    refund=data['out_refund_no'], serial=data['refund_id'], cents=amount['refund'],
                    currency='CNY', paid=data['success_time'] if status=='SUCCESS' else None)

    def query_refund(self, number, serial, request_id, cents):
        require(re.fullmatch('RF[0-9a-f]{32}', request_id))
        data = self.call('/v3/refund/domestic/refunds/'+request_id)
        require(data.get('out_trade_no') == number[2:] and data.get('transaction_id') == serial
                and data.get('out_refund_no') == request_id)
        return self.refund_result(data)

    def verify(self, headers, body):
        self.authenticate(headers, body)
        try:
            envelope = json.loads(body)
            resource = envelope['resource']
            if resource['algorithm'] != 'AEAD_AES_256_GCM':
                raise ValueError
            data = json.loads(AESGCM(self.secret).decrypt(
                resource['nonce'].encode(), base64.b64decode(resource['ciphertext'], validate=True),
                resource.get('associated_data', '').encode()))
            if data['mchid'] != self.merchant or not re.fullmatch('[0-9a-f]{32}',data['out_trade_no']):
                raise ValueError
            if envelope['event_type'] == 'TRANSACTION.SUCCESS':
                return self.payment(data)
            status = data.get('refund_status')
            if status in ('SUCCESS','ABNORMAL','CLOSED') and envelope['event_type']=='REFUND.'+status:
                return self.refunded(data, status)
            raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError, InvalidTag):
            raise HTTPException(400, '无法核实微信支付通知') from None

    @staticmethod
    def acknowledge():
        return Response(status_code=204)
