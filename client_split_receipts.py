"""客户拆分时按已选项目主键调整进账归属。只改当前匹配，不新增付款或重发分派。"""
from collections import defaultdict
from hashlib import sha256
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect

import incoming_bindings as bindings
import incoming_payments as incoming
from client_consolidation_projects import TYPES
from finance_payment_screenshots import Receipt, log_event
from hr_access import can_manage_hr
from icbc_matching import registration_signature
from models import SubClient, TranslationSubOrder
from receipt_payer import clean, client_key
from routers import auth


def _block(reason):
    raise HTTPException(422, f'所选项目的进账{reason}，请先在进账核对中处理或将项目保留在原客户')


def _require_write(db, user):
    if not can_manage_hr(db, user) or not any(
            auth.user_has_permission(db, user.id, p) for p in ('projects:write', 'finance:write')):
        raise HTTPException(403, '所选项目关联进账，请由具备进账核对编辑权限的行政与财务部人员办理拆分')


def _binding(row, account):
    if not row.get('payer_binding'):
        return None
    try:
        result = bindings.source(dict(row, account=account))
    except (TypeError, KeyError):
        result = None
    if not result:
        _block('付款户名绑定与当前核对结果不一致')
    return result


def _check_aliases(db, rows):
    """与进账的自动匹配规则一致，按收款账户和原付款户名核查所有当前匹配。"""
    aliases = {}
    touched = set()
    for receipt, pos, row, old_sub, _ in rows:
        touched.add((receipt.id, pos))
        if row.get('payer_binding') or row.get('bound_client'):
            key = (receipt.account, clean(row.get('payer')))
            if not key[1] or aliases.setdefault(key, old_sub) != old_sub:
                _block('付款户名对应多个客户或子客户')
    if not aliases:
        return
    directory = incoming.client_directory(db)
    for _, alias in aliases:
        if directory.get(client_key(alias)):
            _block('付款户名与已有客户名称相同，转移后会影响自动匹配')
    accounts = {a for a, _ in aliases}
    query = db.query(Receipt.id, Receipt.account, Receipt.results[incoming.KEY]).filter(Receipt.account.in_(accounts))
    for uid, account, entries in query.yield_per(100):
        for pos, other in enumerate(entries or ()):
            if (uid, pos) in touched or other.get('excluded') or other.get('archived_override'):
                continue
            if ((account, clean(other.get('payer'))) in aliases and
                    (other.get('target') or other.get('registered_link') or other.get('payer_binding'))):
                _block('付款户名还被其他项目使用，不能单独转移绑定')


def _validate(row, receipt, source, project_ids):
    unit = row.get('target') or {}
    roots = unit.get('roots')
    owner = str(source.id)
    if not isinstance(roots, list) or not roots or any(uid not in project_ids for uid in roots):
        _block('还包含未转移的项目或缺少归属信息')
    if any(unit.get(field) and unit[field] not in roots for field in ('id', 'matched_root')):
        _block('匹配的订单不在本次转移范围内')
    if (not unit.get('key') or owner in unit['key'] or unit.get('special') or unit.get('board')
            or unit.get('statementBoardId') or unit.get('dispatch_cycle') or unit.get('prior_unbilled')
            or unit.get('missing_projects') or unit.get('paymentMethod') in ('merged', 'special', 'monthly', 'statement')):
        _block('关联对账单、跨期或合并结算')
    if any(unit.get('module') != project_ids[uid][0] for uid in roots):
        _block('与项目类型不一致')
    subs = {project_ids[uid][2] for uid in roots}
    if len(subs) != 1:
        _block('跨客户或子客户结算')
    sub = subs.pop()
    child = str(sub) if sub else None
    if (unit.get('client') != owner or unit.get('clientId') not in (None, '', owner)
            or unit.get('subClientId') not in (None, '', child)
            or any(uid != child for uid in unit.get('subClientIds') or ())):
        _block('与项目的客户或子客户归属不一致')
    delivery = row.get('delivery') or {}
    if any(value and value not in (owner, child) for value in (
            delivery.get('client'), row.get('bound_client'), row.get('designated_client'))):
        _block('的分派或指定客户与项目归属不一致')
    if delivery.get('fingerprint') and row.get('fingerprint') and delivery['fingerprint'] != row['fingerprint']:
        _block('分派记录与流水不一致')
    link = row.get('registered_link') or {}
    if link:
        p = (link.get('payment_id') or '').split(':', 3)
        if (len(p) != 4 or p[:2] != [unit['module'], 'project'] or not p[3] or p[2] not in project_ids
                or project_ids[p[2]] not in {project_ids[uid] for uid in roots}):
            _block('关联的付款登记与项目不一致')
        if not row.get('fingerprint') or not unit.get('period'):
            _block('缺少付款登记核对信息')
        fields = {k: v for k, v in link.items() if k != 'signature'}
        if link.get('signature') != registration_signature(row, unit, fields):
            _block('原付款登记核对信息已变化')
    if binding := _binding(row, receipt.account):
        if (binding.get('client') != (child or owner) or binding.get('warning')
                or binding.get('payment') not in (None, '', link.get('payment_id'))):
            _block('付款户名绑定的客户或付款登记与项目不一致')
    return sub


