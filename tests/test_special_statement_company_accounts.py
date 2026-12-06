from io import BytesIO
import pytest
from openpyxl import load_workbook
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project
from tests.test_finance_account_profiles import workspace,data
import customer_statements as statements
import customer_statement_workspace as work
from statement_collection_accounts import snapshot


@pytest.mark.parametrize('subject',['guangzhou','shenzhen','shanghai'])
@pytest.mark.parametrize('action',['select_collection_account','edit_document'])
def test_special_statement_selects_company_snapshot_and_exports(workspace,subject,action):
    http,db,granted,user=workspace
    granted.add('projects:write')
    body=data()
    assert http.put('/finance/collection-accounts/companies/'+subject,json=body).status_code==200
    if subject!='guangzhou':assert http.put('/finance/collection-accounts/companies/guangzhou',json=data()).status_code==200
    choices=http.get('/finance/collection-accounts/statement-options',params={'include_companies':True}).json()['items']
    assert [row['id'] for row in choices[:3]]==['company:guangzhou','company:shenzhen','company:shanghai']
    assert next(row for row in choices if row['id']=='company:'+subject)['available']
    assert 'DEMO-ONLY' not in str(choices)
    with pytest.raises(Exception) as blocked:snapshot(db,'company:'+subject)
    assert blocked.value.status_code==422
    from models import Client
    from translation_document_requirements import save
    owner=project(db,db.query(Client).first(),month='2026-11',fixed=True)
    save(db,owner,payment_method='special',statement_required=True,actor_id=user.id);db.commit()
    http.app.include_router(work.router)
    state=http.post('/translation-statement-workspaces/import',json={'project_id':str(owner.id),'months':['2026-11'],'revision':0,'confirmed':True,'settlement_scope':'special'})
    assert state.status_code==200,state.text
    board=state.json()['documents'][0]['id']
    url=f'/translation-statement-workspaces/{owner.client_id}'
    choice={'choice':'company:'+subject} if action=='select_collection_account' else {'fields':{'collection_account_choice':'company:'+subject}}
    state=http.post(url+'/actions',params={'settlement_scope':'special'},json={'revision':state.json()['revision'],'action':action,'data':{'board_id':board,**choice},'confirmed':True})
    assert state.status_code==200,state.text
    paper=state.json()['documents'][0]['statement']
    assert paper['collection_company_choices']
    assert paper['personal_collection_account']['subject_key']==subject
    assert paper['personal_collection_account']['account_number']=='DEMO-ONLY'
    exported=http.get(url+'/excel',params={'board_ids':board,'revision':state.json()['revision'],'settlement_scope':'special'})
    assert exported.status_code==200
    assert 'DEMO-ONLY' in str(list(load_workbook(BytesIO(exported.content)).active.values))
    from statement_pdf import pdf_bytes
    from pypdf import PdfReader
    assert 'DEMO-ONLY' in ''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([paper]))).pages)
    body.update(revision=1,account_number='CHANGED')
    assert http.put('/finance/collection-accounts/companies/'+subject,json=body).status_code==200
    assert paper['personal_collection_account']['account_number']=='DEMO-ONLY'
