"""结算单元约定计划的核对。只用隔离 SQLite，原付款明细和自动核对分开。"""
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

import business_finance as business
import incoming_payments as incoming
import interpretation_customer_finance as oral
import translation_payment_confirmation as confirmation
from finance_payment_screenshots import Receipt
from icbc_matching import registration_options, resolve_personal
from incoming_installments import payment_schedule
from incoming_search import search_units
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context, project
from tests.test_incoming_deposit_refund import create_order, registration, unit, upload
from tests.test_incoming_layers import combined
from tests.test_mobile_receipt_matching import table
from translation_document_requirements import save as save_documents


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026,12,18,20,tzinfo=incoming.ZONE))
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)


def plan(*amounts, code='CNY'):
    stages = ['full'] if len(amounts) == 1 else ['deposit', *(['mid']*(len(amounts)-2)), 'final']
    return dict(mode='once' if len(amounts)==1 else 'installments', currency=code,
                total=str(sum(map(Decimal, amounts))), items=[dict(stage=s, amount=str(a), timing='pending') for s,a in zip(stages, amounts)])


def save(db, actor, module, order, schedule):
    assert db.get_bind().dialect.name == 'sqlite'
    value = dict(confirmation=dict(payment_plan=schedule))
    if module == 'translation':
        confirmation.save(db,order.id,confirmation.PaymentConfirmationWrite(**value['confirmation']),actor.id)
    elif module == 'interpretation':
        source = oral.record(db,'project',order.id)
        payload = {k:v for k,v in source.payload.items() if k in oral.FinanceWrite.model_fields}
        payload.update(revision=source.revision, payment_registration=value)
        oral.save(db,actor,'project',order.id,oral.FinanceWrite.model_validate(payload))
    else:
        payload = {k:v for k,v in business.record(db,module,order.id).payload.items() if k in business.Write.model_fields}
        payload['payment_registration'] = value
        business.put(module,order.id,business.Write.model_validate(payload),db,actor)
    db.commit()


@pytest.mark.parametrize('module', list(incoming.MODULES))
def test_each_installment_in_same_image_then_cancel_and_restore(context, module):
    db,actor,client,order = create_order(context,module,[])
    save(db,actor,module,order,plan(75,80,115,230))
    candidate = next(o for o in incoming.candidates(db,actor,client.id,details=True) if str(order.id) in o['roots'])
    assert candidate['received'] == '0.00' and not candidate['paid']
    assert [r['amount'] for r in candidate['references'] if r['label'].startswith('付款计划')] == [
        '75.00','80.00','115.00','230.00']
    image = uuid4()
    data = table(['交易时间','对方户名','收入'],
                 *[[f'2026-12-{day} 11:30:00',client.client_name,f'+{value}.00']
                   for day,value in [(14,230),(13,115),(12,80),(11,75)]])
    receipt = Receipt(account='gz_gf',created_by=actor.id,content='test',results={str(image):data})
    db.add(receipt)
    db.flush()
    stats = incoming.process(db,actor,receipt,image,data)
    db.commit()
    rows = receipt.results[incoming.KEY]
    assert stats['booked'] == 4, [r.get('reason') for r in rows]
    assert [(p['stage'],p['target'].get('mid_no')) for p in rows] == [
        ('final',None),('mid',2),('mid',1),('deposit',None)]
    assert all(p['target']['match_basis'].startswith('付款计划') for p in rows)
    assert unit(db,actor,order)['full']
    state = registration(db,actor,module,order)
    assert state['confirmation']['payment_plan']['total']=='500.00'
    assert sum(Decimal(p['actual_amount']) for p in state['payments']) == 500
    removed = incoming.review(db,actor,receipt,image,4,None,'','cancel')
    db.commit()
    current = unit(db,actor,order)
    assert not current['full'] and current['remaining']=='80.00'
    revived = incoming.review(db,actor,receipt,image,4,None,removed['reviewed_at'],'retry')
    db.commit()
    assert revived['target']['mid_no']==1
    assert unit(db,actor,order)['full']


