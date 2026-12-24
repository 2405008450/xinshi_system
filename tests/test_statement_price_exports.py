"""已生成对账单的金额明细在 Excel 与 PDF 中一致，不依赖业务数据库。"""
from copy import deepcopy
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from customer_statements import excel_bytes
from statement_columns import COLUMNS
from statement_pdf import pdf_bytes


SUMMARY = [
    ('original', '原价合计', '1768.31'),
    ('discount', '折扣（9折）', '-176.83'),
    ('discounted', '折后金额', '1591.48'),
    ('adjustment', '金额调整', '8.52'),
    ('final', '本项目合计', '1600.00'),
]


def detail(**fields):
    return dict({
        'order_no': 'TP-001', 'project_name': '项目甲.docx', 'received_date': '2026-12-18',
        'language_pair': '中文→英文', 'quantity': '1000', 'basis': '客户统计 · 字数',
        'unit_price': '1768.31', 'currency': 'CNY', 'subtotal': '1768.31', 'remarks': '',
        'price_detail': True, 'counted_in_total': False,
    }, **fields)


def paper(*rows, **fields):
    summary = [dict(price_summary=kind, price_label=label, currency='CNY', subtotal=value,
                    pricing_mode='summary', counted_in_total=kind=='final')
               for kind,label,value in SUMMARY]
    return dict({
        'company': '测试公司', 'client_name': '测试客户', 'title': '对账单', 'month': '2026-12',
        'rows': [*rows, *summary], 'totals': {'CNY': '1600.00'}, 'pending': [],
        'settings': {}, 'private_settings_available': False,
    }, **fields)


def export(data):
    source = deepcopy(data)
    sheet = load_workbook(BytesIO(excel_bytes(data))).active
    pages = [page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages]
    assert data==source
    for output in (str(list(sheet.values)), ''.join(pages)):
        assert all(label not in output for label in ('本项目合计', '原价合计', '金额调整'))
    return sheet,pages


def test_amount_breakdown_and_row_numbers():
    data = paper(detail())
    data['rows'].append(detail(order_no='TP-002', project_name='项目乙', price_detail=False,
                               counted_in_total=True, subtotal='100.00', unit_price='100.00'))
    data['totals']['CNY']='1700.00'
    sheet,pages = export(data)
    assert sheet['A6'].value=='1' and sheet['A9'].value=='2'
    assert sheet['G6'].value=='CNY 1768.31' and sheet['G10'].value=='CNY 1700.00'
    assert sheet['D10'].value=='合计' and sheet['G10'].font.bold
    assert '汇总参考' not in str(list(sheet.values))
    text = ''.join(pages)
    assert '汇总参考' not in text
    assert text.count('CNY 1700.00')==1
    for i,(kind,label,value) in enumerate(SUMMARY[1:3],7):
        amount = 'CNY '+format(Decimal(value),',.2f')
        assert sheet.cell(i,1).value==label and sheet.cell(i,7).value==amount
        assert f'A{i}:F{i}' in sheet.merged_cells
        assert sheet.cell(i,1).alignment.horizontal=='right'
        assert not sheet.cell(i,7).font.bold
        assert text.count(label)==1 and amount in text


@pytest.mark.parametrize('hidden', [[], ['unit_price','workload'], [k for k in COLUMNS if k!='subtotal']])
def test_hidden_columns_keep_labels_by_amount(hidden):
    sheet,pages = export(paper(detail(),hidden_columns=hidden))
    column = [cell.value for cell in sheet[5]].index('小计')+1
    assert '折后金额' in sheet['A8'].value and 'CNY 1,591.48' in sheet.cell(8,column).value
    assert '折后金额' in pages[0] and 'CNY 1,591.48' in pages[0]


def test_hiding_subtotals_hides_breakdown_but_keeps_total():
    sheet,pages = export(paper(detail(), hidden_columns=['subtotal']))
    for text in (str(list(sheet.values)), ''.join(pages)):
        assert all(label not in text for _,label,_ in SUMMARY)
        assert 'CNY 1600.00' in text and '8.52' not in text


