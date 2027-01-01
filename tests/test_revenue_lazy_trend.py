from datetime import date
import pytest
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
import translation_revenue as revenue


def test_other_modules_use_one_readonly_session_and_fall_back_when_busy(monkeypatch):
    from types import SimpleNamespace
    from contextlib import contextmanager
    import database

    pool = SimpleNamespace(size=lambda: 5, checkedout=lambda: 1)
    engine = SimpleNamespace(pool=pool, dialect=SimpleNamespace(name='postgresql'))
    primary = SimpleNamespace(get_bind=lambda: engine, new=[], dirty=[], deleted=[],
                              in_nested_transaction=lambda: False)
    events = []
    reader = SimpleNamespace(execute=lambda sql: events.append(str(sql)))

    @contextmanager
    def session():
        try:
            yield reader
        finally:
            events.append('closed')

    def collect(db, module, **filters):
        assert filters['fields'] == {'manager': 'selected'}
        return module, db is reader

    monkeypatch.setattr(database, 'engine', engine)
    monkeypatch.setattr(database, 'SessionLocal', session)
    monkeypatch.setattr(revenue, 'other_entries', collect)
    options = dict(fields={'manager': 'selected'}, payment_status='all', detail_key=None)
    with revenue.other_modules(primary, 'all', **options) as results:
        with revenue.other_modules(primary, 'all', **options) as concurrent:
            assert concurrent() == [(m, False) for m in revenue.PROJECT_TYPES[1:]]
    assert results() == [(m, True) for m in revenue.PROJECT_TYPES[1:]]
    pool.checkedout = lambda: 4
    with revenue.other_modules(primary, 'all', **options) as busy:
        assert busy() == [(m, False) for m in revenue.PROJECT_TYPES[1:]]
    assert events == ['SET TRANSACTION READ ONLY', 'closed']


def test_ranking_preserves_money_and_comparisons_without_processing_intermediate_months(context,monkeypatch):
    http,db,clients,_,_=context
    http.app.include_router(revenue.router)
    for month,suffix in [('2026-11','NOW'),('2026-10','PREV'),('2025-11','YEAR'),('2026-07','UNUSED')]:
        project(db,clients[0],suffix,month=month,fixed=True)
    seen=[];original=revenue.finance.tree
    def tree(owner,*args,**kwargs):
        seen.append((owner.order_no,kwargs.get('include_version')))
        return original(owner,*args,**kwargs)
    monkeypatch.setattr(revenue.finance,'tree',tree)
    base={'anchor':'2026-11-15','client_id':str(clients[0].id),'currency':'ALL'}
    fast=http.get('/translation-revenue',params={**base,'include_trend':False})
    assert fast.status_code==200,fast.text
    assert not any('UNUSED' in number for number,_ in seen)
    assert all(version is False for _,version in seen)
    fast=fast.json()['currency_reports'][0]
    assert fast['timeline']==[] and fast['trend_included'] is False
    full=http.get('/translation-revenue',params={**base,'include_trend':True})
    assert full.status_code==200,full.text
    full=full.json()['currency_reports'][0]
    assert len(full['timeline'])==12 and full['trend_included'] is True
    for key in ['overall','items','distribution_rows','filtered_amount','total','amount_shortcuts']:
        assert fast[key]==full[key],key


def test_compact_report_keeps_comparisons_and_original_report_default():
    from tests.test_translation_revenue import entry
    data=[entry('a','2026-11-02','100'),entry('a','2026-10-02','50'),entry('a','2025-11-02','25')]
    fast=revenue.report(data,'month',date(2026,11,15),include_trend=False)
    full=revenue.report(data,'month',date(2026,11,15))
    assert fast['overall']==full['overall'] and fast['items']==full['items']
    assert fast['timeline']==[] and len(full['timeline'])==12


@pytest.mark.parametrize('period',['week','quarter','year','all'])
def test_other_period_rankings_keep_totals_and_comparisons(period):
    from tests.test_translation_revenue import entry
    data=[entry('a','2026-11-02','100'),entry('a','2026-10-02','50'),entry('a','2025-11-02','25')]
    fast=revenue.report(data,period,date(2026,11,15),include_trend=False)
    full=revenue.report(data,period,date(2026,11,15))
    assert fast['overall']==full['overall'] and fast['items']==full['items']


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_modern_finance_context_is_not_calculated_twice(context,monkeypatch,module):
    from types import SimpleNamespace
    from tests.test_project_customer_finance import project as other_project
    import business_finance
    _,db,clients,_,_=context
    row=other_project(db,module,clients[0],'ONCE');row.order_no=('AP' if module=='annotation' else 'HP')+'-261110-001';db.commit()
    monkeypatch.setattr(business_finance,'records',lambda *_:{row.id:SimpleNamespace(revision=1,has_finance_children=False)})
    calls=[]
    def calculate(*args,**kwargs):
        calls.append(True)
        return dict(billed_by_parent=False,amount_currencies=['CNY'],billing_totals={'CNY':'100'},totals_excl_tax={'CNY':'100'},totals_incl_tax={'CNY':'100'})
    monkeypatch.setattr(business_finance,'context',calculate)
    entries,_,_=revenue.other_entries(db,module,clients[0].id,{},date(2026,11,1),date(2026,12,1))
    assert len(calls)==1 and entries[0]['billing_totals']=={'CNY':'100'}


