"""用内存候选验证手机银行和电子账户核对说明，不依赖业务库。"""
import pytest

import icbc_matching as bank
import incoming_payments as incoming
from tests.test_icbc_matching import registered
from tests.test_mobile_receipt_matching import unit
from tests.test_mobile_subclient_match import payment


def resolve(row, *, directory=None, units=(), plans=(), previous=()):
    if directory is None:
        directory = incoming.ClientDirectory([('a', '模拟客户', 'Example Global Company')])
    cache = dict(clients=directory, units=units, plans=plans)
    return bank.resolve_personal(None, None, row, previous, cache)


def test_boc_missing_registration_distinguishes_method_from_currency():
    row = dict(payment('模拟客户'), currency='USD')
    wrong_method = registered(method='LUU中行', currency='USD')
    missing = resolve(row, plans=[wrong_method])
    assert '美元（USD）' in missing['reason'] and '未找到付款方式为「赵震锋中行」' in missing['reason']
    wrong_currency = registered('second', method='赵震锋中行', currency='CNY')
    mismatch = resolve(row, plans=[wrong_method, wrong_currency])
    assert '只有 CNY' in mismatch['reason'] and '美元（USD）不符' in mismatch['reason']
    for result in (missing, mismatch):
        assert '价格与付款' in result['reason'] and not result.get('target')


def test_same_boc_warning_distinguishes_name_hit_from_miss():
    other = registered(method='赵震锋中行', amount='231.00')
    one = resolve(payment('模拟客户'), units=[unit('one', '310.00')], plans=[other])
    two = resolve(payment('陌生户名'), units=[unit('two')], plans=[other])
    assert one['reason'] == two['reason'] == '赵震锋中行 CNY 没有同金额的付款登记'
    assert one['match_details'][0] == '客户名：已匹配'
    assert two['match_details'][0] == '客户名：未匹配'
    assert '未匹配到同额应收' in ''.join(one['match_details'])
    assert '未核对应收金额' in two['match_details'][2]
    assert all('其中同额 0 条' in item['match_details'][-1] for item in (one, two))
    assert not one.get('target') and not two.get('target')


@pytest.mark.parametrize('account', sorted(set(bank.PERSONAL) - {bank.ACCOUNT, bank.SHOP}))
def test_direct_match_identifies_name_and_amount_without_linking_another_receipt(account):
    result = resolve(payment('Example GLOBAL LTD', account), units=[unit('one')])
    assert result['target']['key'] == 'one' and not result['reason']
    name, how, date, amount, fallback = result['match_details']
    assert name == '客户名：已匹配' and '前 12 个英文字母' in how
    assert '1 个符合时间条件' in date
    assert '230.00' in amount and '未另行关联' in fallback


@pytest.mark.parametrize('account', [bank.ACCOUNT, bank.SHOP])
def test_registration_only_with_no_name_correct_date_range_and_duplicate(account):
    row = payment('', account)
    plan = registered(method=bank.PERSONAL[account], amount='230.00', is_range=True, end_date='2026-11-28')
    first = resolve(row, plans=[plan])
    assert first['match_details'][0] == '客户名：未提供'
    assert first['reason'] == bank.PENDING and '交易日在付款区间内' in first['match_details']
    second = resolve(row, plans=[plan], previous=[first])
    assert '已关联其他流水' in second['match_details'][-1]
    assert not second.get('target')


def test_ambiguous_and_masked_names_do_not_claim_an_amount_was_checked():
    directory = incoming.ClientDirectory([('a', '同名客户', ''), ('b', '同名客户', '')])
    for row in (payment('同名客户'), payment('同*客户', bank.WECHAT), payment('*名客户', bank.ALIPAY)):
        result = resolve(row, directory=directory, units=[unit('one')])
        assert result['match_details'][0] == '客户名：需人工核实'
        assert '2 个客户' in result['match_details'][1]
        assert '未继续' in result['match_details'][2] and not result.get('target')
    directory.add('c', '模拟部门', '', root='a', parent='p')
    result = resolve(payment('模拟部门'), directory=directory)
    assert result['sub_client_review'] and '二级子客户' in result['match_details'][1]


def test_currency_date_and_method_must_match_the_same_registration():
    row = payment('模拟客户', bank.CMB)
    one = registered('foreign', method=bank.PERSONAL[bank.CMB], currency='USD', amount='230.00')
    other = registered('other', amount='230.00')
    result = resolve(row, plans=[one, other])
    assert not result.get('target')
    lines = ''.join(result['match_details'])
    assert '币种' in lines and '外币折算仅供人工' in lines
    bad_day = registered('date', method=bank.PERSONAL[bank.CMB], amount='230.00',
                         start_date='2026-11-20', end_date='2026-11-20')
    result = resolve(row, plans=[one, other, bad_day])
    assert result['reason'] == '相差超过5个自然日'
    assert '相差 7 个自然日' in result['match_details'][-1]


def test_avoids_reusing_old_name_details_after_manual_link(monkeypatch):
    row = payment('没有这个客户')
    plan = registered(method='赵震锋中行', amount='230.00')
    automatic = resolve(row, plans=[plan])
    assert automatic['match_details'][0] == '客户名：未匹配'
    monkeypatch.setattr(incoming, 'client_directory', lambda db: {})
    monkeypatch.setattr(incoming, 'candidates', lambda *a, **kw: [])
    monkeypatch.setattr(bank, 'payment_plans', lambda db, units: [plan])
    selected = bank.confirm_registration(None, None, dict(row, **automatic), [], plan['unit']['key'],
                                         automatic['registered_link']['signature'], '', quick=True)
    assert selected['resolution'] == '人工核对'
    assert selected['match_details'][0] == '客户名：未匹配'
    assert '人工关联' in selected['match_details'][2]
    assert not selected['reason']
