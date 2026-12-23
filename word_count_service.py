"""多维工作量统计查询与保存服务。"""
from __future__ import annotations

import datetime
from typing import Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from manuscript_models import ManuscriptArrangement, ManuscriptDispatch
from models import AppUser, TranslationProject, TranslationSubOrder
from word_count_models import WordCountMetric
from word_count_schemas import WordCountCreateMatrix, WordCountMatrixPatch
import preliminary_word_count as preliminary
import translation_duration_metrics as duration


METRIC_TYPES = ("words", "characters_no_spaces", "cjk_chars_korean_words", "foreign_words", "documents", "pages", "minutes", "hours")
ENTITY_DIMENSIONS = ("company", "customer", "preliminary", "translator_estimate")
def validate_word_count_region(dimension, values):
    if values.get('minutes') is not None and values.get('hours') is not None:
        raise HTTPException(422, '分钟和小时只能选择一种')


def _empty_values() -> dict[str, Optional[int]]:
    return {metric_type: None for metric_type in METRIC_TYPES}


def attach_order_sources(projects, sub_orders):
    """仅标记订单来源与下级数量，统计值始终保留本单独立填报值。"""
    from translation_direction_service import stored_directions, preserves_order_statistics
    children = {}
    by_number = {(row.parent_project_id, row.sub_order_no): row for row in sub_orders}
    for row in sub_orders:
        parent = by_number.get((row.parent_project_id, row.sub_order_no.rsplit('.', 1)[0]))
        children.setdefault(parent.id if parent else row.parent_project_id, []).append(row)

    def add_direction_matrix(totals, pair, matrix):
        target = totals.get(pair)
        if target is None:
            target = {dimension: _empty_values() for dimension in ENTITY_DIMENSIONS}
            totals[pair] = target
        for dimension, values in matrix.items():
            for metric, value in values.items():
                if value is not None:
                    target[dimension][metric] = (target[dimension][metric] or 0) + value

    def visit(owner):
        direct = children.get(owner.id, [])
        by_direction = {}
        for child in direct:
            for pair, matrix in visit(child).items():
                add_direction_matrix(by_direction, pair, matrix)
        # 拆页后原文件仍承担未拆页的工作量，只向上一级传递一次。
        if direct and (getattr(owner, 'page_split', None) or {}).get('role') == 'source':
            for pair in stored_directions(owner.language_pair):
                add_direction_matrix(by_direction, pair, owner.word_count_matrix)
        owner.word_count_sub_order_count = len(direct)
        direction_split = preserves_order_statistics(owner, direct, parse_directions=stored_directions)
        owner.word_count_matrix_source = 'suborder' if hasattr(owner, 'sub_order_no') else 'project'
        owner.word_count_parent_order_no = None
        owner.word_count_matches_parent = False
        if direction_split:
            for child in direct:
                child.word_count_parent_order_no = getattr(owner, 'sub_order_no', None) or owner.order_no
                child.word_count_matches_parent = child.word_count_matrix == owner.word_count_matrix
        if not direct:
            owner.word_count_by_direction = []
            return {pair: owner.word_count_matrix for pair in stored_directions(owner.language_pair)}
        for matrix in by_direction.values():
            for values in matrix.values():
                if values['minutes'] is not None and values['hours'] is not None:
                    values['minutes'] = round(values['minutes'] + values['hours'] * 60, 4)
                    values['hours'] = None
        owner.word_count_by_direction = [
            {'language_pair': pair, 'word_count_matrix': matrix} for pair, matrix in by_direction.items()
        ]
        return by_direction

    for project in projects:
        visit(project)


def hierarchy_matrix(db, entity_type, entity):
    """一次读取整棵订单树的独立统计，弹窗和稿件安排复用相同结果。"""
    project_id = entity.id if entity_type == 'project' else entity.parent_project_id
    project = entity if entity_type == 'project' else db.get(TranslationProject, project_id)
    return attach_entity_matrices(db, [project])[entity.id]


