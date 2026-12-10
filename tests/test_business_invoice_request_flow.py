"""招聘开票需求从发送、收到、登记到完成的隔离验收。"""
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException

import business_finance as business
import business_finance_source as sources
import interpretation_customer_finance as oral
import interpretation_invoice_requests as requests
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed


@pytest.mark.parametrize('unit_mode',[False,True])
@pytest.mark.parametrize('module,label',[('recruitment','招聘'),('annotation','标注')])
def test_request_sender_recipient_receipts_and_invoice_snapshot(environment,monkeypatch,module,label,unit_mode):
    db,(sender,receiver,outsider)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr(requests,'profile',lambda *_:{'party':{'title':'客户开票全称'},'parties':[{'title':'客户开票全称'}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
    monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key,'name':'信实主体','party':{}})
    recipients={'revision':1,'users':[{'id':str(receiver.id),'name':receiver.full_name}],'user_ids':[str(receiver.id)]}
    monkeypatch.setattr(requests,'batch_settings',lambda *args:recipients)
    monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
    monkeypatch.setattr(requests,'commit_notices',lambda db,notices:db.commit())
    _,annotation,recruitment=seed(db)
    project=annotation if module=='annotation' else recruitment
    payload=business.record(db,module,project.id).payload
    payload.update(salary_pricing=False,explanation='内部说明')
    payload['rates'][0].update(amount='100',quantity='1')
    payload['settlement'].update(invoice_required=True,tax_basis='incl_tax',customer_explanation='客户说明')
    business.append(db,module,project,payload,sender);db.commit()
    token=sources.MODULE.set(module)
    try:
        unit_ref=None
        if unit_mode:
            import invoice_settlement_units as service
            unit=next(item for item in service.present(db,module,service.ledger(db,sender,module)) if str(project.id) in item['ledger_root_ids'])
            unit_ref=service.UnitRef(client_id=unit['client_id'],unit_id=str(unit['id']),version=unit['invoice_version'])
        draft=requests.Send(unit_ref=unit_ref,subject_key='guangzhou',expected_user_ids=[receiver.id],settings_revision=1,project_revisions=({item['id']:item['revision'] for item in requests.preview(db,sender,project.id,unit_ref=unit_ref)['projects']} if unit_mode else {str(project.id):1}),idempotency_key=uuid4(),note='请核对附件')
        sent=requests.send(project.id,draft,db,sender);uid=UUID(sent['id'])
        assert sent['is_sender'] and not sent['is_recipient'] and not sent['has_received_completion']
        assert requests.send(project.id,draft,db,sender)['id']==sent['id']
        import invoice_settlement_units as service
        history_unit=next(item for item in service.present(db,module,service.ledger(db,sender,module)) if str(project.id) in item['ledger_root_ids'])
        service.attach_request_history(db,module,[history_unit])
        assert [row['id'] for row in history_unit['invoice_request_records']]==[sent['id']]
        assert history_unit['invoice_request_records'][0]['sender']==(sender.full_name or sender.username)
        invoice_target=UUID(sent['snapshot']['projects'][0]['id']) if unit_mode else project.id
        received=requests.read(uid,db,receiver)
        assert received['is_recipient'] and not received['has_received_request']
        with pytest.raises(HTTPException) as early:
            requests.update(uid,requests.Action(revision=1,action='upload',project_id=invoice_target,proofs='测试发票附件'),db,receiver)
        assert early.value.status_code==409
        received=requests.update(uid,requests.Action(revision=1,action='receive'),db,receiver)
        assert received['has_received_request']
        with pytest.raises(HTTPException) as missing:
            requests.update(uid,requests.Action(revision=2,action='complete'),db,receiver)
        assert missing.value.status_code==422
        received=requests.update(uid,requests.Action(revision=2,action='upload',project_id=invoice_target,proofs='测试发票附件'),db,receiver)
        assert received['invoices'][str(invoice_target)]['proofs']=='测试发票附件'
        received=requests.update(uid,requests.Action(revision=3,action='complete'),db,receiver)
        assert received['completed_by']['name']==receiver.full_name
        sent=requests.read(uid,db,sender)
        assert sent['invoices'][str(invoice_target)]['proofs']=='测试发票附件'
        sent=requests.update(uid,requests.Action(revision=4,action='receive_completion'),db,sender)
        assert sent['has_received_completion']
        from models import AppNotification
        notices=db.query(AppNotification).filter_by(related_entity_id=uid).all()
        assert len(notices)==4 and all(row.title.startswith(label) for row in notices)
        final=business.record(db,module,project.id).payload
        assert final['explanation']=='内部说明' and final['settlement']['customer_explanation']=='客户说明'
        if unit_mode:
            saved_unit=next(item for item in service.present(db,module,service.ledger(db,sender,module)) if str(project.id) in item['ledger_root_ids'])
            assert saved_unit['unit_invoice']['invoice_status']=='issued'
        else:assert final['invoice']['invoice_status']=='issued'
        with pytest.raises(HTTPException) as denied:requests.read(uid,db,outsider)
        assert denied.value.status_code==403
    finally:sources.MODULE.reset(token)
