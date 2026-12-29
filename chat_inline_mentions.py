"""个人提及兜底。正文只能补充已有成员，不能邀请入群或展开群组。"""
import re
from collections import Counter

from fastapi import HTTPException


_TOKEN = re.compile(
    r'(?<![A-Za-z0-9._%+@＠/-])(?:\+)?[@＠]([\w-]+)'
    r'(?=$|[\s@＠，。！？；：、,!?;:（）()【】「」…~～]|[.](?!\w))'
)


def inline_names(content):
    if not content or ('@' not in content and '＠' not in content):
        return set()
    return {
        name for line in content.splitlines()
        if not line.lstrip().startswith(('>', '＞', '引用：', '转发：'))
        for name in _TOKEN.findall(line)
        if name not in ('所有人', '所有项目经理', '全体', '部门')
    }


def complete_mentions(db, kind, room_id, sender_id, content, explicit, limit=20, *, mention_all=False):
    """名字须在完整账号目录中唯一，即使另一个同名账号已离群或停用。"""
    from sqlalchemy import and_, func
    from chat_access_service import MEMBERS
    from models import AppUser, ChatDirectMember

    ids = set(explicit or ())
    if not mention_all and re.search(r'(?:^|\s)[@＠]所有人(?=$|[\s，。！？,!?])', content or ''):
        raise HTTPException(422, '请从 @ 列表选择“所有人”，确认发送全体提醒')
    names = inline_names(content)
    if not names:
        return ids
    model, room = ((ChatDirectMember, ChatDirectMember.conversation_id)
                   if kind == 'direct' else MEMBERS[kind])
    display = func.coalesce(func.nullif(AppUser.full_name, ''), AppUser.username)
    rows = db.query(AppUser.id, display, AppUser.is_active, AppUser.is_deleted, model.user_id).select_from(
        AppUser).outerjoin(model, and_(model.user_id == AppUser.id, room == room_id)).filter(
        display.in_(names)).all()
    counts = Counter(row[1] for row in rows)
    ids.update(uid for uid, name, active, deleted, member in rows
               if member and active and not deleted and uid != sender_id and counts[name] == 1)
    if len(ids - {sender_id}) > limit:
        raise HTTPException(422, f'每条消息最多提及{limit}人，请分开发送')
    return ids
