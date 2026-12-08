from copy import deepcopy
from decimal import Decimal
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
import business_finance as finance
import business_quotations as quotes


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_quote_default_prices_save_conflict_and_finance_independence(environment,monkeypatch,module):
    db,(actor,*_)=environment
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    _,annotation,recruitment=seed(db)
    project=annotation if module=='annotation' else recruitment
    payload=deepcopy(finance.record(db,module,project.id).payload)
    payload['rates'][0]['quantity']='2'
    if module=='recruitment':
        payload.update(salary_pricing=True,salary_basis='1234.56',salary_multiplier='0.123456',salary_period='monthly')
    finance.append(db,module,project,payload,actor);db.commit()
    before=finance.context(db,module,project)
    result=quotes.read(module,project.id,db,actor)
    document=result['document']
    assert document['title']==('标注服务报价单' if module=='annotation' else '招聘服务报价单')
    assert document['items'][0]['unit']==('条' if module=='annotation' else '人')
    assert Decimal(document['items'][0]['quantity'])==2
    if module=='recruitment':
        assert document['items'][0]['description']=='工程师'
        assert '月薪 1234.56 CNY × 0.123456倍'==document['items'][0]['language_pair']
        assert Decimal(document['items'][0]['unit_price'])==Decimal('1234.56')*Decimal('.123456')
    else:assert Decimal(document['items'][0]['unit_price'])==Decimal('.125')
    document['items'][0]['unit_price']='999.12345678'
    saved=quotes.write(module,project.id,quotes.Write(revision=result['revision'],document=document),db,actor)
    assert quotes.read(module,project.id,db,actor)['document']==saved['document']
    after=finance.context(db,module,project)
    assert after['billing_totals']==before['billing_totals']
    assert after['payload']['rates']==before['payload']['rates']
    assert after['payload']['settlement']==before['payload']['settlement']
    with pytest.raises(HTTPException) as stale:quotes.write(module,project.id,quotes.Write(revision=result['revision'],document=document),db,actor)
    assert stale.value.status_code==409
    # 后续正常保存价格仍须保留此前报价快照。
    finance.put(module,project.id,finance.Write.model_validate(after['payload']),db,actor)
    assert quotes.read(module,project.id,db,actor)['document']==saved['document']


def test_annotation_quote_uses_chosen_tax_unit_and_independent_total(environment):
    db,(actor,*_)=environment
    _,project,_=seed(db)
    payload=deepcopy(finance.record(db,'annotation',project.id).payload)
    payload['settlement']['tax_basis']='incl_tax'
    payload['rates'][0].update(quantity=None,tax_prices={'unit_price_excl_tax':'10','unit_price_incl_tax':'11','total_incl_tax':'33'})
    finance.append(db,'annotation',project,payload,actor);db.commit()
    item=quotes.read('annotation',project.id,db,actor)['document']['items'][0]
    assert Decimal(item['unit_price'])==33 and item['quantity']=='1' and item['unit']=='项'