def attach_entity_matrices(db: Session, projects) -> dict:
    """按母订单批量读取整棵树，各订单统计互不覆盖，供列表复用。"""
    projects = list({row.id: row for row in projects}.values())
    if not projects:
        return {}
    project_ids = [row.id for row in projects]
    sub_orders = db.query(TranslationSubOrder).filter(
        TranslationSubOrder.parent_project_id.in_(project_ids)
    ).all()
    owners = {row.id: row for row in [*projects, *sub_orders]}
    for owner in owners.values():
        owner.word_count_matrix = {dimension: _empty_values() for dimension in ENTITY_DIMENSIONS}
    from sqlalchemy import literal, or_, select, union_all
    sub_order_ids = [row.id for row in sub_orders]
    # 同一批订单的数量、预统计、时长共用一次数据库往返。
    def cells(model):
        dimension = literal('preliminary') if model is preliminary.PreliminaryWordCountMetric else model.dimension
        return select(model.project_id, model.sub_order_id, dimension.label('dimension'),
                      model.metric_type, model.count_value).where(or_(
            model.project_id.in_(project_ids), model.sub_order_id.in_(sub_order_ids)))

    sources = [cells(WordCountMetric)]
    if preliminary.ready(db):
        sources.append(cells(preliminary.PreliminaryWordCountMetric))
    if duration.ready(db):
        sources.append(cells(duration.TranslationDurationMetric))
    metrics = db.execute(union_all(*sources))
    for metric in metrics:
        owner = owners.get(metric.project_id or metric.sub_order_id)
        if owner is not None and metric.dimension in ENTITY_DIMENSIONS and metric.metric_type in METRIC_TYPES:
            owner.word_count_matrix[metric.dimension][metric.metric_type] = float(metric.count_value) if metric.metric_type in {'minutes','hours'} else int(metric.count_value)
    from translation_simple_requirement_counts import attach
    attach(db,projects)
    from translation_page_split import attach_page_splits
    attach_page_splits(db, projects, sub_orders)
    attach_order_sources(projects, sub_orders)
    return owners


def _load_entity(db: Session, entity_type: str, entity_id: UUID):
    if entity_type == "project":
        entity = db.query(TranslationProject).filter(TranslationProject.id == entity_id).first()
    elif entity_type == "suborder":
        entity = db.query(TranslationSubOrder).filter(TranslationSubOrder.id == entity_id).first()
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="不支持的工作量统计对象")
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作量统计对象不存在")
    return entity


def _entity_metric_query(db: Session, entity_type: str, entity_id: UUID):
    query = db.query(WordCountMetric)
    if entity_type == "project":
        return query.filter(WordCountMetric.project_id == entity_id)
    return query.filter(WordCountMetric.sub_order_id == entity_id)


def _entity_metric_rows(db,entity_type,entity_id):
    return _entity_metric_query(db,entity_type,entity_id).all()+preliminary.rows(db,
        project_ids=[entity_id] if entity_type=='project' else [],
        sub_order_ids=[entity_id] if entity_type=='suborder' else [])+duration.rows(db,project_ids=[entity_id] if entity_type=='project' else [],sub_order_ids=[entity_id] if entity_type=='suborder' else [])


def _metric_values(rows):
    return {(row.dimension,row.metric_type):float(row.count_value) if row.metric_type in {'minutes','hours'}
            else int(row.count_value) for row in rows}


def _record_word_count_changes(db, entity_type, entity, before, actor_id):
    from translation_finance_audit import append_snapshots

    after = _metric_values(_entity_metric_rows(db, entity_type, entity.id))
    changed = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
    if not changed:
        return
    actor = db.get(AppUser, actor_id)
    if actor is None:
        raise HTTPException(403, '无法确认字数修改人')
    is_project = entity_type == 'project'
    project_id = entity.id if is_project else entity.parent_project_id
    order_key = str(entity.id)
    metadata = {'order_no': entity.order_no if is_project else entity.sub_order_no,
                'project_name': entity.project_name if is_project else entity.sub_project_name}

    def snapshot(values):
        return {order_key: {**metadata, 'word_count_cells': [
            {'dimension': dimension, 'metric_type': metric, 'value': values.get((dimension, metric))}
            for dimension, metric in changed
        ]}}

    append_snapshots(db, actor, project_id, snapshot(before), snapshot(after))


