"""人工核对按多个关键词搜索原始台账，只使用内存 SQLite。"""
from decimal import Decimal

from sqlalchemy import event

from incoming_search import search_units
from tests.test_chat_participant_access import environment
from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid
from translation_document_requirements import save


def amounts(row):
    return {(a['label'], a['value'], a['currency']) for a in row['matchedAmounts']}


def test_search_payments_and_names_without_writing(context):
    _, db, clients, _, actor = context
    first, second = [project(db, clients[0], str(i), fixed=bool(i)) for i in range(2)]
    clients[0].client_name = '对账　客户0'
    clients[0].client_short_name = 'Mi X%_[甲]'
    first.project_name = '英文 文件.docx'
    first.customer_order_no = 'CUSTOMER-999'
    independent(db, actor, first, second)
    paid(db, actor, first, [dict(stage_type='deposit', planned_amount='24.33', actual_amount='19.15'),
                            dict(stage_type='mid', planned_amount='32.88', actual_amount='31.25')])
    paid(db, actor, second, [], 'full')
    queries = []

    def capture(conn, cursor, sql, *args):
        queries.append(sql)

    event.listen(db.get_bind(), 'before_cursor_execute', capture)
    try:
        rows = search_units(db, actor, 'mix%_[甲]  对账客户0 tp-', amount='73.00', at='2026-11-20T09:00:00+08:00')
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', capture)
    assert len([q for q in queries if 'JOIN finance_payment ON' in q and 'planned_amount' in q]) == 1
    assert not any(q.strip().upper().startswith(('UPDATE ', 'INSERT ', 'DELETE ')) for q in queries)
    partial, full = rows
    assert partial['paid'] and not partial['full'] and full['full']
    assert full['projects'][0]['id'] == str(second.id)
    assert partial['clientName'] == clients[0].client_name and partial['clientShortName'] == 'Mi X%_[甲]'
    assert {('含税总价','130.80','CNY'), ('不含税总价','123.40','CNY'),
            ('实收金额','50.40','CNY'), ('未收金额','73.00','CNY'), ('收款差额','-73.00','CNY'),
            ('第1次进度款 · 预定付款金额','32.88','CNY'), ('定金 · 实际付款金额','19.15','CNY'),
            ('不含税总价－已付定金','104.25','CNY')} <= amounts(partial)
    match, = search_units(db, actor, '英文文件.DocX　customer-999 32.88  -73.00')
    assert match['projects'] == [dict(id=str(first.id), module='translation', label=first.order_no, name=first.project_name)]
    assert match['matchedAmounts'][0]['value'] in {'32.88', '-73.00'}
    assert search_units(db, actor, 'MiX_[甲]') == []
    # 100 和 106 是这条明细的不含税、含税单价，不能命中金额。
    assert search_units(db, actor, '英文 100.00') == []
    assert search_units(db, actor, '英文 106.00') == []
    assert search_units(db, actor, '  ') == []


def test_all_members_and_merged_identifier_search(context):
    _, db, clients, _, actor = context
    first, second = [project(db, clients[0], str(i), fixed=bool(i)) for i in range(2)]
    first.project_name, second.project_name = '第一项目', '第二项目'
    for order in (first, second):
        save(db, order, payment_method='monthly', actor_id=actor.id)
    db.commit()
    unit, = search_units(db, actor, '第二项目 123.40 623.40')
    assert {p['id'] for p in unit['projects']} == {str(first.id), str(second.id)}
    assert ('费用汇总', '623.40', 'CNY') in amounts(unit)
    assert ('含税总价','660.80','CNY') in amounts(unit)
    assert search_units(db, actor, '多单合并202611-01')[0]['key'] == unit['key']


def test_foreign_currency_and_amount_format(context):
    _, db, clients, _, actor = context
    order = project(db, clients[1], '009', fixed=True, currency='USD')
    order.customer_charge_items[0].total_excl_tax = Decimal('1234.50')
    independent(db, actor, order)
    row, = search_units(db, actor, '客户1 USD ￥１， ２３４． ５０００', currency='USD')
    assert ('不含税总价', '1234.50', 'USD') in amounts(row)
    assert not any(a['currency']=='CNY' for a in row['matchedAmounts'])


def test_oral_subclient_merges_and_names(environment, monkeypatch):
    from tests.test_interpretation_settlement_settings import seed
    db, actor, client, children, projects = seed(environment, monkeypatch)
    children[0].client_short_name = '部门A'
    db.commit()
    results = search_units(db, actor, '部门A 分支0 隔离项目0 IP-261127-000')
    row, = results
    assert row['clientName'] == client.client_name and row['module'] == 'interpretation'
    assert {p['id'] for p in row['projects']} == {str(p.id) for p in projects[:2]}
    assert ('费用汇总', '200.00', 'CNY') in amounts(row)


def test_annotation_and_recruitment_discounts_and_adjustments(environment, monkeypatch):
    import business_finance as finance
    from tests.test_business_finance_workspace import seed
    db, (actor, *_) = environment
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)
    _, annotation, recruitment = seed(db)
    recruitment.order_no = 'HP-261101-901'
    for module, order in [('annotation', annotation), ('recruitment', recruitment)]:
        payload = finance.record(db, module, order.id).payload
        if module == 'recruitment':
            payload['salary_pricing'] = False
        payload['rates'][0].update(quantity='10', amount='51.25')
        payload['settlement'].update(payment_method='individual', billing_month='2026-11', tax_basis='incl_tax')
        payload['settlement_adjustments'] = [dict(currency='CNY', incl_discount=80, incl_amount='402.33')]
        finance.append(db, module, order, payload, actor)
    db.commit()
    rows = search_units(db, actor, '财务测试 512.50 410.00 402.33')
    assert {r['module'] for r in rows} == {'annotation','recruitment'}
    for row in rows:
        assert {('含税原价','512.50','CNY'),('含税折后金额','410.00','CNY'),
                ('含税手工调整后金额','402.33','CNY')} <= amounts(row)
    assert search_units(db, actor, '验收 51.25') == []
    assert search_units(db, actor, '工程师')[0]['module'] == 'recruitment'


def test_special_statement_uses_actual_and_original(setup):
    http, db, _, _, actor, _, order = setup
    save(db, order, payment_method='special', statement_required=True, actor_id=actor.id)
    db.commit()
    result = http.post('/translation-statement-workspaces/import', json=dict(
        project_id=str(order.id), months=['2026-11'], revision=0, confirmed=True, settlement_scope='special'))
    assert result.status_code == 200, result.text
    row, = search_units(db, actor, order.order_no)
    assert row['special']
    assert {'费用汇总', '实际结算金额', '结算差额'} <= {label for label, *_ in amounts(row)}
