from datetime import date
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from models import Client
from tests.test_chat_participant_access import environment
from client_followups import ClientFollowUp, FollowUpWrite, create_followup, read_followups
from tools.apply_client_followups_migration import apply_migration
from annotation_progress_time import business_now


def test_defaults_corrections_persistence_and_retry(environment):
    db, users = environment
    apply_migration(db.connection())
    apply_migration(db.connection())
    client=Client(id=uuid4(),client_code='FOLLOW-TEST',client_name='跟进客户')
    db.add(client);db.commit()
    result=read_followups(client.id,page=1,page_size=10,db=db,user=users[0])
    assert result['defaults']['followed_on']==business_now().date().isoformat()
    assert result['defaults']['followed_by']==(users[0].full_name or users[0].username)
    payload=FollowUpWrite(id=uuid4(),content=' 沟通合作方案 ',followed_on=date(2026,12,1),followed_by=' 调整的跟进人 ')
    first=create_followup(client.id,payload,db=db,user=users[0])
    assert create_followup(client.id,payload,db=db,user=users[0])==first
    assert db.query(ClientFollowUp).count()==1
    db.expire_all()
    saved=read_followups(client.id,page=1,page_size=10,db=db,user=users[0])['items'][0]
    assert saved['content']=='沟通合作方案' and saved['followed_on']=='2026-12-01'
    assert saved['followed_by']=='调整的跟进人'
    assert saved['created_by_name']==(users[0].full_name or users[0].username)
    assert saved['created_at'].endswith('+08:00')
    with pytest.raises(HTTPException) as error:
        create_followup(client.id,payload.model_copy(update={'content':'不同内容'}),db=db,user=users[0])
    assert error.value.status_code==409


def test_client_isolation_pagination_and_validation(environment):
    db, users=environment
    clients=[Client(id=uuid4(),client_code='FOLLOW-'+str(i),client_name='客户') for i in range(2)]
    db.add_all(clients);db.commit()
    for i in range(3):
        create_followup(clients[0].id,FollowUpWrite(id=uuid4(),content=str(i),followed_on=date(2026,12,i+1)),db=db,user=users[0])
    assert read_followups(clients[1].id,page=1,page_size=10,db=db,user=users[0])['total']==0
    page=read_followups(clients[0].id,page=2,page_size=2,db=db,user=users[0])
    assert page['total']==3 and len(page['items'])==1 and page['items'][0]['content']=='0'
    with pytest.raises(ValidationError):
        FollowUpWrite(id=uuid4(),content=' ')
    with pytest.raises(ValidationError):
        FollowUpWrite(id=uuid4(),content='内容',followed_by=' ')
    with pytest.raises(HTTPException) as error:
        create_followup(uuid4(),FollowUpWrite(id=uuid4(),content='内容'),db=db,user=users[0])
    assert error.value.status_code==404
