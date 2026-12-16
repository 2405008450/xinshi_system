"""隔离 SQLite 验证子客户项目单价的来源、归属和计价方式。"""
from decimal import Decimal
from uuid import uuid4

import pytest

from annotation_models import AnnotationProject, AnnotationProjectPriceItem
from interpretation_customer_finance import InterpretationCustomerFinance
from interpretation_models import InterpretationProject
from models import Client, SubClient
from project_customer_finance import ProjectCustomerFinanceHistory
from recruitment_models import RecruitmentProject
from sub_client_project_rates import read_project_rates
from tests.test_chat_participant_access import environment


@pytest.fixture
def scope(environment):
    db, _ = environment
    parent = Client(id=uuid4(), client_code='C1', client_name='母客户')
    child = SubClient(id=uuid4(), parent_client_id=parent.id, sub_client_code='C1.001', client_name='甲')
    other = SubClient(id=uuid4(), parent_client_id=parent.id, sub_client_code='C1.002', client_name='乙')
    db.add_all([parent, child, other])
    db.commit()
    return db, parent.id, child.id, other.id


def _ledger(db, project, payload):
    if isinstance(project, InterpretationProject):
        db.add(InterpretationCustomerFinance(project_id=project.id, payload=payload))
    else:
        module = 'annotation' if isinstance(project, AnnotationProject) else 'recruitment'
        db.add(ProjectCustomerFinanceHistory(module=module, project_id=project.id, order_no=project.order_no,
                                             actor_name='测试', before={}, after={'_ledger': payload}))


@pytest.mark.parametrize('module,model', [
    ('interpretation', InterpretationProject), ('annotation', AnnotationProject), ('recruitment', RecruitmentProject),
])
def test_project_and_child_ownership_is_required(scope, module, model):
    db, client_id, child, other = scope
    for index, (owner, sub) in enumerate([(client_id, None), (client_id, other), (uuid4(), child), (None, child)]):
        project = model(id=uuid4(), order_no=f'TEST-{index}', client_id=owner, sub_client_id=sub)
        db.add(project)
        _ledger(db, project, {'rates': [{'direction': '测试', 'unit': '小时', 'currency': 'USD',
                                         'amount': str(index + 1)}]})
    db.commit()
    rows = read_project_rates(db, client_id, child, module)
    assert [(r['order_no'], r['amount'], r['currency']) for r in rows] == [('TEST-3', '4', 'USD')]
    assert read_project_rates(db, uuid4(), child, module) == []
    assert read_project_rates(db, client_id, None, module) == []
    assert not db.dirty and not db.new


def test_interpretation_uses_registered_unit_prices_and_ignores_fixed_totals(scope):
    db, client_id, child, _ = scope
    db.add(InterpretationCustomerFinance(client_id=client_id, payload={'rates': [{'amount': '555'}]}))
    rates = [{'direction': '中文 ↔ 英语', 'unit': '天', 'hours': '8.0000', 'amount': '1200',
              'tax_prices': {'unit_price_excl_tax': '1200', 'unit_price_incl_tax': '1272.000000'}},
             {'tax_prices': {'total_excl_tax': '800'}}, {}]
    for number, mode in enumerate(['time', 'fixed', None]):
        project = InterpretationProject(id=uuid4(), order_no=f'IP-TEST-{number}', project_name='现场口译',
                                        client_id=client_id, sub_client_id=child)
        db.add(project)
        if mode:
            _ledger(db, project, {'settlement': {'pricing_mode': mode}, 'rates': rates})
    db.commit()
    row, = read_project_rates(db, client_id, child, 'interpretation')
    assert row['order_no'] == 'IP-TEST-0' and row['project_name'] == '现场口译'
    assert row['unit'] == '天（8小时）' and row['direction'] == '中文 ↔ 英语'
    assert (row['excl_tax'], row['incl_tax'], row['amount']) == ('1200', '1272', None)


