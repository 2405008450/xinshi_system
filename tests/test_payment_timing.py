import pytest
from pydantic import ValidationError
from tests.test_chat_participant_access import environment
from tests.test_translation_payments import project
from translation_payment_service import ProjectPayment, PaymentWrite, read
from translation_payment_confirmation import PaymentConfirmationWrite
from routers.translation_payments import write


def test_payment_timing_roundtrip(environment):
    db, (actor, recipient, _) = environment
    order = project(db, actor)
    via = dict(date='2026-12-01', method='微信支付', recipient=str(recipient.id), name='同事')
    timing = dict(start='2026-12-02', end='2026-12-05', transfer=via)
    payment = dict(payment_method='转账', actual_amount='30', payment_timing=timing, proofs='客户备注')
    result = write(order.id, PaymentWrite(version=read(db, order)['version'], payments=[payment]), db, actor)
    detail = read(db, order)['payments'][0]
    assert detail['payment_time'] is None
    assert detail['proofs'] == '客户备注'
    assert detail['payment_timing']['transfer']['recipient'] == str(recipient.id)
    assert detail['payment_timing']['end'] == timing['end']
    detail['payment_timing'] = dict(date='2026-12-06')
    write(order.id, PaymentWrite(version=result['version'], payments=[detail]), db, actor)
    saved = read(db, order)['payments'][0]
    assert saved['payment_timing']['date'] == '2026-12-06'
    assert saved['payment_timing']['time'] is None
    assert saved['payment_timing']['transfer'] is None


def test_full_payment_timing(environment):
    db, (actor, recipient, _) = environment
    order = project(db, actor)
    timing = dict(date='2026-12-10', time='18:30:00', transfer=dict(
        start='2026-12-01', end='2026-12-08', method='其他平台', recipient=str(recipient.id), name='同事'))
    confirmation = dict(is_paid=True, payment_option='full', payment_account='银行转账',
                        payment_timing=timing, full_payment_amount='100', mismatch_reason='测试')
    write(order.id, PaymentWrite(version=read(db, order)['version'], payments=[], confirmation=confirmation), db, actor)
    saved = read(db, order)['confirmation']['payment_timing']
    assert saved['time'] == '18:30:00'
    assert saved['transfer']['method'] == '其他平台'


@pytest.mark.parametrize('timing', [
    {}, {'start':'2026-12-01'}, {'start':'2026-12-02','end':'2026-12-01'},
    {'date':'2026-12-01','start':'2026-12-01','end':'2026-12-10'},
    {'date':'2026-12-01','transfer':{'method':'微信支付','date':'2026-12-01'}},
])
def test_invalid_payment_period(timing):
    with pytest.raises(ValidationError):
        ProjectPayment(payment_timing=timing, payment_method='银行转账')


def test_payment_method_required():
    with pytest.raises(ValidationError):
        ProjectPayment(payment_timing={'date':'2026-12-01'})
    with pytest.raises(ValidationError):
        PaymentConfirmationWrite(is_paid=True, payment_option='full', payment_timing={'date':'2026-12-01'})


@pytest.mark.parametrize('option', ['full','deposit'])
def test_business_payment_registration_keeps_transfer(option):
    from decimal import Decimal
    from business_finance_payment import apply_registration, history_snapshot
    timing = dict(start='2026-12-01', end='2026-12-03', transfer=dict(
        date='2026-11-30', method='微信支付', recipient='11111111-1111-4111-8111-111111111111', name='同事'))
    confirmation = dict(is_paid=True, payment_option=option, payment_account='转账')
    payments = []
    if option == 'full':
        confirmation.update(full_payment_amount='100', payment_timing=timing)
    else:
        payments.append(dict(payment_method='转账', actual_amount='30', payment_timing=timing, currency='CNY'))
    payload = dict(settlement={}, payment_registration=dict(confirmation=confirmation, payments=payments))
    apply_registration(payload, {'CNY':Decimal('100')})
    snapshot = history_snapshot(payload)
    saved = snapshot if option == 'full' else snapshot['payment_details'][0]
    assert saved['payment_timing']['transfer']['name'] == '同事'
    assert saved['payment_timing']['end'] == timing['end']
