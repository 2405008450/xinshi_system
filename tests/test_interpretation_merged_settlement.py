from copy import deepcopy
import pytest
from tests.test_chat_participant_access import environment
from tests.test_interpretation_settlement_settings import seed
import interpretation_customer_finance as finance
import interpretation_statement_workspace as workspace


@pytest.mark.parametrize('mode,expected_count',[('sub_client',2),('monthly',3)])
def test_group_summary_matches_customer_mode_month_and_period(environment,monkeypatch,mode,expected_count):
    db,actor,_,_,projects=seed(environment,monkeypatch)
    if mode=='monthly':
        for project in projects[:4]:
            row=finance.record(db,'project',project.id)
            payload=deepcopy(row.payload);payload['_settlement_mode_explicit']=True;payload['settlement']['payment_method']='monthly';row.payload=payload
        db.commit()
    before=db.query(finance.InterpretationCustomerFinanceHistory).count()
    summary=finance.merged_settlement(projects[0].id,db,actor)
    assert len(summary['orders'])==expected_count
    assert str(projects[2].id) not in {item['id'] for item in summary['orders']}
    assert summary['billing_totals']=={'CNY':f'{expected_count*100}.00'}
    assert summary['totals_incl_tax']==summary['billing_totals']
    assert summary['totals_excl_tax']=={} and not summary['pending']
    assert summary['documents']==[]
    assert db.query(finance.InterpretationCustomerFinanceHistory).count()==before
    state=workspace.read(projects[0].id,mode,['2026-11'],db,actor)
    generated=workspace.write(projects[0].id,workspace.Write(revision=state['revision'],mode=mode,action='generate',months=['2026-11'],period_number=1,project_ids=[projects[0].id,projects[1].id]),db,actor)
    summary=finance.merged_settlement(projects[0].id,db,actor)
    assert summary['documents'][0]['id']==generated['generated_board_ids'][0]


def test_pending_group_does_not_present_partial_currency_total(environment,monkeypatch):
    db,actor,_,_,projects=seed(environment,monkeypatch)
    row=finance.record(db,'project',projects[1].id)
    payload=deepcopy(row.payload);payload['fixed_totals'][0]['tax_prices']['total_incl_tax']=None;row.payload=payload;db.commit()
    summary=finance.merged_settlement(projects[0].id,db,actor)
    assert summary['pending'] and summary['billing_totals']=={} and summary['totals_incl_tax']=={}
