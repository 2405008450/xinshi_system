"""展示位数只按参与金额的客户及项目类型选择，排序和统计仍用原值。"""
from datetime import date

from translation_revenue import project_type_totals, report


def entry(client, module, amount='357.75', *, currency='CNY', month=11):
    return dict(
        key=client or 'unknown', client_id=client, client_name=client or '未登记', client_short_name=client or '-',
        module=module, day=date(2026, month, 1), billing_totals={currency: amount},
        totals_incl_tax={currency: amount}, totals_excl_tax={},
    )


def test_scope_tracks_currency_filter_and_period_without_extra_cohort_rows():
    entries = [
        entry('A', 'translation'), entry('A', 'recruitment', currency='USD'),
        entry('B', 'annotation', '357.76'), entry('C', 'interpretation', month=10),
    ]
    result = report(entries, 'month', date(2026, 11, 1), keyword='A', focus_client='A')
    assert result['overall']['amount'] == '715.51'
    assert result['overall']['client_id'] is None
    assert result['overall']['amount_modules'] == ['annotation', 'translation']
    assert result['overall']['mom']['client_id'] == 'C'
    assert result['overall']['mom']['amount_modules'] == ['interpretation']
    assert result['filtered_amount_scope'] == {'client_id': 'A', 'amount_modules': ['translation']}
    assert result['timeline'][-1]['amount_modules'] == ['translation']
    assert result['timeline'][-1]['client_id'] == 'A'
    assert result['items'][0]['amount_modules'] == ['translation']
    assert result['items'][0]['rank'] == 2
    assert result['items'][0]['amount'] == '357.75'
    usd = report(entries, 'month', date(2026, 11, 1), currency='USD', include_ranking=False)
    assert usd['overall']['client_id'] == 'A'
    assert usd['overall']['amount_modules'] == ['recruitment']


def test_scope_keeps_mixed_modules_but_never_inherits_an_unrelated_client():
    entries = [entry('A', 'translation'), entry('A', 'annotation'), entry(None, 'annotation', '0.00')]
    result = report(entries, 'month', date(2026, 11, 1))
    assert result['overall']['client_id'] is None
    assert result['items'][0]['amount_modules'] == ['annotation', 'translation']
    assert result['items'][0]['client_id'] == 'A'
    totals = project_type_totals(entries, date(2026, 11, 1), date(2026, 12, 1), 'CNY', {})
    clients = {row['module']: row.get('client_id') for row in totals}
    assert clients['translation'] == 'A'
    assert clients['annotation'] is None
