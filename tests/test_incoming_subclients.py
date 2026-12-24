"""用内存 SQLite 的真实客户层级、笔译订单和收款截图验证进账核对。"""
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

import finance_payment_screenshots as receipts
import incoming_payments as incoming
from models import SubClient
from sub_client_hierarchy import SubClientHierarchy
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from tests.test_mobile_receipt_matching import table
from tests.test_translation_payment_filters import independent


@pytest.fixture
def clients(context, monkeypatch):
    _, db, roots, _, actor = context
    assert db.get_bind().dialect.name == 'sqlite'
    monkeypatch.setattr(incoming, 'now', lambda: datetime(2026, 12, 17, 19, tzinfo=incoming.ZONE))
    root = roots[0]
    root.english_name = 'Example Group Ltd'

    def sub(code, name, english):
        return SubClient(id=uuid4(), parent_client_id=root.id, sub_client_code=code,
                         client_name=name, client_short_name='简称' + code, english_name=english,
                         english_short_name='Short ' + code)

    first = sub('S1', '甲地分公司', 'North Branch Ltd')
    sibling = sub('S2', '乙地分公司', 'South Branch Ltd')
    second = sub('S1-1', '甲地商务中心', 'North Office Ltd')
    db.add_all([first, sibling, second])
    db.flush()
    db.add(SubClientHierarchy(sub_client_id=second.id, parent_sub_client_id=first.id))
    db.commit()
    return db, actor, root, first, sibling, second


def orders(db, actor, root, *owners):
    items = []
    for index, owner in enumerate(owners, 1):
        item = project(db, root, str(index).zfill(3), fixed=True)
        item.sub_client_id = owner.id if owner is not root else None
        items.append(item)
    independent(db, actor, *items)
    return items


def receive(db, actor, payer):
    image = uuid4()
    source = table(['交易时间', '对方户名', '收入'], ['2026-12-15 12:00:00', payer, '500.00'])
    receipt = receipts.Receipt(account='gz_gf', created_by=actor.id, content='test', results={str(image): source})
    db.add(receipt)
    db.flush()
    counts = incoming.process(db, actor, receipt, image, source)
    db.commit()
    row, = receipt.results[incoming.KEY]
    return counts, row, receipt, image


def test_directory_uses_real_hierarchy_and_only_full_names(clients):
    db, _, root, first, sibling, second = clients
    directory = incoming.client_directory(db)
    for owner, level in [(root, 0), (first, 1), (sibling, 1), (second, 2)]:
        assert incoming.client_level(directory, owner.id) == level
        for name in [owner.client_name, owner.english_name]:
            assert directory[incoming.client_key(name)] == [owner.id]
        assert incoming.client_key(owner.client_short_name) not in directory
    assert incoming.client_key(second.english_short_name) not in directory
    single = dict(client=str(root.id), subClientId=str(first.id))
    merged = dict(client=str(root.id), subClientIds=[str(sibling.id), str(second.id)])
    assert incoming.unit_matches_client(directory, root.id, single)
    assert incoming.unit_matches_client(directory, first.id, single)
    assert not incoming.unit_matches_client(directory, sibling.id, single)
    assert not incoming.unit_matches_client(directory, second.id, single)
    assert incoming.unit_matches_client(directory, second.id, merged)
    assert incoming.unit_matches_client(directory, first.id, merged)
    assert incoming.unit_matches_client(directory, sibling.id, merged)
    assert not incoming.unit_matches_client(directory, first.id, dict(client=str(root.id)))
    assert not incoming.unit_matches_client(directory, first.id, dict(single, client=str(uuid4())))


def test_first_level_books_only_its_own_unit_even_with_same_amount_sibling(clients):
    db, actor, root, first, sibling, _ = clients
    correct, other = orders(db, actor, root, first, sibling)
    counts, row, _, _ = receive(db, actor, first.client_name)
    assert counts['booked'] == 1
    assert row['target']['roots'] == [str(correct.id)]
    assert not row.get('reason')
    assert str(other.id) not in incoming.index(db)


