"""中行全称应收优先、按付款方式回退与分币种防重。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as screenshots
import incoming_payments as incoming
import icbc_matching as bank
from boc_receipt import parse_boc
from tests.test_boc_receipt import receipt
from tests.test_chat_participant_access import environment
from tests.test_icbc_matching import registered


@pytest.fixture
def ledger(monkeypatch):
    uid = str(uuid4())
    plans,units = [],[]
    monkeypatch.setattr(incoming,'client_directory',lambda db:{'模拟客户':[uid]})
    monkeypatch.setattr(incoming,'candidates',lambda *a,**kwargs:units)
    monkeypatch.setattr(bank,'payment_plans',lambda db,items:plans)
    def add(key,code='USD',amount='93.69',**kwargs):
        balances = [dict(currency=code,amount=amount,remaining=amount,received='0.00')]
        unit = dict(key=key,roots=[key],module='translation',client=uid,date='2026-11-01',
                    period='2026-11',paid=False,full=False,created='',balances=balances,label=key)
        units.append(dict(unit,**kwargs))
    return add,plans


def transaction(title='收入金额(美元/汇）',amount='93.69'):
    row, = parse_boc(receipt(title=title,amount=amount,stamp='2026/11/27 19:47:14'))
    return dict(row,account=bank.BOC)


def test_exact_receivable_precedes_payment_method_even_on_hundreds(ledger):
    add,plans = ledger
    add('rmb',code='CNY',amount='1200')
    add('paid',amount='1200',paid=True)
    add('later',amount='1200',date='2026-12-01')
    add('usd',amount='1200')
    row = transaction(amount='1,200.00')
    result = incoming.resolve(None,None,row,[],{})
    assert result['target']['key']=='usd' and result['target']['amount']=='1200.00'
    assert result['target']['currency']=='USD' and not result['reason']
    assert 'registered_link' not in result


def test_direct_ambiguity_blocks_fallback_and_is_selectable(environment,ledger):
    db,(actor,*_) = environment
    add,plans = ledger
    add('one')
    add('two')
    add('rmb',code='CNY')
    plans.append(registered(currency='USD',method='赵震锋中行',amount='93.69'))
    image = uuid4()
    source = receipt(title='收入金额(美元/汇)',amount='93.69',stamp='2026/11/27 19:47:14')
    owner = screenshots.Receipt(account=bank.BOC,created_by=actor.id,content='test',results={str(image):source})
    db.add(owner)
    db.flush()
    counts = incoming.process(db,actor,owner,image,source)
    db.commit()
    row, = incoming.records(db)
    assert not row.get('target') and '2 个' in row['reason'] and counts['booked']==0
    def review(action,**data):
        return incoming.review(db,actor,owner,image,row['line'],data.pop('choice',None),'',action,**data)
    result = review('options')
    assert {o['key'] for o in result['direct']}=={'one','two'}
    assert len(result['options'])==1
    second = result['direct'][1]
    confirmed = review('manual',choice='two',signature=second['signature'],match_note='付款人已确认第二张单')
    assert confirmed['target']['key']=='two' and confirmed['stage']=='full' and confirmed['currency']=='USD'
    assert not confirmed.get('registered_link')
    assert incoming.index(db)['two']['currency']=='USD'


def test_fallback_only_matches_boc_same_payment_currency(ledger):
    add,plans = ledger
    add('rmb',code='CNY')
    plans.extend([registered(method='赵震锋工行',currency='USD',amount='93.69'),
                  registered('cny',method='赵震锋中行',currency='CNY',amount='93.69')])
    row = transaction()
    assert not incoming.resolve(None,None,row,[],{}).get('target')
    plans.append(registered('usd',method='赵震锋中行',currency='USD',amount='93.69'))
    result = incoming.resolve(None,None,row,[],{})
    assert result['reason']==bank.PENDING and result['registered_link']['currency']=='USD'
    assert result['registered_link']['payment_id'].endswith(':usd')
    assert not incoming.already_booked(transaction('收入金额（人民币元）'),[dict(row,**result)])
    assert incoming.already_booked(row,[dict(row,**result)])
    plans.append(registered('usd2',method='赵震锋中行',currency='USD',amount='93.69'))
    assert not incoming.resolve(None,None,row,[],{}).get('target')
    plans.append(registered('hundred',method='赵震锋中行',currency='USD',amount='5100.00'))
    assert '整百' in incoming.resolve(None,None,transaction(amount='5100'),[],{})['reason']


def test_unknown_currency_requires_explicit_verification_and_known_currency_cannot_switch():
    row = dict(account=bank.BOC, currency='')
    data = dict(amount='93.69',at='2026-11-27 12:00:00',payer='模拟客户')
    with pytest.raises(HTTPException,match='币种'):
        incoming.inputs(row,data)
    verified = incoming.inputs(row,dict(data,currency='USD'))
    assert verified['currency']=='USD' and verified['manual_input']
    with pytest.raises(HTTPException,match='币种'):
        incoming.inputs(dict(row,currency='USD'),dict(data,currency='CNY'))
