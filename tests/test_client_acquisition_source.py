"""Client acquisition source regression with isolated SQLite only."""
from datetime import datetime
from uuid import uuid4
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from models import Client, Consultation
from client_operator import ClientOperator
from client_acquisition_source import ClientAcquisitionSource, resolve, save_manual, attach
from tools.apply_client_acquisition_source_migration import apply_migration


def test_manual_source_and_linked_consultation_priority(environment):
    db, users = environment
    apply_migration(db.connection());apply_migration(db.connection())
    client=Client(id=uuid4(),client_code='SOURCE-C',client_name='来源客户',client_short_name='来源客户')
    other=Client(id=uuid4(),client_code='SOURCE-OTHER',client_name='其他客户',client_short_name='其他')
    db.add_all([client,other]);db.commit()
    assert resolve(db,client.id)['client_source']==''
    save_manual(db,client.id,'  朋友介绍  ',users[0].id);db.commit()
    assert resolve(db,client.id)['client_source']=='朋友介绍'
    assert db.get(ClientAcquisitionSource,client.id).updated_by==users[0].id
    consultations=[Consultation(id=uuid4(),consultation_code='EQ-SOURCE-'+str(i),client_id=client.id if i<3 else other.id,
        consultation_time=datetime(2026,12,1+i),client_source=source) for i,source in enumerate(['   ','网络搜索','展会','其他客户来源'])]
    db.add_all(consultations);db.commit()
    assert resolve(db,client.id)['client_source']=='网络搜索'
    db.add(ClientOperator(client_id=client.id,operator_name=users[0].full_name,source='consultation_create',consultation_id=consultations[2].id))
    db.commit()
    assert resolve(db,client.id)['client_source']=='展会'
    save_manual(db,client.id,'展会',users[1].id)
    with pytest.raises(HTTPException) as error:save_manual(db,client.id,'伪造来源',users[1].id)
    assert error.value.status_code==409;db.rollback()
    consultations[2].client_source='客户转介绍';db.commit();attach(db,client)
    assert client.client_source=='客户转介绍' and client.client_source_origin=='consultation'
    for consultation in consultations[:3]:consultation.client_source=None
    db.commit()
    assert resolve(db,client.id)['client_source']=='朋友介绍'
    save_manual(db,client.id,'',users[0].id);db.commit()
    assert resolve(db,client.id)['client_source']==''


def test_client_crud_source_roundtrip(environment):
    import crud
    from schemas import ClientCreate,ClientUpdate,ClientResponse
    from sqlalchemy import event
    db,users=environment
    def assign_ids(session,*args):
        for row in session.new:
            if hasattr(row,'id') and row.id is None:row.id=uuid4()
    event.listen(db,'before_flush',assign_ids)
    try:
        result=crud.create_client(db,ClientCreate(client_code='SOURCE-CRUD',client_name='来源测试公司',client_short_name='来源测试',client_source='线下拜访'),actor=users[0])
        assert ClientResponse.model_validate(result).client_source=='线下拜访'
        result=crud.update_client(db,result.id,ClientUpdate(client_source='客户介绍'),actor_id=users[1].id)
        assert crud.get_client(db,result.id).client_source=='客户介绍'
        assert db.get(ClientAcquisitionSource,result.id).updated_by==users[1].id
    finally:event.remove(db,'before_flush',assign_ids)
