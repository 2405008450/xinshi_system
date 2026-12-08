import business_finance as finance

def test_fixed_pricing_ignores_unit_times_quantity_and_uses_independent_totals():
    payload={'settlement':{'pricing_mode':'fixed'},'rates':[{'currency':'CNY','quantity':99,'amount':'10','tax_prices':{'unit_price_excl_tax':'10','unit_price_incl_tax':'11'}}],'settlement_adjustments':[{'currency':'CNY','excl_amount':'0','incl_amount':'300'}]}
    result=finance.totals(payload)
    assert result['totals_excl_tax']=={'CNY':'0.00'}
    assert result['totals_incl_tax']=={'CNY':'300.00'}
    payload['settlement_adjustments']=[]
    assert finance.totals(payload)['totals_incl_tax']=={}
    payload['rates'][0]['tax_prices']['total_incl_tax']='25'
    assert finance.totals(payload)['totals_incl_tax']=={'CNY':'25.00'}

from uuid import uuid4
from decimal import Decimal
from annotation_models import AnnotationProject
from tests.test_business_finance_workspace import seed
from tests.test_chat_participant_access import environment
import business_finance_source as sources

def test_fixed_parent_does_not_roll_up_children_and_statement_matches(environment):
    db,users=environment
    client,parent,_=seed(db)
    child=AnnotationProject(id=uuid4(),order_no='AP-FIXED-CHILD',project_name='child',client_id=client.id,parent_project_id=parent.id,child_sequence_no=1,project_types=['text'])
    db.add(child);db.commit()
    payload=finance.record(db,'annotation',parent.id).payload
    payload['settlement'].update(pricing_mode='fixed',tax_basis='incl_tax')
    payload['settlement_adjustments']=[{'currency':'CNY','incl_amount':'300'}]
    finance.append(db,'annotation',parent,payload,users[0]);db.commit()
    value=finance.context(db,'annotation',parent)
    assert not value['price_aggregate']
    assert value['billing_totals']=={'CNY':'300.00'}
    assert not finance.context(db,'annotation',child)['billed_by_parent']
    token=sources.MODULE.set('annotation')
    try:
        rows=sources.lines(parent,payload,'incl_tax')
        assert len(rows)==1
        assert rows[0]['basis']=='固定收费'
        assert Decimal(rows[0]['subtotal'])==Decimal('300')
    finally:sources.MODULE.reset(token)
