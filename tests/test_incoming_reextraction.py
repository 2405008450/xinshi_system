"""六笔进账的上传、再次提取和仅匹配回归。凭证保存在内存 SQLite。"""
from datetime import datetime
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image

import finance_payment_screenshots as receipts
import incoming_payments as payments
from tests.test_chat_participant_access import environment


def test_transaction_numbers_ignore_alipay_heading_and_balance():
    from alipay_receipt import parse_alipay
    lines=['余额变动明细','全部 支出 收入','12月']
    for i,amount in enumerate([230,240,300,12]):
        lines.extend([f'收钱码收款-来自**春 +{amount}.00',f'2025-12-09 12:04:4{i} 余额 400.00元'])
    parsed=list(parse_alipay({'rows':[[{'text':line}] for line in lines]}))
    numbered=payments.numbered_entries(parsed)
    assert [(r['line'],r['transaction_no']) for r in numbered]==[(4,1),(6,2),(8,3),(10,4)]
    assert numbered[2]['amount']=='300.00'


def test_old_transaction_numbers_before_filters_and_replacements():
    entries=[dict(image='a',line=8),dict(image='a',line=6,excluded=True),
             dict(image='b',line=8),dict(image='a',line=-1),dict(image='a',line=0)]
    entries.append(dict(image='a',line=2,recognition_issue='缺少交易时间',payer='合计'))
    rows=payments.numbered_entries(entries,{'a':{'4':{}}})
    assert [r.get('transaction_no') for r in rows]==[3,2,1,None,None,None]
    assert 'transaction_no' not in entries[0]


def bank_table():
    rows = [['交易时间', '币种', '收入', '支出', '对方账号', '对方户名']]
    for i in range(1, 7):
        rows.append([f'2026-12-15 10:00:0{i}', '人民币', f'1,00{i}.00', '', f'000{i}', f'模拟客户{i}'])
    return {'rows': [[{'text': value} for value in row] for row in rows]}


@pytest.mark.parametrize('operation', ['upload', 'reextract', 'reextract_all', 'match_only'])
def test_six_incomes_after_manual_exclusions(environment, monkeypatch, operation):
    db, (actor, *_) = environment
    db.autoflush = False
    checked = []

    def resolve(db, user, item, previous, cache):
        checked.append(item['payer'])
        return {'reason': payments.NO_AMOUNT_MATCH, 'options': []}

    monkeypatch.setattr(payments, 'now', lambda: datetime(2026, 12, 17, 19, tzinfo=payments.ZONE))
    monkeypatch.setattr(payments, 'resolve', resolve)
    monkeypatch.setattr(receipts, 'get_user_permission_codes', lambda *_: ['finance:write'])
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(receipts, 'recognize', lambda *_: bank_table())
    buffer = BytesIO()
    Image.new('RGB', (40, 20), 'white').save(buffer, 'PNG')
    db.add(receipts.Blob(sha256='a' * 64, content=buffer.getvalue(),
                         byte_size=buffer.tell(), content_type='image/png'))

    def upload():
        image = uuid4()
        db.add(receipts.Image(id=image, blob_sha256='a' * 64, uploaded_by=actor.id, retention_kind='business'))
        db.commit()
        edit = receipts.Edit(content=f'![截图]({receipts.screenshots.signed_reference(image)})')
        uid = UUID(receipts.save('gz_gf', edit, db, actor)['id'])
        return uid, image, receipts.ocr('gz_gf', uid, image, 1, db, actor)

    original, image, result = upload()
    names = [f'模拟客户{i}' for i in range(1, 7)]
    assert checked == names and result['_events'][-1]['counts']['checked'] == 6
    lines = range(2, 8) if operation == 'reextract_all' else (2, 6)
    for line in lines:
        receipts.review_payment(original, image, line, receipts.Review(action='exclude'), db, actor)
    excluded = {names[line-2] for line in lines}
    assert {r['payer'] for r in payments.records(db) if payments.manual_exclusion(r)} == excluded

    checked.clear()
    uid = original
    if operation == 'upload':
        uid, image, result = upload()
        assert uid != original
    elif operation in ('reextract', 'reextract_all'):
        result = receipts.ocr('gz_gf', uid, image, 1, db, actor, force=True)
    else:
        result = receipts.match_image('gz_gf', uid, image, 1, db, actor)

    event = result['_events'][-1]
    rows = receipts.incoming(db, actor)
    assert len(rows) == 6 and {r['receipt'] for r in rows} == {str(uid)}
    assert {r['image'] for r in rows} == {str(image)}
    assert sorted((r['line'],r['transaction_no']) for r in rows)==[(i+1,i) for i in range(1,7)]
    if operation == 'match_only':
        assert checked == [name for name in names if name not in excluded]
        assert {r['payer'] for r in rows if payments.manual_exclusion(r)} == excluded
        assert event['matching']['manual_excluded'] == 2
        return

    assert checked == names and event['counts']['checked'] == 6
    assert event['counts']['retained'] == 0 and event['matching']['overwritten'] == 6
    assert event['matching']['manual_excluded'] == 0
    assert not any(r.get('excluded') for r in rows)
    history = [e['before'] for e in event['overwrites'] if e['previous_receipt'] == str(original)]
    history.extend(entry for r in rows for entry in r.get('history', []))
    assert {r['payer'] for r in history if payments.manual_exclusion(r) and r.get('reviewer_id') == str(actor.id)
            and r.get('reviewed_at', '').endswith('+08:00')} == excluded
