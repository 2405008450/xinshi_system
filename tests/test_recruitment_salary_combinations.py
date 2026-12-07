from decimal import Decimal
from copy import deepcopy
import pytest
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
import business_finance as finance
import business_reference_prices as references


def group(period,basis,multiple,quantity=1,currency='CNY'):
    return dict(direction='工程师',unit='人',currency=currency,quantity=quantity,salary_group=True,salary_period=period,salary_basis=basis,salary_multiplier=multiple)


def test_independent_salary_combinations_persist_and_invoice_totals_match(environment,monkeypatch):
    db,(user,*_)=environment
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client,_,project=seed(db)
    payload=finance.record(db,'recruitment',project.id).payload
    payload.update(salary_pricing=True,salary_basis='999999',salary_multiplier='99',rates=[group('monthly',2000,'0.5',2),group('monthly',3000,'0.2'),group('annual',100000,'0.1',1,'USD')])
    payload['settlement'].update(tax_basis='incl_tax',invoice_required=True)
    result=finance.put('recruitment',project.id,finance.Write.model_validate(payload),db,user)
    assert result['totals_incl_tax']=={'CNY':'2600.00','USD':'10000.00'}
    assert [Decimal(row['amount']) for row in result['price_lines']]==[Decimal('1000'),Decimal('600'),Decimal('10000')]
    loaded=finance.record(db,'recruitment',project.id).payload
    assert [row['salary_period'] for row in loaded['rates']]==['monthly','monthly','annual']
    library=references.library(db,'recruitment',client.id)['items']
    assert len(library)==3 and all(row.get('salary_basis') is None for row in library)
    assert finance.invoice_scope(db,'recruitment',project.id)['totals']==result['totals_incl_tax']


def test_missing_group_is_not_replaced_by_global_values_and_fixed_mode_stays_manual():
    project=type('Project',(),{'service_fee_type':'fixed'})()
    payload=dict(salary_pricing=True,salary_basis=2000,salary_multiplier=2,rates=[group('monthly',None,'0.5')],settlement={'tax_basis':'incl_tax'})
    normalized=finance.normalized('recruitment',project,payload)
    assert normalized['rates'][0]['amount'] is None
    assert finance.totals(normalized)['totals_incl_tax']=={}
    payload['rates'][0]['salary_basis']=0
    assert finance.totals(finance.normalized('recruitment',project,payload))['totals_incl_tax']=={'CNY':'0.00'}
    fixed=deepcopy(payload);fixed['salary_pricing']=False;fixed['rates'][0].update(amount='75',quantity=2)
    assert finance.totals(finance.normalized('recruitment',project,fixed))['totals_incl_tax']=={'CNY':'150.00'}


def test_combination_input_rejects_negative_multiplier():
    with pytest.raises(ValueError):finance.Price.model_validate(group('annual',100000,-1))
