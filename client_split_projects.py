"""拆分客户的项目、咨询和子客户。只更新当前归属，原始单据和经理登记保持不变。"""
from collections import defaultdict
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect, or_, update

from annotation_progress_time import business_datetime
from client_consolidation_contacts import plain_text
import client_consolidation_projects as projects
from client_cooperation_projects import consultation_project_owners
from customer_requirements import CustomerRequirement
from models import Consultation, SubClient
from resource_request_models import ResourceRequest
from routers import auth
from sub_client_hierarchy import attach_hierarchy
import translation_customer_type as customer_types


MODELS = {kind: model for kind, (_, model) in projects.TYPES.items()}
MODELS['consultation'] = Consultation
_SUB_FIELDS = ('english_name', 'english_short_name', 'field_level1', 'field_level2',
               'country', 'province', 'city', 'district', 'client_status', 'cooperation_start_date', 'remarks')


def _version(row):
    return business_datetime(row.updated_at).isoformat() if row.updated_at else None


def _children(db, client, lock):
    query = db.query(SubClient).filter_by(parent_client_id=client.id).order_by(SubClient.id)
    if lock:
        query = query.populate_existing().with_for_update(of=SubClient)
    children = {s.id: s for s in query}
    attach_hierarchy(db, children.values())
    return children


def _sub_items(db, children):
    # 双选仅复制基本资料，旧姓名、联系方式和联系人名录均留在原子客户。
    customer_types.attach_clients(db, sub_clients=children.values())
    branches = defaultdict(list)
    for sub in children.values():
        root = projects._path(sub, children)[0]
        branches[root.id].append(sub)
    for uid, branch in branches.items():
        branch.sort(key=lambda row: (row.id != uid, row.sub_client_code))
        raw = [dict(id=str(s.id), code=s.sub_client_code, version=_version(s), identity=projects._identity(s),
                    fields={field: getattr(s, field) for field in _SUB_FIELDS},
                    address=(s.full_address, s.detailed_address), customer_type=s.customer_type,
                    parent=str(s.parent_sub_client_id) if s.parent_sub_client_id else None) for s in branch]
        names = [f'{s.sub_client_code} · {s.client_short_name or s.client_name}' for s in branch]
        yield dict(key=f'project:sub_client:{uid}', section='子客户', label=names[0],
                   value='\n'.join([*names, '只选 2 时，整组子客户重新编号并转移，名下项目和新咨询须一并转移。',
                                    '同时选 1 和 2 时，只按层级复制子客户基本资料。联系人、联系方式、财务资料和历史记录留在原子客户。']),
                   raw=dict(subs=raw))


def _rows(db, client, children, kind, model, lock, linked=()):
    columns = [model.id, model.client_id, model.sub_client_id, model.updated_at, model.project_name]
    if kind == 'consultation':
        columns.extend([model.consultation_code, model.client_source])
    else:
        columns.extend([model.order_no, model.consultation_id])
    if kind == 'annotation':
        columns.extend([model.parent_project_id, model.legacy_translation_project_id])
    conditions = [model.client_id == client.id, model.sub_client_id.in_(children)]
    if kind == 'consultation' and linked:
        conditions.append(model.id.in_(linked) & model.client_id.is_(None) & model.sub_client_id.is_(None))
    query = db.query(*columns).filter(or_(*conditions)).order_by(model.id)
    return query.with_for_update() if lock else query


def _together(nodes):
    """合并标注母子项目、原笔译单和关联咨询，避免只改同一组中的部分记录。"""
    links = defaultdict(set)
    for key, row in nodes.items():
        for kind, field in (('consultation', 'consultation_id'), ('annotation', 'parent_project_id'),
                            ('translation', 'legacy_translation_project_id')):
            reference = getattr(row, field, None)
            if reference:
                links[key].add((kind, reference))
                links[kind, reference].add(key)
    seen = set()
    for start in nodes:
        if start in seen:
            continue
        group, pending = set(), [start]
        while pending:
            key = pending.pop()
            if key not in group:
                group.add(key)
                pending.extend(links[key] - group)
        seen.update(group)
        yield [start, *sorted(group - {start})]


def _requirements(db, client, lock):
    result = defaultdict(list)
    if inspect(db.connection()).has_table(CustomerRequirement.__tablename__):
        query = db.query(CustomerRequirement).filter(
            CustomerRequirement.client_id == client.id, CustomerRequirement.source_project_id.is_not(None)
        ).order_by(CustomerRequirement.added_at, CustomerRequirement.id)
        if lock:
            query = query.populate_existing().with_for_update()
        for entry in query:
            result[entry.module, entry.source_project_id].append(dict(
                id=str(entry.id), field=entry.field, content=entry.content))
    return result


