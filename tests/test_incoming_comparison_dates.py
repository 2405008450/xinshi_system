from datetime import date

import pytest

from incoming_comparison_dates import ranked_details, project_date, timing


def test_discussion_prefers_same_day_without_clock_before_cross_day():
    from incoming_thread_ranking import discussion_tabs, top_units
    from incoming_comparison_dates import proof_recommendation_key
    row = dict(account='lulu', at='2026-12-28T20:38:41+08:00', amount='280.00')
    def candidate(key, method='LULU微信', **proof):
        return dict(key=key, payment_id=key, method=method, amount='280.00',
                    proof=dict(amount='280.00', **proof))
    cross = candidate('TP-261229-018', '店铺公司微信', mode='A', kind='late', cross_day=True, gap=86272)
    same = candidate('TP-261228-025', group='proof_review', gap=None)
    same['start_date'] = '2026-12-28'
    late = candidate('late', mode='A', kind='late', gap=301)
    close = candidate('close', mode='A', kind='match', gap=300)
    wrong = candidate('wrong', '店铺公司微信', mode='A', kind='match', gap=1)
    missing = candidate('missing', mode='B', kind='match', gap=1)
    details = dict(exact=[], near=[], payments=[same], proof_clock=[cross], currency='CNY')
    assert list(top_units(discussion_tabs(row, details))) == [same, cross]
    items = [missing, cross, late, same, wrong, close]
    assert sorted(items, key=lambda i:proof_recommendation_key(row, date(2026,12,28), i)) == items[::-1]
    midnight = candidate('midnight', mode='A', kind='late', cross_day=True, gap=2)
    assert proof_recommendation_key(row, date(2026,12,28), midnight)[0] == 4


@pytest.mark.parametrize('created,rule', [
    ('2026-12-09', 'F'), ('2026-12-10', 'D'), ('2026-12-11','D'),
    ('2026-12-13', 'D'), ('2026-12-14','C'), ('2026-12-14T15:59:59Z','C'),
    ('2026-12-14T16:00:00Z','E'), ('2026-12-16', None), (None, None)])
def test_business_window(created,rule):
    assert project_date(date(2026,12,14),created)[0] == rule


def test_saved_comparison_reclassifies_dates_without_changing_snapshot():
    from types import SimpleNamespace
    from incoming_comparisons import read_details
    row = dict(account='alipay', at='2026-12-14T09:00:00+08:00', image='demo', line=1,
               comparison_ref='old', amount_comparison={'amount':'300'})
    exact = [dict(key=str(day), created=f'2026-12-{day:02d}', rule=old)
             for day, old in [(14,'C'), (11,'C'), (15,'D'), (9,'E')]]
    details = dict(exact=exact, payments=[], projects=[], near=[], names={})
    receipt = SimpleNamespace(results={'_comparison_details':{'demo:1':dict(ref='old',details=details)}})
    result = read_details(None,None,receipt,row)
    assert result['saved'] and [i['rule'] for i in result['ranked']] == list('CDEF')
    assert [i['rule'] for i in exact] == list('CCDE')


@pytest.mark.parametrize('account',['gz_gf','sh_gf','sz_pa_web','sz_pa_mobile'])
def test_company_payment_dates(account):
    def entry(start, end=None):
        return dict(key='1',start_date=start,end_date=end or start,method='广州公司公账')
    payments=[entry('2026-12-03'),entry('2026-12-04'),entry('2026-12-07','2026-12-10'),
              entry('2026-12-08','2026-12-10')]
    result=ranked_details(dict(account=account,at='2026-12-08T18:00:00Z'),dict(payments=payments,exact=[],projects=[]))
    item,=result['ranked']
    assert item['rule']=='A' and item['method_same']==(account=='gz_gf')
    assert [p['distance'] for p in item['registrations']]==[0,1,10,None]
    assert '0.5 天' in item['registrations'][1]['date_hint']
    assert timing(date(2026,12,9),'2026-12-10','2026-12-11',True)[0] is None


@pytest.mark.parametrize('account,method,other',[('alipay','公司（赵震锋）支付宝','LULU微信'),
                                              ('lulu','LULU微信','公司（赵震锋）支付宝')])
def test_wallet_dates_and_payment_only(account,method,other):
    row=dict(account=account,at='2026-12-09',payer='甲',amount='300')
    unit=dict(key='1',created='2026-12-10',schedule_dates=[dict(label='付款计划',date='2026-12-14')])
    plan=dict(key='2',schedule_dates=[dict(label='付款计划',start='2026-12-08',end='2026-12-10')])
    payment=dict(key='1',method=method,start_date='2026-12-05',end_date='2026-12-05')
    ranked=ranked_details(row,dict(exact=[unit,plan],payments=[payment,dict(payment,key='3',method=other)],
        projects=[],currency='CNY'))['ranked']
    assert [item['rule'] for item in ranked]==['A','B','A']
    assert ranked[0]['method_same'] and not ranked[2]['method_same']
    assert ranked[2]['registration_only'] and ranked[1]['distance']==0


