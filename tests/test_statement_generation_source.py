from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment


def test_preview_and_direct_generation_history_are_distinct_and_persist(setup):
    http,db,clients,_,_,first,_=setup
    path=f'/translation-statement-workspaces/{clients[0].id}/generation-status'
    body={'client_id':str(clients[0].id),'months':['2026-10'],
          'order_ids':[str(first.id)],'confirmed':True,'revision':0,'generation_source':'preview'}
    initial=http.post('/translation-statement-workspaces/import',json=body)
    assert initial.status_code==200,initial.text
    assert http.post(path,json=body).json()=={
        'exists':True,'preview_generated':True,'direct_generated':False}
    assert http.post(path,json={**body,'order_ids':[],'board_id':'other-focus'}).json()['exists'] is True
    assert http.post(path,json={**body,'period_number':2}).json()['exists'] is False
    assert http.post(path,json={**body,'months':['2026-11']}).json()['exists'] is False
    again=http.post('/translation-statement-workspaces/import',json={
        **body,'revision':initial.json()['revision'],'generation_source':'direct'})
    assert again.status_code==200,again.text
    assert http.post(path,json=body).json()=={
        'exists':True,'preview_generated':True,'direct_generated':True}
    invalid=http.post('/translation-statement-workspaces/import',json={
        **body,'generation_source':'invalid'})
    assert invalid.status_code==422