def _arrangements_for_entity(
    db: Session,
    entity_type: str,
    entity,
    dispatch_id: Optional[UUID] = None,
) -> list[ManuscriptArrangement]:
    project_id = entity.id if entity_type == "project" else entity.parent_project_id
    sub_order_id = None if entity_type == "project" else entity.id
    query = db.query(ManuscriptArrangement).filter(
        ManuscriptArrangement.translation_project_id == project_id,
        ManuscriptArrangement.sub_order_id.is_(sub_order_id) if sub_order_id is None else ManuscriptArrangement.sub_order_id == sub_order_id,
    )
    if dispatch_id is not None:
        dispatch = db.query(ManuscriptDispatch).filter(ManuscriptDispatch.id == dispatch_id).first()
        if (
            dispatch is None
            or dispatch.translation_project_id != project_id
            or dispatch.sub_order_id != sub_order_id
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="稿件安排批次不属于当前项目")
        # 改派前的旧明细留在派稿历史中，不能经批次工作量窗口继续修改其结算数量。
        if dispatch.status == "cancelled":
            return []
        return query.filter(
            ManuscriptArrangement.dispatch_id == dispatch_id,
            ManuscriptArrangement.status != "cancelled",
        ).order_by(ManuscriptArrangement.created_at.asc(), ManuscriptArrangement.id).all()

    # 每条有效派稿单独核算，即使同一译员分多个批次承接同一订单。
    return (
        query.join(ManuscriptDispatch, ManuscriptDispatch.id == ManuscriptArrangement.dispatch_id)
        .filter(
            ManuscriptArrangement.status != "cancelled",
            ManuscriptDispatch.status != "cancelled",
            ManuscriptDispatch.confirmed_at.is_not(None),
        )
        .order_by(ManuscriptArrangement.created_at.asc(), ManuscriptArrangement.id)
        .all()
    )


def _source_info(db, entity_type, entity, read_files, write_source):
    """按本单登记路径统计。共用上级文件的方向单只读取路径，不改写继承标记。"""
    from models import ProjectFile
    if read_files is None:
        return {}
    if entity_type == 'suborder':
        path = (entity.network_file_path or '').strip()
        if path != '同上一级订单':
            return {'source_path': path, 'can_sync_source_path': write_source}
        write_source = False
        parent_no = entity.sub_order_no.rsplit('.', 1)[0]
        while '.' in parent_no:
            path = db.query(TranslationSubOrder.network_file_path).filter_by(
                parent_project_id=entity.parent_project_id, sub_order_no=parent_no
            ).scalar()
            if path and path.strip() != '同上一级订单':
                return {'source_path': path.strip(), 'can_sync_source_path': False}
            parent_no = parent_no.rsplit('.', 1)[0]
        entity = db.get(TranslationProject, entity.parent_project_id)
    if not read_files or not entity:
        return {}
    file = db.query(ProjectFile).filter_by(translation_project_id=entity.id).first()
    return {'source_path': ((file.storage_path if file else None) or entity.network_file_path or '').strip(),
            'can_sync_source_path': write_source}


