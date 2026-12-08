from copy import deepcopy
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from statement_presentation import month_label
from customer_statements import excel_bytes
from statement_pdf import pdf_bytes
from tests.test_statement_branding_presentation import paper
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup,imported,change


@pytest.mark.parametrize('raw,expected',[
    ('2026-10 · 未分账期','2026年10月'),
    ('2026-10 · 未分账期、2026-11 · 未分账期（合并账期）','2026年10-11月'),
    ('2026-10、2026-11、2026-12（合并账单）','2026年10-12月份'),
    ('2026-10、2026-12','2026年10、12月'),
    ('2026-12、2027-01','2026年12月、2027年1月'),
    ('2026-10、2026-11 · 第 2 期','2026年10-11月 · 第2期'),
    ('客户约定结算月份','客户约定结算月份'),
])
def test_month_display_compacts_only_real_contiguous_months(raw,expected):
    assert month_label({'month':raw})==expected


def test_numbered_periods_stay_associated_with_their_months():
    data={'month':'2026-10 · 第 1 期、2026-11 · 未分账期（合并账期）','billing_periods':[{'month':'2026-10','period_number':1},{'month':'2026-11','period_number':None}]}
    before=deepcopy(data)
    assert month_label(data)=='2026年10月 · 第1期、2026年11月'
    assert data==before


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
@pytest.mark.parametrize('special',[False,True])
def test_serials_month_footer_border_and_internal_time_in_exports(module,special):
    data=paper();data.update(module=module,settlement_scope='special' if special else 'standard')
    data['month']='2026-10 · 未分账期、2026-11 · 未分账期（合并账期）'
    data['generated_at']='2026-12-03T23:45:56+08:00'
    data['rows']=[{**data['rows'][0],'project_name':f'序号测试{i}'} for i in range(1,4)]
    sheet=load_workbook(BytesIO(excel_bytes(data))).active
    headings=[cell.value for cell in sheet[5]]
    assert headings[:2]==['序号','订单日期' if module=='interpretation' else '需求日期' if module=='recruitment' else '来稿日期']
    assert headings[3]=={'translation':'翻译方向','interpretation':'口译方向','annotation':'收费类型','recruitment':'职位／服务费类型'}[module]
    assert [str(sheet.cell(row,1).value) for row in range(6,9)]==['1','2','3']
    assert getattr(sheet['A9'].border.left,'style',None) is None and getattr(sheet['A9'].border.bottom,'style',None) is None
    assert sheet['G9'].border.bottom.style=='thin'
    content=str([[cell.value for cell in row] for row in sheet])
    assert '2026年10-11月' in content and '未分账期' not in content
    text=''.join(page.extract_text() for page in PdfReader(BytesIO(pdf_bytes([data]))).pages)
    assert '序号' in text and '2026年10-11月' in text and '未分账期' not in text
    assert '23:45:56' not in text+content and '账单生成时间' not in text+content


def test_generated_time_is_recorded_and_not_changed_by_renaming(setup):
    state=imported(setup,['2026-10']);board=state['documents'][0]
    generated=board['generated_at'];assert generated.endswith('+08:00')
    state=change(setup,state,'rename_board',{'board_id':board['id'],'name':'调整名称'})
    assert state['documents'][0]['generated_at']==generated
    assert 'generated_at' not in state['documents'][0]['statement']


def test_legacy_board_time_comes_from_history_without_writing_payload(setup):
    import customer_statement_workspace as workspace
    state=imported(setup,['2026-10']);http,db,clients,*_=setup
    row=db.get(workspace.StatementWorkspace,clients[0].id)
    payload=deepcopy(row.payload)
    for board in payload['boards']:board.pop('generated_at',None)
    row.payload=payload;db.commit()
    times=workspace.board_generated_times(db,row)
    assert times[state['documents'][0]['id']].endswith('+08:00')
    assert 'generated_at' not in row.payload['boards'][0]


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_other_modules_recover_original_generation_time_from_audit(module):
    from types import SimpleNamespace
    from interpretation_statement_workspace import result
    data=paper();data['module']=module
    board={'id':'b','number':'B-001','name':'账单','group':'g','months':['2026-11'],'statement':data,'status':'active'}
    generated='2026-12-03T10:20:30+08:00'
    history=[{'id':'h1','group':'g','revision':1,'created_at':generated,'before':[]},{'id':'h2','group':'g','revision':2,'created_at':'2026-12-03T12:00:00+08:00','before':[deepcopy(board)]}]
    ws={'revision':2,'boards':[board],'history':history,'pending':[]}
    client=SimpleNamespace(id='c',client_name='客户',client_short_name='客户')
    output=result(client,ws,'g','individual')
    assert output['documents'][0]['generated_at']==generated
    assert 'generated_at' not in output['documents'][0]['statement']
    assert 'generated_at' not in board
