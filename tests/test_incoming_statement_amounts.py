"""使用隔离的 SQLite 对账单工作区核对最终金额与财务项目现价。"""
from decimal import Decimal
from uuid import uuid4

import pytest

from incoming_statement_amounts import prepare_amounts
from invoice_settlement_units import ledger
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup, change, imported
from tests.test_customer_statements import context, project
from tests.test_statement_special_documents import generate


def _units(db, user, module, client):
    assert db.get_bind().dialect.name == 'sqlite'
    units = ledger(db, user, module, client_id=client.id, incoming=True)
    prepare_amounts(db, module, units)
    return units


@pytest.mark.parametrize('special', [False, True])
def test_translation_statement_edit_keeps_both_amounts(setup, special):
    _, db, clients, _, user, first, second = setup
    state = generate(setup) if special else imported(setup)
    board = state['documents'][0]
    row = next(row for row in board['statement']['rows'] if row['root_id'] == str(first.id))
    change(setup, state, 'edit_row', dict(board_id=board['id'], row_id=row['_row_id'],
                                         fields={'subtotal': '121.50'}), reason='客户折让')
    unit, = [u for u in _units(db, user, 'translation', clients[0]) if u.get('ledger_board_id') == board['id']]
    assert unit['statement_totals'] == {'CNY': '121.50' if special else '621.50'}
    projects = {p['id']: p['billing_totals'] for p in unit['project_amounts']}
    assert projects[str(first.id)] == {'CNY': '123.40'}
    if not special:
        assert projects[str(second.id)] == {'CNY': '500.00'}


def test_translation_metric_pre_discount_price_and_final(context):
    import translation_customer_finance as finance
    from word_count_models import WordCountMetric
    _, db, clients, _, user = context
    order = project(db, clients[0])
    order.customer_charge_items[0].unit_price_incl_tax = Decimal('1768.31')
    db.query(WordCountMetric).filter_by(project_id=order.id).one().count_value = 1000
    db.commit()
    for patch in [dict(billing_tax_mode='incl_tax'), dict(total_adjustment={'incl_discount': 90}),
                  dict(adjusted_total_incl_tax='1600.00')]:
        finance.save_table_cell(db, user, order.id, finance.TablePatch(
            version=finance.read(db, order.id)['version'], order_id=order.id, **patch))
    unit, = _units(db, user, 'translation', clients[0])
    assert unit['statement_totals'] == {}
    item, = unit['project_amounts']
    assert item['calculated_totals_incl_tax'] == {'CNY': '1768.31'}
    assert item['discounted_totals'] == {'incl_tax': '1591.48'}
    assert Decimal(item['billing_totals']['CNY']) == Decimal('1600')


def test_children_roll_up_once_in_translation_statement(setup):
    from models import TranslationSubOrder, TranslationSubOrderChargeItem
    _, db, clients, _, user, first, _ = setup
    for seq, amount in enumerate([1769, 275], 1):
        child = TranslationSubOrder(id=uuid4(), parent_project_id=first.id,
                                    sub_order_no=first.order_no + f'.{seq:03}', sub_project_name='子项目')
        child.customer_charge_items = [TranslationSubOrderChargeItem(
            id=uuid4(), sequence_no=1, item_name='翻译费', pricing_mode='fixed', currency='CNY',
            total_excl_tax=amount, total_incl_tax=amount, billing_month='2026-10')]
        db.add(child)
    db.commit()
    board = imported(setup, ['2026-10'])['documents'][0]
    unit, = [u for u in _units(db, user, 'translation', clients[0]) if u.get('ledger_board_id') == board['id']]
    assert unit['statement_totals'] == {'CNY': '2044.00'}
    item, = unit['project_amounts']
    assert item['id'] == str(first.id) and item['billing_totals'] == {'CNY': '2044.00'}


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
@pytest.mark.parametrize('special', [False, True])
def test_business_document_edit_keeps_project_price(environment, monkeypatch, module, special):
    import business_finance_source as sources
    if module == 'interpretation':
        from tests.test_interpretation_settlement_settings import seed
        db, user, client, _, projects = seed(environment, monkeypatch)
        order = projects[4] if special else projects[0]
        mode = 'special' if special else 'sub_client'
    else:
        import business_finance as finance
        from tests.test_business_finance_workspace import seed
        db, (user, *_) = environment
        monkeypatch.setattr('interpretation_customer_finance.user_has_permission', lambda *_: True)
        client, annotation, recruitment = seed(db)
        order = annotation if module == 'annotation' else recruitment
        mode = 'special' if special else 'monthly'
        payload = finance.record(db, module, order.id).payload
        payload['settlement'].update(payment_method=mode, billing_month='2026-11', tax_basis='incl_tax')
        payload.update(salary_pricing=False)
        payload['rates'][0].update(quantity='1', amount='100', tax_prices={'unit_price_incl_tax': '100'})
        finance.append(db, module, order, payload, user)
        db.commit()
    import interpretation_statement_workspace as workspace
    token = sources.MODULE.set(module)
    try:
        state = workspace.write(order.id, workspace.Write(
            revision=0, mode=mode, action='generate', months=['2026-11'], project_ids=[order.id]), db, user)
        board = next(board for board in state['documents'] if board['statement']['rows'])
        line = next(row for row in board['statement']['rows'] if row['root_id'] == str(order.id))
        workspace.write(order.id, workspace.Write(
            revision=state['revision'], mode=mode, action='edit_row', board_id=board['id'],
            data={'row_id': line['line_id'], 'fields': {'subtotal': '75.00'}},
            difference_reason='客户折让'), db, user)
    finally:
        sources.MODULE.reset(token)
    unit, = [u for u in _units(db, user, module, client) if u.get('ledger_board_id') == board['id']]
    assert unit['statement_totals'] == {'CNY': '75.00'}
    item, = unit['project_amounts']
    assert item['billing_totals'] == {'CNY': '100.00'}


