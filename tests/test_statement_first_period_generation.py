from copy import deepcopy
from uuid import uuid4
import pytest
from tests.test_customer_statement_workspace import setup
from tests.test_customer_statements import context
from tests.test_chat_participant_access import environment
import translation_document_requirements as documents


def test_translation_first_saved_period_stays_fixed_through_later_adjustments(setup):
    http,db,_,_,_,project,_=setup
    base=f'/translation-statement-workspaces/project/{project.id}/billing-period'
    for month,number in [('2026-10',1),('2026-12',2),('2027-01',3)]:
        options=http.get(base,params={'month':month})
        assert options.status_code==200,options.text
        value=options.json()
        saved=http.put(base,json={'month':month,'period_number':number,'revision':value['revision'],'version':value['version']})
        assert saved.status_code==200,saved.text
    final=http.get(base,params={'month':'2027-01'}).json()['billing_periods']
    assert final['first']=={'month':'2026-10','number':1,'locked':True}
    assert final['second']=={'month':'2027-01','number':3}
    persisted=db.get(documents.TranslationProjectDocuments,project.id).quotation_data['_billing_period']['billing_periods']
    assert persisted==final


def test_multiple_first_months_produce_one_document_and_void_old_snapshot(setup):
    http,db,clients,_,actor,first,second=setup
    original=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(first.id),'months':['2026-10'],'revision':0,'confirmed':True})
    assert original.status_code==200,original.text
    old=original.json()['documents'][0]
    # 第二账期已经跨到下一年，生成仍应按首月份选中项目。
    record=db.get(documents.TranslationProjectDocuments,first.id)
    if record is None:
        record=documents.TranslationProjectDocuments(project_id=first.id,quotation_revision=0);db.add(record)
    record.quotation_data={**(record.quotation_data or {}),'_billing_period':{
        'month':'2027-01','number':4,'billing_periods':{
            'first':{'month':'2026-10','number':1,'locked':True},'second':{'month':'2027-01','number':4}}}}
    db.commit();before=deepcopy(record.quotation_data)
    response=http.post('/translation-statement-workspaces/import',json={
        'project_id':str(first.id),'months':['2026-10','2026-11'],
        'revision':original.json()['revision'],'confirmed':True})
    assert response.status_code==200,response.text
    state=response.json();active=[item for item in state['documents'] if item['status']=='active']
    assert len(active)==1
    assert len(active[0]['statement']['rows'])==2
    assert active[0]['statement']['month']=='2026年10-11月'
    assert next(item for item in state['documents'] if item['id']==old['id'])['status']=='void'
    assert db.get(documents.TranslationProjectDocuments,first.id).quotation_data==before
    history=http.get(f'/translation-statement-workspaces/{clients[0].id}/historical-versions').json()
    current=next(item for item in history['items'] if item['status']=='active')
    assert current['active_board_ids']==[active[0]['id']]
    detail=http.get(f'/translation-statement-workspaces/{clients[0].id}/historical-versions/{history["items"][0]["id"]}')
    assert detail.status_code==200,detail.text


def test_repeated_generation_keeps_exactly_one_active_document(setup):
    http,_,_,_,_,first,_=setup
    revision=0
    for _ in range(3):
        response=http.post('/translation-statement-workspaces/import',json={
            'project_id':str(first.id),'months':['2026-10','2026-11'],'revision':revision,'confirmed':True})
        assert response.status_code==200,response.text
        state=response.json();revision=state['revision']
        assert len([item for item in state['documents'] if item['status']=='active'])==1
        assert state['generated_board_ids']==[next(item['id'] for item in state['documents'] if item['status']=='active')]


@pytest.mark.parametrize('module',['interpretation','annotation','recruitment'])
@pytest.mark.parametrize('mode',['monthly','special'])
def test_other_modules_generate_by_first_month_and_supersede_prior_document(environment,monkeypatch,module,mode):
    import business_finance as business
    import business_finance_source as sources
    import interpretation_customer_finance as oral
    import interpretation_statement_workspace as workspace
    from models import Client
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    db,(actor,*_)=environment
    from tests.statement_materials_support import configure
    configure(db)
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
    client=Client(id=uuid4(),client_code='DUAL-'+module,client_name='双账期演示客户');db.add(client);db.flush()
    Model={'interpretation':InterpretationProject,'annotation':AnnotationProject,'recruitment':RecruitmentProject}[module]
    projects=[]
    for index,month in enumerate(['10','11']):
        entity=Model(id=uuid4(),order_no=f'{"IP" if module=="interpretation" else "AP" if module=="annotation" else "HP"}-26{month}15-901',client_id=client.id,project_name='双账期项目'+month)
        if module=='recruitment':entity.service_fee_type='fixed';entity.service_fee_amount=100;entity.service_fee_currency='CNY'
        db.add(entity);db.flush()
        if module=='interpretation':
            oral.save(db,actor,'project',entity.id,oral.FinanceWrite(revision=0,settlement={'payment_method':mode,'pricing_mode':'fixed','billing_month':'2027-01','period_number':index+1},fixed_totals=[{'amount':100}]))
        else:
            payload=business.record(db,module,entity.id).payload
            payload['settlement'].update(payment_method=mode,billing_month='2027-01',period_number=index+1)
            payload['rates']=[dict(direction='服务费',amount='100',quantity='1',currency='CNY',unit='项')]
            business.append(db,module,entity,payload,actor);db.commit()
        projects.append(entity)
    token=sources.MODULE.set(module)
    try:
        initial=workspace.read(projects[0].id,mode,['2026-10','2026-11'],db,actor)
        assert len(initial['candidates'])==2
        for source in ['preview','direct']:
            initial=workspace.write(projects[0].id,workspace.Write(revision=initial['revision'],mode=mode,action='generate',months=['2026-10','2026-11'],generation_source=source),db,actor)
            active=[item for item in initial['documents'] if item['status']=='active']
            assert len(active)==1
            assert initial['generated_board_ids']==[active[0]['id']]
            assert active[0]['generation_source']==source
            assert len(active[0]['statement']['rows'])==2
            for line in active[0]['statement']['rows']:
                assert line['first_billing_period']['month'] in ['2026-10','2026-11']
                assert line['second_billing_period']['month']=='2027-01'
        assert len([item for item in initial['documents'] if item['status']=='void'])==1
        first_before={line['root_id']:deepcopy(line['first_billing_period']) for line in active[0]['statement']['rows']}
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as prompt:
            workspace.write(projects[0].id,workspace.Write(revision=initial['revision'],mode=mode,action='generate',months=['2026-11'],project_months=['2026-10','2026-11'],assign_output_period=True,period_number=3),db,actor)
        assert prompt.value.status_code==409
        updated=workspace.write(projects[0].id,workspace.Write(revision=initial['revision'],mode=mode,action='generate',months=['2026-11'],project_months=['2026-10','2026-11'],assign_output_period=True,period_number=3,billing_adjustment_plan=prompt.value.detail['plan']),db,actor)
        active=next(board for board in updated['documents'] if board['status']=='active')
        assert active['months']==['2026-11']
        for line in active['statement']['rows']:
            assert line['first_billing_period']==first_before[line['root_id']]
            assert line['second_billing_period']=={'month':'2026-11','number':3}

    finally:sources.MODULE.reset(token)
