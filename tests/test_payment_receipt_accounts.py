"""模拟账户字段，确保原交易标识和已识别的付款人不变。"""
from copy import deepcopy

import pytest

from payment_receipt_accounts import attach_accounts


def extract(rows, *lines, layout='aligned', account=None, auto=True):
    table = dict(layout=layout, rows=[[dict(text=v) for v in row] for row in rows])
    entries = [dict(line=n, counterparty='已有账号', payer='原付款人', fingerprint='流水标识') for n in lines]
    original = deepcopy((table, entries))
    attach_accounts(table, entries, account=account, auto=auto)
    result = [r.pop('transaction_accounts') for r in entries]
    for r in entries:
        assert all(field['label'] and field['value'] for field in r.pop('transaction_fields'))
    assert (table, entries) == original
    return result


def test_single_detail_collects_both_sides_of_amount_and_deduplicates():
    rows = [['收支详情'], ['本人账户：尾号1234'], ['+123.00'], ['交易户名', '收款方甲'],
            ['交易账户', '6210****0011'], ['交易时间', '2026-12-17 13:42:01'],
            ['交易金额', '123.00'], ['对方账户：00000123'], ['对方账户', '00000123', '复制'],
            ['对方账户名：模拟乙'], ['查看账号'], ['账户余额', '998.00']]
    assert extract(rows, 7) == ['本人账户：尾号1234\n交易户名：收款方甲\n交易账户：6210****0011\n'
                                '对方账户：00000123\n对方账户名：模拟乙']


def test_multiple_labels_and_next_line_values():
    rows = [['收入详情'], ['收入金额（人民币）'], ['100.00'], ['账户名：'], ['模拟甲'],
            ['付款人账号', '00001111', '收款人账户', '00002222'],
            ['收款人户名：收款公司 付款方账户：**0033'], ['账号：00004444 交易时间：12:30:00'],
            ['对方账号\n对方户名', '00005555\n模拟乙']]
    assert extract(rows, 3) == ['账户名：模拟甲\n付款人账号：00001111\n收款人账户：00002222\n收款人户名：收款公司\n'
                                '付款方账户：**0033\n账号：00004444\n对方账号：00005555\n对方户名：模拟乙']


def test_bank_columns_only_for_the_same_row_and_reset_at_new_page():
    rows = [['交易时间', '对 方 账 号 ↑', '对方户名', '收入', '账户余额', '备注'],
            ['11:01', '0001', '模拟甲', '80', '2000', '账户：不取'],
            ['11:20', '0002', '支出行', '', '1800', ''],
            ['12:01', '0003', '模拟丙', '10', '1810', ''],
            ['交易时间', '收入', '操作'], ['13:00', '500.00', '查看账号'],
            ['收入', '账户名', '交易时间'], ['100.00', '模拟丁', '13:20']]
    assert extract(rows, 2, 4, 6, 8, layout='bank_columns') == [
        '对方账号：0001\n对方户名：模拟甲', '对方账号：0003\n对方户名：模拟丙', '', '账户名：模拟丁']


def test_pingan_web_combined_column_excluded():
    rows = [['交易时间', '收入', '对方账号/户名', '收款账户', '用途', '操作'],
            ['11:30', '35', '0011\n模拟甲', '尾号0001', '账号：无关', '明细 更多']]
    assert extract(rows, 2, layout='pingan_web') == ['收款账户：尾号0001']


def test_mobile_header_and_ocr_lines():
    table = dict(layout='pingan_mobile', rows=[
        [dict(text=s) for s in ['对方户名', '对方账号', '交易时间', '收入金额']],
        [dict(text='模拟甲', ocr_lines=[['模拟甲', '+50'], ['对方账号', '尾号0001'], ['收款账户', '0041']]),
         dict(text='尾号0001'), dict(text='13:41'), dict(text='50')],
        [dict(text='模拟乙', ocr_lines=[['模拟乙', '+12'], ['对方账号：尾号0002']])]])
    entries = [dict(line=2), dict(line=3)]
    attach_accounts(table, entries)
    assert [r['transaction_accounts'] for r in entries] == [
        '对方户名：模拟甲\n对方账号：尾号0001\n收款账户：0041', '对方账号：尾号0002']


@pytest.mark.parametrize('account', ['alipay', 'lulu', 'zzf_cmb'])
def test_multiple_rows_do_not_cross_spending_or_day_boundaries(account):
    rows = [['12月15日'], ['*甲', '￥50.00'], ['14:30'], ['付款账户：1234'], ['付款备注：账户：不取'],
            ['其他人', '-20.00'], ['账户名', '不取'], ['*乙', '￥60.00'], ['14:20', '账号：4321'],
            ['12月14日'], ['账户名：其他日期']]
    assert extract(rows, 2, 8, account=account) == ['付款账户：1234', '账号：4321']


def test_do_not_parse_controls_or_remarks_as_account_values():
    rows = [['收款详情'], ['+50.00'], ['账号余额', '888.00'], ['交易账户余额', '999.00'],
            ['对方账号', '查看账号'], ['付款账户：点击查看'], ['账户', '复制'],
            ['账户名称：'], ['操作'], ['查看账号'], ['备注：对方账户：模拟甲'],
            ['交易备注', '账号：不要取'], ['账户类型：一般户'], ['对方账号：'], ['交易时间', '13:20']]
    assert extract(rows, 2) == ['']


