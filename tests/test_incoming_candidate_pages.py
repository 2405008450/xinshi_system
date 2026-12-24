from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from incoming_candidate_pages import paginate, CandidatePage, similarity


def test_comparison_targets_payment_and_legacy_order():
    items = [dict(key='group',orderNo='TP-001',gap='500',registration=dict(payment_id=str(n))) for n in range(15)]
    items.append(dict(items[0],key='other',orderNo='TP-002'))
    for lookup in [dict(unit='group'),dict(order_no='TP-001')]:
        page = CandidatePage(payment_id='14',**lookup).model_dump()
        assert paginate(None,ROW,dict(options=items),page)['options']==[items[14]]

ROW = dict(amount='100.00',at='2026-12-18T13:00:00+08:00',payer='ABCDEFGHIJKLMNOP')


def query(options,mode='gap',**kwargs):
    return paginate(None,ROW,dict(options=options),CandidatePage(mode=mode,**kwargs).model_dump())


def test_filter_before_pagination_and_stale_protection():
    items = [dict(key=str(n),gap='1.00',label=f'测试 {n}',orderNo=f'TP-{n:02}') for n in range(23)]
    first = query(items)
    revision = first['candidate_page']['revision']
    second = query(items,offset=10,revision=revision)
    last = query(items,offset=20,revision=revision)
    assert [len(p['options']) for p in (first,second,last)]==[10,10,3]
    assert first['options']+second['options']+last['options']==items
    assert query(items,query='tp-22 测试')['options']==items[-1:]
    with pytest.raises(HTTPException) as error:
        query(items[1:],offset=10,revision=revision)
    assert error.value.status_code==409


def test_inclusive_ten_percent_and_direct_selection():
    a = dict(key='a',gap='0.00',due_gap='10.01',net_gap='0.00')
    b = dict(key='b',gap='10.01',due_gap='10.00',net_gap='10.01')
    c = dict(key='c',gap='10.00',due_gap='0.00',net_gap='10.00')
    assert query([a,b,c])['options']==[c,b]
    assert query([a,b,c],'net')['options']==[a,c]
    assert query([a,b,c],unit='a')['options']==[a]


def test_sixty_calendar_days_including_weekend():
    items = [dict(date=str(date(2026,12,18)+timedelta(days=n))) for n in [-61,-60,-2,0,1,2,3,4]]
    assert query(items,'date')['options']==[items[n] for n in [3,2,4,5,6,1]]
    interval=dict(registration=dict(start_date='2026-01-01',end_date='2026-12-19'))
    assert query([interval],'date')['options']==[interval]


def test_name_rules(monkeypatch):
    import incoming_payments
    monkeypatch.setattr(incoming_payments,'client_directory',lambda db:SimpleNamespace(
        full_names={},english_names={'1':'abcdefghijkl Company'}))
    assert query([dict(client='1'),dict(client='2')],'name')['options']==[dict(client='1')]
    child = dict(client='2',subClientIds=['1'])
    assert query([child],'name')['options']==[child]
    assert similarity('甲乙丙丁戊','甲乙丙丁')==.8
    assert similarity('甲乙丙丁戊','甲乙丙')==.6
    assert similarity('甲乙丙丁','甲乙戊己')==.5
    assert similarity('甲乙丙丁戊','甲乙')==0
    assert similarity('o.alexandra','alexandra(2)')==.9
    assert similarity('甲乙丙丁戊己庚辛北京','甲乙丙丁戊己庚辛深圳')>=.8
    assert similarity('张**明','张一二明')==1
    assert similarity('张**明','张一明二')==similarity('***','张一明')==0


@pytest.mark.parametrize('mode',['gap','net','date','name'])
def test_adjust_keeps_current_outside_candidate_pages(mode,monkeypatch):
    monkeypatch.setattr('incoming_payments.client_directory',lambda db:SimpleNamespace(full_names={},english_names={}))
    items = [dict(key='same',clientName=ROW['payer'],gap='0',net_gap='0',signature=str(i),
                  registration=dict(payment_id=str(i),start_date='2026-12-18')) for i in range(448)]
    row = dict(ROW,target=dict(key='same'),registered_link=dict(payment_id='329'))
    first = paginate(None,row,dict(options=items),CandidatePage(mode=mode).model_dump())
    info = first['candidate_page']
    assert info['total']==447 and first['current_choice']==items[329]
    assert first['options']==items[:10]
    next_page = CandidatePage(mode=mode,offset=10,revision=info['revision'])
    second = paginate(None,row,dict(options=items),next_page.model_dump())
    assert second['options']==items[10:20] and 'current_choice' not in second


def test_exact_and_nearby_share_page_limit():
    result = paginate(None,ROW,dict(options=[dict(gap='1')]*20,direct=[dict(key='x')]*3),
                      CandidatePage().model_dump())
    assert len(result['direct'])==3 and len(result['options'])==7


def test_manual_and_adjust_keyword_search_pages(monkeypatch):
    import finance_payment_screenshots as screenshots
    units = [dict(key=str(i)) for i in range(23)]
    monkeypatch.setattr(screenshots,'can_manage_hr',lambda db,user:True)
    monkeypatch.setattr('incoming_search.search_units',lambda *a,**kw:units)
    pages = [screenshots.search_receipt_units(screenshots.UnitSearch(keyword='项目',offset=offset),
                                             db=None,user=None) for offset in (0,10,20)]
    assert [len(p['items']) for p in pages]==[10,10,3]
    assert all(p['total']==23 for p in pages)
    assert [unit for page in pages for unit in page['items']]==units
