"""独立显示开关只改变预览/导出，不改原始客户、金额与账户资料。"""
from copy import deepcopy
from io import BytesIO
import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from tests.test_statement_branding_presentation import paper
from statement_presentation import display
from statement_columns import COLUMNS,INFORMATION,hidden_columns
import customer_statements as statements
from statement_pdf import pdf_bytes


LABELS={'statement_number':'VISIBLE-NUMBER','billing_month':'账单月份','tax_label':'含税','issue_date':'账单日期','account_information':'ACCOUNT-TEST-001'}


def sample(module):
    data=paper();data.update(module=module,statement_number='VISIBLE-NUMBER',private_settings_available=True,settings={'bank_name':'BANK-TEST','account_name':'OWNER-TEST','account_number':'ACCOUNT-TEST-001'})
    return data


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('field',list(INFORMATION))
def test_information_switches_independent_in_pdf_and_excel(module,field):
    original=sample(module);original['hidden_columns']=[field];before=deepcopy(original)
    sheet=load_workbook(BytesIO(statements.excel_bytes(original))).active
    excel='\n'.join(str(value) for row in sheet.values for value in row if value is not None)
    pdf=PdfReader(BytesIO(pdf_bytes([original])));text='\n'.join(page.extract_text() for page in pdf.pages)
    for output in (excel,text):
        assert LABELS[field] not in output
        for key,label in LABELS.items():
            if key!=field:assert label in output,(field,key,output)
        assert '10.00' in output
    assert original==before
    assert sheet._images and pdf.pages[0].images


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('hide_columns',[False,True])
def test_hidden_customer_and_all_information_keep_totals_and_original_values(module,hide_columns):
    original=sample(module);data=display(original,'hidden','hidden')
    data['hidden_columns']=list(INFORMATION)+(list(COLUMNS) if hide_columns else [])
    sheet=load_workbook(BytesIO(statements.excel_bytes(data))).active
    excel=str([[cell.value for cell in row] for row in sheet])
    text='\n'.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    for output in (excel,text):
        assert original['client_name'] not in output
        assert all(label not in output for label in LABELS.values())
        assert '10.00' in output
    assert original['settings']['account_number']=='ACCOUNT-TEST-001'
    assert original['client_name']=='演示客户有限公司'
    restored=display(data,'full','header');assert restored['client_name']==original['client_name']
    assert hidden_columns(list(COLUMNS)+list(INFORMATION))==list(COLUMNS)+list(INFORMATION)
