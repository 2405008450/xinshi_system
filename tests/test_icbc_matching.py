"""工行手机单笔核对规则与流水生命周期。只读模拟付款，凭证存于内存库。"""
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as screenshots
import icbc_matching as bank
import icbc_receipt
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_icbc_receipt import receipt as table


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(icbc_receipt, 'now', lambda: datetime(2026,12,17,22,tzinfo=incoming.ZONE))
    monkeypatch.setattr(screenshots, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(incoming, 'candidates', lambda *a,**kw: [])
    plans = []
    monkeypatch.setattr(bank, 'payment_plans', lambda db,units: plans)
    return plans


def registered(key='p1', **values):
    unit = dict(key='translation:1', module='translation', roots=['p1'], board='board',
                client='client', clientName='模拟客户', period='2026-11', special=True,
                label='测试单元', amount='2300.00', received='1234.50')
    return dict(dict(unit=unit, payment_id='translation:project:p1:'+key, stage='mid',
                     stage_label='第1次进度款', currency='CNY', method='赵震锋工行', amount='1234.50',
                     start_date='2026-11-22', end_date='2026-11-22', is_range=False,
                     time='00:00:00'), **values)


def transaction(amount='1,234.50', stamp='2026-11-27 23:59:59'):
    row, = icbc_receipt.parse_icbc(table('+'+amount, amount, stamp))
    return dict(row, account=bank.ACCOUNT)


def test_clock_manual_cross_currency_requires_current_proof(setup,monkeypatch):
    import payment_proof_store as store
    image=str(uuid4())
    plan=registered(currency='USD',proof_images=[image])
    setup.append(plan)
    row=transaction()
    assert not bank.registration_options(None,None,row,[])['options']
    monkeypatch.setattr(store,'available',lambda db:True)
    doc=dict(transactions=[dict(transaction_amount='1234.50',currency='EUR',
                                transaction_date='2026-11-27',transaction_time='23:50')])
    monkeypatch.setattr(store,'documents',lambda db,ids:{image:doc})
    probe=dict(row,_proof_clock_unit=plan['unit']['key'])
    option,=bank.registration_options(None,None,probe,[],registration_only=True)['options']
    assert option['registration']['currency']=='USD' and option['gap']=='0.00'
    args=(None,None,probe,[],option['key'],option['signature'],'')
    result=bank.confirm_registration(*args,registration_only=True)
    assert result['registered_link']['currency']=='USD' and '不换汇' in result['match_details'][-2]
    doc['transactions'][0]['transaction_amount']='1234.51'
    with pytest.raises(HTTPException):
        bank.confirm_registration(*args,registration_only=True)


@pytest.mark.parametrize('day,expected', [('2026-11-21',False), ('2026-11-22',True),
                                           ('2026-12-02',True), ('2026-12-03',False)])
def test_five_natural_days(setup,day,expected):
    setup.append(registered(start_date=day, end_date=day))
    result = incoming.resolve(None,None,transaction(),[],{})
    assert (result['reason']==bank.PENDING) is expected
    assert bool(result.get('registered_link')) is expected


@pytest.mark.parametrize('day,expected', [('26',False), ('27',True), ('28',True), ('29',False)])
def test_payment_range_gets_no_grace_period(setup,day,expected):
    setup.append(registered(is_range=True, start_date='2026-11-27', end_date='2026-11-28', time=None))
    row = transaction(stamp='2026-11-'+day+' 00:00:01')
    assert bool(incoming.resolve(None,None,row,[],{}).get('target')) is expected


@pytest.mark.parametrize('amount', ['100','1,100.00','2,000','2,100','18,000.00','1,000,000'])
def test_all_hundreds_are_manual(setup,amount):
    row = transaction(amount)
    setup.append(registered(amount=row['amount']))
    result = incoming.resolve(None,None,row,[],{})
    assert not result.get('target') and '整百' in result['reason']
    assert bank.registration_options(None,None,row,[])['options'][0]['gap']=='0.00'


def test_never_combine_fields_from_multiple_payments(setup):
    setup.extend([registered(method='赵震锋中行'), registered('p2', amount='1234.49'),
                  registered('p3', currency='USD'),registered('p4', start_date='2026-11-20',end_date='2026-11-20')])
    row = transaction()
    assert not incoming.resolve(None,None,row,[],{}).get('target')
    options = bank.registration_options(None,None,row,[])['options']
    assert [(o['gap'],o['date_gap']) for o in options]==[('0.00',5),('0.00',7),('0.01',5)]
    assert all(o['issues'] for o in options)


def upload(db,user,source):
    image = uuid4()
    receipt = screenshots.Receipt(account=bank.ACCOUNT, created_by=user.id, content='test',
                                  results={str(image):source})
    db.add(receipt)
    db.flush()
    assert screenshots.can_auto_match(receipt.account,source)
    counts = incoming.process(db,user,receipt,image,source)
    db.commit()
    assert counts['booked']==0
    return receipt,image,receipt.results[incoming.KEY][0]


def test_multiple_installments_require_selection_and_note(environment,setup):
    db,(actor,*_) = environment
    setup.extend([registered(), registered('p2',stage_label='第2次进度款')])
    receipt,image,row = upload(db,actor,table(stamp='2026-11-27 18:30:00'))
    assert '2 条付款登记符合' in row['reason'] and not row.get('target')
    def review(**data):
        return screenshots.review_payment(receipt.id,image,row['line'],screenshots.Review(**data),db,actor,bank.ACCOUNT)
    one,two = review(action='options')['options']
    assert one['key']==two['key'] and one['signature']!=two['signature']
    fields = dict(choice=two['key'],signature=two['signature'],action='manual')
    with pytest.raises(HTTPException,match='匹配说明'):
        review(**fields)
    result = review(**fields,match_note='核对第二期凭证')
    assert result['stage']=='mid' and result['registered_link']['stage_label']=='第2次进度款'
    assert result['reviewer'] and not result['reason']
    assert not incoming.index(db) and not incoming.board_entry(db,'board')
    assert not incoming.special_entry(db,'client','2026-11',None)
    assert review(action='options',version=result['reviewed_at'])['options'][1]['occupied'] is False
    paged = review(action='options', version=result['reviewed_at'], candidate_page={'mode':'gap'}, include_paid=True)
    assert paged['current_choice']['registration']['payment_id'] == result['registered_link']['payment_id']
    assert paged['options'] == [one]
    canceled = review(action='cancel', version=result['reviewed_at'])
    assert not canceled.get('registered_link') and canceled['history'][-1]['match_note']=='核对第二期凭证'
    setup.pop()
    retried = review(action='retry', version=canceled['reviewed_at'])
    assert retried['reason']==bank.PENDING and retried['resolution']=='系统自动核对'
    setup[0]['amount']='1000.00'
    with pytest.raises(HTTPException,match='已变化'):
        review(action='review',choice=one['key'],match_note='已核实',version=retried['reviewed_at'])


def test_repeat_payment_never_occupies_a_second_registration(environment,setup):
    db,(actor,*_) = environment
    setup.append(registered())
    first = table(stamp='2026-11-27 12:00:00')
    receipt,image,row = upload(db,actor,first)
    assert row['reason']==bank.PENDING
    second = table(stamp='2026-11-27 12:05:00')
    _,_,blocked = upload(db,actor,second)
    assert '已关联其他流水' in blocked['reason'] and not blocked.get('target')
    assert len(incoming.records(db))==2
    _,_,retained = upload(db,actor,table(stamp='2026-11-27 12:00:00'))
    assert retained['duplicate_detected_at'] and retained['registered_link']==row['registered_link']
    assert sum(bool(r.get('target')) for r in incoming.records(db))==1
    assert not receipt.results[incoming.KEY]


def test_unreadable_or_conflicting_amounts_never_auto_link(environment,setup):
    db,(actor,*_) = environment
    setup.append(registered())
    owner,image,row = upload(db,actor,table(second='1,234.51',stamp='2026-11-27 12:00:00'))
    assert '金额不一致' in row['reason'] and not row.get('fingerprint') and not row.get('target')
    # 流水信息不完整时允许重新比对，仍须保留原核对状态，不能自动登记付款。
    retry = incoming.review(db,actor,owner,image,row['line'],None,'','retry')
    assert retry['retry_only'] and '未新增入账' in retry['retry_summary']
    original, = owner.results[incoming.KEY]
    assert original['reason'] == row['reason'] and not original.get('target') and not original.get('registered_link')
    verified = dict(at='2026-11-27 12:00:00',amount='1234.50')
    option, = incoming.review(db,actor,owner,image,row['line'],None,'','options',**verified)['options']
    result = incoming.review(db,actor,owner,image,row['line'],option['key'],'','manual',
                             match_note='复核原件后确认金额',signature=option['signature'],**verified)
    assert result['manual_input'] and result['registered_link'] and result['history'][-1]['reason']==row['reason']


def test_registration_gap_and_receivable_balance_gap_are_independent(setup):
    record = registered(amount='700.00')
    record['unit']['balances'] = [dict(currency='CNY',amount='1000',received='300',remaining='700')]
    setup.append(record)
    option, = bank.registration_options(None,None,transaction('700.00'),[])['options']
    assert option['net_due']=='700.00' and option['net_gap']=='0.00'
    record['unit']['balances'][0].update(received='299.99',remaining='700.01')
    option, = bank.registration_options(None,None,transaction('700.00'),[])['options']
    assert option['gap']=='0.00' and option['net_gap']=='0.01'
