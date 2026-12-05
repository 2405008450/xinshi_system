"""生成前预览经真实 HTTP 路由读取；SQLite 隔离，不生成或修改业务单据。"""
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
import interpretation_customer_finance as oral
import interpretation_statement_workspace as workspace
import business_finance as business
import project_customer_finance as source
from tests.test_chat_participant_access import environment


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_preview_unpriced_settled_project_is_read_only_and_returns_pending(environment,monkeypatch,module):
    from models import Client
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    from tests.statement_materials_support import configure
    db,users=environment;actor=users[0];configure(db)
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='PREVIEW-'+module,client_name='预览隔离测试客户')
    db.add(client);db.flush()
    Model={'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject}[module]
    owner=Model(id=uuid4(),order_no='IP-261104-901' if module=='interpretation' else 'AP-261104-901' if module=='annotation' else 'HP-261104-901',project_name='尚未登记收费的已结款项目',client_id=client.id,project_status='settled')
    db.add(owner);db.commit()
    setting={'payment_method':'individual','billing_month':'2026-11','tax_basis':'legacy'}
    if module=='interpretation':saved=oral.save(db,actor,'project',owner.id,oral.FinanceWrite(revision=0,rates=[],settlement=setting))
    else:saved=business.put(module,owner.id,business.Write(revision=0,rates=[{'direction':'服务费','amount':None,'quantity':None,'unit':'项','currency':'CNY'}],salary_pricing=False,settlement=setting),db,actor)
    before=(db.query(oral.InterpretationCustomerFinanceHistory).count(),db.query(source.ProjectCustomerFinanceHistory).count())
    app=FastAPI();app.include_router(workspace.router,prefix='/interpretation-customer-finance')
    app.dependency_overrides[workspace.get_db]=lambda:db
    app.dependency_overrides[workspace.get_current_user]=lambda:actor
    with TestClient(app) as http:
        response=http.get(f'/interpretation-customer-finance/statement-workspace/project/{owner.id}/preview',params={'module':module,'months':'2026-11','mode':saved['settlement_mode'],'project_ids':str(owner.id)})
        assert response.status_code==200,response.text
        result=response.json();assert result['name']=='对账单预览'
        assert result['statement']['pending'] and result['statement']['rows']
        assert all(row['root_id']==str(owner.id) for row in result['statement']['rows'])
    assert before==(db.query(oral.InterpretationCustomerFinanceHistory).count(),db.query(source.ProjectCustomerFinanceHistory).count())
