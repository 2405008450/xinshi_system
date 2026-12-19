"""进账订正。仅使用隔离 SQLite 内存库。"""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi import HTTPException

from boc_receipt import boc_fingerprint
import finance_payment_screenshots as api
from incoming_edit import edit_entry, restore_edits
import incoming_payments as incoming
from tests.test_chat_participant_access import environment


STAMP = '2025-01-02T09:01:00+08:00'


def pair(label, value):
    return dict(label=label, value=value)


def save(environment, account='gz_gf', **extra):
    db, (actor, *_) = environment
    image = str(uuid4())
    table = dict(rows=[[dict(text=text) for text in row] for row in [
        ['交易时间', '收入', '对方户名', '对方账号', '用途'],
        ['2025-01-02 09:00:00', '100.00', '模拟付款人', '1234', '原用途']]])
    row = dict(next(incoming.parse(table)), image=image, processed_at=STAMP, reason='未匹配')
    row.update(extra)
    receipt = api.Receipt(account=account, content='模拟凭证', created_by=actor.id,
                          results={image:table, incoming.KEY:[row]})
    db.add(receipt)
    db.commit()
    return db, actor, receipt, row


def edit(db, actor, receipt, row, **values):
    stamp = max(row.get('edited_at', ''), row.get('reviewed_at', '')) or row.get('processed_at', '')
    return edit_entry(db, actor, receipt, row['image'], row['line'], version=stamp,
                      fingerprint=row.get('fingerprint', ''), values=values)


def test_legacy_details_and_audit_keep_original_table(environment, monkeypatch):
    db, actor, receipt, old = save(environment, match_name='旧名', options=[dict(key='旧候选')])
    table = deepcopy(receipt.results[old['image']])
    first = edit(db, actor, receipt, old, payer='订正户名', amount='1,200.000', counterparty='5678',
                 transaction_remark_items=[pair('用途', '订正用途')])
    assert first['transaction_fields'] == [pair('对方账号', '5678')]
    assert first['transaction_accounts'] == ''
    assert first['amount'] == '1200.00' and first['transaction_remark'] == '订正用途'
    assert first['fingerprint'] != old['fingerprint'] and first['ocr_fingerprint'] == old['fingerprint']
    assert first['ocr_counterparty'] == '1234' and 'match_name' not in first and not first['options']
    assert first['edited_at'].endswith('+08:00') and first['editor_id'] == str(actor.id)
    assert first['manual_input'] and first['manual_edit'] and 'reviewer' not in first
    assert receipt.revision == 2
    second = edit(db, actor, receipt, first, transaction_remark_items=[pair('用途', '')])
    assert second['transaction_remark'] == '' and second['transaction_remark_items'] == [pair('用途', '')]
    assert second['ocr_fingerprint'] == old['fingerprint'] and len(second['edit_history']) == 2
    assert second['edit_history'][0]['before']['transaction_remark_items'] == [pair('用途', '原用途')]
    db.commit()
    db.expire(receipt)
    assert receipt.results[old['image']] == table
    assert receipt.results[incoming.KEY] == [second]
    assert receipt.results['_events'][0]['actor'] == actor.full_name
    # 重新提取同一原图，不能按旧金额自动登记。
    monkeypatch.setattr(incoming, 'resolve', lambda *a: pytest.fail('再次提取不应自动匹配订正行'))
    counts = incoming.process(db, actor, receipt, old['image'], table, reextract=True)
    current, = receipt.results[incoming.KEY]
    assert counts['retained'] == 1 and current['payer'] == '订正户名'
    assert current['amount'] == '1200.00' and current['transaction_remark'] == ''
    assert current['edit_history'] == second['edit_history']
    monkeypatch.setattr(incoming, 'options_for', lambda db, user, row, *a, **kw: row['amount'])
    assert incoming.review(db, actor, receipt, old['image'], 2, None, current['edited_at'],
                           action='options') == '1200.00'


def test_matched_notes_do_not_cancel_and_core_requires_explicit_cancel(environment):
    target = dict(key='mock', roots=['mock'], period='模拟账期')
    db, actor, receipt, old = save(
        environment, target=target, registered_link=dict(payment_id='模拟登记'), resolution='系统自动核对',
        match_details=['客户名：已匹配', '已关联原付款'],
        transaction_fields=[pair('交易渠道', '旧渠道'), pair('对方账户', '1234')],
        transaction_remark_items=[pair('交易附言', '旧附言')], counterparty='', proof='原凭证')
    changed = edit(db, actor, receipt, old, transaction_fields=[pair('交易渠道', '新渠道')],
                   transaction_remark_items=[pair('交易附言', '新附言')], cancel_match=True)
    assert changed['transaction_remark'] == '新附言' and '新渠道' in changed['transaction_accounts']
    assert changed['target'] == target and changed['registered_link'] == old['registered_link']
    assert changed['match_details'] == old['match_details']
    assert changed['resolution'] == '系统自动核对' and not changed.get('reviewer')
    assert changed['proof'] == old['proof'] and not changed['edit_history'][0]['cancelled']
    original = deepcopy(receipt.results)
    for payload in (dict(amount='1'), dict(payer='订正名称'), dict(counterparty='9876'),
                    dict(transaction_fields=[pair('对方账户', '9876')])):
        with pytest.raises(HTTPException) as error:
            edit(db, actor, receipt, changed, **payload)
        assert error.value.status_code == 409 and receipt.results == original
    cancelled = edit(db, actor, receipt, changed, transaction_fields=[pair('对方账户', '9876')],
                     cancel_match=True)
    assert cancelled['counterparty'] == '9876' and not cancelled.get('target')
    assert not cancelled.get('registered_link') and cancelled['removed_target'] == target
    assert cancelled['history'][-1]['registered_link'] == old['registered_link']
    assert cancelled['history'][-1]['match_details'] == old['match_details'] and not cancelled.get('match_details')
    assert cancelled['edit_history'][-1]['cancelled'] and cancelled['proof'] == '原凭证'
    assert not incoming.records(db)[0].get('target')


