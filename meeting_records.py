"""会议记录及多人执行任务，同一事务保存。"""
import json
import re
from meeting_numbering import code_for
from datetime import datetime
from uuid import UUID, uuid4
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import inspect
from meeting_models import MeetingParticipant, MeetingActionTask
from meeting_service import visible_query, notify, publish, stamp
from chat_time import now, api_time
from models import AppUser
from search_matching import keyword_any


class ActionWrite(BaseModel):
    client_id: UUID
    user_ids: list[UUID] = Field(min_length=1, max_length=2000)
    category: Literal['project', 'non_project']
    content: str = Field(min_length=1, max_length=10000)
    due_at: datetime
    project_type: str = ''
    project_id: UUID | None = None

    @model_validator(mode='after')
    def validate_action(self):
        if not self.content.strip():
            raise ValueError('请填写具体任务')
        if self.due_at.tzinfo is None:
            raise ValueError('完成时间须携带UTC+8时区')
        if self.category == 'project' and (not self.project_id or self.project_type not in ('笔译项目', '口译项目', '标注项目', '招聘项目')):
            raise ValueError('项目任务须选择关联项目')
        self.due_at = stamp(self.due_at)
        return self


class RecordWrite(BaseModel):
    content: str = Field(default='', max_length=30000)
    document: dict | None = None
    version: int = Field(ge=0)
    actions: list[ActionWrite] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def validate_document(self):
        if self.document is None:
            return self
        if len(json.dumps(self.document, ensure_ascii=False)) > 1_000_000:
            raise ValueError('会议记录格式过多，请精简后保存')
        # 富文本只接受编辑器支持的文字和排版，不接受 HTML、图片或外部资源。
        blocks = {'paragraph','heading','bulletList','orderedList','blockquote','codeBlock','horizontalRule'}
        children = {'doc':blocks,'blockquote':blocks,'listItem':blocks,'bulletList':{'listItem'},
                    'orderedList':{'listItem'},'paragraph':{'text','hardBreak'},
                    'heading':{'text','hardBreak'},'codeBlock':{'text'}}
        def visit(node, allowed, depth=0):
            if depth>30 or not isinstance(node,dict) or set(node)-{'type','text','attrs','marks','content'}:
                raise ValueError('会议记录格式不正确')
            kind=node.get('type')
            if not isinstance(kind,str) or kind not in allowed:
                raise ValueError('会议记录包含不支持的内容')
            attrs=node.get('attrs',{})
            keys={'heading':{'level'},'orderedList':{'start','type'},'codeBlock':{'language'}}
            if not isinstance(attrs,dict) or set(attrs)-keys.get(kind,set()):
                raise ValueError('会议记录排版属性不正确')
            if kind=='heading' and attrs.get('level') not in (1,2,3):
                raise ValueError('会议记录标题级别不正确')
            if kind=='orderedList' and (not isinstance(attrs.get('start',1),int) or attrs.get('type') not in (None,'1','a','A','i','I')):
                raise ValueError('会议记录编号格式不正确')
            if kind=='codeBlock' and not re.fullmatch(r'[\w+-]{0,50}',str(attrs.get('language') or '')):
                raise ValueError('代码块格式不正确')
            marks=node.get('marks',[])
            if not isinstance(marks,list):
                raise ValueError('会议记录文字格式不正确')
            for mark in marks:
                if not isinstance(mark,dict) or set(mark)-{'type','attrs'} or mark.get('type') not in (
                        'bold','italic','strike','code','textColor','highlight','underline'):
                    raise ValueError('会议记录包含不支持的文字格式')
                values=mark.get('attrs',{})
                if not isinstance(values,dict) or set(values)-{'color'} or (
                        'color' in values and not re.fullmatch(r'#[0-9a-fA-F]{6}',str(values['color']))):
                    raise ValueError('会议记录文字颜色不正确')
            parts=node.get('content',[])
            if not isinstance(parts,list) or (kind not in children and parts):
                raise ValueError('会议记录段落格式不正确')
            if kind=='text':
                if not isinstance(node.get('text'),str) or not node['text']:
                    raise ValueError('会议记录文字不正确')
                return node['text']
            if kind=='hardBreak':
                return '\n'
            separator='' if kind in ('paragraph','heading','codeBlock') else '\n'
            return separator.join(visit(child,children[kind],depth+1) for child in parts)
        plain=visit(self.document,{'doc'})
        if len(plain)>30000:
            raise ValueError('会议记录不能超过30000字')
        self.content=plain
        return self


