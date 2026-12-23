"""按用户所选资料梳理客户。服务端重建预览，确认后一次性保存资料、项目归属与调整记录。"""
from hashlib import sha256
import hmac
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

import client_acquisition_source as acquisition
import client_consolidation_contacts as people
import client_consolidation_extras as extras
import client_consolidation_projects as projects
import client_cooperation_auto as cooperation
import client_duplicate_check as duplicates
import client_name_history as names
import translation_customer_type as customer_types
from annotation_progress_time import business_datetime, business_now
from client_consolidation_history import ClientConsolidationHistory, history_page, public_change
from database import get_db
from models import Client, SubClient
from routers import auth
from routers.auth import SECRET_KEY, get_current_user, require_permission
from schemas import ClientUpdate

router = APIRouter(prefix='/clients/consolidation', tags=['客户梳理'],
                   dependencies=[Depends(require_permission('clients:read'))])
WRITE = [Depends(require_permission('clients:write'))]
PROFILE = {
    'client_short_name': '客户简称', 'client_name': '客户全称', 'customer_type': '客户类型',
    'english_short_name': '英文简称', 'english_name': '英文全称', 'client_status': '客户状态',
    'field_level1': '客户领域一级', 'field_level2': '客户领域二级', 'client_source': '客户来源',
}
REGION = {'country': '国家', 'province': '省份', 'city': '地级市', 'district': '区县',
          'detailed_address': '详细地址', 'full_address': '完整地址'}
TEXTS = {'remarks': '备注', 'cooperation_info': '合作信息'}
STATUS = {'active': '合作中', 'inactive': '已停止', 'pending': '待合作'}


class RequestModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Compare(RequestModel):
    client_ids: list[UUID] = Field(min_length=1)


class Selection(RequestModel):
    source_id: UUID
    key: str = Field(min_length=1, max_length=160)


class Plan(RequestModel):
    target_id: UUID
    selections: list[Selection] = Field(min_length=1)


class Apply(Plan):
    token: str = Field(pattern=r'^[a-f0-9]{64}$')


def _json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, default=str, separators=(',', ':')).encode()


def _display(key, value):
    return STATUS.get(value, value) if key == 'client_status' else people.plain_text(value)


def _items(db, client, user, orders):
    for section, fields in [('基本信息', PROFILE), ('客户地域', REGION), ('其他资料', TEXTS)]:
        for key, label in fields.items():
            raw = getattr(client, key)
            if key == 'client_status':
                raw = client._auto_client_status
            if raw and raw.strip():
                yield dict(key=key, label=label, section=section, raw=raw, value=_display(key, raw),
                           multiple=key in TEXTS, selectable=True)
    if client._auto_cooperation_start_date:
        yield dict(key='first_order', section='基本信息', label='开始合作时间',
                   value=business_datetime(client._auto_cooperation_start_date).strftime('%Y-%m-%d %H:%M'),
                   selectable=False, multiple=False)
    for contact in people.contacts(db, client):
        yield dict(key='contact:' + sha256(_json(contact)).hexdigest(), section='客户联系人',
                   label=people.contact_label(contact), value=people.contact_display(contact), raw=contact,
                   multiple=True, selectable=True)
    yield from extras.items(db, client, user)
    yield from projects.project_items(orders)


def _load(db, ids, user, *, lock=False, compare_only=False):
    query = db.query(Client).options(selectinload(Client.sub_clients)).filter(Client.id.in_(ids)).order_by(Client.id)
    if lock:
        query = query.populate_existing().with_for_update(of=Client)
    clients = {c.id: c for c in query}
    if len(clients) != len(set(ids)):
        raise HTTPException(404, '有客户档案已不存在，请重新选择')
    if lock:
        children = db.query(SubClient).filter(SubClient.parent_client_id.in_(ids)).order_by(
            SubClient.id).with_for_update(of=SubClient).populate_existing().all()
        if {s.id for s in children} != {s.id for c in clients.values() for s in c.sub_clients}:
            raise HTTPException(409, '子客户已变化，请重新对比')
    customer_types.attach_clients(db, clients.values())
    cooperation.attach_clients(db, clients.values())
    can_read = auth.user_has_permission(db, user.id, 'projects:read')
    if compare_only and not can_read:
        orders = {uid: [] for uid in clients}
    else:
        orders = projects.projects_for(db, clients.values(), lock=lock)
    if not compare_only and any(orders[uid] for uid in ids[1:]):
        if not can_read or not auth.user_has_permission(db, user.id, 'projects:write'):
            raise HTTPException(403, '来源客户有关联项目，合并需要项目查看和编辑权限')
    items = {}
    for client in clients.values():
        acquisition.attach(db, client)
        items[client.id] = {item['key']: item for item in _items(db, client, user, orders[client.id])}
    return clients, items, orders


