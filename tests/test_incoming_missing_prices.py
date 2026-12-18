from decimal import Decimal
from types import SimpleNamespace

import pytest
import incoming_payments as incoming
from tests.test_incoming_layers import context, environment, clock, upload, project, save_documents


@pytest.mark.parametrize('mode', ['monthly', 'special'])
def test_missing_price_in_merged_unit(context, mode):
    _, db, clients, _, actor = context
    assert db.get_bind().dialect.name == 'sqlite'
    client = clients[0]
    for key, value in [('A', 500), ('B', None), ('C', 1200)]:
        order = project(db, client, key, fixed=True)
        charge = order.customer_charge_items[0]
        charge.total_excl_tax = value
        charge.total_incl_tax = None
        save_documents(db, order, payment_method=mode, actor_id=actor.id)
    db.commit()
    row = dict(payer=client.client_name, amount='6394.00', at='2026-12-17T09:19:07+08:00', account='gz_gf')
    result = incoming.options_for(db, actor, row, [], include_paid=True)
    unit, = result['options']
    assert unit['amount'] == '1700.00' and unit['gap'] == '4694.00'
    missing, = unit['missing_projects']
    assert missing['order_no'].endswith('-B') and missing['project_name']
    assert not incoming._amount_index([unit], [])
    _, _, matched, _ = upload(db, actor, client.client_name, '1700.00', '10')
    assert matched['stage'] == 'mid'
    assert matched['target']['missing_projects'] == [missing]
    assert matched['target']['match_basis'] == '已填项目小计'


def test_unpriced_orders_are_visible_without_a_zero_payment(context):
    _, db, clients, _, actor = context
    for key in ('A','B'):
        order = project(db, clients[0], key, fixed=True)
        charge = order.customer_charge_items[0]
        charge.total_excl_tax = charge.total_incl_tax = None
        save_documents(db, order, payment_method='monthly', actor_id=actor.id)
    db.commit()
    row = dict(payer=clients[0].client_name, amount='100.00', at='2026-12-17T09:19:07+08:00', account='gz_gf')
    result = incoming.options_for(db, actor, row, [], include_paid=True)
    assert not result['options']
    assert len(result['unpriced'][0]['missing_projects']) == 2


def test_zero_is_known_and_missing_is_not_zero():
    projects = {key: SimpleNamespace(order_no=key) for key in 'abc'}
    unit = dict(items=[dict(id='a', billing_totals={'CNY': Decimal(0)}),
                       dict(id='b', billing_totals={'CNY': None}), dict(id='c')])
    subtotal, missing = incoming.merged_pricing(unit, list(projects), projects)
    assert subtotal == {'CNY': '0.00'}
    assert [p['id'] for p in missing] == ['b', 'c']
