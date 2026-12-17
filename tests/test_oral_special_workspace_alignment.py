from copy import deepcopy
from io import BytesIO
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
from pypdf import PdfReader
from zipfile import ZipFile
from tests.test_chat_participant_access import environment
from tests.test_interpretation_settlement_settings import seed
import interpretation_customer_finance as finance
import interpretation_statement_workspace as workspace
import business_special_statements as special


def generated(environment,monkeypatch):
    db,actor,client,children,projects=seed(environment,monkeypatch)
    project=projects[4]
    state=workspace.write(project.id,workspace.Write(revision=0,mode='special',action='generate',months=['2026-11'],project_ids=[project.id]),db,actor)
    return db,actor,project,state,state['documents'][0]


def test_normal_statement_batch_export_stays_in_selected_scope(environment,monkeypatch):
    db,actor,_,_,projects=seed(environment,monkeypatch)
    project=projects[0]
    state=workspace.write(project.id,workspace.Write(revision=0,mode='sub_client',action='generate',months=['2026-11'],project_ids=[project.id]),db,actor)
    board=state['documents'][0]
    result=workspace.export_batch(project.id,[board['id']],'pdf',state['revision'],db,actor,mode='sub_client')
    assert PdfReader(BytesIO(result.body)).pages
    result=workspace.export_batch(project.id,[board['id']],'excel',state['revision'],db,actor,mode='sub_client')
    assert len(ZipFile(BytesIO(result.body)).namelist())==1
    with pytest.raises(HTTPException) as wrong_scope:
        workspace.export_batch(projects[3].id,[board['id']],'pdf',state['revision'],db,actor,mode='sub_client')
    assert wrong_scope.value.status_code==422


def test_special_inline_invoice_export_and_new_board_are_independent(environment,monkeypatch):
    db,actor,project,state,board=generated(environment,monkeypatch)
    before=deepcopy(finance.record(db,'project',project.id).payload)
    state=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='edit_document',difference_reason='协商金额',board_id=board['id'],data={'fields':{'name':'独立特殊结算演示'},'rows':[{'row_id':board['statement']['rows'][0]['line_id'],'fields':{'subtotal':'320.50','basis':'人工核对','quantity':'2'}}]}),db,actor)
    assert state['documents'][0]['statement']['totals']=={'CNY':'320.50'}
    from special_settlement_amounts import apply_revenue
    entry=dict(id='interpretation:'+str(project.id),client_id=str(project.client_id),module='interpretation',special=True)
    apply_revenue(db,[entry])
    assert entry['billing_totals']==state['documents'][0]['fee_summary']['actual']=={'CNY':'320.50'}
    assert state['documents'][0]['fee_summary']['difference']=={'CNY':'220.50'}
    state=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='set_special_invoice',board_id=board['id'],data={'invoice_required':True,'status':'issued','proofs':'演示发票资料','subject_key':'shenzhen'}),db,actor)
    docs=special.documents(db,actor)
    assert len(docs)==1 and docs[0]['totals']=={'CNY':'320.50'}
    assert docs[0]['invoice']['status']=='issued' and docs[0]['invoice']['updated_at'].endswith('+08:00')
    assert docs[0]['statement']['collection_company_choices']
    assert finance.record(db,'project',project.id).payload==before
    exported=workspace.export_batch(project.id,[board['id']],'pdf',state['revision'],db,actor)
    assert len(PdfReader(BytesIO(exported.body)).pages)>=1
    archive=workspace.export_batch(project.id,[board['id']],'excel',state['revision'],db,actor)
    assert len(ZipFile(BytesIO(archive.body)).namelist())==1
    with pytest.raises(HTTPException) as stale:workspace.export_batch(project.id,[board['id']],'pdf',0,db,actor)
    assert stale.value.status_code==409
    state=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='new_board',board_id=board['id']),db,actor)
    new=next(item for item in state['documents'] if item['id']!=board['id'])
    assert not new.get('invoice') and new['statement']['rows']==[]
    with pytest.raises(HTTPException) as unknown:
        workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='edit_document',board_id=board['id'],data={'rows':[{'row_id':str(uuid4()),'fields':{'subtotal':'1'}}]}),db,actor)
    assert unknown.value.status_code==422


def test_sub_client_inherited_mode_has_group_summary_and_consistency(environment,monkeypatch):
    db,actor,client,children,projects=seed(environment,monkeypatch)
    for project in projects[:2]:
        row=finance.record(db,'project',project.id);payload=deepcopy(row.payload)
        payload.pop('_settlement_mode_explicit',None);payload['settlement']['payment_method']='individual';row.payload=payload
    db.commit()
    result=finance.merged_settlement(projects[0].id,db,actor)
    assert result['mode']=='sub_client' and result['billing_totals']=={'CNY':'200.00'}
    assert len(result['orders'])==2 and result['differences']==[]


def test_special_invoice_request_uses_board_amount_and_does_not_write_project_invoice(environment,monkeypatch):
    import interpretation_invoice_requests as requests
    db,sender,project,state,board=generated(environment,monkeypatch)
    receiver=environment[1][1]
    monkeypatch.setattr(requests,'profile',lambda *_:{'party':{'title':'演示客户开票全称'},'parties':[{'title':'演示客户开票全称'}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
    monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key,'name':'演示主体','party':{}})
    monkeypatch.setattr(requests,'batch_settings',lambda *_:{'revision':1,'users':[{'id':str(receiver.id),'name':receiver.full_name}],'user_ids':[str(receiver.id)]})
    monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
    monkeypatch.setattr(requests,'commit_notices',lambda db,notices:db.commit())
    state=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='edit_document',difference_reason='协商金额',board_id=board['id'],data={'rows':[{'row_id':board['statement']['rows'][0]['line_id'],'fields':{'subtotal':'388.00'}}]}),db,sender)
    refs=[requests.StatementRef(board_id=board['id'],revision=state['revision'])]
    preview=requests.preview(db,sender,project.id,statement_refs=refs)
    assert preview['projects'][0]['totals']=={'CNY':'388.00'}
    draft=requests.Send(statement_refs=refs,subject_key='guangzhou',settings_revision=1,expected_user_ids=[receiver.id],project_revisions={board['id']:state['revision']},idempotency_key=uuid4())
    before=deepcopy(finance.record(db,'project',project.id).payload.get('invoice'))
    sent=requests.send(project.id,draft,db,sender);uid=UUID(sent['id'])
    received=requests.update(uid,requests.Action(revision=1,action='receive'),db,receiver)
    received=requests.update(uid,requests.Action(revision=received['revision'],action='upload',project_id=UUID(board['id']),proofs='演示特殊结算发票'),db,receiver)
    doc=special.documents(db,sender)[0]
    assert doc['invoice']['status']=='issued' and doc['invoice']['proofs']=='演示特殊结算发票'
    assert finance.record(db,'project',project.id).payload.get('invoice')==before
    assert received['snapshot']['projects'][0]['totals']=={'CNY':'388.00'}
