"""个人银行进账与价格窗口登记的原始款项核对，只使用内存 SQLite。"""
from uuid import uuid4

import pytest
from sqlalchemy import event
from fastapi import HTTPException

from icbc_payment_plans import payment_plans
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid


ACCOUNT = '赵震锋工行'
DAY = '2026-12-17'


def unit(module, client, *roots, board=None, mode='individual'):
    return dict(module=module, client=str(client), roots=list(map(str, roots)), board=board,
                paymentMethod=mode, special=mode == 'special', billingMonth='2026-11')


def full(amount='500', **kwargs):
    data = dict(is_paid=True, payment_option='full', payment_account=ACCOUNT,
                payment_timing=dict(date=DAY), full_payment_amount=amount)
    return dict(confirmation={**data, **kwargs}, payments=[])


def test_payment_status_without_receipts_and_after_link(context, monkeypatch):
    import incoming_payments
    from finance_payment_screenshots import payment_status
    _, db, clients, _, actor = context
    first, second = [project(db, clients[0], str(n), fixed=True) for n in range(2)]
    independent(db, actor, first, second)
    paid(db, actor, first, [
        dict(stage_type='deposit', actual_amount=100, payment_method=ACCOUNT, payment_timing=dict(date=DAY)),
        dict(stage_type='mid', actual_amount=50, payment_method=ACCOUNT, payment_timing=dict(date=DAY))])
    units = incoming_payments.candidates(db, actor, clients[0].id, summary=True)
    monkeypatch.setattr(incoming_payments,'candidates',lambda *args,**kwargs: units)
    rows = payment_status(db, actor)
    assert {r['orderNo'] for r in rows if r['status']=='未登记付款'} == {second.order_no}
    assert sorted(r['amount'] for r in rows if r['status']=='已人工登记付款（待流水进账核对）') == ['100.00','50.00']
    deposit = next(p for p in payment_plans(db,units) if p['stage']=='deposit')
    monkeypatch.setattr(incoming_payments,'records',lambda db: [
        dict(target=deposit['unit'],registered_link={'payment_id':deposit['payment_id']})])
    assert [r['amount'] for r in payment_status(db,actor) if r.get('amount')] == ['50.00']


def test_incomplete_receipt_visible_only_in_payment_status():
    from icbc_payment_plans import _entries
    registration = full(payment_account='', payment_timing=None)
    assert not list(_entries({},'source',registration))
    row, = _entries({},'source',registration,include_incomplete=True)
    assert row['amount']=='500.00' and 'start_date' not in row


def test_translation_payment_sources_and_numbered_details(context):
    import incoming_payments
    from translation_payment_confirmation import PaymentConfirmationWrite
    import translation_payment_service as service

    _, db, clients, _, actor = context
    client = clients[0]
    first, second, third = [project(db, client, str(n), fixed=True) for n in range(3)]
    independent(db, actor, first, second, third)
    timing = dict(date=DAY, time='08:45', transfer=dict(date='2026-12-09', method='微信支付',
                                                       name='测试中转人', recipient=actor.id))
    service.save(db, first, [], service.read(db, first)['version'], actor.id, PaymentConfirmationWrite(
        **full(payment_timing=timing)['confirmation']))
    saved = paid(db, actor, second, [
        dict(stage_type='deposit', planned_amount=110, actual_amount=100, payment_method=ACCOUNT,
             payment_timing=dict(start=DAY, end=DAY)),
        dict(stage_type='mid', actual_amount=50, payment_method=ACCOUNT,
             payment_timing=dict(date=DAY)),
        dict(stage_type='mid', actual_amount=150, payment_method=ACCOUNT,
             payment_timing=dict(start='2026-12-16', end=DAY)),
        dict(stage_type='final', actual_amount=200, payment_method=ACCOUNT,
             payment_time='2026-12-16T17:30:00Z')])
    paid(db, actor, third, [dict(stage_type='deposit', planned_amount=300, payment_method=ACCOUNT,
                                 payment_timing=dict(date=DAY))])
    units = incoming_payments.candidates(db, actor, client.id, summary=True)
    entries = payment_plans(db, units)
    assert len(entries) == 5
    single, = [p for p in entries if p['stage'] == 'full']
    assert single['payment_id'] == f'translation:project:{first.id}:full'
    assert single['time'] == '08:45:00' and single['amount'] == '500.00' and single['start_date'] == DAY
    details = [p for p in entries if p['unit']['id'] == str(second.id)]
    assert [p['stage_label'] for p in details] == ['定金', '第1次进度款', '第2次进度款', '尾款']
    assert [p['is_range'] for p in details] == [True, False, True, False]
    assert [p['amount'] for p in details] == ['100.00', '50.00', '150.00', '200.00']
    assert details[0]['payment_id'].endswith(saved['payments'][0]['id'])
    assert details[1]['time'] is None and details[-1]['time'] == '01:30:00'
    assert all(p['end_date'] == DAY and p['method'] == ACCOUNT for p in entries)
    assert details[2]['start_date'] == '2026-12-16'

    # 付款在合并单元的非首个项目上，按原项目绑定，批量读取不随单元数量增加查询。
    groups = [unit('translation', client.id, third.id, first.id, mode=mode)
              for mode in ['monthly', 'sub_client']]
    queries = []

    def trace(conn, cursor, statement, params, context, many):
        queries.append(statement)

    event.listen(db.get_bind(), 'before_cursor_execute', trace)
    try:
        rows = payment_plans(db, groups)
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', trace)
    assert len(queries) == 2
    assert [p['unit'] for p in rows] == groups
    assert {p['payment_id'] for p in rows} == {single['payment_id']}


