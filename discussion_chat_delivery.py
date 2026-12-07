"""异步投递讨论群普通通知，数据库提交后才触发站内推送。"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import UUID

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from chat_session_category_models import category_now
from discussion_chat_models import DiscussionDelivery, DiscussionMember, DiscussionMessage, DiscussionMessageAction


logger = logging.getLogger(__name__)


def enabled():
    return os.getenv('CHAT_DISCUSSION_ASYNC_DELIVERY', '').strip().lower() in {'1', 'true', 'yes', 'on'}


def ready(db):
    from chat_metadata_cache import cached_has_table
    return (enabled() and db.get_bind().dialect.name == 'postgresql'
            and cached_has_table(db, DiscussionDelivery.__tablename__))


def lock_read_delivery(db, room_id, user_id):
    # 此锁只协调普通通知和阅读进度，置顶和发消息无需等待它。
    db.execute(text('SELECT pg_advisory_xact_lock(73412, hashtext(:key))'), {'key': f'{room_id}:{user_id}'})


def _try_lock_recipients(db, room_id, user_ids):
    # 忙的用户留给下一轮，避免一个正在报已读的用户拖住全群通知。
    users = sorted(map(str, user_ids))
    return {UUID(uid) for uid, locked in db.execute(text("""
        SELECT uid, pg_try_advisory_xact_lock(73412, hashtext(:room || ':' || uid))
        FROM unnest(CAST(:users AS text[])) AS uid
    """), {'room': str(room_id), 'users': users}) if locked}


def _deliver(db, delivery):
    from chat_message_notifications import create_ordinary_notifications
    from discussion_chat_service import room_specs
    from discussion_mentions import eligible_users

    # 与撤回及单条回执串行，避免为已经撤回或确认收到的消息补建未读通知。
    message = db.get(DiscussionMessage, delivery.message_id, with_for_update={'key_share': True})
    if message is None or message.recalled_at is not None:
        return [], set()
    rooms = room_specs(db, [message.room_id])
    if not rooms:
        return [], set()
    eligible = {user.id for user in eligible_users(db, rooms[0], [UUID(uid) for uid in delivery.recipient_ids])}
    locked = _try_lock_recipients(db, message.room_id, eligible)
    # 在协调锁内重读游标，防止刚读完又收到旧消息的未读通知。
    members = db.scalars(select(DiscussionMember).filter(
        DiscussionMember.room_id == message.room_id, DiscussionMember.user_id.in_(locked),
    )).all()
    received = set(db.scalars(select(DiscussionMessageAction.user_id).filter(
        DiscussionMessageAction.message_id == message.id, DiscussionMessageAction.acknowledged_at.is_not(None),
    )))
    received.update(db.scalars(select(DiscussionMessage.sender_id).filter(
        DiscussionMessage.reply_to_id == message.id, DiscussionMessage.recalled_at.is_(None),
    )))
    recipients = [member.user_id for member in members if member.last_read_id < message.id
                  and member.user_id not in received]
    return (create_ordinary_notifications(db, 'discussion', message.room_id, message.sender_name, message, recipients),
            eligible - locked)


def deliver_one(db):
    from project_chat_crud import _dispatch_notifications, _notification_payloads

    db.execute(text("SET LOCAL lock_timeout = '750ms'"))
    delivery = db.scalars(select(DiscussionDelivery).filter(
        DiscussionDelivery.available_at <= category_now(),
    ).order_by(DiscussionDelivery.available_at, DiscussionDelivery.message_id).limit(1)
        .with_for_update(skip_locked=True)).first()
    if delivery is None:
        db.rollback()
        return False

    try:
        with db.begin_nested():
            notifications, deferred = _deliver(db, delivery)
            payloads = _notification_payloads(notifications)
            if deferred:
                delivery.recipient_ids = sorted(map(str, deferred))
                delivery.available_at = category_now() + timedelta(seconds=1)
            else:
                db.delete(delivery)
    except Exception:
        logger.exception('讨论群普通通知生成失败，稍后重试')
        delivery.available_at = category_now() + timedelta(seconds=5)
        db.commit()
    else:
        db.commit()
        _dispatch_notifications(payloads)
    return True


def _drain(engine):
    with Session(engine) as db:
        if ready(db):
            for _ in range(16):
                if not deliver_one(db):
                    break


@asynccontextmanager
async def discussion_delivery_lifespan():
    if not enabled():
        yield
        return

    from database import engine
    stop = asyncio.Event()

    async def work():
        while not stop.is_set():
            try:
                await asyncio.to_thread(_drain, engine)
            except Exception:
                logger.exception('讨论群通知队列读取失败，下一轮重试')
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                pass

    task = asyncio.create_task(work())
    try:
        yield
    finally:
        stop.set()
        await task
