"""进账批次与核对权限测试，使用隔离的内存 SQLite。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as receipts
import incoming_payments as payments
from tests.test_chat_participant_access import environment


STAMP = '2026-12-18T00:00:00.123456+08:00'
OLDER = '2026-12-17T23:59:59+08:00'


def batch_data(rows):
    return receipts.BatchExclude(extracted_at=STAMP, lines=[
        dict(line=r['line'], version=r.get('reviewed_at') or r.get('processed_at') or '',
             fingerprint=r.get('fingerprint') or '') for r in rows])


def test_batch_is_atomic_across_pages_and_leaves_other_batches_intact(environment, monkeypatch):
    db, (admin, other, _) = environment
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda _, user: user.id == admin.id)
    image, second = uuid4(), uuid4()
    entry = dict(image=str(image), at='2026-12-15T10:00:00+08:00', payer='模拟客户',
                 amount='90', processed_at=STAMP)
    rows = [dict(entry, line=i, fingerprint=str(i)) for i in range(1, 26)]
    rows[0].update(target={'roots':['a']}, reviewed_at=STAMP, reviewer='核对员', history=[{'reason':'待核对'}])
    rows[1].update(target={'roots':['b']}, stage='deposit')
    rows[2].update(manual_input=True)
    rows[-1].update(excluded=True, reason='人工剔除', reviewer='原操作员')
    rows.extend([dict(entry, line=-1, manual_input=True),
                 dict(entry, line=-2, source_line=2, source_event=0),
                 dict(entry, line=1, image=str(second), extracted_at=STAMP)])
    receipt = receipts.Receipt(account='gz_gf', created_by=admin.id, content='', results={
        payments.KEY:rows, str(image):{'read_at':'2026-12-17T16:00:00.123456Z'},
        '_events':[dict(image=str(image), action='提取', at=OLDER, table={'read_at':OLDER})]})
    db.add(receipt)
    db.commit()
    entries = receipts.incoming(db, admin)
    assert len(entries) == 28
    assert {r['line']:r['extracted_at'] for r in entries if r['line']<0} == {-1:None, -2:OLDER}
    batch = [r for r in entries if r['extracted_at']==STAMP and r['image']==str(image) and not r.get('excluded')]
    assert len(batch) == 24 and set(payments.index(db)) == {'a','b'}
    data = batch_data(batch)
    with pytest.raises(HTTPException) as exc:
        receipts.exclude_batch('gz_gf', receipt.id, image, data, db, other)
    assert exc.value.status_code == 403
    for stale in (batch_data(batch[:20]), batch_data([*batch,batch[0]]),
                  batch_data([*batch[:-1],dict(batch[-1],reviewed_at=OLDER)]),
                  batch_data([*batch[:-1],dict(batch[-1],fingerprint='stale')]),
                  data.model_copy(update={'extracted_at':OLDER})):
        with pytest.raises(HTTPException) as exc:
            receipts.exclude_batch('gz_gf', receipt.id, image, stale, db, admin)
        assert exc.value.status_code == 409
        assert receipt.results[payments.KEY] == rows and set(payments.index(db)) == {'a','b'}
    assert receipts.exclude_batch('gz_gf', receipt.id, image, data, db, admin) == dict(
        removed=24,unmatched=2,revision=2)
    assert not payments.index(db)
    result = receipt.results[payments.KEY]
    assert result[24:] == rows[24:]
    assert all(r['batch_removed'] and payments.manual_exclusion(r) and not r['target'] for r in result[:24])
    assert result[1]['removed_target'] == rows[1]['target'] and result[1]['stage'] == 'deposit'
    assert result[0]['history'] == [{'reason':'待核对'}, {k:v for k,v in rows[0].items() if k!='history'}]
    assert result[0]['reviewer_id'] == str(admin.id) and result[0]['reviewed_at'].endswith('+08:00')
    event = receipt.results['_events'][-1]
    assert event['action'] == '整批删除' and event['actor_id'] == str(admin.id)
    assert event['extracted_at'] == STAMP and event['lines'] == list(range(1,25))
    with pytest.raises(HTTPException) as exc:
        receipts.exclude_batch('gz_gf', receipt.id, image, data, db, admin)
    assert exc.value.status_code == 409
    restored = receipts.review_payment(receipt.id,image,1,receipts.Review(
        action='restore',version=result[0]['reviewed_at']),db,admin)
    assert not restored['excluded'] and not restored.get('batch_removed') and restored['history'][-1]['batch_removed']


def test_deleted_batch_reextracts_as_new_income_once(environment, monkeypatch):
    db, (admin,*_) = environment
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(payments, 'resolve', lambda *_: {'target':{'roots':['a']},'reason':''})
    image = uuid4()
    table = {'rows':[[dict(text=v) for v in row] for row in
                      [['交易时间','收入','对方户名'], ['2026-12-15 10:00:00','90.00','模拟客户']]]}
    receipt = receipts.Receipt(account='gz_gf', created_by=admin.id, content='', results={str(image):table})
    db.add(receipt)
    db.commit()
    payments.process(db,admin,receipt,image,table)
    db.commit()
    assert len(payments.parts(payments.index(db)['a'])) == 1
    rows = receipts.incoming(db,admin)
    data = batch_data(rows)
    data.extracted_at = rows[0]['extracted_at']
    receipts.exclude_batch('gz_gf',receipt.id,image,data,db,admin)
    assert not payments.index(db)
    counts = payments.process(db,admin,receipt,image,table,reextract=True)
    db.commit()
    assert counts['checked'] == counts['booked'] == 1
    current, = payments.parts(payments.index(db)['a'])
    assert not current.get('excluded') and not current.get('batch_removed')
    assert any(r.get('batch_removed') for r in current['history'])


def test_options_do_not_lock_or_commit(environment, monkeypatch):
    db, (admin,*_) = environment
    image = uuid4()
    row = dict(image=str(image), line=1, payer='模拟客户', fingerprint='fp')
    receipt = receipts.Receipt(account='gz_gf', created_by=admin.id, content='',results={payments.KEY:[row]})
    db.add(receipt)
    db.commit()
    monkeypatch.setattr(receipts, 'can_manage_hr', lambda *_: True)
    monkeypatch.setattr(payments, 'lock', lambda *_: pytest.fail('只读查询不加写锁'))
    monkeypatch.setattr(db, 'commit', lambda: pytest.fail('只读查询不提交'))
    monkeypatch.setattr(payments, 'options_for', lambda *_,**kw: dict(options=[],paid=[]))
    assert receipts.review_payment(receipt.id,image,1,receipts.Review(
        action='options',include_paid=True),db,admin) == dict(options=[],paid=[])
    assert receipt.results[payments.KEY] == [row]
