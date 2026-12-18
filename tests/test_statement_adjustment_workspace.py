"""笔译母单的客户版金额说明与可编辑底稿，使用隔离的内存 SQLite。"""
from copy import deepcopy
from uuid import uuid4

import pytest

import customer_statement_workspace as workspace
import customer_statements as statements
import translation_customer_finance as finance
from models import TranslationSubOrder, TranslationSubOrderChargeItem
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import change, imported, setup
from tests.test_customer_statements import context
from tests.test_statement_special_documents import generate
from word_count_models import WordCountMetric


MONTH = '2026-10'
DIRECTIONS = ('英语→简中', '日语→简中')
SUMMARY = [
    ('original', '原价合计', '1768.31'),
    ('discount', '折扣（9折）', '-176.83'),
    ('discounted', '折后金额', '1591.48'),
    ('adjustment', '金额调整', '8.52'),
    ('final', '本项目合计', '1600.00'),
]


def priced_directions(setup, same_price):
    _, db, _, _, actor, root, _ = setup
    root.language_pair = '；'.join(DIRECTIONS)
    first = (10, 80000) if same_price else (20, 40000)
    for index, (pair, (price, words)) in enumerate(zip(DIRECTIONS, (first, (10, 96831))), 1):
        child = TranslationSubOrder(
            id=uuid4(), parent_project_id=root.id, sub_order_no=f'{root.order_no}.{index:03}',
            sub_project_name=root.source_file_name, language_pair=pair, network_file_path='同上一级订单',
        )
        child.customer_charge_items = [TranslationSubOrderChargeItem(
            id=uuid4(), sequence_no=1, item_name='翻译费', pricing_mode='metric', currency='CNY',
            metric_type='words', unit_size=1000, unit_price_excl_tax=price, billing_month=MONTH,
        )]
        db.add(child)
        db.add(WordCountMetric(id=uuid4(), sub_order_id=child.id, dimension='customer',
                               metric_type='words', count_value=words))
    db.commit()
    current = finance.read(db, root.id)
    assert current['item']['totals_excl_tax'] == {'CNY': '1768.31'}
    finance.save_table_cell(db, actor, root.id, finance.TablePatch(
        version=current['version'], order_id=root.id, total_adjustment={'excl_discount': 90, 'excl_tax': 1600},
    ))


def assert_paper(statement, same_price):
    rows = statement['rows']
    assert [(row['price_summary'], row['price_label'], row['subtotal'])
            for row in rows if row.get('price_summary')] == SUMMARY
    assert [row for row in rows if row.get('counted_in_total', True)] == [rows[-1]]
    assert rows[-1]['price_summary'] == 'final'
    assert statement['totals'] == {'CNY': '1600.00'} and not statement['pending']
    assert rows[0]['direction_parent_summary'] and rows[0]['project_name'] == '测试项目.docx'
    details = [row for row in rows if row.get('direction_detail') and not row.get('direction_parent_summary')]
    assert all(row['price_detail'] and not row['counted_in_total'] for row in details)
    assert [(row['language_pair'], row['subtotal']) for row in details] == (
        [('；'.join(DIRECTIONS), '1768.31')] if same_price else list(zip(DIRECTIONS, ('800.00', '968.31')))
    )


def assert_ledger(rows):
    assert all(not row.get('price_summary') and not row.get('price_detail') for row in rows)
    assert sorted(row['subtotal'] for row in rows) == ['-168.31', '800.00', '968.31']
    assert len({row['task_id'] for row in rows}) == 3
    assert all(row.get('counted_in_total', True) for row in rows)


def edit_lines(statement):
    # 编辑器会展开同价方向，母单工作量行只作参考。
    rows = [line for row in statement['edit_rows'] if not row.get('direction_parent_summary')
            for line in row.get('direction_members') or [row]]
    assert_ledger(rows)
    return rows


@pytest.mark.parametrize('same_price', [True, False])
def test_adjusted_directions_preview_generation_and_edit(setup, same_price):
    http, db, clients, _, _, root, _ = setup
    priced_directions(setup, same_price)
    http.app.include_router(finance.router)
    preview = http.post('/translation-customer-finance/statement-preview', json={
        'client_id': str(clients[0].id), 'month': MONTH, 'order_ids': [str(root.id)],
    })
    assert preview.status_code == 200, preview.text
    assert_paper(preview.json(), same_price)
    base = statements.build_statement(db, root.id, None, MONTH, 'project', group_directions=False)
    assert_ledger(base['rows'])
    state = imported(setup, [MONTH])
    board = state['documents'][0]
    paper = board['statement']
    assert_paper(paper, same_price)
    lines = edit_lines(paper)

    payload = state['payload']
    saved = deepcopy(payload)
    assert_paper(workspace.display_data(payload, board), same_price)
    ledger = workspace.display_data(payload, board, group_directions=False)
    assert ledger['totals'] == paper['totals']
    assert_ledger(ledger['rows'])
    assert payload == saved
    assert {row['_row_id'] for row in lines} == {row['line_id'] for row in base['rows']}

    first_id = next(row['_row_id'] for row in lines if row['subtotal'] == '800.00')
    updated = change(setup, state, 'edit_document', {
        'board_id': board['id'], 'rows': [{'row_id': first_id, 'fields': {'remarks': '仅此方向备注'}}],
    })
    edited = updated['documents'][0]['statement']
    assert_paper(edited, same_price)
    assert [row['_row_id'] for row in edit_lines(edited) if row['remarks'] == '仅此方向备注'] == [first_id]
    assert_ledger([line for task in updated['payload']['tasks'].values() for line in task['rows']])


def test_special_statement_uses_ledger_and_keeps_price_snapshot(setup):
    _, db, _, _, _, root, _ = setup
    priced_directions(setup, True)
    state = generate(setup)
    board = state['documents'][0]
    assert_paper(board['statement'], True)
    lines = edit_lines(board['statement'])
    assert board['fee_summary']['original'] == board['fee_summary']['actual'] == {'CNY': '1600.00'}
    delta_id = next(row['_row_id'] for row in lines if row['subtotal'] == '-168.31')
    updated = change(setup, state, 'edit_document', {
        'board_id': board['id'], 'rows': [{'row_id': delta_id, 'fields': {'subtotal': '-158.31'}}],
    }, reason='本单补收十元')
    special = updated['documents'][0]
    assert special['fee_summary'] == dict(original={'CNY': '1600.00'}, actual={'CNY': '1610.00'},
                                          difference={'CNY': '10.00'}, pending=False, reason='本单补收十元')
    assert special['statement']['totals'] == {'CNY': '1610.00'}
    assert [(row['price_summary'], row['subtotal']) for row in special['statement']['rows'][-2:]] == [
        ('adjustment', '18.52'), ('final', '1610.00'),
    ]
    assert finance.read(db, root.id)['item']['totals_excl_tax'] == {'CNY': '1600.00'}
