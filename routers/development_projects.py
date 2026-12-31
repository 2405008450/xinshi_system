from datetime import date, datetime, timedelta
from typing import Literal, get_args
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import selectinload

from annotation_progress_time import business_datetime, business_now
from business_numbering import allocate
from database import get_db
from department_models import Department, DepartmentMember
from development_models import DevelopmentProject as Project, DevelopmentProjectMember
from models import AppUser, Client, SubClient
from routers.auth import require_module_access
from search_matching import keyword_any

Subtype = Literal['AI咨询服务', 'AI应用服务', '行业系统开发项目', '行业工具开发项目',
                  '通用系统开发项目', '通用工具开发项目', '翻译平台开发项目', '翻译工具开发项目']
Status = Literal['待启动', '进行中', '待验收', '已交付', '已暂停', '已取消']
router = APIRouter(prefix='/development-projects', tags=['开发/AI项目'])
access = require_module_access('projects:read', 'projects:write')
roles = ('client_manager', 'project_manager', 'assignee')


class Update(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    task: str = Field(min_length=1, max_length=255)
    percentage: int = Field(ge=0, le=100)
    content: str = Field(min_length=1, max_length=30000)
    reason: str = Field(default='', max_length=3000)


team_roles = ('project_manager', 'assignee')


class DevelopmentTeam(BaseModel):
    project_manager_ids: list[UUID] = Field(min_length=1)
    assignee_ids: list[UUID] = Field(min_length=1)

    @model_validator(mode='before')
    @classmethod
    def accept_single_person(cls, values):
        if not isinstance(values, dict):
            return values
        data = dict(values)
        for role in team_roles:
            key = role + '_id'
            if key in data and key + 's' not in data:
                data[key + 's'] = [data.pop(key)]
        return data

    @model_validator(mode='after')
    def unique_members(self):
        for role in team_roles:
            key = role + '_ids'
            setattr(self, key, list(dict.fromkeys(getattr(self, key))))
        return self


class ProjectWrite(DevelopmentTeam):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    revision: int = 0
    client_id: UUID
    sub_client_id: UUID | None = None
    client_manager_id: UUID
    contract_path: str | None = Field(default=None, max_length=4000)
    contract_files: list[str] | None = None
    manager_reason: str = Field(default='', max_length=500)
    project_name: str = Field(min_length=1, max_length=255)
    project_subtype: Subtype
    project_status: Status
    customer_consultation_time: datetime
    delivery_time: datetime
    remarks: str = Field(default='', max_length=10000)
    update: Update | None = None

    @model_validator(mode='after')
    def validate_dates(self):
        self.customer_consultation_time = business_datetime(self.customer_consultation_time)
        self.delivery_time = business_datetime(self.delivery_time)
        if self.delivery_time < self.customer_consultation_time:
            raise ValueError('交付时间不能早于需求时间')
        return self


def person_key(item):
    name = (item['name'] + ' ' + item['username']).casefold()
    if any(d.strip().upper().startswith('IT') for d in item['departments']):
        return (0, name)
    for i, key in enumerate(('赵震锋', 'ethan', 'thomas'), 1):
        if key in name:
            return (i, name)
    return (4, name)


@router.get('/options')
def options(db=Depends(get_db), user=Depends(access)):
    people = {}
    for uid, name, login, old, department in db.query(
        AppUser.id, AppUser.full_name, AppUser.username, AppUser.department, Department.name
    ).outerjoin(DepartmentMember, DepartmentMember.user_id == AppUser.id).outerjoin(
        Department, Department.id == DepartmentMember.department_id
    ).filter(AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)):
        person = people.setdefault(uid, dict(id=uid, name=name or login, username=login, departments=[]))
        if department or old:
            person['departments'].append(department or old)
    return dict(people=sorted(people.values(), key=person_key), types=get_args(Subtype), statuses=get_args(Status))


def serialize(row):
    result = {c.name: getattr(row, c.name) for c in Project.__table__.columns}
    for field in ('customer_consultation_time', 'delivery_time', 'created_at', 'updated_at'):
        result[field] = business_datetime(result[field])
    for role in roles:
        person = getattr(row, role)
        names = [person.full_name or person.username]
        if role in team_roles:
            result[role + '_ids'] = row.team_ids(role)
            names.extend(m.user.full_name or m.user.username for m in row.members if m.role == role)
        result[role] = '、'.join(names)
    result.update(contract_path=row.contract_path, contract_files=row.contract_files)
    result.update(client_short_name=row.client.client_short_name, client_name=row.client.client_name,
                  sub_client_name=row.sub_client.client_short_name if row.sub_client else '')
    return result