def test_first_level_english_alias_only_offers_its_own_unit(clients):
    db, actor, root, first, sibling, _ = clients
    correct, other = orders(db, actor, root, first, sibling)
    counts, row, _, _ = receive(db, actor, 'nOrTh　BrAnch LTD')
    assert not counts['booked'] and row['name_review'] and '英文全称' in row['reason']
    assert not incoming.index(db)
    choices = incoming.options_for(db, actor, row, [], include_paid=True)
    assert {o['id'] for o in choices['options']} == {str(correct.id)}


def test_only_sibling_has_an_order_never_credits_it(clients):
    db, actor, root, _, sibling, _ = clients
    orders(db, actor, root, sibling)
    counts, row, _, _ = receive(db, actor, '甲地分公司')
    assert not counts['booked'] and not row.get('target')
    assert row['matched_client'] and not incoming.index(db)
    assert row['reason'] == incoming.NO_PROJECTS


def test_first_level_payer_can_pay_for_its_own_second_level_order(clients):
    db, actor, root, first, sibling, second = clients
    correct, _ = orders(db, actor, root, second, sibling)
    directory = incoming.client_directory(db)
    assert incoming.clients_with_projects(db, [first.id, second.id], directory) == {first.id, second.id}
    counts, row, _, _ = receive(db, actor, first.client_name)
    assert counts['booked'] == 1 and row['target']['roots'] == [str(correct.id)]


@pytest.mark.parametrize('payer', ['甲地商务中心', 'NorthOFFICE Ltd'])
def test_second_level_requires_manual_review_and_confirmation(clients, payer):
    db, actor, root, first, sibling, second = clients
    correct, _, _ = orders(db, actor, root, second, first, sibling)
    counts, row, receipt, image = receive(db, actor, payer)
    assert not counts['booked'] and not row.get('target') and not incoming.index(db)
    assert row['matched_client'] is True and row['sub_client_review'] is True
    assert row['amount_comparison']['receivables'] == 3
    assert '人工' in row['reason']
    result = incoming.review(db, actor, receipt, image, 2, None, '', action='options', include_paid=True)
    assert not result.get('amount_only')
    choice, = result['options']
    assert choice['roots'] == [str(correct.id)]
    args = dict(action='manual', stage='full', signature=choice['signature'], match_note='已核对二级子客户')
    with pytest.raises(HTTPException) as error:
        incoming.review(db, actor, receipt, image, 2, choice['key'], '', **dict(args, signature='invalid'))
    assert error.value.status_code == 409
    assert not incoming.index(db)
    saved = incoming.review(db, actor, receipt, image, 2, choice['key'], '', **args)
    db.commit()
    assert saved['target']['roots'] == [str(correct.id)] and saved['reviewer_id'] == str(actor.id)
    assert saved['history'][-1]['sub_client_review'] is True
    assert set(incoming.index(db)) == {str(correct.id)}


@pytest.mark.parametrize('conflict', ['sibling', 'root'])
def test_full_name_conflicts_never_auto_credit_even_with_one_order(clients, conflict):
    db, actor, root, first, sibling, _ = clients
    other = sibling if conflict == 'sibling' else root
    other.client_name = 'NORTHBRANCH LTD'
    orders(db, actor, root, first)
    counts, row, _, _ = receive(db, actor, first.english_name)
    assert row['reason'] == incoming.DUPLICATE_NAME
    assert not counts['booked'] and not row.get('target') and not incoming.index(db)


def test_parent_full_name_can_still_pay_for_subclient(clients):
    db, actor, root, first, _, _ = clients
    order, = orders(db, actor, root, first)
    counts, row, _, _ = receive(db, actor, root.client_name)
    assert counts['booked'] == 1 and row['target']['roots'] == [str(order.id)]


