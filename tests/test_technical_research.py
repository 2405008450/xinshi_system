from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_technical_development import environment, setup, payload
import technical_development as tasks
import technical_research as research
import technical_task_management as management

def create(db,owner,executor,**extra):
    return tasks.create_task(db,owner,payload(owner,executor,name='模型研究与测试',research=research.ResearchInfo(vendor='厂商',subject_name='模型一',parameters='32B',description='说明'),**extra))

def test_multiple_models_roundtrip_and_legacy_projection(setup):
    db,(owner,executor,_)=setup
    task=create(db,owner,executor)
    models=[research.ResearchModel(vendor=f'厂商{i}',subject_name=f'模型{i}',parameters=f'{i}B',description=f'说明{i}') for i in range(1,7)]
    updated=tasks.update_task(db,owner,task['id'],tasks.TaskUpdate(name=task['name'],executor_id=executor.id,revision=task['revision'],research=research.ResearchInfo(models=models,subtask='自定义类型')))
    detail=tasks.detail(db,owner,task['id'])
    assert len(detail['research']['models'])==6
    assert detail['research']['models'][5]['subject_name']=='模型6'
    assert detail['research']['subject_name']=='模型1'
    assert detail['research']['subtask']=='自定义类型'
    legacy=tasks.update_task(db,owner,task['id'],tasks.TaskUpdate(name=task['name'],executor_id=executor.id,revision=updated['revision'],research=research.ResearchInfo(subject_name='旧客户端修改')))
    assert len(legacy['research']['models'])==6 and legacy['research']['models'][0]['subject_name']=='旧客户端修改'
    emptied=tasks.update_task(db,owner,task['id'],tasks.TaskUpdate(name=task['name'],executor_id=executor.id,revision=legacy['revision'],research=research.ResearchInfo(models=[])))
    assert emptied['research']['models']==[] and emptied['research']['subject_name']==''

def test_custom_child_and_third_level_names_keep_research_type(setup):
    db,(owner,executor,_)=setup
    root=create(db,owner,executor)
    child=tasks.create_task(db,owner,payload(owner,executor,'自定义二级',parent_id=root['id'],research=research.ResearchInfo(task_type='模型研究与测试',subtask='自定义三级')))
    third=tasks.create_task(db,owner,payload(owner,executor,'自定义三级',parent_id=child['id'],research=research.ResearchInfo(task_type='模型研究与测试')))
    assert child['task_no'].endswith('.001') and third['task_no'].endswith('.001.001')
    updated=tasks.update_task(db,owner,child['id'],tasks.TaskUpdate(name='二级修改名称',executor_id=executor.id,revision=child['revision'],research=research.ResearchInfo(**child['research'])))
    assert updated['name']=='二级修改名称' and updated['research']['task_type']=='模型研究与测试'
    moved=tasks.update_task(db,owner,third['id'],tasks.TaskMove(parent_id=None,revision=third['revision']))
    assert tasks.update_task(db,owner,third['id'],tasks.TaskUpdate(name='独立任务',executor_id=executor.id,revision=moved['revision'],research=research.ResearchInfo(**third['research'])))['name']=='独立任务'

def test_tt_numbers_separate_scope_and_dt_unchanged(setup):
    db,(owner,executor,_)=setup
    a=create(db,owner,executor)
    assert a['task_no'].startswith('TT-') and a['task_no'].endswith('-001')
    assert a['research']['parameters']=='32B'
    dt=tasks.create_task(db,owner,payload(owner,executor,'开发任务'))
    b=create(db,owner,executor,parent_id=a['id'])
    c=create(db,owner,executor,parent_id=b['id'])
    assert b['task_no']==a['task_no']+'.001' and c['task_no']==b['task_no']+'.001'
    assert dt['task_no'].startswith('DT-')
    assert {row['id'] for row in tasks.list_tasks(db,owner,'research')['items']}=={a['id'],b['id'],c['id']}
    assert [row['id'] for row in tasks.list_tasks(db,owner,'development')['items']]==[dt['id']]
    assert len(tasks.list_tasks(db,owner)['items'])==4

