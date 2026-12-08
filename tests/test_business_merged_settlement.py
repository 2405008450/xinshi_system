from copy import deepcopy
from uuid import uuid4
import pytest
import business_finance as business
import business_finance_source as sources
import interpretation_customer_finance
import interpretation_statement_workspace as workspace
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
from models import SubClient


@pytest.mark.parametrize('module',['annotation','recruitment'])
@pytest.mark.parametrize('mode',['monthly','sub_client'])
def test_merged_payment_summary_scopes_orders_and_active_boards(environment,monkeypatch,module,mode):
    db,(actor,*_)=environment
    monkeypatch.setattr('interpretation_customer_finance.user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db)
    project=annotation if module=='annotation' else recruitment
    sub=SubClient(id=uuid4(),parent_client_id=client.id,client_name='付款范围演示')
    db.add(sub);project.sub_client_id=sub.id;db.commit()
    payload=deepcopy(business.record(db,module,project.id).payload)
    payload.update(salary_pricing=False,_settlement_mode_explicit=True)
    payload['rates']=[{'direction':'收费','currency':'CNY','unit':'人','quantity':'2','amount':'50','tax_prices':{'unit_price_excl_tax':'50','unit_price_incl_tax':'55'}}]
    payload['settlement'].update(payment_method=mode,tax_basis='incl_tax',billing_month='2026-11')
    business.append(db,module,project,payload,actor);db.commit()
    original=sources.MODULE.get()
    result=business.merged_settlement(module,project.id,db,actor)
    assert result['billing_totals']=={'CNY':'110.00'}
    assert result['totals_excl_tax']=={'CNY':'100.00'}
    assert [item['id'] for item in result['orders']]==[str(project.id)]
    assert result['documents']==[]
    assert sources.MODULE.get()==original
    token=sources.MODULE.set(module)
    try:
        saved=workspace.write(project.id,workspace.Write(revision=0,mode=mode,action='generate',months=['2026-11']),db,actor)
    finally:sources.MODULE.reset(token)
    result=business.merged_settlement(module,project.id,db,actor)
    assert [item['id'] for item in result['documents']]==[saved['documents'][0]['id']]
    assert result['revision']==saved['revision']
    import interpretation_board_payments as payments
    token=sources.MODULE.set(module)
    try:
        board_id=saved['documents'][0]['id']
        current=payments.read(project.id,board_id,mode,db,actor)
        updated=payments.save(project.id,board_id,payments.Write(revision=current['revision'],registration={
            'confirmation':{'is_paid':True,'payment_option':'full','full_payment_currency':'CNY','full_payment_amount':'110'},
            'payments':[]}),mode,db,actor)
        reread=payments.read(project.id,board_id,mode,db,actor)
        assert reread['registration']==updated['registration']
        assert reread['registration']['confirmation']['full_match_status']=='matched'
    finally:sources.MODULE.reset(token)
