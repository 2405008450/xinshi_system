"""农行手机版模拟凭证，不使用业务库或真实交易资料。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256

import pytest

import icbc_receipt
from abc_receipt import parse_abc
from payment_receipt_remarks import attach_remarks


@pytest.fixture(autouse=True)
def business_clock(monkeypatch):
    monkeypatch.setattr(icbc_receipt,'now',lambda:datetime(2026,12,17,20,tzinfo=icbc_receipt.BUSINESS_TIMEZONE))


def receipt(amount='+35.25',stamp='2026-12-14 18:22:05',payer='模拟客户',account='00000123456',extra=()):
    rows=[['19:30','80%'],['<','明细查询'],['模拟收款卡号','00000000001'],['交易金额',amount],
          ['交易时间',stamp],['交易摘要','代付'],['对方户名',payer],['对方账户',account],
          ['交易类型','转账'],['交易渠道','电子商务'],['本次余额','1,234.50'],['交易附言','模拟订单'],
          ['','客户ID：模拟编号'],['','第三行'],*extra]
    return dict(layout='aligned',rows=[[dict(text=value) for value in row] for row in rows])


def test_mobile_receipt_uses_named_fields_and_original_line_only():
    table=receipt()
    before=deepcopy(table)
    row,=parse_abc(table)
    assert row['line']==4 and row['amount']=='35.25' and row['currency']=='CNY'
    assert row['at']=='2026-12-14T18:22:05+08:00' and not row['date_only']
    assert row['payer']=='模拟客户' and row['counterparty']=='00000123456' and not row['serial']
    assert row['fingerprint']==sha256('模拟客户|2026-12-14T18:22:05+08:00|35.25'.encode()).hexdigest()
    assert 'transaction_remark' not in row and 'transaction_accounts' not in row
    attach_remarks(table,[row],account='zzf_abc')
    assert row['transaction_remark_items']==[dict(label='交易附言',value='模拟订单\n客户ID：模拟编号\n第三行')]
    assert table==before


@pytest.mark.parametrize('money', ['+1234.5', '＋￥１，２３４．５０００', '人民币 + 1,234.50元',
                                    '（人民币元）：+1,234.50', '¥+1,234.50'])
def test_positive_renminbi_and_compact_timestamp(money):
    row,=parse_abc(receipt(money,'2026/12/1418：22：05',extra=[['交易币种','人民币']]))
    assert row['amount']=='1234.50' and row['at']=='2026-12-14T18:22:05+08:00'
    assert row['fingerprint']


def test_labels_in_the_same_cell_and_wrapped_payer():
    table=receipt()
    table['rows'][3:5]=[[dict(text='交易金额：+33.00\n交易时间：2026年12月12日18时05分10秒')]]
    table['rows'].insert(6,[dict(text=''),dict(text='有限公司')])
    row,=parse_abc(table)
    assert row['line']==4 and row['amount']=='33.00'
    assert row['payer']=='模拟客户有限公司' and row['at']=='2026-12-12T18:05:10+08:00'


@pytest.mark.parametrize('amount', ['','123.00','-50','−50.00','﹣50.00','+0','+1,23.00','+1.234',
                                    '+10.20 30','+1O.00','+10*','++25.00','+$30.00','+15欧元','+23.00-'])
def test_no_fingerprint_for_uncertain_direction_or_incomplete_amount(amount):
    row,=parse_abc(receipt(amount))
    assert row['line']==4 and row['reason'] and 'fingerprint' not in row and 'amount' not in row


@pytest.mark.parametrize('field', [['币种','美元'],['交易币种','EUR'],['交易币种',''],
                                   ['交易金额','+35.25'],['交易时间','2026-12-14 18:22:05'],
                                   ['对方账户','00000123456'],['对方户名','乙'],['交易方向','借方'],
                                   ['交易类型','转出'],['支出金额','-35.25']])
def test_foreign_outgoing_and_duplicate_values_are_not_automatically_booked(field):
    row,=parse_abc(receipt(extra=[field]))
    assert row['reason'] and 'fingerprint' not in row


@pytest.mark.parametrize('stamp',['','2026/02/30 10:10:10','2026-12-17 20:05:00','18:20'])
def test_never_substitute_phone_clock_or_posting_time(stamp):
    row,=parse_abc(receipt(stamp=stamp,extra=[['记账时间','2026-12-05 14:00:00']]))
    assert row['reason'] and 'fingerprint' not in row and 'at' not in row


@pytest.mark.parametrize('payer,account',[('', ''), ('模拟*客户','0001***'), ('模拟…','0001'), ('甲乙','01残')])
def test_masked_or_missing_name_is_not_passed_as_full_name_but_retains_transaction(payer,account):
    row,=parse_abc(receipt(payer=payer,account=account))
    assert row['payer']=='' and row['fingerprint'] and row['amount']=='35.25'


def test_no_borrowing_from_other_fields():
    table=receipt(extra=[['到账金额','+55.00'],['客户名称','其他户名'],['交易账户','0001234']])
    for i in (3,6,7):
        table['rows'][i]=[]
    row,=parse_abc(table)
    assert not row['payer'] and not row['counterparty'] and 'fingerprint' not in row and 'amount' not in row
