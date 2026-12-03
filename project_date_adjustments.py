"""项目日期以母订单编号日期为准；改号与审计在同一事务完成。"""
import json
import re
from datetime import date
from uuid import uuid4
from urllib.parse import unquote

from fastapi import HTTPException
from chat_time import now, api_time
from concurrency import assert_fresh
from business_numbering import BusinessNumberLease, allocate, lock_scope, ready, spec
from project_audit_models import ProjectOperationAudit

SOURCE = 'project_date_adjustment'


def order_date(number):
    match = re.match(r'^(?:TP|IP|AP|HP)-(\d{6}|\d{8})-\d+', str(number or ''))
    if not match:
        return None
    value = match[1]
    try:
        return date(int(value[:4]), int(value[4:6]), int(value[6:])) if len(value) == 8 else date(2000 + int(value[:2]), int(value[2:4]), int(value[4:]))
    except ValueError:
        return None


def project_model(kind):
    from models import TranslationProject
    from interpretation_models import InterpretationProject
    from annotation_models import AnnotationProject
    from recruitment_models import RecruitmentProject
    models = dict(translation=TranslationProject, interpretation=InterpretationProject, annotation=AnnotationProject, recruitment=RecruitmentProject)
    if kind not in models:
        raise HTTPException(422, '不支持的项目类型')
    return models[kind]


def history(db, kind, project_id):
    model = project_model(kind)
    if not db.get(model, project_id):
        raise HTTPException(404, '项目不存在')
    rows = db.query(ProjectOperationAudit).filter_by(project_type=kind, project_id=project_id, operation_source=SOURCE).order_by(ProjectOperationAudit.occurred_at.desc(), ProjectOperationAudit.id.desc()).all()
    return api_time({'items': [dict(id=str(row.id), from_date=row.project_snapshot.get('previous_project_date'), to_date=row.project_snapshot.get('project_date'), previous_order_no=row.previous_order_no, order_no=row.order_no, reason=row.change_reason, actor_name=row.actor_name_snapshot or row.actor_username_snapshot or '未记录', occurred_at=row.occurred_at) for row in rows]})


def protect_number(db, scope, number, actor):
    existing = db.query(BusinessNumberLease).filter_by(scope=scope, number=number).with_for_update().first()
    if existing:
        existing.state = 'used'
        existing.expires_at = now()
    else:
        db.add(BusinessNumberLease(id=uuid4(), owner_id=actor.id, window_id=uuid4(), scope=scope, number=number, state='used', expires_at=now()))