@router.post('/compare')
def compare(data: Compare, db=Depends(get_db), user=Depends(get_current_user)):
    ids = list(dict.fromkeys(data.client_ids))
    clients, items, _ = _load(db, ids, user, compare_only=True)
    return {'clients': [
        dict(id=uid, client_code=clients[uid].client_code, client_name=clients[uid].client_name,
             client_short_name=clients[uid].client_short_name,
             items=[{k: v for k, v in item.items() if k != 'raw'} for item in items[uid].values()])
        for uid in ids
    ]}


def _selected(data, clients, items):
    seen, single = set(), set()
    for selection in data.selections:
        uid, key = selection.source_id, selection.key
        if uid == data.target_id:
            raise HTTPException(422, '不能将目标客户作为来源')
        item = items[uid].get(key)
        if not item or not item['selectable']:
            raise HTTPException(409, '所选资料已变化或不可合并，请重新对比')
        if (uid, key) in seen:
            raise HTTPException(422, '请勿重复选择同一项资料')
        seen.add((uid, key))
        if not item['multiple']:
            if key in single:
                raise HTTPException(422, f'「{item["label"]}」只能选择一个来源')
            single.add(key)
        yield clients[uid], item


def _profile(db, target, chosen, *, lock):
    patch, changes, warnings = {}, [], []
    for source, item in chosen:
        key = item['key']
        if key not in PROFILE and key not in REGION and key not in TEXTS:
            continue
        old = patch.get(key, getattr(target, key) or '')
        value = item['raw']
        if key == 'client_status':
            old = target._auto_client_status
        if value == old:
            continue
        if key == 'client_source' and target.client_source_origin == 'consultation':
            raise HTTPException(409, '目标客户来源由新咨询提供，请取消选择「客户来源」')
        if key in TEXTS and old.strip():
            if f'\n{value.strip()}\n' in f'\n{old.strip()}\n':
                continue
            value = old.rstrip() + '\n' + value.strip()
        if key == 'client_status' and old != target.client_status:
            raise HTTPException(409, '目标客户的状态由项目自动判定，请取消选择「客户状态」')
        changes.append(dict(section=item['section'], label=item['label'], source_code=source.client_code,
                            before=_display(key, old), after=_display(key, value)))
        patch[key] = value
    try:
        ClientUpdate(**patch)
    except ValidationError:
        raise HTTPException(422, '合并后的资料不符合客户档案的填写要求，请核对所选内容') from None

    if {'client_name', 'client_short_name'} & patch.keys():
        full = patch.get('client_name', target.client_name)
        short = patch.get('client_short_name', target.client_short_name)
        if lock:
            duplicates.lock_names(db, full, short)
        result = duplicates.check(db, None, full, short, exclude_id=target.id, exact_only=True)
        if result['items']:
            codes = '、'.join(sorted(row['client_code'] for row in result['items']))
            warnings.append(f'合并后全称或简称与以下档案相同，请核对后再确认。{codes}')
    return patch, changes, warnings


def _contact_changes(db, target, chosen):
    if not chosen:
        return []
    def key(person):
        return person['name'].strip().casefold()

    def display(person, private):
        if not person:
            return ''
        return people.contact_display({k: v for k, v in person.items()
                                       if private or k not in ('contact_method', 'company_wechat')})
    before = {key(p): p for p in people.contacts(db, target)}
    after = people.plan_contacts(db, target, [p for _, p in chosen])
    changes = []
    for person in after:
        old = before.get(key(person))
        if old == person:
            continue
        codes = [s.client_code for s, incoming in chosen if key(incoming) == key(person)]
        if not codes:
            continue
        entry = dict(section='客户联系人', label=people.contact_label(person), source_code='、'.join(codes),
                     before=display(old, False), after=display(person, False))
        if db.info.get('client_contacts_visible'):
            entry['contact_details'] = dict(before=display(old, True), after=display(person, True))
        changes.append(entry)
    return changes


