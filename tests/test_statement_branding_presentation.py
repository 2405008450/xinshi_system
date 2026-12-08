from base64 import b64encode
from io import BytesIO
from PIL import Image
from openpyxl import load_workbook
from pypdf import PdfReader
import pytest
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment
import customer_statements as statements
from statement_branding import StatementBranding
from statement_presentation import display
from tools.apply_statement_branding_migration import apply_migration


def logo():
    stream=BytesIO();Image.new('RGB',(240,60),(20,80,150)).save(stream,format='PNG')
    return 'data:image/png;base64,'+b64encode(stream.getvalue()).decode()


def paper():
    return dict(company=statements.COMPANY,title='对账单',client_name='演示客户有限公司',client_short_name='演示客户',sub_client_name='演示子客户',month='2026-11',issue_date='2026-12-03',rows=[dict(root_id='p',task_id='p',line_id='l',order_no='TP-261101-001',received_date='2026-11-01',project_name='演示项目',language_pair='中英',quantity=1,basis='字',unit_price='10',subtotal='10.00',currency='CNY',unit_label='含税',remarks='客户备注',sub_client_name='演示子客户')],totals={'CNY':'10.00'},pending=[],settings={},private_settings_available=False,tax_included=True,logo_image=logo())


def test_logo_settings_revision_isolation_and_repeatable_migration(context,monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    http,db,*_=context
    apply_migration(db.connection());apply_migration(db.connection())
    old=http.get('/customer-statement-settings',params={'subject_key':'guangzhou'}).json()
    assert old['logo_settings_available'] and old['logo_image'] is None
    body={key:old[key] for key in ['revision','company','bank_name','account_name','account_number','stamp_image','logo_revision']}
    body['logo_image']=logo()
    response=http.put('/customer-statement-settings',params={'subject_key':'guangzhou'},json=body)
    assert response.status_code==200,response.text
    assert response.json()['logo_image'].startswith('data:image/png;base64,')
    assert db.get(StatementBranding,'guangzhou').revision==1
    assert http.get('/customer-statement-settings',params={'subject_key':'shanghai'}).json()['logo_image'] is None
    assert http.put('/customer-statement-settings',params={'subject_key':'guangzhou'},json=body).status_code==409


def test_company_logo_independent_of_account_stamp_and_subject(context,monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    http,db,*_=context
    original=http.get('/customer-statement-settings',params={'subject_key':'guangzhou'}).json()
    body={'logo_image':logo(),'logo_revision':0}
    result=http.put('/company-logo-settings',params={'subject_key':'guangzhou'},json=body)
    assert result.status_code==200,result.text
    assert result.json()['logo_revision']==1
    after=http.get('/customer-statement-settings',params={'subject_key':'guangzhou'}).json()
    for key in ['revision','bank_name','account_name','account_number','stamp_image']:assert after[key]==original[key]
    assert http.get('/company-logo-settings',params={'subject_key':'shanghai'}).json()['logo_image'] is None
    assert http.put('/company-logo-settings',params={'subject_key':'guangzhou'},json=body).status_code==409
    assert http.put('/company-logo-settings',json={'logo_image':'data:bad','logo_revision':1}).status_code==422
    assert http.put('/company-logo-settings',json={'logo_image':None,'logo_revision':1}).json()['logo_image'] is None


def test_company_logo_settings_permissions_and_environment(context,monkeypatch):
    http,db,clients,granted,*_=context
    monkeypatch.setenv('APP_ENV','development')
    assert http.get('/company-logo-settings').status_code==403
    monkeypatch.setenv('APP_ENV','production');granted.discard('clients:write')
    assert http.get('/company-logo-settings').status_code==200
    assert http.put('/company-logo-settings',json={'logo_image':None,'logo_revision':0}).status_code==403


@pytest.mark.parametrize('name_mode,child_mode',[('full','hidden'),('short','header'),('full','column')])
def test_customer_display_and_logo_are_consistent_in_excel_and_pdf(name_mode,child_mode):
    original=paper();original['rows'][0]['project_name']='演示子客户-演示项目';data=display(original,name_mode,child_mode)
    assert original['client_name']=='演示客户有限公司'
    assert data['client_name']==('演示客户' if name_mode=='short' else '演示客户有限公司')
    assert bool(data['sub_client_name'])==(child_mode=='header')
    workbook=load_workbook(BytesIO(statements.excel_bytes(data)));sheet=workbook.active
    headings=[cell.value for cell in sheet[5]]
    assert ('子客户名称' in headings)==(child_mode=='column')
    if child_mode=='column':assert headings[-2:]==['子客户名称','备注']
    if child_mode=='hidden':assert '演示子客户' not in str([[cell.value for cell in row] for row in sheet])
    assert len(sheet._images)==1
    image=sheet._images[0];assert image.anchor._from.row==0 and image.width/image.height==4
    from statement_pdf import pdf_bytes
    pdf=PdfReader(BytesIO(pdf_bytes([data])))
    assert pdf.pages[0].images
    text=''.join(page.extract_text() for page in pdf.pages)
    assert ('子客户名称' in text)==(child_mode=='column')
    if child_mode=='hidden':assert '演示子客户' not in text


@pytest.mark.parametrize('digits,expected',[(0,'11'),(2,'10.56'),(4,'10.5550'),(6,'10.555000')])
def test_selected_digits_round_half_up_in_both_exports(digits,expected):
    data=paper();data['amount_decimals']=digits
    data['rows'][0].update(unit_price='10.555',subtotal='10.555')
    data['totals']={'CNY':'10.555'}
    sheet=load_workbook(BytesIO(statements.excel_bytes(data))).active
    text=str([[cell.value for cell in row] for row in sheet])
    assert f'CNY {expected}' in text
    from statement_pdf import pdf_bytes
    pdf=PdfReader(BytesIO(pdf_bytes([data])))
    assert f'CNY {expected}' in ''.join(page.extract_text() for page in pdf.pages)
    assert data['rows'][0]['subtotal']=='10.555'


def test_annotation_statement_date_heading_in_excel_and_pdf():
    data=paper();data['module']='annotation'
    workbook=load_workbook(BytesIO(statements.excel_bytes(data)))
    values=[cell.value for row in workbook.active for cell in row]
    assert '需求日期' in values and '来稿日期' not in values
    from statement_pdf import pdf_bytes
    text='\n'.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    assert '需求日期' in text and '来稿日期' not in text
