"""仅使用隔离 SQLite，验证人工进度群消息与进度保存的事务关系。"""
from uuid import uuid4
import pytest
from fastapi import HTTPException
from test_technical_development import environment, setup, payload
import technical_development as tasks
from chat_session_category_models import ChatSessionCategory as Category
from discussion_chat_models import DiscussionMessage, DiscussionMember
from technical_task_conversations import GENERAL_NAME


@pytest.fixture(autouse=True)
def no_external_push(monkeypatch):
    import project_chat_crud
    monkeypatch.setattr(project_chat_crud,'_dispatch_notifications',lambda payloads:None)


def general(db,owner,executor):
    room=Category(id=uuid4(),name=GENERAL_NAME,updated_by=owner.id)
    db.add(room);db.flush()
    for person in [owner,executor]:db.add(DiscussionMember(room_id=room.id,user_id=person.id,last_read_id=0))
    db.commit();return room


def test_progress_and_message_share_transaction_and_stale_retry_does_not_duplicate(setup,monkeypatch):
    db,(owner,executor,_)=setup
    import discussion_chat_service
    monkeypatch.setattr(discussion_chat_service,'publish',lambda *args,**kwargs:None)
    room=general(db,owner,executor)
    task=tasks.create_task(db,owner,payload(owner,executor,content='固定任务：开发会议功能'))
    result=tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=35,content='完成音频接入',revision=task['revision']))
    assert result['progress_notification']['sent'] is True
    message=db.query(DiscussionMessage).filter_by(room_id=room.id).one()
    assert message.sender_id==executor.id
    for text in ['【人工填写后系统自动发送】',task['task_no'],'0% → 35%','开发会议功能','完成音频接入','+08:00']:
        assert text in message.content
    with pytest.raises(HTTPException) as conflict:
        tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=35,content='重复请求',revision=task['revision']))
    assert conflict.value.status_code==409
    assert db.query(DiscussionMessage).count()==1


def test_failed_message_transaction_does_not_commit_progress(setup,monkeypatch):
    db,(owner,executor,_)=setup
    import technical_progress_notification as notification
    general(db,owner,executor)
    task=tasks.create_task(db,owner,payload(owner,executor))
    original=notification.enqueue
    def fail(*args):
        original(*args)
        raise RuntimeError('模拟提交前故障')
    monkeypatch.setattr(notification,'enqueue',fail)
    with pytest.raises(RuntimeError):tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=10,content='未提交',revision=1))
    db.rollback()
    assert tasks.detail(db,owner,task['id'])['progress']==0
    assert db.query(DiscussionMessage).count()==0


def test_missing_general_returns_explicit_delivery_status(setup):
    db,(owner,executor,_)=setup
    task=tasks.create_task(db,owner,payload(owner,executor))
    value=tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=20,content='已保存',revision=1))
    assert value['progress']==20 and value['progress_notification']['sent'] is False


def test_realtime_push_failure_does_not_report_saved_progress_as_failed(setup,monkeypatch):
    db,(owner,executor,_)=setup
    import project_chat_crud
    def fail(payloads):raise RuntimeError('模拟实时推送不可用')
    monkeypatch.setattr(project_chat_crud,'_dispatch_notifications',fail)
    general(db,owner,executor)
    task=tasks.create_task(db,owner,payload(owner,executor))
    value=tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=25,content='持久保存成功',revision=1))
    assert value['progress']==25 and value['progress_notification']['sent']
    assert db.query(DiscussionMessage).count()==1


def test_async_delivery_is_queued_with_progress(setup,monkeypatch):
    db,(owner,executor,_)=setup
    import discussion_chat_delivery
    from discussion_chat_models import DiscussionDelivery
    monkeypatch.setattr(discussion_chat_delivery,'ready',lambda db:True)
    monkeypatch.setattr(discussion_chat_delivery,'lock_read_delivery',lambda *args:None)
    general(db,owner,executor)
    task=tasks.create_task(db,owner,payload(owner,executor))
    value=tasks.update_task(db,executor,task['id'],tasks.ProgressWrite(percentage=40,content='异步通知',revision=1))
    delivery=db.query(DiscussionDelivery).one()
    assert delivery.message_id==value['progress_notification']['message_id']
    assert delivery.recipient_ids==[str(owner.id)]
