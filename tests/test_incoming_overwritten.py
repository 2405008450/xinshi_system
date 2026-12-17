"""按原提取日期查询被覆盖流水。原表与覆盖记录由真实 OCR 路由写入内存 SQLite。"""
from copy import deepcopy
from datetime import date, datetime
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image

import finance_payment_screenshots as receipts
import incoming_payments as payments
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent


@pytest.fixture
def extract(environment, monkeypatch):
    db, (actor, *_) = environment
    monkeypatch.setattr(receipts, 'get_user_permission_codes', lambda *_: ['finance:write'])
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)

    def run(stamp, lines, previous=None):
        when = datetime.fromisoformat(stamp)
        monkeypatch.setattr(payments, 'now', lambda: when)
        monkeypatch.setattr(receipts, 'now', lambda: when)
        cells = [['交易时间', '收入', '对方户名'], *[['2026-12-15 10:20:30', amount, name] for name, amount in lines]]
        table = {'rows': [[{'text': value} for value in row] for row in cells]}
        monkeypatch.setattr(receipts, 'recognize', lambda *_: table)
        if previous is None:
            image = uuid4()
            digest = image.hex * 2
            buffer = BytesIO()
            Image.new('RGB', (40, 20), 'white').save(buffer, 'PNG')
            db.add(receipts.Blob(sha256=digest, content=buffer.getvalue(),
                                 byte_size=buffer.tell(), content_type='image/png'))
            db.add(receipts.Image(id=image, blob_sha256=digest, uploaded_by=actor.id, retention_kind='business'))
            db.commit()
            content = f'![截图]({receipts.screenshots.signed_reference(image)})'
            uid = UUID(receipts.save('gz_gf', receipts.Edit(content=content), db, actor)['id'])
        else:
            uid, image = previous
        revision = db.get(receipts.Receipt, uid).revision
        result = receipts.ocr('gz_gf', uid, image, revision, db, actor, force=previous is not None)
        assert result['_events'][-1]['action'] == ('重新提取' if previous else '提取')
        return uid, image

    return run


def test_same_image_three_extractions_keep_each_batch_but_only_one_payment(context, extract, monkeypatch):
    _, db, clients, _, actor = context
    order = project(db, clients[0], fixed=True)
    independent(db, actor, order)
    unit, = payments.candidates(db, actor, clients[0].id)
    lines = [(clients[0].client_name, unit['amount'])]
    first = '2026-12-17T00:00:00.123456+08:00'
    second = '2026-12-17T14:00:00+08:00'
    latest = '2026-12-17T23:59:59.987654+08:00'
    uid, image = extract(first, lines)
    for stamp in (second, latest):
        extract(stamp, lines, (uid, image))

    # 单独匹配既不创建新提取批次，也不应改变旧批次被覆盖的时间。
    next_day = datetime(2026, 12, 18, 1, tzinfo=payments.ZONE)
    monkeypatch.setattr(payments, 'now', lambda: next_day)
    monkeypatch.setattr(receipts, 'now', lambda: next_day)
    receipts.match_image('gz_gf', uid, image, db.get(receipts.Receipt, uid).revision, db, actor)
    current, = receipts.incoming(db, actor)
    assert current['extracted_at'] == latest and not current.get('archived_override')
    assert current['target']['key'] == unit['key']
    history = receipts.incoming(db, actor, extraction_day=date(2026, 12, 17))
    assert len(history) == 3
    assert [r for r in history if not r.get('archived_override')] == [current]
    replaced = [r for r in history if r.get('archived_override')]
    assert sorted((r['extracted_at'], r['overwritten_at']) for r in replaced) == [(first, second), (second, latest)]
    for row in replaced:
        assert (row['receipt'], row['image'], row['line']) == (str(uid), str(image), 2)
        assert (row['replacement_receipt'], row['replacement_image'], row['replacement_line']) == (str(uid), str(image), 2)
    assert not receipts.incoming(db, actor, extraction_day='2026-12-18')
    assert receipts.incoming(db, actor) == [current]
    assert len(payments.records(db)) == len(payments.parts(payments.index(db)[str(order.id)])) == 1
    assert not db.dirty


