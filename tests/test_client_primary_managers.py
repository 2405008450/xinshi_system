from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from models import Client,SubClient,TranslationProject
from interpretation_models import InterpretationProject
from annotation_models import AnnotationProject
from recruitment_models import RecruitmentProject
from project_client_manager import ProjectClientManagerChange
import client_primary_managers as service

def seed(db,users):
    a,b,c=users
    client=Client(id=uuid4(),client_name='主客户',client_short_name='主客户')
    sub=SubClient(id=uuid4(),parent_client_id=client.id,client_name='子客户',client_short_name='子客户')
    db.add_all([client,sub]);db.flush()
    result={}
    for module,model in service.MODELS.items():
        for index in range(3 if module=='translation' else 1):
            person=a if module in ('translation','annotation') else b
            row=model(id=uuid4(),client_id=client.id,sub_client_id=sub.id if module=='recruitment' else None,order_no=f'DEMO-{module}-{index}',project_name='演示项目',project_status='confirmed' if module=='translation' else 'in_progress')
            if module in ('annotation','recruitment'):row.client_manager_id=person.id
            db.add(row);db.flush()
            if module in ('translation','interpretation'):db.add(ProjectClientManagerChange(project_type=module,project_id=row.id,revision=1,new_manager_id=person.id,new_manager_name=person.full_name,actor_user_id=a.id,actor_name=a.full_name,reason='创建'))
            result[(module,index)]=row
    db.commit();return client,sub,result

