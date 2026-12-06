from copy import deepcopy
import pytest
from tests.test_customer_statement_workspace import setup,imported
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment

def test_guarded_repair_keeps_formal_period_and_other_tasks(setup):
    from customer_statement_workspace import StatementWorkspace,StatementWorkspaceHistory
    from translation_document_requirements import TranslationProjectDocuments
    from tools.repair_statement_task_month import repair
    _,db,clients,_,_,first,_=setup
    state=imported(setup,['2026-10'])
    row=db.get(StatementWorkspace,clients[0].id);payload=deepcopy(row.payload)
    task=next(iter(payload['tasks'].values()));task['month']='2026-11';row.payload=payload;db.commit()
    original=deepcopy(db.get(TranslationProjectDocuments,first.id).quotation_data) if db.get(TranslationProjectDocuments,first.id) else None
    before=deepcopy(row.payload);revision=row.revision;count=db.query(StatementWorkspaceHistory).count()
    assert not repair(db,first.order_no,'2026-11','2026-10')['applied']
    assert row.payload==before and db.query(StatementWorkspaceHistory).count()==count
    with pytest.raises(ValueError):repair(db,first.order_no,'2026-11','2026-10',expected_revision=revision+1,apply=True)
    repair(db,first.order_no,'2026-11','2026-10',expected_revision=revision,apply=True);db.commit()
    assert row.revision==revision+1 and next(iter(row.payload['tasks'].values()))['month']=='2026-10'
    assert db.query(StatementWorkspaceHistory).count()==count+1
    doc=db.get(TranslationProjectDocuments,first.id)
    assert (doc.quotation_data if doc else None)==original
    with pytest.raises(ValueError):repair(db,first.order_no,'2026-11','2026-10',expected_revision=row.revision,apply=True)
