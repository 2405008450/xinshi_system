"""进账匹配写入多项目结算单元后的实收投影，仅使用隔离内存库。"""
import pytest

from invoice_settlement_units import standard_ledger
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup, imported
from tests.test_customer_statements import context, project
from tests.test_incoming_currency import payment, record
from tests.test_translation_payment_filters import paid
from translation_document_requirements import save as documents


@pytest.mark.parametrize('stage,amount,received,difference,label', [
    ('mid', '500.00', '500.00', '-123.40', '部分已付款'),
    ('full', '623.40', '623.40', '0.00', '已付全款'),
])
def test_one_bank_receipt_across_two_months_counts_once(setup, stage, amount, received, difference, label):
    _,db,clients,_,actor,first,second=setup
    imported(setup)
    before,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    target=dict(module='translation',period='2026-11',board=before['ledger_board_id'],
                roots=[str(first.id),str(second.id)])
    record(db,actor,[payment(target,amount,stage,currency='CNY')])
    unit,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert unit['ledger_received_totals']=={'CNY':received}
    assert unit['ledger_payment_difference']=={'CNY':difference}
    assert unit['ledger_payment_label']==label


def test_manual_receipts_and_bank_installments_on_different_roots_are_each_counted_once(setup):
    _,db,clients,_,actor,first,second=setup
    imported(setup)
    paid(db,actor,first,[dict(stage_type='deposit',actual_amount=40)])
    paid(db,actor,second,[dict(stage_type='deposit',actual_amount=60)])
    before,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert before['ledger_received_totals']=={'CNY':'100.00'}
    target=dict(module='translation',period='2026-11',board=before['ledger_board_id'],
                roots=[str(first.id),str(second.id)])
    record(db,actor,[payment(target,'400.00','mid',12,'CNY')])
    interim,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert interim['ledger_received_totals']=={'CNY':'500.00'}
    assert interim['ledger_payment_difference']=={'CNY':'-123.40'}
    record(db,actor,[payment(target,'123.40','final',15,'CNY')])
    settled,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert settled['ledger_payment_label']=='已付全款'
    assert settled['ledger_received_totals']=={'CNY':'623.40'}


def test_incoming_ledger_skips_per_order_price_reads(context,monkeypatch):
    import translation_payment_confirmation as confirmation
    _,db,clients,_,actor=context
    orders=[project(db,clients[0],key,fixed=True) for key in ('A','B')]
    for order in orders:
        documents(db,order,payment_method='monthly',actor_id=actor.id)
    db.commit()
    paid(db,actor,orders[0],[],option='full')
    original=confirmation.project_totals
    calls=[]
    def count(*args,**kwargs):
        calls.append(1)
        return original(*args,**kwargs)
    monkeypatch.setattr(confirmation,'project_totals',count)
    actual,=standard_ledger(db,actor,'translation',client_id=clients[0].id,incoming=True)
    assert not calls and 'incoming_ledger_read' not in db.info
    expected,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert calls
    for field in ('ledger_payment_label','ledger_received_totals','ledger_payment_difference'):
        assert actual[field]==expected[field]


def test_merged_receipts_from_both_roots_and_bank_are_not_lost(context):
    _,db,clients,_,actor=context
    orders=[project(db,clients[0],key,fixed=True) for key in ('A','B')]
    for order in orders:
        documents(db,order,payment_method='monthly',actor_id=actor.id)
    db.commit()
    for order,amount in zip(orders,[45,15]):
        paid(db,actor,order,[dict(stage_type='deposit',actual_amount=amount)])
    before,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert before['ledger_received_totals']=={'CNY':'60.00'}
    target=dict(module='translation',period='2026-11',roots=[str(o.id) for o in orders])
    record(db,actor,[payment(target,'500.00','mid',12,'CNY')])
    unit,=standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert unit['ledger_received_totals']=={'CNY':'560.00'}
    assert unit['ledger_payment_difference']=={'CNY':'-440.00'}


def test_board_receipt_is_not_projected_to_another_same_month_group(context):
    from translation_payment_filters import settlement_payment_states
    from payment_deposit_refund import statement_member

    _,db,clients,_,actor=context
    first,other=[project(db,clients[0],key,fixed=True) for key in ('ONE','OTHER')]
    for order in (first,other):
        documents(db,order,payment_method='monthly',actor_id=actor.id)
    db.commit()
    target=dict(module='translation',period='2026-11',roots=[str(first.id)],board='A')
    record(db,actor,[payment(target,'200.00','mid',12,'CNY')])
    states=settlement_payment_states(db,[first,other])
    assert states[str(first.id)][1]=='mid'
    assert states[str(other.id)][1]=='unpaid'
    member=dict(incoming_board='A',payment_status='mid',payment_received_totals={'CNY':'200.00'})
    assert statement_member(member,'A')['payment_received_totals']=={'CNY':'200.00'}
    assert statement_member(member,'B')['payment_received_totals']=={}
    assert statement_member(member,'B')['payment_status']=='unpaid'


def test_planned_final_does_not_close_a_partially_paid_business_board(environment,monkeypatch):
    import interpretation_board_payments as boards
    import interpretation_customer_finance as oral
    from tests.test_interpretation_settlement_settings import seed
    from tests.test_interpretation_board_payments import generate

    db,actor,_,_,projects=seed(environment,monkeypatch)
    order=projects[0]
    generate(db,actor,order)
    monkeypatch.setattr(boards,'initial',lambda *_:dict(
        confirmation=dict(is_paid=True,payment_option='deposit'),
        payments=[dict(stage_type='mid',actual_amount='25.00'),
                  dict(stage_type='final',planned_amount='75.00',actual_amount=None)]))
    units,_=boards.ledger_units(db,[oral.context(db,'project',order.id)])
    assert units[0]['received_totals']=={'CNY':'25.00'}
    assert units[0]['payment_status']=='mid'
    assert not units[0]['paid_full']
