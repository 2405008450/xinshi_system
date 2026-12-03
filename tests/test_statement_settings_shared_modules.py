from uuid import uuid4

import pytest

import business_finance as business
import business_finance_source as sources
import customer_statements as statements
import interpretation_statements as oral_statements
from annotation_models import AnnotationProject
from recruitment_models import RecruitmentProject
from interpretation_models import InterpretationProject
from models import Client
from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context,project


@pytest.mark.parametrize('module,selected_subject',[
    ('translation',None),('interpretation',None),('annotation',None),('recruitment',None),
    ('interpretation','shanghai'),('annotation','shanghai'),('recruitment','shanghai'),
])
def test_shared_statement_company_account_and_stamp(context,monkeypatch,module,selected_subject):
    monkeypatch.setenv('APP_ENV','production')
    http,db,clients,_,actor=context
    company=statements.SUBJECTS['shenzhen'][1]
    db.add(statements.CustomerStatementCompany(key='company',company=company))
    db.add(statements.CustomerStatementSettings(key='company',bank_name='共用深圳银行',account_name='共用深圳账户',account_number='SZ-TEST',stamp_image=None,revision=1))
    db.add(statements.CustomerStatementSettings(key='shanghai',bank_name='共用上海银行',account_name='共用上海账户',account_number='SH-TEST',stamp_image=None,revision=1))
    db.commit()
    if module=='translation':
        item=project(db,clients[0])
        result=statements.build_statement(db,item.id,None,'2026-11','project')
    elif module=='interpretation':
        import interpretation_customer_finance as finance
        item=InterpretationProject(id=uuid4(),order_no='IP-261101-970',project_name='口译主体测试',client_id=clients[0].id)
        db.add(item);db.flush()
        db.add(finance.InterpretationCustomerFinance(project_id=item.id,revision=1,payload={'settlement':{'statement_subject_key':selected_subject}}));db.commit()
        result=oral_statements.build(db,item.id,'2026-11','settlement')
    else:
        Model=AnnotationProject if module=='annotation' else RecruitmentProject
        item=Model(id=uuid4(),order_no=('AP' if module=='annotation' else 'RP')+'-261101-970',project_name='主体测试',client_id=clients[0].id)
        db.add(item);db.flush()
        payload=business.initial(module,item)
        payload['settlement']['statement_subject_key']=selected_subject
        business.append(db,module,item,payload,actor);db.commit()
        token=sources.MODULE.set(module)
        try:result=sources.template(db,item.id,'2026-11')
        finally:sources.MODULE.reset(token)
    subject=selected_subject or 'shenzhen'
    assert result['company']==statements.SUBJECTS[subject][1]
    assert result['settings']['account_number']==('SH-TEST' if subject=='shanghai' else 'SZ-TEST')
    assert result['stamp_image']==statements.default_stamp(result['company'])


@pytest.mark.parametrize('alias',['广州公司','广州总公司','信实翻译公司'])
def test_guangzhou_aliases_use_same_company_account_and_stamp(environment,monkeypatch,alias):
    from finance_subject_sync import materials
    db,_=environment
    monkeypatch.setenv('APP_ENV','production')
    db.add(statements.CustomerStatementCompany(key='company',company=alias))
    db.add(statements.CustomerStatementSettings(key='company',revision=1,bank_name='广州测试银行',account_name='广州测试账户',account_number='GZ-TEST',stamp_image=None));db.commit()
    value=materials(db,'guangzhou')
    assert value['company']==statements.SUBJECTS['guangzhou'][1]
    assert value['settings']['account_number']=='GZ-TEST'
    assert value['stamp_image']==statements.default_stamp(statements.SUBJECTS['guangzhou'][1])
