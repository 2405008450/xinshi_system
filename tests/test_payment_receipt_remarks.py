"""只用模拟 OCR 单元格测试备注与交易归属。"""
from copy import deepcopy

import pytest

from payment_receipt_remarks import attach_remarks, extract_remarks


def attach(rows, *lines, auto=True, layout=None, account=None):
    table = {'layout': layout, 'rows': [[{'text': text} for text in row] for row in rows]}
    entries = [{'line': line, 'amount': '220.00', 'fingerprint': str(line)} for line in lines]
    original = deepcopy((table, entries))
    attach_remarks(table, entries, auto=auto, account=account)
    for item in entries:
        details = item.pop('transaction_remark_items')
        assert bool(details) == bool(item['transaction_remark'])
        assert all(d['label'] and d['value'] for d in details)
    notes = [item.pop('transaction_remark') for item in entries]
    assert (table, entries) == original
    return notes


@pytest.mark.parametrize('marker', ['付款方备注', '付款备注', '备 注', '收款人备注', '转账附言', '备注内容',
                                    '用途','付款用途','交易附言','交 易 附 言','附言'])
def test_wechat_time_below_payer_and_day_boundaries(marker):
    rows = [['12月17日'], ['共收款3笔，累计￥630.00'],
            ['', '*甲', '￥240.00'], ['', '14:37:31', ''],
            ['头像', '* 乙', '￥140.00'], ['', '13:37:19', ''],
            ['', '*丙', '￥250.00'], ['', '10:26:32', ''],
            [marker+'：项目 A 翻译'], ['12月16日'], ['共收款5笔'],
            ['', '*丁', '￥200.00'], ['', '20:39:12', '']]
    assert attach(rows, 3, 5, 7, 12) == ['', '', '项目 A 翻译', '']


@pytest.mark.parametrize('auto', [True, False])
def test_bank_remark_and_postscript_columns_repeat_without_crossing_transactions(auto):
    rows = [['交易时间', '对方户名', '收入', '付 款 方 备 注 ↑', '附言'],
            ['12-15 10:20', '甲', '22', '项目一', '附言：第二行'],
            ['12-15 10:21', '乙', '', '支出行', ''],
            ['12-16 11:20', '丙', '11', '—', ''],
            ['交易时间', '收入', '备注', '对方户名'],
            ['12-17 11:20', '11', '翻译\n排版', '丁']]
    if auto:
        assert attach(rows, 2, 4, 6) == ['项目一\n第二行', '', '翻译\n排版']
    else:
        assert attach(rows, 1, 2, 3, 4, 5, 6, auto=False) == ['', '项目一\n第二行','支出行','','','翻译\n排版']


def test_mobile_details_collect_multiple_marks_from_either_side_of_amount_without_footer():
    rows = [['收支详情'], ['+220.00'], ['付款方备注', '订单 TP-1'], ['交易金额', '+220.00'],
            ['对方名称', '示例客户'], ['附言：'], ['材料费'], ['交易时间', '2026-12-15 12:35:00'],
            ['摘要', '手机银行转入'], ['备注', ''], ['温馨提示：注意核实'], ['添加备注']]
    assert attach(rows, 4) == ['订单 TP-1\n材料费']


def test_cmb_alipay_multiline_and_records_omitted_by_parser():
    rows = [['收钱码收款 来自 甲', '+220.00'], ['12-16 14:10:12'], ['付款备注：甲单'],
            ['其他人', '-140.00'], ['备注：支出'], ['¥乙', '+220.00'], ['10:10:10', '备注：乙单'],
            ['12月14日'], ['备注：不能挂给乙'], ['¥丙', '+220.00'], ['10:10:12\n付款方备注：丙单\n附言：丙补充']]
    assert attach(rows, 1, 6, 10) == ['甲单','乙单','丙单\n丙补充']