def adjust(db, kind, project_id, business_date, reason, expected_order_no, expected_updated_at, actor):
    model = project_model(kind)
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise HTTPException(422, '请填写不超过500字的调整原因')
    if not ready(db):
        raise HTTPException(503, '编号占用表未就绪，未调整项目日期')
    if not 2000 <= business_date.year <= 2099:
        raise HTTPException(422, '项目日期须在2000年至2099年之间')
    if kind == 'annotation':
        from annotation_service import _lock_annotation_order_numbers
        _lock_annotation_order_numbers(db)
    lock_scope(db, kind)
    project = db.query(model).filter(model.id == project_id).with_for_update().populate_existing().first()
    if not project:
        raise HTTPException(404, '项目不存在')
    if getattr(project, 'parent_project_id', None):
        raise HTTPException(422, '子订单日期跟随母订单，请在母订单窗口调整项目日期')
    if not expected_order_no or project.order_no != expected_order_no:
        raise HTTPException(409, '项目订单号已变化，请重新打开编辑窗口后调整')
    assert_fresh(project, expected_updated_at)
    previous = project.order_no
    previous_date = order_date(previous)
    if previous_date == business_date:
        raise HTTPException(422, '调整后的项目日期与当前日期相同')
    db.info['number_actor'] = actor.id
    protect_number(db, kind, previous, actor)
    db.flush()
    scope, prefix, minimum, width = spec(db, kind, business_date=business_date)
    new_number = allocate(db, scope, prefix, minimum, width)
    affected = [(project, previous, new_number)]
    renamed_children = []
    if kind == 'translation':
        from models import TranslationSubOrder
        for child in db.query(TranslationSubOrder).filter_by(parent_project_id=project.id).with_for_update().all():
            old = child.sub_order_no
            if not old.startswith(previous + '.'):
                raise HTTPException(409, '存在与母订单编号不一致的子订单，请先核对编号')
            child.sub_order_no = new_number + old[len(previous):]
            child.updated_at = now().replace(tzinfo=None)
            renamed_children.append(dict(id=str(child.id), before=old, after=child.sub_order_no))
    elif kind == 'annotation':
        from annotation_models import AnnotationProject
        pending = [project.id]
        while pending:
            children = db.query(AnnotationProject).filter(AnnotationProject.parent_project_id.in_(pending)).order_by(AnnotationProject.id).with_for_update().all()
            pending = [child.id for child in children]
            for child in children:
                if not child.order_no.startswith(previous + '.'):
                    raise HTTPException(409, '存在与母订单编号不一致的子订单，请先核对编号')
                affected.append((child, child.order_no, new_number + child.order_no[len(previous):]))
        from annotation_service import reserve_annotation_order_no
        for row, old, number in affected:
            reserve_annotation_order_no(db, project_id=row.id, order_no=number, assignment_source=SOURCE, assigned_by=actor.id)
    from project_audit_service import record_project_operation
    for row, old, number in affected:
        row.order_no = number
        if getattr(row, 'email_subject_preview', None):
            row.email_subject_preview = row.email_subject_preview.replace(old, number)
        row.updated_at = now().replace(tzinfo=None)
        audit = record_project_operation(db, project_type=kind, operation_type='order_no_change', project=row, actor_user_id=actor.id, operation_source=SOURCE, previous_order_no=old, change_reason=reason.strip(), snapshot_extra={'previous_project_date': previous_date, 'project_date': business_date, 'root_project_id': str(project.id), 'renamed_children': renamed_children if row.id == project.id else []})
        audit.occurred_at = now()
    db.flush()
    return api_time(dict(order_no=new_number, previous_order_no=previous, project_date=business_date, updated_at=project.updated_at.replace(tzinfo=now().tzinfo)))


def record_draft_adjustments(db, project, kind, actor_user_id):
    """创建接口只接受日期及原因；操作人与时间均从服务端生成。"""
    raw = getattr(db, 'info', {}).get('project_date_adjustments', '[]')
    try:
        changes = json.loads(unquote(raw))
    except (ValueError, TypeError):
        raise HTTPException(422, '项目日期调整记录格式错误')
    if not isinstance(changes, list) or len(changes) > 50:
        raise HTTPException(422, '项目日期调整记录格式错误或超过50条')
    if not changes or getattr(project, 'parent_project_id', None):
        return
    final_date = order_date(project.order_no)
    previous_to = None
    from project_audit_service import record_project_operation
    for index, change in enumerate(changes):
        try:
            before = date.fromisoformat(change['from_date'])
            after = date.fromisoformat(change['to_date'])
            reason = change['reason'].strip()
        except (KeyError, ValueError, TypeError, AttributeError):
            raise HTTPException(422, '日期调整记录须包含调整前后日期及原因')
        if not reason or len(reason) > 500 or before == after or not 2000 <= after.year <= 2099 or (previous_to and before != previous_to):
            raise HTTPException(422, '日期调整原因或连续调整记录无效')
        previous_to = after
        if index == len(changes) - 1 and after != final_date:
            raise HTTPException(422, '调整后的项目日期与实际订单号不一致，请重新取号')
        audit = record_project_operation(db, project_type=kind, operation_type='order_no_change', project=project, actor_user_id=actor_user_id, operation_source=SOURCE, change_reason=reason, snapshot_extra={'previous_project_date': before, 'project_date': after, 'adjusted_before_create': True})
        audit.occurred_at = now()
