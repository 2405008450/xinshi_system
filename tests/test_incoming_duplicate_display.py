"""历史收支列待核实的流水只补显交易时间和重复提示，不重新入账。"""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import event

import finance_payment_screenshots as api
import incoming_payments as payments
from tests.test_chat_participant_access import environment


PAYER = '模拟付款企业'
STAMP = '2026-12-15 17:21:28'
AT = '2026-12-15T17:21:28+08:00'
PENDING = '请核实收支列及金额'


@pytest.fixture
def ledger(environment, monkeypatch):
    db, (actor, *_) = environment
    assert db.get_bind().dialect.name == 'sqlite'
    monkeypatch.setattr(payments, 'now', lambda: datetime(2026, 12, 18, 10, tzinfo=payments.ZONE))
    return db, actor


def archive(db, actor, account, image, table, entry):
    receipt = api.Receipt(id=uuid4(), account=account, created_by=actor.id, content='模拟存档',
                          results={image: table, payments.KEY: [dict(entry, image=image)]})
    db.add(receipt)
    return receipt


def receipts(db, actor, *, account='gz_gf', booked=True, stamp=STAMP, payer=PAYER,
             amount='+1,230.5000', expense='-', currency='人民币', number='00123'):
    paid_image, old_image = str(uuid4()), str(uuid4())
    root = str(uuid4())
    # 固定旧版指纹。原付款和待核实截图的行号、列数、金额格式及提取日期不同。
    paid = dict(line=2, payer=PAYER, at=AT, amount='1230.50', counterparty='00123',
                fingerprint=sha256(f'{PAYER}|{AT}|1230.50'.encode()).hexdigest())
    if booked:
        paid.update(stage='full', target=dict(key='translation:' + root, roots=[root],
                                             label='模拟订单', period='2026-11'))
    original = archive(db, actor, account, paid_image, {
        'read_at': '2026-12-16T20:01:00+08:00',
        'rows': [[{'text': cell} for cell in values] for values in [
            ['交易时间', '对方户名', '收入'], [STAMP, PAYER, '1230.50'],
        ]],
    }, paid)
    table = dict(layout='bank_columns', uncertain=[3], read_at='2026-12-17T08:25:00+08:00',
                 rows=[[dict(text=cell) for cell in values] for values in [
                     ['交易时间↑', '币种', '收入', '支出', '对方账号', '对方户名'],
                     ['2026-12-15 17:30:00', '人民币', '95.00', '-', '456', '其他客户'],
                     [stamp, currency, amount, expense, number, payer],
                 ]])
    pending = archive(db, actor, 'gz_gf', old_image, table, dict(
        line=3, payer=payer, counterparty=number, reason=PENDING,
        transaction_fields=[], transaction_remark_items=[]))
    db.commit()
    return original, paid_image, pending, root


