"""客户转换后按档案关联修正业务简称。事务以及转换记录由调用方统一维护。"""
import json
from copy import deepcopy

from sqlalchemy import Text, cast, inspect, or_, select

from annotation_models import AnnotationProject
from interpretation_models import InterpretationProject
from meeting_models import Meeting
from models import Client, ClientContact, Consultation, TranslationProject, TranslationSubOrder
from personal_daily_task import PersonalDailyTask
from recruitment_models import RecruitmentProject
from development_models import DevelopmentProject
from resource_development_models import DevelopmentArrangementCell
from resource_request_models import ResourceRequest
from task_models import DailyReportItem
from workflow_extension_models import DevelopmentWorkProjects
from workflow_models import ProjectWorkbenchResponsibility, WorkflowInstance


def _linked_ids(db, tables, client_id):
    """新咨询和四类项目联查档案；只取关联键供工作报告等保存了简称的业务使用。"""
    projects = set()
    responsibilities = set()
    workflows = set()
    for model, key in (
        (Consultation, None),
        (TranslationProject, None),
        (InterpretationProject, 'interpretation_project_id'),
        (AnnotationProject, 'annotation_project_id'),
        (RecruitmentProject, 'recruitment_project_id'),
        (DevelopmentProject, None),
    ):
        if model.__tablename__ not in tables:
            continue
        owned = select(model.id).where(model.client_id == client_id)
        # 项目选择器优先显示子客户简称，不能改成母客户简称。
        projects.update(map(str, db.scalars(owned.where(model.sub_client_id.is_(None)))))
        if key and ProjectWorkbenchResponsibility.__tablename__ in tables:
            ref = getattr(ProjectWorkbenchResponsibility, key)
            ids = select(ProjectWorkbenchResponsibility.id).where(
                ref.in_(owned.where(model.sub_client_id.is_(None))))
            responsibilities.update(map(str, db.scalars(ids)))
        if model is TranslationProject and WorkflowInstance.__tablename__ in tables:
            # 笔译工作流直接使用 project.client，子订单也保存母客户简称。
            criteria = [WorkflowInstance.translation_project_id.in_(owned)]
            if TranslationSubOrder.__tablename__ in tables:
                orders = select(TranslationSubOrder.id).where(TranslationSubOrder.parent_project_id.in_(owned))
                criteria.append(WorkflowInstance.sub_order_id.in_(orders))
            workflows.update(map(str, db.scalars(select(WorkflowInstance.id).where(or_(*criteria)))))
    return projects, responsibilities, workflows


def _linked_rows(db, model, field, needles, related):
    """名字仅作粗筛。按主键锁定有关记录并重新读取，避免锁住同名客户的报告或覆盖并发编辑。"""
    key, = inspect(model).primary_key
    candidates = or_(*(cast(field, Text).contains(value, autoescape=True) for value in needles))
    rows = db.query(key, field).filter(candidates).yield_per(200)
    ids = [pk for pk, value in rows if related(value)]
    ids.sort()
    for start in range(0, len(ids), 500):
        yield from db.query(model).filter(key.in_(ids[start:start + 500])).order_by(key).with_for_update().populate_existing()


