"""不含税选个人银行/微信/支付宝/现金；快照、权限、导出和隐私隔离。"""
import json
from io import BytesIO
from uuid import UUID
from openpyxl import load_workbook
from pypdf import PdfReader
import pytest
from tests.test_finance_account_profiles import workspace,data
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment
from tests.test_statement_branding_presentation import logo
import finance_account_profiles as profiles
import business_options as options
from statement_collection_accounts import snapshot,account_view
from statement_presentation import display
from tests.test_statement_information_display import sample
import customer_statements as statements
from statement_pdf import pdf_bytes


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('kind',['unselected','bank','wallet','cash'])
def test_untaxed_never_exports_company_account_and_uses_selected_snapshot(module,kind):
    paper=sample(module);paper['tax_included']=False;paper['rows'][0]['unit_label']='不含税'
    if kind=='bank':paper['personal_collection_account']={'kind':'bank','name':'演示个人银行','bank_name':'PERSONAL BANK','account_name':'PERSONAL OWNER','account_number':'PERSONAL-001'}
    elif kind=='wallet':paper['personal_collection_account']={'kind':'wallet','name':'演示微信','image':logo()}
    elif kind=='cash':paper['personal_collection_account']={'kind':'cash','name':'现金'}
    for hidden in ([],['sequence','issue_date']):
        paper['hidden_columns']=hidden
        sheet=load_workbook(BytesIO(statements.excel_bytes(paper))).active
        excel=str([[cell.value for cell in row] for row in sheet]);pdf=PdfReader(BytesIO(pdf_bytes([paper])));text=''.join(page.extract_text() for page in pdf.pages)
        for output in (excel,text):
            assert 'ACCOUNT-TEST-001' not in output and 'BANK-TEST' not in output
            assert ('PERSONAL-001' if kind=='bank' else '演示微信' if kind=='wallet' else '现金' if kind=='cash' else '请选择个人收款信息') in output
        if kind=='wallet':assert len(sheet._images)==2 and pdf.pages[0].get_contents().get_data().count(b' Do')>=2
    paper['hidden_columns']=['account_information']
    assert len(load_workbook(BytesIO(statements.excel_bytes(paper))).active._images)==1
    paper['hidden_columns']=[];paper['tax_included']=True;paper['rows'][0]['unit_label']='含税'
    assert account_view(paper)['account_number']=='ACCOUNT-TEST-001'


def test_personal_choices_expose_names_not_account_numbers_and_snapshot_is_independent(workspace):
    http,db,granted,user=workspace
    item=http.post('/finance/collection-accounts/personal',json={'name':'演示个人账户','account_type':'bank'}).json();key=item['id']
    body=data(account_type='bank');body['revision']=1
    assert http.put('/finance/collection-accounts/personal/'+key,json=body).status_code==200
    choices=http.get('/finance/collection-accounts/statement-options');assert choices.status_code==200
    assert 'DEMO-ONLY' not in choices.text and choices.json()['items'][-1]['id']=='cash'
    first=snapshot(db,key);assert first['account_number']=='DEMO-ONLY' and 'notes' not in first and 'attachments' not in first
    body['revision']=2;body['account_number']='CHANGED';http.put('/finance/collection-accounts/personal/'+key,json=body)
    assert first['account_number']=='DEMO-ONLY' and snapshot(db,key)['account_number']=='CHANGED'
    option=db.get(options.BusinessOption,UUID(key));option.active=False;db.commit()
    with pytest.raises(Exception) as blocked:snapshot(db,key)
    assert blocked.value.status_code==422


def test_wallet_snapshot_uses_first_valid_picture_not_other_attachments(workspace):
    http,db,*_=workspace
    item=http.post('/finance/collection-accounts/personal',json={'name':'演示钱包','account_type':'wallet'}).json()
    body=data(account_type='wallet');body.update(revision=1,bank_name='',account_name='',account_number='',attachments=[{'name':'readme.txt','content':'dGVzdA=='},{'name':'qr.png','content':logo().split(',',1)[1]}])
    assert http.put('/finance/collection-accounts/personal/'+item['id'],json=body).status_code==200
    saved=snapshot(db,item['id']);assert saved['kind']=='wallet' and saved['image'].startswith('data:image/png;base64,') and 'notes' not in saved


def test_empty_personal_bank_is_not_selectable(workspace):
    http,db,*_=workspace
    choices=http.get('/finance/collection-accounts/statement-options').json()['items']
    bank=next(row for row in choices if row['name']=='赵震锋招行');assert not bank['available']
    with pytest.raises(Exception) as missing:snapshot(db,bank['id'])
    assert missing.value.status_code==422
