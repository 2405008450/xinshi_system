"""仅使用内存 SQLite：AI 订阅账号的权限、密码返回范围、并发版本、多笔账单与套餐变更。"""
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from test_chat_participant_access import environment  # noqa: F401
import ai_subscriptions as service
import technical_development


@pytest.fixture
def setup(environment, monkeypatch):
    db, users = environment
    it_user, admin, outsider = users
    monkeypatch.setattr(technical_development, 'can_enter', lambda db, user: user.id == it_user.id)
    import annotation_chat_service
    monkeypatch.setattr(annotation_chat_service, 'is_admin', lambda db, user: user.id == admin.id)
    import chat_metadata_cache
    monkeypatch.setattr(chat_metadata_cache, 'cached_has_table', lambda db, name: True)
    return db, users


def payload(**extra):
    base = dict(provider='OpenAI', plan_name='ChatGPT Plus', account='team@example.com', password='p@ss word',
                login_method='邮箱密码', verification='Authenticator（张三手机）', fee=Decimal('20'), currency='USD',
                billing_cycle='月付', payment_method='信用卡', payer_name='张三', projects='翻译引擎', start_date='2026-06-01')
    base.update(extra)
    return service.AccountWrite(**base)


def bill(**extra):
    base = dict(month='2026-12', amount=Decimal('20'), currency='USD')
    base.update(extra)
    return service.BillWrite(**base)


def test_access_and_password_scope(setup):
    db, (it_user, admin, outsider) = setup
    created = service.create_account(db, it_user, payload())
    assert 'password' not in created and created['has_password']
    listed = service.list_accounts(db, admin)['items']
    assert len(listed) == 1 and 'password' not in listed[0]
    assert service.reveal_password(db, admin, created['id'])['password'] == 'p@ss word'
    for call in (lambda: service.list_accounts(db, outsider), lambda: service.reveal_password(db, outsider, created['id']),
                 lambda: service.history(db, outsider, created['id'])):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 403


def test_plan_change_recorded_on_upgrade(setup):
    db, (it_user, *_) = setup
    created = service.create_account(db, it_user, payload())
    start = service.history(db, it_user, created['id'])['changes']
    assert len(start) == 1 and start[0]['to_plan'] == 'ChatGPT Plus' and start[0]['effective_date'] == '2026-06-01'
    data = payload(plan_name='ChatGPT Pro', fee=Decimal('200')).model_dump()
    updated = service.update_account(db, it_user, created['id'], service.AccountUpdate(**data, revision=1, change_effective_date='2026-09-15', change_note='需要更高额度'))
    assert updated['plan_name'] == 'ChatGPT Pro' and updated['revision'] == 2
    changes = service.history(db, it_user, created['id'])['changes']
    assert changes[0]['from_plan'] == 'ChatGPT Plus' and changes[0]['to_plan'] == 'ChatGPT Pro'
    assert changes[0]['from_fee'] == 20 and changes[0]['to_fee'] == 200 and changes[0]['effective_date'] == '2026-09-15'
    # 只改使用人不产生套餐变更
    service.update_account(db, it_user, created['id'], service.AccountUpdate(**{**data, 'users': '李四'}, revision=2))
    assert len(service.history(db, it_user, created['id'])['changes']) == 2
    with pytest.raises(HTTPException) as stale:
        service.update_account(db, it_user, created['id'], service.AccountUpdate(**data, revision=1))
    assert stale.value.status_code == 409
    manual = service.create_plan_change(db, it_user, created['id'], service.PlanChangeWrite(effective_date='2026-03-01', to_plan='ChatGPT 免费版', to_fee=Decimal('0')))
    service.delete_plan_change(db, it_user, manual['id'])
    assert len(service.history(db, it_user, created['id'])['changes']) == 2