def test_translation_special_uses_own_period_not_original_project(context):
    from customer_statement_workspace import StatementWorkspace

    _, db, clients, _, actor = context
    client = clients[0]
    order = project(db, client, fixed=True)
    paid(db, actor, order, [dict(stage_type='deposit', actual_amount=40, payment_method=ACCOUNT,
                                 payment_timing=dict(date=DAY))])
    db.add(StatementWorkspace(client_id=client.id, payload={
        'boards': [dict(id='board', period_number=2, status='active')],
        'special_payments': {'2026-10:2': full('11'), '2026-11:1': full('12'), '2026-11:2': full('13'),
                             '2026-11:0': full('14', incoming_matched=True)}}))
    db.flush()
    target = unit('translation', client.id, order.id, board='board', mode='special')
    row, = payment_plans(db, [target])
    assert row['payment_id'] == f'translation:special:{client.id}:2026-11:2:full'
    assert row['amount'] == '13.00'


def test_translation_instalment_currency_requires_recorded_payment_basis(context):
    import translation_payment_service as service
    from customer_statement_workspace import StatementWorkspace
    from translation_payment_confirmation import PaymentConfirmationWrite

    _, db, clients, _, actor = context
    client = clients[0]
    order = project(db, client, '090', fixed=True, currency='USD')
    independent(db, actor, order)
    deposit = dict(stage_type='deposit', payment_timing=dict(date=DAY), payment_method='赵震锋中行',
                   actual_amount='93.69')
    final = dict(deposit, stage_type='final', actual_amount='406.31')
    target = unit('translation', client.id, order.id)
    target['balances'] = [dict(currency='USD', amount='500.00')]
    before = paid(db, actor, order, [deposit])
    # 订单报价是美元，定金登记并未确认美元币种。
    assert not any(p['currency'] == 'USD' for p in payment_plans(db, [target]))
    conf = PaymentConfirmationWrite(is_paid=True, payment_option='deposit', full_payment_currency='USD',
                                    full_payment_total_key='excl:USD', revision=before['confirmation']['revision'])
    service.save(db, order, [service.ProjectPayment(**p) for p in (deposit, final)],
                 before['version'], actor.id, conf)
    db.commit()
    assert {(p['stage'], p['currency']) for p in payment_plans(db, [target])} == {
        ('deposit', 'USD'), ('final', 'USD')}
    # 笔译特殊结算复用原表单。仅有尾款汇总的那一期确认美元，其他期次的隐藏字段不可代替确认。
    base = dict(is_paid=True, payment_option='deposit', full_payment_currency='USD')
    db.add(StatementWorkspace(client_id=client.id, payload={'special_payments': {
        '2026-11:1': dict(confirmation=base, payments=[deposit]),
        '2026-11:2': dict(confirmation=dict(base, full_payment_source='details', full_payment_amount='500.00'),
                          payments=[deposit, final])}}))
    db.flush()
    units = [dict(target, special=True, settlementPeriodNumber=n) for n in [1, 2]]
    registered = payment_plans(db, units)
    assert [(p['unit']['settlementPeriodNumber'], p['stage']) for p in registered if p['currency'] == 'USD'] == [
        (2, 'deposit'), (2, 'final')]


