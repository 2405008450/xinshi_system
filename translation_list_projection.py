"""笔译列表专用投影：隐藏字段不触发详情装配，收费关系和子订单实体禁止懒加载。"""
import re
from datetime import datetime
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import func, inspect
from sqlalchemy.orm import joinedload, load_only, raiseload, selectinload

from models import TranslationProject as Project, TranslationSubOrder as Child, ProjectRoleAssignment, Client, SubClient, AppUser, Translator, ProjectFile
from schemas import TranslationProjectResponse

CORE = {'id', 'order_no', 'project_status', 'updated_at'}
CLIENT = {'client_name', 'client_short_name', 'client_code', 'client_manager', 'manager_contact',
          'sub_client_name', 'sub_client_short_name', 'sub_client_code'}
ROLES = {'project_specialist_name', 'project_assistant_name', 'layout_specialist_name'}
ASSIGNEES = {'assigned_translators', 'translator_return_time', 'translator_completion_remarks'}
FORBIDDEN = {'sub_orders', 'customer_charge_items'}
FILE_FIELDS = {'project_file_name': 'file_name', 'project_file_translation_domain_level1': 'translation_domain_level1',
               'project_file_translation_domain_level2': 'translation_domain_level2', 'project_file_type_level1': 'file_type',
               'project_file_type_level2': 'file_type_secondary', 'project_file_format': 'file_format',
               'project_file_attribute_level1': 'file_attribute_level1', 'project_file_attribute_level2': 'file_attribute_level2',
               'project_file_attribute_level3': 'file_attribute_level3', 'project_file_difficulty': 'file_difficulty'}


def response_values(value):
    from fastapi.encoders import jsonable_encoder
    from business_time import business_iso
    return jsonable_encoder(value, custom_encoder={datetime: business_iso})


def parse_fields(value):
    fields = {re.sub(r'([A-Z])', lambda m: '_' + m[1].lower(), key.strip())
              for key in value.split(',') if key.strip()}
    allowed = set(TranslationProjectResponse.model_fields) | ROLES | ASSIGNEES
    if fields - allowed or fields & FORBIDDEN:
        raise HTTPException(422, '列表字段无效，请刷新页面后重试')
    if fields & CLIENT:
        fields |= {'client_id', 'sub_client_id', 'sub_client_short_name'}
    return fields | CORE


def query_options(fields):
    mapped = set(inspect(Project).column_attrs.keys())
    needed = fields & mapped
    if 'project_file_type_level2' in fields:
        needed |= {'source_file_name', 'project_name', 'client_id'}
    if fields & CLIENT or fields & {'statement_required', 'customer_type', 'contact_name'}:
        needed |= {'client_id', 'sub_client_id'}
    if 'statement_required' in fields:
        needed.add('quotation_required')
    if fields & ROLES or 'project_manager_name' in fields:
        needed.add('project_manager_id')
    if fields & ASSIGNEES or 'translator_name' in fields:
        needed.add('translator_id')
    options = [load_only(*(getattr(Project, key) for key in needed), raiseload=True), raiseload('*')]
    if fields & CLIENT or 'contact_name' in fields:
        client_fields = {'id', 'client_short_name'} | (fields & {'client_name', 'client_code', 'client_manager', 'manager_contact'})
        sub_fields = {'id', 'client_short_name'} | ({'client_name'} if 'sub_client_name' in fields else set()) | ({'sub_client_code'} if 'sub_client_code' in fields else set())
        options += [joinedload(Project.client).load_only(*(getattr(Client, key) for key in client_fields), raiseload=True),
                    joinedload(Project.sub_client).load_only(*(getattr(SubClient, key) for key in sub_fields), raiseload=True)]
    elif 'project_file_type_level2' in fields:
        options.append(joinedload(Project.client).load_only(Client.client_short_name, raiseload=True))
    if fields & ROLES or 'project_manager_name' in fields:
        options.append(joinedload(Project.project_manager).load_only(AppUser.id, AppUser.full_name, AppUser.username))
    if fields & ROLES:
        options.append(selectinload(Project.project_role_assignments).joinedload(ProjectRoleAssignment.assignee).load_only(AppUser.id, AppUser.full_name, AppUser.username))
    if fields & ASSIGNEES or 'translator_name' in fields:
        options.append(joinedload(Project.translator).load_only(Translator.id, Translator.translator_name))
    if fields & FILE_FIELDS.keys():
        options.append(selectinload(Project.project_file).load_only(*(getattr(ProjectFile, FILE_FIELDS[key]) for key in fields & FILE_FIELDS.keys()), raiseload=True))
    return options


