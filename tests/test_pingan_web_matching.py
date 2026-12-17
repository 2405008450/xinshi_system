"""平安电脑网页版。模拟原图文字框，仅替换 OCR 引擎，核对及收款读写使用内存 SQLite。"""
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from PIL import Image

import finance_payment_screenshots as receipts
import incoming_payments as incoming
import translation_payment_confirmation as confirmation
from payment_screenshot_table import bank_transaction_columns
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent


KEY = 'sz_pa_web'
ACCOUNT = '000000000000000001'
PAYER = '模拟平安付款客户有限公司'
HEADERS = [
    (38, 131, '交易时间'), (339, 394, '收入'), (550, 600, '支出'), (635, 729, '冲正标志'),
    (873, 964, '账户余额'), (998, 1138, '对方账号/户名'), (1299, 1392, '摘要'),
    (1422, 1512, '用途'), (1554, 1594, '操作'),
]


def web_table(purpose='项目尾款', amount='2,400.00', *, expense='-', reversal='-', balance='83,852.11'):
    # 日期和账号位于第一行，时间和户名位于第二行，中间高度的金额及用途属于同一笔。
    words = [(x, 30, right, 63, label) for x, right, label in HEADERS]
    words.extend([
        (38, 77, 164, 110, '2026-12-17'), (40, 117, 130, 144, '12:30:03'),
        (300, 97, 392, 128, amount), (535, 98, 599, 128, expense), (635, 98, 650, 128, reversal),
        (848, 99, 964, 128, balance),
        (998, 77, 1266, 110, ACCOUNT), (998, 117, 1251, 144, PAYER),
        (1299, 98, 1392, 128, '跨行转账'), (1422, 97, 1512, 128, purpose),
        (1554, 98, 1594, 127, '明细'), (1622, 98, 1670, 127, '更多'),
    ])
    return bank_transaction_columns(words)


@pytest.fixture
def web(context, monkeypatch):
    _, db, clients, _, actor = context
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 15, tzinfo=incoming.ZONE))
    monkeypatch.setattr(receipts, 'get_user_permission_codes', lambda *_: ['finance:write'])
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)
    clients[0].client_name = PAYER
    order = project(db, clients[0], fixed=True)
    charge = order.customer_charge_items[0]
    charge.total_incl_tax = charge.total_excl_tax = Decimal('2400.00')
    independent(db, actor, order)
    output = BytesIO()
    Image.new('RGB', (1746, 155), 'white').save(output, 'PNG')
    image = uuid4()
    db.add(receipts.Blob(sha256='b' * 64, content=output.getvalue(), byte_size=output.tell(), content_type='image/png'))
    db.add(receipts.Image(id=image, blob_sha256='b' * 64, uploaded_by=actor.id, retention_kind='business'))
    db.commit()
    data = receipts.Edit(content=f'![截图]({receipts.screenshots.signed_reference(image)})')
    uid = UUID(receipts.save(KEY, data, db, actor)['id'])
    return db, actor, order, uid, image


def assert_single_payment(db, order, purpose):
    row, = incoming.records(db)
    assert row['account'] == KEY and row['target']['roots'] == [str(order.id)]
    assert row['payer'] == PAYER and row['counterparty'] == ACCOUNT
    assert row['at'] == '2026-12-17T12:30:03+08:00' and row['amount'] == '2400.00'
    assert row['transaction_remark'] == purpose
    payment = confirmation.read(db, order.id)
    assert payment['is_paid'] and payment['full_payment_amount'] == '2400.00'
    assert payment['payment_account'] == receipts.ACCOUNTS['公司账户'][KEY]
    assert payment['receipt_proofs'].count('系统自动核对') == 1
    return row['fingerprint']


