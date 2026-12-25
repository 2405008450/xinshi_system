from types import SimpleNamespace

from incoming_comparisons import collect, read_details
from incoming_comparison_dates import ranked_details
from incoming_payments import ClientDirectory, payer_ids, similar_names
from incoming_candidate_pages import similarity


def unit(key, uid, remaining='300', **extra):
    return dict(client=uid, key=key, amount='300', remaining=remaining, received='0',
                date='2026-11-01', clientName=uid, **extra)


def run(payer, clients, units, account='gz_gf'):
    row = dict(account=account, payer=payer, amount='300.00', currency='CNY',
               at='2026-12-09T12:04:45+08:00', image='img', line=1)
    details, report = {}, dict(amount='300',currency='CNY')
    collect(None,row,dict(clients=clients,units=units),report,details,
            [(u,'应收金额') for u in units],[],[])
    return row, report, details, ranked_details(row,details)['projects']


def test_name_threshold_sort_and_isolation():
    clients=ClientDirectory([('a','甲乙丙丁',None),('b','甲乙戊己',None),
                             ('c','甲庚辛壬',None),('d','甲乙丙癸',None)])
    units=[unit('far','b','50'),unit('below','c'),unit('near','b'),
           unit('higher','d','30'),unit('full','a','0',full=True)]
    row,report,details,projects=run('甲乙丙丁',clients,units)
    assert [i['key'] for i in projects]==['full','higher','near','far']
    assert [i['name_score'] for i in projects]==[1,.75,.5,.5]
    assert report['project_count']==4
    assert report['payer_count']==report['combined']==1
    assert details['names']=={'a':'甲乙丙丁'}
    assert all(i['name_manual_only'] and not i['names'] for i in projects[1:])
    assert payer_ids(clients,row['payer'])==['a']
    assert similarity('甲乙丙丁','甲乙戊己') < .8


def test_english_normalization_subclient_and_snapshot(monkeypatch):
    directory=ClientDirectory([('a','母公司',None)])
    directory.add('b','子公司','Alexandra（2）',root='a')
    units=[unit('match','a',subClientId='b'),unit('other','a',subClientId='c')]
    row,report,details,projects=run('O.ALEXANDRA',directory,units)
    item,=projects
    assert item['key']=='match' and item['name_score']==.9
    assert item['name_basis']=='英文姓名主体包含' and item['candidate_name']=='Alexandra（2）'
    assert not payer_ids(directory,row['payer']) and not similar_names(row['payer'],directory)
    assert not details['names'] and report['combined']==0
    assert run('Alex-andra',directory,units)[3][0]['name_score']==1
    receipt=SimpleNamespace(results={'_comparison_details':{'img:1':dict(ref='old',details=dict(details,projects=[]))}})
    row.update(comparison_ref='old',amount_comparison=report)
    assert not read_details(None,None,receipt,row)['projects']
    def live(db,user,row,cache,details):
        details.update(saved)
        return report
    saved=details
    monkeypatch.setattr('incoming_comparisons.compare_amount',live)
    assert read_details(None,None,receipt,row,mode='current')['projects']==projects
    assert not read_details(None,None,receipt,row)['projects']


def test_masks_and_nameless_accounts():
    clients=ClientDirectory([('a','李春',None),('b','李春春',None)])
    units=[unit('a','a'),unit('b','b')]
    assert [i['key'] for i in run('*春',clients,units,'alipay')[3]]==['a']
    assert not run('**',clients,units,'lulu')[3]
    from icbc_matching import ACCOUNT, SHOP
    for account in (ACCOUNT,SHOP):
        assert not run('李春',clients,units,account)[3]


def test_display_only_hints_include_customers_without_projects():
    clients=ClientDirectory([('a','甲乙丙丁','甲乙丙戊'),('b','甲乙己庚',None),('c','甲戊己庚',None)])
    row,report,details,projects=run('甲乙丙壬',clients,[unit('x','a'),unit('y','a')])
    hint=report['customer_hint']
    assert hint['kind']=='similar' and hint['count']==2 and hint['best']['percent']==75
    assert not details['names'] and not similar_names(row['payer'],clients)
    assert len(projects)==2 and all(p['name_manual_only'] for p in projects)
    row,report,_,projects=run('**丙丁',clients,[unit('x','a'),unit('y','a')],'alipay')
    assert report['customer_hint']==dict(kind='masked',count=1)
    assert all(p['name_manual_only'] for p in projects)


