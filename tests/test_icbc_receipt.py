"""工行手机版收支详情，仅用模拟的 Paddle 表格和文字框测试。"""
from copy import deepcopy
from datetime import datetime

import pytest

import icbc_receipt as icbc
from payment_screenshot_table import borderless


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(icbc, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=icbc.BUSINESS_TIMEZONE))


def receipt(first='+￥1,234.50', second='1,234.50', stamp='2026-12-17 16:03:01'):
    values = [['收支详情'], [first], ['交易金额',second], ['交易时间',stamp], ['账户余额','9,876.00']]
    return {'rows':[[{'text':v} for v in group] for group in values]}


def test_paddle_coordinates_and_evidence():
    table = borderless([(210,0,350,45,'收支详情'), (135,80,155,113,'+'), (157,80,396,113,'￥1,234.50'),
                        (10,200,100,224,'交易金额'), (310,200,480,224,'1,234.50元'),
                        (10,250,100,274,'交易时间'), (233,250,364,274,'2026-12-17'), (385,250,485,274,'16:03:01'),
                        (10,300,100,324,'对方户名'), (300,300,475,324,'模拟单位'),
                        (10,350,100,374,'交易流水号'), (300,350,475,374,'ABC01234')])
    before = deepcopy(table)
    row, = icbc.parse_icbc(table)
    assert row['payer'] == '模拟单位' and row['serial'] == 'ABC01234'
    assert row['line'] == 3 and row['at'] == '2026-12-17T16:03:01+08:00'
    assert row['icbc_detail_amount'] == row['icbc_transaction_amount'] == row['amount'] == '1234.50'
    assert row['icbc_evidence']['detail'][0]['line'] == 2
    assert row['icbc_evidence']['transaction'][0]['text'] == '1,234.50元'
    assert row['fingerprint'] and table == before


def test_grid_multiline_cells_and_unknown_payer():
    table = {'rows':[[dict(text='收支详情\n+￥1234.500')],
                     [dict(text='交易金额\n交易时间'), dict(text='人民币 1234.5 元\n2026年12月17日16时03分01秒')]]}
    row, = icbc.parse_icbc(table)
    same, = icbc.parse_icbc(receipt())
    assert row['line'] == 2 and not row['payer'] and not row['serial'] and not row['date_only']
    assert row['fingerprint'] == same['fingerprint']


def test_icbc_card_owner_is_not_payer():
    values = [['收支详情'], ['+8.745.67'], ['******12'], ['交易卡号', '****1234'],
              ['交易账户', '****1234'], ['交易户名', '模拟收款人'], ['交易时间', '2026-11-26 15:33:31'],
              ['业务摘要', '他行汇入'], ['交易金额', '8,745.67'], ['查看全部']]
    row, = icbc.parse_icbc({'rows':[[dict(text=v) for v in group] for group in values]})
    assert row['line'] == 9 and row['amount'] == '8745.67' and row['at'] == '2026-11-26T15:33:31+08:00'
    assert not row['payer'] and not row['counterparty'] and row['fingerprint']
    assert row['icbc_evidence']['detail'][0]['text'] == '+8.745.67'


def test_icbc_both_grouping_commas_read_as_dots():
    table = receipt('+7.048.67', '7.048.67', '2026-11-2715:33:32')
    rows = table['rows']
    table['rows'] = [*rows[:2], [], [], [], [], rows[3],
                     [dict(text='业务摘要'), dict(text='他行汇入')], rows[2]]
    row, = icbc.parse_icbc(table)
    clean, = icbc.parse_icbc(receipt('+7,048.67','7,048.67','2026-11-27 15:33:32'))
    assert row['line'] == 9 and row['fingerprint'] == clean['fingerprint']
    assert row['amount'] == row['icbc_detail_amount'] == row['icbc_transaction_amount'] == '7048.67'
    assert row['icbc_evidence']['detail'] == [dict(line=2,text='+7.048.67')]
    assert row['icbc_evidence']['transaction'] == [dict(line=9,text='7.048.67')]


@pytest.mark.parametrize('first,second,summary', [
    ('+7.048.67','7.048.68','他行汇入'), ('+7.048.67','7.048.67','他行汇出'),
    ('7.048.67','7.048.67','他行汇入'), ('+7.48.67','7.48.67','他行汇入'),
    ('+7.048.67','7.048.67',''), ('-7.048.67','7.048.67','他行汇入'),
])
def test_icbc_two_ambiguous_amounts_need_independent_income_evidence(first,second,summary):
    table = receipt(first,second)
    table['rows'].append([dict(text='业务摘要'),dict(text=summary)])
    row, = icbc.parse_icbc(table)
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