def _execute(db, user, data, *, save):
    ids = list(dict.fromkeys([data.target_id, *(s.source_id for s in data.selections)]))
    clients, items, orders = _load(db, ids, user, lock=save)
    target = clients[data.target_id]
    chosen = list(_selected(data, clients, items))
    sources = [clients[uid] for uid in ids[1:]]
    patch, changes, warnings = _profile(db, target, chosen, lock=save)
    if patch.get('client_status') in ('inactive', 'pending') and db.query(Client.id).filter(
            Client.id.in_(ids), cooperation.has_confirmed_project()).first():
        raise HTTPException(409, '合并后的客户有已确认笔译项目，状态将自动显示为合作中，请取消选择「客户状态」')
    contacts = [(s, i['raw']) for s, i in chosen if i['key'].startswith('contact:')]
    changes += _contact_changes(db, target, contacts)
    extra = [(s, i) for s, i in chosen if i['key'].startswith('extra:')]
    additions = extras.process(db, target, extra, user, save=False) if extra else []
    changes += additions
    moves, ownership = projects.plan(target, sources, orders, patch.get('client_short_name', target.client_short_name))
    if moves:
        warnings.append(f'将把 {len(moves)} 个项目转给目标客户。来源客户档案保留，原归属保存在调整记录中。')
        warnings.append('开始合作时间和按项目统计的客户状态、客户经理会随项目归属重新计算。')
        if any(m['destination'] for m in moves):
            warnings.append('涉及子客户的订单将按原层级匹配。缺少的子客户将按原简称和全称建立，原子客户仍保留。')
    changes += ownership
    # 令牌绑定操作者、来源顺序、实际资料、目标版本和每个项目，客户端无法直接提交任意字段值。
    snapshot = [str(user.id), ids, [(c.client_code, c.updated_at) for c in clients.values()],
                [s.model_dump() for s in data.selections], [item for _, item in chosen],
                list(items[target.id].values()), changes, warnings]
    token = hmac.new(SECRET_KEY.encode(), b'client-consolidation:v1:' + _json(snapshot), 'sha256').hexdigest()
    if not save:
        return dict(changes=[public_change(c, db.info.get('client_contacts_visible')) for c in changes],
                    warnings=warnings, token=token if changes else None)
    if not changes or not hmac.compare_digest(token, data.token):
        raise HTTPException(409, '预览后的客户资料或项目归属已变化，请重新对比并确认')
    stamp = business_now()
    original = names.names(target)
    if 'customer_type' in patch:
        customer_types.save_client(db, target, patch.pop('customer_type'))
    if 'client_source' in patch:
        acquisition.save_manual(db, target.id, patch.pop('client_source'), user.id)
    for key, value in patch.items():
        setattr(target, key, value)
    names.record(db, target, original, actor_id=user.id)
    if contacts:
        people.merge_contacts(db, target, [p for _, p in contacts], user.id)
    if extra and extras.process(db, target, extra, user, save=True) != additions:
        raise HTTPException(409, '开票资料或通用要求已变化，请重新预览')
    target.updated_at = stamp.replace(tzinfo=None)
    db.flush()
    if moves:
        projects.transfer(db, target, moves, ownership, stamp)
    db.add(ClientConsolidationHistory(
        target_id=target.id, target_code=target.client_code, target_name=target.client_name,
        source_ids=[str(c.id) for c in sources],
        sources=[dict(client_code=c.client_code, client_name=c.client_name) for c in sources],
        changes=changes, actor_id=user.id, actor_name=user.full_name or user.username, occurred_at=stamp))
    db.commit()
    return dict(message=f'已合并 {len(changes)-len(ownership)} 项资料，转移 {len(moves)} 个项目。可查看调整记录。')


@router.post('/preview', dependencies=WRITE)
def preview(data: Plan, db=Depends(get_db), user=Depends(get_current_user)):
    return _execute(db, user, data, save=False)


@router.post('/apply', dependencies=WRITE)
def apply(data: Apply, db=Depends(get_db), user=Depends(get_current_user)):
    try:
        return _execute(db, user, data, save=True)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, '档案与现有资料冲突，本次未保存，请重新核对') from exc
    except Exception:
        db.rollback()
        raise


@router.get('/history')
def history(client_id: UUID, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
            db=Depends(get_db), user=Depends(get_current_user)):
    data = history_page(db, client_id, page, page_size)
    if not auth.user_has_permission(db, user.id, 'consultations:read'):
        for item in data['items']:
            item['changes'] = [c for c in item['changes'] if c['section'] != '新咨询']
    if not auth.user_has_permission(db, user.id, 'projects:read'):
        for item in data['items']:
            changes = item['changes']
            item['changes'] = [c for c in changes if c['section'] != '关联项目']
            if len(changes) != len(item['changes']):
                item['changes'].append(dict(section='关联项目', label='项目归属已调整', source_code='',
                                            before='', after='需项目查看权限'))
    return data