def _digest(receipt, pos, row):
    data = [str(receipt.id), receipt.account, receipt.revision, pos, row]
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def prepare(db, source, moving, user, *, lock=False):
    plan = dict(items=[], fingerprint=[], binding_count=0, rows=[], locked=lock)
    ids = {str(uid): (module, uid, sub) for module in TYPES for uid, sub in moving.get(module, {}).items()}
    if not ids or not inspect(db.connection()).has_table(Receipt.__tablename__):
        return plan
    if lock:
        incoming.lock(db)
    if moving.get('translation'):
        q = db.query(TranslationSubOrder.id, TranslationSubOrder.parent_project_id).filter(
            TranslationSubOrder.parent_project_id.in_(moving['translation']))
        for uid, parent in q:
            ids[str(uid)] = ids[str(parent)]
    # 只查当前匹配和关联付款。旧版本、候选项、单独的户名绑定都不作为项目归属依据。
    positions = defaultdict(set)
    offset = 1 if db.get_bind().dialect.name == 'postgresql' else 0
    for (uid, pos), _ in incoming._translation_entries(db, ids, ()):
        positions[UUID(str(uid))].add(pos - offset)
    if not positions:
        return plan
    _require_write(db, user)
    query = db.query(Receipt).filter(Receipt.id.in_(positions)).order_by(Receipt.id).populate_existing()
    receipts = (query.with_for_update() if lock else query).all()
    if len(receipts) != len(positions):
        raise HTTPException(409, '进账记录已变化，请重新预览')
    for receipt in receipts:
        entries = receipt.results.get(incoming.KEY) or []
        for pos in sorted(positions[receipt.id]):
            if pos >= len(entries):
                raise HTTPException(409, '进账记录已变化，请重新预览')
            row = entries[pos]
            if row.get('excluded') or row.get('archived_override'):
                continue
            old_sub = _validate(row, receipt, source, ids)
            unit = row['target']
            projects = {ids[k][:2] for k in unit['roots']}
            plan['rows'].append((receipt, pos, row, old_sub, projects))
            plan['fingerprint'].append(_digest(receipt, pos, row))
            title = '进账核对 · ' + (unit.get('orderNo') or TYPES[unit['module']][0])
            parts = ['进账匹配']
            if row.get('registered_link'):
                parts.append('原付款登记关联')
            if (row.get('delivery') or {}).get('client'):
                parts.append('分派客户')
            plan['items'].append(dict(label=title, detail='、'.join(parts) + '随项目转移，原凭证、流水和分派人员保留。'))
            if binding := row.get('payer_binding'):
                plan['binding_count'] += 1
                plan['items'].append(dict(label='付款户名绑定 · ' + binding['alias'],
                    detail=f'{title}。绑定转给新客户后，同一收款账户下该付款户名的后续进账将按新归属自动匹配。'))
    _check_aliases(db, plan['rows'])
    return plan


