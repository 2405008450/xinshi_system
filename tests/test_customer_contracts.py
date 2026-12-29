"""合同配置和五类项目归档。仅在隔离的内存库执行。"""
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from contract_attachments import save_contract_file
from customer_contracts import CustomerContract, contract_model
from database import get_db
from models import Client, SubClient
from routers import auth
from routers.customer_contracts import MODELS, router
from tests.test_chat_participant_access import environment
from tools.apply_customer_contract_migration import apply_migration


def test_migration_repeatable():
    with create_engine('sqlite://').begin() as con:
        apply_migration(con)
        apply_migration(con)
        assert inspect(con).get_table_names() == ['customer_contract']
        assert len(inspect(con).get_foreign_keys('customer_contract')) == 5


@pytest.fixture
def api(environment, monkeypatch):
    db, (user, *_) = environment
    db.info['number_actor'] = user.id
    perms = {'clients:read','clients:write','projects:read','projects:write'}
    monkeypatch.setattr(auth, 'get_user_permission_codes', lambda *_: perms)
    monkeypatch.setattr(auth, 'user_has_permission', lambda db, uid, code: code in perms)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[auth.get_current_user] = lambda: user
    clients = [Client(id=uuid4(), client_code=k, client_name=k, client_short_name=k) for k in ('A','B')]
    db.add_all(clients)
    db.commit()
    files = [save_contract_file(db, user.id, b'%PDF-1.4\n%%EOF', name)['reference']
             for name in ['合同.pdf', '补充协议.pdf']]
    return TestClient(app), db, [c.id for c in clients], files, perms


def test_scope_permissions_and_stale_write(api):
    client, db, (a,b), files, perms = api
    url = f'/customer-contracts/{a}/translation'
    payload = dict(path='  合同资料  ', revision=0, files=files)
    saved = client.put(url, json=payload)
    assert saved.status_code==200, saved.text
    assert saved.json() == dict(path='合同资料', files=files, revision=1)
    assert client.put(url, json=payload).status_code==409
    assert client.get(url).json()==saved.json()
    assert client.get(f'/customer-contracts/{a}/annotation').json()['files']==[]
    assert client.get(f'/customer-contracts/{b}/translation').json()['path']==''
    assert client.put(url,json=dict(path=r'\\forbidden\folder\test.ps1',revision=1,files=[])).status_code==422
    assert client.get(url).json()==saved.json()
    assert client.put(url,json=dict(path='',revision=1,files=[])).json()==dict(path='',revision=2,files=[])
    perms.clear()
    perms.add('projects:write')
    assert client.get(url).status_code==200
    assert client.get(url+'/projects').status_code==403
    assert client.put(url,json=payload).status_code==403
    perms.clear()
    assert client.get(url).status_code==403


@pytest.mark.parametrize('module,model',MODELS.items())
def test_live_project_archive(api,module,model):
    client,db,(a,b),files,_ = api
    url = f'/customer-contracts/{a}/{module}'
    sub=SubClient(id=uuid4(),parent_client_id=a,sub_client_code='A.001',client_name='小组',client_short_name='小组')
    db.add(sub)
    db.flush()
    pid=uuid4()
    db.add_all([model(id=pid,order_no='P-02',project_name='订单',client_id=a,sub_client_id=sub.id,
                      contract_path='单独路径',contract_files=files),
                model(id=uuid4(),order_no='P-01',project_name='无合同',client_id=a),
                model(id=uuid4(),order_no='P-00',project_name='历史路径',client_id=a,contract_path='原路径')])
    db.commit()
    db.expunge_all()
    page=client.get(url+'/projects',params=dict(page_size=1)).json()
    assert page['total']==2 and len(page['items'])==1
    item=page['items'][0]
    assert item['files']==files and item['sub_client']=='小组' and item['path']=='单独路径'
    assert client.get(url+'/projects?page=2&page_size=1').json()['items'][0]['path']=='原路径'
    assert client.put(url,json=dict(path='新合同路径',revision=0,files=[])).status_code==200
    project=db.get(model,pid)
    assert project.contract_files==files and project.contract_path=='单独路径'
    project.contract_files=['invalid']
    with pytest.raises(HTTPException):
        db.flush()
    db.rollback()
    assert project.contract_files==files
    project.contract_files=[files[1]]
    project.contract_path=None
    project.client_id=b
    project.sub_client_id=None
    db.commit()
    assert client.get(url+'/projects').json()['total']==1
    new_url = f'/customer-contracts/{b}/{module}/projects'
    assert client.get(new_url).json()['items'][0]['files']==[files[1]]
    project.contract_files=[]
    db.commit()
    assert client.get(new_url).json()['total']==0
    contract = contract_model(module)
    assert db.query(contract).filter(getattr(contract,module+'_id')==pid).count()==0
