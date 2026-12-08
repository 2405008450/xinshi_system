from copy import deepcopy
import pytest
from sqlalchemy import event
from finance_disclosure_summary import finance_disclosure_summary
from tests.test_project_customer_finance import context, environment, project
import project_customer_finance as finance


def test_projection_preserves_counts_totals_status_and_children_without_heavy_content():
    detail={'id':'p1','client_id':'c1','project_name':'项目','billing_month':'2026-12','revision':3,
            'billing_totals':{'CNY':'123.45'},'project_status':'in_progress','price_lines':[{'notes':'private'}],
            'payload':{'settlement':{'statement_required':False,'period_number':2,'payments':[{'amount':100}]},
                       'invoice':{'proofs':'image-data'},'_oral_workspace':{'boards':[{'statement':'large'}]}},
            'history':[{'before':'large'}],'children':[{'id':'child','billing_totals':{'CNY':'10'},'price_lines':['large']}]}
    original=deepcopy(detail);summary=finance_disclosure_summary(detail)
    assert detail==original
    assert summary['billing_totals']=={'CNY':'123.45'} and summary['revision']==3
    assert summary['payload']=={'settlement':{'statement_required':False,'period_number':2}}
    assert 'price_lines' not in summary and 'history' not in summary
    assert summary['children'][0]['id']=='child' and 'price_lines' not in summary['children'][0]


@pytest.mark.parametrize('module',['annotation','recruitment'])
def test_history_summary_counts_without_loading_before_after_snapshots(context,module):
    http,db,user,clients,_=context
    row=project(db,module,clients[0]);db.add(finance.ProjectCustomerFinanceHistory(module=module,project_id=row.id,order_no=row.order_no,
        actor_id=user.id,actor_name='操作人',before={'content':'large-before'},after={'content':'large-after'}));db.commit()
    queries=[]
    def capture(_conn,_cursor,sql,_params,_ctx,_many):queries.append(sql.lower())
    event.listen(db.get_bind(),'before_cursor_execute',capture)
    try:
        response=http.get(f'/project-customer-finance/{module}/project/{row.id}/history',params={'summary_only':True})
        assert response.status_code==200,response.text
        assert response.json()=={'total':1,'items':[]}
        history_reads=[sql for sql in queries if 'project_customer_finance_history' in sql and sql.lstrip().startswith('select')]
        assert history_reads and all('count(' in sql for sql in history_reads)
    finally:event.remove(db.get_bind(),'before_cursor_execute',capture)
    assert http.get(f'/project-customer-finance/{module}/project/{row.id}/history').json()['items'][0]['before']=={'content':'large-before'}