def test_agent_fields_update_progress_feedback_and_reparent(setup):
    db,(owner,executor,_)=setup
    a=create(db,owner,executor)
    edited=tasks.update_task(db,owner,a['id'],tasks.TaskUpdate(name='Agent研究',executor_id=executor.id,content='具体任务',revision=1,research=research.ResearchInfo(vendor='Agent厂商',subject_name='Agent一',description='Agent说明',parameters='不得保留',subtask='自定义测试',test_environment='Windows GPU',test_notes='核对输出')))
    assert edited['research']['subject_name']=='Agent一' and edited['research']['parameters']==''
    progressed=tasks.update_task(db,owner,a['id'],tasks.ProgressWrite(percentage=80,revision=edited['revision'],content='具体进度'))
    assert progressed['progress_history'][0]['content']=='具体进度'
    assert progressed['research']['subtask']=='自定义测试'
    assert progressed['research']['test_environment']=='Windows GPU'
    assert progressed['research']['test_notes']=='核对输出'
    assert tasks.add_feedback(db,owner,a['id'],tasks.FeedbackWrite(content='反馈'))['feedback'][0]['content']=='反馈'
    child=create(db,owner,executor,parent_id=a['id'])
    moved=tasks.update_task(db,owner,child['id'],tasks.TaskMove(parent_id=None,revision=1))
    assert moved['task_no'].startswith('TT-') and '.' not in moved['task_no']

def test_invalid_category_permissions_and_cross_module_hierarchy(setup):
    db,(owner,executor,outsider)=setup
    a=create(db,owner,executor)
    dt=tasks.create_task(db,owner,payload(owner,executor))
    for action in [lambda:create(db,outsider,executor),lambda:create(db,owner,executor,parent_id=dt['id']),lambda:tasks.update_task(db,owner,a['id'],tasks.TaskMove(parent_id=dt['id'],revision=1))]:
        with pytest.raises(HTTPException): action()
    with pytest.raises(HTTPException):
        tasks.create_task(db,owner,payload(owner,executor,'任意名称',research=research.ResearchInfo()))
    db.rollback()

def test_research_allocations_keep_tt_number_and_metadata(setup):
    db,(owner,executor,_)=setup
    a=create(db,owner,executor,allocations=[tasks.ExecutorAllocation(executor_id=executor.id,content='测试'),tasks.ExecutorAllocation(executor_id=owner.id,content='研究')])
    assert len(a['allocations'])==2
    for item in a['allocations']:
        assert item['task_no'].startswith('TT-')
        assert tasks.detail(db,owner,item['task_id'])['research']['subject_name']=='模型一'

def test_research_migration_idempotent(setup):
    from tools.apply_technical_research_migration import apply_migration
    db,(owner,executor,_)=setup
    research.ResearchTask.__table__.drop(db.connection());db.commit()
    with db.bind.begin() as connection: apply_migration(connection)
    with db.bind.begin() as connection: apply_migration(connection)
    assert research.ready(db)


@pytest.mark.parametrize('category,name',[('research','模型研究与测试'),('other','其他方向研究')])
def test_research_http_create_accepts_visible_form_fields(setup,category,name):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from database import get_db
    from routers.auth import get_current_user
    from routers.technical_development import router
    db,(owner,executor,_)=setup
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_db]=lambda:db
    app.dependency_overrides[get_current_user]=lambda:owner
    with TestClient(app) as client:
        body=dict(name=name,executor_id=str(executor.id),arranger_id=None,due_at=None,parent_id=None,content='研究任务',adjustment='',notes='',research=dict(category=category,vendor='模型厂商一',subject_name='模型A',parameters='32B'))
        response=client.post('/technical-development/tasks',json=body)
        assert response.status_code==200,response.text
        saved=response.json()
        assert saved['task_no'].startswith('TT-') and saved['research']['parameters']==body['research']['parameters']
        missing=client.post('/technical-development/tasks',json={key:value for key,value in body.items() if key!='executor_id'})
        assert missing.status_code==422
        assert missing.json()['detail'][0]['loc']==['body','executor_id']


def test_other_research_free_name_scope_and_parent_isolation(setup):
    db,(owner,executor,_)=setup
    model=create(db,owner,executor)
    other=tasks.create_task(db,owner,payload(owner,executor,'新方向探索',research=research.ResearchInfo(category='other',subject_name='研究对象',parameters='参数',test_environment='测试机')))
    assert other['task_no'].startswith('TT-')
    assert [row['id'] for row in tasks.list_tasks(db,owner,'other')['items']]==[other['id']]
    assert [row['id'] for row in tasks.list_tasks(db,owner,'research')['items']]==[model['id']]
    updated=tasks.update_task(db,owner,other['id'],tasks.TaskUpdate(name='任意研究名称',executor_id=executor.id,revision=other['revision'],research=research.ResearchInfo(**other['research'])))
    assert updated['name']=='任意研究名称'
    for action in [lambda: tasks.update_task(db,owner,other['id'],tasks.TaskMove(parent_id=model['id'],revision=updated['revision'])),lambda: tasks.update_task(db,owner,other['id'],tasks.TaskUpdate(name='模型研究',executor_id=executor.id,revision=updated['revision'],research=research.ResearchInfo()))]:
        with pytest.raises(HTTPException):action()
        db.rollback()
