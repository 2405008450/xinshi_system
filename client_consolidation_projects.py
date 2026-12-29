"""按客户主键转移四类项目。保留订单、原客户和原子客户，不改原始业务单据。"""
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import or_, update

from annotation_models import AnnotationProject
from interpretation_models import InterpretationProject
from models import SubClient, TranslationProject
from development_models import DevelopmentProject
from recruitment_models import RecruitmentProject
from resource_request_models import ResourceRequest
from sub_client_hierarchy import attach_hierarchy

TYPES = {
    'translation': ('笔译', TranslationProject), 'interpretation': ('口译', InterpretationProject),
    'annotation': ('标注', AnnotationProject), 'recruitment': ('招聘', RecruitmentProject), 'development': ('开发/AI', DevelopmentProject),
}


def projects_for(db, clients, *, lock=False):
    """包括二级子客户和标注子项目。笔译子订单随母单关联，不重复更新。"""
    customers = {c.id: c for c in clients}
    children = {s.id: s for c in clients for s in c.sub_clients}
    attach_hierarchy(db, children.values())
    projects = defaultdict(list)
    for module, (_, model) in TYPES.items():
        query = db.query(model.id, model.order_no, model.client_id, model.sub_client_id).filter(
            or_(model.client_id.in_(customers), model.sub_client_id.in_(children))).order_by(model.order_no, model.id)
        if lock:
            query = query.with_for_update()
        for row in query:
            sub = children.get(row.sub_client_id)
            owner_id = row.client_id or (sub.parent_client_id if sub else None)
            if row.sub_client_id and (not sub or sub.parent_client_id != owner_id):
                raise HTTPException(409, f'订单 {row.order_no} 的客户与子客户归属不一致，请先核实')
            projects[owner_id].append(dict(module=module, project_id=row.id, order_no=row.order_no,
                                           source=customers[owner_id], old_sub=sub))
    return projects


def project_items(rows):
    descriptions = []
    for module, (label, _) in TYPES.items():
        orders = [p['order_no'] for p in rows if p['module'] == module]
        if orders:
            descriptions.append(f'{label}（{len(orders)}） ' + '、'.join(orders))
    if descriptions:
        yield dict(key='projects:all', section='关联项目', label=f'全部项目（共 {len(rows)} 个）',
                   value='\n'.join(descriptions), selectable=True, multiple=True)


def _identity(row):
    short = (row.client_short_name or row.client_name or '').strip()
    return short.casefold(), (row.client_name or short).strip().casefold()


def _path(sub, children):
    if not sub:
        return []
    upper_id = sub.parent_sub_client_id
    if not upper_id:
        return [sub]
    upper = children.get(upper_id)
    if not upper or upper.parent_sub_client_id:
        raise HTTPException(409, f'请核实子客户 {sub.sub_client_code} 的上级关系')
    return [upper, sub]


def plan(target, sources, projects, new_short):
    changes, moves = [], []
    # 不按不同母客户下的同名子客户盲目复用。层级、上级、简称和全称均须匹配。
    existing = defaultdict(list)
    target_subs = {s.id: s for s in target.sub_clients}
    for child in target_subs.values():
        key = tuple(_identity(s) for s in _path(child, target_subs))
        existing[key].append(child)
    for source in sources:
        children = {s.id: s for s in source.sub_clients}
        branches = {}
        for project in projects[source.id]:
            path = _path(project['old_sub'], children)
            key, destination = (), []
            for sub in path:
                identity = _identity(sub)
                if not identity[0]:
                    raise HTTPException(409, f'子客户 {sub.sub_client_code} 未填写名称，请先补充')
                aliases = [p for p in existing if p[:-1] == key and set(p[-1]).intersection(identity)]
                key += (identity,)
                if branches.setdefault(key, sub.id) != sub.id:
                    raise HTTPException(409, f'{source.client_code} 下有多个同名子客户「{sub.client_short_name}」，请先核实')
                if any(alias != key for alias in aliases) or len(existing[key]) > 1:
                    raise HTTPException(409, f'子客户「{sub.client_short_name}」有同名或名称冲突，请先核实全称和简称')
                if not existing[key]:
                    existing[key].append(None)
                destination.append((sub, existing[key][0]))
            before = [f'{source.client_short_name}（{source.client_code}）']
            after = [f'{new_short}（{target.client_code}）']
            for sub, match in destination:
                before.append(f'{sub.client_short_name}（{sub.sub_client_code}）')
                after.append(f'{match.client_short_name}（{match.sub_client_code}）' if match
                             else f'{sub.client_short_name or sub.client_name}（新建同名子客户）')
            changes.append(dict(section='关联项目', label=TYPES[project['module']][0] + ' · ' + project['order_no'],
                                source_code=source.client_code, before=' / '.join(before), after=' / '.join(after),
                                project_id=str(project['project_id']), module=project['module'],
                                old_sub_id=str(path[-1].id) if path else None,
                                sub_path=[(str(s.id), *_identity(s), str(m.id) if m else None) for s, m in destination]))
            moves.append(dict(project, destination=destination))
    return moves, changes


def transfer(db, target, moves, changes, stamp):
    from crud import _resolve_or_create_project_sub_client
    from client_consolidation_reports import sync_project_reports

    created = {}
    grouped = defaultdict(list)
    for move, change in zip(moves, changes, strict=True):
        upper = None
        for old, match in move['destination']:
            if not match:
                key = (upper.id if upper else None, _identity(old))
                if key not in created:
                    sub_id = _resolve_or_create_project_sub_client(
                        db, target.id, old.client_short_name, old.client_name, upper=upper)
                    created[key] = db.get(SubClient, sub_id)
                match = created[key]
                if match.parent_client_id != target.id or _identity(match) != _identity(old):
                    raise HTTPException(409, '目标客户的子客户已变化，请重新核对')
                change['after'] = change['after'].replace('（新建同名子客户）', f'（{match.sub_client_code}）', 1)
            upper = match
        move['new_sub'] = upper
        sub_id = upper.id if upper else None
        change['new_sub_id'] = str(sub_id) if sub_id else None
        old_sub_id = move['old_sub'].id if move['old_sub'] else None
        grouped[(move['module'], move['source'].id, old_sub_id, sub_id)].append(move['project_id'])
    for (module, old_id, old_sub_id, sub_id), ids in grouped.items():
        model = TYPES[module][1]
        sub = db.get(SubClient, sub_id) if sub_id else None
        when = stamp if model.updated_at.type.timezone else stamp.replace(tzinfo=None)
        count = db.execute(update(model.__table__).where(model.id.in_(ids)).values(
            client_id=target.id, sub_client_id=sub_id, updated_at=when,
            **({'revision': model.revision + 1} if module == 'development' else {}))).rowcount
        if count != len(ids):
            raise HTTPException(409, '订单已变化，请重新核对')
        if module == 'development':
            continue
        ref = getattr(ResourceRequest, module + '_project_id')
        owner = ResourceRequest.client_id == old_id
        if old_sub_id:
            owner = or_(owner, ResourceRequest.client_id.is_(None))
        db.execute(update(ResourceRequest.__table__).where(ref.in_(ids), owner,
                   ResourceRequest.sub_client_id == old_sub_id).values(
            client_id=target.id, sub_client_id=sub_id,
            client_code_snapshot=sub.sub_client_code if sub else target.client_code,
            client_short_name_snapshot=(sub or target).client_short_name, updated_at=stamp.replace(tzinfo=None)))
    sync_project_reports(db, target, moves)
