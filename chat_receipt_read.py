"""实际阅读回执、单条收到确认或引用回复视为已读，不推进会话游标或清除其他消息。"""
from sqlalchemy import inspect, or_, false, select, cast, String, func, tuple_
from sqlalchemy.orm import aliased


def viewed(db, message, user_id, discussion=False):
    from chat_message_view_models import ChatMessageView as View
    from chat_metadata_cache import cached_has_table
    if not cached_has_table(db, View.__tablename__):return false()
    if discussion:
        return tuple_(message.room_id, cast(message.id, String)).in_(
            select(View.conversation_id, View.message_id).where(
                View.user_id == user_id, View.conversation_kind == 'discussion'
            ).correlate(None))
    conversation = func.coalesce(message.annotation_project_id, message.project_id, message.direct_conversation_id)
    match_id=View.message_id==cast(message.id,String)
    if db.get_bind().dialect.name=='sqlite':
        match_id=func.replace(View.message_id,'-','')==cast(message.id,String)
    return select(View.message_id).where(View.user_id==user_id,match_id,
        View.conversation_id==conversation,
        View.conversation_kind!='discussion').exists()


def received(db, message, user_id, discussion=False):
    from models import AppNotification
    if discussion:
        from discussion_message_actions import ready
        from discussion_chat_models import DiscussionMessage as Message, DiscussionMessageAction as Action, DiscussionMention as Mention
        # 讨论消息 ID 跨群唯一。先按账号算出集合，避免目录中为每条候选消息做相关查询。
        # 外层提及列表也引用 Mention，显式禁止自动关联。NOT IN 集合不能含 NULL。
        ack = message.id.in_(select(Action.message_id).where(
            Action.user_id == user_id, Action.acknowledged_at.is_not(None)
        ).correlate(None)) if ready(db) else false()
        from discussion_mentions import ready as mentions_ready
        read = message.id.in_(select(Mention.message_id).join(
            AppNotification, AppNotification.id == Mention.notification_id
        ).where(Mention.user_id == user_id, AppNotification.recipient_user_id == user_id,
                AppNotification.is_read.is_(True)).correlate(None)) if mentions_ready(db) else false()
        Reply = aliased(Message)
        replied = message.id.in_(select(Reply.reply_to_id).where(
            Reply.reply_to_id.is_not(None), Reply.sender_id == user_id, Reply.recalled_at.is_(None)
        ).correlate(None))
    else:
        from models import ChatProjectMessage, ChatProjectMessageAcknowledgement as Ack, ChatMentionNotificationTarget as Target
        from chat_schema import phase_one_ready
        ack = select(Ack.message_id).where(Ack.message_id == message.id, Ack.user_id == user_id).exists()
        read = select(Target.message_id).join(AppNotification, AppNotification.id == Target.notification_id).where(Target.message_id == message.id, AppNotification.recipient_user_id == user_id, AppNotification.is_read.is_(True)).exists() if phase_one_ready(db) else false()
        Reply = aliased(ChatProjectMessage)
        replied = select(Reply.id).where(Reply.reply_to_message_id == message.id, Reply.sender_user_id == user_id, Reply.recalled_at.is_(None)).exists()
    return or_(ack, read, replied, viewed(db,message,user_id,discussion))


def first_unread_id(db, kind, conversation_id, user_id):
    """在消息首屏写入阅读回执前，按会话未读统计口径查找第一条。"""
    if kind == 'discussion':
        from discussion_chat_models import DiscussionMember, DiscussionMessage as Message
        return (db.query(Message.id).join(DiscussionMember, DiscussionMember.room_id == Message.room_id)
                .filter(Message.room_id == conversation_id, DiscussionMember.user_id == user_id,
                        Message.id > DiscussionMember.last_read_id, Message.sender_id != user_id,
                        Message.recalled_at.is_(None), ~received(db, Message, user_id, discussion=True))
                .order_by(Message.id).limit(1).scalar())

    from models import (ChatProjectMessage as Message, ChatDirectMember,
                        AnnotationChatMember, ChatProjectMemberPref)
    model, column = {
        'annotation': (AnnotationChatMember, Message.annotation_project_id),
        'direct': (ChatDirectMember, Message.direct_conversation_id),
        'translation': (ChatProjectMemberPref, Message.project_id),
    }[kind]
    member = db.get(model, (conversation_id, user_id))
    if not member:
        return None
    return (db.query(Message.id)
            .filter(column == conversation_id, Message.sequence_no > (member.last_read_sequence or 0),
                    Message.message_type == 'user', Message.sender_user_id != user_id,
                    Message.recalled_at.is_(None), ~received(db, Message, user_id))
            .order_by(Message.sequence_no).limit(1).scalar())


def settle_received(db, message, user_id, discussion=False):
    from models import AppNotification
    from chat_time import BUSINESS_TIMEZONE
    from chat_message_notifications import mark_notifications_read
    from chat_metadata_cache import cached_has_table
    if not cached_has_table(db, AppNotification.__tablename__):
        return False
    if discussion:
        from discussion_mentions import ready
        from discussion_chat_models import DiscussionMention
        filters = []
        if ready(db):
            ids = db.query(DiscussionMention.notification_id).filter(DiscussionMention.message_id == message.id, DiscussionMention.user_id == user_id)
            filters.append(AppNotification.id.in_(ids))
        stamp = getattr(message, 'created_at', None)
        if stamp is not None:
            if stamp.tzinfo:
                stamp = stamp.astimezone(BUSINESS_TIMEZONE).replace(tzinfo=None)
            filters.append(
                (AppNotification.related_project_type == 'discussion')
                & (AppNotification.related_entity_id == message.room_id)
                & (AppNotification.notification_type == 'discussion_chat')
                & (AppNotification.created_at == stamp)
            )
        if not filters:
            return False
        query = db.query(AppNotification).filter(
            or_(*filters),
            AppNotification.recipient_user_id == user_id,
            AppNotification.is_read.is_not(True),
        )
    else:
        from chat_schema import phase_one_ready
        from models import ChatMentionNotificationTarget
        if not phase_one_ready(db):
            return False
        ids = db.query(ChatMentionNotificationTarget.notification_id).filter(ChatMentionNotificationTarget.message_id == message.id)
        query = db.query(AppNotification).filter(
            AppNotification.id.in_(ids),
            AppNotification.recipient_user_id == user_id,
            AppNotification.is_read.is_not(True),
        )
    return mark_notifications_read(query) > 0


def notify_settled(user_id, kind, project_id):
    from notification_ws import broadcast_to_users
    broadcast_to_users([user_id], {'type': 'chat_mention_changed', 'projectType': kind,
                                   'projectId': str(project_id), 'kind': 'read'})
