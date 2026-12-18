"""查询结算单元的金额、付款阶段和项目类型回归，使用内存 SQLite。"""
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import event

import finance_payment_screenshots as receipts
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid


def test_merged_amounts_do_not_replace_or_pollute_reference_rows():
    unit = {'special': False, 'amount': '285.00', 'received': '85.00'}
    members = [
        {'order_no': 'A', 'totals_incl_tax': {'CNY': '100'}, 'discounted_totals': {'incl_tax': '95'},
         'adjusted_total_incl_tax': '85'},
        {'order_no': 'B', 'totals_incl_tax': {'CNY': '200'}},
    ]
    rows = incoming.references(unit, members, [{'stage_type': 'deposit', 'actual_amount': '85'}])
    amounts = {r['label']: r['amount'] for r in rows}
    assert amounts['应收金额'] == '285.00'
    assert amounts['含税折后金额合计'] == '295.00'
    assert amounts['含税手工调整后金额合计'] == '285.00'
    assert amounts['含税手工调整后金额合计－实收金额'] == '200.00'
    assert amounts['定金 · 实际付款金额'] == '85.00'


def test_options_after_auto_credit_and_batch_installments(context, monkeypatch):
    _, db, clients, _, actor = context
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 19, tzinfo=incoming.ZONE))
    client = clients[0]
    auto, partial, finished = [project(db, client, str(i), fixed=True) for i in range(3)]
    independent(db, actor, auto, partial, finished)
    paid(db, actor, partial, [
        {'stage_type': 'deposit', 'planned_amount': 100, 'actual_amount': 90},
        {'stage_type': 'mid', 'planned_amount': 110, 'actual_amount': 105},
    ])
    paid(db, actor, finished, [], option='full')
    target = next(o for o in incoming.candidates(db, actor, client.id) if o['id'] == str(auto.id))
    image = uuid4()
    table = {'rows': [[{'text': text} for text in row] for row in [
        ['对方户名', '交易时间', '收入'], [client.client_name, '2026-12-16 12:00:00', target['amount']]]]}
    receipt = receipts.Receipt(account='gz_gf', created_by=actor.id, content='test', results={str(image): table})
    db.add(receipt)
    db.flush()
    assert incoming.process(db, actor, receipt, image, table)['booked'] == 1
    db.commit()

    queries = []

    def capture(conn, cursor, statement, params, context, many):
        if 'JOIN finance_payment ON' in statement and 'finance_payment.planned_amount' in statement:
            queries.append(statement)

    event.listen(db.get_bind(), 'before_cursor_execute', capture)
    try:
        result = incoming.review(db, actor, receipt, image, 2, None, '', 'options', include_paid=True)
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', capture)
    assert len(queries) == 1
    choices = {row['id']: row for row in result['options']}
    assert set(choices) == {str(auto.id), str(partial.id)}
    assert choices[str(auto.id)]['received'] == '0.00' and len(result['paid']) == 1
    references = {ref['label']: ref['amount'] for ref in choices[str(partial.id)]['references']}
    assert references['定金 · 预定付款金额'] == '100.00'
    assert references['定金 · 实际付款金额'] == '90.00'
    assert references['第1次进度款 · 实际付款金额'] == '105.00'
    assert str(auto.id) in incoming.index(db)


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_board_payment_references_by_project_type(environment, monkeypatch, module):
    import business_finance as finance
    import business_finance_source as sources
    import interpretation_board_payments as boards
    import interpretation_customer_finance as oral
    import interpretation_statement_workspace as workspace
    from tests.test_business_finance_workspace import seed
    from tests.test_interpretation_settlement_settings import seed as oral_seed

    if module == 'interpretation':
        db, actor, client, _, projects = oral_seed(environment, monkeypatch)
        order, mode = projects[0], 'sub_client'
    else:
        db, (actor, *_) = environment
        monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
        client, annotation, recruitment = seed(db)
        order, mode = (annotation if module == 'annotation' else recruitment), 'monthly'
        payload = finance.record(db, module, order.id).payload
        if module == 'recruitment':
            order.order_no = 'HP-261101-901'
            payload['salary_pricing'] = False
        payload['rates'][0].update(quantity='10', amount='50')
        payload['settlement'].update(payment_method=mode, billing_month='2026-11', tax_basis='incl_tax')
        finance.append(db, module, order, payload, actor)
        db.commit()

    token = sources.MODULE.set(module)
    try:
        state = workspace.write(order.id, workspace.Write(
            revision=0, mode=mode, action='generate', months=['2026-11'],
            period_number=1 if mode == 'sub_client' else None), db, actor)
        board = state['documents'][0]
        data = boards.Write(revision=state['revision'], registration={
            'confirmation': {'is_paid': True, 'payment_option': 'deposit'},
            'payments': [{'stage_type': 'deposit', 'planned_amount': '7.50', 'actual_amount': '5.00'},
                         {'stage_type': 'mid', 'planned_amount': '0.01'},
                         {'stage_type': 'mid', 'planned_amount': '0.01'}]})
        boards.save(order.id, board['id'], data, mode, db, actor)
    finally:
        sources.MODULE.reset(token)
    candidates = incoming.candidates(db, actor, client.id, details=True, summary=True)
    current, = [row for row in candidates if row['board'] == board['id']]
    assert current['module'] == module and current['received'] == '5.00'
    references = {ref['label']: ref['amount'] for ref in current['references']}
    assert references['定金 · 预定付款金额'] == '7.50'
    assert references['定金 · 实际付款金额'] == '5.00'
    image = uuid4()
    receipt = receipts.Receipt(account='gz_gf', created_by=actor.id, content='test', results={str(image): {}})
    db.add(receipt)
    db.commit()
    args = dict(payer=client.client_name, at='2026-12-18', amount='0.01')
    choices = incoming.review(db, actor, receipt, image, 2, None, '', 'options', **args)
    option = next(o for o in choices if o['key'] == current['key'])
    assert [p['mid_no'] for p in option['mid_options']] == [1, 2, 3]
    incoming.review(db, actor, receipt, image, 2, current['key'], '', 'manual', stage='mid', mid_no=2,
                    signature=option['signature'], match_note='第二期到账', **args)
    db.commit()
    current = next(o for o in incoming.candidates(db, actor, client.id, details=True, summary=True)
                   if o['board'] == board['id'])
    assert current['received'] == '5.01'
    references = {ref['label']: ref['amount'] for ref in current['references']}
    assert references['第2次进度款 · 实际付款金额'] == '0.01'
    assert '第1次进度款 · 实际付款金额' not in references
