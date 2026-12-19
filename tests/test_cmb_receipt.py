"""招行手机流水模拟图，客户、金额及时间均为测试值。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256

import pytest

import cmb_receipt
from cmb_receipt import parse_cmb
from payment_receipt_groups import grouped_files
from tests.test_chat_participant_access import environment
from tests.test_payment_receipt_groups import archive, image


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(cmb_receipt, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=cmb_receipt.BUSINESS_TIMEZONE))


def table(*rows):
    return dict(rows=[[dict(text=value) for value in row] for row in rows])


def receipt(day='11.26', amount='+￥31.00', clock='10:13'):
    return table(['', '', '账单', ''], ['2026.11', '', '全部', '筛选'], ['11月', '分析'],
                 ['11.27'], ['￥', '模拟 甲公司', '', '123456...', '+￥7,048.67'],
                 ['', '转账', '15:33'], [day], ['￥', '', '乙公司', '', amount], [clock])


def test_multiple_transactions_in_one_aligned_file():
    source = receipt()
    original = deepcopy(source)
    one, two = parse_cmb(source)
    assert source == original
    assert (one['line'], one['payer'], one['amount']) == (5, '模拟甲公司', '7048.67')
    assert (two['line'], two['payer'], two['amount']) == (8, '乙公司', '31.00')
    assert one['at'] == '2026-11-27T15:33:00+08:00' and two['at'] == '2026-11-26T10:13:00+08:00'
    for row in (one, two):
        assert not row['date_only'] and row['currency'] == 'CNY'
        assert row['fingerprint'] == sha256(f"{row['payer']}|{row['at']}|{row['amount']}".encode()).hexdigest()


def test_day_reused_without_borrowing_another_payments_clock():
    source = table(['2026年11月'], ['11月27日'], ['￥甲公司＋￥7，048.67'], ['¥', '乙公司', '+', '¥31'],
                   ['转账 16：07：23'], ['2026.12'], ['1日'], ['￥甲公司+￥1.00'])
    one, two, three = parse_cmb(source)
    assert one['date_only'] and one['at'] == '2026-11-27T00:00:00+08:00' and one['amount'] == '7048.67'
    assert not two['date_only'] and two['at'] == '2026-11-27T16:07:23+08:00' and two['amount'] == '31.00'
    assert three['date_only'] and three['at'] == '2026-12-01T00:00:00+08:00'


@pytest.mark.parametrize('money,expected', [
    ('+￥1,230.0000', '1230.00'), ('￥+1,230.5000', '1230.50'), ('＋1，230.000', '1230.00'),
    ('RMB + 1,230.1000', '1230.10'), ('￥ + 1,230.0100', '1230.01')])
def test_symbol_order_grouping_and_trailing_zeroes(money, expected):
    row, = parse_cmb(table(['2026.11'], ['11.27'], ['￥', '甲公司', '123456...', money], ['10:19']))
    assert row['payer'] == '甲公司' and row['amount'] == expected and row['fingerprint']


@pytest.mark.parametrize('money', ['-￥1,230.00', '￥−1,230.00', '− ￥+1,230.00'])
def test_debit_not_turned_into_income(money):
    _, row = parse_cmb(receipt(amount=money))
    assert 'fingerprint' not in row


@pytest.mark.parametrize('day,amount,clock', [
    ('11.31', '+￥31.00', '10:13'), ('11.O8', '+￥31.00', '10:13'), ('12.05', '+￥31.00', '10:13'),
    ('2026-12-17', '+￥31.00', '20:01'), ('11.27', '+￥31.00', '25:13'),
    ('11.27', '+￥31.00', '10:13 11:14'), ('11.27', '+￥31.00', '10:1O'),
    ('11.26', '-￥31.00', ''), ('11.26', '+$31.00', ''), ('11.26', '+￥0.00', ''),
    ('11.26', '+￥31.005', ''), ('11.26', '+￥3,1.00', ''), ('11.26', '+￥31.00 +￥21.00', '')])
def test_malformed_item_never_affects_other_transaction(day, amount, clock):
    one, two = parse_cmb(receipt(day, amount, clock))
    assert one['fingerprint'] and 'fingerprint' not in two and '需人工核实' in two['reason']


@pytest.mark.parametrize('rows', [
    [['11.27'], ['￥甲公司+￥13.00']], [['2026.11'], ['￥甲公司+￥13.00']],
    [['2026.11'], ['11.27'], ['甲公司+13.00']], [['2026.11'], ['11.27'], ['￥', '+￥13.00']],
    [['2026.11'], ['11.27'], ['￥甲公司+￥13.00\n￥乙公司+￥31.00']], [['账单'], ['筛选']]])
def test_incomplete_receipts_require_review(rows):
    row, = parse_cmb(table(*rows))
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


def test_file_group_requires_all_transactions_and_dates(environment):
    db, (actor, *_) = environment
    a, b, c, d, e, f, g = (image(db, actor, digest) for digest in 'abcdef0')
    archive(db, actor, {a:receipt(), b:receipt(amount='+¥31'), c:receipt(day='11.25'),
                        d:receipt(clock='10:14'), e:receipt(clock=''), f:receipt(clock='00:00'),
                        g:receipt(amount='')}, account='zzf_cmb')
    assert {frozenset(uid for _, uid in group) for group in grouped_files(db, 'zzf_cmb')} == {
        frozenset(group) for group in [(a, b), (c,), (d,), (e,), (f,), (g,)]}


@pytest.mark.parametrize('cells,name,amount', [
    (['Q', 'LW3Now1234567890123...', '+￥391.85'], 'LW3Now1234567890123...', '391.85'),
    (['QLW3Now1234567890123…＋￥391.85'], 'LW3Now1234567890123...', '391.85'),
    (['支付宝支付科技有限公司', '+', '￥4.40'], '支付宝支付科技有限公司', '4.40'),
    (['支付宝支付科技有限公司', '+', '￥40.71'], '支付宝支付科技有限公司', '40.71'),
    (['QTech有限公司', '+￥40.71'], 'QTech有限公司', '40.71'),
    (['￥', 'QTech有限公司', '+￥40.71'], 'QTech有限公司', '40.71'),
])
@pytest.mark.parametrize('account', ['ljq_cmb', 'zzf_cmb'])
def test_cmb_icon_fallback(account,cells,name,amount):
    from icbc_matching import mobile_parser
    source = table(['2026.11'], ['11.27'], cells, ['转账 10:19'])
    before = deepcopy(source)
    row, = mobile_parser(account)(source)
    expected, = parse_cmb(table(['2026.11'], ['11.27'], ['￥',name,'+￥'+amount], ['转账 10:19']))
    assert source == before
    assert (row['payer'], row['amount'], row['fingerprint']) == (name,amount,expected['fingerprint'])
    assert 'reason' not in row and row['at'] == expected['at']


@pytest.mark.parametrize('cells', [
    ['本月收入','+￥391.85'], ['收入 2 笔','+￥391.85'], ['Q','+￥391.85'], ['收入合计','+￥391.85'], ['余额','+￥391.85'],
    ['Q','甲公司','-￥391.85'], ['甲公司','+￥0.00'], ['甲公司','+￥391.855'],
    ['甲公司','+￥391.85','+￥40.71'], ['Q','甲公司','+391.85'], ['甲公司','+USD391.85'],
])
@pytest.mark.parametrize('account', ['ljq_cmb', 'zzf_cmb'])
def test_cmb_icon_fallback_rejects_invalid_rows(account,cells):
    from icbc_matching import mobile_parser
    row, = mobile_parser(account)(table(['2026.11'], ['11.27'], cells, ['10:19']))
    assert 'fingerprint' not in row
