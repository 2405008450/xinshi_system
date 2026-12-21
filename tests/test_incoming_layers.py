"""同一笔进账只登记到一个结算单元。使用隔离内存库。"""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

import incoming_payments as incoming
from finance_payment_screenshots import Receipt, outstanding
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_customer_statement_workspace import setup, imported, change
from tests.test_incoming_deposit_refund import create_order, installment, upload
from tests.test_mobile_receipt_matching import table
from tests.test_translation_payment_filters import paid
from translation_document_requirements import save as save_documents


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026,12,18,20,tzinfo=incoming.ZONE))
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)


def combined(setup, edited=False):
    _,db,clients,_,user,first,second = setup
    assert db.get_bind().dialect.name == 'sqlite'
    from word_count_models import WordCountMetric
    db.query(WordCountMetric).filter_by(project_id=first.id).one().count_value = 1000
    first.customer_charge_items[0].unit_price_excl_tax = Decimal('1769')
    second.customer_charge_items[0].total_excl_tax = Decimal('275')
    db.commit()
    state = imported(setup)
    board = state['documents'][0]
    if edited:
        line = next(r for r in board['statement']['rows'] if r['root_id'] == str(first.id))
        change(setup,state,'edit_row',dict(board_id=board['id'],row_id=line['_row_id'],
                                           fields={'subtotal':'1700.00'}),reason='客户折让')
    return db,user,clients[0],first,second


def test_partial_receipt_on_statement_then_settle_cancel_and_retry(setup):
    db,user,client,first,second = combined(setup)
    owner,image,row,_ = upload(db,user,client.client_name,'1769.00','11')
    assert row['stage'] == 'mid' and row['target']['matched_root'] == str(first.id)
    assert row['target']['match_level'] == 3 and row['target']['remaining_after'] == '275.00'
    assert row['target']['amount'] == '2044.00' and '_pricing' not in row['target']
    assert first.order_no in incoming.memo(row)
    unit, = outstanding(db,user)
    assert unit['remaining'] == '275.00' and unit['received'] == '1769.00'
    _,_,tail,_ = upload(db,user,client.client_name,'275.00','12')
    assert tail['stage'] == 'final' and tail['target']['matched_root'] == str(second.id)
    assert outstanding(db,user) == []
    cancelled = incoming.review(db,user,owner,image,2,None,'','cancel')
    db.commit()
    unit, = outstanding(db,user)
    assert unit['remaining'] == '1769.00' and unit['received'] == '275.00'
    retry = incoming.review(db,user,owner,image,2,None,cancelled['reviewed_at'],'retry')
    db.commit()
    assert retry.get('target') and outstanding(db,user) == []
    assert [r['stage'] for r in incoming.parts(incoming.index(db)[str(first.id)])] == ['mid','final']


def test_same_image_reverse_chronology_and_reread(setup):
    db,user,client,first,second = combined(setup)
    image = uuid4()
    data = table(['交易时间','对方户名','收入'],
                 ['2026-12-15 16:00:00',client.client_name,'275.00'],
                 ['2026-12-11 11:21:00',client.client_name,'+1,769.000'])
    owner = Receipt(account='gz_gf',created_by=user.id,content='test',results={str(image):data})
    db.add(owner)
    db.flush()
    assert incoming.process(db,user,owner,image,data)['booked'] == 2
    db.commit()
    assert [(r['line'],r['stage']) for r in owner.results[incoming.KEY]] == [(2,'final'),(3,'mid')]
    assert incoming.process(db,user,owner,image,deepcopy(data),reextract=True,old_table=data)['booked'] == 0
    db.commit()
    unit, = incoming.candidates(db,user,summary=True)
    assert unit['full'] and unit['received'] == '2044.00'


def test_edited_statement_total_conflict_and_precedence(setup):
    db,user,client,first,second = combined(setup,edited=True)
    unit, = incoming.candidates(db,user)
    assert unit['amount'] == '1975.00'
    _,_,review,stats = upload(db,user,client.client_name,'2044.00','10')
    assert not stats['booked'] and review['amount_review'] and '1975.00' in review['reason']
    assert '项目计费金额合计' in review['reason'] and not review.get('target')
    _,_,full,_ = upload(db,user,client.client_name,'1975.00','11')
    assert full['stage'] == 'full' and full['target']['match_level'] == 1


@pytest.mark.parametrize('module', list(incoming.MODULES))
def test_deposit_net_and_final_across_modules(context,module):
    db,user,client,order = create_order(context,module,[installment()])
    _,_,tail,stats = upload(db,user,client.client_name,'426.50')
    assert stats['booked'] == 1 and tail['stage'] == 'final',tail.get('reason')
    assert tail['target']['match_level'] == 6 and tail['target']['remaining_after'] == '0.00'
    current = next(u for u in incoming.candidates(db,user,summary=True) if str(order.id) in u['roots'])
    assert current['full'] and current['received'] == '500.00'