def _destinations(db, target, rows):
    """项目已由外层转移。按主键重读实际目标子客户，兼容整支迁移和复制后重新挂接。"""
    groups = defaultdict(set)
    for _, _, _, _, projects in rows:
        for kind, uid in projects:
            groups[kind].add(uid)
    actual = {}
    for kind, ids in groups.items():
        model = TYPES[kind][1]
        for uid, sub in db.query(model.id, model.sub_client_id).filter(
                model.id.in_(ids), model.client_id == target.id):
            actual[kind, uid] = sub
    children = {s.id: s for s in db.query(SubClient).filter(
        SubClient.id.in_({sub for sub in actual.values() if sub}), SubClient.parent_client_id == target.id)}
    result = {}
    for _, _, _, old_sub, projects in rows:
        subs = {actual.get(key) for key in projects}
        if not projects.issubset(actual) or len(subs) != 1:
            raise HTTPException(409, '进账关联的项目转移不完整，请重新核对')
        new_sub = subs.pop()
        if (bool(old_sub) != bool(new_sub) or new_sub and new_sub not in children
                or result.setdefault(old_sub, new_sub) != new_sub):
            raise HTTPException(409, '进账关联的子客户已变化，请重新核对')
    return {old: children.get(new) for old, new in result.items()}


def _rewrite(row, source, target, sub, user, stamp):
    owner = str(target.id)
    child = str(sub.id) if sub else None
    client = sub or target
    full = client.client_name or client.client_short_name
    root_name = target.client_name or target.client_short_name
    unit = dict(row['target'], client=owner, clientId=owner, clientName=full,
                subClientId=child, subClientIds=[child] if child else [])
    # 候选单元的临时签名不再有效，已登记付款则按原规则计算新的关联签名。
    unit.pop('signature', None)
    previous = {k: v for k, v in row.items() if k not in ('history', 'options')}
    current = dict(row, target=unit, match_name=full, options=[], history=[*row.get('history', []), previous],
                   edited_at=stamp.isoformat(), editor=user.full_name or user.username, editor_id=str(user.id))
    if link := row.get('registered_link'):
        fields = {k: v for k, v in link.items() if k != 'signature'}
        current['registered_link'] = dict(fields, signature=registration_signature(row, unit, fields))
    if binding := row.get('payer_binding'):
        current['payer_binding'] = dict(binding, root=owner, client=child or owner, name=full)
    delivery = row.get('delivery') or {}
    if delivery.get('client'):
        root = delivery['client'] == str(source.id)
        current['delivery'] = dict(delivery, client=owner if root else child, client_name=root_name if root else full)
    for name in ('bound_client', 'designated_client'):
        if row.get(name):
            current[name] = owner if row[name] == str(source.id) else child
    return current


def transfer(db, source, target, prepared, user, stamp):
    rows = prepared['rows']
    if not rows:
        return []
    if (not prepared['locked'] or target.id == source.id
            or any(i >= len(r.results.get(incoming.KEY) or ()) for r, i, *_ in rows)
            or [_digest(r, i, r.results[incoming.KEY][i]) for r, i, *_ in rows] != prepared['fingerprint']):
        raise HTTPException(409, '进账记录已变化，请重新预览并确认')
    destinations = _destinations(db, target, rows)
    edits = {}
    changes = []
    for receipt, pos, row, old_sub, _ in rows:
        if receipt not in edits:
            edits[receipt] = list(receipt.results[incoming.KEY])
        edits[receipt][pos] = _rewrite(row, source, target, destinations[old_sub], user, stamp)
        log_event(receipt, user, row.get('image'), '客户拆分调整进账归属', line=row.get('line'),
                  before_client=str(source.id), after_client=str(target.id), binding=bool(row.get('payer_binding')))
        label = '进账归属及付款户名绑定' if row.get('payer_binding') else '进账归属'
        changes.append(dict(section='进账核对', label=label, source_code=source.client_code,
                            before=source.client_code, after=target.client_code))
    for receipt, entries in edits.items():
        receipt.results = {**receipt.results, incoming.KEY: entries}
        receipt.revision += 1
    db.flush()
    incoming.refresh(db)
    return changes
