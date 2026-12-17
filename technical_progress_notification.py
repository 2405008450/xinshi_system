"""人工进度与讨论消息同事务保存，复用讨论群通知投递。"""
import logging
from uuid import uuid5, NAMESPACE_URL

from sqlalchemy import inspect


def enqueue(db, user, task, progress):
    from chat_session_category_models import ChatSessionCategory
    from discussion_chat_models import DiscussionMember, DiscussionMessage, DiscussionDelivery
    from technical_task_conversations import GENERAL_NAME, ROOT_ID
    from technical_task_management import numbers
    tables = inspect(db.connection())
    if not all(tables.has_table(model.__tablename__) for model in [ChatSessionCategory, DiscussionMember, DiscussionMessage]):
        return None, {'sent': False, 'reason': '讨论会话尚未启用'}
    rooms = db.query(ChatSessionCategory).filter_by(name=GENERAL_NAME, active=True).all()
    if len(rooms) != 1:
        return None, {'sent': False, 'reason': '未能唯一定位技术/开发沟通会话'}
    room = rooms[0]
    name = user.full_name or user.username
    content = '\n'.join([
        '【人工填写后系统自动发送】',
        f"任务：{numbers(db).get(task.id, '')} · {task.name}",
        f'填写人：{name}',
        f'进度：{progress.previous_percentage}% → {progress.percentage}%',
        f'具体任务：{task.content or "-"}',
        f'本次进度：{progress.content or "-"}',
    ])
    if progress.reason:
        content += '\n修改原因：' + progress.reason
    from business_time import business_iso
    content += '\n填写时间：' + business_iso(progress.created_at)
    message = DiscussionMessage(room_id=room.id, sender_id=user.id, sender_name=name,
        client_message_id=uuid5(NAMESPACE_URL, f'technical-progress:{progress.id}'),
        content=content, created_at=progress.created_at)
    db.add(message); db.flush()
    recipients = {uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room.id)} - {user.id}
    spec = {'id': str(room.id), 'name': GENERAL_NAME, 'parent_key': ROOT_ID}
    notifications = []
    from discussion_chat_delivery import ready, lock_read_delivery
    if ready(db):
        lock_read_delivery(db, room.id, user.id)
        if recipients:
            db.add(DiscussionDelivery(message_id=message.id, recipient_ids=sorted(map(str, recipients))))
    else:
        from chat_message_notifications import ordinary_notifications
        notifications = ordinary_notifications(db, 'discussion', room.id, user, [], message, discussion_room=spec)
    return (spec, recipients | {user.id}, message.id, notifications), {'sent': True, 'room_id': str(room.id), 'message_id': message.id}


def commit(db, pending):
    from project_chat_crud import _notification_payloads, _dispatch_notifications
    payloads = _notification_payloads(pending[3], message_id=pending[2])
    db.commit()
    try:
        _dispatch_notifications(payloads)
    except Exception:
        logging.getLogger(__name__).exception('技术进度通知实时推送失败，消息已保存')
    publish(db, pending)


def publish(db, pending):
    if pending:
        try:
            from discussion_chat_service import publish as publish_message
            room, recipients, message_id, _ = pending
            publish_message(db, room, recipients, kind='message', message_id=message_id)
        except Exception:
            # 消息和通知已持久保存，实时刷新失败不得让用户重复提交进度。
            logging.getLogger(__name__).exception('技术进度实时刷新失败，消息已保存')
