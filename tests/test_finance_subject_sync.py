"""四类项目主体联动及只读预览，仅使用隔离内存数据库。"""
from copy import deepcopy
from uuid import uuid4

import pytest

import business_finance as business
import business_finance_source as sources
import interpretation_customer_finance as oral
import interpretation_statement_workspace as workspace
import customer_statements as statements
from interpretation_models import InterpretationProject
from annotation_models import AnnotationProject
from recruitment_models import RecruitmentProject
from models import Client, SubClient
from tests.test_chat_participant_access import environment


@pytest.fixture(autouse=True)
def statement_materials(environment):
    db, _ = environment
    db.add(statements.CustomerStatementSettings(
        key='company', bank_name='测试银行', account_name='测试账户', account_number='TEST',
        stamp_image='data:image/png;base64,iVBORw0KGgo='))
    db.commit()


def seed(db, actor, module, client, suffix='001', sub=None, special=False):
    model={'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject}[module]
    project=model(id=uuid4(),order_no=f'{module[:2].upper()}-261101-{suffix}',project_name='主体联动验收',client_id=client.id,sub_client_id=sub.id if sub else None)
    db.add(project);db.flush()
    from interpretation_finance_schemas import InterpretationSettlement
    payload={'rates':[], 'settlement':InterpretationSettlement(payment_method='special' if special else 'monthly',billing_month='2026-11').model_dump(mode='json')}
    if module=='interpretation':
        from customer_finance_sync import store_oral
        store_oral(db,actor,'project',project.id,payload)
    else:business.append(db,module,project,{**business.initial(module,project),**payload},actor)
    db.commit()
    return project


def payload(db,module,project):
    return (oral.record(db,'project',project.id) if module=='interpretation' else business.record(db,module,project.id)).payload


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_header_subject_uses_settings_and_synchronizes_all_ordinary_modules(environment,monkeypatch,module):
    db,users=environment;actor=users[0]
    monkeypatch.setenv('APP_ENV','production')
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-SUBJECT',client_name='主体测试客户')
    db.add(client);db.flush()
    projects={name:seed(db,actor,name,client) for name in ('interpretation','annotation','recruitment')}
    special=seed(db,actor,module,client,'002',special=True)
    special_before=deepcopy(payload(db,module,special))
    db.add(statements.CustomerStatementSettings(key='shanghai',revision=1,bank_name='上海测试银行',account_name='上海测试账户',account_number='SH-ONLY',stamp_image=None));db.commit()
    token=sources.MODULE.set(module)
    try:
        project=projects[module]
        first=workspace.write(project.id,workspace.Write(revision=0,mode='monthly',action='generate',months=['2026-11']),db,actor)
        board=first['documents'][0]
        state=workspace.write(project.id,workspace.Write(revision=first['revision'],mode='monthly',action='edit_header',board_id=board['id'],data={'subject_key':'shanghai','company':'旧公司','account_number':'旧账号'}),db,actor)
        statement=state['documents'][0]['statement']
        assert statement['company']==statements.SUBJECTS['shanghai'][1]
        assert statement['settings']['account_number']=='SH-ONLY'
        for name,item in projects.items():
            value=payload(db,name,item)
            assert value['settlement']['statement_subject_key']=='shanghai'
            assert value['invoice']['subject_key']=='shanghai'
        assert payload(db,module,special)==special_before
        assert workspace.read(project.id,'monthly',['2026-11'],db,actor)['documents'][0]['statement']==statement
        previous=next(item for item in state['history'] if item['action']=='edit_header')
        restored=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='monthly',action='restore_version',data={'history_id':previous['id']}),db,actor)
        assert restored['documents'][0]['statement']['subject_key']=='shanghai'
        assert payload(db,module,project)['invoice']['subject_key']=='shanghai'
    finally:sources.MODULE.reset(token)


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_preview_before_generation_is_read_only(environment,monkeypatch,module):
    db,users=environment;actor=users[0]
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-PREVIEW',client_name='预览客户');db.add(client);db.flush()
    project=seed(db,actor,module,client)
    before=deepcopy(payload(db,module,project))
    token=sources.MODULE.set(module)
    try:
        result=workspace.preview(project.id,'monthly',['2026-11'],None,db,actor)
        assert result['statement']['company']
        assert result['statement']['statement_number']==''
        assert payload(db,module,project)==before
        assert workspace.read(project.id,'monthly',['2026-11'],db,actor)['documents']==[]
    finally:sources.MODULE.reset(token)


