from copy import deepcopy
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

import customer_statements as statements
import translation_customer_finance as finance
from finance_document_sync import replace_rows
from statement_price_breakdown import present
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, preview, project
from word_count_models import WordCountMetric


def test_saved_pricing_and_export(context):
    http, db, clients, _, actor = context
    assert db.get_bind().dialect.name == 'sqlite'
    root = project(db, clients[0])
    root.customer_charge_items[0].unit_price_incl_tax = Decimal('1768.31')
    db.query(WordCountMetric).filter_by(project_id=root.id).one().count_value = 1000
    db.commit()

    def update(**fields):
        finance.save_table_cell(db, actor, root.id, finance.TablePatch(
            version=finance.read(db, root.id)['version'], order_id=root.id, **fields))
        result = preview(http, root).json()
        assert result['rows'][0]['subtotal'] == '1768.31'
        billable = [r for r in result['rows'] if r.get('counted_in_total', True)]
        assert len(billable) == 1 and result['totals'] == {'CNY':billable[0]['subtotal']}
        return result

    assert len(update(billing_tax_mode='incl_tax')['rows']) == 1
    reduced = update(total_adjustment={'incl_discount':90})
    assert [r.get('price_summary') for r in reduced['rows']] == [None,'original','discount','discounted','final']
    assert reduced['totals']['CNY'] == '1591.48'
    both = update(adjusted_total_incl_tax='1600')
    assert [(r['price_label'], r['subtotal']) for r in both['rows'][1:]] == [
        ('原价合计','1768.31'), ('折扣（9折）','-176.83'), ('折后金额','1591.48'),
        ('金额调整','8.52'), ('本项目合计','1600.00')]
    sheet = load_workbook(BytesIO(statements.excel_bytes(both))).active
    assert sheet['G6'].value == 'CNY 1768.31'
    assert sheet['G10'].value == 'CNY +8.52'
    assert sheet['D11'].value == '合计'
    assert sheet['G11'].value == 'CNY 1600.00' and sheet['G11'].font.bold
    update(total_adjustment={'incl_discount':None})
    manual = update(adjusted_total_incl_tax='1769')
    assert [(r['price_label'],r['subtotal']) for r in manual['rows'][1:]] == [
        ('原价合计','1768.31'), ('金额调整','0.69'), ('本项目合计','1769.00')]
    assert len(update(adjusted_total_incl_tax=None)['rows']) == 1


def test_fixed_discount_and_manual(context):
    http, db, clients, _, actor = context
    root = project(db, clients[0], fixed=True)
    finance.save_table_cell(db, actor, root.id, finance.TablePatch(
        version=finance.read(db, root.id)['version'], order_id=root.id,
        total_adjustment={'excl_discount':95, 'excl_tax':'470.00'}))
    doc = preview(http, root).json()
    assert not statements.statement_has_unit_column(doc['rows'])
    assert doc['rows'][0]['subtotal']=='500.00'
    assert [(r['price_label'],r['subtotal']) for r in doc['rows'][1:]] == [
        ('原价合计','500.00'), ('折扣（9.5折）','-25.00'), ('折后金额','475.00'),
        ('金额调整','-5.00'), ('本项目合计','470.00')]


def line(uid, subtotal, **fields):
    return dict(task_id=uid, root_id='root', order_no='TP-01', line_id=uid, subtotal=subtotal,
                currency='CNY', **fields)


def test_snapshot_legacy_adjustment_and_isolated_units():
    rows = [line('a','100.00'),line('b','-10.00',basis='总价调整（90折）'),
            line('c','-5.00',basis='总价调整'), dict(line('d','49.00',price_original='50.00'),currency='USD'),
            dict(line('e','5.00'),root_id='another'), line('f','6.00',billing_month='2026-10')]
    before=deepcopy(rows)
    shown=present(rows)
    assert rows==before
    assert [r['subtotal'] for r in shown if r.get('counted_in_total',True)]==['85.00','49.00','5.00','6.00']
    assert [r['price_label'] for r in shown if r.get('price_summary')=='discount']==['折扣（9折）']
    assert len({r['line_id'] for r in shown})==len(shown)
    assert present([line('partial',None),*rows[:3]])==[line('partial',None),*rows[:3]]


def test_old_statement_uses_its_own_metric_price_without_inventing_discount():
    old = line('metric', '1769.00', quantity='1000', unit_price='1768.31',
               unit_size='1000', basis='客户统计 · 字数（每1000计价）')
    assert [(row.get('price_summary'), row['subtotal']) for row in present([old])] == [
        (None, '1768.31'), ('original', '1768.31'), ('adjustment', '0.69'), ('final', '1769.00')]
    assert old['subtotal'] == '1769.00' and 'price_original' not in old
    for size in (None, '0', '未知'):
        incomplete = dict(old, unit_size=size)
        assert present([incomplete]) == [incomplete]


@pytest.mark.parametrize('current', [[],[line('same','100.00')]])
def test_finance_sync_drops_stale_price_sources(current):
    previous=[line('same','92.00',price_original='100.00',
                   price_discounts=[dict(rate=90,amount='-10.00',order='TP-01')])]
    new=replace_rows(previous,current)
    assert not any(key.startswith('price_') for key in new[0])
    assert present(new)==new
