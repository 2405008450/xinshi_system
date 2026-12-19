"""中行手机版模拟明细，含对方名称换行与人民币、美元分组。"""
from copy import deepcopy
from datetime import datetime

import pytest

from boc_receipt import boc_fingerprint, parse_boc
import icbc_receipt
from payment_receipt_groups import grouped_files
from tests.test_chat_participant_access import environment
from tests.test_payment_receipt_groups import archive, image


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(icbc_receipt, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=icbc_receipt.BUSINESS_TIMEZONE))


def receipt(title='收入金额（人民币元）', amount='2,345.67', stamp='2026/12/15 14:26:58', payer='模拟客户'):
    values = [['收入详情'], [title], [amount, ''], ['对方名称',payer], ['对方账号','查看账号'],
              ['交易时间',stamp], ['记账时间','2026/12/16 04:21:09'], ['交易币种','美元/汇'],
              ['注：交易时间与记账时间可能不同']]
    return {'rows':[[dict(text=value) for value in row] for row in values]}


@pytest.mark.parametrize('title,currency', [
    ('收入金额（人民币元）','CNY'),('收入金额 (人民币）','CNY'),('收入金额（CNY)','CNY'),
    ('收入金额（美元/汇）','USD'),('收入金额(美元）','USD'),('收入金额（美元／钞)','USD'),
    ('收入金额 ( USD )','USD'),('收入 金额 （美 元 / 汇）','USD'),('收入金额（美元/现汇）','USD'),
    ('收入金额（欧元）','EUR'),('收入金额 (欧元/汇）','EUR'),('收入金额（EUR/现汇)','EUR')])
def test_currency_only_from_title(title,currency):
    table = receipt(title)
    original = deepcopy(table)
    row, = parse_boc(table)
    assert row['amount']=='2345.67' and row['currency']==currency
    assert row['line']==3 and row['at']=='2026-12-15T14:26:58+08:00' and not row['date_only']
    assert row['payer']=='模拟客户' and not row['counterparty']
    assert row['fingerprint']==boc_fingerprint('模拟 客户',row['at'],'2345.67',currency)
    assert table==original


@pytest.mark.parametrize('footer', [
    '交易时间” 为该笔交易的提交时间：“记账时间”为后台系统对该笔',
    '交易时间"为该笔交易的提交时间', '交易时间为该笔交易的提交时间',
    '交易时间与记账时间可能不同',
])
def test_boc_footer_is_not_another_transaction(footer):
    table = receipt('收入金额（美元/汇）', '1,250.00', '2026/12/16 09:42:05')
    table['rows'][8:] = [[dict(text='附言')], [dict(text=footer)], [dict(text='交易的实际处理时间。')]]
    row, = parse_boc(table)
    assert row['at'] == '2026-12-16T09:42:05+08:00'
    assert row['currency'] == 'USD' and row['amount'] == '1250.00' and row['fingerprint']
    assert row['line'] == row['boc_evidence']['amount_line'] == 3
    assert row['boc_evidence']['time_line'] == 6
    table['rows'].pop(5)
    missing, = parse_boc(table)
    assert 'at' not in missing and 'fingerprint' not in missing


def test_repeated_time_and_wrapped_footer_are_one_receipt():
    table = receipt()
    table['rows'].extend([[dict(text='交易时间：2026-12-15 14:26:58')],
                          [dict(text='交易时间”')], [dict(text='为该笔交易的提交时间')]])
    row, = parse_boc(table)
    assert row['at'] == '2026-12-15T14:26:58+08:00'
    assert row['boc_evidence']['time_line'] == 6 and row['fingerprint']


@pytest.mark.parametrize('second', ['2026/12/15 14:26:59', '无法识别'])
def test_boc_multiple_transaction_fields_still_need_review(second):
    table = receipt()
    table['rows'].insert(5, [dict(text='交易流水号'), dict(text='123')])
    assert next(parse_boc(table))['boc_evidence']['time_line'] == 7
    table['rows'].append([dict(text='交易时间'), dict(text=second)])
    row, = parse_boc(table)
    assert 'at' not in row and 'fingerprint' not in row
    assert '交易时间识别结果不一致' in row['reason'] and '7、11' in row['reason']


def test_unknown_name_and_compact_time():
    table=receipt('收入金额(美元/汇)',amount='+$23.45',stamp='2026/12/1514:26:58',payer='')
    row,=parse_boc(table)
    assert row['payer']=='' and row['currency']=='USD' and row['amount']=='23.45'
    assert row['at']=='2026-12-15T14:26:58+08:00' and row['fingerprint']
    table['rows'].pop(3)
    without,=parse_boc(table)
    assert without['fingerprint']==row['fingerprint']


def test_wrapped_name_right_of_label():
    table=receipt(payer='模拟跨行\n客户有限')
    table['rows'].insert(4,[dict(text=''),dict(text='公司')])
    table['rows'].insert(6,[dict(text='交易流水号'),dict(text='00001234')])
    table['rows'][1]=[dict(text='收入金额'),dict(text='（人民币元）')]
    row,=parse_boc(table)
    assert row['payer']=='模拟跨行客户有限公司'
    assert row['serial']=='00001234' and row['fingerprint']
    table['rows'][3]=[dict(text='对方名称：模拟跨行\n客户有限')]
    assert next(parse_boc(table))['payer']=='模拟跨行客户有限公司'


@pytest.mark.parametrize('title,amount',[
    ('收入金额','1.00'),('金额（人民币元）','1.00'),('收入金额（港币）','1.00'),
    ('收入金额（欧元）','$1.00'),('收入金额（美元）','€1.00'),
    ('收入金额（美元/汇）','¥1.00'),('收入金额（人民币）','$1.00'),
    ('收入金额（美元）','-1'),('收入金额（美元）','0.00'),('收入金额（美元）','2,34.56'),
    ('收入金额（美元）','1 200.00'),('收入金额（人民币）',''),('收入金额（人民币）','12.345')])
def test_uncertain_or_non_income_is_manual(title,amount):
    row,=parse_boc(receipt(title,amount))
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


@pytest.mark.parametrize('stamp',['','2026-12-15','2026-02-30 12:00','2026-12-17 20:00:01'])
def test_posting_time_never_substitutes_for_transaction_time(stamp):
    row,=parse_boc(receipt(stamp=stamp))
    assert 'fingerprint' not in row and '交易时间' in row['reason']


def test_distinct_currencies_not_grouped(environment):
    db,(actor,*_)=environment
    a,b,c,d,e=(image(db,actor,digest) for digest in 'abcde')
    cny=receipt()
    usd=receipt('收入金额（美元/汇）')
    missing=receipt('收入金额')
    assert next(parse_boc(cny))['fingerprint']!=next(parse_boc(usd))['fingerprint']
    archive(db,actor,{a:cny,b:usd,c:receipt('收入金额(美元)'),d:missing,e:missing},account='zzf_boc')
    groups=grouped_files(db,'zzf_boc')
    assert {frozenset(uid for _,uid in group) for group in groups}=={
        frozenset(group) for group in [(a,),(b,c),(d,),(e,)]}
