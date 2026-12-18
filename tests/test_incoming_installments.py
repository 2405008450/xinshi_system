"""人工进度款按进度序号或原计划 ID 入账，撤销保留其他期次。"""
from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

import finance_payment_screenshots as receipts
import incoming_payments as incoming
import translation_payment_service as service
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid


@pytest.fixture
def installment(context, monkeypatch):
    _, db, clients, _, actor = context
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 19, tzinfo=incoming.ZONE))
    order = project(db, clients[0], '1', '2026-10', True)
    independent(db, actor, order)
    image = uuid4()
    receipt = receipts.Receipt(account='gz_gf', created_by=actor.id, content='test', results={str(image): {}})
    db.add(receipt)
    db.commit()

    def transact(line, number=None, *, action='manual', version='', amount='0.01'):
        args = dict(stage='mid', mid_no=number, amount=amount, payer=clients[0].client_name, at=f'2026-12-{line:02d}')
        if action == 'cancel':
            result = incoming.review(db, actor, receipt, image, line, None, version, action)
        else:
            option, = incoming.review(db, actor, receipt, image, line, None, version, 'options', **args)
            if action == 'options':
                return option['mid_options']
            payload = receipts.Review(**args, choice=option['key'], version=version, action=action,
                                      signature=option['signature'], match_note='核对进度款')
            result = incoming.review(db, actor, receipt, image, line, **payload.model_dump())
        db.commit()
        return result

    return db, actor, order, transact


def test_same_amount_plan_selection_and_no_overwrite(installment):
    db, actor, order, transact = installment
    paid(db, actor, order, [
        dict(stage_type='deposit', actual_amount='0.01'),
        dict(stage_type='mid', planned_amount='0.01'),
        dict(stage_type='mid', planned_amount='0.01'),
    ])
    before = service.read(db, order)['payments']
    assert [p['mid_no'] for p in transact(3, action='options')] == [1, 2, 3]
    assert transact(3, action='options', amount='0.02') == [{'mid_no': 3}]
    result = transact(3, 2)
    assert result['target']['mid_no'] == 2
    assert result['target']['mid_payment_id'] == str(before[2]['id'])
    assert 'mid_options' not in result['target']
    saved = service.read(db, order)['payments']
    assert len(saved) == 3 and saved[1]['actual_amount'] is None
    assert saved[2]['mid_no'] == 2 and '进度款2' in saved[2]['receipt_proofs']
    assert [p['mid_no'] for p in transact(4, action='options')] == [1, 3]
    with pytest.raises(incoming.HTTPException, match='进度款期次'):
        transact(4, 2)
    db.rollback()
    first = transact(4, 1)
    assert first['target']['mid_no'] == 1
    cancelled = transact(3, action='cancel', version=result['reviewed_at'])
    assert cancelled['removed_target']['mid_no'] == 2
    saved = service.read(db, order)['payments']
    assert saved[1]['mid_no'] == 1 and saved[2]['actual_amount'] is None
    assert [p['mid_no'] for p in transact(5, action='options')] == [2, 3]


def test_manual_without_plan_keeps_numbers_after_cancellation(installment):
    db, actor, order, transact = installment
    assert transact(4, action='options') == [{'mid_no': 1}]
    first = transact(4)  # 旧客户端
    assert first['target']['mid_no'] == 1
    assert transact(2, action='options') == [{'mid_no': 2}]
    second = transact(2, 2)
    transact(4, action='cancel', version=first['reviewed_at'])
    only, = service.read(db, order)['payments']
    assert only['mid_no'] == 2 and only['actual_amount'] == '0.01'
    assert transact(6, action='options') == [{'mid_no': 1}, {'mid_no': 3}]
    assert {'mid_no': 2} in transact(2, action='options', version=second['reviewed_at'])
    with pytest.raises(incoming.HTTPException, match='全款或尾款'):
        transact(5, 3, amount='999999')


def test_open_installments_excludes_registered_and_merged_duplicates():
    plan = dict(stage_type='mid', id='one', actual_amount='30')
    credit = dict(stage_type='mid', actual_amount='10', mid_no=2, incoming_fingerprint='gz_gf:abc')
    current = dict(stage='mid', fingerprint='abc', target={'mid_no': 2})
    linked = dict(stage='mid', registered_link={'payment_id': 'one'})
    plans = [plan, dict(plan), credit, dict(credit), dict(stage_type='mid', currency='USD')]
    assert incoming.open_installments(plans, [current, linked], {'amount': '10'}) == [{'mid_no': 4}]
    assert incoming.open_installments(plans, [current, linked], {'amount': '10', 'currency': 'USD'}) == [
        {'mid_no': 3}, {'mid_no': 4}]
    for invalid in (0, -1, 1.2, True):
        with pytest.raises(ValidationError):
            receipts.Review(stage='mid', mid_no=invalid)