@pytest.mark.parametrize('owner', ['root', 'first'])
def test_same_parent_and_child_name_auto_credits_unique_unit_once(clients, owner):
    db, actor, root, first, _, _ = clients
    first.client_name = root.client_name
    order, = orders(db, actor, root, root if owner == 'root' else first)
    directory = incoming.client_directory(db)
    assert directory[incoming.client_key(root.client_name)] == [root.id]
    assert directory[incoming.client_key(first.english_name)] == [first.id]
    counts, row, _, _ = receive(db, actor, root.client_name)
    assert counts['booked'] == 1 and not row['reason']
    assert row['target']['roots'] == [str(order.id)]
    notices = incoming.paid_notices(db, actor, include_amount=True)
    assert len(notices['paid'][row['payer']]) == 1
    assert not notices['amount_matches']
    assert not incoming._amount_lookup_allowed(row, directory)


@pytest.mark.parametrize('mobile', [False, True])
def test_same_english_name_and_multiple_units_require_choice(clients, mobile):
    from tests.test_boc_receipt import receipt
    from tests.test_mobile_receipt_matching import upload
    db, actor, root, first, _, _ = clients
    first.english_name = 'EXAMPLE Group　LTD'
    one, two = orders(db, actor, root, root, first)
    if mobile:
        counts, (row,) = upload(db, actor, 'zzf_boc', receipt(amount='500.00',payer=root.english_name))
    else:
        counts, row, _, _ = receive(db, actor, root.english_name)
    assert not counts['booked'] and not row.get('target') and not incoming.index(db)
    assert row['name_review'] and '英文全称' in row['reason']
    choices = incoming.options_for(db, actor, row, [], include_paid=True)
    assert not choices.get('amount_only')
    assert {o['id'] for o in choices['options']} == {str(one.id),str(two.id)}


def test_prior_duplicate_notice_does_not_write_payment_until_retry(clients):
    db, actor, root, first, _, _ = clients
    # 原先是中英文交叉冲突。档案修正为同一中文全称后，旧记录只提示再次核对。
    first.english_name = root.client_name
    order, = orders(db, actor, root, first)
    _, row, receipt, image = receive(db, actor, root.client_name)
    assert row['reason'] == incoming.DUPLICATE_NAME
    first.client_name = root.client_name
    db.commit()
    shown, = incoming.incoming_display_rows(db)
    assert shown['matched_client'] and '再次核对' in shown['reason']
    assert not incoming.index(db) and receipt.results[incoming.KEY][0]['reason'] == incoming.DUPLICATE_NAME
    saved = incoming.review(db, actor, receipt, image, 2, None, '', action='retry')
    assert saved['target']['roots'] == [str(order.id)]


def test_same_name_including_second_level_stays_manual(clients):
    db, actor, root, first, _, second = clients
    second.client_name = first.client_name = root.client_name
    orders(db, actor, root, first)
    counts, row, _, _ = receive(db, actor, root.client_name)
    assert not counts['booked'] and not row.get('target')
    assert row['reason'] == incoming.DUPLICATE_NAME


def test_mobile_same_family_cannot_fall_back_to_another_client_plan(clients, monkeypatch):
    import icbc_matching as bank
    from tests.test_icbc_matching import registered
    db, actor, root, first, _, _ = clients
    first.client_name = root.client_name
    db.commit()
    row = dict(account=bank.BOC, fingerprint='example', payer=root.client_name,
               at='2026-11-22T16:30:00+08:00', amount='1234.50', currency='CNY')
    plan = registered(method=bank.PERSONAL[bank.BOC])
    monkeypatch.setattr(bank, 'payment_plans', lambda *_: [plan])
    assert not bank.resolve_personal(db, actor, row, [], {'units': []}).get('target')
    plan['unit']['client'] = str(root.id)
    result = bank.resolve_personal(db, actor, row, [], {'units': []})
    assert result['target']['client'] == str(root.id)
    assert result['reason'] == bank.PENDING
