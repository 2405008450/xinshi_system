"""中行手机端外币交易贯通付款登记及台账。测试数据完全创建在内存 SQLite。"""
from decimal import Decimal
from uuid import uuid4

import pytest

import finance_payment_screenshots as receipts
import incoming_payments as incoming
import translation_payment_service as service
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent
from translation_payment_confirmation import PaymentConfirmationWrite


AMOUNT = '93.69'


def _order(db, client, actor, currency, registered):
    order = project(db, client, currency, fixed=True, currency=currency)
    charge = order.customer_charge_items[0]
    charge.total_excl_tax = charge.total_incl_tax = Decimal(AMOUNT)
    db.commit()
    independent(db, actor, order)
    if registered:
        confirmation = PaymentConfirmationWrite(
            is_paid=True, payment_option='full', payment_account='赵震锋中行',
            payment_timing=dict(date='2026-11-27'), full_payment_amount=AMOUNT,
            full_payment_currency=currency, full_payment_total_key=f'excl:{currency}')
        service.save(db, order, [], service.read(db, order)['version'], actor.id, confirmation)
        db.commit()
    return order


@pytest.mark.parametrize('registered', [False, True], ids=['outstanding', 'registered'])
@pytest.mark.parametrize('code,title', [('USD','收入金额（美元/汇）'), ('EUR','收入金额(欧元/汇）')])
def test_boc_foreign_never_counts_another_currency(context, registered, code, title):
    _, db, clients, _, actor = context
    client = clients[0]
    foreign = _order(db, client, actor, code, registered)
    other_fx = _order(db, client, actor, 'EUR' if code=='USD' else 'USD', registered)
    cny = _order(db, client, actor, 'CNY', registered)
    original = service.read(db, foreign)
    original_fx = service.read(db, other_fx)
    other = service.read(db, cny)

    def balance(order):
        current, = [u for u in incoming.candidates(db, actor, summary=True) if u['id'] == str(order.id)]
        assert len(current['balances']) == 1, current['balances']
        values, = current['balances']
        return values

    prior = balance(cny)
    assert prior['currency'] == 'CNY'
    initial = balance(foreign)
    assert initial['currency'] == code and Decimal(initial['amount']) == Decimal(AMOUNT)
    image = uuid4()
    data = [[title], [AMOUNT], ['对方名称', client.client_name], ['交易时间', '2026/11/27 19:47:14']]
    table = {'rows': [[{'text': text} for text in line] for line in data]}
    receipt = receipts.Receipt(account='zzf_boc', created_by=actor.id, content='test', results={str(image): table})
    db.add(receipt)
    db.flush()
    counts = incoming.process(db, actor, receipt, image, table)
    db.commit()

    row, = incoming.records(db)
    assert row.get('target'), row.get('reason')
    assert row['target']['id'] == str(foreign.id)
    assert row['currency'] == code and row['amount'] == AMOUNT
    assert counts['booked'] == int(not registered) and counts.get('linked', 0) == int(registered)
    state = service.read(db, foreign)
    assert state['payments'] == [] and state['confirmation']['full_payment_currency'] == code
    assert state['confirmation']['full_payment_amount'] == AMOUNT
    if registered:
        assert not incoming.index(db)
        assert row['registered_link']['currency'] == code
        assert state['version'] == original['version']
    else:
        assert set(incoming.index(db)) == {str(foreign.id)}
        assert state['confirmation']['incoming_matched']
    current = balance(foreign)
    assert current['currency'] == code and current['received'] == AMOUNT and current['remaining'] == '0.00'
    assert service.read(db, other_fx) == original_fx
    assert balance(cny) == prior and service.read(db, cny) == other