def attach_counts(db, projects):
    ids = [row.id for row in projects]
    counts = {}
    if ids:
        status_value = func.coalesce(Child.status, Project.project_status)
        for parent, status, count in db.query(Child.parent_project_id, status_value, func.count(Child.id)).join(
                Project, Project.id == Child.parent_project_id).filter(Child.parent_project_id.in_(ids)).group_by(Child.parent_project_id, status_value):
            counts.setdefault(parent, []).append({'status': status, 'count': count})
    return {row.id: counts.get(row.id, []) for row in projects}


def _with_dispatch_number(query):
    """列表仅加载派稿编号，不加载结算价格、历史记录等整条明细。"""
    from manuscript_dispatch_numbers import numbers_ready
    from manuscript_models import ManuscriptArrangement as A, ManuscriptDispatchNumber as N
    if not numbers_ready(query.session):
        return query
    return query.outerjoin(N, N.arrangement_id == A.id).add_columns(N.dispatch_order_no)


def attach_workload(db, projects, *, include_children=False):
    # 只取统计树所需键和方向，不加载子订单实体、客户收费或译员详情。
    from crud import _attach_word_count_matrices
    ids = [row.id for row in projects]
    children = db.query(Child.id, Child.parent_project_id, Child.sub_order_no, Child.sub_project_name,
                        Child.language_pair).filter(Child.parent_project_id.in_(ids)).all() if include_children else []
    by_parent = {}
    for row in children:
        node = SimpleNamespace(**row._asdict(), project_name=row.sub_project_name,
                               source_file_name=row.sub_project_name, network_file_path='',
                               customer_charge_items=[], assigned_translators=[])
        by_parent.setdefault(row.parent_project_id, []).append(node)
    nodes = [SimpleNamespace(id=row.id, order_no=row.order_no, language_pair=row.__dict__.get('language_pair') or '',
                             project_name=row.__dict__.get('project_name'), source_file_name=row.__dict__.get('source_file_name'),
                             sub_orders=by_parent.get(row.id, []), customer_charge_items=[], assigned_translators=[])
             for row in projects]
    # 工作量列还包含有效译员安排的预定/实际统计；只加载统计所需的身份键。
    from manuscript_models import ManuscriptArrangement as A, ManuscriptDispatch as D
    query = db.query(A.translation_project_id, A.sub_order_id, A.id, A.translator_id, A.translator_name_snapshot).join(
        D, D.id == A.dispatch_id).filter(A.translation_project_id.in_(ids), A.status != 'cancelled',
        D.status != 'cancelled', D.confirmed_at.is_not(None))
    if not include_children:
        query = query.filter(A.sub_order_id.is_(None))
    grouped = {}
    for record in _with_dispatch_number(query).order_by(A.created_at.asc(), A.id):
        grouped.setdefault(record.sub_order_id or record.translation_project_id, []).append(dict(
            arrangement_id=record.id, translator_name=record.translator_name_snapshot,
            dispatch_order_no=getattr(record, 'dispatch_order_no', None)))
    for node in [*nodes, *(child for group in by_parent.values() for child in group)]:
        node.assigned_translators = grouped.get(node.id, [])
    _attach_word_count_matrices(db, projects=nodes)
    return {node.id: node for node in [*nodes, *(child for group in by_parent.values() for child in group)]} if include_children else {node.id: node for node in nodes}