def test_web_ocr_and_reextract_keep_payment_once(web, monkeypatch):
    db, actor, order, uid, image = web
    original = web_table()
    assert original['layout'] == 'pingan_web'
    assert '用途' in [cell['text'] for cell in original['rows'][0]]
    monkeypatch.setattr(receipts, 'recognize', Mock(side_effect=[
        original, web_table('项目尾款补充', '￥＋２，４００．００００')]))
    first = receipts.ocr(KEY, uid, image, 1, db, actor)
    event = first['_events'][-1]
    assert event['matching']['automatic'] and event['counts']['booked'] == 1
    fingerprint = assert_single_payment(db, order, '项目尾款')

    second = receipts.ocr(KEY, uid, image, 1, db, actor, force=True)
    event = second['_events'][-1]
    assert event['counts']['retained'] == 1 and event['counts']['booked'] == 0
    assert event['overwrites'][0]['before']['transaction_remark'] == '项目尾款'
    assert assert_single_payment(db, order, '项目尾款补充') == fingerprint


def test_web_legacy_table_forces_one_new_ocr_before_matching(web, monkeypatch):
    db, actor, order, uid, image = web
    # 旧表按文字中心归为三行，只有重新识别截图才能可靠地还原账号、户名与交易时间。
    values = [[h[2] for h in HEADERS],
              ['2026-12-17', '', '', '', '', ACCOUNT, '', '', ''],
              ['', '2,400.00', '-', '-', '83,852.11', '', '跨行转账', '项目尾款', '明细 更多'],
              ['12:30:03', '', '', '', '', PAYER, '', '', '']]
    old = dict(layout='bank_columns', columns=9, rows=[[dict(text=t) for t in line] for line in values])
    receipt = db.get(receipts.Receipt, uid)
    receipt.results = {str(image): old}
    incoming.process(db, actor, receipt, image, old, auto=False)
    receipts.archive_ready(receipt)
    db.commit()
    assert not confirmation.read(db, order.id)['is_paid']

    ocr = Mock(wraps=receipts.ocr)
    monkeypatch.setattr(receipts, 'ocr', ocr)
    monkeypatch.setattr(receipts, 'recognize', lambda *_: web_table())
    result = receipts.match_image(KEY, uid, image, 1, db, actor)
    ocr.assert_called_once_with(KEY, uid, image, 1, db, actor, force=True)
    assert result[str(image)]['layout'] == 'pingan_web'
    assert result['_events'][-1]['counts']['booked'] == 1
    fingerprint = assert_single_payment(db, order, '项目尾款')

    # 可用的新表仅重跑匹配，不再启动 OCR，也不重复登记。
    receipts.match_image(KEY, uid, image, 2, db, actor)
    assert ocr.call_count == 1
    assert assert_single_payment(db, order, '项目尾款') == fingerprint


@pytest.mark.parametrize('amount,expense,reversal', [
    ('2,400.00', '-', '是'),
    ('-', '2,400.00', '-'),
    ('￥－２，４００．００', '-', '-'),
    ('2,400.00', '65.00', '-'),
    ('65.00', '-', '-'),
], ids=['reversed', 'outgoing', 'negative', 'both-columns', 'balance-only'])
def test_web_reversal_expense_and_balance_never_book_an_order(web, amount, expense, reversal):
    db, actor, order, uid, image = web
    # 余额恰好等于应收，仍然只能核对收入列。冲正保留人工核实入口，但不生成交易指纹。
    table = web_table(amount=amount, expense=expense, reversal=reversal, balance='2,400.00')
    receipt = db.get(receipts.Receipt, uid)
    receipt.results = {str(image): table}
    result = incoming.process(db, actor, receipt, image, table)
    db.commit()
    assert result['booked'] == 0
    assert not confirmation.read(db, order.id)['is_paid']
    rows = incoming.records(db)
    assert not any(row.get('target') for row in rows)
    if reversal == '是':
        row, = rows
        assert '冲正' in row['reason'] and 'fingerprint' not in row
        assert row['amount'] == '2400.00' and row['transaction_remark'] == '项目尾款'
    elif amount == '65.00':
        row, = rows
        assert row['amount'] == '65.00'
    else:
        assert not any(row.get('fingerprint') for row in rows)
