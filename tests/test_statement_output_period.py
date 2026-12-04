from copy import deepcopy
from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment


def test_cross_month_output_requires_confirmation_preserves_first_and_updates_second(setup):
    http,db,clients,_,_,first,second=setup
    from translation_document_requirements import TranslationProjectDocuments
    body={'client_id':str(clients[0].id),'project_months':['2026-10','2026-11'],
          'months':['2026-11'],'period_number':2,'order_ids':[str(first.id),str(second.id)],
          'revision':0,'confirmed':True}
    prompt=http.post('/translation-statement-workspaces/import',json=body)
    assert prompt.status_code==409,prompt.text
    plan=prompt.json()['detail'];assert plan['code']=='statement_billing_adjustment_required'
    assert len(plan['projects'])==2
    result=http.post('/translation-statement-workspaces/import',json={**body,'billing_adjustment_plan':plan['plan']})
    assert result.status_code==200,result.text
    state=result.json();active=[board for board in state['documents'] if board['status']=='active']
    assert len(active)==1 and len(active[0]['statement']['rows'])==2
    assert active[0]['statement']['months']==['2026-11']
    saved={}
    for project,month in [(first,'2026-10'),(second,'2026-11')]:
        periods=db.get(TranslationProjectDocuments,project.id).quotation_data['_billing_period']['billing_periods']
        assert periods['first']['month']==month
        assert periods['first']['number'] is None
        assert periods['second']=={'month':'2026-11','number':2}
        saved[str(project.id)]=deepcopy(periods)
    repeat={**body,'months':['2026-12'],'period_number':3,'revision':state['revision']}
    prompt=http.post('/translation-statement-workspaces/import',json=repeat)
    assert prompt.status_code==409,prompt.text
    result=http.post('/translation-statement-workspaces/import',json={**repeat,'billing_adjustment_plan':prompt.json()['detail']['plan']})
    assert result.status_code==200,result.text
    for project in [first,second]:
        periods=db.get(TranslationProjectDocuments,project.id).quotation_data['_billing_period']['billing_periods']
        assert periods['first']==saved[str(project.id)]['first']
        assert periods['second']=={'month':'2026-12','number':3}


def test_stale_confirmation_and_multiple_output_months_do_not_assign(setup):
    http,db,clients,_,_,first,_=setup
    body={'client_id':str(clients[0].id),'project_months':['2026-10'],'months':['2026-11'],
          'order_ids':[str(first.id)],'period_number':2,'revision':0,'confirmed':True}
    response=http.post('/translation-statement-workspaces/import',json={**body,'billing_adjustment_plan':'stale'})
    assert response.status_code==409
    response=http.post('/translation-statement-workspaces/import',json={**body,'months':['2026-11','2026-12']})
    assert response.status_code==422


def test_drag_append_keeps_target_board_and_changes_only_dragged_project(setup):
    http,db,clients,_,_,first,second=setup
    from translation_document_requirements import TranslationProjectDocuments
    initial=http.post('/translation-statement-workspaces/import',json={'client_id':str(clients[0].id),'months':['2026-11'],'order_ids':[str(second.id)],'revision':0,'confirmed':True}).json()
    target=next(board for board in initial['documents'] if board['status']=='active')
    body={'client_id':str(clients[0].id),'months':['2026-11'],'project_months':['2026-10'],
          'order_ids':[str(first.id)],'board_id':target['id'],'append_to_board':True,'revision':initial['revision'],'confirmed':True}
    prompt=http.post('/translation-statement-workspaces/import',json=body)
    assert prompt.status_code==409,prompt.text
    saved=http.post('/translation-statement-workspaces/import',json={**body,'billing_adjustment_plan':prompt.json()['detail']['plan']})
    assert saved.status_code==200,saved.text
    active=[board for board in saved.json()['documents'] if board['status']=='active']
    assert len(active)==1 and active[0]['id']==target['id']
    assert len(active[0]['statement']['rows'])==2
    periods=db.get(TranslationProjectDocuments,first.id).quotation_data['_billing_period']['billing_periods']
    assert periods['first']['month']=='2026-10'
    assert periods['second']=={'month':'2026-11','number':None}
