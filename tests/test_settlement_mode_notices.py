from copy import deepcopy
from io import BytesIO
from openpyxl import load_workbook
from pypdf import PdfReader
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup,imported,change
import translation_customer_finance as finance
import customer_statement_workspace as workspace
from translation_statement_mode_notice import board_notices


def test_mode_switch_returns_active_bill_notice_and_void_bill_keeps_red_text(setup):
    http,db,clients,granted,user,project,_=setup
    state=imported(setup,['2026-10']);board=state['documents'][0]
    from translation_document_requirements import save
    save(db,project,payment_method='individual',actor_id=user.id);db.commit()
    http.app.include_router(finance.router)
    current=http.get(f'/translation-customer-finance/project/{project.id}').json()
    response=http.put(f'/translation-customer-finance/project/{project.id}',json={'version':current['version'],'order_id':str(project.id),'documents_only':True,'payment_method':'monthly'})
    assert response.status_code==200,response.text
    notice=response.json()['settlement_mode_notice']
    assert notice['boards'][0]['board_id']==board['id']
    state=http.get(f'/translation-statement-workspaces/{clients[0].id}').json()
    paper=next(item['statement'] for item in state['documents'] if item['id']==board['id'])
    assert paper['settlement_mode_notices'] and project.order_no in paper['settlement_mode_notices'][0]['message']
    generation=db.query(workspace.StatementWorkspaceHistory).filter_by(client_id=clients[0].id).all()
    record=next(row for row in generation if row.changes.get('generation',{}).get('documents'))
    original=deepcopy(record.changes)
    for path in ('generation-versions','historical-versions'):
        response=http.get(f'/translation-statement-workspaces/{clients[0].id}/{path}/{record.id}')
        assert response.status_code==200,response.text
        assert response.json()['documents'][0]['statement']['settlement_mode_notices']
    assert record.changes==original
    before=deepcopy(state['payload']['tasks'])
    state=change(setup,state,'set_board_status',{'board_id':board['id'],'status':'void'})
    snapshot=state['payload'];stored=next(item for item in snapshot['boards'] if item['id']==board['id'])
    assert board_notices(db,stored,[line for task in snapshot['tasks'].values() for line in task['rows']])
    assert state['payload']['tasks']==before
    regenerated={**stored,'generated_at':'2099-01-01T00:00:00+08:00'}
    assert not board_notices(db,regenerated,paper['rows'])
    from customer_statements import excel_bytes
    from statement_pdf import pdf_bytes
    sheet=load_workbook(BytesIO(excel_bytes(paper))).active
    cells=[cell for row in sheet for cell in row if cell.value and '需要重新生成对账单' in str(cell.value)]
    assert cells and cells[0].font.color.rgb.endswith('DC2626')
    assert '需要重新生成对账单' in ''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([paper]))).pages)
