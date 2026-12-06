from datetime import date
from tests.test_translation_revenue import entry
from translation_revenue import report,translation_tax_incomplete


def test_revenue_tax_breakdown_uses_same_scope_but_independent_prices_and_zero():
    rows=[entry('a','2026-11-01',100,incl=106),entry('a','2026-11-02',0,incl=50),entry('b','2026-11-01',200,incl=212),entry('a','2026-10-01',999,incl=999)]
    rows[1]['totals_excl_tax']={};rows[1]['incomplete_fields']=['totals_incl_tax']
    rows[1]['totals_incl_tax']['USD']='9'
    result=report(rows,'month',date(2026,11,10),keyword='客户a',include_trend=False)
    assert len(result['tax_orders'])==2
    assert result['tax_summaries']['incl_tax']['amounts'][0]['total_amount']=='156.00'
    assert result['tax_summaries']['incl_tax']['amounts'][0]['average_amount']=='106.00'
    assert result['tax_summaries']['excl_tax']['amounts'][0]['total_amount']=='100.00'
    assert result['items'][0]['amounts_incl_tax'][0]['total_amount']=='156.00'
    assert result['tax_orders'][1]['amounts_excl_tax']=={}
    assert not result['tax_orders'][1]['amount_complete_incl_tax']
    zero=report([entry('z','2026-11-01',0)],'month',date(2026,11,10),include_trend=False)
    assert zero['tax_orders'][0]['amount_complete_incl_tax']
    assert zero['tax_summaries']['incl_tax']['amounts'][0]['total_amount']=='0.00'


def test_revenue_tax_currency_and_rank_filter_do_not_mix():
    rows=[entry('a','2026-11-01',100,incl=106),entry('a','2026-11-02',10,incl=11,currency='USD'),entry('b','2026-11-01',200,incl=212)]
    result=report(rows,'month',date(2026,11,10),currency='CNY',rank_min=1,rank_max=1,include_trend=False)
    assert len(result['tax_orders'])==1 and result['tax_orders'][0]['client_id']=='b'
    assert result['tax_summaries']['incl_tax']['amounts'][0]['total_amount']=='212.00'
    usd=report(rows,'month',date(2026,11,10),currency='USD',include_trend=False)
    assert len(usd['tax_orders'])==1 and usd['tax_summaries']['incl_tax']['amounts'][0]['total_amount']=='11.00'


def test_translation_tax_completeness_separates_child_missing_prices():
    node={'totals_incl_tax':{'CNY':'10'},'totals_excl_tax':{'CNY':'8'},'children':[
        {'totals_incl_tax':{'CNY':'10'},'totals_excl_tax':{'CNY':'8'}},
        {'totals_incl_tax':{'CNY':'0'},'totals_excl_tax':{}}]}
    assert not translation_tax_incomplete(node,'totals_incl_tax')
    assert translation_tax_incomplete(node,'totals_excl_tax')
