"""用隔离 SQLite 验证客户拆分对进账关联、分派和户名绑定的影响。"""
from copy import deepcopy
from hashlib import sha256
import json
from uuid import uuid4

from fastapi import HTTPException
import pytest
from sqlalchemy import insert, update

from annotation_progress_time import business_now
import client_split_receipts as split
from client_consolidation_projects import TYPES
from finance_payment_screenshots import Receipt
import incoming_bindings
import incoming_payments
from models import Client, SubClient, TranslationSubOrder
from tests.test_chat_participant_access import environment


@pytest.fixture
def setup(environment, monkeypatch):
    db, users = environment
    monkeypatch.setattr(split, 'can_manage_hr', lambda db, user: user == users[0])
    monkeypatch.setattr(split.auth, 'user_has_permission', lambda db, uid, p: p == 'projects:write')
    source, target = [Client(id=uuid4(), client_code=k, client_name=k+'公司', client_short_name=k)
                      for k in ('旧', '新')]
    db.add_all([source, target])
    db.commit()
    return db, users[0], source, target


def project(db, source, module='translation', sub=None):
    uid = uuid4()
    db.execute(insert(TYPES[module][1].__table__).values(
        id=uid, client_id=source.id, order_no='TEST-'+str(uid), sub_client_id=sub))
    return uid


def move(db, uid, target, module='translation', sub=None):
    model = TYPES[module][1]
    db.execute(update(model.__table__).where(model.id == uid).values(client_id=target.id, sub_client_id=sub))


def entry(source, uid, module='translation', *, bind=False, registered=False, sub=None):
    owner, root = str(source.id), str(uid)
    actual = str(sub.id) if sub else owner
    unit = dict(key=f'{module}:{root}', id=root, module=module, roots=[root],
                client=owner, clientId=owner, clientName=(sub or source).client_name,
                subClientId=actual if sub else None, subClientIds=[actual] if sub else [],
                paymentMethod='individual', period='2026-01', orderNo='TEST')
    row = dict(image=str(uuid4()), line=1, amount='123.00', currency='CNY', payer='测试付款户名',
               at=business_now().isoformat(), fingerprint=str(uuid4()), target=unit, counterparty='000',
               match_name=source.client_name, matched_client=True, reviewer='原核对人',
               delivery=dict(client=actual, client_name=(sub or source).client_name,
                             managers={'some-id': '原分派人'}, thread_ref='原会话', final=True))
    if registered:
        fields = dict(payment_id=f'{module}:project:{root}:full', method='测试收款账户',
                      amount='123.00', currency='CNY', stage='full')
        row['registered_link'] = dict(fields, signature=split.registration_signature(row, unit, fields))
    if bind:
        row['payer_binding'] = dict(client=actual, root=owner, account='gz_gf', unit=unit['key'],
            number='000', alias=row['payer'], name=(sub or source).client_name, actor='原设置人',
            payment=(row.get('registered_link') or {}).get('payment_id'))
    return row


def receipt(db, user, *rows):
    item = Receipt(id=uuid4(), account='gz_gf', content='原始凭证', created_by=user.id,
                   results={'_incoming': list(rows), '_events': [{'action': '原始操作'}]})
    db.add(item)
    db.commit()
    return item


def test_transfer_preserves_payment_proofs_and_refreshes_matching(setup):
    db, user, source, target = setup
    uid = project(db, source)
    row = entry(source, uid, bind=True, registered=True)
    row['bound_client'] = str(source.id)
    row['history'] = [{'reviewer': '首次操作人'}]
    unrelated = entry(source, uuid4())
    unrelated['payer'] = '其他付款人'
    original = deepcopy(row)
    saved = receipt(db, user, row, unrelated)
    moving = {'translation': {uid: None}}
    preview = split.prepare(db, source, moving, user)
    assert preview['binding_count'] == 1 and len(preview['items']) == 2
    assert '测试付款户名' in preview['items'][1]['label']
    assert '自动匹配' in preview['items'][1]['detail']
    assert saved.results['_incoming'][0] == original and not db.dirty
    prepared = split.prepare(db, source, moving, user, lock=True)
    assert preview['fingerprint'] == prepared['fingerprint']
    incoming_payments.records(db)
    move(db, uid, target)
    changes = split.transfer(db, source, target, prepared, user, business_now())
    db.commit()
    db.refresh(saved)
    assert saved.content == '原始凭证' and saved.revision == 2
    assert saved.results['_events'][0] == {'action': '原始操作'}
    assert saved.results['_events'][1]['action'] == '客户拆分调整进账归属'
    new, untouched = saved.results['_incoming']
    assert untouched == unrelated and new['history'] == [*original['history'],
        {k: v for k, v in original.items() if k != 'history'}]
    for key in ('image', 'fingerprint', 'payer', 'counterparty', 'amount', 'currency', 'at', 'reviewer'):
        assert new[key] == original[key]
    assert new['edited_at'].endswith('+08:00')
    assert new['target']['client'] == new['target']['clientId'] == new['bound_client'] == str(target.id)
    assert new['delivery'] == dict(row['delivery'], client=str(target.id), client_name=target.client_name)
    assert new['target']['clientName'] == new['match_name'] == target.client_name
    assert new['payer_binding'] == dict(row['payer_binding'], root=str(target.id), client=str(target.id),
                                        name=target.client_name)
    link = {k: v for k, v in original['registered_link'].items() if k != 'signature'}
    identity = (new['fingerprint'], new['target']['key'], str(target.id), [str(uid)], '2026-01', sorted(link.items()))
    assert new['registered_link'] == dict(link, signature=sha256(str(identity).encode()).hexdigest())
    assert '测试付款户名' not in json.dumps(changes, ensure_ascii=False)
    assert changes[0]['before'] == source.client_code and changes[0]['after'] == target.client_code
    rows = incoming_payments.records(db)
    match, error = incoming_bindings.lookup(dict(row, account='gz_gf'), incoming_bindings.index(rows))
    assert not error and match['client'] == str(target.id)
    assert str(uid) not in incoming_payments.index(db)


