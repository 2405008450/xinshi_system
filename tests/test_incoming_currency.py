"""中行外币进账的付款、台账只读回归。使用内存 SQLite，不连接业务库。"""
from datetime import datetime
from uuid import uuid4

import pytest

import incoming_payments as incoming
from finance_payment_screenshots import Receipt
from invoice_settlement_units import standard_ledger
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent


def payment(target, amount='125.50', stage='full', day=15, currency='USD'):
    return dict(target=target, amount=amount, stage=stage, account='zzf_boc', currency=currency,
                at=f'2026-12-{day}T14:25:00+08:00', fingerprint=str(uuid4()), reason='')


def record(db, actor, rows):
    db.add(Receipt(account='zzf_boc', content='test', created_by=actor.id, results={incoming.KEY: rows}))
    db.commit()


def test_payment_matches_only_plan_in_same_currency_and_defaults_old_rows_to_cny():
    target = dict(period='2026-12')
    stage = payment(target, stage='deposit')
    old = payment(target, stage='mid')
    old.pop('currency')
    base = {'payments':[dict(stage_type='deposit', planned_amount='125.50', currency=code)
                        for code in ('CNY', 'USD')]}
    result = incoming.registration(incoming.grouped([stage,old]), base)
    cny, usd, legacy = result['payments']
    assert 'actual_amount' not in cny and 'incoming_matched' not in cny
    assert usd['currency']=='USD' and usd['actual_amount']=='125.50'
    assert legacy['currency']=='CNY' and legacy['actual_amount']=='125.50'
    assert 'USD 125.50' in usd['receipt_proofs'] and 'CNY 125.50' in legacy['receipt_proofs']
    assert all('actual_amount' not in row for row in base['payments'])


@pytest.mark.parametrize('staged', [False,True])
@pytest.mark.parametrize('code', ['USD','EUR'])
def test_translation_foreign_payment_and_ledger_are_isolated_from_same_cny_amount(context, staged, code):
    import translation_payment_service as service
    import translation_customer_finance as finance

    _, db, clients, _, actor = context
    client = clients[0]
    foreign = project(db, client, code, fixed=True, currency=code)
    cny = project(db, client, 'CNY', fixed=True)
    independent(db, actor, foreign, cny)
    units = standard_ledger(db, actor, 'translation', client_id=client.id)
    assert next(u for u in units if str(foreign.id) in u['ledger_root_ids'])['ledger_received_totals']=={code:'0.00'}
    target = dict(module='translation', roots=[str(foreign.id)], period='2026-11')
    rows = ([payment(target, '125.50', 'deposit', 12), payment(target, '74.50', 'mid', 13),
             payment(target, '300.00', 'final')] if staged else [payment(target, '500.00')])
    record(db, actor, [dict(row,currency=code) for row in rows])
    paid = service.read(db,foreign)
    assert paid['confirmation']['full_payment_currency']==code
    assert 'CNY' not in paid['confirmation']['receipt_proofs']
    if staged:
        assert [(p['currency'],p['actual_amount']) for p in paid['payments']]==[(code,r['amount']) for r in rows]
    else:
        assert paid['confirmation']['full_payment_amount']=='500.00'
    assert finance.read(db,foreign.id)['item']['payment_confirmation']['full_payment_currency']==code
    assert not service.read(db,cny)['confirmation']['is_paid']
    units = standard_ledger(db, actor, 'translation', client_id=client.id)
    by_id = {o['ledger_root_ids'][0]:o for o in units}
    assert by_id[str(foreign.id)]['ledger_received_totals']=={code:'500.00'}
    assert by_id[str(cny.id)]['ledger_received_totals']=={'CNY':'0.00'}


def test_mixed_currency_installments_are_never_added_together(context):
    _,db,clients,_,actor=context
    order = project(db, clients[0],fixed=True,currency='USD')
    independent(db,actor,order)
    target=dict(module='translation',roots=[str(order.id)],period='2026-11')
    record(db, actor,[payment(target,'12.00','deposit',12,'CNY'), payment(target,'88.00','mid')])
    unit, = standard_ledger(db,actor,'translation',client_id=clients[0].id)
    assert unit['ledger_received_totals']=={'CNY':'12.00','USD':'88.00'}