def items(db, client, user, *, lock=False):
    children = _children(db, client, lock)
    result = list(_sub_items(db, children))
    can_read = {role: auth.user_has_permission(db, user.id, role + ':read')
                for role in ('projects', 'consultations')}
    if not any(can_read.values()):
        return result
    requirements = _requirements(db, client, lock) if can_read['projects'] else {}
    nodes = {(kind, row.id): row for kind, model in MODELS.items() if kind != 'consultation'
             for row in _rows(db, client, children, kind, model, lock)}
    linked = {row.consultation_id for row in nodes.values() if row.consultation_id} if all(can_read.values()) else set()
    consultations = list(_rows(db, client, children, 'consultation', Consultation, lock, linked))
    inferred = consultation_project_owners(db, [
        row.id for row in consultations if not row.client_id and not row.sub_client_id
    ])
    for row in consultations:
        if row.client_id or row.sub_client_id or inferred.get(row.id) == client.id:
            nodes['consultation', row.id] = row
    for group in _together(nodes):
        lines, members = [], []
        reasons = []
        for kind, uid in group:
            row = nodes.get((kind, uid))
            # 只列当前客户可查看的记录。关联缺失、跨客户或权限不足时，该组仍可保留在原客户。
            if not can_read['consultations' if kind == 'consultation' else 'projects']:
                reasons.append('缺少新咨询查看权限' if kind == 'consultation' else '缺少项目查看权限')
                continue
            if row is None or row.client_id not in (None, client.id):
                reasons.append('关联新咨询缺失或涉及其他客户' if kind == 'consultation' else '关联项目缺失或涉及其他客户')
                continue
            sub = children.get(row.sub_client_id)
            if row.sub_client_id and not sub:
                reasons.append('子客户归属不一致')
            if kind == 'consultation':
                label = f'新咨询 · {row.consultation_code}'
                extra = f' · 客户来源 {plain_text(row.client_source) or "未填写"}'
                if uid in inferred:
                    extra += '（原未登记客户，仅选 2 时随项目登记到新客户）'
            else:
                label = f'{projects.TYPES[kind][0]} · {row.order_no}'
                extra = ''
            if sub:
                extra += f' · 子客户 {sub.sub_client_code} {sub.client_short_name}'
            lines.append(f'{label} · {plain_text(row.project_name) or "未填项目名称"}{extra}')
            attached = requirements.get((kind, uid), [])
            lines.extend(f'随项目转移的客户要求 · {plain_text(item["content"]) or "未填写"}' for item in attached)
            members.append(dict(kind=kind, id=str(uid), version=_version(row), unassigned=not row.client_id and not sub,
                                sub=str(sub.id) if sub else None, label=label, requirements=attached))
        if not members:
            continue
        first = members[0]
        restricted = bool(reasons)
        if restricted:
            lines.append('、'.join(dict.fromkeys(reasons)) + '，请保留在原客户。')
        else:
            if len(group) > 1:
                lines.append('只选 2 时，以上记录一并转移。')
            if any(m['sub'] for m in members):
                lines.append('若子客户只选 1 而本项选 2，新客户仅按原层级建立同名子客户。')
        result.append(dict(key=f"project:{first['kind']}:{first['id']}",
                           section='新咨询' if first['kind'] == 'consultation' else '关联项目',
                           label=first['label'], value='\n'.join(lines), raw=dict(members=members, restricted=restricted)))
    return result