def test_other_modules_skip_unneeded_months_before_price_calculation(context,monkeypatch):
    from tests.test_project_customer_finance import project as other_project
    _,db,clients,_,_=context
    for module,prefix in [('interpretation','IP'),('annotation','AP'),('recruitment','HP')]:
        for index,stamp in enumerate(['261110','261010','251110','260710']):
            row=other_project(db,module,clients[0],module+str(index)) if module!='interpretation' else None
            if row is None:
                from interpretation_models import InterpretationProject
                from uuid import uuid4
                row=InterpretationProject(id=uuid4(),project_name='演示',client_id=clients[0].id)
                db.add(row)
            row.order_no=f'{prefix}-{stamp}-{index:03}'
            row.customer_confirmation_time=None;row.customer_consultation_time=None
        db.commit()
        processed=[];original=revenue.other_amounts
        def amounts(mod,row,record):
            processed.append(row.order_no)
            return original(mod,row,record)
        with monkeypatch.context() as patch:
            patch.setattr(revenue,'other_amounts',amounts)
            entries,_,_=revenue.other_entries(db,module,clients[0].id,{},date(2025,11,1),date(2026,12,1),
                date_windows=[(date(2026,11,1),date(2026,12,1)),(date(2026,10,1),date(2026,11,1)),(date(2025,11,1),date(2025,12,1))])
        assert len(entries)==3
        assert not any('260710' in number for number in processed)


@pytest.mark.parametrize('independent,missing',[(False,False),(False,True),(True,False)])
def test_batch_annotation_tree_matches_original_and_releases_cache(environment,independent,missing):
    from uuid import uuid4
    from sqlalchemy import event
    from annotation_models import AnnotationProject
    from tests.test_business_finance_workspace import seed
    import business_finance as finance
    from business_finance_hierarchy import preload
    db,users=environment;client,parent,_=seed(db)
    children=[AnnotationProject(id=uuid4(),order_no=f'AP-261110-{i+10:03}',project_name=f'child {i}',client_id=client.id,parent_project_id=parent.id,child_sequence_no=i+1,project_types=['text']) for i in range(6)]
    db.add_all(children);db.commit()
    for owner in [parent,*children]:
        payload=finance.record(db,'annotation',owner.id).payload
        payload['rates']=[{'currency':'CNY','unit':'条','quantity':'2','amount':None if missing and owner==children[0] else '10','tax_prices':{}}]
        payload['settlement'].update(payment_method='monthly',tax_basis='legacy',billing_month='2026-11')
        if owner==parent:payload['aggregate_children']=not independent
        finance.append(db,'annotation',owner,payload,users[0])
    db.commit()
    original=[finance.context(db,'annotation',row) for row in [parent,*children]]
    queries=[]
    def query(*args):queries.append(True)
    event.listen(db.bind,'before_cursor_execute',query)
    try:
        with preload(db,[children[0]]) as records:
            assert len(records)==7 # 从子单进入仍加载母单及兄弟单
            before=len(queries)
            batched=[finance.context(db,'annotation',row,stored=records[row.id]) for row in [parent,*children]]
            assert len(queries)==before # 计费递归不再发查询
            assert batched==original
        assert 'revenue_annotation_hierarchy' not in db.info
    finally:event.remove(db.bind,'before_cursor_execute',query)


def test_collapsed_sections_skip_breakdown_and_preserve_totals(monkeypatch):
    from tests.test_translation_revenue import entry
    entries=[entry('a','2026-11-02','100'),entry('a','2026-10-02','50')]
    full=revenue.report(entries,'month',date(2026,11,15),include_trend=False)
    def unexpected(*args,**kwargs):raise AssertionError('collapsed sections must not build tax detail')
    monkeypatch.setattr(revenue,'tax_breakdown',unexpected)
    compact=revenue.report(entries,'month',date(2026,11,15),include_trend=False,include_ranking=False,include_tax=False,include_customer_charts=False,include_amount_charts=False)
    assert compact['overall']==full['overall'] and compact['filtered_amount']==full['filtered_amount']
    assert compact['items']==[] and compact['distribution_rows']==[] and compact['tax_orders']==[] and compact['tax_summaries']=={}
    customers=revenue.report(entries,'month',date(2026,11,15),include_trend=False,include_ranking=True,include_tax=False,include_customer_charts=True,include_amount_charts=False)
    assert len(customers['items'])==1 and customers['tax_orders']==[]


def test_collapsed_endpoint_does_not_load_cohorts(context,monkeypatch):
    http,db,clients,_,_=context
    http.app.include_router(revenue.router)
    project(db,clients[0],'LAZY',month='2026-11',fixed=True)
    def unexpected(*args,**kwargs):raise AssertionError('collapsed sections must not query customer cohort details')
    monkeypatch.setattr('client_cohort.order_records',unexpected)
    response=http.get('/translation-revenue',params={'anchor':'2026-11-15','client_id':str(clients[0].id),'include_trend':False,'include_ranking':False,'include_tax':False,'include_customer_charts':False,'include_amount_charts':False})
    assert response.status_code==200,response.text
    data=response.json()
    assert data['overall']['amount']!='0.00'
    assert data['ranking_included'] is False and data['tax_included'] is False
