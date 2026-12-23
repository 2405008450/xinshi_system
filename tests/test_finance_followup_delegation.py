"""仅在内存 SQLite 验证新增财务记录，绝不写业务库。"""
from uuid import uuid4
from decimal import Decimal
from datetime import datetime
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from tests.test_chat_participant_access import environment
from models import Client
import finance_collection_followup as follow
import finance_delegated_invoice as delegated

@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_followup_append_counts_scope_time_and_idempotency(environment,module):
    db,(actor,person,other)=environment
    client=Client(id=uuid4(),client_code='FOLLOW',client_name='隔离跟进客户')
    db.add(client);db.commit()
    first=follow.FollowupWrite(request_id=uuid4(),module=module,person_id=person.id,occurred_at='2026-12-04T10:00:00+08:00',content=' 首次确认付款计划 ')
    result=follow.append(client.id,first,db,actor)
    assert follow.append(client.id,first,db,actor)['id']==result['id']
    assert result['person_name']==person.full_name and result['actor_name']==actor.full_name
    assert result['occurred_at'].isoformat().startswith('2026-12-04T10:00:00') and result['occurred_at'].isoformat().endswith('+08:00')
    follow.append(client.id,follow.FollowupWrite(request_id=uuid4(),module=module,person_id=other.id,occurred_at='2026-12-04T11:00:00+08:00',content='第二次跟进'),db,actor)
    assert follow.summary(module,[client.id],None,db)['items'][0]['count']==2
    assert follow.summary(module,[client.id],person.id,db)['items'][0]['count']==1
    assert follow.summary(module,[uuid4()],None,db)['items'][0]['count']==0
    assert follow.listing(client.id,module,None,0,20,db)['total']==2
    first.content='重复请求标识不应覆盖内容'
    with pytest.raises(HTTPException) as conflict:follow.append(client.id,first,db,actor)
    assert conflict.value.status_code==409

def invoice_data(module='translation',**changes):
    return delegated.InvoiceWrite(id=uuid4(),module=module,buyer={'name':'隔离买方','tax_number':'TEST'},amount='100.20',currency='CNY',service='翻译服务',invoice_notes='客户抬头已核对',delegation_notes='受托代开',**changes)

def test_followup_renamed_person_is_counted_once(environment):
    db,(actor,person,*_)=environment
    client=Client(id=uuid4(),client_code='RENAME',client_name='更名统计客户');db.add(client);db.commit()
    for index,name in enumerate(['原姓名','新姓名']):
        person.full_name=name;db.commit()
        follow.append(client.id,follow.FollowupWrite(request_id=uuid4(),module='translation',person_id=person.id,occurred_at=f'2026-12-04T1{index}:00:00+08:00',content='跟进记录'),db,actor)
    result=follow.summary('translation',[client.id],None,db)
    assert result['items'][0]['count']==2 and len(result['items'][0]['people'])==1
    assert result['items'][0]['people'][0]['person_name']=='新姓名'

@pytest.mark.parametrize('module',['translation','interpretation','annotation','recruitment'])
def test_delegation_revision_audit_search_and_module_isolation(environment,module):
    db,(actor,*_)=environment
    data=invoice_data(module)
    first=delegated.save(data,db,actor)
    assert delegated.save(data,db,actor)['id']==first['id']
    assert first['actor_name']==actor.full_name and first['updated_at'].isoformat().endswith('+08:00')
    data.revision=1;data.amount=Decimal('120.50');data.invoice_notes='新开票说明'
    saved=delegated.save(data,db,actor)
    assert saved['revision']==2 and len(saved['history'])==2 and saved['history'][0]['amount']=='100.20'
    assert delegated.listing(module,'隔离 新开票',0,20,db,actor)['total']==1
    assert delegated.listing(module,'不匹配',0,20,db,actor)['total']==0
    with pytest.raises(HTTPException) as stale:delegated.save(data,db,actor)
    assert stale.value.status_code==409
    other='annotation' if module!='annotation' else 'translation'
    assert delegated.listing(other,'',0,20,db,actor)['total']==0

@pytest.mark.parametrize('role,department,expected',[('客户专员',None,True),('销售专员',None,True),('销售',None,True),('项目经理','行政与财务部',True),('admin','项目部',False),('项目经理','项目部',False)])
def test_delegation_access_no_admin_bypass(environment,monkeypatch,role,department,expected):
    db,(actor,*_)=environment
    monkeypatch.setattr('crud.get_user_roles_with_role_names',lambda *_:[role])
    actor.department=department;db.commit()
    assert delegated.allowed(db,actor) is expected
    app=FastAPI();app.include_router(delegated.router)
    app.dependency_overrides[delegated.get_db]=lambda:db
    app.dependency_overrides[delegated.get_current_user]=lambda:actor
    client=TestClient(app)
    assert client.get('/finance-delegated-invoices/capability').json()['allowed'] is expected
    assert client.get('/finance-delegated-invoices?module=translation').status_code==(200 if expected else 403)

def test_new_table_migrations_idempotent(environment):
    db,_=environment
    from tools.apply_finance_collection_followup_migration import apply_migration
    from tools.apply_finance_delegated_invoice_migration import apply_migration as delegated_migration
    follow.FinanceCollectionFollowup.__table__.drop(db.connection())
    delegated.DelegatedInvoice.__table__.drop(db.connection())
    apply_migration(db.connection());apply_migration(db.connection())
    delegated_migration(db.connection());delegated_migration(db.connection())
    from sqlalchemy import inspect
    assert inspect(db.connection()).has_table('finance_collection_followup')
    assert inspect(db.connection()).has_table('finance_delegated_invoice')
