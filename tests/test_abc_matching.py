"""农行手机版。模拟 OCR 原表，使用内存 SQLite 真实的应收、实付与价格窗口。"""
from datetime import datetime
from decimal import Decimal

import pytest

import icbc_matching as bank
import icbc_receipt
import incoming_payments as incoming
import translation_payment_service as service
from models import FinancePayment
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_mobile_receipt_matching import table, upload
from tests.test_translation_payment_filters import independent, paid
from translation_payment_confirmation import PaymentConfirmationWrite


ACCOUNT = 'zzf_abc'
METHOD = '赵震锋农行'
AMOUNT = '1234.50'


@pytest.fixture(autouse=True)
def business_clock(monkeypatch):
    monkeypatch.setattr(icbc_receipt, 'now', lambda: datetime(2026, 12, 17, 18, tzinfo=incoming.ZONE))


def statement(payer, amount='＋￥１，２３４．５０００'):
    return table(['明细查询'], ['交易金额', amount], ['交易时间', '2026-11-27 15:33:00'],
                 ['交易摘要', '代付'], ['对方户名', payer], ['对方账户', '0000000000000123'],
                 ['交易类型', '转账'], ['交易附言', '项目费用'])


def order_for(db, actor, client, number, amount=AMOUNT, currency='CNY'):
    order = project(db, client, number, fixed=True, currency=currency)
    charge = order.customer_charge_items[0]
    charge.total_excl_tax = charge.total_incl_tax = Decimal(amount)
    independent(db, actor, order)
    return order


def test_abc_direct_only_cny_and_same_receipt_not_counted_twice(context):
    _, db, clients, _, actor = context
    client = clients[0]
    order = order_for(db, actor, client, '101')
    usd = order_for(db, actor, client, '102', currency='USD')
    for attempt in range(2):
        counts, (row,) = upload(db, actor, ACCOUNT, statement(client.client_name))
        assert row['currency'] == 'CNY' and row['amount'] == AMOUNT
        assert row['at'] == '2026-11-27T15:33:00+08:00'
        assert row['transaction_remark'] == '项目费用'
        assert row['target']['roots'] == [str(order.id)] and not row.get('registered_link')
        assert counts['booked'] == 1 - attempt and counts['retained'] == attempt
        assert len(incoming.records(db)) == 1
        assert len(incoming.parts(incoming.index(db)[str(order.id)])) == 1
        saved = service.read(db, order)['confirmation']
        assert saved['payment_account'] == METHOD and saved['full_payment_amount'] == AMOUNT
        assert saved['full_payment_currency'] == 'CNY' and saved['is_paid']
        assert '赵震锋农行（手机版）' in saved['receipt_proofs']
        assert not service.read(db, usd)['confirmation']['is_paid']


def test_abc_identical_unpaid_units_need_manual_choice(context):
    _, db, clients, _, actor = context
    for number in ['101', '102']:
        order_for(db, actor, clients[0], number)
    counts, (row,) = upload(db, actor, ACCOUNT, statement(clients[0].client_name))
    assert '2 个' in row['reason'] and '人工' in row['reason']
    assert not row.get('target') and counts['booked'] == 0 and not incoming.index(db)


def test_abc_currency_or_direction_uncertain_cannot_pay_matching_order(context):
    _, db, clients, _, actor = context
    order = order_for(db, actor, clients[0], '106')
    foreign = statement(clients[0].client_name)
    foreign['rows'].append([{'text': '交易币种'}, {'text': '美元'}])
    for data in (foreign, statement(clients[0].client_name, '1,234.50')):
        counts, (row,) = upload(db, actor, ACCOUNT, data)
        assert row.get('reason') and not row.get('fingerprint')
        assert not row.get('target') and not counts.get('linked') and counts['booked'] == 0
        assert not service.read(db, order)['confirmation']['is_paid']


def test_abc_deposit_on_range_end_only_links_existing_payment(context):
    _, db, clients, _, actor = context
    order = order_for(db, actor, clients[0], '103')
    before = paid(db, actor, order, [dict(stage_type='deposit', payment_method=METHOD, actual_amount='125.75',
                                         payment_timing=dict(start='2026-11-24', end='2026-11-27'))])
    expected = f"translation:project:{order.id}:{before['payments'][0]['id']}"
    for attempt in range(2):
        counts, (row,) = upload(db, actor, ACCOUNT, statement('模拟代付人', '+125.7500'))
        link = row['registered_link']
        assert link['payment_id'] == expected and link['method'] == METHOD
        assert link['currency'] == 'CNY' and link['is_range'] and link['stage'] == 'deposit'
        assert row['reason'] == bank.PENDING
        assert counts['booked'] == 0 and counts.get('linked', 0) == 1 - attempt
        assert len(incoming.records(db)) == 1 and not incoming.index(db)
        assert db.query(FinancePayment).count() == 1
        assert service.read(db, order)['version'] == before['version']
        unit, = incoming.candidates(db, actor, summary=True)
        assert unit['received'] == '125.75'


def test_abc_identical_registered_instalments_require_manual_choice(context):
    _, db, clients, _, actor = context
    order = order_for(db, actor, clients[0], '104')
    paid(db, actor, order, [dict(stage_type=stage, payment_method=METHOD, actual_amount='125.75',
                                 payment_timing=dict(date='2026-11-22')) for stage in ('deposit', 'mid')])
    counts, (row,) = upload(db, actor, ACCOUNT, statement('模拟代付人', '+125.75'))
    assert '2 条付款登记' in row['reason'] and '人工' in row['reason']
    assert not row.get('target') and not counts.get('linked') and not incoming.index(db)
    assert db.query(FinancePayment).count() == 2


@pytest.mark.parametrize('method,currency,amount,timing,reason', [
    (METHOD, 'CNY', AMOUNT, dict(date='2026-11-21'), '超过5'),
    (METHOD, 'CNY', AMOUNT, dict(start='2026-11-25', end='2026-11-26'), '付款区间'),
    (METHOD, 'CNY', '1200.00', dict(date='2026-11-27'), '整百'),
    ('赵震锋中行', 'CNY', AMOUNT, dict(date='2026-11-27'), METHOD),
    (METHOD, 'USD', AMOUNT, dict(date='2026-11-27'), 'CNY'),
    (METHOD, 'EUR', AMOUNT, dict(date='2026-11-27'), 'CNY'),
], ids=['six-days', 'outside-range', 'round-hundred', 'different-bank', 'usd', 'eur'])
def test_abc_ineligible_registrations_remain_unlinked(context, method, currency, amount, timing, reason):
    _, db, clients, _, actor = context
    order = order_for(db, actor, clients[0], '105', amount, currency)
    payment = PaymentConfirmationWrite(
        is_paid=True, payment_option='full', payment_account=method, payment_timing=timing,
        full_payment_amount=amount, full_payment_currency=currency, full_payment_total_key='excl:' + currency)
    service.save(db, order, [], service.read(db, order)['version'], actor.id, payment)
    db.commit()
    before = service.read(db, order)
    counts, (row,) = upload(db, actor, ACCOUNT, statement(clients[0].client_name, '+' + amount))
    assert reason in row['reason'] and row['currency'] == 'CNY'
    assert not row.get('target') and not row.get('registered_link')
    assert counts['booked'] == 0 and not counts.get('linked') and not incoming.index(db)
    assert service.read(db, order) == before