def _check_sub_dependencies(db, source, sub_ids, moving):
    """整体换上级时，不能把留在原客户的引用指向新客户下的子客户。"""
    from annotation_ops_models import AnnotationPlatform
    from customer_translation_rates import SubClientTranslationRate
    from interpretation_customer_finance import InterpretationCustomerFinance
    from sub_client_finance import DOCUMENT_SETTINGS, PERIOD_PARTIES, settings_payload
    from sub_client_hierarchy import SubClientHierarchy

    inspector = inspect(db.connection())
    for model, label in ((AnnotationPlatform, '标注平台'), (SubClientTranslationRate, '子客户单价')):
        if inspector.has_table(model.__tablename__) and db.query(model.sub_client_id).filter(
                model.sub_client_id.in_(sub_ids)).first():
            raise HTTPException(422, f'该子客户仍有{label}关联，请将子客户档案留在原客户，可单独转移项目或咨询')
    if inspector.has_table(SubClientHierarchy.__tablename__) and db.query(SubClientHierarchy).filter(
            SubClientHierarchy.parent_sub_client_id.in_(sub_ids),
            ~SubClientHierarchy.sub_client_id.in_(sub_ids)).first():
        raise HTTPException(409, '子客户层级已发生变化，请重新核对')
    workspace = settings_payload(db, source.id)
    if any(str(uid) in (workspace.get(key) or {}) for uid in sub_ids for key in (DOCUMENT_SETTINGS, PERIOD_PARTIES)):
        raise HTTPException(422, '该子客户有独立结算设置，请保留原档案，可单独转移项目或咨询')
    codes = {str(uid) for uid in sub_ids}
    boards = list(workspace.get('boards') or [])
    if inspector.has_table(InterpretationCustomerFinance.__tablename__):
        oral = db.query(InterpretationCustomerFinance.payload).filter_by(client_id=source.id).scalar() or {}
        boards.extend((oral.get('_oral_workspace') or {}).get('boards') or [])
    for board in boards:
        _, separator, uid = str(board.get('group') or '').rpartition(':sub_client:')
        if board.get('status') != 'void' and (str(board.get('sub_client_id')) in codes or (separator and uid in codes)):
            raise HTTPException(422, '该子客户仍关联有效对账单，请将子客户档案留在原客户')
    # 其余匹配的资源需求由客户梳理的项目转挂逻辑同步。
    kinds = [kind for kind in projects.TYPES if hasattr(ResourceRequest, kind + '_project_id')]
    refs = [getattr(ResourceRequest, kind + '_project_id') for kind in kinds]
    for row in db.query(ResourceRequest.client_id, ResourceRequest.sub_client_id, *refs).filter(
            ResourceRequest.sub_client_id.in_(sub_ids)):
        linked = [(kind, uid) for kind, uid in zip(kinds, row[2:]) if uid]
        if row.client_id not in (None, source.id) or not linked or any(
                moving[kind].get(uid) != row.sub_client_id for kind, uid in linked):
            raise HTTPException(422, '该子客户仍有关联的资源需求无法随项目转移，请先核对')


def _check_sub_names(available, sub_ids, moving):
    """同时迁移的子客户可能既有原档案又有新建路径，不能自动合并不同子客户。"""
    subs = {s['id']: s for key, item in available.items() if key.startswith('project:sub_client:')
            for s in item['raw']['subs']}
    requested = {str(val) for records in moving.values() for val in records.values() if val}
    requested.update(str(uid) for uid in sub_ids)
    requested.update({subs[uid]['parent'] for uid in requested if subs[uid]['parent']})
    owners = {}
    for uid in requested:
        sub = subs[uid]
        for name in sub['identity']:
            if not name or owners.setdefault((sub['parent'], name), uid) != uid:
                raise HTTPException(422, '子客户名称为空或存在同名冲突，请先核对')


def validate(db, source, items, selected_keys, user, *, shared_keys=(), review=None, lock=False):
    keys = {key for key in selected_keys if key.startswith('project:')}
    if any(key.startswith('project:') and (key not in keys or not key.startswith('project:sub_client:'))
           for key in shared_keys):
        raise HTTPException(422, '项目和新咨询只能归属一家客户')
    if not keys:
        return {}, set()
    available = items if isinstance(items, dict) else {item['key']: item for item in items}
    if not keys.issubset(available):
        raise HTTPException(409, '项目、咨询或子客户已变化或无权查看，请重新选择')
    moving, sub_ids, copied = defaultdict(dict), set(), set()
    for key in keys:
        raw = available[key]['raw']
        if raw.get('restricted'):
            raise HTTPException(422, f'「{available[key]["label"]}」需核对关联资料的权限和客户归属，请先保留在原客户')
        destination = copied if key in shared_keys else sub_ids
        destination.update(UUID(s['id']) for s in raw.get('subs', ()))
        for member in raw.get('members', ()):
            moving[member['kind']][UUID(member['id'])] = UUID(member['sub']) if member['sub'] else None
    roles = {'clients'}
    if moving.get('consultation'):
        roles.add('consultations')
    if any(moving.get(kind) for kind in projects.TYPES):
        roles.add('projects')
    if not all(auth.user_has_permission(db, user.id, f'{role}:{action}')
               for role in roles for action in ('read', 'write')):
        raise HTTPException(403, '请确认有客户及所选项目、新咨询的查看和编辑权限')
    # 从另一侧反查，防止遗漏不可见的项目、其他客户的挂单、标注下级或仅由子客户关联的咨询。
    for kind, model in MODELS.items():
        relations = []
        if sub_ids:
            relations.append(model.sub_client_id.in_(sub_ids))
        if kind != 'consultation' and moving.get('consultation'):
            relations.append(model.consultation_id.in_(moving['consultation']))
        if kind == 'annotation':
            for field, module in ((model.parent_project_id, 'annotation'), (model.legacy_translation_project_id, 'translation')):
                if moving.get(module):
                    relations.append(field.in_(moving[module]))
        if relations and db.query(model.id).filter(or_(*relations), ~model.id.in_(moving[kind])).first():
            raise HTTPException(422, '还有关联记录未转移，请一并选择相关项目与新咨询，或将子客户档案留在原客户')
    _check_sub_names(available, sub_ids | copied, moving)
    if sub_ids:
        _check_sub_dependencies(db, source, sub_ids, moving)
    if 'projects' in roles:
        from client_split_finance import check_project_finance
        from client_split_receipts import prepare as prepare_receipts
        payment = check_project_finance(db, source, moving, user=user, lock=lock)
        receipts = prepare_receipts(db, source, moving, user, lock=lock)
        if review is not None:
            review.update(payment=payment, receipts=receipts)
        elif payment['items'] or receipts['items']:
            raise HTTPException(422, '请先预览并确认关联收款资料的归属变化')
    return moving, sub_ids