def get_word_count_matrix(
    db: Session,
    entity_type: str,
    entity_id: UUID,
    dispatch_id: Optional[UUID] = None,
    *,
    read_files: Optional[bool] = None,
    write_source: bool = False,
) -> dict:
    entity = _load_entity(db, entity_type, entity_id)
    owner = hierarchy_matrix(db, entity_type, entity)
    entity_values = owner.word_count_matrix
    source = owner.word_count_matrix_source
    sub_order_count = owner.word_count_sub_order_count

    arrangements = _arrangements_for_entity(db, entity_type, entity, dispatch_id)
    arrangement_ids = [row.id for row in arrangements]
    dispatch_numbers = {}
    arrangement_values = {
        arrangement_id: {"planned": _empty_values(), "actual": _empty_values()}
        for arrangement_id in arrangement_ids
    }
    if arrangement_ids:
        from manuscript_dispatch_numbers import numbers_ready
        from manuscript_models import ManuscriptDispatchNumber as Number
        if numbers_ready(db):
            for key, number in db.query(Number.arrangement_id, Number.dispatch_order_no).filter(
                Number.arrangement_id.in_(arrangement_ids)
            ):
                dispatch_numbers[key] = number
        metrics = db.query(WordCountMetric).filter(WordCountMetric.arrangement_id.in_(arrangement_ids)).all()+duration.rows(db,arrangement_ids=arrangement_ids)
        for metric in metrics:
            values = arrangement_values.get(metric.arrangement_id)
            if values and metric.dimension in values and metric.metric_type in METRIC_TYPES:
                values[metric.dimension][metric.metric_type] = float(metric.count_value) if metric.metric_type in {'minutes','hours'} else metric.count_value

    from translation_page_service import file_name, FORMATS
    from translation_certificate_rates import certificate_summary
    from translation_page_split import number_of
    from pathlib import PureWindowsPath
    split = getattr(owner, 'page_split', None)
    name = (split or {}).get('file_name') or file_name(owner)
    summary = certificate_summary(name, sub_order_count)
    return {
        **_source_info(db, entity_type, entity, read_files, write_source and not split and not summary),
        "source_is_summary": summary,
        "entity_type": entity_type,
        "page_file_name": name if (split or {}).get('file_name') or PureWindowsPath(name).suffix.lower() in FORMATS else None,
        "page_order_no": number_of(owner),
        "entity_id": entity_id,
        "source": source,
        "page_split": getattr(owner, "page_split", None),
        "sub_order_count": sub_order_count,
        "word_count_by_direction": owner.word_count_by_direction,
        "word_count_parent_order_no": owner.word_count_parent_order_no,
        "word_count_matches_parent": owner.word_count_matches_parent,
        "simple_requirement_word_count_matrix":getattr(owner,"simple_requirement_word_count_matrix",{}),
        **entity_values,
        "translators": [
            {
                "arrangement_id": row.id,
                "dispatch_id": row.dispatch_id,
                "dispatch_order_no": dispatch_numbers.get(row.id),
                "translator_id": row.translator_id,
                "translator_name": row.translator_name_snapshot,
                "status": row.status,
                **arrangement_values[row.id],
            }
            for row in arrangements
        ],
    }


def _owner_filters(entity_type: str, entity_id: UUID, arrangement_id: Optional[UUID] = None):
    if arrangement_id is not None:
        return {"arrangement_id": arrangement_id, "project_id": None, "sub_order_id": None}
    if entity_type == "project":
        return {"project_id": entity_id, "sub_order_id": None, "arrangement_id": None}
    return {"project_id": None, "sub_order_id": entity_id, "arrangement_id": None}


def _apply_cell(
    db: Session,
    *,
    owner_filters: dict,
    dimension: str,
    metric_type: str,
    value: Optional[int],
    updated_by: Optional[UUID],
) -> None:
    if metric_type in {'minutes','hours'}:
        return duration.apply_cell(db,owner_filters,dimension,metric_type,value,updated_by)
    if dimension == 'preliminary':
        return preliminary.apply_cell(db,owner_filters,metric_type,value,updated_by)
    query = db.query(WordCountMetric).filter(
        WordCountMetric.dimension == dimension,
        WordCountMetric.metric_type == metric_type,
    )
    for field, owner_id in owner_filters.items():
        column = getattr(WordCountMetric, field)
        query = query.filter(column.is_(None) if owner_id is None else column == owner_id)
    existing = query.first()
    if value is None:
        if existing is not None:
            db.delete(existing)
        return
    if existing is None:
        db.add(
            WordCountMetric(
                id=uuid4(),
                **owner_filters,
                dimension=dimension,
                metric_type=metric_type,
                count_value=value,
                updated_by=updated_by,
            )
        )
    else:
        existing.count_value = value
        existing.updated_by = updated_by
        from annotation_progress_time import business_now
        existing.updated_at = business_now().replace(tzinfo=None)