def test_matching_rollback_and_optimistic_checks(environment):
    db, actor, receipt, old = save(environment, target=dict(key='mock', roots=['mock']))
    first = edit(db, actor, receipt, old, amount='2.50', cancel_match=True)
    assert first['history'][0]['target'] == old['target'] and first['amount'] == '2.50'
    assert not first['target'] and first['manual_input']
    for stale in (old, dict(first, fingerprint='错指纹'), dict(first, edited_at='')):
        with pytest.raises(HTTPException) as error:
            edit(db, actor, receipt, stale, amount='3')
        assert error.value.status_code == 409
    db.rollback()
    assert receipt.results[incoming.KEY] == [old] and receipt.revision == 1


def test_validate_before_cancel(environment):
    db, actor, receipt, row = save(environment, target=dict(key='mock', roots=['mock']))
    original = deepcopy(receipt.results)
    invalid = [dict(amount=v) for v in ['-1', '0', '0.001', '1,2', 'NaN', 'USD 1']]
    invalid += [dict(transaction_fields=[pair('伪造字段', '测试')]),
                dict(transaction_remark_items=[pair('伪造字段', '测试')]), dict(target='伪造'),
                dict(payer='  '), dict(amount='100.000')]
    for values in invalid:
        with pytest.raises(HTTPException) as error:
            edit(db, actor, receipt, row, cancel_match=True, **values)
        assert error.value.status_code == 422 and receipt.results == original
    for marker in (dict(excluded=True), dict(archived_override=True), dict(source_line=4)):
        receipt.results = {**original, incoming.KEY:[dict(row, **marker)]}
        with pytest.raises(HTTPException) as error:
            edit(db, actor, receipt, row, amount='2', cancel_match=True)
        assert error.value.status_code == 409
    receipt.results = {**original, '_replaced':{row['image']:{'2':True}}}
    with pytest.raises(HTTPException) as error:
        edit(db, actor, receipt, row, amount='2', cancel_match=True)
    assert error.value.status_code == 409


def test_currency_and_duplicate_identity(environment):
    db, actor, receipt, row = save(environment, account='zzf_boc', currency='EUR')
    with pytest.raises(HTTPException):
        edit(db, actor, receipt, row, amount='$11')
    changed = edit(db, actor, receipt, row, amount='€11')
    assert changed['fingerprint'] == boc_fingerprint(changed['payer'], row['at'], '11.00', 'EUR')
    assert incoming.already_booked(dict(row, account=receipt.account),
                                   [dict(changed, account=receipt.account, target={'key':'已登记'})])


def test_old_account_alias_sync_and_cross_file_reextract(environment, monkeypatch):
    db, actor, receipt, old = save(environment, counterparty='',
                                   transaction_fields=[pair('对方账户', '1234')])
    changed = edit(db, actor, receipt, old, counterparty='0001')
    assert changed['transaction_fields'] == [pair('对方账户', '0001')]
    assert changed['transaction_accounts'] == ''
    db.commit()
    image = str(uuid4())
    table = deepcopy(receipt.results[old['image']])
    replacement = api.Receipt(account=receipt.account, content='另一份模拟凭证',
                              created_by=actor.id, results={image:table})
    db.add(replacement)
    db.flush()
    monkeypatch.setattr(incoming, 'resolve', lambda *a: pytest.fail('不应覆盖已订正的账号'))
    incoming.process(db, actor, replacement, image, table)
    entry, = replacement.results[incoming.KEY]
    assert entry['counterparty'] == '0001' and entry['image'] == image
    assert entry['edit_history'] == changed['edit_history']
    assert not receipt.results[incoming.KEY] and receipt.results[old['image']]['rows'] == table['rows']


def test_newer_review_prevents_stale_edit(environment):
    db, actor, receipt, row = save(environment, edited_at=STAMP, reviewed_at='2025-01-03T09:01:00+08:00')
    with pytest.raises(HTTPException) as error:
        edit(db, actor, receipt, dict(row, reviewed_at=''), amount='200')
    assert error.value.status_code == 409
    assert edit(db, actor, receipt, row, amount='200')['amount'] == '200.00'


def test_restore_by_original_identity_before_position():
    a = dict(line=2, manual_edit=True, ocr_fingerprint='a')
    b = dict(line=3, manual_edit=True, serial='b')
    c = dict(line=4, manual_edit=True)
    ignored = dict(line=5, target={'key':'未订正'})
    keep = [a, b, c, ignored]
    parsed = [dict(line=2, serial='b'), dict(line=3, fingerprint='a'), dict(line=4), dict(line=5)]
    assert restore_edits(keep, parsed) == {2:b, 3:a, 4:c}
    assert keep == [ignored]
    assert restore_edits([a], [dict(line=9)], single=True) == {9:a}


def test_reextract_never_gives_an_unrelated_row_the_old_payment():
    old = dict(line=2, manual_edit=True, target={'key':'原匹配'}, at=STAMP, ocr_payer='原户名')
    other = dict(line=2, at='2025-01-02T09:02:00+08:00', payer='其他人')
    moved = dict(line=3, at=STAMP, payer='原户名')
    assert restore_edits([old], [other, moved]) == {3:old}
    keep = [old]
    assert restore_edits(keep, [other]) == {} and keep == [old]
