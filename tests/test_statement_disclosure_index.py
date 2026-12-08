from io import BytesIO
from openpyxl import load_workbook
import customer_statement_workspace as service
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context
from tests.test_customer_statement_workspace import setup, imported


def test_history_index_does_not_render_documents_or_read_private_assets(setup,monkeypatch):
    http,db,clients,_,user,first,second=setup
    full=imported(setup)
    original=service.display_data
    def forbidden(*_args,**_kwargs):raise AssertionError('汇总不得生成单据正文')
    monkeypatch.setattr(service,'display_data',forbidden)
    response=http.get(f'/translation-statement-workspaces/{clients[0].id}',params={'summary_only':True})
    assert response.status_code==200,response.text
    index=response.json()
    assert index['_summary'] is True and 'payload' not in index
    assert index['revision']==full['revision']
    assert len(index['documents'])==len(full['documents'])
    for summary,detail in zip(index['documents'],full['documents']):
        assert summary['statement']['rows']==[]
        assert summary['statement']['row_count']==len(detail['statement']['rows'])
        assert summary['statement']['totals']==detail['statement']['totals']
        assert 'fields' not in summary
    monkeypatch.setattr(service,'display_data',original)
    # 只拿到索引，没有请求正文，仍能从后端导出所有项目。
    result=http.get(f'/translation-statement-workspaces/{clients[0].id}/excel',params={
        'board_ids':[board['id'] for board in index['documents']],'revision':index['revision'],'mode':'children'})
    assert result.status_code==200,result.text[:200] if result.headers.get('content-type','').startswith('application/json') else result.status_code
    workbook=load_workbook(BytesIO(result.content))
    text='\n'.join(str(value) for sheet in workbook for row in sheet.iter_rows(values_only=True) for value in row if value is not None)
    expected=[line for board in full['documents'] for line in board['statement']['rows']]
    exported=[]
    for sheet in workbook:
        rows=list(sheet.iter_rows(values_only=True))
        header=next((row for row in rows if '序号' in row),None)
        assert header is not None
        column=header.index('序号')
        exported.extend(row for row in rows if len(row)>column and str(row[column]).isdigit())
    assert len(exported)==len(expected)
    for line in expected:
        assert line['project_name'] in text
