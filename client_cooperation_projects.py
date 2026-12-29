"""客户合作项目摘要：按客户主键精确关联，不按名称模糊匹配。"""
from collections import defaultdict
from uuid import UUID

from sqlalchemy import inspect, or_, select

from models import Client, Consultation, SubClient, TranslationProject
from interpretation_models import InterpretationProject
from annotation_models import AnnotationProject
from development_models import DevelopmentProject
from recruitment_models import RecruitmentProject


_PROJECTS = (
    ('translation', '笔译项目', TranslationProject),
    ('interpretation', '口译项目', InterpretationProject),
    ('annotation', '标注项目', AnnotationProject),
    ('recruitment', '招聘项目', RecruitmentProject),
    ('development', '开发/AI项目', DevelopmentProject),
)


def client_project_groups(db, client_id):
    sub_clients = select(SubClient.id).where(SubClient.parent_client_id == client_id)
    groups = []
    for module, label, model in _PROJECTS:
        rows = db.query(model.id, model.order_no, model.project_name, model.project_status).filter(
            or_(model.client_id == client_id, model.sub_client_id.in_(sub_clients)),
        ).order_by(model.order_no.desc(), model.id.desc()).all()
        if rows:
            groups.append({'module': module, 'label': label, 'items': [
                {'id': str(row.id), 'order_no': row.order_no,
                 'project_name': row.project_name, 'project_status': row.project_status}
                for row in rows
            ]})
    return {'groups': groups}


def consultation_project_owners(db, consultation_ids):
    """只认项目明确关联、且所有关联项目归属一致的新咨询。任何归属不明的项目都会阻止推断。"""
    if not consultation_ids:
        return {}
    owners = defaultdict(set)
    for _, _, model in _PROJECTS:
        rows = db.query(model.consultation_id, model.client_id, model.sub_client_id, SubClient.parent_client_id
                        ).outerjoin(SubClient, SubClient.id == model.sub_client_id
                        ).filter(model.consultation_id.in_(consultation_ids))
        for uid, client_id, sub_id, parent_id in rows:
            owner = client_id or parent_id
            owners[uid].add(None if sub_id and parent_id != owner else owner)
    return {uid: next(iter(ids)) for uid, ids in owners.items() if len(ids) == 1 and None not in ids}


def _reference_pairs(db, client_id, kinds):
    """仅取曾双选的业务主键和两家客户主键。旧记录中的名称、订单号不参与匹配。"""
    from client_consolidation_history import ClientConsolidationHistory as History, client_history_query

    pairs = {kind: defaultdict(set) for kind in kinds}
    client_ids = set()
    if not pairs or not inspect(db.connection()).has_table(History.__tablename__):
        return pairs, client_ids
    records = client_history_query(db, client_id).with_entities(History.target_id, History.source_ids, History.changes)
    for target_id, sources, changes in records:
        for change in changes:
            ref = change.get('split_reference')
            if not isinstance(ref, dict) or not isinstance(ref.get('kind'), str) or ref['kind'] not in pairs:
                continue
            try:
                owner_id = UUID(str(ref.get('owner_id')))
                record_id = UUID(str(ref.get('id')))
            except ValueError:
                continue
            if str(owner_id) not in sources or owner_id == target_id or client_id not in (owner_id, target_id):
                continue
            peer_id = target_id if owner_id == client_id else owner_id
            pairs[ref['kind']][record_id].add((owner_id, peer_id))
            client_ids.update((owner_id, target_id))
    return pairs, client_ids


def client_split_references(db, client_id, user_id):
    """双选项目、新咨询只供两家查阅，不写入合作项目或统计。每次读取均复核权限及实际归属。"""
    from routers.auth import user_has_permission

    modules = list(_PROJECTS) if user_has_permission(db, user_id, 'projects:read') else []
    if user_has_permission(db, user_id, 'consultations:read'):
        modules.append(('consultation', '新咨询', Consultation))
    refs, ids = _reference_pairs(db, client_id, (kind for kind, _, _ in modules))
    if not ids:
        return {'items': []}
    clients = {row.id: row for row in db.query(Client.id, Client.client_code, Client.client_short_name,
                                               Client.client_name).filter(Client.id.in_(ids))}
    if client_id not in clients:
        return {'items': []}
    items = []
    for kind, label, model in modules:
        if not refs[kind]:
            continue
        consultation = model is Consultation
        code = model.consultation_code if consultation else model.order_no
        extra = model.client_source if consultation else model.project_status
        records = db.query(model.id, model.client_id, model.sub_client_id, SubClient.parent_client_id,
                           code.label('code'), model.project_name, extra).outerjoin(
            SubClient, model.sub_client_id == SubClient.id
        ).filter(model.id.in_(refs[kind].keys())).order_by(code.desc(), model.id.desc()).all()
        # 旧咨询未登记客户，双选也不改写原记录。仅在项目仍能唯一证明归属时展示。
        inferred = consultation_project_owners(db, [
            row.id for row in records if not row.client_id and not row.sub_client_id
        ]) if consultation and len(modules) > 1 else {}
        for record in records:
            # 兼容仅登记子客户的旧订单，但母、子归属不一致或子客户缺失时不显示。
            actual = record.client_id or record.parent_client_id or inferred.get(record.id)
            if record.sub_client_id and actual != record.parent_client_id:
                continue
            for owner_id, peer_id in sorted(refs[kind][record.id]):
                owner, peer = clients.get(owner_id), clients.get(peer_id)
                if actual != owner_id or not owner or not peer:
                    continue
                items.append(dict(id=str(record.id), kind=kind, label=label, code=record.code,
                                  project_name=record.project_name, owner_id=str(owner_id),
                                  owner_code=owner.client_code, owner_name=owner.client_short_name or owner.client_name,
                                  peer_code=peer.client_code, peer_name=peer.client_short_name or peer.client_name,
                                  **{extra.key: getattr(record, extra.key)}))
    return {'items': items}