def attach_assignees(db, projects, *, fields, child_ids=None):
    from manuscript_models import ManuscriptArrangement as A, ManuscriptDispatch as D
    columns = [A.translation_project_id, A.sub_order_id, A.id, A.translator_id, A.translator_name_snapshot, A.translation_scope]
    if 'translator_return_time' in fields:
        columns.append(A.planned_delivery_at)
    if 'translator_completion_remarks' in fields:
        columns.append(A.completion_remarks)
    query = db.query(*columns).join(
        D, D.id == A.dispatch_id).filter(A.translation_project_id.in_([row.id for row in projects]),
        A.sub_order_id.in_(child_ids) if child_ids is not None else A.sub_order_id.is_(None),
        A.status != 'cancelled', D.status != 'cancelled', D.confirmed_at.is_not(None)
    ).order_by(A.created_at.asc(), A.id)
    groups = {}
    for row in _with_dispatch_number(query):
        item = dict(
            arrangement_id=row.id, translator_id=row.translator_id, translator_name=row.translator_name_snapshot,
            translation_scope=row.translation_scope, dispatch_order_no=getattr(row, 'dispatch_order_no', None))
        if 'translator_return_time' in fields:
            item['translator_return_time'] = row.planned_delivery_at
        if 'translator_completion_remarks' in fields:
            item['completion_remarks'] = row.completion_remarks
        groups.setdefault(row.sub_order_id if child_ids is not None else row.translation_project_id, []).append(item)
    return groups


def project_items(db, projects, fields):
    if not projects:
        return []
    if fields & CLIENT:
        from project_client_name_path import attach_client_name_paths
        attach_client_name_paths(db, projects)
    counts = attach_counts(db, projects)
    workloads = attach_workload(db, projects) if 'word_count_matrix' in fields else {}
    assignees = attach_assignees(db, projects, fields=fields) if fields & ASSIGNEES else {}
    if 'client_manager' in fields:
        from project_client_manager import attach
        attach(db, 'translation', projects)
    if fields & {'customer_type', 'statement_required', 'contact_name'}:
        from translation_customer_type import attach
        attach(db, projects)
    if 'statement_required' in fields:
        from translation_document_requirements import attach
        attach(db, projects)
    if 'contact_name' in fields:
        from translation_project_contact import attach
        attach(db, projects)
    if fields & FILE_FIELDS.keys():
        from translation_certificate_rates import CLIENT as certificate_client, certificate_summary
        from translation_page_certificates import root_categories
        split_categories = {}
        if fields & {'project_file_type_level1', 'project_file_type_level2'}:
            split_categories = root_categories(db, [row.id for row in projects])
        for row in projects:
            file = row.project_file[0] if row.project_file else None
            for key in fields & FILE_FIELDS.keys():
                setattr(row, key, getattr(file, FILE_FIELDS[key], None))
            if ('project_file_type_level2' in fields and (getattr(row.client, 'client_short_name', '') or '').strip() == certificate_client
                    and certificate_summary(row.source_file_name or row.project_name, counts[row.id])):
                row.project_file_type_level2 = None
            if row.id in split_categories:
                certificate = split_categories[row.id]
                row.project_file_type_level1 = '证件类' if certificate else None
                row.project_file_type_level2 = (certificate or {}).get('category')
    if 'ai_sync' in fields:
        from routers.translation_ai_sync import attach_ai_sync_summaries
        attach_ai_sync_summaries(db, projects)
    items = []
    client_attrs = {'client_name': 'client_name', 'client_short_name': 'client_short_name', 'client_code': 'client_code',
                    'client_manager': 'client_manager', 'manager_contact': 'manager_contact'}
    sub_attrs = {'sub_client_name': 'client_name', 'sub_client_short_name': 'client_short_name', 'sub_client_code': 'sub_client_code'}
    for row in projects:
        data = {'list_projection': True, 'sub_order_status_counts': counts[row.id],
                'sub_order_count': sum(entry['count'] for entry in counts[row.id])}
        if fields & CLIENT:
            data['client_name_path'] = row.client_name_path
        for field in fields:
            if field in client_attrs:
                state = row.__dict__.get('_project_client_manager')
                data[field] = state.new_manager_name if field == 'client_manager' and state else getattr(row.client, client_attrs[field], None)
            elif field in sub_attrs:
                data[field] = getattr(row.sub_client, sub_attrs[field], None)
            elif field in ROLES:
                code = field.removesuffix('_name')
                data[field] = next((item['assignee_name'] for item in row.role_assignments if item['role_code'] == code), None)
            elif field in ASSIGNEES:
                data['assigned_translators'] = assignees.get(row.id, [])
                data['translator_name'] = row.translator_name
            elif field == 'word_count_matrix':
                node = workloads[row.id]
                if node.page_split:
                    data['page_split'] = node.page_split
                for key in ('word_count_matrix', 'word_count_matrix_source'):
                    data[key] = getattr(node, key)
                data['word_count_translators'] = node.assigned_translators
            else:
                data[field] = getattr(row, field, None)
        items.append(data)
    return items