def test_same_amount_requires_manual_selection_and_prevents_reuse(context):
    db,actor,client,order = create_order(context,'translation',[])
    save(db,actor,'translation',order,plan(50,120,120,210))
    _,_,deposit,_ = upload(db,actor,client.client_name,'50.00','10')
    assert deposit['stage']=='deposit'
    owner,image,row,stats = upload(db,actor,client.client_name,'120.00','11')
    assert not stats['booked'] and '人工选择' in row['reason']
    choices = incoming.review(db,actor,owner,image,2,None,'','options')
    selected, = choices
    assert [item['mid_no'] for item in selected['mid_options']]==[1,2]
    chosen = incoming.review(db,actor,owner,image,2,selected['key'],'','manual',stage='mid',mid_no=2,
                             signature=selected['signature'],match_note='核实第二笔中期款')
    db.commit()
    assert chosen['target']['match_basis']=='付款计划 · 中期款2'
    _,_,remaining,_ = upload(db,actor,client.client_name,'120.00','12')
    assert remaining['target']['mid_no']==1
    _,_,repeat,stats = upload(db,actor,client.client_name,'120.00','13')
    assert not stats['booked'] and not repeat.get('target')


def test_icbc_amount_alone_can_only_suggest_and_search_a_schedule(context):
    db,actor,client,order = create_order(context,'translation',[])
    save(db,actor,'translation',order,plan(50,121,329))
    row = dict(fingerprint='one',payer='',amount='121.00',at='2026-12-17T11:10:09+08:00',
               currency='CNY',account='zzf_icbc',icbc_detail_amount='121.00',icbc_transaction_amount='121.00')
    assert not resolve_personal(db,actor,row,[],{}).get('target')
    options = registration_options(db,actor,row,[])
    assert not options['direct'] and '中期款1 同额' in options['unpaid'][0]['label']
    assert '中期款1' in options['receivable_hints'][0]['basis']
    hit, = search_units(db,actor,order.order_no+' 121.00')
    assert hit['matchedAmounts'][0]['label']=='付款计划 · 中期款1'


def option(schedule, key='A', code='CNY', total='500.00'):
    balances = [dict(currency=code, amount=total, received='0.00', remaining=total)]
    unit = dict(key=key, client='customer', date='2026-11-01', created='', amount=total, received='0.00',
                paid=False,full=False,roots=[key],period='2026-11', balances=balances)
    state = payment_schedule([schedule],[],unit,code)
    unit['_pricing'] = dict(schedule=state)
    return unit


def test_amount_safety_and_personal_accounts():
    row = dict(fingerprint='one',payer='客户',amount='100.00',at='2026-12-17T11:10:09+08:00')
    first = option(plan(100,400))
    second = option(plan(100,400),'B')
    outstanding = option(None,'C',total='100.00')
    for other in (second,outstanding):
        result = incoming.match(row,[first,other],[])
        assert not result.get('target') and '人工选择' in result['reason']
    stale = option(plan(100,401))
    result = incoming.match(row,[stale],[])
    assert not result.get('target') and '重新调整' in result['reason']
    early = incoming.match(dict(row,amount='400.00'),[first],[])
    assert not early.get('target') and '尾款' in early['reason']
    once = incoming.match(dict(row,amount='500.00'),[option(plan(450))],[])
    assert once['stage']=='full' and '一次性付款' in once['target']['match_basis']
    usd = option(plan(100,400,code='USD'),'D','USD')
    cache = dict(clients={'客户':['customer']},units=[first,usd],plans=[])
    bank = dict(row,currency='USD',account='zzf_boc')
    result = resolve_personal(None,None,bank,[],cache)
    assert result['stage']=='deposit' and result['target']['key']=='D'
    icbc = dict(row,currency='CNY',account='zzf_icbc',icbc_detail_amount='100.00',icbc_transaction_amount='100.00')
    assert not resolve_personal(None,None,icbc,[],cache).get('target')


def test_merged_plan_from_second_root(context):
    _,db,clients,_,actor = context
    orders = [project(db,clients[0],key,fixed=True) for key in ('A','B')]
    for order in orders:
        save_documents(db,order,payment_method='monthly',actor_id=actor.id)
    db.commit()
    save(db,actor,'translation',orders[1],plan(325,675))
    _,_,row,_ = upload(db,actor,clients[0].client_name,'325.00','10')
    assert row['stage']=='deposit' and len(row['target']['roots'])==2
    _,_,row,_ = upload(db,actor,clients[0].client_name,'675.00','11')
    assert row['stage']=='final' and unit(db,actor,orders[0])['received']=='1000.00'


