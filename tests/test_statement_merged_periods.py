from copy import deepcopy
import pytest
from fastapi import HTTPException
from statement_reorganization import reorganize
from statement_document_status import normalize
from tests.test_customer_statement_workspace import setup,imported,change
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment


def sample():
    boards=[dict(id='a',name='十月一期',billing_months=['2026-10'],period_month='2026-10',period_number=1,sub_client_id='child',tax_included=True,fields={},overrides={}),
            dict(id='b',name='十一月二期',billing_months=['2026-11'],period_month='2026-11',period_number=2,sub_client_id='child',tax_included=True,fields={},overrides={}),
            dict(id='c',name='十月二期',billing_months=['2026-10'],period_number=2,sub_client_id='child',fields={})]
    return dict(boards=boards,tasks={uid:dict(id=uid,board_id=board['id'],month=board['billing_months'][0],rows=[dict(line_id=uid,root_id=uid,subtotal='10.00')]) for uid,board in zip(['p','q','r'],boards)},roots={})


def test_cross_period_merge_assigns_all_periods_without_cartesian_conflicts_or_duplicate_amounts():
    payload=sample()
    _,changes=reorganize(payload,'merge_boards',dict(board_ids=['a','b'],name='跨账期合并单'))
    expected=[dict(month='2026-10',period_number=1),dict(month='2026-11',period_number=2)]
    assert payload['boards'][0]['billing_periods']==expected
    assert all(payload['tasks'][uid]['billing_periods']==expected for uid in ['p','q'])
    assert all(payload['tasks'][uid]['periods_merged'] for uid in ['p','q'])
    assert changes['billing_periods']==expected
    assert sum(float(task['rows'][0]['subtotal']) for task in payload['tasks'].values())==30
    normalize(payload)
    assert all(board['status']=='active' for board in payload['boards'])
    # 再合并时追加原有账期，不能只保留首单的单值账期。
    reorganize(payload,'merge_boards',dict(board_ids=['a','c'],name='再次合并'))
    assert len(payload['boards'][0]['billing_periods'])==3
    assert all(len(task['billing_periods'])==3 for task in payload['tasks'].values())


def test_other_subclients_still_cannot_merge():
    payload=sample();payload['boards'][1]['sub_client_id']='another'
    original=deepcopy(payload)
    with pytest.raises(HTTPException) as error:reorganize(payload,'merge_boards',dict(board_ids=['a','b']))
    assert error.value.status_code==422 and payload==original


def test_merge_api_persists_project_periods_in_status_and_export_snapshot(setup):
    http,db,clients,_,_,first,second=setup
    state=imported(setup,['2026-10'])
    response=http.post('/translation-statement-workspaces/import',json=dict(project_id=str(first.id),months=['2026-11'],revision=state['revision'],confirmed=True))
    assert response.status_code==200,response.text
    state=response.json();a,b=state['documents']
    state=change(setup,state,'set_board_period',dict(board_id=a['id'],period_number=1))
    state=change(setup,state,'set_board_period',dict(board_id=b['id'],period_number=2))
    expected=[dict(month='2026-10',period_number=1),dict(month='2026-11',period_number=2)]
    state=change(setup,state,'merge_boards',dict(board_ids=[a['id'],b['id']],name='两期合并'))
    assert state['documents'][0]['statement']['billing_periods']==expected
    assert '合并账期' in state['documents'][0]['statement']['month']
    assert all(task['billing_periods']==expected for task in state['payload']['tasks'].values())
    from translation_statement_status import attach
    attach(db,[first,second])
    assert first.statement_status[0]['billing_periods']==second.statement_status[0]['billing_periods']==expected
