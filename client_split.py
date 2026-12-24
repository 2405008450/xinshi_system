"""客户拆分：按当前可见资料分配，预览和确认均重新核对资料与权限。"""
import hmac
import json
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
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
PROJECT_PREFIXES = tuple(f'project:{kind}:' for kind in projects.MODELS if kind != 'consultation')


class Source(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    client_id: UUID


class Plan(Source):
    new_code: str = Field(min_length=1, max_length=50)
    client_name: str = Field(min_length=1, max_length=255)
    client_short_name: str = Field(min_length=1, max_length=100)
    english_name: str | None = Field(None, max_length=255)
    english_short_name: str | None = Field(None, max_length=100)
    assignments: dict[str, StrictInt | Literal['both']]
    token: str = Field(pattern=r'^[0-9a-f]{64}$')


class ConfirmedPlan(Plan):
    confirm_receipts: StrictBool = False
    confirm_bindings: StrictBool = False


def _token(stage, *values):
    raw = json.dumps(['client-split:v1', stage, *values], ensure_ascii=False,
                     sort_keys=True, separators=(',', ':'), default=str).encode()
    return hmac.new(SECRET_KEY.encode(), raw, 'sha256').hexdigest()


def _share_mode(row):
    if row['key'].startswith('contact:'):
        return 'single'
    if row['key'].startswith('project:') and row['raw'].get('members'):
        return 'single' if row['raw']['restricted'] else 'reference'
    return 'copy'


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
    public = [dict({k: row[k] for k in ('key', 'section', 'label', 'value', 'group') if k in row},
                   share_mode=_share_mode(row),
                   original_only=row['key'].startswith('project:') and bool(row['raw'].get('restricted'))) for row in rows]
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
        # 只返回核对名称所需的资料。拆分不接受重名放行令牌。
        fields = ('id', 'client_code', 'client_name', 'client_short_name', 'reasons')
        raise HTTPException(422, dict(code='client_duplicate', message='新客户的全称或简称与已有客户重复，请核对后修改',
                                     items=[{k: item[k] for k in fields} for item in matches['items']]))


def _check_assignments(rows, assignments):
    if set(assignments) != {r['key'] for r in rows} or not set(assignments.values()) <= {1, 2, 'both'}:
        raise HTTPException(422, '每条资料至少要分配给一家客户')
    groups = {}
    selected, shared, references = set(), set(), set()
    for row in rows:
        group = row.get('group')
        key = row['key']
        side = assignments[key]
        if row.get('original_only') and side != 1:
            raise HTTPException(422, f'「{row["label"]}」需核对关联资料的权限和客户归属，请先保留在原客户')
        if group and groups.setdefault(group, side) != side:
            raise HTTPException(422, f'「{row["label"]}」及其关联资料应分给同一客户')
        if side == 'both':
            if row['share_mode'] == 'single':
                raise HTTPException(422, f'「{row["label"]}」只能分配给一家客户')
            if row['share_mode'] == 'reference':
                references.add(key)
                continue
            shared.add(key)
        if side != 1:
            selected.add(key)
    if not selected and not references:
        raise HTTPException(422, '请至少将一条资料分配给新客户')
    return selected, shared, references


def _save(db, source, user, data, parts, selected, shared, references, checked, review):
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
    profile.transfer(db, source, target, selected, user, stamp, shared_keys=shared)
    finance.transfer(db, source, target, selected, user, stamp, shared_keys=shared)
    db.flush()
    projects.transfer(db, source, target, selected, user, stamp, current=parts[projects], checked=checked,
                      shared_keys=shared)
    source.updated_at = now
    changes = [dict(section='客户拆分', label='新增客户', source_code=source.client_code,
                    before=source.client_short_name, after=target.client_short_name)]
    if review:
        from client_split_receipts import transfer as transfer_receipts
        changes.extend(finance.transfer_project_finance(db, source, target, review['payment'], user, stamp))
        changes.extend(transfer_receipts(db, source, target, review['receipts'], user, stamp))
    for module, rows in parts.items():
        for row in rows:
            members = row['raw'].get('members') if module is projects else None
            for member in members or [row]:
                section = row['section']
                if members:
                    section = '新咨询' if member['kind'] == 'consultation' else '关联项目'
                change = dict(section=section, label=member['label'], source_code=source.client_code,
                              before=source.client_code, after=code if row['key'] in selected else source.client_code)
                if member.get('unassigned'):
                    change['before'] = '未登记客户'
                    if row['key'] not in selected:
                        change['after'] = '未登记客户'
                if row['key'] in shared:
                    change['after'] = f'{source.client_code}（保留）、{code}（复制）'
                elif row['key'] in references:
                    # 唯一归属留在原客户。档案按业务主键读取现有记录，不另建订单或咨询。
                    change['after'] = (f'{source.client_code}（项目归属）、{code}（仅查看），咨询仍未登记客户'
                                       if member.get('unassigned') else f'{source.client_code}（归属）、{code}（仅查看）')
                    change['split_reference'] = dict(kind=member['kind'], id=member['id'], owner_id=str(source.id))
                changes.append(change)
    db.add(ClientConsolidationHistory(
        target_id=target.id, target_code=code, target_name=target.client_name,
        source_ids=[str(source.id)], sources=[dict(client_code=source.client_code, client_name=source.client_name)],
        changes=changes, actor_id=user.id, actor_name=user.full_name or user.username, occurred_at=stamp))
    result = dict(message=f'已拆分客户，新客户编号为 {code}。', client_id=source.id,
                  new_client_id=target.id, new_code=code)
    db.commit()
    return result


def _execute(db, user, data, *, save):
    if save and any(side == 2 and key.startswith(PROJECT_PREFIXES) for key, side in data.assignments.items()):
        # 与进账核对保持相同的加锁顺序，先锁进账再锁客户及项目。
        from incoming_payments import lock
        lock(db)
    source, parts, current = _read(db, user, data.client_id, lock=save)
    if data.new_code != current['new_code']:
        raise HTTPException(409, '客户编号已变化，请重新加载后核对')
    if not save and not hmac.compare_digest(current['token'], data.token):
        raise HTTPException(409, '资料或拆分方案已变化，请重新加载、分配并确认')
    _check_names(db, user, source, data, save)
    rows = current['items']
    selected, shared, references = _check_assignments(rows, data.assignments)
    review = {}
    checked = projects.validate(db, source, parts[projects], selected, user, shared_keys=shared, review=review, lock=save)
    receipts = [item for section in review.values() for item in section['items']]
    binding_count = review.get('receipts', {}).get('binding_count', 0)
    confirmed = _token('apply', current['token'], data.model_dump(exclude={'token', 'confirm_receipts', 'confirm_bindings'}),
                       {key: section['fingerprint'] for key, section in review.items()}, receipts, binding_count)
    if save:
        if not hmac.compare_digest(confirmed, data.token):
            raise HTTPException(409, '客户资料、收款资料或拆分方案已变化，请重新加载并预览')
        if receipts and not data.confirm_receipts:
            raise HTTPException(422, '请先核对并确认收款资料随项目转入新客户')
        if binding_count and not data.confirm_bindings:
            raise HTTPException(422, '请确认付款户名绑定随项目转移，后续进账将按新客户匹配')
        return _save(db, source, user, data, parts, selected, shared, references, checked, review)
    warnings = ['只选 2 的资料将转入新客户。原始凭证、流水和历史记录保留，转移不重复记账。']
    if shared:
        warnings.append(f'双选的 {len(shared)} 项资料将保留在原客户，并复制到新客户。')
    if references:
        warnings.append(f'双选的 {len(references)} 组项目或新咨询可在双方的「合作项目」中查看，仍归原客户，不重复统计。')
    if any(k.startswith(('project:', 'finance:')) for k in selected):
        warnings.append('请核对两家客户的项目、结算设置和开票资料，尤其是尚未开票的项目。')
    return dict(token=confirmed, warnings=warnings, receipts=receipts, binding_count=binding_count,
                counts=dict(original=len(rows) - len(selected - shared), created=len(selected) + len(references)))


@router.post('/preview')
def preview(data: Plan, db=Depends(get_db), user=Depends(get_current_user)):
    return _execute(db, user, data, save=False)


@router.post('/apply')
def apply(data: ConfirmedPlan, db=Depends(get_db), user=Depends(get_current_user)):
    try:
        return _execute(db, user, data, save=True)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '客户编号或关联资料发生冲突，拆分未保存，请重新加载后核对') from None
    except Exception:
        db.rollback()
        raise