def test_statement_total_overrides_project_reference(setup):
    db,actor,client,first,second = combined(setup,edited=True)
    save(db,actor,'translation',second,plan(275,1700))
    _,_,row,_ = upload(db,actor,client.client_name,'275.00','10')
    assert row['stage']=='deposit' and row['target']['amount']=='1975.00'
    assert not row['target'].get('matched_root')
    _,_,row,_ = upload(db,actor,client.client_name,'1700.00','11')
    assert row['stage']=='final' and unit(db,actor,first)['received']=='1975.00'


def test_translation_special_uses_its_own_schedule(setup):
    import customer_statement_workspace as workspace

    http,db,clients,_,actor,_,order = setup
    client = clients[0]
    save_documents(db,order,payment_method='special',statement_required=True,actor_id=actor.id)
    db.commit()
    response = http.post('/translation-statement-workspaces/import',json=dict(
        project_id=str(order.id),months=['2026-11'],revision=0,confirmed=True,settlement_scope='special'))
    assert response.status_code == 200, response.text
    data = workspace.SpecialPaymentWrite(revision=0,payments=[],confirmation=dict(payment_plan=plan(90,410)))
    workspace.save_special_payment(client.id,'2026-11',data,None,db,actor)
    _,_,row,_ = upload(db,actor,client.client_name,'90.00','10')
    assert row['stage']=='deposit' and row['target']['special']
    _,_,row,_ = upload(db,actor,client.client_name,'410.00','11')
    assert row['stage']=='final' and unit(db,actor,order)['received']=='500.00'


@pytest.mark.parametrize('before_issue', [False,True])
def test_business_statement_plan_takes_priority_over_unbilled(context,before_issue):
    import business_finance_source as sources
    import interpretation_board_payments as boards
    import interpretation_statement_workspace as workspace

    module = 'annotation'
    db,actor,client,order = create_order(context,module,[])
    save(db,actor,module,order,plan(80,420))
    payload = business.record(db,module,order.id).payload
    payload['settlement'].update(payment_method='monthly')
    business.append(db,module,order,payload,actor)
    db.commit()
    token = sources.MODULE.set(module)
    try:
        revision = 0
        if before_issue:
            pending = boards.read(order.id,'unbilled','monthly',db,actor)
            request = boards.Write(revision=pending['revision'],registration=dict(confirmation=dict(payment_plan=plan(71,429))))
            revision = boards.save(order.id,'unbilled',request,'monthly',db,actor)['revision']
            owner,image,row,_ = upload(db,actor,client.client_name,'71.00','10')
            assert row['stage']=='deposit' and not row['target']['board']
        state = workspace.write(order.id, workspace.Write(
            revision=revision, mode='monthly', action='generate', months=['2026-11']), db, actor)
        board = state['documents'][0]
        current = next(o for o in incoming.candidates(db,actor,client.id,details=True) if o['board']==board['id'])
        if before_issue:
            assert current['plan_items'][0]['amount']=='71.00' and current['received']=='71.00'
        else:
            assert current['plan_items'][0]['amount']=='80.00'
            data = boards.Write(revision=state['revision'], registration=dict(confirmation=dict(payment_plan=plan(71,429))))
            boards.save(order.id, board['id'], data, 'monthly', db, actor)
    finally:
        sources.MODULE.reset(token)
    if not before_issue:
        _,_,row,_ = upload(db,actor,client.client_name,'71.00','10')
        assert row['stage']=='deposit' and row['target']['board']==board['id']
    _,_,row,_ = upload(db,actor,client.client_name,'429.00','11')
    assert row['stage']=='final' and unit(db,actor,order)['received']=='500.00'
    if before_issue:
        removed = incoming.review(db,actor,owner,image,2,None,'','cancel')
        db.commit()
        current = unit(db,actor,order)
        assert not current['full'] and current['remaining']=='71.00'
        incoming.review(db,actor,owner,image,2,None,removed['reviewed_at'],'retry')
        db.commit()
        assert unit(db,actor,order)['full']
