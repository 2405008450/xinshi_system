import pytest
from pydantic import ValidationError
from tests.test_chat_participant_access import environment
from tests.test_translation_payments import project
from translation_payment_service import ProjectPayment, PaymentWrite, read
from translation_payment_confirmation import PaymentConfirmationWrite
from routers.translation_payments import write


@pytest.mark.parametrize('clock', ['14:15:00', '14:45:45', None])
def test_plan_and_full_payment_clocks_are_independent(clock):
    planned = dict(date='2026-12-24', time='14:15:00')
    actual = dict(date='2026-12-24', time=clock, start=None, end=None)
    data = PaymentConfirmationWrite(is_paid=True, payment_option='full', payment_account='LULU微信',
        payment_timing=actual, full_payment_amount='400',
        payment_plan=dict(mode='once', currency='CNY', total='400',
                          items=[dict(stage='full', amount='400', timing=planned)]))
    assert data.payment_plan.items[0].timing.time == '14:15:00'
    assert data.payment_timing.time == clock


@pytest.mark.parametrize('timing,message', [
    (dict(date='2026-12-24', time='24:60:01'), '时分秒'),
    (dict(date='2026-12-24', end='2026-12-22'), '同时存在'),
    (dict(start='2026-12-24', end='2026-12-22'), '不能早于'),
])
def test_payment_error_explains_actual_problem(timing,message):
    with pytest.raises(ValidationError, match=message):
        PaymentConfirmationWrite(payment_timing=timing)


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


def test_transfer_project_lookup_and_receipt(environment):
    from datetime import datetime
    from routers.translation_payments import transfer_projects
    from icbc_payment_plans import _entries
    db, (actor, _, _) = environment
    order = project(db, actor)
    order.customer_reception_time = datetime(2026, 12, 1, 10, 20)
    db.commit()
    result = transfer_projects('translation', '12-01 付款 TP', 0, db, actor)
    snapshot, = result['items']
    assert snapshot['received_at'] == '2026-12-01T10:20:00+08:00'
    assert snapshot['project_id'] == str(order.id)
    via = dict(date='2026-12-02', method='测试工作微信', channel='微信支付')
    timing = dict(date='2026-12-03', transfer=via)
    with pytest.raises(ValidationError):
        ProjectPayment(payment_timing=timing, payment_method='LULU微信')
    via.update(project=snapshot, operator_name='测试', payer_account='测试公司微信',
               date='2026-12-04', remark='负责人先行垫付')
    payment = dict(payment_method='LULU微信', actual_amount='30', payment_timing=timing)
    write(order.id, PaymentWrite(version=read(db, order)['version'], payments=[payment]), db, actor)
    saved = read(db, order)
    transfer = saved['payments'][0]['payment_timing']['transfer']
    assert transfer['project'] == snapshot and transfer['method'] == via['method']
    entry, = _entries({}, 'test', saved)
    assert entry['transfer_operator'] == '测试' and entry['transfer_order'] == order.order_no
    assert transfer['payer_account'] == '测试公司微信'
    assert transfer['date']=='2026-12-04' and transfer['remark']=='负责人先行垫付'
    assert entry['method'] == 'LULU微信' and entry['start_date'] == '2026-12-03'


@pytest.mark.parametrize('module', ['translation', 'interpretation', 'annotation', 'recruitment'])
def test_transfer_search_modules(environment, module):
    from routers.translation_payments import transfer_projects
    db, (actor, _, _) = environment
    assert transfer_projects(module, '不存在的项目', 0, db, actor) == dict(items=[], has_more=False)


@pytest.mark.parametrize('full', [True, False])
def test_manager_proof_is_separate_and_retained(environment, full):
    from uuid import UUID
    from tests.test_editor_screenshots import png
    from editor_screenshot_service import save_image, signed_reference
    from editor_screenshot_models import EditorScreenshot
    db, (actor, _, _) = environment
    order = project(db, actor)
    image_id = UUID(save_image(db, actor.id, png(), 'image/png', 'chat')['id'])
    proof = '经理转款 ' + signed_reference(image_id)
    via = dict(date='2026-12-02', method='测试工作微信', channel='微信支付', proofs=proof,
               project=dict(module='translation', project_id=order.id, order_no=order.order_no,
                            client_name='测试客户', project_name=order.project_name))
    fields = dict(payment_timing=dict(date='2026-12-03', transfer=via), proofs='客户凭证', receipt_proofs='公司凭证')
    data = dict(payments=[], version=read(db, order)['version'])
    if full:
        data['confirmation'] = dict(**fields, is_paid=True, payment_option='full', payment_account='LULU微信',
                                    full_payment_amount='100', mismatch_reason='测试')
    else:
        data['payments'] = [dict(**fields, payment_method='LULU微信', actual_amount='100')]
    write(order.id, PaymentWrite(**data), db, actor)
    db.expire_all()
    saved = read(db, order)
    row = saved['confirmation'] if full else saved['payments'][0]
    assert row['payment_timing']['transfer']['proofs'] == proof
    assert (row['proofs'], row['receipt_proofs']) == ('客户凭证', '公司凭证')
    assert db.get(EditorScreenshot, image_id).expires_at is None
    from icbc_payment_plans import _entries
    from uuid import uuid4
    customer = uuid4()
    row['proofs'] = signed_reference(customer)
    plan, = _entries({}, 'test', saved)
    assert plan['proof_images'] == [str(image_id)]
    assert plan['customer_proof_images'] == [str(customer)]
    row['payment_timing']['transfer'].pop('proofs')
    assert not next(_entries({}, 'test', saved))['proof_images']
    row['payment_timing'].pop('transfer')
    assert next(_entries({}, 'test', saved))['proof_images'] == [str(customer)]
