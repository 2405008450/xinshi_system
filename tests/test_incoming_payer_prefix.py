"""使用模拟账户和内存台账验证中英文户名前缀核对。"""
import pytest

import incoming_payments as incoming
from tests.test_abc_receipt import receipt as abc_receipt
from tests.test_mobile_receipt_matching import table
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_incoming_english_names import ledger, receipt, upload, web
from tests.test_incoming_subclients import clients, orders, receive


def test_prefix_boundaries_and_exact_priority():
    directory = incoming.ClientDirectory([
        ('one', '一二三四五六七八甲', 'ABC DEFGHIJKL Co'),
        ('two', '一二三四五六七八乙', 'ABCDEFG HIJKL Limited'),
    ])
    for name in ('一二三四五六七', '一二三四五六七1八', '一二三四五六七八*', 'ABCDEFGHIJK', 'ABCDE-FGHIJKL'):
        assert not incoming.payer_ids(directory, name)
    for name in ('一二三四五六七八', '一二三四 五六七八…', 'ＡＢＣ defghijkl inc'):
        assert set(incoming.payer_ids(directory, name)) == {'one', 'two'}
    assert incoming.payer_ids(directory, '一二三四五六七八乙') == ['two']
    assert incoming.payer_ids(directory, 'aBcDEFGHIJKL co') == ['one']
    directory.add('three', 'abcdefghijklm', 'abcdefghijklmn')
    assert len(incoming.payer_ids(directory, 'abcdefghijkl')) == 3


def test_abbreviated_name_keeps_grouped_parent_and_child_separate():
    name = '统一进账测试客户广州分公司'
    directory = incoming.ClientDirectory([('parent', name, '')])
    directory.add('child', name, '', root='parent')
    directory.group_parent_names()
    assert incoming.payer_ids(directory, name) == ['parent']
    assert set(incoming.payer_ids(directory, name[:8])) == {'parent', 'child'}


@pytest.mark.parametrize('account', ['zzf_abc', 'alipay', 'lulu', 'ljq_cmb', 'zzf_cmb', 'ljq_boc'])
def test_mobile_abbreviated_payer(ledger, account):
    db, actor, roots, order = ledger
    roots[0].client_name = '测试进账核对集团有限公司'
    db.commit()
    payer = '测试进账核对集团…'
    if account == 'zzf_abc':
        source = abc_receipt(amount='+500.00', payer=payer)
    elif account == 'alipay':
        source = table(['收钱码收款-来自' + payer, '+500.00'], ['2026-12-15 09:01:00'])
    elif account == 'lulu':
        source = table(['2026年12月15日'], [payer, '￥500.00'], ['09:01:00'])
    elif account.endswith('_cmb'):
        source = table(['2026.12'], ['12.15'], ['￥', payer, '+￥500.00'], ['转账', '09:01'])
    else:
        source = receipt(amount='500.00', payer=payer)
    counts, (row,) = upload(db, actor, account, source)
    assert counts['booked'] == 1, row.get('reason')
    assert row['target']['roots'] == [str(order.id)]


@pytest.mark.parametrize('account', ['gz_gf', 'sh_gf', 'zzf_boc'])
@pytest.mark.parametrize('payer', ['测试进账核对集团…', 'Example GloBal HK'])
def test_prefix_receipt_and_search(ledger, account, payer):
    db, actor, roots, order = ledger
    roots[0].client_name = '测试进账核对集团有限公司'
    roots[0].english_name = 'Example GLOBAL Ltd'
    db.commit()
    source = receipt(amount='500.00', payer=payer) if account == 'zzf_boc' else web(payer)
    counts, (row,) = upload(db, actor, account, source)
    assert counts['booked'] == 1
    assert row['target']['roots'] == [str(order.id)]
    assert row['target']['clientName'] == roots[0].client_name
    if account == 'gz_gf':
        assert not incoming._amount_lookup_allowed(row, incoming.client_directory(db))
        assert incoming.paid_notices(db, actor, include_amount=True)['paid'][row['payer']]


@pytest.mark.parametrize('account', ['gz_gf', 'zzf_boc'])
def test_prefix_collision_does_not_book_even_if_only_one_has_orders(ledger, account):
    db, actor, roots, _ = ledger
    roots[0].client_name = '测试进账核对集团甲公司'
    roots[1].client_name = '测试进账核对集团乙公司'
    db.commit()
    payer = '测试进账核对集团'
    source = receipt(amount='500.00', payer=payer) if account == 'zzf_boc' else web(payer)
    counts, (row,) = upload(db, actor, account, source)
    assert counts['booked'] == 0 and not row.get('target')
    assert row['reason'] == incoming.DUPLICATE_NAME


@pytest.mark.parametrize('level', [1, 2])
def test_prefix_respects_level_and_manual_candidates(clients, level):
    db, actor, root, first, sibling, second = clients
    owner = first if level == 1 else second
    owner.client_name = '客户名称前缀样例有限公司'
    order, _ = orders(db, actor, root, owner, sibling)
    counts, row, _, _ = receive(db, actor, '客户名称前缀样例')
    if level == 1:
        assert counts['booked'] == 1 and row['target']['roots'] == [str(order.id)]
    else:
        assert not counts['booked'] and row.get('sub_client_review')
        options = incoming.options_for(db, actor, row, [], include_paid=True)
        assert [item['roots'] for item in options['options']] == [[str(order.id)]]