@pytest.mark.parametrize('staged', [False, True])
@pytest.mark.parametrize('code', ['USD','EUR'])
def test_all_business_types_keep_currency_per_stage(context, monkeypatch, staged, code):
    import business_finance as finance
    import interpretation_customer_finance as oral
    from interpretation_models import InterpretationProject
    from tests.test_business_finance_workspace import seed

    _,db,clients,_,actor=context
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    created = datetime(2026,11,1,9,tzinfo=incoming.ZONE)
    project = InterpretationProject(id=uuid4(),order_no='IP-261101-915',project_name='外币口译',
                                    client_id=clients[0].id,created_at=created)
    db.add(project)
    db.flush()
    oral.save(db,actor,'project',project.id,oral.FinanceWrite(
        revision=0,settlement=dict(payment_method='individual',pricing_mode='fixed',
                                  tax_basis='incl_tax',billing_month='2026-11'),
        fixed_totals=[dict(currency=code,amount='125.50',tax_prices={'total_incl_tax':'125.50'})]))
    _,annotation,recruitment=seed(db)
    recruitment.order_no='HP-261101-915'
    for module, order in [('annotation',annotation),('recruitment',recruitment)]:
        order.created_at=created
        payload=finance.record(db,module,order.id).payload
        if module=='recruitment':
            payload['salary_pricing']=False
        payload['rates'][0].update(quantity='1',amount='125.50',currency=code)
        payload['settlement'].update(payment_method='individual',billing_month='2026-11',tax_basis='incl_tax')
        finance.append(db,module,order,payload,actor)
    db.commit()
    orders = [('interpretation',project),('annotation',annotation),('recruitment',recruitment)]
    rows=[]
    for module, order in orders:
        target=dict(module=module,roots=[str(order.id)],period='2026-11')
        rows.extend([payment(target,'25.00','deposit',12),payment(target,'100.50','final')] if staged
                    else [payment(target)])
    record(db,actor,[dict(row,currency=code) for row in rows])
    for module,order in orders:
        data=(oral.context(db,'project',order.id) if module=='interpretation' else finance.read(module,order.id,db,actor))
        state=data['payload']['payment_registration']
        assert state['confirmation']['full_payment_currency']==code
        assert [p['currency'] for p in state['payments']]==([code,code] if staged else [])
        assert data['received_totals']=={code:'125.50'}
        unit,=standard_ledger(db,actor,module,client_id=order.client_id)
        assert unit['ledger_received_totals']=={code:'125.50'}


def test_translation_special_payment_preserves_foreign_currency_and_period(context):
    from customer_statement_workspace import read_special_payment

    _,db,clients,_,actor=context
    client=clients[0]
    order=project(db,client,fixed=True,currency='EUR')
    target=dict(module='translation',special=True,client=str(client.id),roots=[str(order.id)],period='2026-11 第1期')
    record(db,actor,[payment(target,'200','deposit',12,'EUR'),payment(target,'300','final',14,'EUR')])
    state=read_special_payment(client.id,'2026-11',1,db,actor)
    assert state['confirmation']['full_payment_currency']=='EUR'
    assert [p['currency'] for p in state['payments']]==['EUR','EUR']
    assert not read_special_payment(client.id,'2026-11',2,db,actor)['payments']


def test_board_installments_are_counted_in_original_currency_once(environment,monkeypatch):
    from tests.test_interpretation_settlement_settings import seed
    from tests.test_interpretation_board_payments import generate
    import interpretation_board_payments as boards
    import interpretation_customer_finance as finance

    db,actor,client,_,projects=seed(environment,monkeypatch)
    order=projects[0]
    before=finance.context(db,'project',order.id)
    finance.save(db,actor,'project',order.id,finance.FinanceWrite(
        revision=before['revision'],settlement=before['payload']['settlement'],
        fixed_totals=[dict(currency='USD',amount='125.50',tax_prices={'total_incl_tax':'125.50'})]))
    _,board=generate(db,actor,order)
    target=dict(module='interpretation',roots=[str(order.id)],board=board['id'],period='2026-11')
    record(db,actor,[payment(target,'25.00','deposit',12),payment(target,'100.50','final')])
    data=boards.read(order.id,board['id'],'sub_client',db,actor)
    assert [p['currency'] for p in data['registration']['payments']]==['USD','USD']
    units,_=boards.ledger_units(db,[finance.context(db,'project',order.id)])
    assert units[0]['received_totals']=={'USD':'125.50'}