def test_adjustment_without_discount_leads_directly_to_statement_total():
    data = paper(detail(), subtotal_decimals=0, total_decimals=0, totals={'CNY':'1769.00'})
    del data['rows'][2:4]
    data['rows'][-2]['subtotal'] = '0.69'
    data['rows'][-1]['subtotal'] = '1769.00'
    sheet, pages = export(data)
    assert (sheet['D7'].value, sheet['G7'].value) == ('合计', 'CNY 1769')
    assert pages[0].count('CNY 1769') == 1 and 'CNY 1,769' not in pages[0]


def test_fixed_price_student_order_keeps_signed_deltas_without_unit_column():
    fixed = detail(pricing_mode='fixed', basis='固定收费', quantity=None, unit_price=None,
                   student_name='学生甲', file_type_secondary='证件')
    sheet,pages = export(paper(fixed,student_statement=True))
    assert '单价' not in [cell.value for cell in sheet[5]]
    assert sheet['H7'].value=='-176.83' and sheet['H8'].value=='1,591.48'
    assert sheet['H9'].value=='CNY 1600.00' and sheet['H9'].font.bold
    assert '单价' not in pages[0] and '-176.83' in pages[0] and 'CNY -176.83' not in pages[0]


def test_direction_group_and_breakdown_are_not_double_counted_or_split():
    rows = [detail(root_id='one',direction_parent_summary=True,unit_price=None,
                   subtotal=None,language_pair='')]
    rows.append(detail(root_id='one',direction_parent_no='TP-001',direction_detail=True,
                       direction_count=2,language_pair='中文→英文；中文→法文',project_name='',
                       quantity=None,basis='',unit_price='884.155'))
    data = paper(*rows)
    sheet,pages = export(data)
    assert 'C6:C7' in sheet.merged_cells and 'E6:E7' in sheet.merged_cells
    assert not sheet['G6'].value and '2 个方向合计' in sheet['G7'].value
    assert sheet['A8'].value=='折扣（9折）'
    assert not any(word in ''.join(pages) for word in ('待补','不计入合计','汇总参考'))
    data['rows'][:0] = [detail(project_name='前置项目', counted_in_total=True, price_detail=False,
                               unit_price='0',subtotal='0') for _ in range(10)]
    _,pages = export(data)
    assert len(pages)>1
    assert all(label in pages[-1] for _,label,_ in SUMMARY[1:3])
    assert '中文→法文' in pages[-1] and '项目甲.docx' in pages[-1]


def test_many_individual_discounts_can_continue_without_splitting_the_discounted_total():
    data = paper(detail())
    discount=data['rows'][2]
    data['rows'][2:3]=[dict(discount,price_label=f'TP-001.{i:03} · 折扣（9折）',
                            subtotal='-8.84' if i<20 else '-8.87') for i in range(1,21)]
    _,pages=export(data)
    assert 2<=len(pages)<=3
    assert '项目甲.docx' in pages[0]
    assert ''.join(pages).count('折扣（9折）')==20
    assert all(label in pages[-1] for label in ('折后金额','CNY 1600.00'))


def test_parent_direction_prices_and_hidden_option():
    from customer_statements import statement_display_rows
    node = dict(children=[{}, {}], order_no='TP-001', project_name='项目甲', language_pair='英→法')
    rows = [detail(task_id=str(i), order_no=f'TP-001.{i:03}', language_pair=direction,
                   unit_price=price, unit_size='1', subtotal='10.00', counted_in_total=True)
            for i, (direction, price) in enumerate([('英→法','0.59'), ('英→法','0.5900'), ('英→德','0.72')],1)]
    parent, = statement_display_rows(node, rows, 'parents')
    assert parent['language_pair'] == '1. 英→法\n2. 英→德'
    assert parent['subtotal'] == '30.00'
    assert statement_display_rows(node, rows, 'children') == rows
    single = detail(unit_price='0.28',subtotal='20.00',counted_in_total=True)
    assert statement_display_rows(dict(node,children=[]),[single],'parents') == [single]
    for hidden in ([], ['parent_unit_price']):
        data = paper(rows=[parent,single],hidden_columns=hidden,totals={'CNY':'50.00'})
        sheet, pages = export(data)
        assert sheet['D6'].value == parent['language_pair']
        for text in (str(list(sheet.values)), ''.join(pages)):
            assert ('CNY 0.59' in text) == (not hidden)
            assert ('CNY 0.72' in text) == (not hidden)
            assert 'CNY 0.28' in text and 'CNY 30.00' in text and 'CNY 50.00' in text
