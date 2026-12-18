"""证件核实。待核实原因随分类保存，人工确认单独留痕，均与订单同事务提交。"""
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException

import pricing_scope_metadata as metadata
from chat_time import api_time
from models import AppUser
from system_change_audit import SystemChangeAudit


RESOURCE = 'translation_certificate_review'
LEGACY_REASON = '历史记录未保存触发原因'


def pending_projects(db, project_ids):
    return metadata.read_many(db, RESOURCE, project_ids)


def _actor(db, actor_id):
    actor = db.info.get('change_audit_actor')
    if actor:
        return actor['id'], actor['name']
    uid = actor_id or db.info.get('number_actor')
    user = db.get(AppUser, uid) if uid else None
    if not user:
        raise HTTPException(403, '无法确认核实人，请重新登录')
    return user.id, user.full_name or user.username


def save_certificate(db, kind, order, incoming, previous=None, actor_id=None, expected_reasons=None):
    """只在明确点击核实时追加记录。自动重判、编辑分类和读取均不视为人工确认。"""
    old = previous or {}
    value = dict(incoming)
    confirmed = value.pop('review_confirmed', False)
    token = value.pop('review_confirmation_id', None)
    reasons = list(dict.fromkeys(s.strip() for s in value.pop('review_reasons', []) if s.strip()))
    if not reasons and old.get('review') and old.get('category') == value['category']:
        reasons = old.get('review_reasons') or []
    if not confirmed:
        if value.get('review') and reasons:
            value['review_reasons'] = reasons
        return value
    if value.get('review'):
        raise HTTPException(422, '不能同时提交待核实和已核实')
    key = f'{kind}:{order.id}'
    # 重试同一次保存不得重复留痕，也不能覆盖之后另一轮提取的待核实状态。
    event_id = uuid5(NAMESPACE_URL, f'{RESOURCE}/{key}/{token}') if token else None
    existing = db.get(SystemChangeAudit, event_id) if event_id else None
    if existing:
        if (old.get('review') or old.get('category', value['category']) != value['category']
                or existing.after['category'] != value['category']
                or existing.after.get('variant') != value.get('variant')):
            raise HTTPException(409, '该核实已保存，当前分类或核实状态已变化，请刷新')
        return value
    if expected_reasons is not None and (old.get('review_reasons') or []) != expected_reasons:
        raise HTTPException(409, '核实原因已变更，请刷新后重新核实')
    actor_id, actor_name = _actor(db, actor_id)
    snapshot = dict(
        order_no=order.order_no if kind == 'project' else order.sub_order_no,
        project_name=order.project_name if kind == 'project' else order.sub_project_name,
        category=value['category'], variant=value.get('variant'),
        review_reasons=reasons or [LEGACY_REASON],
    )
    db.add(SystemChangeAudit(
        id=event_id, resource=RESOURCE, record_key=key, operation='create',
        actor_id=actor_id, actor_name=actor_name,
        before=dict(snapshot, review=True), after=dict(snapshot, review=False),
        changed_fields=['review'],
    ))
    value['review'] = False
    return value


def save_project_review(db, project, file, certificate, actor_id=None, expected_reasons=None):
    """母单使用现有项目附加信息保存待核实状态，文件类型及流水版本仍以项目文件为准。"""
    old = pending_projects(db, [project.id])[project.id]
    category = file.file_type_secondary if file.file_type == '证件类' else None
    if certificate is None:
        if old and old.get('category') != category:
            metadata.write(db, RESOURCE, project.id, {})
        return
    if certificate.category != category:
        raise HTTPException(409, '核实的文件类型与项目文件不一致，请重新核对')
    value = save_certificate(db, 'project', project, certificate.model_dump(), old, actor_id, expected_reasons)
    value.pop('variant', None)
    if value.get('review') or old:
        metadata.write(db, RESOURCE, project.id, value if value.get('review') else {})


def review_history(db, kind, entity_id):
    rows = db.query(SystemChangeAudit).filter_by(
        resource=RESOURCE, record_key=f'{kind}:{entity_id}',
    ).order_by(SystemChangeAudit.occurred_at.desc(), SystemChangeAudit.id.desc())
    return {'items': [
        dict(row.after, id=row.id, actor_name=row.actor_name, occurred_at=api_time(row.occurred_at))
        for row in rows
    ]}
