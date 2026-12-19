"""广发原表的识别提示只用于展示，不能改变自动核对的金额和指纹。"""
from copy import deepcopy
from datetime import datetime

import pytest

import incoming_payments as incoming


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 18, tzinfo=incoming.ZONE))
    header = ['交易时间↑', '币种', '收入', '支出', '对方账号', '对方户名', '余额', '摘要', '备注']
    body = ['2026-12-17 19:29:24', '人民币', '358.00', '1', '001', '示例分行', '9,999.00', '转账', '']
    return dict(layout='bank_columns', uncertain=[], rows=[[dict(text=s) for s in r] for r in (header, body)])


def test_broken_time_retains_readable_fields_without_auto_booking(table):
    table['rows'][1][3]['text'] = '-'
    table['rows'][1][0]['text'] = '2026-12-17 19:29:2?'
    row, = incoming.parse(table)
    assert row['ocr_time_text'] == '2026-12-17 19:29:2?'
    assert row['ocr_income'] == '358.00' and row['payer'] == '示例分行'
    assert not {'amount','at','fingerprint'} & row.keys()


def test_both_columns_nonzero_show_ocr_amount_but_cannot_post(table):
    before = deepcopy(table)
    row, = incoming.parse(table)
    assert row['reason'] == '请核实收支列及金额'
    assert row['recognition_issue'] == '收入 358.00 元、支出 1.00 元同时有值，请核实收支列'
    assert row['ocr_income'] == '358.00'
    assert row['at'] == '2026-12-17T19:29:24+08:00'
    assert not {'amount', 'possible_income', 'fingerprint', 'target'} & row.keys()
    assert table == before


def test_normalized_values_do_not_change_booking_path(table):
    body = table['rows'][1]
    body[2]['text'] = '＋￥1,358.0000'
    body[3]['text'] = '1.20'
    row, = incoming.parse(table)
    assert row['ocr_income'] == '1358.00'
    assert '支出 1.20 元' in row['recognition_issue']
    body[3]['text'] = '0.00'
    valid, = incoming.parse(table)
    assert valid['amount'] == '1358.00' and valid['fingerprint']
    assert 'recognition_issue' not in valid and 'ocr_income' not in valid
    table['uncertain'] = [2]
    uncertain, = incoming.parse(table)
    assert uncertain['possible_income'] == '1358.00'
    assert '收支方向' in uncertain['recognition_issue']
    assert not {'amount', 'ocr_income', 'fingerprint'} & uncertain.keys()


@pytest.mark.parametrize('column, value, issue', [
    (1, '美元', '币种'), (1, '', '收支'), (2, '35 8', '收入列'), (2, '3.581', '收入列'),
])
def test_invalid_income_or_currency_has_no_grouping_amount(table, column, value, issue):
    table['rows'][1][column]['text'] = value
    row, = incoming.parse(table)
    assert issue in row['recognition_issue']
    assert not {'amount', 'ocr_income', 'possible_income', 'fingerprint'} & row.keys()


@pytest.mark.parametrize('label,issue', [
    ('收入 支出', '同一列'), ('收入', '收入列表头重复'), ('币种', '币种列表头重复'),
    ('收入合计', '合计'), ('收入（USD）', '外币'),
])
def test_conflicting_headers_do_not_expose_grouping_amount(table, label, issue):
    table['rows'][0][3]['text'] = label
    row, = incoming.parse(table)
    assert issue in row['recognition_issue']
    assert 'ocr_income' not in row and 'fingerprint' not in row


@pytest.mark.parametrize('part,field', [(0, 'colspan'), (1, 'rowspan')])
def test_spanning_cells_do_not_provide_amount(table, part, field):
    table['rows'][part][2][field] = 2
    row, = incoming.parse(table)
    assert '合并单元格' in row['recognition_issue']
    assert 'ocr_income' not in row


@pytest.mark.parametrize('column,issue', [(0, '交易时间'), (5, '对方户名')])
def test_missing_identity_field_does_not_create_fingerprint(table, column, issue):
    table['rows'][1][3]['text'] = '-'
    table['rows'][1][column]['text'] = ''
    row, = incoming.parse(table)
    assert issue in row['recognition_issue']
    assert row['reason'] == '请核对表头、交易时间、币种及收入金额'
    assert 'amount' not in row and 'fingerprint' not in row