def child_items(db, project_id, value):
    fields = {re.sub(r'([A-Z])', lambda m: '_' + m[1].lower(), key.strip()) for key in value.split(',') if key.strip()}
    allowed = {'sub_project_name', 'status', 'language_pair', 'word_count_matrix', 'assigned_translators', 'translator_return_time'}
    if fields - allowed:
        raise HTTPException(422, '子订单列表字段无效')
    result = db.query(Project, Client.client_short_name).outerjoin(Client, Project.client_id == Client.id).options(
        load_only(Project.id, Project.order_no, Project.language_pair, Project.source_file_name,
                  Project.project_name, Project.project_status), raiseload('*')).filter(Project.id == project_id).first()
    if result is None:
        raise HTTPException(404, '项目不存在')
    root, short_name = result
    core = {'id', 'parent_project_id', 'sub_order_no', 'sub_project_name', 'status', 'language_pair', 'updated_at'}
    # 编号、名称和方向同时用于父子层级识别，不属于可省略的独立列。
    options = [load_only(*(getattr(Child, key) for key in core), raiseload=True), raiseload('*')]
    if fields & ASSIGNEES:
        options += [joinedload(Child.translator).load_only(Translator.id, Translator.translator_name)]
    rows = db.query(Child).options(*options).filter(Child.parent_project_id == project_id).order_by(Child.sub_order_no).all()
    from translation_folder_orders import TranslationOrderFolder, ready
    folder_ids = {item[0] for item in db.query(TranslationOrderFolder.sub_order_id).filter(
        TranslationOrderFolder.sub_order_id.in_([row.id for row in rows]))} if rows and ready(db) else set()
    workloads = attach_workload(db, [root], include_children=True) if 'word_count_matrix' in fields else {}
    assignments = attach_assignees(db, [root], fields=fields, child_ids=[row.id for row in rows]) if fields & ASSIGNEES and rows else {}
    from translation_certificate_rates import CLIENT as certificate_client, child_certificate_context
    certificates = child_certificate_context(db, [project_id])[0] if (short_name or '').strip() == certificate_client else None
    result = []
    for row in rows:
        data = {key: getattr(row, key) for key in core}
        if certificates is not None:
            data['certificate'] = certificates.get(row.id)
        if data['status'] is None:
            data['status'] = root.project_status
        data.update(list_projection=True, folder_info={'is_folder': True} if row.id in folder_ids else None)
        if fields & ASSIGNEES:
            data['assigned_translators'] = assignments.get(row.id, [])
            data['translator_name'] = row.translator_name
        if 'word_count_matrix' in fields:
            data['word_count_translators'] = workloads[row.id].assigned_translators
            if workloads[row.id].page_split:
                data['page_split'] = workloads[row.id].page_split
            for key in ('word_count_matrix', 'word_count_matrix_source', 'word_count_sub_order_count',
                        'word_count_by_direction', 'word_count_parent_order_no', 'word_count_matches_parent'):
                data[key] = getattr(workloads[row.id], key)
        result.append(data)
    return result
