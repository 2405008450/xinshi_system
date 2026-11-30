"""简历处理清单和来源记录的幂等同步。"""
from uuid import UUID
from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import inspect
from chat_time import now, api_time
from workflow_extension_models import ResumeProcessing, ResumeProcessingAction
from resource_models import ResourcePerson
from search_matching import keyword_any

SOURCES = ('招聘项目', '口译项目', '标注项目', '每日资源开拓', '其他来源')
CONTACT_FIELDS = ('contact_info', 'primary_phone', 'secondary_phone', 'primary_email', 'secondary_email', 'wechat', 'whatsapp', 'qq', 'skype', 'line', 'other_contact')


def require_ready(db):
    if not inspect(db.connection()).has_table(ResumeProcessing.__tablename__):
        raise HTTPException(503, '简历处理表尚未初始化，请联系管理员')


def person_contacts(person):
    return {key: str(getattr(person, key, '') or '').strip() for key in CONTACT_FIELDS if str(getattr(person, key, '') or '').strip()}


def sync_person(db, person, source, source_id=None, *, actor_id=None, contact_info=None):
    require_ready(db)
    source_id = source_id or person.id
    row = db.query(ResumeProcessing).filter_by(source_kind=source, source_id=source_id).with_for_update().first()
    if not row:
        row = ResumeProcessing(source_kind=source, source_id=source_id, revision=0, processed=False)
        db.add(row)
    contacts = person_contacts(person)
    if contact_info:
        contacts['contact_info'] = contact_info
    row.person_id, row.full_name = person.id, person.full_name
    row.contacts, row.resume_path = contacts, person.resume_path or ''
    row.updated_by, row.updated_at, row.revision = actor_id, now(), row.revision + 1
    db.flush()
    return row


class ResumeWrite(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    contacts: dict[str, str] = Field(default_factory=dict, max_length=20)
    resume_path: str = Field(default='', max_length=4000)
    source_kind: str
    source_other: str = Field(default='', max_length=255)
    processed: bool = False
    revision: int = Field(default=0, ge=0)

    @model_validator(mode='after')
    def clean(self):
        self.full_name = self.full_name.strip()
        self.contacts = {k: v.strip() for k, v in self.contacts.items() if v.strip()}
        if not self.full_name or not self.contacts:
            raise ValueError('请填写姓名和至少一种联系方式')
        if any(k not in CONTACT_FIELDS for k in self.contacts) or any(len(v) > 500 for v in self.contacts.values()):
            raise ValueError('联系方式类型或长度无效')
        if self.source_kind not in SOURCES or (self.source_kind == '其他来源' and not self.source_other.strip()):
            raise ValueError('请选择简历来源，其他来源需填写内容')
        return self


class ActionWrite(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    resume_path: str = Field(default='', max_length=4000)
    notes: str = Field(default='', max_length=10000)
    processed: bool = False
    revision: int = Field(default=0, ge=0)


def actions(db, resume_id):
    from models import AppUser
    rows = db.query(ResumeProcessingAction).filter_by(resume_id=resume_id).order_by(ResumeProcessingAction.filled_at, ResumeProcessingAction.id).all()
    ids = {uid for row in rows for uid in (row.filled_by, row.processed_by) if uid}
    names = {u.id: u.full_name or u.username for u in db.query(AppUser).filter(AppUser.id.in_(ids))} if ids else {}
    return [api_time({key: getattr(row, key) for key in ('id', 'name', 'resume_path', 'notes', 'processed', 'revision', 'filled_at', 'processed_at')} | {'filled_by_name': names.get(row.filled_by, ''), 'processed_by_name': names.get(row.processed_by, '')}) for row in rows]


def save_action(db, user, resume_id, data, action_id=None):
    require_ready(db)
    if not db.get(ResumeProcessing, resume_id):
        raise HTTPException(404, '简历处理记录不存在')
    row = db.query(ResumeProcessingAction).filter_by(id=action_id, resume_id=resume_id).with_for_update().first() if action_id else ResumeProcessingAction(resume_id=resume_id, revision=0, filled_by=user.id, filled_at=now(), processed=False)
    if row is None:
        raise HTTPException(404, '行动记录不存在')
    if row.revision != data.revision:
        raise HTTPException(409, '行动已更新，请刷新后重试')
    if not data.name.strip():
        raise HTTPException(422, '请填写行动名称')
    if data.processed and not row.processed:
        row.processed_by, row.processed_at = user.id, now()
    if not data.processed:
        row.processed_by, row.processed_at = None, None
    row.name, row.resume_path, row.notes, row.processed = data.name.strip(), data.resume_path.strip(), data.notes, data.processed
    row.revision += 1
    db.add(row); db.commit()
    return actions(db, resume_id)


def serialize(row):
    return api_time({key: getattr(row, key) for key in ('id', 'person_id', 'full_name', 'contacts', 'resume_path', 'source_kind', 'source_other', 'processed', 'revision', 'created_at', 'updated_at')})


def listing(db, keyword='', processed=None, source='', skip=0, limit=30):
    require_ready(db)
    query = db.query(ResumeProcessing).filter(keyword_any([ResumeProcessing.full_name, ResumeProcessing.resume_path, ResumeProcessing.source_kind, ResumeProcessing.source_other], keyword))
    if processed is not None:
        query = query.filter(ResumeProcessing.processed == processed)
    if source:
        query = query.filter(ResumeProcessing.source_kind == source)
    return {'total': query.count(), 'items': [serialize(row) for row in query.order_by(ResumeProcessing.updated_at.desc(), ResumeProcessing.id).offset(skip).limit(limit)]}


def save(db, user, data, row_id=None):
    require_ready(db)
    row = db.query(ResumeProcessing).filter_by(id=row_id).with_for_update().first() if row_id else ResumeProcessing(revision=0)
    if row is None:
        raise HTTPException(404, '简历处理记录不存在')
    if row.revision != data.revision:
        raise HTTPException(409, '记录已更新，请刷新后重试')
    for key, value in data.model_dump(exclude={'revision'}).items():
        setattr(row, key, value)
    row.updated_by, row.updated_at, row.revision = user.id, now(), row.revision + 1
    db.add(row)
    db.commit()
    return serialize(row)
