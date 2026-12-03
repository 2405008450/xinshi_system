from io import BytesIO
import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup
from tests.test_statement_branding_presentation import paper
from customer_statements import excel_bytes,statement_money
from statement_pdf import pdf_bytes


@pytest.mark.parametrize('precision,expected',[
    ({},('10.5556','20.56','30.56')),
    ({'unit_price_decimals':0,'subtotal_decimals':4,'total_decimals':1},('11','20.5556','30.6')),
    ({'unit_price_decimals':6,'subtotal_decimals':0,'total_decimals':3},('10.555550','21','30.556')),
])
def test_unit_subtotal_and_grand_total_use_independent_rounding_in_both_exports(precision,expected):
    data=paper();data.update(precision)
    data['rows'][0].update(unit_price='10.55555',subtotal='20.55555')
    data['totals']={'CNY':'30.55555'}
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    assert sheet['F6'].value=='CNY '+expected[0]
    assert sheet['G6'].value=='CNY '+expected[1]
    assert sheet['G7'].value=='CNY '+expected[2]
    text=''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    for value in expected:assert 'CNY '+value in text
    assert data['rows'][0]['unit_price']=='10.55555' and data['totals']['CNY']=='30.55555'


def test_generated_statement_remembers_all_three_precisions_and_query_validation(setup):
    http,_,clients,_,_,project,_=setup
    response=http.post('/translation-statement-workspaces/import',json={'project_id':str(project.id),'months':['2026-10'],'revision':0,'confirmed':True,'unit_price_decimals':4,'subtotal_decimals':1,'total_decimals':0})
    assert response.status_code==200,response.text
    state=response.json();board=state['documents'][0]
    for key,value in [('unit_price_decimals',4),('subtotal_decimals',1),('total_decimals',0)]:assert board['statement'][key]==value
    params={'revision':state['revision'],'board_ids':[board['id']],'unit_price_decimals':5,'subtotal_decimals':0,'total_decimals':3}
    response=http.get(f'/translation-statement-workspaces/{clients[0].id}/excel',params=params)
    assert response.status_code==200,response.text
    sheet=load_workbook(BytesIO(response.content)).active
    assert sheet['F6'].value=='CNY 100.00000'
    assert sheet['G6'].value=='CNY 123'
    assert sheet['G7'].value=='CNY 123.400'
    assert http.get(f'/translation-statement-workspaces/{clients[0].id}/pdf',params={**params,'unit_price_decimals':7}).status_code==422


def test_rounding_near_zero_matches_frontend_without_negative_zero():
    assert statement_money('-0.0004',3)=='0.000'
    assert statement_money('-0.0005',3)=='-0.001'


def test_zero_digits_are_valid_for_all_three_fields_in_status_and_generation(setup):
    http,_,clients,_,_,project,_=setup
    body={'project_id':str(project.id),'months':['2026-10'],'revision':0,'confirmed':True,'unit_price_decimals':0,'subtotal_decimals':0,'total_decimals':0,'amount_decimals':0}
    status=http.post(f'/translation-statement-workspaces/{clients[0].id}/generation-status',json=body)
    assert status.status_code==200,status.text
    generated=http.post('/translation-statement-workspaces/import',json=body)
    assert generated.status_code==200,generated.text
    statement=generated.json()['documents'][0]['statement']
    assert all(statement[key]==0 for key in ['unit_price_decimals','subtotal_decimals','total_decimals'])