def _sync_count_source(db, entity_type, entity, file, new_path, updated_by):
    from models import ProjectFile
    from path_security import validate_managed_path
    from translation_suborder_paths import absolute_path, sync_project_source_path

    path = absolute_path(new_path)
    if not path or len(path) > 500:
        raise HTTPException(422, '请输入不超过 500 个字符的本地或 UNC 完整原文路径')
    try:
        path = validate_managed_path(path)
        if entity_type == 'suborder':
            from annotation_progress_time import business_now
            if (entity.network_file_path or '').strip() == '同上一级订单':
                raise HTTPException(409, '共用上级原文，请在上级订单修改路径')
            entity.network_file_path = path
            entity.updated_at = business_now().replace(tzinfo=None)
            return None, 0
        count = sync_project_source_path(db, entity, file, path)
        if not file:
            file = ProjectFile(id=uuid4(), translation_project_id=entity.id, storage_path=path,
                               file_name=entity.source_file_name or entity.project_name, uploaded_by=updated_by)
            db.add(file)
        return file, count
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def patch_word_count_matrix(
    db: Session,
    entity_type: str,
    entity_id: UUID,
    payload: WordCountMatrixPatch,
    *,
    updated_by: Optional[UUID],
    dispatch_id: Optional[UUID] = None,
) -> dict:
    entity = _load_entity(db, entity_type, entity_id)
    # 合并同一请求中的清空和填写后再校验，允许从旧口径切换到新口径。
    entity_changes = [change for change in payload.changes if change.scope == 'entity']
    touched={change.dimension for change in entity_changes if change.dimension in {'company','customer'}}
    record_changes = bool(entity_changes and updated_by is not None)
    change_certificate = 'certificate' in payload.model_fields_set
    split_certificate = False
    change_path = payload.source_path is not None
    synced_count = 0
    source = None
    if touched or record_changes or change_certificate or change_path:
        project_id = entity.id if entity_type == 'project' else entity.parent_project_id
        db.query(TranslationProject).filter_by(id=project_id).populate_existing().with_for_update().first()
        if entity_type == 'suborder':
            db.query(TranslationSubOrder).filter_by(id=entity_id).populate_existing().with_for_update().first()
        if touched:
            import translation_price_review as review_rates
            prior_rates = review_rates.snapshot(db, project_id)
        if entity_type == 'suborder' and 'expected_path' in payload.model_fields_set and (entity.network_file_path or '').strip() != payload.expected_path:
            raise HTTPException(409, '子订单原文路径已变更，请重新提取')
        if entity_type == 'project' and 'expected_path' in payload.model_fields_set:
            from models import ProjectFile
            source = db.query(ProjectFile).filter_by(translation_project_id=entity.id).populate_existing().with_for_update().first()
            path = (source.storage_path if source else None) or entity.network_file_path or ''
            if path.strip() != payload.expected_path:
                raise HTTPException(409, '母订单原文路径已变更，请重新提取')
        before = _metric_values(_entity_metric_rows(db,entity_type,entity_id))
        for cell in entity_changes:
            if 'expected_value' in cell.model_fields_set and before.get((cell.dimension, cell.metric_type)) != cell.expected_value:
                raise HTTPException(409, '工作量已被修改，请重新提取后核对')
        from translation_page_split import active_role
        split_role = active_role(db, entity)
        split_certificate = bool(split_role and change_certificate and not payload.changes and not change_path)
        if split_role and not split_certificate and (change_path or change_certificate or any(before.get((c.dimension, c.metric_type)) != c.value for c in entity_changes)):
            raise HTTPException(409, '按页分配的工作量由系统维护，请先在原文件的“逐页字数”中撤销拆页。')
    if touched:
        values={dimension:{} for dimension in touched}
        for (dimension,metric),value in before.items():
            if dimension in touched:values[dimension][metric]=value
        for change in payload.changes:
            if change.scope=='entity' and change.dimension in touched:values[change.dimension][change.metric_type]=change.value
        for dimension, items in values.items():
            validate_word_count_region(dimension, items)
    allowed_arrangements = {
        row.id for row in _arrangements_for_entity(db, entity_type, entity, dispatch_id)
    }
    try:
        if change_path:
            file, synced_count = _sync_count_source(db, entity_type, entity, source, payload.source_path, updated_by)
        if split_certificate:
            from translation_page_certificates import update_review
            update_review(db, entity, project_id, payload, updated_by)
        elif change_certificate:
            from models import ProjectFile, Client
            client = db.query(Client).join(TranslationProject, TranslationProject.client_id == Client.id).filter(TranslationProject.id == project_id).first()
            if not client or client.client_short_name.strip() != '凯琛留学教育':
                raise HTTPException(409, '该客户不适用证件分类')
            if entity_type == 'project':
                from project_bank_variant import load_variants, save_variant
                if not change_path:
                    file = db.query(ProjectFile).filter_by(translation_project_id=project_id).with_for_update().first()
                previous_file = source if change_path else file
                if not payload.certificate or (previous_file.id if previous_file else None) != payload.project_file_id:
                    raise HTTPException(409, '项目文件已变更，请重新提取')
                from translation_certificate_rates import legacy_project_category
                previous = (file.file_type_secondary or None) if file else legacy_project_category(entity.file_type_secondary)
                if not file:
                    from schemas import ProjectFileCreate
                    if not entity.network_file_path:
                        raise HTTPException(409, '请先登记母订单原文路径')
                    try:
                        values = ProjectFileCreate(translation_project_id=entity.id, storage_path=entity.network_file_path,
                            file_name=entity.source_file_name or entity.project_name, uploaded_by=updated_by)
                    except ValueError as exc:
                        raise HTTPException(409, '请先核对母订单原文路径') from exc
                    file = ProjectFile(**values.model_dump(exclude={'bank_variant', 'certificate'}))
                    db.add(file)
                if file.file_type not in (None, '', '证件类'):
                    raise HTTPException(409, '原文件一级类型不是证件类，请先核对')
                if 'expected_category' in payload.model_fields_set and previous != payload.expected_category:
                    raise HTTPException(409, '文件类型二级已变更，请重新提取')
                if 'expected_variant' in payload.model_fields_set:
                    variant = load_variants(db, [project_id]).get(project_id) if previous == '银行流水' else None
                    if variant != payload.expected_variant:
                        raise HTTPException(409, '银行流水版本已变更，请刷新后重试')
                file.file_type = '证件类'
                file.file_type_secondary = payload.certificate.category
                from translation_certificate_review import save_project_review
                save_project_review(db, entity, file, payload.certificate, updated_by, payload.expected_review_reasons)
                if previous == '银行流水' or payload.certificate.variant:
                    save_variant(db, project_id, payload.certificate.variant)
            else:
                from translation_order_inheritance import TranslationOrderInheritance, prepare
                record = db.get(TranslationOrderInheritance, entity_id)
                if not record:
                    record = prepare(db, project_id)[2][entity_id]
                overrides = dict(record.overrides or {})
                previous = (overrides.get('certificate') or {}).get('category')
                if 'expected_category' in payload.model_fields_set and previous != payload.expected_category:
                    raise HTTPException(409, '文件类型二级已变更，请重新提取')
                if ('expected_variant' in payload.model_fields_set
                        and (overrides.get('certificate') or {}).get('variant') != payload.expected_variant):
                    raise HTTPException(409, '银行流水版本已变更，请刷新后重试')
                if payload.certificate:
                    from translation_certificate_review import save_certificate
                    overrides['certificate'] = save_certificate(
                        db, 'suborder', entity, payload.certificate.model_dump(), overrides.get('certificate'), updated_by,
                        payload.expected_review_reasons,
                    )
                else:
                    overrides.pop('certificate', None)
                record.overrides = overrides
        if entity_changes:
            from translation_entry_deadlines import project_status
            project_status(db, entity.id if entity_type == 'project' else entity.parent_project_id)
        for change in payload.changes:
            if change.scope == "translator" and change.arrangement_id not in allowed_arrangements:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="译员安排不属于当前项目或批次")
            owner_filters = _owner_filters(
                entity_type,
                entity_id,
                change.arrangement_id if change.scope == "translator" else None,
            )
            _apply_cell(
                db,
                owner_filters=owner_filters,
                dimension=change.dimension,
                metric_type=change.metric_type,
                value=change.value,
                updated_by=updated_by,
            )
        if record_changes:
            db.flush()
            _record_word_count_changes(db, entity_type, entity, before, updated_by)
        if touched:
            review_rates.rematch(db, project_id, prior_rates, updated_by)
        if payload.certificate and payload.certificate.identity_split:
            from translation_identity_split import apply_splits
            apply_splits(db, db.get(TranslationProject, project_id), [(entity, payload.certificate)], updated_by)
        db.commit()
    except Exception:
        db.rollback()
        raise
    result = get_word_count_matrix(db, entity_type, entity_id, dispatch_id)
    if change_path:
        result['source_path'] = file.storage_path if entity_type == 'project' else entity.network_file_path
        result['synced_suborder_count'] = synced_count
    if not split_certificate and (change_certificate or change_path) and entity_type == 'project':
        result['project_file_id'] = file.id
    return result


