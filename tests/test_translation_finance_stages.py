"""笔译主表分段加载与一次性读取的筛选和金额应相同，仅使用隔离数据库。"""
from inspect import signature

import pytest
from fastapi.params import Param
from sqlalchemy import event

from tests.test_chat_participant_access import environment
from tests.test_finance_loading_capacity import orders
from tests.test_customer_statements import context, project
from tests.test_translation_payment_filters import independent, paid
from translation_document_requirements import TranslationProjectDocuments, save
import translation_customer_finance as finance


def read_page(db, owner, stage=None, **filters):
    args = {key: (p.default.default if isinstance(p.default, Param) else p.default)
            for key, p in signature(finance.page).parameters.items()}
    args.update(db=db, user=owner, include_payment_status=True, load_stage=stage)
    args.update(filters)
    return finance.page(**args)


def test_overview_only_selects_visible_roots(environment):
    db, (owner, *_) = environment
    orders(db, owner)
    queries = []

    def record(_conn, _cursor, statement, *_):
        queries.append(statement)

    event.listen(db.bind, 'before_cursor_execute', record)
    try:
        result = read_page(db, owner, 'overview', skip=2, limit=4, sort='client_short_name_desc')
    finally:
        event.remove(db.bind, 'before_cursor_execute', record)
    assert len(queries) == 1
    assert 'count(' not in queries[0].lower()
    assert 'total' not in result and len(result['items']) == 4
    assert all('children' not in row and 'payment_status' not in row for row in result['items'])
    details = read_page(db, owner, 'details', skip=2, limit=4, sort='client_short_name_desc')
    assert details['total'] == 12
    assert result['items'] == [{k: row[k] for k in result['items'][0]} for row in details['items']]
    assert all(row['has_children'] and not row['children'] and row['child_order_count'] == 3
               for row in details['items'])


def test_details_skip_subtotals_and_duplicate_count(environment, monkeypatch):
    db, (owner, *_) = environment
    orders(db, owner)
    def unexpected(*args, **kwargs):
        pytest.fail('折叠的客户小计和分页重复计数不应执行')
    monkeypatch.setattr(finance, 'client_subtotals', unexpected)
    monkeypatch.setattr(finance, 'subtotal_nodes', unexpected)
    monkeypatch.setattr(finance.crud, 'count_translation_projects', unexpected)
    assert read_page(db, owner, 'details')['total'] == 12
    assert read_page(db, owner, 'details', keyword='没有这个项目')['total'] == 0
    expanded = read_page(db, owner, 'details', paginate_children=True, count_parent_orders=True)
    assert expanded['items'][0]['children']


def test_only_same_period_and_settlement_group_are_hydrated(context):
    _, db, clients, _, owner = context
    first, peer, other_period, standalone = (project(db,clients[0],number,fixed=True)
                                             for number in ('A','B','C','D'))
    independent(db,owner,standalone)
    for root in (first,peer,other_period):
        save(db,root,payment_method='monthly',actor_id=owner.id)
    doc = db.get(TranslationProjectDocuments, other_period.id)
    doc.quotation_data = {**doc.quotation_data, '_billing_period': {'month':'2026-11', 'number':2}}
    db.commit()
    paid(db,owner,first,[],option='full')
    db.info.clear()
    db.expunge_all()
    loaded = set()
    def collect(_session, obj):
        if isinstance(obj, finance.TranslationProject):
            loaded.add(obj.id)
    event.listen(db, 'loaded_as_persistent', collect)
    try:
        result=read_page(db,owner,'details',keyword=peer.order_no,limit=1)
    finally:
        event.remove(db, 'loaded_as_persistent', collect)
    assert result['total']==1 and result['items'][0]['payment_status']=='full'
    assert loaded=={first.id,peer.id}


@pytest.mark.parametrize('filters', [
    {}, {'keyword':'测试项目'}, {'payment_status':'unpaid'},
    {'client_order_count':'multiple'}, {'paginate_children':True, 'count_parent_orders':True},
])
def test_each_stage_preserves_filter_scope(environment, filters):
    db, (owner, *_) = environment
    orders(db, owner)
    reference = read_page(db, owner, **filters)
    db.info.clear()
    db.expunge_all()
    preview = read_page(db, owner, 'overview', **filters)
    details = read_page(db, owner, 'details', **filters)
    db.info.clear()
    db.expunge_all()
    totals = read_page(db, owner, 'subtotals', **filters)
    if preview['overview_supported']:
        assert [row['id'] for row in preview['items']] == [row['id'] for row in details['items']]
    else:
        assert not preview['items']
    assert totals == {'client_subtotals': reference['client_subtotals']}
    assert details['total'] == reference['total']
    assert not details['client_subtotals']
    fields = ('id', 'payment_status', 'billing_totals', 'incomplete', 'missing_child_orders')
    assert [[row.get(k) for k in fields] for row in details['items']] == [
        [row.get(k) for k in fields] for row in reference['items']]
