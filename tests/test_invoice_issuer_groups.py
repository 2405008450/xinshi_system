from copy import deepcopy
import pytest
from fastapi import HTTPException
import invoice_issuer_groups as service


@pytest.fixture
def choices(monkeypatch):
    import invoice_workflow
    monkeypatch.setattr(invoice_workflow,'batch_settings',lambda db,key:{'revision':2,'user_ids':[key], 'users':[{'id':key,'name':key}]})
    monkeypatch.setattr(service,'subject',lambda db,key:{'key':key,'name':key})
    return {key:service.IssuerChoice(subject_key=subject,invoice_type='electronic_special',tax_rate=rate,settings_revision=2,expected_user_ids=[subject]) for key,subject,rate in [('a','guangzhou',6),('b','shanghai',3)]}


def test_independent_issuers_rates_and_recipient_union(choices):
    rows=[{'buyer':'a'},{'buyer':'b'},{'buyer':'a'}]
    config,frozen=service.freeze_issuers(None,rows,choices,lambda row:row['buyer'])
    assert config['user_ids']==['guangzhou','shanghai']
    assert [row['issuer']['tax_rate'] for row in rows]==[6,3,6]
    assert frozen['b']['subject']['key']=='shanghai'
    choices['b'].note='later edit'
    assert frozen['b']['note']==''


@pytest.mark.parametrize('change',['missing','foreign','stale','invalid_rate'])
def test_invalid_group_settings_rejected_before_rows_change(choices,change):
    rows=[{'buyer':'a'},{'buyer':'b'}];before=deepcopy(rows)
    if change=='missing':choices.pop('b')
    if change=='foreign':choices['c']=choices['a']
    if change=='stale':choices['b'].settings_revision=1
    if change=='invalid_rate':choices['b'].tax_rate=6
    with pytest.raises(HTTPException):service.freeze_issuers(None,rows,choices,lambda row:row['buyer'])
    assert rows==before