def test_pingan_only_reads_raw_ocr_from_the_same_transaction():
    table = dict(layout='pingan_mobile', rows=[
        [dict(text=s) for s in ('对方户名','对方账号','交易时间','收入金额')],
        [dict(text='甲', ocr_lines=[['甲', '+22.00'], ['尾号 0001'], ['12-15 14:20'], ['转账备注', '甲单']])],
        [dict(text='乙', ocr_lines=[['乙', '+33.00'], ['尾号 0002'], ['12-15 14:15']])]])
    entries = [dict(line=2),dict(line=3)]
    attach_remarks(table,entries)
    assert [r['transaction_remark'] for r in entries] == ['甲单','']


@pytest.mark.parametrize('layout,account', [('pingan_web',None), ('grid','sz_pa_web'), ('aligned','sz_pa_web')])
def test_pingan_web_purpose_and_memo_in_column_order(layout,account):
    rows = [['交易日期','收入金额','对方户名','用 途 ↑','摘要','操作'],
            ['12-15','150','甲','第 3 批  A\n材料翻译','跨行转账','详情'],
            ['12-15','200','乙','—','备注：仅摘要','回单'],
            ['交易日期','对方户名','用途','摘要','备注'],
            ['12-16','丙','用途：项目 A','摘要文案','付款备注：另付资料费'],
            ['12-17','丁','项目   B','转入','备注：项目 B'],
            ['交易日期','备注','用途','摘要'],
            ['12-18','多缴款','材料费','只在摘要中']]
    assert attach(rows,2,3,5,6,8,layout=layout,account=account) == [
        '第 3 批  A\n材料翻译','','项目 A\n另付资料费','项目   B','多缴款\n材料费']


def test_pingan_web_merged_columns_never_disclose_summary_or_action():
    rows = [['交易时间','对方户名','用途\n摘要 操作'], ['10:00','甲','备注：转账 查看回单'],
            ['交易时间','对方户名','用途摘要操作','备注'], ['11:00','乙','转账 查看回单','保留独立备注'],
            ['交易时间','对方户名','用途','摘要','操作'], ['12:00','丙','转账 查看回单']]
    assert attach(rows,2,4,6,account='sz_pa_web',auto=False)==['','保留独立备注','']
    assert attach([['用途摘要操作'],['备注：转账 查看回单']],2,account='sz_pa_web') == ['']


@pytest.mark.parametrize('account', [None,'gz_gf','sh_gf','sz_pa_mobile','sz_pa_web','zzf_boc','ljq_boc',
                                     'zzf_icbc','zzf_cmb','ljq_cmb','zzf_abc','alipay','lulu','shop'])
def test_all_accounts_collect_purpose_postscript_and_remarks_without_summary(account):
    rows = [['交易时间','用途','交易摘要','备注','交易附言','附言'],
            ['10:00','材料费','网银转账','原备注','附言：丙单','丙单'],
            ['交易时间','付款用途','摘要'], ['11:00','项目尾款','转账'],
            ['交易时间','附言/备注','交易摘要'], ['12:00','项目定金','交易用途：仅摘要']]
    assert attach(rows,2,4,6,account=account)==['材料费\n原备注\n丙单','项目尾款','项目定金']


def test_split_detail_labels_and_empty_prompts():
    rows = [['交易详情'], ['交易金额','230.00'], ['交易摘要','转账','交 易 附 言','项目 A'],
            ['用途：材料费；付款方备注：甲'], ['附言','材料费'],
            ['交易附言：'],['交易摘要：不应带入'],['用途','请选择'],['备注（选填）'],
            ['暂无交易附言'],['请填写用途'],['备注仅自己可见'],['附言','点击查看详情']]
    assert attach(rows,2)==['项目 A\n材料费\n甲']


@pytest.mark.parametrize('header', ['用途摘要操作','交易附言/摘要','备注 操作','摘要\n附言'])
def test_combined_header_is_not_a_safe_source_of_notes(header):
    assert attach([['交易时间',header],['12:00','附言：不可识别 详情']],2,account='gz_gf')==['']


def test_manual_rows_keep_remarks_without_inventing_transactions():
    rows = [['明细'], ['甲', '+123.00'], ['12-16 14:10:12'], ['备注: 项目 A'],
            ['乙', '+98.00'], ['12-16 10:35:12'], ['附言', '项目 B']]
    assert attach(rows, *range(1,8), auto=False) == ['', '项目 A','','','项目 B','','']
    assert attach([['交易时间','页脚'], ['备注：'], ['未检测户名']],1,2,3,auto=False) == ['', '未检测户名','']
    assert attach([['备注：甲'], ['附言：乙']],1,2,auto=False) == ['甲','乙']
    assert attach([['丙', '+22.00'], ['付款方备注：'], ['TP-261215-001']],1,2,3,auto=False) == ['TP-261215-001','','']


