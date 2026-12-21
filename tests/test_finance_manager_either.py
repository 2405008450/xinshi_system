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
    from models import SubClient
    from finance_customer_exclusion import customer_options
    sub=SubClient(id=uuid4(),parent_client_id=clients[1].id,client_name='演示子客户',client_short_name='演示子客户',sub_client_code='DEMO-01')
    db.add(sub)
    db.flush()
    rows[3].client_id=None
    rows[3].sub_client_id=sub.id
    db.flush()
    assert set(selected('customer',excluded_customers=f'c:{clients[1].id}'))=={rows[0].id,rows[2].id}
    assert set(selected('project',excluded_customers=f's:{sub.id}'))=={row.id for row in rows[:3]}
    both=f'c:{clients[0].id},s:{sub.id}'
    assert set(selected('either',only_mine=True,excluded_customers=both))=={rows[1].id,rows[2].id}
    assert {item['value'] for item in customer_options(db,'',both)}==set(both.split(','))
    assert [item['value'] for item in customer_options(db,'演示 01','')]==[f's:{sub.id}']


@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_contacts_do_not_create_finance_or_revenue_manager_scope(environment,module):
    from models import SubClient
    from translation_revenue import other_project_query

    db,(actor,*_)=environment
    client=Client(id=uuid4(),client_name='客户',client_manager=actor.full_name)
    child=SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='C.001',client_name='子客户',client_manager=actor.full_name)
    model=managers.MODELS[module]
    db.add_all([client,child])
    db.flush()
    for index,child_id in enumerate([None,child.id]):
        db.add(model(id=uuid4(),client_id=client.id,sub_client_id=child_id,
                     order_no=f'CONTACT-{index}',project_name='同名联系人测试'))
    db.commit()

    for basis in ('project','customer','either'):
        fields=manager_fields(db,actor,only_mine=True,basis=basis)
        if module=='translation':
            assert project_query(db,None,fields).all()==[]
        else:
            assert managers.financial_query(db,db.query(model),model,actor,only_mine=True,manager_basis=basis).all()==[]
            assert other_project_query(db,module,None,fields)[1].all()==[]
