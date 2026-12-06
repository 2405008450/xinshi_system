from copy import deepcopy
from tests.test_chat_participant_access import environment
from tests.test_interpretation_settlement_settings import seed
import interpretation_customer_finance as finance


def inherited_monthly(environment,monkeypatch):
    db,actor,client,children,projects=seed(environment,monkeypatch)
    project=projects[0];row=finance.record(db,'project',project.id)
    payload=deepcopy(row.payload);payload['_settlement_mode_explicit']=False;payload['settlement']['payment_method']='sub_client';row.payload=payload
    import interpretation_settlement_settings as settings
    # Override only the effective preference reader; persist the real project finance payload.
    original=settings.preferences
    monkeypatch.setattr(settings,'preferences',lambda values,kind,uid:{**original(values,kind,uid),'payment_method':'monthly'})
    db.commit()
    assert finance.context(db,'project',project.id)['settlement_mode']=='monthly'
    return db,actor,project,row


def test_table_switch_pins_same_raw_mode_even_when_effective_mode_differs(environment,monkeypatch):
    db,actor,project,row=inherited_monthly(environment,monkeypatch)
    result=finance.change_settlement_mode(project.id,finance.InterpretationSettlementModeWrite(mode='sub_client',revision=row.revision),db,actor)
    assert result['settlement_mode']=='sub_client'
    db.expire_all()
    assert finance.context(db,'project',project.id)['settlement_mode']=='sub_client'
    assert finance.record(db,'project',project.id).payload['_settlement_mode_explicit'] is True


def test_full_price_save_keeps_explicit_mode_against_customer_default(environment,monkeypatch):
    db,actor,project,row=inherited_monthly(environment,monkeypatch)
    result=finance.save(db,actor,'project',project.id,finance.FinanceWrite(revision=row.revision,settlement={**row.payload['settlement'],'payment_method':'sub_client'},fixed_totals=row.payload['fixed_totals']))
    assert result['settlement_mode']=='sub_client'
    db.expire_all()
    assert finance.context(db,'project',project.id)['settlement_mode']=='sub_client'
