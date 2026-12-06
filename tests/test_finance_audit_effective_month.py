from copy import deepcopy
from tests.test_finance_settlement_ledger import setup,imported,query
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment

def audit(setup,months):
    return query(setup,billing_months=months,ledger_audit=True,audit_customer_groups=True,limit=100)

def test_stale_statement_task_month_does_not_add_october_order_to_november(setup):
    from customer_statement_workspace import StatementWorkspace
    _,db,clients,_,_,first,_=setup
    imported(setup,['2026-10'])
    row=db.get(StatementWorkspace,clients[0].id);payload=deepcopy(row.payload)
    next(iter(payload['tasks'].values()))['month']='2026-11';row.payload=payload;db.commit()
    assert audit(setup,['2026-11'])['total']==1  # fixture中另有一张真实11月订单
    november=audit(setup,['2026-11'])
    assert all(str(first.id) not in unit['ledger_root_ids'] for unit in november['items'])
    october=audit(setup,['2026-10'])
    assert october['total']==1 and october['items'][0]['ledger_kind']=='statement'
    assert str(first.id) in october['items'][0]['ledger_root_ids']

def test_second_period_overrides_first_even_when_statement_is_still_in_first_month(setup):
    from project_billing_periods import adjust_from_statement
    _,db,_,_,actor,first,_=setup
    imported(setup,['2026-10'])
    adjust_from_statement(db,'translation',first,actor,'2026-12',2,second_only=True);db.commit()
    assert audit(setup,['2026-10'])['total']==0
    december=audit(setup,['2026-12'])
    assert december['total']==1 and december['items'][0]['ledger_kind']=='statement'
    assert str(first.id) in december['items'][0]['ledger_root_ids']
    both=audit(setup,['2026-10','2026-12'])
    assert both['total']==1