def test_clear_stale_fields_and_manual_rows():
    rows = [['账户：模拟'], ['对方账号：'], ['0088'], ['付款账户', '尾号0001']]
    assert extract(rows, 1, 2, 3, 4, auto=False) == ['账户：模拟', '对方账号：0088', '', '付款账户：尾号0001']
    entries = [dict(line=n, transaction_accounts='旧信息') for n in [-1, 0, 1, 2]]
    attach_accounts(dict(rows=[[{'text': '内容'}]]), entries)
    assert [r['transaction_accounts'] for r in entries] == [''] * 4


def test_single_agricultural_bank_detail_skips_only_existing_counterparty_number():
    rows = [['本人账户', '6220 0001'], ['对 方 账 户：6220 0001'], ['对方卡号', '62200002'],
            ['对方户名', '模拟甲'], ['交易时间', '2026-12-17 13:50:11'], ['交易金额', '125']]
    table = dict(rows=[[dict(text=s) for s in row] for row in rows])
    entry = dict(line=6, counterparty='62200001', payer='原客户')
    attach_accounts(table, [entry], account='zzf_abc')
    assert entry['transaction_accounts'] == '本人账户：6220 0001\n对方卡号：62200002\n对方户名：模拟甲'
    assert entry['counterparty'] == '62200001' and entry['payer'] == '原客户'


def test_account_words_in_note_or_controls_are_not_a_transaction_party():
    rows = [['收款详情'], ['+10.00'], ['凭证备注：', '账户：不取'], ['备注：说明\n账户名：不取'],
            ['凭证备注：'], ['账户名称：备注里的内容'], ['付款人附言：'], ['付款账号：备注里的内容'],
            ['交易备注', '项目 A\n付款账号：不取'], ['请查看 账号：不要取'], ['账 户 余额', '888.00'],
            ['收 款 账 户', '尾号 0001'], ['收款账户：尾号0001']]
    assert extract(rows, 2) == ['收款账户：尾号 0001']


def test_only_exact_counterparty_and_payer_duplicates_hidden():
    rows = [['交易时间', '对方账号', '对方户名', '本人户名', '账户类型', '账户余额'],
            ['13:42', '0001', '模拟甲', '模拟甲', '活期', '100'],
            ['14:32', '0002', '模拟甲公司', '模拟乙', '活期', '200']]
    table = dict(rows=[[dict(text=s) for s in row] for row in rows])
    entries = [dict(line=n, payer='模拟甲', counterparty='0001') for n in (2, 3)]
    attach_accounts(table, entries)
    assert [r['transaction_accounts'] for r in entries] == [
        '本人户名：模拟甲', '对方账号：0002\n对方户名：模拟甲公司\n本人户名：模拟乙']
    assert entries[0]['transaction_fields'] == [
        dict(label='对方账号', value='0001'), dict(label='本人户名', value='模拟甲')]


def test_abc_and_boc_transaction_labels_in_detail():
    rows = [['明细查询'], ['交易金额', '￥100'], ['交易时间', '2026-12-17 11:12:13'],
            ['交易摘要', '代付'], ['交易类型', '转账'], ['交易渠道/场所', '电子商务'],
            ['摘要：本次 账户：用于模拟'], ['类型', '对公转账'], ['渠 道：'], ['手机银行'],
            ['业务摘要', '他行汇入'], ['付款人账户', '00001']]
    assert extract(rows, 2, account='zzf_abc') == [
        '交易摘要：代付\n交易类型：转账\n交易渠道/场所：电子商务\n摘要：本次 账户：用于模拟\n'
        '类型：对公转账\n渠道：手机银行\n业务摘要：他行汇入\n付款人账户：00001']
    assert extract([['收入详情'], ['￥100'], ['交易渠道 ／ 场所', '电子商务']], 2, account='zzf_boc') == [
        '交易渠道/场所：电子商务']


def test_pingan_web_summary_and_columns_without_placeholders():
    rows = [['交易时间', '收入', '对方账号/户名', '摘要', '交易渠道', '类型', '用途', '操作'],
            ['11:00', '200', '0001\n甲', '跨行转账', '电子商务', '代付', '其他', '明细'],
            ['12:00', '500', '0002\n乙', '登录 账户：模拟', '无', '暂无', '用途', '查看'],
            ['13:00', '350', '0003\n丙', '--', '未识别', '请选择', '用途', '查看']]
    assert extract(rows, 2, 3, 4, layout='pingan_web') == [
        '摘要：跨行转账\n交易渠道：电子商务\n类型：代付', '摘要：登录 账户：模拟', '']


def test_summary_keeps_account_words_and_does_not_swallow_next_fields():
    rows = [['+60.00'], ['摘要', '账户管理费'], ['交易类型', '收入'],
            ['摘要', '转账', '备注', '账户：备注中的词'],
            ['交易摘要', '对方账户 转入', '渠道', '手机银行'],
            ['交易摘要', '代付', '交易类型', '转账']]
    assert extract(rows, 1) == ['摘要：账户管理费\n交易类型：收入\n摘要：转账\n'
                               '交易摘要：对方账户 转入\n渠道：手机银行\n交易摘要：代付\n交易类型：转账']
