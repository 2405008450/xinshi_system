"""店铺公司微信单张收款详情，全部使用虚构明细。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256

import pytest

import icbc_receipt
from shop_receipt import parse_shop


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(icbc_receipt, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=icbc_receipt.BUSINESS_TIMEZONE))


def table(*rows):
    return dict(rows=[[dict(text=text) for text in row] for row in rows])


def receipt(payment='￥+1,230.5000', actual='+￥1,230.50', status='支付成功', stamp='2026-12-1513:12:08',
            serial='1234567'):
    return table(['', '收款详情', ''], ['', '支付金额', ''], ['', payment, ''],
                 ['交易状态', '', status], ['用户实付金额', '', actual],
                 ['商品名称', '模拟公司翻译订单', ''], ['交易时间', '', stamp],
                 ['交易单号', serial, '复制'], ['商户单号', '9876543210987654321098765432'], ['发起退款'])


@pytest.mark.parametrize('label', ['交易时间','交易时问'])
def test_partial_clock_and_amounts_are_evidence_only(label):
    table = receipt(payment='16.24', actual='16.24', stamp='2026-12-15 13:12:O8')
    table['rows'][6][0]['text'] = label
    row, = parse_shop(table)
    assert row['shop_payment_amount'] == row['shop_actual_amount'] == '16.24'
    assert (row.get('ocr_time_text') or row['shop_evidence']['time'][0]['text']) == '2026-12-15 13:12:O8'
    assert not {'amount','at','fingerprint'} & row.keys()


def test_valid_receipt_identifies_only_payment_and_right_hand_time():
    source = receipt()
    before = deepcopy(source)
    row, = parse_shop(source)
    assert source == before
    assert row['line'] == 3 and not row['payer'] and not row['serial'] and not row['counterparty']
    assert row['currency'] == 'CNY' and not row['date_only'] and row['at'] == '2026-12-15T13:12:08+08:00'
    assert row['amount'] == row['shop_payment_amount'] == row['shop_actual_amount'] == '1230.50'
    assert row['fingerprint'] == sha256(b'|2026-12-15T13:12:08+08:00|1230.50').hexdigest()
    assert {k: v[0]['line'] for k, v in row['shop_evidence'].items()} == {
        'payment': 3, 'actual': 5, 'time': 7, 'status': 4}


def test_actual_field_may_be_absent_and_only_explicit_payer_used():
    source = table(['支付金额（元）\n＋￥1，230.5000'], ['付款人姓名：模拟甲'],
                   ['支付时间', '2026-12-1509:10:11'], ['交易时间', '2026年12月15日13时12分08秒'])
    row, = parse_shop(source)
    assert row['line'] == 1 and row['payer'] == '模拟甲' and row['amount'] == '1230.50'
    assert row['at'] == '2026-12-15T13:12:08+08:00' and row['fingerprint']
    assert row['shop_actual_amount'] is None and not row['shop_evidence']['actual']


@pytest.mark.parametrize('status', ['支付失败', '交易失败', '退款成功', '已退款', '部分退款', '已撤销',
                                    '待支付', '已关闭', '退款中', '未支付', ''])
def test_failed_refunded_and_unknown_status_not_booked(status):
    row, = parse_shop(receipt(status=status))
    assert 'fingerprint' not in row and '交易状态' in row['reason']


@pytest.mark.parametrize('extra', [['交易状态', '退款成功'], ['交易时间', '2026-12-15 13:00:00'],
                                    ['支付金额'], ['用户实付金额', '1230.50'], ['交易币种', '美元'],
                                    ['退款金额', '￥12.50'], ['交易方向', '支出']])
def test_repeated_fields_foreign_currency_or_refund_record_require_review(extra):
    source = receipt()
    source['rows'].extend(table(extra)['rows'])
    row, = parse_shop(source)
    assert 'fingerprint' not in row and '需人工核实' in row['reason']


@pytest.mark.parametrize('payment,actual', [
    ('-￥1230.50', '1230.50'), ('￥1230.50', '￥-1230.50'), ('0', '0'),
    ('$1230.50', '$1230.50'), ('1,230.5001', '1230.50'), ('12,30.50', '1230.50'),
    ('1230.50', ''), ('', '1230.50'), ('1230.50', '1231.50')])
def test_invalid_and_conflicting_amounts(payment, actual):
    row, = parse_shop(receipt(payment=payment, actual=actual))
    assert 'fingerprint' not in row and '金额' in row['reason']
    if actual == '1231.50':
        assert row['shop_payment_amount'] == payment and row['shop_actual_amount'] == actual
        assert '不一致' in row['reason']


@pytest.mark.parametrize('stamp', ['', '2026-12-15', '2026-02-30 12:01', '2026-12-17 20:00:01'])
def test_stamp_must_be_valid_and_beside_label(stamp):
    source = receipt(stamp=stamp)
    source['rows'].insert(7, [dict(text='2026-12-14 13:12:08')])
    row, = parse_shop(source)
    assert 'fingerprint' not in row and '交易时间' in row['reason']


@pytest.mark.parametrize('serial', ['12345', '1234567***0123456789012345678',
                                    '12345678901234 12345678901234', '12345678901234…12345678901234'])
def test_partial_transaction_numbers_not_used_for_deduplication(serial):
    row, = parse_shop(receipt(serial=serial))
    assert not row['serial'] and row['fingerprint']


def test_explicit_unmasked_transaction_number():
    serial = '0123456789012345678901234567'
    row, = parse_shop(receipt(serial=serial))
    assert row['serial'] == serial and row['fingerprint']
