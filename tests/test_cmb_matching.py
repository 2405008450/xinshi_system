"""招行人民币进账、同额候选及外币人工关联。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException

import cmb_exchange
import finance_payment_screenshots as screenshots
import icbc_matching as bank
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_icbc_matching import registered


@pytest.fixture
def ledger(monkeypatch):
    registered_payments = []
    units = []
    monkeypatch.setattr(incoming,'client_directory',lambda db:{'甲公司':['a']})
    monkeypatch.setattr(incoming,'candidates',lambda *a,**kw:units)
    monkeypatch.setattr(bank,'payment_plans',lambda db,items:registered_payments)
    monkeypatch.setattr(screenshots,'can_manage_hr',lambda *_:True)
    return units,registered_payments


def transaction():
    return dict(account=bank.CMB, image='a', line=3, at='2026-11-27T15:33:00+08:00',payer='甲公司',
                date_only=False,currency='CNY',amount='391.85',fingerprint='receipt')


def test_cmb_precedence_and_account(ledger):
    units,plans=ledger
    row=transaction()
    plans.extend([registered('other',method='赵震锋中行',amount='391.85'),
                  registered('foreign',method='赵震锋招行',currency='EUR',amount='391.85')])
    assert not incoming.resolve(None,None,row,[],{}).get('target')
    plans.append(registered('mine',method='赵震锋招行',amount='391.85'))
    assert incoming.resolve(None,None,row,[],{})['reason']==bank.PENDING
    units.append(dict(client='a',key='one',date='2026-11-01',created='',period='2026-11',roots=['one'],
                      full=False,paid=False,balances=[dict(currency='CNY',amount='391.85',received='0',remaining='391.85')]))
    direct = incoming.resolve(None,None,row,[],{})
    assert direct['target']['key']=='one' and not direct.get('registered_link')
    units.append(dict(units[0],key='two',roots=['two']))
    assert '2 个' in incoming.resolve(None,None,row,[],{})['reason']


@pytest.mark.parametrize('account,method,other',[
    ('zzf_cmb','赵震锋招行','LUU招行'), ('ljq_cmb','LUU招行','赵震锋招行')])
@pytest.mark.parametrize('currency,rate,expected,gap',[
    ('USD','7.8370','391.85','0.00'), ('EUR','7.8210','391.05','0.80')])
def test_foreign_never_auto_and_confirmation_preserves_original(
        environment,ledger,monkeypatch,currency,rate,expected,gap,account,method,other):
    db,(actor,*_)=environment
    _,plans=ledger
    plans.extend([registered('fx',method=method,currency=currency,amount='50.00',stage='full',stage_label='全款'),
                  registered('other',method=other,currency=currency,amount='50.00'),
                  registered('wrong',method='赵震锋中行',currency=currency,amount='50.00')])
    calls=[]
    rates={currency:dict(rate=rate,day='2026-11-20')}
    def lookup(db,day):
        calls.append(day.isoformat())
        return rates
    monkeypatch.setattr(cmb_exchange,'exchange_rates',lookup)
    row=dict(transaction(),account=account)
    image=uuid4()
    row['image']=str(image)
    row.update(incoming.resolve(db,actor,row,[],{}))
    assert not row.get('target') and calls==[]
    owner=screenshots.Receipt(account=account,created_by=actor.id,content='test',
                              results={str(image):{},incoming.KEY:[row]})
    db.add(owner)
    db.commit()
    def review(action,**fields):
        return screenshots.review_payment(owner.id,image,3,screenshots.Review(action=action,**fields),db,actor,account)
    choices=review('options')
    assert choices['options']==[] and calls==['2026-11-27']
    candidate,=choices['foreign']
    assert candidate['registration']['method']==method
    assert candidate['gap']==gap
    fx=candidate['registration']['conversion']
    assert fx==dict(rate=rate,day='2026-11-20',converted=expected,gap=gap)
    fields=dict(choice=candidate['key'],signature=candidate['signature'])
    with pytest.raises(HTTPException, match='匹配说明'):
        review('manual',**fields)
    rates[currency]['rate']='7.90'
    with pytest.raises(HTTPException,match='变化'):
        review('manual',**fields,match_note='汇率已更新')
    rates[currency]['rate']=rate
    confirmed=review('manual',**fields,match_note='核实客户换汇凭证')
    link=confirmed['registered_link']
    assert link['amount']=='50.00' and link['currency']==currency and link['conversion']==fx
    assert confirmed['amount']=='391.85' and confirmed['currency']=='CNY'
    assert confirmed['resolution']=='人工核对' and not incoming.index(db)
    cancel=review('cancel',version=confirmed['reviewed_at'])
    assert not cancel.get('target') and cancel['history'][-1]['registered_link']==link
    rates.clear()
    missing=review('options',version=cancel['reviewed_at'])
    assert not missing['foreign'] and missing['missing_rates']==[currency]


def test_two_dates_same_name_and_amount_are_separate(environment,ledger):
    db,(actor,*_)=environment
    def upload(day):
        image=uuid4()
        data=[['2026.11','全部','筛选'],[day],['￥','甲公司','+￥391.85'],['转账','15:33']]
        source={'rows':[[dict(text=v) for v in line] for line in data]}
        owner=screenshots.Receipt(account=bank.CMB,created_by=actor.id,content='test',results={str(image):source})
        db.add(owner)
        db.flush()
        assert screenshots.can_auto_match(bank.CMB,source)
        assert incoming.process(db,actor,owner,image,source)['checked']==1
        db.commit()
    upload('11.27')
    upload('11.28')
    upload('11.27')
    assert sorted(r['at'][:10] for r in incoming.records(db))==['2026-11-27','2026-11-28']