@pytest.mark.parametrize('first,second', [
    ('+ ￥7.048.67', '人民币7.048.67元'), ('+7,048.67', '7.048.67'),
    ('+7.048.67', '7048.67'), ('￥+7.048.67', '7,048.67元'),
])
def test_icbc_grouping_crosscheck(first, second):
    table = receipt(first, second)
    table['rows'].append([dict(text='业务摘要'), dict(text='跨行汇入')])
    row, = icbc.parse_icbc(table)
    assert row['amount'] == '7048.67'
    assert row['icbc_evidence']['summary'][0]['text'] == '跨行汇入'


@pytest.mark.parametrize('first,second,extra', [
    ('+7.048.67', '7,048.67', []),
    ('+7.048.67', '7,048.67', ['业务摘要 他行汇出']),
    ('+7.048.67', '7,048.67', ['业务摘要 他行汇入', '交易方向 汇出']),
    ('+7.048.67', '7,048.68', ['业务摘要 他行汇入']),
    ('+7.04.867', '7,048.67', ['业务摘要 他行汇入']),
    ('+7.048.67', '7,048.67', ['业务摘要 他行汇入', '业务摘要 本行汇入']),
    ('+7,048.67', '7,048.67', ['业务摘要 他行汇出']),
])
def test_icbc_grouping_rejects_uncertain_evidence(first, second, extra):
    table = receipt(first, second)
    table['rows'].extend([dict(text=text)] for text in extra)
    row, = icbc.parse_icbc(table)
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


@pytest.mark.parametrize('stamp,expected', [
    ('2026/12/1 14:07', '2026-12-01T14:07:00+08:00'),
    ('2026-12-1716:03:01', '2026-12-17T16:03:01+08:00'),
    ('2026.12.17 00：00：00', '2026-12-17T00:00:00+08:00'),
])
def test_time_formats_and_labels_joined_to_values(stamp,expected):
    table = receipt(first='¥+1,234.5', stamp=stamp)
    table['rows'][2] = [dict(text='交易金额（元）： ＋1,234.50')]
    row, = icbc.parse_icbc(table)
    assert row['at'] == expected and row['amount'] == '1234.50'


@pytest.mark.parametrize('first,second', [
    ('+1234.50','1234.51'), ('','1234.50'), ('+1234.50',''), ('-1234.50','1234.50'),
    ('+1234.50','−1,234.50'), ('0','0'), ('+12,34.00','1234'), ('1.234','1.234'),
    ('1 234.50','1234.50'), ('USD 1234','1234'), ('-10','-10'), ('+123','123余额1,999'),
    ('+1.234.56','1.234.56'), ('+1.234.56','1,234.57'), ('+1.23.45','123.45'),
])
def test_money_discrepancy_or_unusable_amount_never_matches(first,second):
    row, = icbc.parse_icbc(receipt(first,second))
    assert 'fingerprint' not in row and '需人工核实' in row['reason']
    if second == '1234.51':
        assert '不一致' in row['reason']
        assert (row['icbc_detail_amount'],row['icbc_transaction_amount']) == ('1234.50','1234.51')


@pytest.mark.parametrize('stamp',['','2026-12-17','2026-13-14 13:00','2026-12-17 20:00:01','2026-12-17 24:01:00'])
def test_invalid_transaction_time(stamp):
    row, = icbc.parse_icbc(receipt(stamp=stamp))
    assert 'fingerprint' not in row and '交易时间' in row['reason']


@pytest.mark.parametrize('extra',['收支详情','交易金额:1234.50','交易时间:2026-12-17 10:00','币种:美元','交易方向:支出'])
def test_ambiguous_receipt(extra):
    table = receipt()
    table['rows'].append([{'text':extra}])
    row, = icbc.parse_icbc(table)
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


def test_right_hand_value_is_not_an_amount_below_the_label():
    table = receipt(second='')
    table['rows'].insert(3,[dict(text='1234.50')])
    row, = icbc.parse_icbc(table)
    assert 'fingerprint' not in row and row['icbc_transaction_amount'] is None