def serialize(db, rows):
    ids = {uid for row in rows for uid in (row.arranger_id, row.assignee_id)}
    names = {u.id: u.full_name or u.username for u in db.query(AppUser).filter(AppUser.id.in_(ids))} if ids else {}
    memberships = {(p.meeting_id, p.user_id) for p in db.query(MeetingParticipant).filter(MeetingParticipant.meeting_id.in_({r.meeting_id for r in rows}))} if rows else set()
    return [api_time({key: getattr(row, key) for key in ('id', 'meeting_id', 'assignee_id', 'arranger_id', 'category', 'content', 'project', 'due_at', 'assigned_at', 'status', 'completed_at', 'revision')} | {
        'arranger_name': names.get(row.arranger_id, ''), 'assignee_name': names.get(row.assignee_id, ''),
        'can_view_meeting': (row.meeting_id, row.assignee_id) in memberships or row.arranger_id == row.assignee_id}) for row in rows]


def save(db, user, meeting_id, data):
    row = visible_query(db, user).filter_by(id=meeting_id).populate_existing().with_for_update().first()
    if not row:
        raise HTTPException(404, '会议不存在或无权编辑')
    if row.record_version != data.version:
        raise HTTPException(409, '会议记录已有新版本，请刷新后核对，原草稿仍保留')
    active = {u.id for u in db.query(AppUser).filter(AppUser.is_active.is_(True), AppUser.is_deleted.is_(False))}
    total = sum(len(set(a.user_ids)) for a in data.actions)
    if total > 2000:
        raise HTTPException(422, '一次最多安排2000个人次任务，请分批保存')
    prepared = []
    for action in data.actions:
        if not set(action.user_ids) <= active:
            raise HTTPException(422, '请选择在职的任务执行人')
        project = {}
        if action.category == 'project':
            from report_project_picker import resolve
            project = resolve(db, action.project_type, action.project_id)
        prepared.append((action, project))
    events = []
    moment = now()
    task_count = 0
    for action, project in prepared:
        for uid in set(action.user_ids):
            existing = db.query(MeetingActionTask).filter_by(client_id=action.client_id, assignee_id=uid).first()
            if existing:
                if existing.meeting_id != row.id or existing.arranger_id != user.id:
                    raise HTTPException(409, '任务请求编号重复')
                continue
            task = MeetingActionTask(id=uuid4(), client_id=action.client_id, meeting_id=row.id, assignee_id=uid,
                arranger_id=user.id, assigned_at=moment, category=action.category, content=action.content.strip(), project=project, due_at=action.due_at)
            db.add(task)
            task_count += 1
            events.extend(notify(db, [uid], row, f'会议任务安排 · {code_for(db, row)}',
                f'{user.full_name or user.username}安排：{action.content[:200]}；完成时间：{action.due_at:%Y年%m月%d日 %H:%M}（UTC+8）。请到我的任务与思考查看。', 'meeting_task'))
    association = row.association or {}
    document = data.document
    if 'document' not in data.model_fields_set and data.content == row.record_content:
        document = association.get('record_document')
    changed = data.content != row.record_content or document != association.get('record_document')
    if not changed and not task_count:
        return {'version': row.record_version}
    entry = {
        'version': row.record_version + 1, 'editor_id': str(user.id),
        'editor_name': user.full_name or user.username, 'saved_at': moment.isoformat(),
        'content_changed': changed, 'task_count': task_count,
    }
    row.association = {**association, 'record_document':document,
                       'record_history': [*association.get('record_history', []), entry]}
    row.record_content, row.record_version = data.content, entry['version']
    db.commit()
    publish(events)
    return {'version': entry['version']}


def tasks(db, user, category, keyword, page, page_size):
    if not inspect(db.connection()).has_table('meeting_action_task'):
        raise HTTPException(503, '会议任务表尚未初始化')
    query = db.query(MeetingActionTask).filter_by(assignee_id=user.id)
    if category:
        query = query.filter_by(category=category)
    query = query.filter(keyword_any([MeetingActionTask.content], keyword))
    total = query.count()
    rows = query.order_by(MeetingActionTask.due_at, MeetingActionTask.id).offset((page-1)*page_size).limit(page_size).all()
    return {'items': serialize(db, rows), 'total': total}


class StatusWrite(BaseModel):
    status: Literal['pending', 'in_progress', 'completed']
    revision: int = Field(ge=1)


def status(db, user, task_id, data):
    row = db.query(MeetingActionTask).filter_by(id=task_id, assignee_id=user.id).with_for_update().first()
    if not row:
        raise HTTPException(404, '任务不存在或不属于本人')
    if row.revision != data.revision:
        raise HTTPException(409, '任务已更新，请刷新后重试')
    row.status, row.revision = data.status, row.revision+1
    row.completed_at = now() if data.status == 'completed' else None
    db.commit()
    return serialize(db, [row])[0]
