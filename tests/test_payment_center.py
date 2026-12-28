"""真实台账 + 内存 SQLite，渠道替身只注入测试应用。"""
import pytest
from fastapi import FastAPI, Response, HTTPException
from fastapi.testclient import TestClient

from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent
from invoice_settlement_units import standard_ledger
from routers import payment_center as api
from payment_center import Base, Order, Event
from database import get_db


class Fake:
    merchant='demo'
    label='测试渠道'
    def checkout(self, number, cents, expires):
        return 'https://example.invalid/'+number
    def verify(self, headers, body):
        if headers.get('test-signature')!='ok':
            raise HTTPException(403)
        return api.Verified.model_validate_json(body)
    def acknowledge(self):
        return Response('ok')
    def refund(self,*args):
        self.last_refund=args


@pytest.fixture
def setup(context,monkeypatch):
    _,db,clients,_,actor=context
    Base.metadata.create_all(db.get_bind())
    app=FastAPI()
    app.include_router(api.router)
    app.dependency_overrides.update({get_db:lambda:db,api.write:lambda:actor,api.read:lambda:actor})
    app.dependency_overrides[api.require_super_admin] = lambda:actor
    monkeypatch.setenv('PAY_PUBLIC_ORIGIN','https://example.invalid')
    monkeypatch.setattr(api,'channels',{'test':Fake()})
    return TestClient(app),db,clients[0],actor


def make(http,**params):
    r=http.post('/pay/orders',json={'stage':'full','cents':50000,**params})
    assert r.status_code==200,r.text
    o=r.json()
    token=o['link'].split('#')[1]
    public=http.post('/pay/public/status',json=dict(token=token)).json()
    assert set(public)=={'number','cents','stage','expires','status','channels'}
    assert public['expires'].endswith('+08:00')
    assert http.get('/pay/orders/'+o['number']+'/qr').content.startswith(b'\x89PNG')
    assert http.post('/pay/public/start',json=dict(channel='test',token=token)).status_code==200
    return dict(kind='payment',number=o['number'],serial='T'+o['number'],currency='CNY',
                cents=o['cents'],paid='2026-12-01T16:10:00Z')


def notify(http,msg):
    return http.post('/pay/notify/test',headers={'test-signature':'ok'},json=msg)


@pytest.mark.parametrize('super_role', ['admin','超级管理员'])
def test_refund_requires_current_super_role(setup, context, super_role, monkeypatch):
    from uuid import uuid4
    from models import Role, UserRole
    from routers.auth import get_current_user

    h,db,_,actor=setup
    context[3].add('finance:write')  # 共享测试环境按此集合提供业务权限，角色仍实时查库。
    m=make(h)
    assert notify(h,m).is_success
    path='/pay/orders/'+m['number']
    overrides=h.app.dependency_overrides
    del overrides[api.require_super_admin], overrides[api.write]
    overrides[get_current_user]=lambda:actor
    role=Role(id=uuid4(),role_name='财务管理人员')
    db.add_all([role,UserRole(id=uuid4(),user_id=actor.id,role_id=role.id)])
    db.commit()
    channel=api.channels['test']
    assert h.post(path+'/refund').status_code==403
    assert h.post('/pay/sandbox/alipay/refund',json={'number':'XSPCSB1798183644610','cents':1}).status_code==403
    assert not hasattr(channel,'last_refund')
    assert db.get(Order,m['number']).state=='paid'
    assert db.query(Event).filter_by(kind='refund_requested').count()==0
    role.role_name=super_role
    db.commit()
    assert h.post(path+'/refund').is_success
    assert h.post(path+'/refund').is_success
    role.role_name='财务管理人员'
    db.commit()
    del channel.last_refund
    assert h.post(path+'/refund').status_code==403
    assert not hasattr(channel,'last_refund')
    monkeypatch.setattr(channel,'query_refund',lambda *args:None,raising=False)
    assert h.post(path+'/refund-query').json()=={'status':'refunding'}


def test_lifecycle(setup):
    h,db,_,_=setup
    m=make(h)
    assert h.post('/pay/notify/test',json=m).status_code==403
    for _ in range(2):
        assert notify(h,m).status_code==200
    path='/pay/orders/'+m['number']
    assert db.query(Event).filter_by(kind='payment').count()==1
    assert h.get('/pay/orders').json()['items'][0]['paid']=='2026-12-02T00:10:00+08:00'
    assert h.post(path+'/settle',json=dict(serial='B1',net=49700,fee=300)).is_success
    assert h.post(path+'/refund').is_success
    original=api.channels['test'].last_refund
    assert h.post(path+'/refund').is_success and original==api.channels['test'].last_refund
    assert notify(h,dict(m,kind='refund',original=m['serial'],serial='R1',refund=original[2])).is_success
    assert db.get(Order,m['number']).state=='refunded'


