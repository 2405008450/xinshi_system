import pytest
from project_billing_periods import assign, view, update_payload


@pytest.mark.parametrize('prefix',['TP','IP','AP','HP'])
def test_first_month_is_order_month_and_first_saved_period_is_immutable(prefix):
    order=f'{prefix}-261025-001'
    state=assign(order,None,'2026-10',None,'2026-11',2,explicit=True)
    assert state['first']=={'month':'2026-10','number':2,'locked':True}
    assert state['second']=={'month':'2026-11','number':2}
    changed=assign(order,state,'2026-11',2,'2026-12',3,explicit=True)
    assert changed['first']==state['first']
    assert changed['second']=={'month':'2026-12','number':3}
    assert state['second']['month']=='2026-11'


def test_explicit_whole_month_locks_first_selection_and_never_creates_third_period():
    state=assign('TP-261025-001',None,'2026-10',None,'2026-10',None,explicit=True)
    assert state['first']['locked'] and state['second'] is None
    for number in range(1,5):
        state=assign('TP-261025-001',state,'2026-10',None,'2027-01',number,explicit=True)
    assert state['first']['number'] is None
    assert state['second']=={'month':'2027-01','number':4}


def test_normal_finance_save_preserves_metadata_and_tracks_changed_second_period():
    before={'settlement':{'billing_month':'2026-10','period_number':1}}
    after={'settlement':{'billing_month':'2026-12','period_number':2},'_billing_periods':{'first':{'month':'2099-01'}}}
    state=update_payload('AP-261025-001',before,after)
    assert state['first']['month']=='2026-10' and state['first']['number']==1
    assert state['second']=={'month':'2026-12','number':2}
    next_payload={'settlement':after['settlement'].copy()}
    assert update_payload('AP-261025-001',after,next_payload)==state


def test_read_is_pure_and_does_not_invent_second_assignment():
    assert view('HP-261025-001')=={'first':{'month':'2026-10','number':None,'locked':False},'second':None}