@pytest.mark.parametrize('account,method',[('shop','店铺公司微信'),('zzf_icbc','赵震锋工行')])
def test_amount_and_date_without_payer(account,method):
    from incoming_receivable_hints import compare_amount
    row=dict(account=account,at='2026-12-09',amount='300')
    unit=dict(key='shop1',client='a',amount='300',received='0',remaining='300',
              created='2026-12-08T09:00:00+08:00',date='2026-12-08')
    payment=dict(unit=unit,payment_id='p',currency='CNY',amount='300',method=method,
                 start_date='2026-12-09',end_date='2026-12-09',is_range=False)
    details={}
    report=compare_amount(None,None,row,dict(units=[unit],plans=[payment]),details=details)
    assert report['rank_counts']==dict(exact=1,eligible=1,combined_date=0,combined=0)
    assert not details['projects'] and not details['names']
    item, = ranked_details(row,details)['ranked']
    assert item['rule']=='A' and item['method_same']
@pytest.mark.parametrize('tabs,chosen',[
    (['a','ab','c','d'],'abc'), (['','a','',''],'a'), (['','ab','',''],'ab'),
    (['','','',''],''), (['a','b','c','d'],'abc'),
])
def test_thread_selection_preserves_tab_order_and_distinct_people(tabs,chosen):
    from incoming_thread_ranking import choose_people,top_units
    staff={key:key for key in 'abcdefghij'}
    units=top_units([[dict(key=k,primary_ids=[k]) for k in tab] for tab in tabs])
    selected,scope=choose_people(units,staff)
    assert ''.join(selected)==chosen and scope=='top3'


def test_top_three_shared_managers_do_not_expand_to_fourth_project():
    from incoming_thread_ranking import choose_people,top_units
    staff={k:k for k in 'abcd'}
    for choices, expected in [('ab a c d','bac'), ('a a c d','ac'), ('ab bc c d','abc')]:
        units=top_units([[dict(key=str(i),primary_ids=list(ids)) for i,ids in enumerate(choices.split())]])
        assert ''.join(choose_people(units,staff)[0])==expected


def test_payment_states_are_per_registration_and_skip_removed_links(monkeypatch):
    import incoming_payments
    from incoming_comparisons import payment_review_states
    rows = [dict(target={'key':'k'}, registered_link={'payment_id':str(i)}, **fields)
            for i, fields in enumerate([{}, {'reviewer':'核对人'}, {'reason':'存疑'},
                                        {'excluded':True}, {'archived_override':True}])]
    monkeypatch.setattr(incoming_payments, '_translation_entries', lambda *args: enumerate(rows))
    details = dict(projects=[], payments=[dict(key='k', payment_id=str(i)) for i in range(6)])
    payment_review_states(object(), details)
    assert [p['review_status'] for p in details['payments']] == [
        '系统已成功核对','人工已核对','已系统自动匹配但存疑', *['已人工登记付款（待流水进账核对）']*3]


def test_review_source_identifies_transaction_without_disclosing_other_images(monkeypatch):
    import incoming_payments
    from incoming_comparisons import payment_review_states
    entry = dict(target={'key':'k'}, registered_link={'payment_id':'p'}, image='img', line=7, account='lulu')
    monkeypatch.setattr(incoming_payments, '_translation_entries', lambda *args: enumerate([entry]))
    for line, assigned in [('7', False), ('8', True)]:
        details = dict(payments=[dict(key='k', payment_id='p')], projects=[], near=[dict(key='k')])
        payment_review_states(object(), details, dict(image='img', line=line), assigned=assigned)
        for candidate in details['payments'] + details['near']:
            source, = candidate['review_links']
            assert source['same'] == (line == '7')
            assert ('image' in source) == (not assigned)

def test_saved_ocr_date_only_is_read_only_across_accounts():
    from incoming_comparisons import read_details
    from incoming_comparison_dates import comparison_day
    from icbc_matching import COMPANY,PERSONAL
    from types import SimpleNamespace
    payment=dict(key='p',start_date='2026-12-28',method='LULU微信',proof=dict(group='proof_review',amount='120.00'))
    snapshot=dict(ref='v',details=dict(exact=[],near=[],projects=[],payments=[payment],currency='CNY'))
    receipt=SimpleNamespace(results={'_comparison_details':{'img:20':snapshot}})
    for account in {**COMPANY,**PERSONAL}:
        row=dict(account=account,at=None,ocr_time_text='2026-12-28',processed_at='2027-01-02T17:13:38+08:00',
                 amount='120.00',comparison_ref='v',image='img',line=20,amount_comparison={'amount':'120.00'})
        data=read_details(None,None,receipt,row)
        assert data['comparison_day']=='2026-12-28'
        assert data['payments'][0]['date_status']=='same_day'
        assert data['payments'][0]['proof_rank'][0]==2
        assert data['ranked'][0]['rule']=='A'
        assert row['at'] is None and 'date_status' not in payment
    for raw in ['2026-02-30','2026-12-28 / 2026-12-29','2027-01-03','14:15']:
        assert comparison_day(dict(row,ocr_time_text=raw)) is None