def test_partial_overlap_across_images_uses_old_time_and_relocated_line(environment, extract):
    db, (actor, *_) = environment
    original = '2026-12-17T23:59:59.987654+08:00'
    later = '2026-12-18T00:00:00.123456+08:00'
    common = ('重复流水', '23.00')
    first, source = extract(original, [common, ('只在旧图', '24.00')])
    second, replacement = extract(later, [('只在新图', '25.00'), common])
    default = receipts.incoming(db, actor)
    assert len(default) == 3 and not any(r.get('archived_override') for r in default)
    old_day = receipts.incoming(db, actor, extraction_day='2026-12-17')
    assert len(old_day) == 2
    old, = [r for r in old_day if r.get('archived_override')]
    live, = [r for r in old_day if not r.get('archived_override')]
    assert live['payer'] == '只在旧图' and live['line'] == 3
    assert (old['payer'], old['amount'], old['account']) == (*common, 'gz_gf')
    assert (old['receipt'], old['image'], old['line']) == (str(first), str(source), 2)
    assert (old['replacement_receipt'], old['replacement_image'], old['replacement_line']) == (
        str(second), str(replacement), 3)
    assert (old['extracted_at'], old['overwritten_at']) == (original, later)
    new_day = receipts.incoming(db, actor, extraction_day=date(2026, 12, 18))
    assert len(new_day) == 2 and all(r['receipt'] == str(second) and r['extracted_at'] == later for r in new_day)
    assert not receipts.incoming(db, actor, extraction_day='2026-12-15')
    assert receipts.incoming(db, actor) == default


def test_utc_events_keep_both_identical_lines_without_duplicate_history(environment, extract):
    db, (actor, *_) = environment
    lines = [('相同户名', '12.00')] * 2
    old = extract('2026-12-16T16:01:23+00:00', lines)
    extract('2026-12-16T16:08:01+00:00', lines, old)
    assert not receipts.incoming(db, actor, extraction_day='2026-12-16')
    rows = receipts.incoming(db, actor, extraction_day='2026-12-17')
    assert len(rows) == 4
    assert sorted((r['line'], r['replacement_line']) for r in rows if r.get('archived_override')) == [(2, 2), (3, 3)]
    assert all(r['extracted_at'] == '2026-12-17T00:01:23+08:00'
               and r['overwritten_at'] == '2026-12-17T00:08:01+08:00'
               for r in rows if r.get('archived_override'))
    assert len(receipts.incoming(db, actor)) == 2


def test_missing_unreviewed_line_keeps_original_batch_without_replacement_line(environment, extract):
    db, (actor, *_) = environment
    original = '2026-12-16T18:09:01+08:00'
    latest = '2026-12-17T10:01:38+08:00'
    retained = ('重提仍在', '12.00')
    uid, image = extract(original, [retained, ('重提遗漏', '48.00')])
    extract(latest, [retained], (uid, image))
    rows = receipts.incoming(db, actor, extraction_day='2026-12-16')
    assert len(rows) == 2 and all(r['archived_override'] for r in rows)
    assert {r['line']: r['replacement_line'] for r in rows} == {2: 2, 3: None}
    missing, = [r for r in rows if r['line'] == 3]
    assert (missing['payer'], missing['amount']) == ('重提遗漏', '48.00')
    assert (missing['extracted_at'], missing['overwritten_at']) == (original, latest)
    assert (missing['replacement_receipt'], missing['replacement_image']) == (str(uid), str(image))
    current, = receipts.incoming(db, actor)
    assert current['payer'] == retained[0] and current['extracted_at'] == latest


def test_legacy_overwrite_resolves_original_event_and_source_table(environment, extract):
    db, (actor, *_) = environment
    original = '2026-12-16T23:55:03+08:00'
    latest = '2026-12-17T00:03:17+08:00'
    uid, image = extract(original, [('旧提取结果', '24.00')])
    extract(latest, [('新提取结果', '124.00')], (uid, image))
    receipt = db.get(receipts.Receipt, uid)
    data = deepcopy(receipt.results)
    # 早期覆盖快照没有 extracted_at，后续匹配时间不能取代原图提取时间。
    snapshot, = data['_events'][-1]['overwrites']
    snapshot['before'].pop('extracted_at', None)
    snapshot['before']['processed_at'] = '2026-12-17T00:01:00+08:00'
    receipt.results = data
    db.commit()
    row, = receipts.incoming(db, actor, extraction_day='2026-12-16')
    assert row['archived_override'] and row['extracted_at'] == original and row['overwritten_at'] == latest
    assert row['source_event'] == 0
    source = receipts.source_table(uid, image, db, actor, 'gz_gf', line=row['line'], event_index=row['source_event'])
    assert source['read_at'] == original
    assert [cell['text'] for cell in source['rows'][row['line'] - 1]] == ['2026-12-15 10:20:30', '24.00', '旧提取结果']
    current, = receipts.incoming(db, actor, extraction_day='2026-12-17')
    assert current['payer'] == '新提取结果' and not current.get('archived_override')
