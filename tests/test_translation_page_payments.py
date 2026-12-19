"""笔译财务主表付款分批加载。只使用隔离内存库。"""
import json
from uuid import uuid4

import pytest
from sqlalchemy import event

import incoming_payments as incoming
import translation_customer_finance as finance
from icbc_payment_reviews import with_project_reviews
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_incoming_currency import payment, record
from tests.test_translation_payment_filters import independent, paid
from translation_document_requirements import save
from translation_payment_confirmation import TranslationPaymentConfirmation
from translation_payment_filters import translation_page_payments


def test_bank_scope_keeps_prior_receipts_and_registration_without_leaking_to_other_queries(environment):
    db, users = environment
    first, previous, other = map(str, (uuid4(), uuid4(), uuid4()))
    def target(root):
        return dict(module='translation', roots=[root], key=root, period='2026-11')

    record(db, users[0], [
        payment(target(previous), '20', 'deposit', 12, 'CNY'),
        payment(dict(target(first), prior_incoming='20', prior_unbilled=[previous]), '80', 'final', 13, 'CNY'),
        payment(target(other), '90', 'full', 14, 'CNY'),
        dict(payment(target(other), '10', 'deposit', 15, 'CNY'),
             registered_link={'payment_id':f'translation:project:{first}:deposit'}),
        {'payer':'未匹配', 'target':None}
    ])

    @translation_page_payments
    def check(db, load_stage):
        incoming.prime_translation_payments(db, [first])
        assert incoming.index(db)[first]['stage'] == 'final'
        assert other not in incoming.index(db)
        assert len(incoming.records(db)) == 3
        assert len(with_project_reviews(db, first, {})['confirmation']['incoming_reviews']) == 1
        incoming.prime_translation_payments(db, [first, previous, other])
        assert len(incoming.records(db)) == 4
        assert len(incoming.index(db)[previous]['_parts']) == 1
        assert other in incoming.index(db)

    check(db, 'details')
    assert 'translation_page_payments' not in db.info
    assert len(incoming.records(db)) == 5


def test_bank_scope_rechecks_removed_deposit(environment):
    db, users = environment
    first = str(uuid4())
    target = dict(module='translation', roots=[first], key=first, period='2026-11',
                  possible_deposit_refund=True, incoming_deposit_amount='50',
                  deposit_amount='50', prior_received='50', amount='500')
    record(db, users[0], [payment(target, '500', 'full', 13, 'CNY')])

    @translation_page_payments
    def check(db, load_stage):
        incoming.prime_translation_payments(db, [first])
        assert not incoming.possible_deposit_refund(incoming.index(db)[first])

    check(db, 'subtotals')


def test_details_filter_keeps_refund_currency_and_statement_ownership(context):
    http, db, clients, _, actor = context
    http.app.include_router(finance.router)
    first, peer = (project(db, clients[0], number, fixed=True, currency='USD') for number in ('F', 'P'))
    for order in (first, peer):
        save(db, order, payment_method='monthly', actor_id=actor.id)
    board = str(uuid4())
    target = dict(module='translation', roots=[str(first.id)], key='board', board=board, period='2026-11')
    full = dict(target, possible_deposit_refund=True, incoming_deposit_amount='20', deposit_amount='20',
                prior_received='20', amount='500')
    record(db, actor, [payment(target, '20', 'deposit', 12), payment(full, '500', 'full', 13)])
    params = {'load_stage':'details', 'include_payment_status':True, 'payment_status':'full_deposit_refund'}
    response = http.get('/translation-customer-finance/page', params=params)
    assert response.status_code == 200, response.text
    row, = response.json()['items']
    assert row['id'] == str(first.id) and row['incoming_board'] == board
    assert row['payment_status'] == 'full' and row['payment_received_totals'] == {'USD':'520.00'}


@pytest.mark.parametrize(('reference', 'amount', 'mismatch'), [
    ('monthly:CNY', '1000', False), ('monthly:CNY', '900', True),
    ('excl:CNY', '500', False), ('orders:CNY', '500', False), ('orders:CNY', '550', True),
])
def test_merged_payment_checks_current_prices_without_reopening_finance_dialog(context, monkeypatch, reference, amount, mismatch):
    http, db, clients, _, actor = context
    http.app.include_router(finance.router)
    first, peer = (project(db, clients[0], number, fixed=True) for number in ('A', 'B'))
    for order in (first, peer):
        save(db, order, payment_method='monthly', actor_id=actor.id)
    full = {'currency':'CNY', 'amount':amount, 'total_key':reference}
    if reference.startswith('orders:'):
        full['matched_order_ids'] = [str(peer.id)]
    db.add(TranslationPaymentConfirmation(project_id=first.id, is_paid=True,
        payment_option=json.dumps({'type':'full', 'full_payment':full})))
    db.commit()
    params = {'include_payment_status':True, 'keyword':peer.order_no, 'limit':1}
    def no_dialog(*args, **kwargs):
        pytest.fail('主表复核不能加载整个价格窗口')
    monkeypatch.setattr(finance, 'read', no_dialog)
    response = http.get('/translation-customer-finance/page', params=dict(params, load_stage='details'))
    assert response.status_code == 200, response.text
    row, = response.json()['items']
    assert row['id'] == str(peer.id) and row['payment_status'] == 'full'
    assert row['payment_amount_mismatch'] is mismatch


def test_page_groups_manual_stages_and_actual_amounts_in_one_query(context):
    http, db, clients, _, actor = context
    http.app.include_router(finance.router)
    first, second, third = (project(db, clients[0], n, fixed=True) for n in ('A','B','C'))
    independent(db, actor, first, second, third)
    paid(db, actor, first, [dict(stage_type='deposit', actual_amount=100)])
    paid(db, actor, second, [dict(stage_type='deposit', actual_amount=100), dict(stage_type='mid', actual_amount=20)])
    sql = []
    def capture(conn, cursor, stmt, *args):
        sql.append(stmt.lower())
    event.listen(db.get_bind(), 'before_cursor_execute', capture)
    try:
        response = http.get('/translation-customer-finance/page', params={'load_stage':'details','include_payment_status':True})
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', capture)
    assert response.status_code == 200, response.text
    states = {item['id']:(item['payment_status'], item['payment_actual_total']) for item in response.json()['items']}
    assert states == {str(first.id):('deposit','100.00'), str(second.id):('mid','120.00'), str(third.id):('unpaid','0.00')}
    assert sum('sum(finance_payment.actual_amount)' in item for item in sql) == 1
    assert sum('from finance_payment_screenshot ' in item for item in sql) == 1
    assert sum('from translation_payment_confirmation ' in item and 'project_id in (' in item for item in sql) == 1
