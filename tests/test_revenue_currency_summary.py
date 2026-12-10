from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest
from currency_settings import convert_to_cny
from translation_revenue import converted_revenue_entries, report
from tests.test_translation_revenue import entry
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context


RATES={'CNY':{'rate':'1'},'USD':{'rate':'7.12345678'},'JPY':{'rate':'0.0416'}}


def test_conversion_keeps_precision_and_requires_every_rate():
    assert convert_to_cny({'CNY':'100','USD':'2','JPY':'100'},RATES)==Decimal('118.40691356')
    assert convert_to_cny({'CNY':'0'},{})==0
    with pytest.raises(ValueError,match='ABC'):
        convert_to_cny({'CNY':'100','ABC':'3'},RATES)


def test_summary_counts_mixed_currency_parent_once_and_compares_same_rates():
    current=entry('a','2026-11-01',100)
    current['billing_totals']['USD']='10'
    previous=entry('a','2026-10-01',50,currency='USD')
    original=deepcopy([current,previous])
    converted=converted_revenue_entries(original,{'USD':{'rate':'7'}})
    result=report(converted,'month',date(2026,11,10),'CNY')
    assert result['overall']['amount']=='170.00'
    assert result['overall']['mom']['amount']=='350.00'
    assert result['items'][0]['projects']==1
    assert original==[current,previous]
    assert result['tax_summaries']['excl_tax']['amounts'][0]['total_amount']=='100.00'


def test_summary_endpoint_preserves_original_tabs_and_marks_rate_source(context,monkeypatch):
    from tests.test_customer_statements import project
    import currency_settings
    import translation_revenue as revenue
    http,db,clients,_,_=context
    http.app.include_router(revenue.router)
    project(db,clients[0],'SUM-CNY',month='2026-11',fixed=True,currency='CNY')
    project(db,clients[0],'SUM-USD',month='2026-11',fixed=True,currency='USD')
    monkeypatch.setattr(currency_settings,'snapshot',lambda db:dict(rates={'USD':dict(rate='7',reference_date='2026-12-09',source='人工设置')},revision=2))
    result=http.get('/translation-revenue',params={'currency':'ALL','anchor':'2026-11-15','client_id':str(clients[0].id)}).json()
    assert [r['overall']['amount'] for r in result['currency_reports']]==['500.00','500.00']
    summary=result['summary_report']
    assert summary['overall']['amount']=='4000.00'
    assert summary['overall']['customers']==1
    assert summary['exchange_rates']['rates']['USD']['reference_date']=='2026-12-09'
    assert summary['report_key']=='SUMMARY'
    monkeypatch.setattr(currency_settings,'snapshot',lambda db:dict(rates={},revision=3))
    result=http.get('/translation-revenue',params={'currency':'SUMMARY','anchor':'2026-11-15','client_id':str(clients[0].id)}).json()
    assert 'USD' in result['conversion_error']