@pytest.mark.parametrize('module', ['annotation', 'recruitment', 'interpretation'])
def test_project_and_board_payment_precedence(environment, monkeypatch, module):
    import business_finance as finance
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from tests.test_business_finance_workspace import seed
    from tests.test_interpretation_settlement_settings import seed as oral_seed

    if module == 'interpretation':
        db, actor, client, _, projects = oral_seed(environment, monkeypatch)
        order = projects[0]
        record = db.query(Finance).filter_by(project_id=order.id).one()
        record.payload = {**record.payload, 'payment_registration': full('400', full_payment_currency='USD')}
    else:
        db, (actor, *_) = environment
        client, annotation, recruitment = seed(db)
        order = annotation if module == 'annotation' else recruitment
        payload = finance.record(db, module, order.id).payload
        payload['payment_registration'] = full('400', full_payment_currency='USD')
        finance.append(db, module, order, payload, actor)
    db.commit()
    target = unit(module, client.id, order.id)
    row, = payment_plans(db, [target])
    assert row['payment_id'] == f'{module}:project:{order.id}:full' and row['amount'] == '400.00'
    assert row['currency'] == 'USD'
    detail = dict(stage_type='deposit', id=str(uuid4()), payment_method=ACCOUNT, actual_amount='99',
                  payment_timing=dict(start='2026-12-15', end=DAY))
    other = dict(detail, id=str(uuid4()), stage_type='mid', currency='USD')
    registration = dict(confirmation=dict(is_paid=True, payment_option='deposit'), payments=[
        dict(detail, currency='CNY'), other, dict(detail, id=str(uuid4()), incoming_matched=True), dict(detail, actual_amount=None),
        dict(detail, payment_timing={'start': DAY}), dict(detail, payment_method=' ')])
    boards = [dict(id=mode, group=module + ':test', status='active', mode=mode,
                   statement=dict(rows=[dict(root_id=str(order.id))]), payment_registration=registration)
              for mode in ['special', 'monthly', 'sub_client']]
    db.add(Finance(client_id=client.id, payload={'_oral_workspace': {'boards': boards}}))
    db.flush()
    units = [unit(module, client.id, order.id, mode=b['mode'], board=b['id']) for b in boards]
    entries = payment_plans(db, units)
    assert len(entries) == 2 * len(boards)
    for board in boards:
        entry, usd = [p for p in entries if p['unit']['board'] == board['id']]
        assert entry['currency'] == 'CNY' and usd['currency'] == 'USD'
        assert usd['stage'] == 'mid' and entry['amount'] == usd['amount']
        assert entry['payment_id'] == f"{module}:board:{board['id']}:{detail['id']}"
        assert entry['stage'] == 'deposit' and entry['amount'] == '99.00' and entry['is_range']


@pytest.mark.parametrize('stage,amount', [('deposit', '123.45'), ('full', '530.00')])
def test_icbc_process_links_registered_payment_without_double_counting(context, stage, amount):
    import finance_payment_screenshots as receipts
    import incoming_payments as incoming
    import translation_payment_service as service
    from icbc_matching import PENDING
    from models import FinancePayment
    from tests.test_icbc_receipt import receipt as parsed_table
    from translation_payment_confirmation import PaymentConfirmationWrite

    _, db, clients, _, actor = context
    order = project(db, clients[0], '100', fixed=True)
    independent(db, actor, order)
    if stage == 'full':
        data = full(amount, payment_timing=dict(date='2026-11-25'), full_payment_total_key='incl:CNY')
        with pytest.raises(HTTPException) as mismatch:
            service.save(db, order, [], service.read(db, order)['version'], actor.id,
                         PaymentConfirmationWrite(**data['confirmation']))
        assert mismatch.value.status_code==422 and '不匹配' in mismatch.value.detail
        db.rollback()
        data['confirmation']['mismatch_reason']='客户按含税价支付，实际计费口径不同'
        service.save(db, order, [], service.read(db, order)['version'], actor.id,
                     PaymentConfirmationWrite(**data['confirmation']))
    else:
        paid(db, actor, order, [dict(stage_type=stage, actual_amount=amount, payment_method=ACCOUNT,
                                     payment_timing=dict(start='2026-11-22', end='2026-11-26'))])
    db.commit()
    original = service.read(db, order)
    initial, = incoming.candidates(db, actor, summary=True)
    assert initial['received'] == amount
    image = uuid4()
    table = parsed_table('+' + amount, amount, '2026-11-26 15:33:31')
    receipt = receipts.Receipt(account='zzf_icbc', created_by=actor.id, content='test', results={str(image): table})
    db.add(receipt)
    db.flush()
    counts = incoming.process(db, actor, receipt, image, table)
    db.commit()
    assert counts['linked'] == 1 and counts['booked'] == 0
    row, = incoming.records(db)
    assert row['target']['key'] == initial['key'] and row['reason'] == PENDING
    detail = original['payments'][0]['id'] if stage == 'deposit' else 'full'
    payment_id = f'translation:project:{order.id}:{detail}'
    assert row['registered_link']['payment_id'] == payment_id

    def verify_original():
        assert str(order.id) not in incoming.index(db)
        current, = incoming.candidates(db, actor, summary=True)
        assert current['received'] == amount and current['balances'] == initial['balances']
        assert db.query(FinancePayment).count() == len(original['payments'])
        state = service.read(db, order)
        assert state['version'] == original['version'] and state['payments'] == original['payments']
        return state['confirmation'].get('incoming_reviews') or []

    review, = verify_original()
    assert review['payment_id'] == payment_id and review['reason'] == PENDING
    incoming.review(db, actor, receipt, image, row['line'], initial['key'], '', 'review', match_note='核对实付')
    db.commit()
    confirmed, = verify_original()
    assert confirmed['reviewer'] == actor.full_name and confirmed['match_note'] == '核对实付'
    incoming.review(db, actor, receipt, image, row['line'], None, confirmed['reviewed_at'], 'cancel')
    db.commit()
    assert verify_original() == []
