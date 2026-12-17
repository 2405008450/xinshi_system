"""特殊结算单独立快照；仅在隔离数据库验证。"""
from copy import deepcopy
from tests.test_customer_statement_workspace import setup,change
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment
from translation_document_requirements import save as save_documents
import customer_statement_workspace as service


def generate(setup,state=None,board=None):
    http,db,clients,_,actor,first,_=setup
    save_documents(db,first,payment_method='special',actor_id=actor.id);db.commit()
    result=http.post('/translation-statement-workspaces/import',json=dict(client_id=str(clients[0].id),months=['2026-10'],revision=state['revision'] if state else 0,scope='customer',confirmed=True,settlement_scope='special',board_id=board))
    assert result.status_code==200,result.text
    return result.json()


def test_same_month_regeneration_only_counts_active_statement(setup):
    http,db,clients,_,actor,first,_=setup
    state=generate(setup)
    board=state['documents'][0]
    fields=dict(board_id=board['id'],row_id=board['statement']['rows'][0]['_row_id'],fields={'subtotal':'999.00','remarks':'仅本单备注'})
    assert change(setup,state,'edit_row',fields,expected=422,reason='  ')['detail']['code']=='special_difference_reason'
    state=change(setup,state,'edit_row',fields,reason='另计加急费')
    assert state['documents'][0]['fee_summary']==dict(original={'CNY':'123.40'},actual={'CNY':'999.00'},difference={'CNY':'875.60'},pending=False,reason='另计加急费')
    from special_settlement_amounts import apply_revenue
    entry=dict(id='translation:'+str(first.id),client_id=str(clients[0].id),module='translation',special=True,order_no=first.order_no,project_name=first.project_name)
    apply_revenue(db,[entry])
    assert entry['billing_totals']=={'CNY':'999.00'}
    from translation_revenue import router as revenue_router
    http.app.include_router(revenue_router)
    revenue=http.get('/translation-revenue',params=dict(anchor='2026-10-15',project_type='translation',client_id=str(clients[0].id)))
    assert revenue.json()['overall']['amount']=='999.00',revenue.text
    from tests.test_finance_settlement_ledger import query
    audit=query(setup,billing_months=['2026-10'])
    assert audit['settlement_summary']['billing_totals']==entry['billing_totals']
    from invoice_settlement_units import ledger
    units=ledger(db,actor,'translation',client_id=clients[0].id)
    assert next(unit for unit in units if unit.get('ledger_board_id')==board['id'])['ledger_amounts']==entry['billing_totals']
    assert service.source.finance.read(db,first.id)['item'].get('customer_explanation','')!='仅本单备注'
    refreshed=http.get(f"/translation-statement-workspaces/{clients[0].id}",params={'settlement_scope':'special'}).json()
    assert refreshed['documents'][0]['statement']['rows'][0]['remarks']=='仅本单备注'
    assert refreshed['documents'][0]['fee_summary']['reason']=='另计加急费'
    assert http.get(f"/translation-statement-workspaces/{clients[0].id}/special-payment/2026-10").json()['actual_totals']==entry['billing_totals']
    assert service.source.finance.read(db,first.id)['item']['billing_totals']=={'CNY':'123.40'}
    state=generate(setup,state)
    assert sum(board['status']=='active' for board in state['documents'])==1
    apply_revenue(db,[entry])
    assert entry['billing_totals']=={'CNY':'123.40'}


def test_special_new_board_has_no_period_and_invoice_is_board_local(setup):
    state=generate(setup);board=state['documents'][0]
    state=change(setup,state,'create_board',{'board_id':board['id'],'name':'另一份'})
    assert [board['period_number'] for board in state['documents']]==[None,None]
    state=change(setup,state,'set_special_invoice',dict(board_id=board['id'],status='issued',proofs='本单发票',subject_key='shenzhen'))
    assert state['payload']['boards'][0]['invoice']['proofs']=='本单发票'
    assert 'invoice' not in state['payload']['boards'][1]
    assert state['payload']['boards'][0]['invoice']['updated_at'].endswith('+08:00')


