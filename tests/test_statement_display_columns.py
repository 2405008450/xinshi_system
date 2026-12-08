from copy import deepcopy
from io import BytesIO
import json

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from pypdf import PdfReader

from statement_columns import COLUMNS,INFORMATION,hidden_columns
from customer_statements import excel_bytes
from statement_pdf import pdf_bytes
from tests.test_statement_branding_presentation import paper
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup,imported


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('special',[False,True])
@pytest.mark.parametrize('hidden',[[key] for key in COLUMNS]+[['received_date','project_name','workload'],list(COLUMNS)])
def test_independent_and_all_hidden_columns_in_pdf_and_excel(module,special,hidden):
    data=paper();data.update(module=module,settlement_scope='special' if special else 'standard',hidden_columns=hidden)
    data['rows'][0].update(project_name='单列隐藏项目XYZ',remarks='单列隐藏备注XYZ',unit_price='123.4567')
    original=deepcopy(data)
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    labels=['序号','订单日期' if module=='interpretation' else '需求日期' if module=='recruitment' else '来稿日期','职位名称' if module=='recruitment' else '项目名称',{'translation':'翻译方向','interpretation':'口译方向','annotation':'收费类型','recruitment':'职位／服务费类型'}[module],'入职人数／计价方式' if module=='recruitment' else '工作量（计价方式）','单价','小计','备注']
    assert [cell.value for cell in sheet[5] if cell.value is not None]==[label for key,label in zip(COLUMNS,labels) if key not in hidden]
    content=str([[cell.value for cell in row] for row in sheet])
    text=''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    assert 'CNY 10.00' in text and 'CNY 10.00' in content
    for key,value in [('project_name','单列隐藏项目XYZ'),('remarks','单列隐藏备注XYZ'),('unit_price','123.4567')]:
        assert (value in text)==(key not in hidden)
        assert (value in content)==(key not in hidden)
    assert len(sheet._images)==1
    assert data==original


@pytest.mark.parametrize('value',['{}','null','["unknown"]',['unknown'],['sequence']*(len(COLUMNS+INFORMATION)+1)])
def test_invalid_column_settings_rejected(value):
    with pytest.raises(HTTPException):hidden_columns(value)


def test_column_export_query_and_explicit_restore_all(setup):
    http,_,clients,_,_,project,_=setup
    state=imported(setup,['2026-10']);board=state['documents'][0]
    params={'revision':state['revision'],'board_ids':board['id'],'hidden_columns':json.dumps(['sequence','remarks'])}
    response=http.get(f'/translation-statement-workspaces/{clients[0].id}/excel',params=params)
    assert response.status_code==200,response.text
    sheet=load_workbook(BytesIO(response.content)).active
    assert sheet['A5'].value=='来稿日期' and '备注' not in [cell.value for cell in sheet[5]]
    response=http.get(f'/translation-statement-workspaces/{clients[0].id}/excel',params={**params,'hidden_columns':'[]'})
    assert load_workbook(BytesIO(response.content)).active['A5'].value=='序号'
    assert http.get(f'/translation-statement-workspaces/{clients[0].id}/pdf',params={**params,'hidden_columns':'["bad"]'}).status_code==422
