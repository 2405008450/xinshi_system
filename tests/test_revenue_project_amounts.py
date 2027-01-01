"""普通结算累计主表项目金额，特殊结算取有效单据；隔离数据库。"""
from uuid import uuid4
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
import translation_revenue as revenue


def test_all_projects_with_null_settlement(context):
    from interpretation_models import InterpretationProject
    from interpretation_customer_finance import InterpretationCustomerFinance
    http, db, clients, _, _ = context
    http.app.include_router(revenue.router)
    row = InterpretationProject(id=uuid4(), order_no='IP-261128-001', project_name='无结算设置', client_id=clients[0].id)
    db.add(row)
    db.flush()
    db.add(InterpretationCustomerFinance(project_id=row.id, revision=1, payload={
        'settlement':None, 'rates':[dict(direction='测试',currency='CNY',unit='项',amount='80',quantity=2,
                                        tax_prices={'total_excl_tax':'160','total_incl_tax':'160'})]}))
    db.commit()
    response = http.get('/translation-revenue',params=dict(anchor='2026-11-28',period='month',
        project_type='all',currency='ALL',include_ranking=False,include_tax=False,
        include_trend=False,include_customer_charts=False,include_amount_charts=False))
    assert response.status_code == 200, response.text
    result = response.json()
    cny = next(report for report in result['currency_reports'] if report['currency']=='CNY')
    assert cny['overall']['amount']=='160.00'
    assert result['summary_report']['overall']['amount']=='160.00'


def test_all_types_exclude_unsettled_special_amounts(context, monkeypatch):
    from models import SubClient
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    from development_models import DevelopmentProject
    import interpretation_customer_finance as oral
    import business_finance as business
    import translation_document_requirements as documents
    http, db, clients, _, actor = context
    http.app.include_router(revenue.router)
    child = SubClient(id=uuid4(), parent_client_id=clients[0].id, sub_client_code='REV-SUB',
                      client_name='营收子客户', client_short_name='营收子客户')
    db.add(child)
    db.flush()
    modes = ['individual', 'monthly', 'sub_client', 'special']
    models = {'interpretation': InterpretationProject, 'annotation': AnnotationProject, 'recruitment': RecruitmentProject, 'development': DevelopmentProject}
    for module in revenue.PROJECT_TYPES:
        for index, mode in enumerate(modes):
            if module == 'translation':
                row = project(db, clients[0], 'AMOUNT-'+str(index), fixed=True)
                row.sub_client_id = child.id
                documents.save(db, row, payment_method=mode, actor_id=actor.id)
            else:
                row = models[module](id=uuid4(), order_no=f'{dict(interpretation="IP",annotation="AP",recruitment="HP",development="DP")[module]}-261110-{index+1:03}',
                                     project_name='仅汇总项目金额', client_id=clients[0].id, sub_client_id=child.id)
                if module == 'annotation': row.project_types = ['text']
                db.add(row)
                db.flush()
                payload = dict(rates=[dict(direction='已登记总价但未填单价工作量', currency='CNY', unit='项',
                                          amount=None, quantity=None, tax_prices={'total_excl_tax':'100', 'total_incl_tax':'106'})],
                               settlement=dict(payment_method=mode, tax_basis='excl_tax', pricing_mode='time'),
                               _settlement_mode_explicit=True, salary_pricing=False)
                if module == 'interpretation':
                    db.add(oral.InterpretationCustomerFinance(project_id=row.id, revision=1, payload=payload))
                else:
                    business.append(db, module, row, payload, actor)
    db.commit()
    def unexpected(*args, **kwargs):
        raise AssertionError('营收不应检查单价、工作量、缺失子订单或读取单内金额')
    monkeypatch.setattr(revenue, 'translation_missing_orders', unexpected)
    monkeypatch.setattr(revenue, 'translation_tax_incomplete', unexpected)
    monkeypatch.setattr(revenue.finance, 'missing_child_order_fields', unexpected)
    monkeypatch.setattr(oral, 'incomplete_tax_basis', unexpected)
    monkeypatch.setattr('interpretation_statement_workspace.rendered', unexpected)
    base = dict(anchor='2026-11-15', client_id=str(clients[0].id), include_trend=False,
                include_ranking=True, include_tax=False, include_customer_charts=False, include_amount_charts=False)
    amounts = dict(translation='1500.00', interpretation='300.00', annotation='300.00', recruitment='300.00', development='300.00', all='2700.00')
    for module, expected in amounts.items():
        response = http.get('/translation-revenue', params={**base, 'project_type':module,
                            'client_basis':'{"'+str(clients[0].id)+'":"incl"}'})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['overall']['amount'] == expected, (module, result)
        assert result['overall']['missing'] == (5 if module=='all' else 1)
    assert 'revenue_project_amount_cache' not in db.info
    assert 'revenue_annotation_hierarchy' not in db.info
    assert not db.new and not db.dirty and not db.deleted


def test_annotation_amount_only_matches_main_table_with_children_and_adjustments(environment):
    from copy import deepcopy
    from annotation_models import AnnotationProject
    from tests.test_business_finance_workspace import seed
    import business_finance as finance
    db, users = environment
    client, parent, _ = seed(db)
    child = AnnotationProject(id=uuid4(), order_no='AP-261110-999', project_name='金额子单',
                              client_id=client.id, parent_project_id=parent.id,
                              child_sequence_no=1, project_types=['text'])
    db.add(child)
    db.flush()
    for entity in (parent, child):
        payload = deepcopy(finance.record(db, 'annotation', entity.id).payload)
        payload['rates'] = [dict(direction='中英', currency='CNY', unit='条', amount='10', quantity='3',
                                tax_prices={'unit_price_excl_tax':'10','unit_price_incl_tax':'12'})]
        payload['settlement']['tax_basis'] = 'excl_tax'
        if entity is parent:
            payload['settlement_adjustments'] = [{'currency':'CNY','excl_amount':25}]
        finance.append(db, 'annotation', entity, payload, users[0])
    db.commit()
    normal = finance.context(db, 'annotation', parent)
    light = finance.context(db, 'annotation', parent, amounts_only=True)
    for field in ('billing_totals','totals_excl_tax','totals_incl_tax','received_totals'):
        assert light[field] == normal[field]
    assert light['billing_totals'] == {'CNY':'25.00'}
    assert light['children'][0]['billed_by_parent'] is True


def test_translation_charge_metadata_is_preloaded_in_one_query_per_kind(context):
    from sqlalchemy import event
    import translation_customer_finance as finance
    import pricing_scope_metadata as metadata
    _, db, clients, _, _ = context
    projects = [project(db, clients[0], str(index)) for index in range(4)]
    db.info.pop('pricing_scope_metadata_reads', None)
    statements = []
    def capture(_conn, _cursor, statement, parameters, *_):
        if 'FROM pricing_scope_metadata' in statement:
            statements.append(parameters[0])
    connection = db.connection()
    event.listen(connection, 'before_cursor_execute', capture)
    try:
        finance.load_charge_metadata(db, projects)
        assert sorted(statements) == ['translation_charge','translation_price_change']
        for row in projects:
            metadata.read_many(db, 'translation_charge', [charge.id for charge in row.customer_charge_items])
        assert sorted(statements) == ['translation_charge','translation_price_change']
    finally:
        event.remove(connection, 'before_cursor_execute', capture)
