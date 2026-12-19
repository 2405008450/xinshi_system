"""核对结果必须按原户名和实际核对分支解释，查看记录不重新入账。"""
from copy import deepcopy

import pytest

import finance_payment_screenshots as screens
import incoming_payments as incoming
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_incoming_english_names import ledger, web
from tests.test_incoming_subclients import clients, receive


@pytest.mark.parametrize('account', ['gz_gf', 'sh_gf', 'sz_pa_web', 'sz_pa_mobile'])
def test_company_details_cover_time_amount_and_existing_payments(ledger, account):
    db, actor, roots, order = ledger
    row = dict(next(incoming.parse(web(roots[0].client_name))), account=account)
    result = incoming.resolve(db, actor, row, [], {})
    assert result['target']['roots'] == [str(order.id)]
    details = result['match_details']
    assert details[0] == '客户名：已匹配' and '全称匹配母客户' in details[1]
    assert '符合时间条件' in details[2] and '500.00' in details[3] and '此前没有付款记录' in details[4]
    other = incoming.resolve(db, actor, dict(row, amount='42.00'), [], {})
    assert other['reason'] == incoming.NO_AMOUNT_MATCH
    assert '未匹配应收金额' in other['match_details'][-1]
    early = incoming.resolve(db, actor, dict(row, at='2020-01-01T12:00:00+08:00'), [], {})
    assert '未继续比对' in early['match_details'][-1]
    missing = incoming.resolve(db, actor, dict(row, payer='未知测试机构名称'), [], {})
    assert missing['match_details'][0] == '客户名：未匹配'
    assert '未按户名' in missing['match_details'][-1]


def test_payer_basis_distinguishes_alias_prefix_duplicate_and_second_level(clients):
    db, actor, root, child, sibling, second = clients
    child.client_name = '南方演示核对测试甲公司'
    db.commit()
    directory = incoming.client_directory(db)
    detail = incoming.payer_match_details(directory, 'North branch LTD')
    assert '英文全称' in detail[1] and '一级子客户' in detail[1]
    detail = incoming.payer_match_details(directory, '南方演示核对测试…')
    assert detail[0] == '客户名：已匹配' and '前 8 个汉字' in detail[1]
    detail = incoming.payer_match_details(directory, second.client_name)
    assert '二级子客户' in detail[1] and '人工' in detail[1]
    sibling.client_name = '南方演示核对测试乙公司'
    db.commit()
    detail = incoming.payer_match_details(incoming.client_directory(db), '南方演示核对测试…')
    assert detail[0] == '客户名：需人工核实' and '2 个客户档案' in detail[1]


def test_no_project_and_unmatched_are_distinct_and_preserved(clients):
    db, actor, root, *_ = clients
    _, row, receipt, image = receive(db, actor, root.client_name)
    assert row['match_details'][0] == '客户名：已匹配'
    assert row['reason'] == incoming.NO_PROJECTS and '项目' in row['match_details'][2]
    removed = incoming.review(db, actor, receipt, image, 2, None, '', action='exclude')
    assert removed['history'][-1]['match_details'] == row['match_details']
    assert removed['match_details'][0] == '客户名：未重新核对'


def test_old_bank_warning_uses_raw_payer_and_current_directory_once(monkeypatch):
    source = dict(account='zzf_boc', reason='赵震锋中行 CNY 没有同金额的付款登记',
                  amount='120.00', currency='CNY', fingerprint='demo', match_name='模拟客户')
    rows = [dict(source, payer=p) for p in ('模拟客户', '陌生户名', '模拟客户')]
    prior = deepcopy(rows)
    directory = incoming.ClientDirectory([('abc', '模拟客户', '')])
    calls = []
    monkeypatch.setattr(incoming, 'client_directory', lambda db: calls.append(1) or directory)
    monkeypatch.setattr(incoming, 'records', lambda db: rows)
    monkeypatch.setattr(incoming, 'resolve', lambda *args: pytest.fail('查询不应触发核对'))
    shown = incoming.incoming_display_rows(None)
    assert len(calls) == 1 and prior == rows
    assert shown[0]['match_details'][0] == '客户名：已匹配（当前档案）'
    assert shown[1]['match_details'][0] == '客户名：未匹配（当前档案）'
    for row in shown:
        assert screens._summary_status(row) == '需人工核对'
        assert '金额未匹配' in row['match_details'][-1] and 'target' not in row