def folder_summary_changes(db, entity_type, entity_id, *, pages_only=False, confirmed=None, actor_id=None):
    """预览或确认文件夹统计。逐级使用完整的文件数据，忽略中间层旧合计。"""
    from translation_certificate_rates import certificate_summary
    from translation_page_service import file_name
    from translation_entry_deadlines import project_status

    entity = _load_entity(db, entity_type, entity_id)
    project_id = entity.id if entity_type == 'project' else entity.parent_project_id
    query = db.query(TranslationProject).filter_by(id=project_id)
    if confirmed is not None:
        query = query.populate_existing().with_for_update()
    project = query.one()
    owners = attach_entity_matrices(db, [project])
    children = {}
    numbers = {node.sub_order_no for node in owners.values() if node is not project}
    for node in owners.values():
        if node is not project:
            parent = node.sub_order_no.rsplit('.', 1)[0]
            if parent != project.order_no and parent not in numbers:
                raise HTTPException(409, '订单层级不完整，无法安全汇总，请核对上级订单')
            children.setdefault(parent, []).append(node)
    keys = ('documents', 'pages') if pages_only else (
        'documents', 'pages', 'words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words')
    changes = []
    target = project.order_no if entity_type == 'project' else entity.sub_order_no

    def visit(node):
        number = project.order_no if node is project else node.sub_order_no
        direct = children.get(number, [])
        current = node.word_count_matrix['company']
        # 拆页、按语向拆单等仍以原文件为单位，不把同一份原文重复累计。
        if getattr(node, 'page_split', None):
            return {}
        if not certificate_summary(file_name(node), len(direct)):
            return current
        if (getattr(node, 'simple_requirement_word_count_matrix', None)
                or any(child.network_file_path == '同上一级订单' for child in direct)):
            return {}
        parts = [visit(child) for child in sorted(direct, key=lambda child: child.sub_order_no)]
        totals = {key: sum(part[key] for part in parts) for key in keys
                  if all(part.get(key) is not None for part in parts)}
        if number == target or target.startswith(number + '.') or number.startswith(target + '.'):
            cells = [{'metric': key, 'before': current[key], 'after': value}
                     for key, value in totals.items() if current[key] != value]
            if cells:
                changes.append(dict(id=str(node.id), type='project' if node is project else 'suborder',
                                    number=number, cells=cells))
        return totals

    visit(project)
    if confirmed is None:
        return changes
    if not changes or confirmed != changes:
        raise HTTPException(409, '上级或下级工作量已变化，请重新核对汇总差异')
    try:
        project_status(db, project_id)
        for change in changes:
            node = owners[UUID(change['id'])]
            kind = change['type']
            before = _metric_values(_entity_metric_rows(db, kind, node.id))
            for cell in change['cells']:
                _apply_cell(db, owner_filters=_owner_filters(kind, node.id), dimension='company',
                            metric_type=cell['metric'], value=cell['after'], updated_by=actor_id)
            db.flush()
            _record_word_count_changes(db, kind, node, before, actor_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return changes


def validate_matrix_regions(matrix):
    for dimension in ('company', 'customer'):
        validate_word_count_region(dimension, getattr(matrix, dimension).model_dump())


def save_created_entity_matrix(
    db: Session,
    entity_type: str,
    entity_id: UUID,
    matrix: Optional[WordCountCreateMatrix],
    *,
    updated_by: Optional[UUID],
    new_batch: bool = False,
) -> None:
    if matrix is None:
        return
    validate_matrix_regions(matrix)
    for dimension in ENTITY_DIMENSIONS:
        values = getattr(matrix, dimension)
        for metric_type, value in values.model_dump().items():
            if value is None:
                continue
            if new_batch and dimension != 'preliminary' and metric_type not in {'minutes', 'hours'}:
                # 新建子单没有历史单元格，仍沿用矩阵校验和特殊口径存储。
                from annotation_progress_time import business_now
                created = business_now().replace(tzinfo=None)
                db.add(WordCountMetric(id=uuid4(), created_at=created, updated_at=created,
                       **_owner_filters(entity_type, entity_id),
                       dimension=dimension, metric_type=metric_type, count_value=value, updated_by=updated_by))
                continue
            _apply_cell(
                db,
                owner_filters=_owner_filters(entity_type, entity_id),
                dimension=dimension,
                metric_type=metric_type,
                value=value,
                updated_by=updated_by,
            )


def replace_entity_matrix(
    db: Session,
    entity_type: str,
    entity_id: UUID,
    matrix: WordCountCreateMatrix,
    *,
    updated_by: Optional[UUID],
) -> None:
    """在调用方事务内用完整矩阵替换项目或子订单字数。"""
    entity = _load_entity(db, entity_type, entity_id)
    validate_matrix_regions(matrix)
    from translation_page_split import active_role
    if active_role(db, entity):
        existing = _metric_values(_entity_metric_rows(db, entity_type, entity_id))
        for dimension in ENTITY_DIMENSIONS:
            for metric, value in getattr(matrix, dimension).model_dump().items():
                if value != existing.get((dimension, metric)):
                    raise HTTPException(409, '该文件已按页分配工作量，请刷新或先撤销拆页。')
        return
    for dimension in ENTITY_DIMENSIONS:
        values = getattr(matrix, dimension)
        for metric_type, value in values.model_dump().items():
            _apply_cell(
                db,
                owner_filters=_owner_filters(entity_type, entity_id),
                dimension=dimension,
                metric_type=metric_type,
                value=value,
                updated_by=updated_by,
            )


def replace_arrangement_values(
    db: Session,
    arrangement_id: UUID,
    dimension: str,
    values,
    *,
    updated_by: Optional[UUID] = None,
) -> None:
    """用完整的四口径对象替换某位译员的预定或实际矩阵。"""
    if dimension not in {"planned", "actual"}:
        raise ValueError("译员字数维度无效")
    value_map = values.model_dump() if hasattr(values, "model_dump") else dict(values or {})
    for metric_type in METRIC_TYPES:
        _apply_cell(
            db,
            owner_filters={
                "project_id": None,
                "sub_order_id": None,
                "arrangement_id": arrangement_id,
            },
            dimension=dimension,
            metric_type=metric_type,
            value=value_map.get(metric_type),
            updated_by=updated_by,
        )


def attach_arrangement_matrices(db: Session, arrangements: list[ManuscriptArrangement]) -> None:
    """批量把预定/实际矩阵挂载到 ORM 对象，供响应 Schema 序列化。"""
    if not arrangements:
        return
    by_id = {row.id: row for row in arrangements}
    for row in arrangements:
        row.planned = _empty_values()
        row.actual = _empty_values()
    metrics = db.query(WordCountMetric).filter(WordCountMetric.arrangement_id.in_(by_id)).all()+duration.rows(db,arrangement_ids=by_id)
    for metric in metrics:
        row = by_id.get(metric.arrangement_id)
        if row is not None and metric.dimension in {"planned", "actual"}:
            getattr(row, metric.dimension)[metric.metric_type] = float(metric.count_value) if metric.metric_type in {'minutes','hours'} else metric.count_value


def entity_matrix_values(db: Session, entity_type: str, entity_id: UUID) -> dict:
    return hierarchy_matrix(db, entity_type, _load_entity(db, entity_type, entity_id)).word_count_matrix
