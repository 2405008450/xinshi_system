"""仅用模拟文本验证支付宝进账 OCR 及人工核实分流。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256

import pytest

from alipay_receipt import parse_alipay
import icbc_receipt


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(icbc_receipt, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=icbc_receipt.BUSINESS_TIMEZONE))


def table(*rows):
    return dict(rows=[[dict(text=value) for value in row] for row in rows])


def test_aligned_and_merged_columns():
    source = table(['余额收支明细'], ['全部', '支出', '收入'], ['11月'],
                   ['', '收钱码收款-来自甲公司', '+7,048.67'], ['', '2026-11-2715:33:32', '余额9000元'],
                   ['收钱码收款-来自乙公司＋￥31.00'], ['图标', '2026-11-26 09:03:05余额9031元'],
                   ['来自', '丙 公司', '12.40'], ['2026年11月25日', '08：09', '余额999元'])
    original = deepcopy(source)
    rows = list(parse_alipay(source))
    assert source == original
    assert [(r['line'], r['payer'], r['amount'], r['at']) for r in rows] == [
        (4, '甲公司', '7048.67', '2026-11-27T15:33:32+08:00'),
        (6, '乙公司', '31.00', '2026-11-26T09:03:05+08:00'),
        (8, '丙公司', '12.40', '2026-11-25T08:09:00+08:00')]
    for r in rows:
        assert r['currency'] == 'CNY' and not r['date_only']
        assert not r['counterparty'] and not r['serial'] and not r.get('alipay_evidence')
        assert 'masked_payer' not in r
        assert r['fingerprint'] == sha256(f"{r['payer']}|{r['at']}|{r['amount']}".encode()).hexdigest()


@pytest.mark.parametrize('payer', ['B.STANISLAV', '甲公司', 'A. EXAMPLE'])
def test_qr_receipt_missing_zi_matches_complete_marker(payer):
    stamp = ['2026-12-0914:23:16', '余额240.00元']
    source = table(['收钱码收款-来' + payer, '+240.00'], stamp)
    before = deepcopy(source)
    row, = parse_alipay(source)
    expected, = parse_alipay(table(['收钱码收款-来自' + payer, '+240.00'], stamp))
    assert row == expected and row['fingerprint'] and row['payer'] == payer.replace(' ', '')
    assert source == before


@pytest.mark.parametrize('cells', [
    ['收钱码收款-来...ABC', '+240.00'], ['收钱码收款-来退款', '+240.00'],
    ['收钱码收款-来甲公司', '-240.00'], ['收钱码收款-来甲公司', '+240.00 +120.00'],
    ['备注来甲公司', '+240.00'], ['收钱码收款-来甲公司', '240.00'],
])
def test_incomplete_qr_marker_does_not_bypass_checks(cells):
    rows = parse_alipay(table(cells, ['2026-12-0914:23:16']))
    assert all('fingerprint' not in row for row in rows)


def test_masked_names_keep_income_and_timestamp_only():
    source = table(['收钱码收款-来白', '+125.00'], ['2026-12-1410:00:00', '余额0'],
                   ['收钱码收款-来', '.X +230.00'], ['2026-12-1410:10:00', '余额', '元'],
                   ['收钱码收款-来自', '+345.00'], ['图标', '2026-12-1410:20:00', '余额'],
                   ['收钱码收款-来', '+65.00'], ['2026-12-1410:30:00', '余额'])
    rows = list(parse_alipay(source))
    assert [r['amount'] for r in rows] == ['125.00', '230.00', '345.00', '65.00']
    for i, row in enumerate(rows):
        assert row['at'] == f'2026-12-14T10:{i}0:00+08:00'
        assert not row['payer'] and row['alipay_evidence'] and 'fingerprint' not in row
        assert '客户名称' in row['reason'] and '需人工核实' in row['reason']


@pytest.mark.parametrize('payer', ['甲', 'A', '*', '**', '***', '*123', '甲乙…', '12345', '□甲公司',
                                   '甲**□乙', '*陆×', '甲•*乙', '甲?*乙'])
def test_clipped_name_not_automatically_booked(payer):
    row, = parse_alipay(table(['收钱码收款-来自' + payer, '+12'], ['2026-12-13 16:07']))
    assert row['amount'] == '12.00' and row.get('alipay_evidence') and 'fingerprint' not in row
    assert 'masked_payer' not in row


@pytest.mark.parametrize('payer', ['*陆', '*N', '甲**乙', '**A', '甲***乙', '甲*', '*甲*'])
def test_mask_positions_preserved_in_customer_and_fingerprint(payer):
    row, = parse_alipay(table(['收钱码收款-来自', payer, '+12'], ['2026-12-13 16:07']))
    assert row['payer'] == payer and row['masked_payer'] is True and not row.get('alipay_evidence')
    assert row['fingerprint'] == sha256(f'{payer}|2026-12-13T16:07:00+08:00|12.00'.encode()).hexdigest()


def test_split_or_fullwidth_masks_and_missing_amount_or_time():
    rows = list(parse_alipay(table(['来自＊', '陆', '+12'], ['2026-12-13 16:07'],
                                   ['来自**陆', ''], ['2026-12-13 16:07'],
                                   ['来自*陆', '+12'])))
    assert rows[0]['payer'] == '*陆' and rows[0]['masked_payer'] and rows[0]['fingerprint']
    assert all(r['alipay_evidence'] and 'fingerprint' not in r for r in rows[1:])


@pytest.mark.parametrize('stamp', ['', '余额 +123.00', '2026-11-27', '2026-02-31 09:41:32',
                                   '2026-12-17 20:00:01', '2026/11/27 12:34 2026/11/27 12:45'])
def test_time_must_come_from_next_line_and_be_unambiguous(stamp):
    rows = [['来自甲公司+12.00']]
    if stamp:
        rows.append([stamp])
    rows.extend([['来自乙公司+34.00'], ['2026-12-17 09:21:30']])
    one, two = parse_alipay(table(*rows))
    assert one['amount'] == '12.00' and one['alipay_evidence'] and 'fingerprint' not in one
    assert '交易时间' in one['reason'] and two['fingerprint']


def test_no_spending_or_unrelated_balance_rows():
    source = table(['余额 +900.00'], ['转账 +810.00'], ['收钱码收款-甲公司', '+500.00'],
                   ['支出-来自甲公司', '+123.00'], ['退款-来自甲公司', '+15.00'],
                   ['来自甲公司', '-125.00'], ['2026-12-14 10:00:00', '余额400.00'])
    assert list(parse_alipay(source)) == []


@pytest.mark.parametrize('icon,prefix,name',[
    ('Q','–来','A.M.Z.SHAIF'), ('Q','-来','R.B.HARRISON'), ('?','-来','L.CHEONG'),
    ('','-来','**强'), ('','来','**星'), ('','-来','*平')])
def test_qr_missing_character_with_icon_or_mask(icon,prefix,name):
    row,=parse_alipay(table([icon,'收钱码收款'+prefix+name,'+200.00'],['2026-12-1114:15:05']))
    assert row['payer']==name and row['fingerprint']
    assert bool(row.get('masked_payer'))==('*' in name)


def test_other_transfer_income_requires_review():
    stamp=['2026-12-1112:25:46','余额700.00元']
    row,=parse_alipay(table(['￥','商银行转账','+700.00'],stamp,
        ['银行转账','-120.00'],stamp,['退款银行转账','+140'],stamp,['转账','+200']))
    assert row['amount']=='700.00' and row['at']=='2026-12-11T12:25:46+08:00'
    assert row['alipay_other_income']=='商银行转账' and row['name_review']
    assert not row.get('fingerprint') and not row.get('payer')


@pytest.mark.parametrize('money', ['', '+1,23.00', '+€125.00', '+0.00', '+120.001', '+30.00 +60.00'])
def test_invalid_amount_not_replaced_by_balance(money):
    row, = parse_alipay(table(['收钱码收款-来自甲公司', money], ['2026/11/26 13:16', '余额', '+125.00']))
    assert row['alipay_evidence'] and 'fingerprint' not in row and 'amount' not in row


def test_ocr_line_with_multiple_payments_is_ambiguous():
    row, = parse_alipay(table(['来自甲公司+100\n2026-11-2710:00:00\n来自乙公司+110\n2026-11-2711:00:00']))
    assert row['alipay_evidence'] and 'fingerprint' not in row and '多笔' in row['reason']


@pytest.mark.parametrize('parts,expected', [
    (['+￥1,230.0000'], '1230.00'), (['￥+1,230.5000'], '1230.50'), (['＋1，230.000'], '1230.00'),
    (['￥', '+', '1,230.0100'], '1230.01'), (['CNY', '+1,230.5000'], '1230.50')])
def test_amount_prefixes_do_not_change_masked_customer(parts, expected):
    row, = parse_alipay(table(['收钱码收款-来自*甲', *parts], ['2026-12-13 16:07']))
    assert row['payer'] == '*甲' and row['amount'] == expected and row['fingerprint']
    assert row['masked_payer']


@pytest.mark.parametrize('money', ['-￥1,230.00', '￥−1,230.00', '− ￥+1,230.00'])
def test_negative_amount_not_turned_into_income(money):
    rows = parse_alipay(table(['收钱码收款-来自甲公司', money], ['2026-12-13 16:07']))
    assert not any(row.get('fingerprint') for row in rows)