def test_split_root_is_not_credited_in_full_to_multiple_boards():
    units = [dict(ledger_kind='statement', ledger_root_ids=['order'], ledger_board_id=board,
                  ledger_amounts={'CNY': amount}, audit_projects=[dict(id='order', billing_totals={'CNY': '150'})])
             for board, amount in [('first', '50'), ('second', '100')]]
    prepare_amounts(None, 'translation', units)
    assert [u['statement_totals'] for u in units] == [{'CNY': '50'}, {'CNY': '100'}]
    assert all(u['project_amounts'][0]['billing_totals'] == {} for u in units)


def test_annotation_aggregate_discount_uses_children_and_fees_once(environment):
    import business_finance as finance
    from annotation_models import AnnotationProject
    from tests.test_business_finance_workspace import seed
    db, (user, *_) = environment
    client, parent, _ = seed(db)
    child = AnnotationProject(id=uuid4(), order_no='AP-261101-902', project_name='子订单',
                              client_id=client.id, parent_project_id=parent.id,
                              child_sequence_no=1, project_types=['text'])
    db.add(child)
    db.commit()
    for entity, price in [(child, '10'), (parent, '999')]:
        payload = finance.record(db, 'annotation', entity.id).payload
        payload['rates'] = [dict(direction='标注', currency='CNY', unit='条', amount=price, quantity=2,
                                 tax_prices={'unit_price_excl_tax': price})]
        payload['additional_fees'] = {'sorting': dict(amount='2', unit='pages', currency='CNY', tax_basis='excl_tax')}
        payload['workload_counts'] = {'pages': 3}
        payload['settlement']['tax_basis'] = 'excl_tax'
        if entity == parent:
            payload['settlement_adjustments'] = [dict(currency='CNY', excl_discount=80, excl_amount='25.00')]
        finance.append(db, 'annotation', entity, payload, user)
    db.commit()
    unit, = _units(db, user, 'annotation', client)
    item, = unit['project_amounts']
    assert item['id'] == str(parent.id)
    assert item['calculated_totals_excl_tax'] == {'CNY': '32.00'}
    assert item['discounted_totals'] == {'excl_tax': '25.60'}
    assert item['billing_totals'] == {'CNY': '25.00'}


@pytest.mark.parametrize('module', ['interpretation', 'annotation', 'recruitment'])
def test_original_currency_and_resolved_rates(module):
    rate = dict(direction='测试', currency='USD', quantity='3', tax_prices={'unit_price_incl_tax': '12.50'})
    payload = dict(settlement=dict(tax_basis='incl_tax'), rates=[rate] if module == 'interpretation' else [],
                   settlement_adjustments=[dict(currency='USD', incl_discount=90, incl_amount='32.10')])
    item = dict(id='a', billing_totals={'USD': '32.10'}, payload=payload)
    if module != 'interpretation':
        item.update(price_lines=[rate])
    unit = dict(ledger_root_ids=['a'], items=[item])
    prepare_amounts(None, module, [unit])
    project, = unit['project_amounts']
    assert project['currency'] == 'USD'
    assert project['calculated_totals_incl_tax'] == {'USD': '37.50'}
    assert project['discounted_totals'] == {'incl_tax': '33.75'}
    assert project['adjusted_total_incl_tax'] == '32.10'
    assert 'payload' not in project


def test_oral_direction_and_order_discounts_preserve_original_price():
    from tests.test_interpretation_expanded_pricing import rates
    rows = rates()
    rows[0]['group_adjustments'] = [dict(currency='CNY', excl_discount=90)]
    payload = dict(settlement=dict(tax_basis='excl_tax'), rates=rows,
                   settlement_adjustments=[dict(currency='CNY', excl_discount=80)])
    item = dict(id='a', billing_totals={'CNY': '1152.00'}, payload=payload)
    unit = dict(ledger_root_ids=['a'], items=[item])
    prepare_amounts(None, 'interpretation', [unit])
    price, = unit['project_amounts']
    assert price['calculated_totals_excl_tax'] == {'CNY': '1600.00'}
    assert price['discounted_totals']['excl_tax'] == '1152.00'
    assert rows[0]['group_adjustments'][0]['excl_discount'] == 90


def test_legacy_rate_total_is_not_a_unit_price():
    payload = dict(settlement=dict(tax_basis='legacy'), rates=[
        dict(currency='EUR', quantity='5', amount='33.76')],
        settlement_adjustments=[dict(currency='EUR', legacy_discount=90)])
    item = dict(id='a', billing_totals={'EUR': '151.92'}, payload=payload)
    unit = dict(ledger_root_ids=['a'], items=[item])
    prepare_amounts(None, 'annotation', [unit])
    price, = unit['project_amounts']
    assert price['calculated_totals'] == {'EUR': '168.80'}
