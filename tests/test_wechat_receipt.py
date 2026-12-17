"""微信多笔进账模拟明细，不含原始收款凭证。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256

import pytest

import wechat_receipt
from payment_receipt_remarks import attach_remarks
from wechat_receipt import parse_wechat


@pytest.fixture(autouse=True)
def local_now(monkeypatch):
    monkeypatch.setattr(wechat_receipt, 'now', lambda: datetime(2026, 12, 17, 20, tzinfo=wechat_receipt.BUSINESS_TIMEZONE))


def table(*rows, read_at=None):
    return dict(rows=[[dict(text=value) for value in row] for row in rows], read_at=read_at)


def test_multiple_days_ignore_headers_avatars_and_attach_remark_once():
    source = table(['12月13日'], ['共收款3笔，合计￥1,634.00'],
                   ['图', '*甲', '￥1,200.00'], ['', '16:26:35', ''],
                   ['图片', '* 乙', '￥310.00'], ['头像文字', '14:08:09', ''],
                   ['', '*丙', '￥124.00'], ['', '10:12:03', ''],
                   ['付款备注：模拟说明'],
                   ['12月12日'], ['共收款1笔，合计￥'],
                   ['图', '*丁', '￥236.00'], ['', '21:03:28', ''])
    original = deepcopy(source)
    rows = list(parse_wechat(source))
    attach_remarks(source, rows)
    assert source == original
    assert [(r['line'], r['payer'], r['amount'], r['at']) for r in rows] == [
        (3, '*甲', '1200.00', '2026-12-13T16:26:35+08:00'),
        (5, '*乙', '310.00', '2026-12-13T14:08:09+08:00'),
        (7, '*丙', '124.00', '2026-12-13T10:12:03+08:00'),
        (12, '*丁', '236.00', '2026-12-12T21:03:28+08:00')]
    assert [r['transaction_remark'] for r in rows] == ['', '', '模拟说明', '']
    for row in rows:
        assert row['currency'] == 'CNY' and not row['date_only']
        assert not row['counterparty'] and not row['serial'] and not row.get('wechat_evidence')
        assert row['fingerprint'] == sha256(f"{row['payer']}|{row['at']}|{row['amount']}".encode()).hexdigest()


@pytest.mark.parametrize('read_at,day,expected', [
    ('2026-01-30T10:26:02+08:00', '11月19日', '2025-11-19'),
    ('2026-02-28T10:26:02+08:00', '12月20日', '2025-12-20'),
    ('2025-12-31T17:00:00Z', '1月1日', '2026-01-01'),
    ('2026-02-28T17:00:00Z', '3月1日', '2026-03-01'),
    ('2025-10-19T10:26:02+08:00', '9月20日', '2025-09-20'),
    ('2026-12-17T10:26:02+08:00', '2024年02月29日', '2024-02-29')])
def test_historical_anchor_and_hong_kong_new_year(read_at, day, expected):
    row, = parse_wechat(table([day], ['*甲', '￥10.00'], ['0:32:12'], read_at=read_at))
    assert row['at'] == expected + 'T00:32:12+08:00' and row['fingerprint']


@pytest.mark.parametrize('day,clock', [
    ('', '12:31:02'), ('12月I日', '12:31:02'), ('12月32日', '12:31:02'), ('12月17日', '20:00:01'),
    ('12月15日', '12:73:00'), ('12月15日', '12:00:60'), ('12月15日', '')])
def test_unreadable_or_future_time_never_booked(day, clock):
    row, = parse_wechat(table([day], ['*乙', '￥12.00'], [clock]))
    assert row['wechat_evidence'] and 'fingerprint' not in row and '时间' in row['reason']


def test_month_not_in_previous_year_exception_is_not_guessed():
    row, = parse_wechat(table(['10月23日'], ['*乙', '￥120.00'], ['18:32:01'],
                               read_at='2026-01-30T15:00:00+08:00'))
    assert row['wechat_evidence'] and 'fingerprint' not in row


def test_star_only_keeps_amount_time_for_manual_review_and_not_avatar():
    row, = parse_wechat(table(['12月15日'], ['头像', '*', '￥120.00'], ['图片', '18:32:01', '']))
    assert row['payer'] == '*' and row['amount'] == '120.00' and row['at'] == '2026-12-15T18:32:01+08:00'
    assert row['wechat_evidence'] and '客户名称' in row['reason'] and 'fingerprint' not in row


def test_missing_name_must_not_use_avatar():
    row, = parse_wechat(table(['12月14日'], ['头像', '', '￥1.00'], ['', '18:32:01', '']))
    assert not row['payer'] and 'fingerprint' not in row


def test_columns_may_be_merged_or_split_by_paddle():
    rows = list(parse_wechat(table(['12月12日'], ['头像 * 甲￥1，234.56'], ['16：06'],
                                   ['模拟乙公司', '￥', '15.00'], ['14:22:31'],
                                   ['*', '丙', '￥92.00'], ['', '10:32:20', ''])))
    assert [(r['payer'], r['amount']) for r in rows if r.get('fingerprint')] == [
        ('*甲', '1234.56'), ('模拟乙公司', '15.00'), ('*丙', '92.00')]


def test_invalid_currency_negative_and_summary_not_booked():
    rows = list(parse_wechat(table(['12月12日'], ['退款￥120.00'], ['汇总￥1,245.00'], ['付款备注：￥120.00'],
                                   ['甲公司', '-￥12.00'], ['11:00:00'], ['乙公司', '$120.00'], ['10:00:00'],
                                   ['丙公司', '￥12.345'], ['09:00:00'])))
    assert len(rows) == 1 and rows[0]['line'] == 9 and rows[0]['wechat_evidence'] and 'fingerprint' not in rows[0]


@pytest.mark.parametrize('parts,expected', [
    (['+￥1,230.0000'], '1230.00'), (['￥+1,230.5000'], '1230.50'), (['＋1，230.000'], '1230.00'),
    (['￥', '+', '1,230.0100'], '1230.01'), (['CNY', '+1,230.5000'], '1230.50')])
def test_money_symbols_and_scale_are_not_part_of_the_name(parts, expected):
    row, = parse_wechat(table(['12月12日'], ['头像', '*甲', *parts], ['', '13:34:57', '']))
    assert row['payer'] == '*甲' and row['amount'] == expected and row['fingerprint']


@pytest.mark.parametrize('parts', [['−', '￥', '1,230.00'], ['￥', '−1,230.50'], ['-￥+1,230.0000']])
def test_split_debit_sign_must_not_be_lost(parts):
    rows = parse_wechat(table(['12月12日'], ['头像', '*甲', *parts], ['', '13:34:57', '']))
    assert not any(row.get('fingerprint') for row in rows)


def test_same_image_reread_keeps_original_reference_year():
    source = table(['11月30日'], ['*甲', '￥1,230.00'], ['13:34:57'], read_at='2025-12-20T09:00:00+08:00')
    first, = parse_wechat(source)
    source.update(wechat_reference_at=source['read_at'], read_at='2026-12-15T09:00:00+08:00')
    second, = parse_wechat(source)
    assert first['at'] == second['at'] == '2025-11-30T13:34:57+08:00'
    assert first['fingerprint'] == second['fingerprint']


@pytest.mark.parametrize('parts,expected', [
    (['甲 * 乙'], '甲*乙'), (['**N'], '**N'), (['甲', '**', '乙'], '甲**乙'),
    (['A', '*', 'B'], 'A*B'), (['*', '*', 'N'], '**N'), (['甲**', '乙'], '甲**乙')])
def test_mask_positions_preserved_without_avatar(parts, expected):
    row, = parse_wechat(table(['12月12日'], ['图', *parts, '￥+1,230.500'], ['图', '13:34:57', '']))
    assert row['payer'] == expected and row['amount'] == '1230.50' and row['fingerprint']


@pytest.mark.parametrize('parts,expected', [
    (['头像', '*'], '*'), (['图', '＊ ＊'], '**'), (['图', '*', '＊', '*'], '***'),
    (['图 *'], '*'), (['任意图标 * ＊'], '**'), (['图', ''], '')])
def test_single_clock_cell_never_uses_avatar_to_complete_mask(parts, expected):
    row, = parse_wechat(table(['12月13日'], [*parts, '￥30.00'], ['11:45:12']))
    assert row['payer'] == expected and row['amount'] == '30.00'
    assert row['at'] == '2026-12-13T11:45:12+08:00'
    assert row['wechat_evidence'] and '客户名称' in row['reason'] and 'fingerprint' not in row


@pytest.mark.parametrize('parts,expected', [
    (['图', '* *', 'N'], '**N'), (['图', '＊', '*', '陆'], '**陆'),
    (['图片', '甲 * 乙'], '甲*乙'), (['甲*'], '甲*')])
def test_single_clock_cell_keeps_real_letters_and_only_mask_cells_to_the_left(parts, expected):
    row, = parse_wechat(table(['12月13日'], [*parts, '￥30.00'], ['11:45:12']))
    assert row['payer'] == expected and row['fingerprint']