def test_discount_reference_amount_does_not_clear_receivable(context):
    import translation_customer_finance as finance
    _,db,clients,_,user = context
    client = clients[0]
    from word_count_models import WordCountMetric
    order = project(db,client)
    order.customer_charge_items[0].unit_price_incl_tax = Decimal('1768.31')
    db.query(WordCountMetric).filter_by(project_id=order.id).one().count_value = 1000
    db.commit()
    for patch in [dict(billing_tax_mode='incl_tax'),dict(total_adjustment={'incl_discount':90}),
                  dict(adjusted_total_incl_tax='1600.00')]:
        finance.save_table_cell(db,user,order.id,finance.TablePatch(
            version=finance.read(db,order.id)['version'],order_id=order.id,**patch))
    paid(db,user,order,[dict(stage_type='deposit',actual_amount='10')])
    for amount in ('1758.31','1581.48'):
        _,_,row,_ = upload(db,user,client.client_name,amount,'10')
        assert not row.get('target') and row['amount_review'] and '1590.00' in row['reason']
    _,_,row,_ = upload(db,user,client.client_name,'1590.00','11')
    assert row['stage'] == 'final' and row['target']['match_level'] == 6


@pytest.mark.parametrize('mode',['monthly','special'])
def test_without_statement_try_each_project_and_prevent_reuse(context,mode):
    _,db,clients,_,actor = context
    client = clients[0]
    for key,value in [('A',500),('B',1200)]:
        order = project(db,client,key,fixed=True)
        order.customer_charge_items[0].total_excl_tax = value
        save_documents(db,order,payment_method=mode,actor_id=actor.id)
    db.commit()
    _,_,row,_ = upload(db,actor,client.client_name,'500.00','10')
    assert row['stage']=='mid' and row['target']['match_level']==5
    assert row['target']['remaining_after']=='1200.00'
    _,_,duplicate,stats = upload(db,actor,client.client_name,'500.00','11')
    assert not stats['booked'] and not duplicate.get('target')
    _,_,tail,_ = upload(db,actor,client.client_name,'1200.00','12')
    assert tail['stage']=='final' and not outstanding(db,actor)


def test_direct_across_accounts_prefers_highest_matching_level_and_only_same_currency():
    from icbc_matching import resolve_personal

    row = dict(at='2026-12-16T10:00:00+08:00',payer='测试客户',amount='275.00',
               currency='USD',account='zzf_boc',fingerprint='test-usd')
    def unit(key,due,board,received='0',code='USD'):
        balance = dict(currency=code,amount=due,received=received,
                       remaining=str(Decimal(due)-Decimal(received)))
        return dict(key=key,roots=[key],client='customer',period='2026-11',
                    date='2026-11-01',created='',full=False,paid=bool(Decimal(received)),
                    balances=[balance],_pricing=dict(statement=board,items=[
                        (key,key,'',Decimal('275'))] if not Decimal(received) else []))
    level1 = unit('statement','275',True)
    level3 = unit('statement-project','2044',True)
    level4 = unit('sum','275',False)
    level5 = unit('merged-project','2044',False)
    level6 = unit('balance','2044',True,'1769')
    options = [level6,level5,level4,level3,level1]
    for level,stage in [(1,'full'),(3,'mid'),(4,'full'),(5,'mid'),(6,'final')]:
        cache = dict(clients={'测试客户':['customer']},plans=[],units=[*options,unit('other','275',True,code='CNY')])
        result = resolve_personal(None,None,row,[],cache)
        assert result['target']['key']==options.pop()['key']
        assert result['target']['match_level']==level
        assert result['stage']==stage
        assert result['target']['currency']=='USD'


def test_company_review_keeps_partial_stage_and_memo(context):
    _,db,clients,_,user = context
    client=clients[0]
    for month in ('2026-10','2026-11'):
        for i in ('1','2'):
            order = project(db,client,i,month,fixed=True)
            save_documents(db,order,payment_method='monthly',actor_id=user.id)
    db.commit()
    receipt,image,row,_=upload(db,user,client.client_name,'500.00','14')
    assert row['reason'] and row['stage']=='mid'
    reviewed=incoming.review(db,user,receipt,image,2,row['target']['key'],'',match_note='已核对该订单的实际收款')
    db.commit()
    assert reviewed['stage']=='mid' and reviewed['target']['remaining_after']=='500.00'
    assert '进度款' in incoming.memo(reviewed) and len(outstanding(db,user))==2


def test_friday_weekend_and_monday_inclusive_in_business_timezone():
    row = dict(amount='100',at='2026-12-18T10:00:00+08:00',fingerprint='friday')
    def unit(n):
        return dict(amount='100',date=f'2026-12-{n}',created='',key=str(n),roots=[str(n)],paid=False)
    units = [unit(n) for n in (21,20,19,18,16,17,15,22)]
    result = incoming.match(row,units,[])
    assert [o['key'] for o in result['options']]==['18','17','16','19','20','21','15']
    assert incoming.eligible_at(row,dict(unit(21),created='2026-12-21T15:59:59.999999+00:00'))
    assert not incoming.eligible_at(row,dict(unit(21),created='2026-12-21T16:00:00+00:00'))
    for day in [19,20]:
        weekend=dict(row,at=f'2026-12-{day}T00:00:00+08:00',date_only=True)
        assert incoming.eligible_at(weekend,unit(21))
        assert not incoming.eligible_at(weekend,unit(22))
