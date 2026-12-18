"""同一票跨类型作废及红冲。使用隔离数据，不发真实通知。"""
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

import invoice_lifecycle as lifecycle
import invoice_settlement_units as settlement
import multi_invoice_requests as multi
from invoice_request_numbers import reserve
from tests.test_multi_invoice_requests import draft_for, environment, mixed, refs


@pytest.mark.parametrize('kind,entry,status', [
    ('void', 'multi', 'voided'), ('red', 'translation', 'red_credited'),
])
def test_adjust_whole_combined_invoice_once(mixed, monkeypatch, kind, entry, status):
    db, sender, receiver, outsider, client, raw = mixed
    monkeypatch.setattr('invoice_workflow.commit_notices', lambda db, notices: db.commit())
    _, draft = draft_for(mixed)
    sent = multi.send(draft, db, sender)
    current = refs(db, receiver, raw)
    multi.save_combined(db, receiver, UUID(sent['id']), multi.CombinedInvoice(
        unit_refs=current[:1], invoice_status='issued', proofs='合开发票原文件'))
    current = refs(db, sender, raw)
    selected = [ref.model_dump(mode='json') for ref in current]
    if entry != 'multi':
        selected = [selected[0]]
        selected[0].pop('module')
    payload = lifecycle.Send(module=entry, refs=selected, kind=kind,
                             request_number=reserve(db, sender, prefix='IV' if kind == 'void' else 'RI'),
                             idempotency_key=uuid4(), cross_month_confirmed=True)
    preview = lifecycle.preview_value(db, sender, payload)
    assert preview['module'] == 'multi'
    assert {u['scope']['module'] for u in preview['units']} == set(raw)
    assert len({u['adjustment_key'] for u in preview['units']}) == 4
    assert len({u['proof_key'] for u in preview['units']}) == 1
    uid = UUID(lifecycle.send(payload, db, sender)['id'])
    with pytest.raises(HTTPException) as denied:
        lifecycle.read(uid, db, outsider)
    assert denied.value.status_code == 403
    lifecycle.act(uid, lifecycle.Action(action='receive', revision=1), db, receiver)
    files = {}
    if kind == 'red':
        monkeypatch.setattr('editor_screenshot_service.references', lambda proof: ['file'] if proof else [])
        monkeypatch.setattr('statement_special_documents.validate_invoice_proofs', lambda *_: None)
        files[preview['units'][0]['proof_key']] = '共用的一份红冲发票'
    result = lifecycle.act(uid, lifecycle.Action(action='complete', revision=2, proofs=files), db, receiver)
    assert len(result['unit_completions']) == 4
    assert result['has_completed']
    for module in raw:
        unit, = settlement.present(db, module, settlement.ledger(db, sender, module))
        invoice = unit['unit_invoice']
        assert invoice['invoice_status'] == status
        assert invoice['proofs'].startswith('合开发票原文件')
        if files:
            assert invoice['proofs'].endswith('共用的一份红冲发票')

    # Deleting the archived joint round must not touch the new issue or invalidate its version.
    from invoice_proof_deletions import remove_cycle
    _, replacement = draft_for(mixed)
    next_uid = UUID(multi.send(replacement, db, sender)['id'])
    multi.save_combined(db, receiver, next_uid, multi.CombinedInvoice(
        unit_refs=refs(db, receiver, ['annotation']), invoice_status='issued', proofs='第二轮票据'))
    ref, = refs(db, sender, ['interpretation'])
    removal = settlement.ProofRemoval(unit_id=ref.unit_id, version=ref.version, cycle=1)
    assert remove_cycle(db, sender, ref.module, client.id, removal) == {'deleted': 4}
    for module in raw:
        current, = settlement.present(db, module, settlement.ledger(db, sender, module))
        invoice = current['unit_invoice']
        assert invoice['proofs'] == '第二轮票据' and len(invoice['cycles']) == 2
        assert not invoice['cycles'][0]['proofs'] and not invoice['cycles'][0]['red_proofs']
        event, = [item for item in invoice['events'] if item['kind']=='invoice_proofs_deleted']
        assert event['proofs'] == '\n'.join(['合开发票原文件', *files.values()])
    multi.save_combined(db, receiver, next_uid, multi.CombinedInvoice(
        unit_refs=refs(db, receiver, ['translation']), invoice_status='issued', proofs='第二轮票据备注'))
