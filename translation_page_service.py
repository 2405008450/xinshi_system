"""以项目为锁定单位，分配真实页码，并按操作批次撤销。"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import hashlib
from itertools import count
import json
from pathlib import PureWindowsPath
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from sqlalchemy import select
from sqlalchemy.orm import selectinload

import business_numbering
from annotation_progress_time import business_now
from models import TranslationProject, TranslationSubOrder
from preliminary_word_count import PreliminaryWordCountMetric
from translation_duration_metrics import TranslationDurationMetric
from translation_order_inheritance import TranslationOrderInheritance
import translation_page_certificates as certificates
from translation_page_certificates import SplitCertificate
from translation_certificates import classify_pages, clean_page_features, paired_identity_back_pages
from translation_page_split import (TranslationPageSplit, attach_page_splits, children_of,
                                    number_of, page_label, project_id_of, ready)
from word_count_models import WordCountMetric
from word_count_service import attach_entity_matrices, _entity_metric_rows
from workflow_models import WorkflowInstance, WorkflowLog

TEXT_KEYS = ('words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words')
FORMATS = {'.pdf', '.ppt', '.pptx', '.dps'}
IDENTITY_FORMATS = {'.docx', '.doc', '.wps', '.tif', '.tiff'}


class PageOperation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str = Field(min_length=1, max_length=80)
    job_id: str | None = Field(default=None, max_length=128)
    ocr_confirmed: bool = False
    accept_recount: bool = False
    groups: list[list[PositiveInt]] = Field(default_factory=list)
    certificates: list[SplitCertificate] | None = None
    undo_id: UUID | None = None


def conflict(message):
    raise HTTPException(409, message)


def file_name(row):
    if isinstance(row, TranslationProject):
        return row.source_file_name or row.project_name or ''
    return row.sub_project_name or ''


def file_columns(row):
    if isinstance(row, TranslationProject):
        return {'source_file_name': row.source_file_name, 'project_name': row.project_name}
    return {'sub_project_name': row.sub_project_name}


def source_path(row, orders):
    by_no = {number_of(item): item for item in orders.values()}
    while row:
        path = row.network_file_path
        if path and path != '同上一级订单':
            return path
        if '.' not in number_of(row):
            break
        row = by_no.get(number_of(row).rsplit('.', 1)[0])
    return ''


def read_context(db, kind, entity_id, *, lock=False):
    if not ready(db):
        raise HTTPException(503, '逐页拆单表尚未初始化')
    project_id = entity_id if kind == 'project' else db.scalar(
        select(TranslationSubOrder.parent_project_id).filter_by(id=entity_id))
    query = db.query(TranslationProject).filter_by(id=project_id)
    if lock:
        query = query.with_for_update().populate_existing()
    root = query.first()
    if root is None:
        raise HTTPException(404, '订单不存在')
    if lock:
        db.execute(select(TranslationSubOrder).filter_by(parent_project_id=root.id)
                   .order_by(TranslationSubOrder.id).with_for_update().execution_options(populate_existing=True)).scalars().all()
    orders = attach_entity_matrices(db, [root])
    row = orders.get(entity_id)
    if row is None:
        raise HTTPException(404, '文件订单不存在')
    role = (getattr(row, 'page_split', None) or {}).get('role')
    source_id = UUID(row.page_split['source_id']) if role == 'child' else row.id
    owner = orders.get(source_id)
    if not owner:
        conflict('拆页记录与原单不一致，请刷新')
    record = db.get(TranslationPageSplit, source_id, populate_existing=lock)
    owner._page_certificate_client = certificates.is_certificate_client(db, root)
    owner._page_client_id = str(root.client_id)
    owner._page_source_certificate = None
    if owner._page_certificate_client and owner is not root:
        state = db.get(TranslationOrderInheritance, owner.id, populate_existing=lock)
        owner._page_source_certificate = (state.overrides or {}).get('certificate') if state else None
    return root, orders, owner, record, role == 'child'


def revision_of(owner, record):
    state = [str(record.revision) if record else None, number_of(owner), file_columns(owner),
             owner.network_file_path, owner.language_pair, owner.word_count_matrix,
             owner._page_client_id, owner._page_certificate_client, owner._page_source_certificate]
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def blocked(owner, orders, record, *, automatic=False):
    from translation_direction_service import stored_directions
    name = record.file_name if record else file_name(owner)
    formats = FORMATS | IDENTITY_FORMATS if automatic or record else FORMATS
    if PureWindowsPath(name).suffix.lower() not in formats:
        return '仅支持 PDF、PPT、PPTX 和 DPS 文件'
    if len(stored_directions(owner.language_pair)) > 1:
        return '多翻译方向请到对应的方向子订单进行拆页'
    if getattr(owner, 'simple_requirement_word_count_matrix', None):
        return '本单包含独立的简单需求工作量，请单独处理后再拆页'
    prefix = number_of(owner) + '.'
    ids = {item['id'] for item in children_of(record)} if record else set()
    current = {str(item.id) for item in orders.values() if number_of(item).startswith(prefix)}
    if current != ids:
        return '已有其他下级订单，请在对应的文件子订单中拆页'
    return ''


def describe(root, orders, owner, record, child):
    pages, history = [], []
    note = certificates.unavailable(record, owner._page_certificate_client)
    enabled = owner._page_certificate_client and not note
    if record:
        assigned = {}
        saved = {}
        for batch in record.batches:
            numbers, indices = [], []
            for item in batch['children']:
                row = orders.get(UUID(item['id']))
                number = number_of(row) if row else item['number']
                numbers.append(number)
                indices.extend(item['pages'])
                assigned.update(dict.fromkeys(item['pages'], number))
                if enabled and row and item.get('certificate'):
                    saved[number] = dict(item['certificate'], documents=row.word_count_matrix['company']['documents'])
            history.append(dict(id=batch['id'], order_nos=numbers, pages=sorted(indices)))
        if enabled and record.batches[-1].get('remaining_certificate'):
            saved[None] = dict(record.batches[-1]['remaining_certificate'],
                               documents=owner.word_count_matrix['company']['documents'])
        backs = paired_identity_back_pages(record.page_counts, assigned) if enabled else set()
        for item in record.page_counts:
            page = {key: item[key] for key in ('page', *TEXT_KEYS)}
            page['child_no'] = assigned.get(item['page'])
            if enabled:
                page.update(certificate=classify_pages(record.file_name, [item]),
                            order_certificate=saved.get(page['child_no']))
                if item['page'] in backs and (page['order_certificate'] or {}).get('category') == '身份证':
                    page['paired_identity_back'] = True
            pages.append(page)
    reason = '请在原文件订单操作' if child else blocked(owner, orders, record)
    company = owner.word_count_matrix['company']
    return dict(file_name=record.file_name if record else file_name(owner), source_no=number_of(owner),
                source_path=source_path(owner, orders), pages=pages, history=history,
                role='child' if child else 'source', owner_words=company['words'], owner_pages=company['pages'],
                revision=revision_of(owner, record), allow_split=not (reason or note), reason=reason or note,
                allow_undo=not reason, certificate_client=enabled, certificate_note=note)


def validated_pages(owner, payload, actor, *, result=None):
    # 由保存订单或确认更新触发的自动分组直接使用已核对来源的统计任务。
    # 只有独立拆页窗口另行提交 OCR 核对状态。
    automatic = result is not None
    if result is None:
        from document_word_count_jobs import status
        job = status(actor, payload.job_id) if payload.job_id else None
        if not job or job['status'] != 'completed' or len(job['files']) != 1:
            conflict('请重新提取当前文件的逐页字数')
        result = job['files'][0]
    if result.get('status') != 'counted' or not result.get('page_counts'):
        conflict('本次提取没有逐页字数，请选择 A 模式重新提取')
    if PureWindowsPath(result['name']).name.casefold() != file_name(owner).strip().casefold():
        conflict('所选文件与当前订单的文件名不一致')
    if not automatic and result.get('ocr_used') and not payload.ocr_confirmed:
        conflict('请核对 OCR 识别结果后再拆页')
    pages = result['page_counts']
    if len(pages) != result.get('pages') or any(
        row.get('page') != n or any(type(row.get(k)) is not int or row[k] < 0 for k in TEXT_KEYS)
        for n, row in enumerate(pages, 1)
    ) or any(sum(row[k] for row in pages) != result.get(k) for k in TEXT_KEYS):
        conflict('逐页数据不完整或合计不符，请重新提取')
    if not payload.accept_recount and any(
        owner.word_count_matrix['company'].get(k) not in (None, result[k]) for k in ('words', 'pages')
    ):
        conflict('逐页合计与原我司统计不一致，请核对并确认采用逐页统计')
    cleaned = [{key: row[key] for key in ('page', *TEXT_KEYS)} for row in pages]
    if owner._page_certificate_client:
        for item, row in zip(cleaned, pages):
            features = clean_page_features(row.get('certificate_features'))
            if features is None:
                conflict('缺少逐页证件识别信息，请在逐页字数中重新提取原文')
            item['certificate_features'] = features
    return cleaned


def allocate_matrices(before, pages, groups):
    """先算各页实际值。已有客户、自填计量按对应指标的比例分摊，尾差留在原单或末组。"""
    selected = {i for group in groups for i in group}
    remaining = sorted(set(pages) - selected)
    chunks = [*groups, remaining]
    matrices = [deepcopy(before) for _ in chunks]
    for matrix, chunk in zip(matrices, chunks):
        matrix['company'].update(pages=len(chunk), **{k: sum(pages[i][k] for i in chunk) for k in TEXT_KEYS})
    for dimension, values in before.items():
        for key, value in values.items():
            if dimension == 'company' and key in (*TEXT_KEYS, 'pages'):
                continue
            if value is None and dimension == 'company' and key == 'documents':
                value = 1
            if value is None:
                continue
            weights = [matrix['company'][key] for matrix in matrices] if key in TEXT_KEYS else []
            if not sum(weights):
                weights = [len(chunk) for chunk in chunks]
            scale = 10000 if key in ('minutes', 'hours') else 1
            units = int(Decimal(str(value)) * scale)
            denominator = sum(weights)
            allocated = [units * w // denominator for w in weights]
            # 一份文件不因拆页变成多份，剩余页优先承接不足一份的尾数。
            rest = units - sum(allocated)
            ranked = sorted((i for i,w in enumerate(weights) if w),
                            key=lambda i: (key == 'documents' and bool(remaining) and i == len(groups),
                                           units * weights[i] % denominator, -i), reverse=True)
            for i in ranked[:rest]:
                allocated[i] += 1
            for matrix, amount in zip(matrices, allocated):
                matrix[dimension][key] = amount if scale == 1 else amount / scale
    return matrices.pop(), matrices


def write_metrics(db, owner, values, actor, *, new=False):
    """一次取回已有单元格，避免每页每个口径往返查询。"""
    kind = 'suborder' if isinstance(owner, TranslationSubOrder) else 'project'
    existing = {} if new else {(r.dimension, r.metric_type): r for r in _entity_metric_rows(db, kind, owner.id)}
    target = {'sub_order_id' if kind == 'suborder' else 'project_id': owner.id}
    now = business_now()
    for dimension, metrics in values.items():
        for key, value in metrics.items():
            row = existing.get((dimension, key))
            if value is None:
                if row is not None:
                    db.delete(row)
                continue
            if key in ('minutes', 'hours'):
                model = TranslationDurationMetric
            elif dimension == 'preliminary':
                model = PreliminaryWordCountMetric
            else:
                model = WordCountMetric
            if not row:
                row = model(id=uuid4(), metric_type=key, **target)
                if model != PreliminaryWordCountMetric:
                    row.dimension = dimension
                db.add(row)
            row.count_value = value
            row.updated_by = actor
            row.updated_at = now.replace(tzinfo=None) if model == WordCountMetric else now
    owner.word_count_matrix = values


def numbers(db, owner, orders):
    prefix = number_of(owner) + '.'
    used = {number_of(row) for row in orders.values() if number_of(row).startswith(prefix)}
    if business_numbering.ready(db):
        scope = 'translation_suborder:' + str(owner.id)
        business_numbering.lock_scope(db, scope)
        lease = business_numbering.BusinessNumberLease
        for row in db.query(lease).filter(lease.scope == scope, lease.state == 'active').with_for_update():
            if business_numbering.live(row):
                used.add(row.number)
    for i in count(1):
        number = f'{prefix}{i:03d}'
        if len(number) > 60:
            conflict('订单号超过系统长度限制')
        if number not in used:
            yield number


def make_children(db, root, owner, orders, groups, matrices, actor, file, items):
    from translation_order_inheritance import attach, values
    attach(db, [root], [owner] if owner is not root else [])
    inherited = values(owner) if owner is root else {k: getattr(owner, k, None) for k in values(root)}
    children = []
    sequence = numbers(db, owner, orders)
    for group, matrix in zip(groups, matrices):
        suffix = f'（第{page_label(group)}页）{file.suffix}'
        if len(suffix) > 215:
            suffix = f'（第{group[0]}页起等{len(group)}页）{file.suffix}'
        child = TranslationSubOrder(
            id=uuid4(), parent_project_id=root.id, sub_order_no=next(sequence),
            sub_project_name=file.stem[:255-len(suffix)] + suffix,
            network_file_path=owner.network_file_path or '同上一级订单',
            priority=owner.priority, created_by=actor, created_at=business_now().replace(tzinfo=None),
        )
        for key, value in inherited.items():
            setattr(child, key, getattr(owner, key, value) if key != 'status' else value)
        db.add(child)
        children.append(child)
        write_metrics(db, child, matrix, actor, new=True)
    db.flush()
    for index, child in enumerate(children):
        overrides = {}
        if items:
            overrides['certificate'] = certificates.save_group(db, child, items[index], actor)
        db.add(TranslationOrderInheritance(sub_order_id=child.id, overrides=overrides))
        instance = WorkflowInstance(id=uuid4(), sub_order_id=child.id, current_stage_key='reception',
                                    project_status='pending', stage_notes={}, stage_data={})
        db.add(instance)
        db.add(WorkflowLog(id=uuid4(), workflow_instance=instance, operator_id=actor, from_stage='',
                           to_stage='reception', direction='forward', description='按页生成子订单', note='按页拆单'))
    db.flush()
    return children


def fingerprint(row):
    # 撤回不能丢弃生成后新增的业务资料。
    values = {column.name: getattr(row, column.name) for column in row.__table__.columns
              if column.name not in ('updated_at', 'created_at')}
    return hashlib.sha256(json.dumps([values, row.word_count_matrix], default=str, sort_keys=True).encode()).hexdigest()


def prepare_split(root, owner, record, payload, actor, *, result=None):
    enabled = owner._page_certificate_client
    note = certificates.unavailable(record, enabled)
    if note:
        conflict(note)
    if not enabled and payload.certificates is not None:
        raise HTTPException(422, '当前订单不适用逐页证件分类')
    groups = [sorted(group) for group in payload.groups]
    requested = [n for group in groups for n in group]
    if not groups or not all(groups) or len(set(requested)) != len(requested):
        raise HTTPException(422, '请选择未分配的页码，每页只能分配一次')
    if not record:
        record = TranslationPageSplit(source_id=owner.id, project_id=root.id, file_name=file_name(owner),
                                      page_counts=validated_pages(owner, payload, actor, result=result), batches=[])
    elif record.batches and record.batches[-1]['after'] != owner.word_count_matrix:
        conflict('原单工作量已变动，请刷新核对后再操作')
    assigned = {i for item in children_of(record) for i in item['pages']}
    pages = {item['page']: item for item in record.page_counts if item['page'] not in assigned}
    if not set(requested) <= pages.keys():
        conflict('页码超出范围或已分配，请刷新后重新选择')
    remaining, matrices = allocate_matrices(owner.word_count_matrix, pages, groups)
    items = []
    if enabled:
        rest = sorted(set(pages) - set(requested))
        if not rest:
            remaining['company']['documents'] = 0
        items = certificates.grouped_certificates(
            record.file_name, pages, [*groups, rest] if rest else groups,
            [*matrices, remaining] if rest else matrices, payload.certificates)
    return record, groups, remaining, matrices, items


def preview(db, kind, entity_id, payload, actor):
    from translation_page_split_finance import certificate_preview
    root, orders, owner, record, child = read_context(db, kind, entity_id)
    if child or payload.undo_id or not owner._page_certificate_client:
        raise HTTPException(422, '请在凯琛留学教育的原文件订单预览拆页')
    if payload.revision != revision_of(owner, record):
        conflict('订单已变化，请重新打开逐页字数窗口')
    reason = blocked(owner, orders, record)
    if reason:
        conflict(reason)
    items = prepare_split(root, owner, record, payload, actor)[-1]
    prices = certificate_preview(db, root, owner, items)
    return {'items': [dict(pages=item['pages'], certificate=item['certificate'],
                           household_certificate=item['household_certificate'], **price)
                      for item, price in zip(items, prices, strict=True)]}


def split(db, root, orders, owner, record, payload, actor, *, result=None, confirmation=None):
    from translation_customer_finance import after_page_split

    record, groups, remaining, matrices, items = prepare_split(root, owner, record, payload, actor, result=result)
    if not record.batches:
        db.add(record)
    batch = dict(id=str(uuid4()), source_no=number_of(owner), actor_id=str(actor),
                 created_at=business_now().isoformat(), before=deepcopy(owner.word_count_matrix),
                 names=file_columns(owner))
    file = PureWindowsPath(record.file_name)
    children = make_children(db, root, owner, orders, groups, matrices, actor, file, items)
    if items:
        rest = items[-1] if len(items) > len(groups) else None
        if confirmation and rest and rest['certificate']['review']:
            rest['certificate'].update(review=False, review_confirmed=True,
                                       review_confirmation_id=confirmation.review_confirmation_id)
        certificates.save_remaining(db, root, owner, batch, rest, actor)
    write_metrics(db, owner, remaining, actor)
    if not remaining['company']['pages']:
        for k, name in batch['names'].items():
            if name and name.casefold().endswith(file.suffix.casefold()):
                setattr(owner, k, name[:-len(file.suffix)])
    batch['children'] = [dict(id=str(child.id), number=child.sub_order_no, pages=group,
                              fingerprint=fingerprint(child)) for group, child in zip(groups, children)]
    if items:
        for entry, child in zip(batch['children'], children):
            entry['certificate'] = child.certificate
    batch['after'] = remaining
    record.batches = [*record.batches, batch]
    record.revision = uuid4()
    db.flush()
    db.expire(root, ['sub_orders'])
    orders.update((row.id, row) for row in children)
    db.info.pop('_page_roles', None)
    attach_page_splits(db, [root], [r for r in orders.values() if r is not root])
    snapshot = after_page_split(db, root, owner, children, actor_id=actor)
    record.batches = [*record.batches[:-1], dict(batch, finance=snapshot)]
    return children


def undo(db, root, orders, owner, record, payload, actor):
    from manuscript_models import ManuscriptArrangement, ManuscriptDispatch
    from translation_customer_finance import after_page_split

    if payload.groups or payload.certificates is not None or not record or not record.batches or record.batches[-1]['id'] != str(payload.undo_id):
        conflict('只能按生成顺序从最近一批开始撤销，请刷新后重试')
    batch = record.batches[-1]
    if batch['after'] != owner.word_count_matrix:
        conflict('原单工作量已变动，撤销会覆盖手工数据，请先核对')
    ids = [UUID(item['id']) for item in batch['children']]
    for model in (ManuscriptDispatch, ManuscriptArrangement):
        if db.query(model.id).filter(model.sub_order_id.in_(ids)).first():
            conflict('拆页子订单已有稿件安排，请先处理相关安排再撤销')
    children = db.query(TranslationSubOrder).options(
        selectinload(TranslationSubOrder.workflow_instance).selectinload(WorkflowInstance.logs),
        selectinload(TranslationSubOrder.customer_charge_items),
    ).filter(TranslationSubOrder.id.in_(ids), TranslationSubOrder.parent_project_id == root.id).all()
    by_id = {str(child.id): child for child in children}
    if 'remaining_certificate' in batch:
        overrides = {str(state.sub_order_id): state.overrides for state in db.query(TranslationOrderInheritance)
                     .filter(TranslationOrderInheritance.sub_order_id.in_(ids))}
        if any(overrides.get(entry['id']) != {'certificate': entry['certificate']} for entry in batch['children']):
            conflict('拆页子订单的证件或继承信息已变化，请核对后再撤销')
    for entry in batch['children']:
        child = by_id.get(entry['id'])
        if not child or fingerprint(child) != entry['fingerprint']:
            conflict('拆页子订单已被修改或移除，请核对后再撤销')
        workflow = child.workflow_instance
        if workflow and (workflow.current_assignee_id or workflow.current_stage_key != 'reception'
                         or workflow.stage_data or workflow.stage_notes or len(workflow.logs) > 1):
            conflict('拆页子订单已进入业务流程，请先处理相关业务再撤销')
    after_page_split(db, root, owner, [by_id[item['id']] for item in batch['children']],
                     undo=True, snapshot=batch.get('finance'), actor_id=actor)
    certificates.restore_remaining(db, owner, batch)
    for key, value in batch['names'].items():
        setattr(owner, key, value)
    write_metrics(db, owner, batch['before'], actor)
    for model in (WordCountMetric, TranslationDurationMetric, PreliminaryWordCountMetric, TranslationOrderInheritance):
        db.query(model).filter(model.sub_order_id.in_(ids)).delete(synchronize_session='fetch')
    for child in children:
        db.delete(child)
    if len(record.batches) == 1:
        db.delete(record)
    else:
        record.batches = record.batches[:-1]
        record.revision = uuid4()
    db.flush()
    db.expire(root, ['sub_orders'])


def operate(db, kind, entity_id, payload, actor):
    from translation_customer_finance import check_page_split_finance

    try:
        root, orders, owner, record, child = read_context(db, kind, entity_id, lock=True)
        if child:
            conflict('请在原文件订单操作')
        if payload.revision != revision_of(owner, record):
            conflict('订单已变化，请重新打开逐页字数窗口')
        reason = blocked(owner, orders, record)
        if reason:
            conflict(reason)
        check_page_split_finance(db, root, owner)
        if payload.undo_id:
            undo(db, root, orders, owner, record, payload, actor)
        else:
            split(db, root, orders, owner, record, payload, actor)
        db.info.pop('_page_roles', None)
        owner.updated_at = business_now().replace(tzinfo=None)
        root.updated_at = owner.updated_at
        db.flush()
        response = describe(*read_context(db, kind, entity_id))
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise
