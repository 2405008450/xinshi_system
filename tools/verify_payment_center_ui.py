"""在已构建的页面上验证收款与手机付款，所有请求均由内存测试应用处理。"""
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import uuid4
import os

from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tests.test_payment_center import Fake, api, Base, get_db, notify
from chat_time import now
from models import AppNotification


def check():
    import main  # 注册关联模型，不运行启动钩子。
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    AppNotification.__table__.create(engine)
    db=Session(engine,expire_on_commit=False)
    actor=SimpleNamespace(id=uuid4())
    app=FastAPI()
    app.include_router(api.router)
    app.dependency_overrides.update({get_db:lambda:db,api.write:lambda:actor,api.read:lambda:actor})
    app.dependency_overrides[api.require_super_admin]=lambda:actor
    roles=['超级管理员']
    api.channels={'test':Fake()}
    os.environ['PAY_PUBLIC_ORIGIN']='https://example.invalid'
    client=TestClient(app)
    dist=Path('frontend/dist').resolve()
    sandbox_calls=[]
    def route(r):
        req=r.request
        url=urlsplit(req.url)
        path=url.path
        if url.hostname!='example.invalid':
            return r.abort()
        if path=='/api/auth/session':
            return r.fulfill(json=dict(user_id=str(actor.id),username='test',permissions=['finance:write'],roles=roles))
        if path.startswith('/api/pay/sandbox/alipay/'):
            action=path.split('/')[-1]
            sandbox_calls.append(action)
            refunded='refund' in sandbox_calls
            return r.fulfill(json={
                'config':dict(missing=[]),
                'checkout':dict(number='XSPCSB1798183644610',cents=1,
                                url='https://openapi-sandbox.dl.alipaydev.com/gateway.do?test'),
                'query':dict(status='TRADE_CLOSED' if refunded else 'TRADE_SUCCESS',cents=1,
                             serial='T1',paid='2026-12-25T15:43:17+08:00'),
                'refund':dict(changed=True,refunded_at='2026-12-25T16:01:03+08:00'),
                'refund-query':dict(request_id='XSPCSB1798183644610R01',status='REFUND_SUCCESS',cents=1)
            }[action])
        if path.startswith('/api/pay/'):
            result=client.request(req.method,path[4:]+'?'+url.query,content=req.post_data_buffer,
                                  headers={'content-type':'application/json'})
            return r.fulfill(status=result.status_code,body=result.content,content_type=result.headers['content-type'])
        if path.startswith('/api/'):
            return r.fulfill(json=[])
        file=(dist/('index.html' if path=='/payment-center' else path[1:])).resolve()
        if file.is_relative_to(dist) and file.is_file():
            return r.fulfill(path=file)
        r.abort()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.getenv('PAY_TEST_CHROMIUM'))
        context=browser.new_context(timezone_id='America/Los_Angeles',viewport=dict(width=1420,height=850))
        context.route('**/*',route)
        context.route_web_socket('**/*',lambda ws:None)
        page=context.new_page()
        page.set_default_timeout(6000)
        page.on('pageerror',lambda e:print(str(e)[:160]))
        page.add_init_script("if (window === window.top && location.hostname === 'example.invalid') localStorage.setItem('token','isolated')")
        page.goto('https://example.invalid/payment-center')
        try:
            page.get_by_text('支付宝沙箱',exact=True).click()
            page.get_by_text('生成测试码',exact=True).click()
            page.locator('iframe[title="支付宝沙箱二维码"]').wait_for()
            page.get_by_text('查询支付',exact=True).click()
            page.get_by_text('已支付 · TRADE_SUCCESS').wait_for()
            page.get_by_text('原路全额退款',exact=True).click()
            page.locator('.el-message-box .el-button--primary').click()
            page.get_by_text('退款成功 · REFUND_SUCCESS').wait_for()
            page.get_by_text('交易关闭 · TRADE_CLOSED').wait_for()
            page.get_by_text('16:01:03',exact=False).wait_for()
            page.get_by_text('查询退款',exact=True).click()
            page.get_by_text('正在请求支付宝沙箱…').wait_for(state='hidden')
            assert sandbox_calls.count('refund')==1 and sandbox_calls.count('refund-query')==2
            assert client.get('/pay/orders').json()['total']==0
            page.get_by_text('返回收款订单',exact=True).click()
            page.get_by_text('发起收款',exact=True).click()
            page.locator('.create .el-input-number input').first.fill('380.50')
            page.get_by_text('生成收款单').click()
            page.get_by_text('查看详情').first.click()
            pop=page.locator('.el-popover:visible').filter(has_text='收款单详情')
            pop.get_by_text('创建收款单',exact=False).wait_for()
            assert pop.get_attribute('data-popper-placement').startswith('left')
            assert pop.locator('.detail').evaluate("e=>getComputedStyle(e).overflowY")=='auto'
            page.keyboard.press('Escape')
            page.locator('h2').first.click()
            with page.expect_download() as download:
                page.get_by_text('下载二维码').first.click()
            assert download.value.path().read_bytes().startswith(b'\x89PNG')
            row=client.get('/pay/orders').json()['items'][0]
            assert row['cents']==38050
            page.set_viewport_size(dict(width=360,height=740))
            page.goto(row['link'])
            page.get_by_text('测试渠道').wait_for()
            assert page.locator('#amount').inner_text()=='¥ 380.50'
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            ticket=dict(token=row['link'].split('#')[1],channel='test')
            assert client.post('/pay/public/start',json=ticket).is_success
            assert notify(client,dict(number=row['number'],serial='T1',paid=now().isoformat(),
                                      kind='payment',currency='CNY',cents=38050)).is_success
            page.get_by_text('刷新付款状态').click()
            page.get_by_text('支付成功',exact=False).wait_for()
            from wechat_native import Native
            class TestWechat(Fake):
                label='微信支付（扫码）'
                png=staticmethod(Native.png)
                def query_refund(self,*args):
                    return None
                def checkout(self,*args):
                    return 'https://example.invalid/offline-qr'
            api.channels={'wechat':TestWechat()}
            wx=client.post('/pay/orders',json={'stage':'full','cents':1}).json()
            page.goto('https://example.invalid/payment-center')
            page.get_by_text('微信收款码',exact=True).click()
            with page.expect_download() as download:
                page.locator('.el-message-box .el-button--primary').click()
            assert download.value.path().read_bytes().startswith(b'\x89PNG')
            page.goto(wx['link'])
            page.get_by_text(TestWechat.label,exact=True).click()
            page.locator('#scan').wait_for()
            page.wait_for_function("document.querySelector('#wechat').naturalWidth > 0")
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert client.post('/pay/notify/wechat',headers={'test-signature':'ok'},
                json=dict(number=wx['number'],serial='T2',paid=now().isoformat(),
                          kind='payment',currency='CNY',cents=1)).is_success
            page.get_by_text('刷新付款状态').click()
            page.get_by_text('支付成功',exact=False).wait_for()
            assert not page.locator('#scan').is_visible()
            page.set_viewport_size(dict(width=1420,height=850))
            page.goto('https://example.invalid/payment-center')
            page.get_by_text('全额退款',exact=True).first.wait_for()
            assert client.post('/pay/orders/'+wx['number']+'/refund').is_success
            page.reload()
            page.get_by_text('重试原退款',exact=True).wait_for()
            for kind,label in [('refund_abnormal','退款异常'),('refund_closed','退款已关闭')]:
                assert client.post('/pay/notify/wechat',headers={'test-signature':'ok'},
                    json=dict(number=wx['number'],serial='R2',original='T2',paid=None,
                              refund=api.channels['wechat'].last_refund[2],kind=kind,currency='CNY',cents=1)).is_success
                page.reload()
                page.get_by_text(label,exact=True).wait_for()
                assert not page.get_by_text('重试原退款',exact=True).count()
                page.goto(wx['link'])
                page.locator('#status').filter(has_text=label).wait_for()
                assert not page.locator('#scan').is_visible()
                page.goto('https://example.invalid/payment-center')
            roles.clear()
            page.reload()
            page.get_by_text('查询退款',exact=True).wait_for()
            for label in ('重试原退款','全额退款'):
                assert not page.get_by_text(label,exact=True).count()
            page.get_by_text('支付宝沙箱',exact=True).click()
            page.get_by_text('生成测试码',exact=True).wait_for()
            assert not page.get_by_text('原路全额退款',exact=True).count()
            print('Payment UI OK')
        except Exception:
            print(ascii(page.locator('body').inner_text()[:800]))
            raise
        finally:
            browser.close()
            db.close()


if __name__=='__main__':
    check()
