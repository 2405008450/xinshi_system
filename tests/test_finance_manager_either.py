"""Three financial manager bases share SQL OR semantics and never duplicate orders."""
from uuid import uuid4
import pytest
from tests.test_chat_participant_access import environment
from models import Client
from project_client_manager import ProjectClientManagerChange
import client_primary_managers as managers
from finance_manager_scope import manager_fields
from statement_customer_groups import project_query


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_customer_project_and_either_manager_bases(environment,module):
    db,users=environment;a,b,_=users;model=managers.MODELS[module]
    rows=[];clients=[]
    for index in range(4):
        client=Client(id=uuid4(),client_name='经理筛选客户'+str(index));clients.append(client);db.add(client);db.flush()
        registered=b if index in (0,3) else a
        row=model(id=uuid4(),client_id=client.id,order_no='SCOPE-'+module+'-'+str(index),project_name='经理筛选项目')
        if module in ('annotation','recruitment'):row.client_manager_id=registered.id
        db.add(row);db.flush()
        if module in ('translation','interpretation'):
            db.add(ProjectClientManagerChange(project_type=module,project_id=row.id,revision=1,new_manager_id=registered.id,new_manager_name=registered.full_name,actor_user_id=a.id,actor_name=a.full_name,reason='测试登记'))
        rows.append(row)
    db.commit()
    for index,client in enumerate(clients):
        owner=a if index in (0,2) else b
        managers.save(db,'client',client.id,managers.Change(revision=0,action='adjust',manager_ids=[owner.id],reason='独立设置负责人'),a)
    db.commit()
    def selected(basis,**kwargs):
        if module=='translation':query=project_query(db,None,manager_fields(db,a,basis=basis,**kwargs))
        else:query=managers.financial_query(db,db.query(model),model,a,manager_basis=basis,**kwargs)
        result=[row.id for row in query.all()]
        if module!='translation':
            from translation_revenue import other_project_query
            _,followup=other_project_query(db,module,None,manager_fields(db,a,basis=basis,**kwargs))
            assert {row.id for row in followup.all()}==set(result)
        return result
    owner_ids={rows[0].id,rows[2].id};registered_ids={rows[1].id,rows[2].id}
    for scope in ({'only_mine':True},{'manager_ids':[a.id]},{'client_manager':a.full_name}):
        assert set(selected('customer',**scope))==owner_ids
        assert set(selected('project',**scope))==registered_ids
        either=selected('either',**scope)
        assert set(either)==owner_ids|registered_ids and len(either)==3
    assert set(selected('either',manager_ids=[a.id,b.id]))=={row.id for row in rows}
    assert set(selected('either'))=={row.id for row in rows}
