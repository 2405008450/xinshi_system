"""客户拆分：按当前可见资料分配，预览和确认均重新核对资料与权限。"""
import hmac
import json
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy.exc import IntegrityError

import business_numbering as numbering
import client_duplicate_check as duplicates
import client_operator
import client_registration_source
import client_split_finance as finance
import client_split_profile as profile
import client_split_projects as projects
from annotation_progress_time import business_now
from client_consolidation_history import ClientConsolidationHistory
from database import get_db
from models import Client
from routers.auth import SECRET_KEY, get_current_user, require_permission


router = APIRouter(prefix='/clients/split', tags=['客户梳理'], dependencies=[
    Depends(require_permission('clients:read')), Depends(require_permission('clients:write')),
])
PROVIDERS = (profile, finance, projects)
NAMES = ('client_name', 'client_short_name', 'english_name', 'english_short_name')


class Source(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    client_id: UUID


class Plan(Source):
    new_code: str = Field(min_length=1, max_length=50)
    client_name: str = Field(min_length=1, max_length=255)
    client_short_name: str = Field(min_length=1, max_length=100)
    english_name: str | None = Field(None, max_length=255)
    english_short_name: str | None = Field(None, max_length=100)
    assignments: dict[str, StrictInt]
    token: str = Field(pattern=r'^[0-9a-f]{64}$')


def _token(stage, *values):
    raw = json.dumps(['client-split:v1', stage, *values], ensure_ascii=False,
                     sort_keys=True, separators=(',', ':'), default=str).encode()
    return hmac.new(SECRET_KEY.encode(), raw, 'sha256').hexdigest()


def _read(db, user, uid, *, lock=False):
    q = db.query(Client).filter(Client.id == uid).populate_existing()
    source = (q.with_for_update(of=Client) if lock else q).one_or_none()
    if not source:
        raise HTTPException(404, '客户档案不存在，请重新查询')
    identity = {key: getattr(source, key) for key in ('id', 'client_code', *NAMES)}
    parts = {p: list(p.items(db, source, user, lock=lock)) for p in PROVIDERS}
    rows = [row for group in parts.values() for row in group]
    if len({row['key'] for row in rows}) != len(rows):
        raise HTTPException(409, '拆分资料存在重复标识，请核对客户档案')
    code = numbering.allocate(db, *numbering.spec(db, 'client'), preview_only=True)
    revision = _token('source', user.id, identity, source.updated_at, sorted(rows, key=lambda r: r['key']))
    token = _token('prepare', revision, code)
    public = [{k: row[k] for k in ('key', 'section', 'label', 'value', 'group') if k in row} for row in rows]
    return source, parts, dict(source=identity, new_code=code, items=public, token=token, revision=revision)


@router.post('/prepare')
def prepare(data: Source, db=Depends(get_db), user=Depends(get_current_user)):
    return _read(db, user, data.client_id)[2]


def _check_names(db, user, source, data, lock):
    for field, label in (('client_name', '全称'), ('client_short_name', '简称')):
        name = duplicates._key(getattr(data, field))
        if not name or name == duplicates._key(getattr(source, field)):
            raise HTTPException(422, f'请修改新客户的{label}')
    if lock:
        duplicates.lock_names(db, data.client_name, data.client_short_name)
    matches = duplicates.check(db, user.id, data.client_name, data.client_short_name, exact_only=True)
    if matches['items']:
        raise HTTPException(422, '新客户的全称或简称与已有客户重复，请核对后修改')


def _check_assignments(rows, assignments):
    if set(assignments) != {r['key'] for r in rows} or not set(assignments.values()) <= {1, 2}:
        raise HTTPException(422, '请将每条资料分配给原客户或新客户')
    groups = {}
    for row in rows:
        group = row.get('group')
        side = assignments[row['key']]
        if group and groups.setdefault(group, side) != side:
            raise HTTPException(422, f'「{row["label"]}」及其关联资料应分给同一客户')
    selected = {key for key, side in assignments.items() if side == 2}
    if not selected:
        raise HTTPException(422, '请至少将一条资料分配给新客户')
    return selected


def _save(db, source, user, data, parts, selected, checked):
    stamp = business_now()
    code = numbering.allocate(db, *numbering.spec(db, 'client'))
    if code != data.new_code:
        raise HTTPException(409, '客户编号已变化，请重新加载后核对')
    now = stamp.replace(tzinfo=None)
    target = Client(id=uuid4(), client_code=code, client_status='pending', created_at=now, updated_at=now,
                    **{k: getattr(data, k) or None for k in NAMES})
    db.add(target)
    db.flush()
    client_registration_source.record(db, target.id, 'clients')
    client_operator.record(db, target.id, user, 'client_split')
    profile.transfer(db, source, target, selected, user, stamp)
    finance.transfer(db, source, target, selected, user, stamp)
    db.flush()
    projects.transfer(db, source, target, selected, user, stamp, current=parts[projects], checked=checked)
    source.updated_at = now
    changes = [dict(section='客户拆分', label='新增客户', source_code=source.client_code,
                    before=source.client_short_name, after=target.client_short_name)]
    for module, rows in parts.items():
        for row in rows:
            members = row['raw'].get('members') if module is projects else None
            for member in members or [row]:
                section = row['section']
                if members:
                    section = '新咨询' if member['kind'] == 'consultation' else '关联项目'
                changes.append(dict(section=section, label=member['label'],
                                    source_code=source.client_code, before=source.client_code,
                                    after=code if row['key'] in selected else source.client_code))
    db.add(ClientConsolidationHistory(
        target_id=target.id, target_code=code, target_name=target.client_name,
        source_ids=[str(source.id)], sources=[dict(client_code=source.client_code, client_name=source.client_name)],
        changes=changes, actor_id=user.id, actor_name=user.full_name or user.username, occurred_at=stamp))
    result = dict(message=f'已拆分客户，{len(selected)} 项资料已转入 {code}。', client_id=source.id,
                  new_client_id=target.id, new_code=code)
    db.commit()
    return result


def _execute(db, user, data, *, save):
    source, parts, current = _read(db, user, data.client_id, lock=save)
    if data.new_code != current['new_code']:
        raise HTTPException(409, '客户编号已变化，请重新加载后核对')
    confirmed = _token('apply', current['token'], data.model_dump(exclude={'token'}))
    if not hmac.compare_digest(confirmed if save else current['token'], data.token):
        raise HTTPException(409, '资料或拆分方案已变化，请重新加载、分配并确认')
    _check_names(db, user, source, data, save)
    rows = current['items']
    selected = _check_assignments(rows, data.assignments)
    checked = projects.validate(db, source, parts[projects], selected, user)
    if save:
        return _save(db, source, user, data, parts, selected, checked)
    warnings = ['分给新客户的资料将从原客户移出。已生成的财务单据和历史记录保留原归属。']
    if any(k.startswith(('project:', 'finance:')) for k in selected):
        warnings.append('请核对两家客户的项目、结算设置和开票资料，尤其是尚未开票的项目。')
    return dict(token=confirmed, warnings=warnings, counts=dict(original=len(rows)-len(selected), created=len(selected)))


@router.post('/preview')
def preview(data: Plan, db=Depends(get_db), user=Depends(get_current_user)):
    return _execute(db, user, data, save=False)


@router.post('/apply')
def apply(data: Plan, db=Depends(get_db), user=Depends(get_current_user)):
    try:
        return _execute(db, user, data, save=True)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '客户编号或关联资料发生冲突，拆分未保存，请重新加载后核对') from None
    except Exception:
        db.rollback()
        raise
