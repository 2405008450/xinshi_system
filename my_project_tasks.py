"""工作台本人项目目录：按各模块约定的岗位、部门和人员安排范围读取。"""
from fastapi import HTTPException
from sqlalchemy import and_, case, exists, false, or_
from sqlalchemy.orm import joinedload

from models import Client, SubClient, Consultation, TranslationProject
from interpretation_models import InterpretationProject
from annotation_models import AnnotationProject
from recruitment_models import RecruitmentProject
from development_models import DevelopmentProject
from workflow_models import ProjectWorkbenchResponsibility
from project_client_manager import ProjectClientManagerChange, manager_self_expression
from project_arrangement import ProjectArrangement, ready
from search_matching import keyword_any

MODELS = {'translation': TranslationProject, 'interpretation': InterpretationProject,
          'annotation': AnnotationProject, 'recruitment': RecruitmentProject, 'development': DevelopmentProject,
          'assigned_translation': TranslationProject}
LABELS = {'translation': '笔译项目', 'interpretation': '口译项目', 'annotation': '标注项目',
          'recruitment': '招聘项目', 'development': '开发/AI项目', 'assigned_translation': '被安排笔译类项目'}


def interpretation_task_filter(db, user):
    """口译任务范围：指定账号看全部，其余口译项目部成员仅看本人客户经理项目。"""
    from department_models import Department, DepartmentMember
    model = InterpretationProject
    active_status = or_(model.project_status.is_(None), model.project_status.notin_(
        ('cancelled', 'settled', '取消', '已取消', '已结款')))
    if (user.username or '').strip().casefold() in {'kuangjiao', 'zixia'}:
        return active_status
    member = user.department == '口译项目部' or db.query(DepartmentMember.user_id).join(
        Department, Department.id == DepartmentMember.department_id).filter(
            DepartmentMember.user_id == user.id, Department.name == '口译项目部').first() is not None
    if not member:
        return false()
    return and_(active_status, manager_self_expression('interpretation', model.id, user.id))


def project_query(db, user, group):
    if group not in MODELS:
        raise HTTPException(422, '请选择有效项目分类')
    model = MODELS[group]
    query = db.query(model).outerjoin(Client, model.client_id == Client.id).outerjoin(
        SubClient, model.sub_client_id == SubClient.id).outerjoin(Consultation, model.consultation_id == Consultation.id)
    query = query.options(joinedload(model.client), joinedload(model.sub_client))
    if group == 'interpretation':
        own = interpretation_task_filter(db, user)
    elif group == 'development':
        own = or_(model.has_member('assignee', [user.id]), model.has_member('project_manager', [user.id]),
                  model.client_manager_id == user.id)
    elif group == 'assigned_translation':
        if not ready(db):
            return model, query.filter(false())
        own = exists().where(ProjectArrangement.project_id == model.id, ProjectArrangement.assignee_id == user.id)
    else:
        if group == 'translation':
            manager = model.project_manager_id == user.id
        else:
            role = ProjectWorkbenchResponsibility
            manager = exists().where(getattr(role, group + '_project_id') == model.id,
                                     role.role_code == 'project_manager', role.assignee_id == user.id)
        if group in ('annotation', 'recruitment'):
            client_manager = model.client_manager_id == user.id
        else:
            change = ProjectClientManagerChange
            changed = exists().where(change.project_type == group, change.project_id == model.id)
            # 笔译工作台单独保留未登记项目的关联咨询范围，不写入项目或主负责人。
            client_manager = case((changed, manager_self_expression(group, model.id, user.id)),
                                  else_=Consultation.customer_service_id == user.id)
        own = or_(manager, client_manager)
    return model, query.filter(own)


def search(db, user, group, keyword='', page=1, page_size=10):
    model, query = project_query(db, user, group)
    if group == 'assigned_translation' and not ready(db):
        return {'items': [], 'total': 0, 'ready': False}
    fields = [model.order_no, model.project_name, Client.client_name, Client.client_short_name, SubClient.client_name, SubClient.client_short_name]
    if model is TranslationProject:
        fields.append(model.source_file_name)
    query = query.filter(keyword_any(fields, keyword))
    total = query.count()
    rows = query.order_by(model.order_no.desc(), model.id).offset((page - 1) * page_size).limit(page_size).all()
    project_type = 'translation' if group == 'assigned_translation' else group
    items = []
    for row in rows:
        client = row.sub_client or row.client
        items.append({'id': str(row.id), 'project_id': str(row.id), 'project_type': project_type,
                      'order_no': row.order_no, 'project_name': getattr(row, 'source_file_name', None) or row.project_name or '-',
                      'client_short_name': (client.client_short_name or client.client_name) if client else '-',
                      'project_status': row.project_status or '-'})
    return {'ready': True, 'total': total, 'items': items}