def test_legacy_uncertain_row_duplicate_is_read_only_and_follows_cancellation(ledger):
    db, actor = ledger
    original, image, pending, root = receipts(db, actor)
    saved = deepcopy((original.results, pending.results))
    cached = deepcopy(payments.records(db))
    writes = []

    def track_writes(conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE', 'REPLACE')):
            writes.append(statement)

    event.listen(db.get_bind(), 'before_cursor_execute', track_writes)
    try:
        rows = {r['receipt']: r for r in api.incoming(db, actor)}
        assert len(rows) == 2
        paid, row = rows[str(original.id)], rows[str(pending.id)]
        assert paid['target']['roots'] == [root] and not paid.get('duplicate_payment')
        assert row['at'] == AT and row['date_only'] is False
        assert row['match_status'] == '重复流水'
        assert row['duplicate_of'] == dict(receipt=str(original.id), image=image, line=2)
        assert row['duplicate_payment'] == dict(label='模拟订单', period='2026-11', stage='full', amount='1230.50')
        assert not row.get('target') and not row.get('fingerprint')
        assert not row.get('amount')
        # 原付款不在当前提取日内，仍可按全历史已入账记录查重。
        filtered, = api.incoming(db, actor, extraction_day='2026-12-17')
        assert filtered['duplicate_payment'] == row['duplicate_payment']
        assert filtered['duplicate_of'] == row['duplicate_of']
        assert payments.records(db) == cached
        assert set(payments.index(db)) == {root}
        assert len(payments.parts(payments.index(db)[root])) == 1
        assert not db.dirty and not db.new and not db.deleted
        db.expire_all()
        assert (original.results, pending.results) == saved
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', track_writes)
    assert not writes

    payments.review(db, actor, original, image, 2, None, '', action='cancel')
    db.commit()
    after = {r['receipt']: r for r in api.incoming(db, actor)}
    unlinked = after[str(pending.id)]
    assert unlinked['at'] == AT and unlinked['reason'] == PENDING
    assert unlinked['match_status'] == '需人工核对' and not unlinked.get('duplicate_payment')
    assert 'duplicate_of' not in unlinked
    assert unlinked['possible_income'] == '1230.50' and not unlinked.get('amount')
    assert not payments.index(db)
    assert pending.results == saved[1]


def test_new_ocr_name_keeps_payment_reference_and_read_only_archived_version(ledger):
    db, actor = ledger
    original, image, pending, root = receipts(db, actor)
    paid, = original.results[payments.KEY]
    # 同图重提后，原行已经移到负行号。查重指向实际登记行，不能指向旧版表格行。
    original.results = {**original.results, payments.KEY: [dict(
        paid, line=-1, source_line=2, source_event=0, extracted_at='2026-12-16T20:01:00+08:00',
        stage='mid', target=dict(paid['target'], mid_no=2), reviewer='模拟核对人',
        history=[dict(resolution='人工核对', stage='mid')])]}
    old, = pending.results[payments.KEY]
    new_stamp = '2026-12-18T09:20:00+08:00'
    old_stamp = pending.results[old['image']]['read_at']
    current = dict(old, line=4, at=AT, payer='广州' + PAYER, amount='1230.50',
                   fingerprint='new-ocr', ocr_fingerprint=paid['fingerprint'], extracted_at=new_stamp)
    pending.results = {**pending.results, payments.KEY: [current], '_events': [
        dict(action='提取', image=old['image'], at=old_stamp, table=pending.results[old['image']]),
        dict(action='重新提取', image=old['image'], at=new_stamp, table=dict(read_at=new_stamp),
             overwrites=[dict(line=4, previous_line=3, previous_image=old['image'],
                              before=dict(old, fingerprint=paid['fingerprint'], extracted_at=old_stamp))]),
    ]}
    db.commit()
    saved = deepcopy((original.results, pending.results))
    rows = api.incoming(db, actor, include_overwritten=True)
    assert len(rows) == 3
    active, = [r for r in rows if r.get('target')]
    archive_row, = [r for r in rows if r.get('archived_override')]
    duplicate, = [r for r in rows if r.get('duplicate_payment')]
    assert active['line'] == -1 and active['history'] == [dict(resolution='人工核对', stage='mid')]
    assert duplicate['duplicate_of'] == dict(receipt=str(original.id), image=image, line=-1)
    assert duplicate['duplicate_payment'] == dict(label='模拟订单', period='2026-11', stage='mid',
                                                   mid_no=2, amount='1230.50')
    assert duplicate['payer'] == '广州' + PAYER and not duplicate.get('target')
    assert archive_row['source_event'] == 0 and archive_row['line'] == 3
    assert not archive_row.get('duplicate_of') and not archive_row.get('duplicate_payment')
    assert len(payments.parts(payments.index(db)[root])) == 1
    assert (original.results, pending.results) == saved


@pytest.mark.parametrize('changes', [
    {'account': 'sh_gf'}, {'booked': False}, {'payer': '另一家付款企业'},
    {'stamp': '2026-12-15 17:21:29'}, {'amount': '1,230.51'}, {'number': '00999'},
    {'currency': '美元'}, {'expense': '35.00'},
], ids=['other-account', 'not-booked', 'other-payer', 'other-time', 'other-amount',
        'other-counterparty', 'foreign-currency', 'ambiguous-expense'])
def test_legacy_uncertain_row_never_uses_partial_evidence_to_claim_duplicate(ledger, changes):
    db, actor = ledger
    _, _, pending, _ = receipts(db, actor, **changes)
    row = next(r for r in api.incoming(db, actor) if r['receipt'] == str(pending.id))
    assert row['at'] == changes.get('stamp', STAMP).replace(' ', 'T') + '+08:00'
    assert row['reason'] == PENDING and not row.get('duplicate_payment')
    assert not row.get('target') and not row.get('fingerprint')
