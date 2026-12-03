"""只使用隔离SQLite，单据日期和显示偏好不修改项目。"""
from copy import deepcopy
from io import BytesIO
from uuid import uuid4
import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from pypdf import PdfReader
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup,imported,change
from tests.test_statement_branding_presentation import paper
from customer_statements import excel_bytes
from statement_pdf import pdf_bytes


@pytest.mark.parametrize('action',['edit_row','edit_document'])
def test_translation_date_requires_reason_and_is_local_to_document(setup,action):
    http,db,clients,_,_,project,_=setup
    original=project.customer_reception_time
    state=imported(setup,['2026-10']);board=state['documents'][0];row=board['statement']['rows'][0]
    def body(fields):
        value={'board_id':board['id']}
        value.update({'rows':[{'row_id':row['_row_id'],'fields':fields}]} if action=='edit_document' else {'row_id':row['_row_id'],'fields':fields})
        return value
    change(setup,state,action,body({'received_date':'2026-12-01'}),expected=422)
    state=change(setup,state,action,body({'received_date':'2026-12-01','received_date_reason':'按客户确认的实际收稿日调整'}))
    line=state['documents'][0]['statement']['rows'][0]
    assert line['received_date']=='2026-12-01' and line['received_date_reason']=='按客户确认的实际收稿日调整'
    assert project.customer_reception_time==original
    state=change(setup,state,'edit_board',{'board_id':board['id'],'fields':{'workload_display':'quantity'}})
    assert state['documents'][0]['statement']['workload_display']=='quantity'
    saved=http.get(f'/translation-statement-workspaces/{clients[0].id}').json()
    assert saved['documents'][0]['statement']['rows'][0]['received_date_reason']==line['received_date_reason']


@pytest.mark.parametrize('mode',['monthly','special'])
@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_other_modules_date_and_workload_modes_persist_without_project_changes(environment,monkeypatch,module,mode):
    from models import Client
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    import interpretation_customer_finance as finance
    import interpretation_statement_workspace as service
    import business_finance_source as sources
    db,(actor,*_)=environment
    monkeypatch.setattr(finance,'user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-DATE-DEMO',client_name='日期显示测试客户')
    Model={'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject}[module]
    project=Model(id=uuid4(),order_no='DEMO-DATE-001',project_name='日期显示演示项目',client_id=client.id)
    db.add_all([client,project]);db.flush()
    statement=paper();statement['module']=module;statement['rows'][0]['root_id']=str(project.id)
    group=f'{module}:{mode}:{client.id}'
    board={'id':'b','group':group,'status':'active','name':'演示对账单','number':'DEMO-001','months':['2026-11'],'period_number':1,'statement':statement,'removed_projects':[]}
    storage=finance.InterpretationCustomerFinance(client_id=client.id,revision=1,payload={'_oral_workspace':{'revision':1,'boards':[board],'pending':[],'history':[]}})
    db.add(storage);db.commit();project_before=project.project_name
    token=sources.MODULE.set(module)
    try:
        def write(action,data,revision=1):return service.write(project.id,service.Write(revision=revision,mode=mode,action=action,board_id='b',data=data),db,actor)
        with pytest.raises(HTTPException):write('edit_row',{'row_id':'l','fields':{'received_date':'2026-12-02'}})
        with pytest.raises(HTTPException):write('edit_row',{'row_id':'l','fields':{'received_date':'2026-02-30','received_date_reason':'错误日期'}})
        result=write('edit_row',{'row_id':'l','fields':{'received_date':'2026-12-02','received_date_reason':'客户确认实际来稿日期'}})
        assert result['documents'][0]['statement']['rows'][0]['received_date_reason']=='客户确认实际来稿日期'
        result=write('edit_header',{'workload_display':'basis'},result['revision'])
        assert result['documents'][0]['statement']['workload_display']=='basis'
        assert result['history'][0]['action']=='edit_header' and project.project_name==project_before
        exported=service.export(project.id,'b',format='excel',db=db,user=actor,unit_price_decimals=4,subtotal_decimals=0,total_decimals=3)
        sheet=load_workbook(BytesIO(exported.body)).active
        assert sheet['E6'].value=='CNY 10.0000'
        assert sheet['F6'].value=='CNY 10'
        assert sheet['F7'].value=='CNY 10.000'
    finally:sources.MODULE.reset(token)


@pytest.mark.parametrize('mode,expected',[('all','98765\n演示统计方式'),('quantity','98765'),('basis','演示统计方式'),('hidden','')])
def test_date_reason_and_workload_visibility_match_excel_and_pdf(mode,expected):
    data=paper();data['workload_display']=mode
    data['rows'][0].update(received_date='2026-12-02',received_date_reason='客户确认收稿日期',quantity=98765,basis='演示统计方式')
    original=deepcopy(data)
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    assert sheet['A6'].value=='2026-12-02\n调整事由：客户确认收稿日期'
    assert (sheet['D6'].value or '')==expected
    text=''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    text=''.join(text.split())
    assert '客户确认收稿日期' in text
    assert ('98765' in text)==(mode in ('all','quantity'))
    assert ('演示统计方式' in text)==(mode in ('all','basis'))
    assert data==original
