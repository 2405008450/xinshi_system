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