def _destinations(db, target, children, sub_ids, referenced, stamp):
    from crud import generate_sub_client_code, _resolve_or_create_project_sub_client

    mapping = {}
    for uid in sorted(sub_ids | referenced):
        upper = None
        for old in projects._path(children[uid], children):
            if old.id not in mapping:
                if old.id in sub_ids:
                    old.sub_client_code = generate_sub_client_code(db, target.id, parent_sub_client=upper)
                    # 编号校验在 before_flush 先读外键，不能等关系在 flush 中同步。
                    old.parent_client_id = target.id
                    old.parent_client = target
                    old.updated_at = stamp.replace(tzinfo=None)
                    db.flush()
                    mapping[old.id] = old
                else:
                    new_id = _resolve_or_create_project_sub_client(
                        db, target.id, old.client_short_name, old.client_name, upper=upper)
                    new = db.get(SubClient, new_id) if new_id else None
                    if not new or projects._identity(new) != projects._identity(old):
                        raise HTTPException(422, '子客户名称为空或存在同名冲突，请先核对')
                    mapping[old.id] = new
            upper = mapping[old.id]
    return mapping


def _copy_sub_profile(db, target, record, stamp):
    for field, value in record['fields'].items():
        setattr(target, field, value)
    if any(record['address']):
        target.full_address, target.detailed_address = record['address']
    if record['customer_type']:
        customer_types.save_client(db, target, record['customer_type'])
    target.created_at = target.updated_at = stamp.replace(tzinfo=None)


def transfer(db, source, target, selected_keys, user, stamp, *, current=None, checked=None, shared_keys=()):
    if not any(key.startswith('project:') for key in selected_keys):
        return
    if not target.id or target.id == source.id:
        raise HTTPException(409, '拆分必须指定另一份新客户档案')
    if current is None:
        current = items(db, source, user, lock=True)
        checked = None
    if checked is None:
        checked = validate(db, source, current, selected_keys, user, shared_keys=shared_keys)
    moving, sub_ids = checked
    children = _children(db, source, True)
    referenced = {uid for records in moving.values() for uid in records.values() if uid}
    # 子客户被双选且其项目转出时，两者使用同一个新建路径，避免重复新建。
    copied = {UUID(sub['id']): sub for row in current if row['key'] in shared_keys
              for sub in row['raw'].get('subs', ())}
    destinations = _destinations(db, target, children, sub_ids, referenced | copied.keys(), stamp)
    for uid, record in copied.items():
        _copy_sub_profile(db, destinations[uid], record, stamp)
    moves = []
    for module in projects.TYPES:
        for uid, sub_id in moving[module].items():
            old = children.get(sub_id)
            moves.append(dict(module=module, project_id=uid, source=source, old_sub=old,
                              destination=[(old, destinations[sub_id])] if old else []))
    if moves:
        projects.transfer(db, target, moves, [{} for _ in moves], stamp)
        requirements = [UUID(entry['id']) for item in current if item['key'] in selected_keys
                        for member in item['raw'].get('members', ()) for entry in member['requirements']]
        if requirements:
            count = db.execute(update(CustomerRequirement).where(
                CustomerRequirement.client_id == source.id, CustomerRequirement.id.in_(requirements)
            ).values(client_id=target.id)).rowcount
            if count != len(requirements):
                raise HTTPException(409, '项目关联客户要求已变化，请重新核对')
    by_sub = defaultdict(list)
    for uid, sub_id in moving['consultation'].items():
        by_sub[sub_id].append(uid)
    for sub_id, ids in by_sub.items():
        count = db.execute(update(Consultation).where(Consultation.id.in_(ids)).values(
            client_id=target.id, sub_client_id=destinations[sub_id].id if sub_id else None,
            updated_at=stamp.replace(tzinfo=None))).rowcount
        if count != len(ids):
            raise HTTPException(409, '新咨询已变化，请重新核对')
    db.flush()