def test_default_counts_four_modules_roll_up_child_and_finance_includes_other_registered_manager(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    value=service.summary(db,'client',client.id)
    assert value['base_primaries'][0]['id']==str(a.id)
    assert {p['id'] for p in value['primaries']}=={str(a.id),str(b.id)}
    assert value['project_count']==6
    assert value['children'][0]['primaries'][0]['id']==str(b.id)
    for module,model in service.MODELS.items():
        query=service.financial_query(db,db.query(model),model,a,only_mine=True)
        assert query.count()==(3 if module=='translation' else 1)
        assert service.financial_query(db,db.query(model),model,b,only_mine=True).count()==query.count()
        assert service.financial_query(db,db.query(model),model,c,only_mine=True).count()==0

def test_adjust_multiple_is_independent_from_projects_and_child_rollup(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    result=service.save(db,'client',client.id,service.Change(revision=0,action='adjust',manager_ids=[a.id,c.id],reason='共同负责'),a);db.commit()
    assert {p['id'] for p in result['primaries']}=={str(a.id),str(b.id),str(c.id)}
    assert rows[('recruitment',0)].client_manager_id==b.id
    assert service.summary(db,'sub_client',sub.id)['primaries'][0]['id']==str(b.id)
    with pytest.raises(HTTPException) as exc:service.save(db,'client',client.id,service.Change(revision=0,action='adjust',manager_ids=[c.id],reason='旧页面'),a)
    assert exc.value.status_code==409


def test_adjust_can_remove_rollup_without_changing_child_or_project_and_auto_restores(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    initial=service.summary(db,'client',client.id)
    result=service.save(db,'client',client.id,service.Change(revision=0,action='adjust',
        manager_ids=[a.id],expected_primary_keys=[person['key'] for person in initial['primaries']],reason='从母客户移除子客户汇入人员'),a)
    db.commit()
    assert {p['id'] for p in result['primaries']}=={str(a.id)}
    assert service.summary(db,'sub_client',sub.id)['primaries'][0]['id']==str(b.id)
    assert rows[('recruitment',0)].client_manager_id==b.id
    assert service.summary(db,'client',client.id)['primaries']==result['primaries']
    assert db.get(service.ClientPrimaryManagerRollupOverride,client.id).excluded_keys==[str(b.id)]
    history=db.query(service.ClientPrimaryManagerChange).one()
    assert {p['id'] for p in history.previous_managers}=={str(a.id),str(b.id)}
    assert {p['id'] for p in history.new_managers}=={str(a.id)}
    assert history.reason=='从母客户移除子客户汇入人员'
    assert service.financial_query(db,db.query(TranslationProject),TranslationProject,b,only_mine=True).count()==0
    assert service.financial_query(db,db.query(RecruitmentProject),RecruitmentProject,b,only_mine=True).count()==1
    result=service.save(db,'client',client.id,service.Change(revision=1,action='adjust',manager_ids=[a.id,b.id],
        expected_primary_keys=[str(a.id)],reason='重新选回'),a);db.commit()
    assert {p['id'] for p in result['primaries']}=={str(a.id),str(b.id)}
    assert db.get(service.ClientPrimaryManagerRollupOverride,client.id).excluded_keys==[]
    service.save(db,'client',client.id,service.Change(revision=2,action='adjust',manager_ids=[a.id],
        expected_primary_keys=[str(a.id),str(b.id)],reason='再次移除'),a);db.commit()
    result=service.save(db,'client',client.id,service.Change(revision=3,action='auto',expected_primary_keys=[str(a.id)],reason='恢复自动汇入'),a);db.commit()
    assert {p['id'] for p in result['primaries']}=={str(a.id),str(b.id)}
    assert db.get(service.ClientPrimaryManagerRollupOverride,client.id) is None


def test_adjust_rejects_stale_child_rollup_roster(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    service.save(db,'sub_client',sub.id,service.Change(revision=0,action='adjust',manager_ids=[c.id],reason='子客户负责人变化'),a);db.commit()
    with pytest.raises(HTTPException) as exc:
        service.save(db,'client',client.id,service.Change(revision=0,action='adjust',manager_ids=[a.id],
            expected_primary_keys=[str(a.id),str(b.id)],reason='过期界面'),a)
    assert exc.value.status_code==409
    assert db.get(service.ClientPrimaryManagerRollupOverride,client.id) is None


def test_rollup_migration_creates_only_new_table():
    from sqlalchemy import create_engine,inspect
    from tools.apply_client_primary_manager_rollup_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        apply_migration(connection);apply_migration(connection)
        assert inspect(connection).get_table_names()==['client_primary_manager_rollup_override']
    engine.dispose()

def test_handover_selected_unfinished_projects_and_update_parent_rollup(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    target=rows[('recruitment',0)]
    ended=RecruitmentProject(id=uuid4(),client_id=client.id,sub_client_id=sub.id,order_no='ENDED',project_name='已结案',project_status='closed',client_manager_id=b.id)
    db.add(ended);db.commit()
    result=service.save(db,'sub_client',sub.id,service.Change(revision=0,action='handover',manager_id=c.id,source_key=str(b.id),reason='工作交接',projects=[{'module':'recruitment','id':target.id}]),a);db.commit()
    assert target.client_manager_id==c.id and ended.client_manager_id==b.id
    assert result['primaries'][0]['id']==str(c.id)
    assert {p['id'] for p in service.summary(db,'client',client.id)['primaries']}=={str(a.id),str(c.id)}
    history=db.query(service.ClientPrimaryManagerChange).one()
    assert history.projects[0]['id']==str(target.id) and history.projects[0]['manager_key']==str(b.id)
    assert history.previous_managers[0]['id']==str(b.id)

@pytest.mark.parametrize('module,status',[('translation','sent_to_client'),('interpretation','ended'),('annotation','ended'),('recruitment','closed')])
def test_handover_rejects_ended_or_foreign_projects(environment,module,status):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    row=rows[(module,0)];row.project_status=status;db.commit()
    source=a if module in ('translation','annotation') else b
    with pytest.raises(HTTPException) as exc:
        service.save(db,'client',client.id,service.Change(revision=0,action='handover',manager_id=c.id,source_key=str(source.id),reason='不可交接',projects=[{'module':module,'id':row.id}]),a)
    assert exc.value.status_code in (409,422)
    assert db.query(service.ClientPrimaryManagerChange).count()==0

@pytest.mark.parametrize('module',list(service.MODELS))
def test_selected_handover_uses_each_modules_manager_history(environment,module):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    source=a if module in ('translation','annotation') else b
    kind,uid=('sub_client',sub.id) if module=='recruitment' else ('client',client.id)
    if module=='interpretation':
        service.save(db,kind,uid,service.Change(revision=0,action='adjust',manager_ids=[b.id],reason='指定主负责'),a);db.commit()
    version=service.summary(db,kind,uid)['revision']
    row=rows[(module,0)]
    service.save(db,kind,uid,service.Change(revision=version,action='handover',manager_id=c.id,source_key=str(source.id),reason='交接所选',projects=[{'module':module,'id':row.id}]),a);db.commit()
    assert next(item for item in service.projects(db,kind,uid) if item['module']==module and item['id']==str(row.id))['manager_key']==str(c.id)
    assert service.summary(db,kind,uid)['base_primaries'][0]['id']==str(c.id)

def test_migration_only_creates_new_table_and_is_idempotent():
    from sqlalchemy import create_engine,inspect
    from tools.apply_client_primary_manager_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        apply_migration(connection);apply_migration(connection)
        assert inspect(connection).get_table_names()==['client_primary_manager_change']
    engine.dispose()

def test_missing_project_registration_does_not_guess_from_contact_or_creator(environment):
    db,users=environment
    client=Client(id=uuid4(),client_name='未登记经理客户',client_manager=users[0].full_name)
    db.add(client);db.flush()
    db.add(TranslationProject(id=uuid4(),client_id=client.id,created_by=users[0].id,order_no='TP-LEGACY',project_name='无登记经理'))
    db.commit()
    value=service.summary(db,'client',client.id)
    assert value['primaries']==[] and value['missing_projects']==1

def test_finance_endpoints_use_responsibility_across_registered_managers(environment,monkeypatch):
    import business_finance as business
    import interpretation_customer_finance as oral
    db,users=environment;client,sub,rows=seed(db,users)
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    for module in ('annotation','recruitment'):
        result=business.page(module,only_mine=True,skip=0,limit=20,db=db,user=users[0])
        assert result['total']==1
        result=business.ledger(module,only_mine=True,db=db,user=users[0])
        assert [item['id'] for item in result['items']]==[str(rows[(module,0)].id)]
    result=oral.page(only_mine=True,skip=0,limit=20,period_number=None,db=db,user=users[0])
    assert result['total']==1
    result=business.ledger('interpretation',only_mine=True,db=db,user=users[0])
    assert [item['id'] for item in result['items']]==[str(rows[('interpretation',0)].id)]

def test_failed_mixed_selection_is_atomic_and_auto_restores_counts(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    bad=rows[('translation',1)];bad.project_status='sent_to_client';db.commit()
    with pytest.raises(HTTPException):
        service.save(db,'client',client.id,service.Change(revision=0,action='handover',source_key=str(a.id),manager_id=c.id,reason='旧列表混入结束项目',projects=[{'module':'translation','id':rows[('translation',0)].id},{'module':'translation','id':bad.id}]),a)
    assert db.query(service.ClientPrimaryManagerChange).count()==0
    assert next(item for item in service.projects(db,'client',client.id) if item['id']==str(rows[('translation',0)].id))['manager_key']==str(a.id)
    service.save(db,'client',client.id,service.Change(revision=0,action='adjust',manager_ids=[c.id],reason='暂时指定'),a);db.commit()
    result=service.save(db,'client',client.id,service.Change(revision=1,action='auto',reason='恢复统计'),a);db.commit()
    assert result['source']=='auto' and result['base_primaries'][0]['id']==str(a.id)

def test_finance_name_filter_tracks_account_rename(environment):
    db,users=environment;client,sub,rows=seed(db,users)
    users[0].full_name='负责人新名字';db.commit()
    assert service.financial_query(db,db.query(InterpretationProject),InterpretationProject,users[2],client_manager='负责人 新名字').count()==1

def test_handover_preserves_unresolved_historical_co_owner(environment):
    db,users=environment;client,sub,rows=seed(db,users);a,b,c=users
    for index in range(4):
        row=TranslationProject(id=uuid4(),client_id=client.id,order_no=f'LEGACY-{index}',project_name='历史姓名项目')
        db.add(row);db.flush()
        db.add(ProjectClientManagerChange(project_type='translation',project_id=row.id,revision=1,new_manager_name='历史经理',reason='旧登记'))
    db.commit()
    result=service.save(db,'client',client.id,service.Change(revision=0,action='handover',source_key=str(a.id),manager_id=c.id,reason='保留共同负责人'),a)
    db.commit()
    assert {person['key'] for person in result['base_primaries']}=={'name:历史经理',str(c.id)}