def test_invoice_change_is_bidirectional_and_sub_client_isolated(environment,monkeypatch):
    from finance_subject_sync import synchronize
    db,users=environment;actor=users[0]
    client=Client(id=uuid4(),client_code='CL-ISOLATE',client_name='隔离客户');db.add(client);db.flush()
    sub=SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='SUB',client_name='独立子客户');db.add(sub);db.flush()
    parent=seed(db,actor,'recruitment',client)
    child=seed(db,actor,'recruitment',client,'002',sub)
    synchronize(db,actor,client.id,'shenzhen',sub.id);db.commit()
    assert payload(db,'recruitment',child)['invoice']['subject_key']=='shenzhen'
    assert not payload(db,'recruitment',parent).get('invoice',{}).get('subject_key')
    row=business.record(db,'recruitment',parent.id)
    data=deepcopy(row.payload);data['invoice']={'subject_key':'shanghai'}
    business.append(db,'recruitment',parent,data,actor);db.commit()
    assert payload(db,'recruitment',parent)['settlement']['statement_subject_key']=='shanghai'
    assert payload(db,'recruitment',child)['settlement']['statement_subject_key']=='shenzhen'


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_special_header_change_does_not_update_finance_defaults(environment,monkeypatch,module):
    from statement_subject_sync import read
    db,users=environment;actor=users[0]
    monkeypatch.setenv('APP_ENV','production')
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-SPECIAL',client_name='特殊结算客户');db.add(client);db.flush()
    project=seed(db,actor,module,client,special=True)
    before=deepcopy(payload(db,module,project))
    token=sources.MODULE.set(module)
    try:
        state=workspace.write(project.id,workspace.Write(revision=0,mode='special',action='generate',months=['2026-11']),db,actor)
        state=workspace.write(project.id,workspace.Write(revision=state['revision'],mode='special',action='edit_header',board_id=state['documents'][0]['id'],data={'subject_key':'shanghai'}),db,actor)
        assert state['documents'][0]['statement']['subject_key']=='shanghai'
        assert payload(db,module,project)==before
        assert read(db,client.id) is None
    finally:sources.MODULE.reset(token)


def test_interpretation_invoice_status_and_proofs_saved_together(environment, monkeypatch):
    db, users = environment
    actor = users[0]
    monkeypatch.setattr(oral, 'user_has_permission', lambda *_: True)
    monkeypatch.setattr('permission_service.user_has_permission', lambda *_: True)
    client = Client(id=uuid4(), client_code='CL-ISSUE', client_name='开票测试客户')
    db.add(client)
    db.flush()
    project = seed(db, actor, 'interpretation', client)
    result = oral.put_invoice(project.id, oral.InterpretationInvoiceWrite(
        revision=1, invoice_status='issued', proofs='开票凭证'
    ), db, actor)
    assert result['revision'] > 1
    assert result['invoice_status'] == 'issued'
    db.expire_all()
    saved = oral.record(db, 'project', project.id)
    assert saved.revision == result['revision']
    invoice = saved.payload['invoice']
    assert (invoice['invoice_status'], invoice['proofs']) == ('issued', '开票凭证')


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
def test_invoice_and_finance_save_refresh_statement_and_reject_stale_revision(environment,monkeypatch,module):
    from fastapi import HTTPException
    from interpretation_finance_schemas import InterpretationInvoiceWrite,FinanceWrite
    db,users=environment;actor=users[0]
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='CL-TWO-WAY',client_name='双向联动客户');db.add(client);db.flush()
    project=seed(db,actor,module,client)
    token=sources.MODULE.set(module)
    try:
        workspace.write(project.id,workspace.Write(revision=0,mode='monthly',action='generate',months=['2026-11']),db,actor)
        if module=='interpretation':oral.put_invoice(project.id,InterpretationInvoiceWrite(revision=1,subject_key='shanghai'),db,actor)
        else:business.save_invoice(module,project.id,business.InvoiceWrite(revision=1,subject_key='shanghai'),db,actor)
        state=workspace.read(project.id,'monthly',['2026-11'],db,actor)
        assert state['documents'][0]['statement']['subject_key']=='shanghai'
        assert payload(db,module,project)['settlement']['statement_subject_key']=='shanghai'
        row=oral.record(db,'project',project.id) if module=='interpretation' else business.record(db,module,project.id)
        values=deepcopy(row.payload);values['revision']=row.revision
        values['settlement']['statement_subject_key']='shenzhen'
        model=FinanceWrite if module=='interpretation' else business.Write
        data=model.model_validate({key:value for key,value in values.items() if key in model.model_fields})
        if module=='interpretation':oral.save(db,actor,'project',project.id,data)
        else:business.put(module,project.id,data,db,actor)
        assert payload(db,module,project)['invoice']['subject_key']=='shenzhen'
        assert workspace.read(project.id,'monthly',['2026-11'],db,actor)['documents'][0]['statement']['subject_key']=='shenzhen'
        with pytest.raises(HTTPException) as conflict:
            if module=='interpretation':oral.save(db,actor,'project',project.id,data)
            else:business.put(module,project.id,data,db,actor)
        assert conflict.value.status_code==409
    finally:sources.MODULE.reset(token)