def test_multiple_bills_per_month_and_expected_batch(setup):
    db, (it_user, *_) = setup
    a = service.create_account(db, it_user, payload(renewal_day=31))
    b = service.create_account(db, it_user, payload(account='b@example.com', fee=Decimal('20'), currency='CNY'))
    c = service.create_account(db, it_user, payload(account='c@example.com', fee=None))
    first = service.create_bill(db, it_user, a['id'], bill(month='2026-11', invoice_no='INV-0004', plan_name='ChatGPT Plus'))
    service.create_bill(db, it_user, a['id'], bill(month='2026-11', kind='按量计费', amount=Decimal('1.62'), invoice_no='INV-0005'))
    service.create_bill(db, it_user, a['id'], bill(month='2026-11', kind='升级补差', amount=Decimal('40'), plan_name='ChatGPT Pro', status='未结'))
    bills = service.history(db, it_user, a['id'])['bills']
    assert len(bills) == 3 and {x['plan_name'] for x in bills} == {'ChatGPT Plus', 'ChatGPT Pro'}
    assert {x['status'] for x in bills} == {'已付', '未结'}
    edited = service.update_bill(db, it_user, first['id'], bill(month='2026-11', amount=Decimal('10'), note='半价'))
    assert edited['amount'] == 10 and edited['plan_name'] == 'ChatGPT Plus'  # 留空套餐名时带出账号当前套餐
    # 11 月已有订阅账单的不再补记；2 月按扣费日 31 落到月末
    result = service.record_expected(db, it_user, service.ChargeBatch(month='2026-11', account_ids=[a['id'], b['id'], c['id']]))
    assert result['created'] == 1 and result['items'][0]['currency'] == 'CNY'
    feb = service.record_expected(db, it_user, service.ChargeBatch(month='2027-02', account_ids=[a['id']]))
    assert feb['items'][0]['bill_date'] == '2027-02-28'
    assert len(service.list_charges(db, it_user, '2026-11', '2026-11')['items']) == 4
    service.delete_bill(db, it_user, first['id'])
    service.delete_account(db, it_user, a['id'], 1)
    assert service.list_charges(db, it_user, '2026-01', '2027-12')['items'][0]['account_id'] == b['id']
    with pytest.raises(ValidationError):
        bill(month='2026-13')
    with pytest.raises(ValidationError):
        bill(kind='乱填')


def test_pause_resume_and_batch_import(setup):
    db, (it_user, *_) = setup
    a = service.create_account(db, it_user, payload(plan_name='Cursor Pro', start_date='2025-12-31'))
    data = payload(plan_name='Cursor Pro', start_date='2025-12-31').model_dump()
    service.update_account(db, it_user, a['id'], service.AccountUpdate(**{**data, 'status': '已停用'}, revision=1, change_effective_date='2026-04-01', change_note='项目暂停'))
    resumed = service.update_account(db, it_user, a['id'], service.AccountUpdate(**{**data, 'plan_name': 'Cursor Pro Plus', 'fee': Decimal('60')}, revision=2, change_effective_date='2026-06-01'))
    assert resumed['status'] == '使用中'
    events = [(c['event'], c['effective_date'], c['to_plan']) for c in service.history(db, it_user, a['id'])['changes']]
    assert events == [('恢复', '2026-06-01', 'Cursor Pro Plus'), ('暂停', '2026-04-01', 'Cursor Pro'), ('开始订阅', '2025-12-31', 'Cursor Pro')]

    items = [bill(month='2025-12', invoice_no='X-0002', plan_name='Cursor Pro'), bill(month='2026-01', invoice_no='X-0004', plan_name='Cursor Pro Plus', amount=Decimal('60')),
             bill(month='2026-01', invoice_no='X-0004', plan_name='重复')]
    result = service.create_bills(db, it_user, a['id'], service.BillBatch(items=items))
    assert result['created'] == 2 and result['skipped'] == ['X-0004']
    again = service.create_bills(db, it_user, a['id'], service.BillBatch(items=items[:1]))
    assert again['created'] == 0 and again['skipped'] == ['X-0002']

    rebuilt = service.create_plan_changes(db, it_user, a['id'], service.PlanChangeBatch(replace=True, items=[
        service.PlanChangeWrite(event='开始订阅', effective_date='2025-12-31', to_plan='Cursor Pro'),
        service.PlanChangeWrite(event='调整', effective_date='2026-01-31', from_plan='Cursor Pro', to_plan='Cursor Pro Plus')]))
    assert rebuilt['created'] == 2 and len(service.history(db, it_user, a['id'])['changes']) == 2
    with pytest.raises(ValidationError):
        service.PlanChangeWrite(event='乱填', effective_date='2026-01-01', to_plan='x')


def test_subscription_period_start_and_end(setup):
    db, (it_user, *_) = setup
    with pytest.raises(ValidationError):
        payload(start_date='2026-05-01', end_date='2026-04-30')
    ended = service.create_account(db, it_user, payload(start_date='2025-12-31', end_date='2026-06-30', status='已停用'))
    assert ended['end_date'] == '2026-06-30'
    assert [(c['event'], c['effective_date']) for c in service.history(db, it_user, ended['id'])['changes']] == [('暂停', '2026-06-30'), ('开始订阅', '2025-12-31')]
    live = service.create_account(db, it_user, payload(account='live@example.com', start_date='2026-01-01'))
    data = payload(account='live@example.com', start_date='2026-01-01').model_dump()
    service.update_account(db, it_user, live['id'], service.AccountUpdate(**{**data, 'end_date': '2026-11-15', 'status': '已停用'}, revision=1))
    assert service.history(db, it_user, live['id'])['changes'][0]['effective_date'] == '2026-11-15'
