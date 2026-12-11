from copy import deepcopy
from datetime import datetime,timezone
from uuid import uuid4
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
from invoice_request_backfill import backfill
from invoice_request_numbers import reserve


def test_four_modules_backfill_original_hk_date_preserves_workflow_and_is_repeatable(context):
    from invoice_workflow import InvoiceRequest,InvoiceSettings
    from interpretation_customer_finance import InterpretationCustomerFinance
    from customer_statement_workspace import StatementWorkspace
    _,db,clients,_,sender=context
    entity=project(db,clients[0],'BACKFILL',fixed=True)
    timestamp=datetime(2026,12,9,17,30,tzinfo=timezone.utc)
    new=reserve(db,sender,at=timestamp)
    assert new=='IR-261210-001'
    original=dict(sender='原发送人',projects=[{'project_id':str(entity.id)}],submission={'note':'原说明'})
    row=InvoiceRequest(id=uuid4(),idempotency_key=str(uuid4()),project_id=entity.id,client_id=clients[0].id,
        subject_key='guangzhou',recipients=[str(sender.id)],snapshot=deepcopy(original),created_by=sender.id,
        created_at=__import__('annotation_progress_time').business_datetime(timestamp))
    requests={}
    for index,module in enumerate(('interpretation','annotation','recruitment')):
        uid=str(uuid4());requests[uid]=dict(id=uid,module=module,created_by=str(sender.id),created_at=f'2026-12-10T02:0{index}:00+08:00',
            revision=4,recipients=[str(sender.id)],request_receipts={str(sender.id):{'at':'2026-12-10T03:00:00+08:00'}},snapshot=deepcopy(original))
    finance=InterpretationCustomerFinance(client_id=clients[1].id,payload={'_oral_invoice_requests':requests,'invoice':{'proofs':'原文件','invoice_status':'issued'}},revision=6)
    adjustment_id=str(uuid4())
    adjustment=dict(id=adjustment_id,module='translation',created_by=str(sender.id),created_at='2026-12-10T04:00:00+08:00',kind='red',revision=2,receipts={})
    workspace=StatementWorkspace(client_id=clients[0].id,payload={'_invoice_adjustment_requests':{adjustment_id:adjustment}},revision=9)
    db.add_all([row,finance,workspace]);db.commit()
    plan=backfill(db)
    assert plan['missing_requests']==5 and plan['by_module']==dict(translation=2,interpretation=1,annotation=1,recruitment=1)
    assert not row.snapshot.get('request_number') and finance.revision==6
    result=backfill(db,apply=True);db.commit();db.expire_all()
    assert result==plan
    assert row.snapshot=={**original,'request_number':'IR-261210-002'}
    assert finance.revision==7 and finance.payload['invoice']=={'proofs':'原文件','invoice_status':'issued'}
    for uid,old in requests.items():
        saved=finance.payload['_oral_invoice_requests'][uid]
        assert {**saved,'snapshot':{k:v for k,v in saved['snapshot'].items() if k!='request_number'}}==old
    assert workspace.payload['_invoice_adjustment_requests'][adjustment_id]['request_number']=='RI-261210-001'
    assert backfill(db,apply=True)['missing_requests']==0
    assert finance.revision==7 and workspace.revision==10
    assert reserve(db,sender,at=timestamp)=='IR-261210-006'
    assert db.query(InvoiceSettings).filter(InvoiceSettings.revision==2).count()==5


def test_backfill_transaction_rollback_does_not_leave_numbers(context):
    from interpretation_customer_finance import InterpretationCustomerFinance
    _,db,clients,_,sender=context
    uid=str(uuid4());record=InterpretationCustomerFinance(client_id=clients[0].id,payload={'_oral_invoice_requests':{uid:dict(id=uid,
        created_at='2026-11-30T23:00:00+08:00',created_by=str(sender.id),snapshot={})}},revision=1)
    db.add(record);db.commit()
    assert backfill(db,apply=True)['changes'][0]['request_number']=='IR-261130-001'
    db.rollback();db.expire_all()
    assert not record.payload['_oral_invoice_requests'][uid]['snapshot']
    assert backfill(db)['missing_requests']==1