def test_invoice_preview_uses_statement_amount_and_rejects_stale_document(setup):
    import invoice_workflow
    from tools.apply_invoice_parties_migration import apply_migration
    http,db,clients,_,actor,first,_=setup
    apply_migration(db.connection());db.commit();http.app.include_router(invoice_workflow.router)
    state=generate(setup);board=state['documents'][0]
    line=board['statement']['rows'][0]
    state=change(setup,state,'edit_row',dict(board_id=board['id'],row_id=line['_row_id'],fields={'subtotal':'333.00'}),reason='协商金额')
    ref=dict(client_id=state['client_id'],board_id=board['id'],revision=state['revision'])
    data=dict(project_ids=[str(first.id)],statement_refs=[ref],settlement_scope='special')
    response=http.post('/invoice-workflow/requests/preview',json=data)
    assert response.status_code==200,response.text
    assert response.json()['statements'][0]['totals']=={'CNY':'333.00'}
    assert response.json()['projects'][0]['totals']=={'CNY':'333.00'}
    from uuid import uuid4
    db.merge(invoice_workflow.InvoiceSettings(key='invoice',user_ids=[str(actor.id)],revision=1));db.commit()
    sent=http.post('/invoice-workflow/requests/batch',json={**data,'subject_key':'guangzhou','invoice_type':'electronic_normal','settings_revision':1,'expected_user_ids':[str(actor.id)],'idempotency_key':str(uuid4())})
    assert sent.status_code==200,sent.text
    assert sent.json()['snapshot']['statements'][0]['totals']=={'CNY':'333.00'}
    listed=http.get('/translation-statement-workspaces/special-invoice-documents',params={'client_id':state['client_id']})
    assert listed.status_code==200,listed.text
    assert listed.json()['items'][0]['totals']=={'CNY':'333.00'}
    # Sending now also records the IR event in the authoritative special invoice.
    state['revision']=db.get(service.StatementWorkspace,clients[0].id).revision
    state=change(setup,state,'rename_board',dict(board_id=board['id'],name='新版'))
    assert http.post('/invoice-workflow/requests/preview',json=data).status_code==409


def test_restore_removed_project_preserves_edits_and_other_later_changes(setup):
    http,db,clients,_,actor,first,_=setup
    state=generate(setup);state=change(setup,state,'create_board',dict(board_id=state['documents'][0]['id'],name='新单'))
    board,other=state['documents'];line=board['statement']['rows'][0]
    state=change(setup,state,'edit_row',dict(board_id=board['id'],row_id=line['_row_id'],fields={'subtotal':'777.00','remarks':'删除前备注'}),reason='补收')
    task_id=next(uid for uid,task in state['payload']['tasks'].items() if task['board_id']==board['id'])
    state=change(setup,state,'remove_special_projects',dict(board_id=board['id'],task_ids=[task_id]))
    archived=state['payload']['boards'][0]['removed_projects'][0]
    assert archived['actor_name'] and archived['removed_at'].endswith('+08:00')
    state=change(setup,state,'rename_board',dict(board_id=other['id'],name='删除后另外修改的名称'))
    result=http.post(f"/translation-statement-workspaces/{clients[0].id}/actions",params={'settlement_scope':'special'},json={'revision':state['revision'],'action':'restore_special_projects','difference_reason':'恢复原补收','data':{'board_id':board['id'],'removed_project_ids':[archived['id']]},'confirmed':True})
    assert result.status_code==200,result.text
    restored=result.json()
    assert restored['documents'][0]['statement']['totals']=={'CNY':'777.00'}
    assert restored['documents'][0]['statement']['rows'][0]['remarks']=='删除前备注'
    assert restored['documents'][1]['name']=='删除后另外修改的名称'
    assert restored['payload']['boards'][0]['removed_projects']==[]
    assert task_id in restored['payload']['tasks']
    duplicate=http.post(f"/translation-statement-workspaces/{clients[0].id}/actions",json={'revision':restored['revision'],'action':'restore_special_projects','data':{'board_id':board['id'],'removed_project_ids':[archived['id']]},'confirmed':True})
    assert duplicate.status_code==409


def test_removed_project_cannot_restore_duplicate_after_adding_again(setup):
    http,_,clients,*_=setup
    state=generate(setup);board=state['documents'][0]
    task_id=next(iter(state['payload']['tasks']))
    state=change(setup,state,'remove_special_projects',dict(board_id=board['id'],task_ids=[task_id]))
    archived=state['payload']['boards'][0]['removed_projects'][0]
    state=generate(setup,state,board['id'])
    result=http.post(f"/translation-statement-workspaces/{clients[0].id}/actions",json={'revision':state['revision'],'action':'restore_special_projects','data':{'board_id':board['id'],'removed_project_ids':[archived['id']]},'confirmed':True})
    assert result.status_code==409
    assert len(state['payload']['tasks'])==1