def adjust_business_names(db, client_id, old_short_name, new_short_name, *, previous_names=()):
    """只修正关联的结构化业务字段。保留原始单据、个人填写的正文和审计版本。"""
    db.flush()
    tables = set(inspect(db.connection()).get_table_names())
    client = db.get(Client, client_id)
    new = (new_short_name or '').strip()
    if not client or not new:
        raise ValueError('调整过往记录需要有效的客户及简称')
    names = {name.strip() for name in (old_short_name, *previous_names) if name and name.strip()} - {new}
    uid = str(client.id)
    counts = {}
    if ClientContact.__tablename__ in tables:
        counts['客户联络记录'] = db.query(ClientContact).filter(
            ClientContact.client_id == client.id, ClientContact.client_short_name != new,
        ).update({ClientContact.client_short_name: new}, synchronize_session='fetch')
    if ResourceRequest.__tablename__ in tables:
        # 子客户被删除时外键会置空，仍保留其快照编号，需核对编号避免误改。
        counts['资源需求'] = db.query(ResourceRequest).filter(
            ResourceRequest.client_id == client.id, ResourceRequest.sub_client_id.is_(None),
            or_(ResourceRequest.client_code_snapshot == client.client_code,
                ResourceRequest.client_code_snapshot.is_(None), ResourceRequest.client_code_snapshot == ''),
            ResourceRequest.client_short_name_snapshot != new,
        ).update({ResourceRequest.client_short_name_snapshot: new}, synchronize_session='fetch')

    projects, responsibilities, workflows = _linked_ids(db, tables, client.id)

    def related(value):
        if isinstance(value, list):
            return any(related(item) for item in value)
        if not isinstance(value, dict):
            return False
        return (
            value.get('id') == uid or value.get('client_id') == uid
            or str(value.get('id')) in projects or str(value.get('project_id')) in projects
            or str(value.get('project_responsibility_id')) in responsibilities
            or str(value.get('workflow_instance_id')) in workflows
            or any(related(value[k]) for k in ('display_metadata', 'clients', 'vocabulary_clients',
                                                'linked_projects', 'projects', 'project') if k in value)
        )

    def change_client_list(items):
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and item.get('id') == uid:
                    item['name'] = new

    def change_projects(items):
        if isinstance(items, list):
            for item in items:
                if (isinstance(item, dict) and str(item.get('id')) in projects
                        and (not item.get('client_id') or item['client_id'] == uid)
                        and not item.get('sub_client_id') and str(item.get('client_short_name') or '') in names):
                    item['client_short_name'] = new

    def change_report(metadata, task_name):
        if not isinstance(metadata, dict):
            return task_name
        direct_id = metadata.get('client_id')
        linked = direct_id == uid if direct_id else (
            str(metadata.get('project_id')) in projects
            or str(metadata.get('project_responsibility_id')) in responsibilities
            or str(metadata.get('workflow_instance_id')) in workflows
        )
        # 手工选择报告客户时 client_name 保存的是全称，保持原值。
        short = metadata.get('client_short_name')
        if (linked and not metadata.get('sub_client_id') and isinstance(short, str)
                and short.strip() and (direct_id == uid or short.strip() in names)):
            metadata['client_short_name'] = new
        items = metadata.get('linked_projects')
        if isinstance(items, list) and items and all(isinstance(p, dict) for p in items):
            def project_names():
                return '\n'.join(str(p.get('client_short_name') or p.get('client_name') or '') for p in items)
            before = project_names()
            change_projects(items)
            if metadata.get('source') == 'resource_development' and metadata.get('client_name') == before:
                metadata['client_name'] = project_names()
        clients = metadata.get('vocabulary_clients')
        if isinstance(clients, list) and clients and all(isinstance(c, dict) for c in clients):
            generated = '、'.join(str(c.get('name') or '') for c in clients)
            change_client_list(clients)
            if task_name == generated:
                task_name = '、'.join(str(c.get('name') or '') for c in clients)[:255]
        return task_name

    # 仅用文本预筛减少 JSON 传输。真正的判定始终使用档案或项目 ID，不对全文做替换。
    needles = {uid}
    for name in names:
        needles.update(json.dumps(name, ensure_ascii=ascii_only)[1:-1] for ascii_only in (True, False))
    for label, model, field in (
        ('工作报告', DailyReportItem, DailyReportItem.display_metadata),
        ('个人任务', PersonalDailyTask, PersonalDailyTask.report_row),
        ('会议安排', Meeting, Meeting.association),
        ('资源开拓安排', DevelopmentArrangementCell, DevelopmentArrangementCell.projects),
        ('资源开拓工作', DevelopmentWorkProjects, DevelopmentWorkProjects.projects),
    ):
        if model.__tablename__ not in tables:
            continue
        counts[label] = 0
        for row in _linked_rows(db, model, field, needles, related):
            original = getattr(row, field.key)
            data = deepcopy(original)
            if model is DailyReportItem:
                row.task_name = change_report(data, row.task_name)
            elif model is PersonalDailyTask and isinstance(data, dict):
                task_name = change_report(data.get('display_metadata'), data.get('task_name'))
                if task_name != data.get('task_name'):
                    data['task_name'] = task_name
            elif model is Meeting and isinstance(data, dict):
                change_client_list(data.get('clients'))
                change_projects(data.get('projects'))
                change_projects([data.get('project')])
            elif isinstance(data, list):
                change_projects(data)
            if data != original:
                setattr(row, field.key, data)
                counts[label] += 1
    db.flush()
    return counts
