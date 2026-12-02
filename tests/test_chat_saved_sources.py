"""来源关联与实时引用权限，使用隔离 SQLite。"""
from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_chat_participant_access import environment
from test_chat_message_interactions import setup_messages
from chat_saved_sources import ChatSavedSource,ChatSourceWrite,attach,source_map

def test_migration_and_saved_source_identity_are_idempotent(environment):
    db,users,project,message=setup_messages(environment)
    from tools.apply_chat_saved_source_migration import apply_migration
    apply_migration(db.connection());apply_migration(db.connection())
    target=uuid4();source=ChatSourceWrite(project_type='annotation',project_id=project.id,message_id=str(message.id))
    attach(db,'technical-progress',target,[source,source],users[0].id);db.commit()
    assert db.query(ChatSavedSource).filter_by(target_id=target).count()==1
    assert source_map(db,'technical-progress',[target])[target]==[dict(projectType='annotation',projectId=str(project.id),messageId=str(message.id))]
    assert source_map(db,'interpretation-progress',[target])=={}
    # 后来出现的引用无需再次保存来源；每次打开查询当前引用链。
    from models import ChatProjectMessage
    reply=ChatProjectMessage(id=uuid4(),annotation_project_id=project.id,sender_user_id=users[1].id,sender_name=users[1].username,content='后来补充',message_type='user',sequence_no=2,reply_to_message_id=message.id)
    db.add(reply);db.commit()
    from chat_message_interactions import references
    assert references(db,'annotation',project.id,users[0],str(message.id))['total']==1
    with pytest.raises(HTTPException):references(db,'annotation',project.id,users[2],str(message.id))

def test_saved_source_rejects_foreign_missing_and_recalled_messages(environment):
    db,users,project,message=setup_messages(environment)
    target=uuid4()
    source=ChatSourceWrite(project_type='annotation',project_id=project.id,message_id=str(message.id))
    with pytest.raises(HTTPException):attach(db,'technical-progress',target,[source],users[2].id)
    source.message_id=str(uuid4())
    with pytest.raises(HTTPException):attach(db,'technical-progress',target,[source],users[0].id)
    from chat_time import now
    message.recalled_at=now();db.commit();source.message_id=str(message.id)
    with pytest.raises(HTTPException):attach(db,'technical-progress',target,[source],users[0].id)

def test_annotation_customer_and_annotator_progress_keep_source_on_records(environment,monkeypatch):
    db,users,project,message=setup_messages(environment)
    from annotation_customer_progress_schemas import CustomerProgressWrite
    from annotation_customer_progress_service import create_customer_progress,list_customer_progress
    from annotation_annotator_progress_service import create_progress,list_progress
    from annotation_progress_time import business_now
    monkeypatch.setattr('annotation_progress_chat.after_commit',lambda db:None)
    data=CustomerProgressWrite(change_note='保存来源消息',effective_on=business_now(),chat_sources=[ChatSourceWrite(project_type='annotation',project_id=project.id,message_id=str(message.id))])
    for create,listing in [(create_customer_progress,list_customer_progress),(create_progress,list_progress)]:
        create(db,project.id,data,users[0].id)
        assert listing(db,project.id)[0]['chat_sources'][0]['messageId']==str(message.id)
