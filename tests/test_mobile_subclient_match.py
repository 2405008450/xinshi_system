"""个人账户按子客户核对，使用隔离 SQLite 客户层级和模拟的结算单元。"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import icbc_matching as bank
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_icbc_matching import registered
from tests.test_mobile_receipt_matching import unit
from tests.test_sub_client_hierarchy import clients, create


@pytest.fixture
def ledger(clients, monkeypatch):
    db, root, _ = clients
    branch = create(db, root, '示例南区', english_name='Demo South')
    other = create(db, root, '示例北区')
    local = create(db, root, '示例科室甲', parent_sub_client_id=branch.id, english_name='Demo Lab')
    units, plans = [], []
    monkeypatch.setattr(incoming, 'candidates', lambda *a, **k: units)
    monkeypatch.setattr(bank, 'payment_plans', lambda *a: plans)

    def add(key, child, *, method=None):
        target = dict(unit(key), client=str(root.id), clientName=root.client_name,
                      subClientId=str(child.id), subClientIds=[str(child.id)])
        units.append(target)
        if method:
            target.update(paid=True, full=True)
            plans.append(registered(key, method=method, amount='230.00', unit=target))
        return target

    return SimpleNamespace(db=db, add=add, root=root, branch=branch, other=other, local=local)


def payment(payer, account=bank.BOC):
    return dict(payer=payer, account=account, currency='CNY', amount='230.00',
                at='2026-11-27T09:59:11+08:00', fingerprint='isolated-receipt',
                icbc_detail_amount='230.00', icbc_transaction_amount='230.00',
                shop_payment_amount='230.00')


@pytest.mark.parametrize('account', [bank.BOC, bank.CMB, bank.ABC, bank.ALIPAY, bank.WECHAT])
@pytest.mark.parametrize('child', ['branch', 'local'])
def test_first_level_matches_self_or_descendant_but_not_sibling(ledger, account, child):
    ledger.add('wrong', ledger.other)
    ledger.add('right', getattr(ledger, child))
    row = payment('DEMO south', account)
    target = incoming.resolve(ledger.db, None, row, [], {})['target']
    assert target['key'] == 'right'
    assert target['client'] == str(ledger.root.id)
    assert target['clientName'] == ledger.branch.client_name


@pytest.mark.parametrize('account', list(bank.PERSONAL))
def test_second_level_blocks_both_routes_but_permits_manual_choice(ledger, account):
    ledger.add('wrong', ledger.other)
    ledger.add('direct', ledger.local)
    ledger.add('recorded', ledger.local, method=bank.PERSONAL[account])
    row = payment('DEMO lab', account)
    result = incoming.resolve(ledger.db, None, row, [], {})
    assert not result.get('target') and result['reason'] == incoming.SECOND_LEVEL_REVIEW
    assert result['sub_client_review'] and result['matched_client']
    choices = bank.registration_options(ledger.db, None, row, [])
    assert choices['unpaid'][0]['clientName'] == ledger.local.client_name
    if account not in (bank.ACCOUNT, bank.SHOP):
        direct, = choices['direct']
        assert direct['key'] == 'direct'
        matched = bank.confirm_registration(ledger.db, None, row, [], 'direct', direct['signature'], '')
        assert matched['target']['clientName'] == ledger.local.client_name
    plan, = choices['options']
    assert plan['clientName'] == ledger.local.client_name
    args = (ledger.db, None, row, [], 'recorded', plan['signature'], '')
    with pytest.raises(HTTPException, match='变化'):
        bank.confirm_registration(*args, quick=True)
    linked = bank.confirm_registration(*args)
    assert linked['target']['client'] == str(ledger.root.id)
    assert linked['registered_link'] and linked['resolution'] == '人工核对'


@pytest.mark.parametrize('account', [bank.BOC, bank.ACCOUNT, bank.SHOP])
def test_registered_payment_must_belong_to_first_level(ledger, account):
    row = payment(ledger.branch.client_name, account)
    ledger.add('sibling', ledger.other, method=bank.PERSONAL[account])
    assert not incoming.resolve(ledger.db, None, row, [], {}).get('target')
    ledger.add('descendant', ledger.local, method=bank.PERSONAL[account])
    linked = incoming.resolve(ledger.db, None, row, [], {})
    assert linked['target']['key'] == 'descendant' and linked['registered_link']
    assert linked['target']['clientName'] == ledger.branch.client_name


def test_masked_payer_prioritizes_only_the_matching_subclient(ledger):
    row = payment('示例*室甲', bank.WECHAT)
    for key, child in [('other', ledger.other), ('local', ledger.local)]:
        ledger.add(key, child)
        ledger.add(key+'-plan', child, method=bank.PERSONAL[bank.WECHAT])
    assert not incoming.resolve(ledger.db, None, row, [], {}).get('target')
    choices = bank.registration_options(ledger.db, None, row, [])
    assert choices['masked_names'] == [ledger.local.client_name]
    assert [item['key'] for item in choices['direct']] == ['local']
    for kind in ('options', 'unpaid'):
        first, second = choices[kind]
        assert first['clientName'] == ledger.local.client_name and first['mask_priority']
        assert not second.get('mask_priority')


def test_same_english_name_with_own_first_level_matches_unique_unit(ledger):
    ledger.root.english_name = ledger.branch.english_name
    ledger.db.commit()
    ledger.add('only', ledger.branch)
    result = incoming.resolve(ledger.db, None, payment('Demo South'), [], {})
    assert result['target']['key'] == 'only'
    assert result['target']['client'] == str(ledger.root.id)


def test_same_english_name_with_second_level_requires_manual_review(ledger):
    ledger.root.english_name = ledger.local.english_name
    ledger.db.commit()
    ledger.add('only', ledger.local)
    result = incoming.resolve(ledger.db, None, payment('Demo Lab'), [], {})
    assert result['reason'] == incoming.DUPLICATE_NAME and not result.get('target')