def test_only_explicit_remarks_and_no_duplication():
    assert extract_remarks([['备注', '翻译费', '交易时间', '12-15 10:00'], ['备注: 翻译费'],
                            ['附言:确认 收款账户：测试'], ['转账备注：', '—']]) == '翻译费\n确认'
    assert extract_remarks([['备注：'],['对方户名','模拟客户'],['修改备注'], ['添加备注'],['备注名：模拟客户'],
                            ['摘要：非备注'], ['用途','暂无'],['备注：暂无'],['备注'],['查看详情']]) == ''


def test_invalid_lines_and_reread_clear_old_notes():
    entries = [dict(line=n,transaction_remark='旧内容') for n in (0,-1,1,2)]
    attach_remarks({'rows':[[dict(text='甲 ￥120.00')]]},entries)
    assert [e['transaction_remark'] for e in entries] == ['','','','']


def test_a_new_table_page_without_a_remark_column_never_uses_previous_columns():
    rows = [['对方户名','交易时间','备注'], ['甲','01:02','翻译'],
            ['对方户名','交易时间','对方账号'], ['乙','02:03','00001234']]
    assert attach(rows, 2, 4) == ['翻译','']


def test_wrapped_cell_and_labels_interleaved_with_other_values():
    rows = [['交易详情'], ['交易金额','220.00'],
            ['交易时间','12:34:56','付款方备注','项目翻译\n第二页\n摘要：转账'],
            ['12:35:25附言：项目排版'], ['对方账号','12345']]
    assert attach(rows, 2) == ['项目翻译\n第二页\n项目排版']


@pytest.mark.parametrize('account_label',['银行账户','对方账号','本方银行账户','收款人户名','卡号','收款账户名称'])
def test_abc_wrapped_postscript_preserves_raw_label_and_stops_at_account(account_label):
    rows=[['明细查询'], ['交易金额','+123.00'], ['对方户名','模拟客户'],
          ['交易附言','模拟明细'],['','01234567客户ID：00000000'],['','-[测试]'],
          ['',account_label+'：测试账户'],['','银行下一行不属于附言'],['用 途','—']]
    table={'rows':[[dict(text=t) for t in row] for row in rows]}
    entry={'line':2}
    attach_remarks(table,[entry],account='zzf_abc')
    note='模拟明细\n01234567客户ID：00000000\n-[测试]'
    assert entry['transaction_remark_items']==[dict(label='交易附言',value=note)]
    assert entry['transaction_remark']==note


def test_table_preserves_only_nonempty_labels_and_deduplicates_plain_text():
    rows=[['交易时间','用 途 ↑','转账附言','付款备注','备注','交易摘要'],
          ['12:05','项目尾款','项目尾款','付款备注：补充说明','—','普通转账']]
    table={'rows':[[dict(text=t) for t in row] for row in rows]}
    entry={'line':2}
    attach_remarks(table,[entry])
    assert entry['transaction_remark_items']==[
        dict(label='用途',value='项目尾款'),dict(label='转账附言',value='项目尾款'),
        dict(label='付款备注',value='补充说明')]
    assert entry['transaction_remark']=='项目尾款\n补充说明'


def test_only_real_mobile_labels_are_shown_after_reread():
    rows=[['*乙','￥20.00'],['12:35:01'],['付款方备注：登记；附言：收据'],['用途','暂无']]
    table={'rows':[[dict(text=t) for t in row] for row in rows]}
    entry={'line':1}
    attach_remarks(table,[entry],account='lulu')
    assert entry['transaction_remark_items']==[
        dict(label='付款方备注',value='登记'),dict(label='附言',value='收据')]
    attach_remarks({'rows':table['rows'][:2]},[entry],account='lulu')
    assert not entry['transaction_remark'] and entry['transaction_remark_items']==[]
