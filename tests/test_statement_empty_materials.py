from copy import deepcopy
from types import SimpleNamespace
import sys
import pytest
from statement_subject_sync import fill_empty_materials

@pytest.mark.parametrize('scope',['standard','special'])
def test_generation_fills_empty_materials_only_for_selected_subject(monkeypatch,scope):
    subjects={'guangzhou':('广州','广州公司'),'shenzhen':('深圳','深圳公司')}
    settings=SimpleNamespace(bank_name='测试银行',account_name='测试公司',account_number='TEST-ACCOUNT',stamp_image='TEST-STAMP')
    calls=[]
    source=SimpleNamespace(private_statement_settings_available=lambda:True,
        PRIVATE_STATEMENT_FIELDS={'bank_name','account_name','account_number','stamp_image'},
        statement_company_settings=lambda db,key:(calls.append(key) or settings,subjects[key][1]))
    monkeypatch.setitem(sys.modules,'invoice_parties',SimpleNamespace(SUBJECTS=subjects))
    monkeypatch.setitem(sys.modules,'customer_statements',source)
    empty=lambda uid,company:{'id':uid,'settlement_scope':scope,'fields':{'company':company,'bank_name':'','account_name':'','account_number':'','stamp_image':None}}
    payload={'boards':[empty('selected','深圳公司'),empty('other','广州公司'),empty('custom','深圳公司'),empty('unknown','自定义公司')]}
    payload['boards'][2]['fields']['bank_name']='单据专用银行'
    original=deepcopy(payload)
    changes=fill_empty_materials(object(),payload,{'selected','custom','unknown'})
    assert calls==['shenzhen']
    assert payload['boards'][0]['fields']['account_number']=='TEST-ACCOUNT'
    assert payload['boards'][0]['fields']['stamp_image']=='TEST-STAMP'
    assert payload['boards'][0]['fields']['subject_key']=='shenzhen'
    assert payload['boards'][1:]==original['boards'][1:]
    assert changes[0]['fields']['stamp_image']=={'before':None,'after':'TEST-STAMP'}
    assert fill_empty_materials(object(),payload,{'selected'})==[]


def test_local_generation_never_reads_private_settings(monkeypatch):
    monkeypatch.setitem(sys.modules,'customer_statements',SimpleNamespace(private_statement_settings_available=lambda:False))
    monkeypatch.setitem(sys.modules,'invoice_parties',SimpleNamespace(SUBJECTS={}))
    assert fill_empty_materials(None,{'boards':[]},{'board'})==[]