def test_amount_mismatch(setup):
    h,db,_,_=setup
    m=make(h)
    assert notify(h,dict(m,cents=1)).is_success
    assert db.get(Order,m['number']).state=='review'


def test_translation(setup):
    h,db,client,actor=setup
    row=project(db,client,'PAY',fixed=True)
    independent(db,actor,row)
    def received():
        unit,=standard_ledger(db,actor,'translation',client_id=client.id)
        return unit['ledger_received_totals']['CNY']
    for stage,cents,total in [('deposit',20000,'200.00'),('final',30000,'500.00')]:
        m=make(h,module='translation',project=str(row.id),stage=stage,cents=cents)
        assert notify(h,m).is_success
        assert received()==total
    assert h.post('/pay/orders/'+m['number']+'/refund').is_success
    assert notify(h,dict(m,kind='refund',original=m['serial'],serial='R2',refund=api.channels['test'].last_refund[2])).is_success
    assert received()=='200.00'


def test_unavailable_and_expired(setup,monkeypatch):
    from datetime import timedelta
    from chat_time import now
    h,db,_,_=setup
    with monkeypatch.context() as mock:
        mock.setattr(api,'channels',{})
        row=h.post('/pay/orders',json=dict(stage='full',cents=1)).json()
        assert not row['link']
        assert h.post('/pay/notify/test',json={}).status_code==503
        assert h.get('/pay/orders/'+row['number']+'/qr').status_code==409
        assert h.post('/pay/orders/'+row['number']+'/close').is_success
    m=make(h)
    order=db.get(Order,m['number'])
    order.expires=now()-timedelta(minutes=1)
    db.commit()
    assert h.post('/pay/public/start',json=dict(token=order.token,channel='test')).status_code==409
    assert notify(h,m).is_success
    assert order.status=='review'


def test_one_active_order_and_project_changes(setup):
    from tests.test_translation_payment_filters import paid
    from models import AppNotification
    h,db,client,actor=setup
    row=project(db,client,'CHANGE',fixed=True)
    independent(db,actor,row)
    data=dict(project=str(row.id),module='translation',stage='full',cents=50000)
    assert h.post('/pay/orders',json={**data,'cents':49999}).status_code==422
    m=make(h,**data)
    assert h.post('/pay/orders',json=data).status_code==409
    paid(db,actor,row,[dict(stage_type='deposit',actual_amount=100)])
    assert notify(h,m).is_success
    assert db.get(Order,m['number']).status=='review'
    assert db.query(AppNotification).filter_by(notification_type='payment_center').count()==1
    unit,=standard_ledger(db,actor,'translation',client_id=client.id)
    assert unit['ledger_received_totals']['CNY']=='100.00'


def test_wallet_serial():
    from incoming_payments import already_booked, WECHAT
    original=dict(online=True,account='pay_wechat',serial='TX1',target={'key':'order'})
    assert already_booked(dict(account=WECHAT,serial='TX1'),[original])
    assert not already_booked(dict(account=WECHAT,serial='TX2'),[original])


def test_expired_tail_no_longer_blocks_deposit_refund(setup):
    from datetime import timedelta
    from chat_time import now
    h,db,client,actor=setup
    row=project(db,client,'EXPIRED-TAIL',fixed=True)
    independent(db,actor,row)
    opts=dict(module='translation',project=str(row.id))
    deposit=make(h,**opts,stage='deposit',cents=20000)
    assert notify(h,deposit).is_success
    tail=make(h,**opts,stage='final',cents=30000)
    path='/pay/orders/'+deposit['number']+'/refund'
    assert h.post(path).status_code==409
    db.get(Order,tail['number']).expires=now()-timedelta(minutes=1)
    db.commit()
    assert h.post(path).json()=={'status':'refunding'}
    request=api.channels['test'].last_refund[2]
    event=dict(deposit,kind='refund_abnormal',serial='R3',original=deposit['serial'],refund=request,paid=None)
    assert notify(h,event).is_success
    unit,=standard_ledger(db,actor,'translation',client_id=client.id)
    assert unit['ledger_received_totals']['CNY']=='200.00'
    assert h.post(path).status_code==409
    assert notify(h,dict(event,kind='refund',paid=deposit['paid'])).is_success
    unit,=standard_ledger(db,actor,'translation',client_id=client.id)
    assert unit['ledger_received_totals']['CNY']=='0.00'


def test_project_changed_before_checkout(setup):
    from tests.test_translation_payment_filters import paid
    h,db,client,actor=setup
    row=project(db,client,'STALE',fixed=True)
    independent(db,actor,row)
    o=h.post('/pay/orders',json=dict(module='translation',project=str(row.id),stage='full',cents=50000)).json()
    paid(db,actor,row,[dict(stage_type='deposit',actual_amount=100)])
    assert h.post('/pay/public/start',json=dict(token=o['link'].split('#')[1],channel='test')).status_code==409
    assert h.post('/pay/orders/'+o['number']+'/close').is_success
