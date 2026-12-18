"""未出单的特殊结算只补给进账核对。全部使用 SQLite 隔离数据。"""
from datetime import datetime
from uuid import uuid4

import pytest

import business_finance as business
import incoming_payments as incoming
import interpretation_customer_finance as oral
from incoming_search import search_units
from incoming_special_units import with_special_units
from interpretation_models import InterpretationProject
from invoice_settlement_units import ledger
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context, project
from tests.test_incoming_deposit_refund import upload
from translation_document_requirements import save


@pytest.fixture(autouse=True)
def access(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 18, tzinfo=incoming.ZONE))
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)


def test_separate_periods_pending_and_no_duplicate():
    def item(uid, month, period, price='8.00'):
        member = dict(id=uid, billing_totals={'CNY':price} if price else {},
                      first_billing_period={'month':month, 'number':period})
        return dict(client_id='client', billing_month=month, payment_method='special',
                    ledger_root_ids=[uid], audit_projects=[member])
    rows = [item('a', '2026-09', 1), item('b', '2026-09', 1), item('c', '2026-09', 2),
            item('d', '2026-10', 1), item('e', '2026-10', 1, None), item('f', '2026-09', 1)]
    board = dict(ledger_board_id='board', ledger_root_ids=['f'], ledger_amounts={'CNY':'7.00'})
    actual, merged, other, incomplete = with_special_units(rows, [board])
    assert actual == board
    assert merged['ledger_root_ids'] == ['a','b'] and merged['ledger_amounts'] == {'CNY':'16.00'}
    assert other['ledger_root_ids'] == ['c'] and other['ledger_amounts'] == {'CNY':'8.00'}
    assert incomplete['ledger_pending'] and incomplete['ledger_amounts'] == {}


def test_split_boards_do_not_reuse_pre_statement_payment(monkeypatch):
    from interpretation_board_payments import _linked
    entries = [dict(at='2026-11-20T10:00:00+08:00', target=dict(
        module='annotation', special=True, roots=['root'], board=None))]
    monkeypatch.setattr(incoming, 'records', lambda _: entries)
    boards = [dict(id=uid, group='annotation:special:client', mode='special', status='active',
                   statement={'rows':[{'root_id':'root'}]}) for uid in ('A','B')]
    assert all(not _linked(None, board, {'boards':boards}) for board in boards)
    units = with_special_units([], [dict(ledger_board_id=b['id'], ledger_root_ids=['root']) for b in boards])
    assert all(unit['split_special_roots'] for unit in units)
    boards[1]['status'] = 'void'
    assert _linked(None, boards[0], {'boards':boards})['_parts'] == entries


@pytest.mark.parametrize('installments',[False,True])
def test_special_translation_without_then_with_board(setup, installments):
    http, db, clients, _, actor, _, first = setup
    client = clients[0]
    second = project(db, client, '003', '2026-11', fixed=True)
    for order in [first, second]:
        save(db, order, payment_method='special', statement_required=True, actor_id=actor.id)
    db.commit()

    def special(**kwargs):
        return [row for row in ledger(db, actor, 'translation', client_id=client.id, **kwargs)
                if row.get('invoice_scope') == 'special']

    def current():
        return next(o for o in incoming.candidates(db, actor, client.id) if o['special'])

    assert special() == []
    unit, = special(incoming=True)
    assert set(unit['ledger_root_ids']) == {str(first.id), str(second.id)}
    assert unit['ledger_amounts'] == {'CNY':'1000.00'}
    hit, = search_units(db, actor, first.order_no + ' 1000')
    assert hit['special'] and not hit['board']
    if installments:
        _, _, part, _ = upload(db, actor, client.client_name, '500.00', day='05')
        assert part['target']['match_level'] == 5
        assert not current()['full'] and current()['remaining'] == '500.00'
        _, _, row, _ = upload(db, actor, client.client_name, '500.00')
        assert row['target']['matched_root'] != part['target']['matched_root']
    else:
        _, _, row, _ = upload(db, actor, client.client_name, '1000.00')
        assert row['target']['match_level'] == 4
    assert row['target']['key'] == hit['key']
    assert current()['full'] and current()['received'] == '1000.00'
    response = http.post('/translation-statement-workspaces/import', json=dict(
        project_id=str(first.id), months=['2026-11'], revision=0, confirmed=True, settlement_scope='special'))
    assert response.status_code == 200, response.text
    board, = special(incoming=True)
    assert board['ledger_board_id']
    assert len(board['audit_projects']) == 2
    assert all(o['billing_totals'] for o in board['audit_projects'])
    assert current()['full'] and current()['received'] == '1000.00'


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_business_no_board_payment_is_preserved(environment, module):
    db, (actor, *_) = environment
    client, annotation, recruitment = seed(db)
    created = datetime(2026, 11, 1, 9, tzinfo=incoming.ZONE)
    if module == 'interpretation':
        order = InterpretationProject(id=uuid4(), order_no='IP-261101-003', project_name='口译',
                                      client_id=client.id, created_at=created)
        db.add(order)
        db.flush()
        oral.save(db, actor, 'project', order.id, oral.FinanceWrite(
            revision=0, settlement=dict(payment_method='special', pricing_mode='fixed',
                                        tax_basis='incl_tax', billing_month='2026-11'),
            fixed_totals=[dict(amount='500', tax_prices=dict(total_incl_tax='500'))]))
    else:
        order = annotation if module == 'annotation' else recruitment
        order.created_at = created
        recruitment.order_no = 'HP-261101-001'
        payload = business.record(db, module, order.id).payload
        payload['salary_pricing'] = False
        payload['rates'][0].update(amount='500', quantity='1', tax_prices={'unit_price_incl_tax':'500'})
        payload['settlement'].update(payment_method='special', billing_month='2026-11', tax_basis='incl_tax')
        business.append(db, module, order, payload, actor)
        db.commit()
    unit, = ledger(db, actor, module, client_id=client.id, incoming=True)
    assert unit['ledger_amounts'] == {'CNY':'500.00'}
    assert unit['items'][0]['id'] == str(order.id)
    assert not ledger(db, actor, module, client_id=client.id)
    _, _, row, _ = upload(db, actor, client.client_name)
    assert row['target']['module'] == module and row['target']['special']
    current = next(o for o in incoming.candidates(db, actor, client.id) if o['module'] == module)
    assert current['full'] and current['received'] == '500.00'
    import business_finance_source as source
    import interpretation_statement_workspace as workspace
    token = source.MODULE.set(module)
    try:
        state = workspace.write(order.id, workspace.Write(
            revision=0, mode='special', action='generate', months=['2026-11'], project_ids=[order.id]), db, actor)
        board = next(b for b in state['documents'] if b['statement']['rows'])
    finally:
        source.MODULE.reset(token)
    after, = [o for o in incoming.candidates(db, actor, client.id) if o['module'] == module]
    assert after['board'] == board['id'] and after['full'] and after['received'] == '500.00'