def test_short_name_matches_formal_tabs_but_never_books():
    from incoming_payments import resolve, short_name_ids
    from incoming_assignments import review_kind
    from finance_payment_screenshots import _summary_status
    directory = ClientDirectory([('a','深圳甲乙技术有限公司','Example Technology','甲乙','Example')])
    for alias in ('甲乙','EXAMPLE'):
        for account in ('gz_gf','alipay'):
            row,report,details,projects=run(alias,directory,[unit('order','a',created='2026-12-09')],account)
            assert details['exact'][0]['names']==['深圳甲乙技术有限公司']
            assert projects[0]['name_manual_only'] and projects[0]['name_basis']=='客户简称一致'
            result=resolve(None,None,row,[],{'clients':directory})
            assert not result.get('target') and not result.get('registered_link')
            row.update(result,fingerprint='test')
            assert _summary_status(row)=='需人工核对' and review_kind(row)=='客户简称匹配'
    directory.add('b','另一客户',None,aliases=['甲乙'])
    assert short_name_ids(directory,'甲乙')==['a','b']
    assert not short_name_ids(directory,'*乙')
    assert not short_name_ids(directory,'甲')
    directory.add('c','甲乙',None)
    assert not short_name_ids(directory,'甲乙') and payer_ids(directory,'甲乙')==['c']


def test_unverified_alias_cross_matches_paid_registration_without_attribution():
    from incoming_receivable_hints import compare_amount
    from icbc_matching import masked_clients, manual_masked_clients, manual_payer
    clients=ClientDirectory([('a','示例实业股份有限公司',None,'广东英得尔','Example')])
    row=dict(account='alipay',payer='',ocr_payer_text='****尔',at='2026-12-14T18:20:46+08:00',
             currency='CNY',amount='220.00')
    paid=dict(key='paid',client='a',clientName='广东英得尔',full=True,amount='220',received='220',
              remaining='0',created='2026-12-09T14:44:05+08:00',date='2026-12-09')
    plan=dict(unit=paid,payment_id='x',currency='CNY',amount='220')
    cache=dict(clients=clients,units=[paid],plans=[plan])
    details={}
    report=compare_amount(None,None,row,cache,details=details)
    assert report['rank_counts']==dict(exact=1,combined_date=1,combined=0,eligible=0)
    hit,=ranked_details(row,details)['ranked']
    assert hit['rule']=='F' and hit['masked_match'] and hit['payer_unverified'] and hit['short_name_match']
    assert details['projects'][0]['name_manual_only']
    assert not row['payer'] and not row.get('target') and not row.get('matched_client')
    assert not masked_clients(None,manual_payer(row),cache)
    assert list(manual_masked_clients(None,manual_payer(row),cache))==['a']
    paid['created']=None
    assert compare_amount(None,None,row,dict(clients=clients,units=[paid],plans=[plan]),details={})['rank_counts']['combined']==1


def test_masked_aliases_children_and_payer_priority():
    clients=ClientDirectory([('a','示例公司',None)])
    clients.add('b','一级公司',None,root='a',aliases=['广东英得尔','Oscar'])
    clients.add('c','二级公司',None,root='a',parent='b',aliases=['江苏英得尔','Peter'])
    units=[unit('b','a',subClientId='b'),unit('c','a',subClientId='c')]
    assert run('****尔',clients,units,'alipay')[1]['payer_count']==2
    assert run('P***r',clients,units,'lulu')[1]['combined']==1
    assert run('***尔',clients,units,'alipay')[1]['combined']==0
    assert run('*****',clients,units,'alipay')[1]['combined']==0
    from icbc_matching import manual_payer
    row=dict(account='alipay',payer='正式户名',ocr_payer_text='****尔')
    assert manual_payer(row) is row


def test_child_contact_and_name_merge_once_and_ignore_sibling():
    directory=ClientDirectory([('a','甲公司',None)])
    directory.add('b','张小星',None,root='a')
    directory.add('c','二级客户',None,root='a',parent='b')
    directory.add('d','兄弟客户',None,root='a')
    cache=dict(clients=directory,units=[unit(uid,'a',subClientId=uid) for uid in 'bcd'],
               contact_index={3:{'张小星':{'b':'张小星','c':'二级客户'}}})
    row=dict(account='lulu',payer='张小星',amount='300',currency='CNY',at='2026-12-09T12:04:45+08:00')
    report=dict(amount='300',currency='CNY')
    details={}
    collect(None,row,cache,report,details,[(u,'应收') for u in cache['units']],[],[])
    assert report['payer_count']==2 and report['combined']==2
    assert {p['key'] for p in details['projects']}=={'b','c'}
    assert all(p['contact_match'] for p in details['projects'])
    assert not details['exact'][-1]['names']
