from copy import deepcopy
from uuid import UUID,uuid4
import pytest
from fastapi import HTTPException
import business_finance as business
import business_finance_source as sources
import interpretation_customer_finance as oral
import interpretation_invoice_requests as requests
import business_document_workspace as workspace
from models import Client
from recruitment_models import RecruitmentProject
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_statement_requirement_only_changes_requested_field_and_audits(environment,monkeypatch,module):
    db,(actor,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    _,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    before=deepcopy(business.record(db,module,project.id).payload)
    workspace.requirements(module,workspace.RequirementWrite(project_ids=[project.id],revisions={str(project.id):0},required=False),db,actor)
    saved=business.record(db,module,project.id)
    assert saved.revision==1 and saved.payload['settlement']['statement_required'] is False
    assert saved.payload['rates']==before['rates'] and saved.payload['explanation']==before['explanation']
    history=business.price_history(module,project.id,1,10,db,actor)
    assert history['total']==1 and history['items'][0]['actor_name']==actor.full_name
    with pytest.raises(HTTPException) as conflict:
        workspace.requirements(module,workspace.RequirementWrite(project_ids=[project.id],revisions={str(project.id):0},required=True),db,actor)
    assert conflict.value.status_code==409


def test_progress_only_reports_requested_client_and_module(environment,monkeypatch):
    db,(actor,*_)=environment;monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client,annotation,_=seed(db)
    def board(module):return dict(id=str(uuid4()),group=module+':individual:'+str(annotation.id),months=['2026-11'],status='active',statement={'rows':[{'root_id':str(annotation.id)}]})
    db.add(oral.InterpretationCustomerFinance(client_id=client.id,revision=1,payload={'_oral_workspace':{'boards':[board('annotation'),board('recruitment')]}}));db.commit()
    result=workspace.progress('annotation',[client.id],db,actor)
    assert len(result['documents'])==1 and result['documents'][0]['mode']=='individual'
    assert result['documents'][0]['project_ids']==[str(annotation.id)]
    assert workspace.progress('annotation',[uuid4()],db,actor)=={'documents':[]}


def test_progress_retains_valid_boards_and_flags_incomplete_history(environment,monkeypatch):
    db,(actor,*_)=environment;monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client,annotation,_=seed(db)
    valid=dict(id='good',group='annotation:individual:'+str(annotation.id),months=['2026-11'],statement={'rows':[{'root_id':str(annotation.id)}]})
    malformed=dict(id='old',group='annotation:individual:old',months=['2026-11'])
    db.add(oral.InterpretationCustomerFinance(client_id=client.id,revision=1,payload={'_oral_workspace':{'boards':[valid,malformed]}}));db.commit()
    result=workspace.progress('annotation',[client.id],db,actor)
    assert result['documents'][0]['id']=='good'
    assert result['documents'][0]['status']=='active'
    assert result['warning_client_ids']==[str(client.id)]


def test_selected_invoice_projects_can_span_clients_and_have_shared_history(environment,monkeypatch):
    db,(sender,receiver,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr(requests,'profile',lambda *_:{'party':{'title':'测试抬头'},'parties':[{'title':'测试抬头'}],'subject_key':'guangzhou','invoice_type':'electronic_normal'})
    monkeypatch.setattr(requests,'subject',lambda db,key:{'key':key,'name':'测试主体','party':{}})
    monkeypatch.setattr(requests,'batch_settings',lambda *_:{'revision':1,'users':[{'id':str(receiver.id),'name':receiver.full_name}],'user_ids':[str(receiver.id)]})
    monkeypatch.setattr('invoice_workflow.recipient_settings_by_subject',lambda *_:{})
    monkeypatch.setattr(requests,'commit_notices',lambda db,notices:db.commit())
    _,_,first=seed(db)
    client=Client(id=uuid4(),client_code='CL-BATCH-2',client_name='第二客户')
    second=RecruitmentProject(id=uuid4(),client_id=client.id,order_no='HP-261104-002',project_name='第二招聘',service_fee_type='fixed',service_fee_amount=100,service_fee_currency='CNY')
    db.add_all([client,second]);db.commit()
    for project in [first,second]:
        payload=business.record(db,'recruitment',project.id).payload
        payload['salary_pricing']=False;payload['rates'][0].update(amount='100',quantity=1)
        payload['settlement'].update(invoice_required=True,tax_basis='incl_tax')
        business.append(db,'recruitment',project,payload,sender)
    db.commit();token=sources.MODULE.set('recruitment')
    try:
        data=requests.Send(project_ids=[first.id,second.id],subject_key='guangzhou',expected_user_ids=[receiver.id],settings_revision=1,project_revisions={str(first.id):1,str(second.id):1},idempotency_key=uuid4())
        sent=requests.send(first.id,data,db,sender)
        assert sent['snapshot']['mode']=='batch'
        assert {item['id'] for item in sent['snapshot']['projects']}=={str(first.id),str(second.id)}
        assert requests.history(second.id,db,receiver)['items'][0]['id']==sent['id']
        assert requests.history(first.id,db,sender)['items'][0]['id']==sent['id']
        assert requests.send(first.id,data,db,sender)['id']==sent['id']
        with pytest.raises(HTTPException) as wrong:
            requests.preview(db,sender,first.id,project_ids=[second.id])
        assert wrong.value.status_code==422
    finally:sources.MODULE.reset(token)


@pytest.mark.parametrize('module',['annotation','recruitment'])
@pytest.mark.parametrize('mode',['monthly','special'])
def test_board_payment_is_shared_layout_but_independent_of_source_project(environment,monkeypatch,module,mode):
    import interpretation_statement_workspace as statements
    import interpretation_board_payments as payments
    db,(actor,*_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client,annotation,recruitment=seed(db);project=annotation if module=='annotation' else recruitment
    payload=business.record(db,module,project.id).payload
    payload['salary_pricing']=False
    payload['rates']=[{'direction':'服务费','amount':'100','quantity':1,'unit':'人','currency':'CNY'}]
    payload['settlement'].update(payment_method=mode,billing_month='2026-11')
    business.append(db,module,project,payload,actor);db.commit()
    token=sources.MODULE.set(module)
    try:
        result=statements.write(project.id,statements.Write(revision=0,mode=mode,action='generate',months=['2026-11'],project_ids=[project.id]),db,actor)
        board=result['documents'][0]
        current=payments.read(project.id,board['id'],mode,db,actor)
        assert current['totals']=={'CNY':'100.00'}
        saved=payments.save(project.id,board['id'],payments.Write(revision=current['revision'],registration={'confirmation':{'is_paid':True,'payment_option':'full','full_payment_amount':100}}),mode,db,actor)
        assert saved['registration']['confirmation']['full_payment_amount']=='100'
        ledger=business.ledger(module,client_id=client.id,only_mine=False,db=db,user=actor)
        assert ledger['units'][0]['received_totals']=={'CNY':'100.00'}
        assert ledger['covered_project_ids']==[str(project.id)]
        assert business.context(db,module,project)['received_totals']=={}
    finally:sources.MODULE.reset(token)
