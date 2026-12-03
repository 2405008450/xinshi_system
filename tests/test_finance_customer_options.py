"""客户候选与组合筛选使用隔离库，禁止访问业务库。"""
from uuid import uuid4
from types import SimpleNamespace

from tests.test_chat_participant_access import environment
from tests.test_customer_statements import context, project
from models import SubClient
import translation_customer_finance as translation
import interpretation_customer_finance as oral
from interpretation_models import InterpretationProject
from finance_customer_options import customer_options


def test_candidate_options_follow_filters_and_ignore_pagination(context):
    http,db,clients,_,_=context
    http.app.include_router(translation.router)
    a=project(db,clients[0],'001');b=project(db,clients[1],'002')
    response=http.get('/translation-customer-finance/page',params={'customer_options':True,'skip':20,'limit':1})
    assert response.status_code==200,response.text
    assert {row['id'] for row in response.json()['clients']}=={str(client.id) for client in clients}
    filtered=http.get('/translation-customer-finance/page',params={'customer_options':True,'keyword':a.order_no}).json()
    assert [row['id'] for row in filtered['clients']]==[str(clients[0].id)]
    assert filtered['clients'][0]['name']==clients[0].client_name
    params=[('filter_client_ids',str(client.id)) for client in clients]
    selected=http.get('/translation-customer-finance/page',params=params).json()
    assert selected['total']==2
    narrowed=http.get('/translation-customer-finance/page',params=params+[('client_id',str(clients[0].id))]).json()
    assert narrowed['total']==1 and narrowed['items'][0]['id']==str(a.id)
    conflicting=http.get('/translation-customer-finance/page',params={'client_id':str(clients[0].id),'filter_client_ids':str(clients[1].id)}).json()
    assert conflicting['total']==0


def test_subclient_selection_is_or_within_field_and_and_with_parent(context):
    http,db,clients,_,_=context
    http.app.include_router(translation.router)
    subs=[SubClient(id=uuid4(),parent_client_id=clients[i//2].id,sub_client_code=f'SUB-{i}',client_name=f'分部全称{i}',client_short_name=f'分部{i}') for i in range(3)]
    db.add_all(subs);db.flush()
    for i,sub in enumerate(subs):
        row=project(db,clients[i//2],str(i+1).zfill(3));row.sub_client_id=sub.id;row.client_id=None
    db.commit()
    options=http.get('/translation-customer-finance/page',params={'customer_options':True,'limit':1}).json()
    assert {item['id'] for item in options['sub_clients']}=={str(sub.id) for sub in subs}
    params=[('filter_client_ids',str(clients[0].id)),('sub_client_ids',str(subs[0].id)),('sub_client_ids',str(subs[2].id))]
    result=http.get('/translation-customer-finance/page',params=params).json()
    assert result['total']==1
    assert http.get('/translation-customer-finance/page',params={'sub_client_ids':'invalid'}).status_code==422


def test_oral_candidates_keep_manager_month_and_column_scope(environment,monkeypatch):
    db,(user,_,_)=environment
    monkeypatch.setattr(oral,'user_has_permission',lambda *_:True)
    from models import Client
    clients=[Client(id=uuid4(),client_code=f'ORAL-{i}',client_name=f'口译客户{i}') for i in range(2)]
    db.add_all(clients);db.flush()
    rows=[InterpretationProject(id=uuid4(),order_no=f'IP-26110{i+1}-001',project_name=f'口译项目{i}',client_id=client.id) for i,client in enumerate(clients)]
    db.add_all(rows);db.commit()
    for i,row in enumerate(rows):
        oral.save(db,user,'project',row.id,oral.FinanceWrite(revision=0,settlement={'period_number':i+1,'billing_month':'2026-11'}))
    args=dict(db=db,user=user,only_mine=False,skip=10,limit=1)
    result=oral.page(customer_options=True,**args)
    assert {item['id'] for item in result['clients']}=={str(client.id) for client in clients}
    assert oral.page(customer_options=True,keyword=rows[0].order_no,**args)['clients'][0]['id']==str(clients[0].id)
    assert oral.page(customer_options=True,client_ids=[clients[0].id],client_id=clients[1].id,**args)['clients']==[]
    assert oral.page(customer_options=True,month='2026-10',**args)['clients']==[]
    selected=oral.page(period_number=2,**{**args,'skip':0})
    assert selected['total']==1 and selected['items'][0]['id']==str(rows[1].id)
    assert selected['periods']==[1,2]
    assert oral.page(unassigned_period=True,**args)['total']==0


def test_options_deduplicate_and_use_parent_for_child_only_projects():
    client=SimpleNamespace(id=uuid4(),client_name='完整客户',client_short_name='简称',client_code='C1')
    child=SimpleNamespace(id=uuid4(),client_name='完整子客户',client_short_name='子简称',sub_client_code='S1',parent_client_id=client.id,parent_client=client)
    row=SimpleNamespace(id=uuid4(),client=None,sub_client=child)
    result=customer_options([row,row],[{'id':str(row.id)}])
    assert len(result['clients'])==len(result['sub_clients'])==1
    assert result['sub_clients'][0]['code']=='S1'
    assert customer_options([row],[])=={'clients':[],'sub_clients':[]}