@router.get('')
def page(keyword: str = '', project_subtype: Subtype | None = None, project_status: Status | None = None,
         client_id: UUID | None = None, client_manager_id: UUID | None = None,
         project_manager_id: UUID | None = None, assignee_id: UUID | None = None,
         project_manager_ids: str = '', assignee_ids: str = '',
         demand_from: date | None = None, demand_to: date | None = None,
         delivery_from: date | None = None, delivery_to: date | None = None,
         skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=200),
         db=Depends(get_db), user=Depends(access)):
    q = db.query(Project).join(Project.client).outerjoin(Project.sub_client)
    q = q.filter(keyword_any([Project.order_no, Project.project_name, Project.project_subtype,
                              Client.client_name, Client.client_short_name, SubClient.client_short_name,
                              SubClient.client_name], keyword))
    for field, value in [(Project.project_subtype, project_subtype), (Project.project_status, project_status),
                         (Project.client_id, client_id), (Project.client_manager_id, client_manager_id)]:
        if value:
            q = q.filter(field == value)
    for role, single, selected in [('project_manager', project_manager_id, project_manager_ids),
                                   ('assignee', assignee_id, assignee_ids)]:
        try:
            ids = {UUID(item) for item in selected.split(',') if item}
        except ValueError:
            raise HTTPException(422, '人员筛选条件无效')
        if single:
            ids.add(single)
        if ids:
            q = q.filter(Project.has_member(role, ids))
    for field, start, end in [(Project.customer_consultation_time, demand_from, demand_to),
                              (Project.delivery_time, delivery_from, delivery_to)]:
        if start:
            q = q.filter(field >= business_datetime(datetime.combine(start, datetime.min.time())))
        if end:
            q = q.filter(field < business_datetime(datetime.combine(end + timedelta(days=1), datetime.min.time())))
    total = q.count()
    rows = q.options(selectinload(Project.members).joinedload(DevelopmentProjectMember.user),
                     *(selectinload(getattr(Project, k)) for k in (*roles, 'client', 'sub_client')))
    return dict(total=total, items=[serialize(r) for r in rows.order_by(Project.created_at.desc(), Project.id).offset(skip).limit(limit)])


@router.get('/{uid}')
def detail(uid: UUID, db=Depends(get_db), user=Depends(access)):
    row = db.get(Project, uid)
    if not row:
        raise HTTPException(404, '开发/AI项目不存在')
    return serialize(row)


def locked(db, uid, revision):
    row = db.query(Project).filter_by(id=uid).with_for_update().first()
    if not row:
        raise HTTPException(404, '开发/AI项目不存在')
    if row.revision != revision:
        raise HTTPException(409, '项目已更新，请刷新后重试')
    return row


def has_finance(db, row):
    from project_customer_finance import ProjectCustomerFinanceHistory
    return db.query(ProjectCustomerFinanceHistory.id).filter_by(module='development', project_id=row.id).first() is not None


def generate_development_order_no(db):
    prefix = business_now().strftime('DP-%y%m%d-')
    minimum = max((int(no[len(prefix):]) for no, in db.query(Project.order_no).filter(
        Project.order_no.startswith(prefix)) if no[len(prefix):].isdigit()), default=0) + 1
    return allocate(db, 'development', prefix, minimum)


def save(db, user, data, row, *, order_no=None, commit=True):
    if not db.get(Client, data.client_id):
        raise HTTPException(422, '请选择已有客户')
    if data.sub_client_id and not db.query(SubClient.id).filter_by(id=data.sub_client_id, parent_client_id=data.client_id).first():
        raise HTTPException(422, '子客户与客户不匹配')
    if row.id and (row.client_id, row.sub_client_id) != (data.client_id, data.sub_client_id):
        if row.consultation_id or has_finance(db, row):
            raise HTTPException(409, '已关联咨询或财务记录，不能更换客户')
    ids = {data.client_manager_id} - {row.client_manager_id}
    for role in team_roles:
        ids.update(set(getattr(data, role + '_ids')) - set(row.team_ids(role)))
    if ids and db.query(AppUser).filter(AppUser.id.in_(ids), AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).count() != len(ids):
        raise HTTPException(422, '请选择有效人员')
    if data.update:
        entry = data.update
        previous = next((x for x in reversed(row.progress or []) if x['task'] == entry.task), None)
        if previous and previous['percentage'] > entry.percentage and not entry.reason:
            raise HTTPException(422, '回退进度请填写修改原因')
        row.progress = [*(row.progress or []), dict(**entry.model_dump(), actor=user.full_name or user.username,
                         actor_id=str(user.id), assignee_id=str(data.assignee_ids[0]),
                         assignee_ids=list(map(str, data.assignee_ids)), at=business_now().isoformat())]
    from project_client_manager import apply
    if row.id and row.client_manager_id != data.client_manager_id:
        if not data.manager_reason:
            raise HTTPException(422, '请填写客户经理调整原因')
        apply(db, 'development', row, data.client_manager_id, data.manager_reason, user.id)
    members = []
    for role in team_roles:
        first, *others = getattr(data, role + '_ids')
        setattr(row, role + '_id', first)
        members.extend(DevelopmentProjectMember(role=role, user_id=uid, position=pos)
                       for pos, uid in enumerate(others, 2))
    row.members = members
    excluded = {'revision', 'update', 'manager_reason', 'project_manager_ids', 'assignee_ids'}
    for key, value in data.model_dump(exclude=excluded).items():
        if key in ('contract_path', 'contract_files') and key not in data.model_fields_set:
            continue
        setattr(row, key, value)
    if not row.id:
        row.order_no = order_no or generate_development_order_no(db)
        row.created_by = user.id
        db.add(row)
        db.flush()
        apply(db, 'development', row, data.client_manager_id, '创建开发/AI项目', user.id, creating=True)
    row.revision = data.revision + 1
    if not commit:
        db.flush()
        return row
    db.commit()
    db.refresh(row)
    return serialize(row)


@router.post('')
def create(data: ProjectWrite, db=Depends(get_db), user=Depends(access)):
    if data.revision:
        raise HTTPException(422, '新增项目版本无效')
    return save(db, user, data, Project())


@router.put('/{uid}')
def edit(uid: UUID, data: ProjectWrite, db=Depends(get_db), user=Depends(access)):
    return save(db, user, data, locked(db, uid, data.revision))


@router.delete('/{uid}')
def delete(uid: UUID, revision: int, db=Depends(get_db), user=Depends(access)):
    row = locked(db, uid, revision)
    if row.consultation_id or has_finance(db, row):
        raise HTTPException(409, '已关联咨询或财务记录，不能删除')
    db.delete(row)
    db.commit()
    return {'ok': True}