@pytest.mark.parametrize('module', TYPES)
def test_direct_receipt_moves_only_with_its_order(setup, module):
    db, user, source, target = setup
    uid = project(db, source, module)
    row = entry(source, uid, module)
    saved = receipt(db, user, row)
    plan = split.prepare(db, source, {module: {uid: None}}, user, lock=True)
    assert len(plan['items']) == 1 and not plan['binding_count']
    with pytest.raises(HTTPException, match='转移不完整'):
        split.transfer(db, source, target, plan, user, business_now())
    move(db, uid, target, module)
    split.transfer(db, source, target, plan, user, business_now())
    assert saved.results['_incoming'][0]['target']['client'] == str(target.id)
    db.rollback()
    assert saved.results['_incoming'] == [row]


def test_suborder_attached_to_new_subclient_and_siblings_remain(setup):
    db, user, source, target = setup
    old, new = [SubClient(id=uuid4(), sub_client_code=c.client_code+'.001', parent_client_id=c.id,
                          client_name=c.client_code+'分公司') for c in (source, target)]
    db.add_all([old, new])
    uid = project(db, source, sub=old.id)
    sub_order = uuid4()
    db.execute(insert(TranslationSubOrder.__table__).values(id=sub_order, parent_project_id=uid))
    row = entry(source, sub_order, sub=old, bind=True)
    untouched = dict(entry(source, uuid4()), payer='其他账户')
    saved = receipt(db, user, row, untouched)
    plan = split.prepare(db, source, {'translation': {uid: old.id}}, user, lock=True)
    move(db, uid, target, sub=new.id)
    split.transfer(db, source, target, plan, user, business_now())
    changed, other = saved.results['_incoming']
    assert changed['delivery']['client'] == changed['target']['subClientId'] == str(new.id)
    assert changed['target']['subClientIds'] == [str(new.id)]
    assert changed['payer_binding']['root'] == str(target.id)
    assert changed['payer_binding']['client'] == str(new.id)
    assert changed['match_name'] == new.client_name and other == untouched


@pytest.mark.parametrize('problem', ['roots', 'payment', 'signature', 'client', 'delivery', 'board', 'binding', 'shared'])
def test_refuse_mixed_and_ambiguous_matches(setup, problem):
    db, user, source, target = setup
    uid = project(db, source)
    row = entry(source, uid, bind=True, registered=True)
    if problem == 'roots':
        row['target']['roots'].append(str(uuid4()))
    elif problem == 'payment':
        row['registered_link']['payment_id'] = f'translation:project:{uuid4()}:full'
    elif problem == 'signature':
        row['registered_link']['amount'] = '124.00'
    elif problem == 'client':
        row['target']['clientId'] = str(target.id)
    elif problem == 'delivery':
        row['delivery']['client'] = str(target.id)
    elif problem == 'board':
        row['target']['statementBoardId'] = 'board'
    elif problem == 'binding':
        row['payer_binding']['number'] = '999'
    elif problem == 'shared':
        receipt(db, user, entry(source, project(db, source)))
    saved = receipt(db, user, row)
    with pytest.raises(HTTPException, match='进账') as exc:
        split.prepare(db, source, {'translation': {uid: None}}, user)
    assert exc.value.status_code == 422 and saved.results['_incoming'] == [row]


def test_guards_permissions_and_stale_preview(setup, monkeypatch):
    db, user, source, target = setup
    uid = project(db, source)
    moving = {'translation': {uid: None}}
    outside = dict(entry(source, uuid4(), bind=True), target=None)
    receipt(db, user, outside)
    assert not split.prepare(db, source, moving, user)['items']
    saved = receipt(db, user, entry(source, uid))
    with pytest.raises(HTTPException) as exc:
        split.prepare(db, source, moving, None)
    assert exc.value.status_code == 403
    with monkeypatch.context() as context:
        context.setattr(split.auth, 'user_has_permission', lambda *_: False)
        with pytest.raises(HTTPException) as exc:
            split.prepare(db, source, moving, user)
        assert exc.value.status_code == 403
    preview = split.prepare(db, source, moving, user)
    saved.results = dict(saved.results, _incoming=[dict(saved.results['_incoming'][0], amount='124.00')])
    db.commit()
    current = split.prepare(db, source, moving, user, lock=True)
    assert current['fingerprint'] != preview['fingerprint']
    saved.revision += 1
    with pytest.raises(HTTPException) as exc:
        split.transfer(db, source, target, current, user, business_now())
    assert exc.value.status_code == 409