def test_annotation_prefers_ledger_and_does_not_restore_cleared_rates(scope):
    db, client_id, child, _ = scope
    for number in range(3):
        project = AnnotationProject(id=uuid4(), order_no=f'AP-TEST-{number}', client_id=client_id,
                                    sub_client_id=child)
        price = AnnotationProjectPriceItem(id=uuid4(), sequence_no=1, project_type='audio_annotation',
                                           amount=Decimal('0.10'), currency='CNY', unit='元/分钟')
        project.price_items = [price]
        db.add(project)
        if number == 1:
            _ledger(db, project, {'rates': [{'amount': '0.125', 'direction': '英语', 'unit': 'minute',
                                            'project_type': 'audio_annotation'}],
                                  'settlement': {'tax_basis': 'excl_tax'}})
        if number == 2:
            _ledger(db, project, {'rates': []})
    db.commit()
    rows = {r['order_no']: r for r in read_project_rates(db, client_id, child, 'annotation')}
    assert set(rows) == {'AP-TEST-0', 'AP-TEST-1'}
    assert rows['AP-TEST-0']['amount'] == '0.1' and rows['AP-TEST-0']['direction'] == '音频标注'
    assert rows['AP-TEST-0']['unit'] == '分钟'
    assert rows['AP-TEST-1']['excl_tax'] == '0.125' and rows['AP-TEST-1']['unit'] == '分钟'
    assert rows['AP-TEST-1']['direction'] == '音频标注 · 英语'


def test_recruitment_project_and_group_prices_do_not_expose_salary_or_candidates(scope):
    db, client_id, child, _ = scope
    for number, fields in enumerate([
        dict(service_fee_type='fixed', service_fee_amount=2000),
        dict(service_fee_type='annual_salary_rate', service_fee_rate=20),
        dict(service_fee_type='monthly_salary_multiple', service_fee_multiplier=Decimal('1.5')),
        dict(service_fee_type='other'), dict(service_fee_type='fixed', service_fee_amount=7000),
    ]):
        project = RecruitmentProject(id=uuid4(), order_no=f'HP-TEST-{number}', client_id=client_id,
                                     sub_client_id=child, position_title='工程师', **fields)
        db.add(project)
    _ledger(db, project, dict(
        salary_pricing=True, settlement={'tax_basis': 'incl_tax'},
        rates=[dict(salary_group=True, salary_basis='6000', salary_multiplier='0.5', salary_period='monthly',
                    salary_candidate_ids=['个人编号'], amount='999', tax_prices={'unit_price_incl_tax': '888'}),
               dict(salary_group=True, salary_period='annual', salary_multiplier='0.12', currency='USD')],
    ))
    db.commit()
    rows = read_project_rates(db, client_id, child, 'recruitment')
    assert len(rows) == 5 and '个人编号' not in str(rows) and '6000' not in str(rows)
    by_order = {r['order_no']: r for r in rows}
    assert by_order['HP-TEST-0']['amount'] == '2000'
    assert by_order['HP-TEST-1']['pricing'] == '年薪的 20%'
    assert by_order['HP-TEST-2']['pricing'] == '月薪的 1.5 倍'
    assert 'HP-TEST-3' not in by_order
    first, second = [r for r in rows if r['order_no'] == 'HP-TEST-4']
    assert first['pricing'] == '月薪的 0.5 倍' and first['incl_tax'] == '3000'
    assert second['pricing'] == '年薪的 12%' and second['currency'] == 'USD'
    assert second['incl_tax'] is None and second['amount'] is None


def test_registered_recruitment_tax_prices_without_an_old_service_fee(scope):
    db, client_id, child, _ = scope
    project = RecruitmentProject(id=uuid4(), order_no='HP-TAX', sub_client_id=child,
                                 position_title='专员', service_fee_type='other')
    project.tax_prices = {'unit_price_excl_tax': '1000', 'unit_price_incl_tax': '1060'}
    db.add(project)
    db.commit()
    row, = read_project_rates(db, client_id, child, 'recruitment')
    assert (row['excl_tax'], row['incl_tax'], row['amount']) == ('1000', '1060', None)
