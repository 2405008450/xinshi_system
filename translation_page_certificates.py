"""拆页证件按本次实际分组判断，原单只保留尚未分配的页。"""
from copy import deepcopy
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field

from models import Client, TranslationProject
from translation_certificate_review import save_certificate
from translation_certificates import Certificate, classify_pages, clean_page_features, household_certificate
from translation_order_inheritance import TranslationOrderInheritance
from translation_page_split import TranslationPageSplit, ready


class SplitCertificate(Certificate):
    documents: int = Field(ge=1, le=99999999, strict=True)


def root_categories(db, project_ids):
    """原文件属性保留供撤销使用，拆页期间母单按最近一批的剩余页计价。"""
    if not project_ids or not ready(db):
        return {}
    model = TranslationPageSplit
    rows = db.query(model.project_id, model.batches).filter(
        model.source_id == model.project_id, model.project_id.in_(project_ids))
    return {key: batches[-1]['remaining_certificate'] for key, batches in rows
            if batches and 'remaining_certificate' in batches[-1]}


def is_certificate_client(db, root):
    from translation_certificate_rates import CLIENT
    from translation_customer_finance import statement_client_id
    client_id = statement_client_id(root)
    client = db.get(Client, client_id) if client_id else None
    return bool(client and (client.client_short_name or '').strip() == CLIENT)


def unavailable(record, enabled):
    if not record or not record.batches:
        return ''
    if enabled != ('remaining_certificate' in record.batches[-1]) or (
            enabled and any(clean_page_features(row.get('certificate_features')) is None
                            for row in record.page_counts)):
        return '原拆页记录与当前客户的证件识别要求不符，请在原单撤销拆页后重新读取原文'
    return ''


def grouped_certificates(name, pages, groups, matrices, supplied):
    """只接收用户可调整的项，页码、触发原因、字符数均由服务端重新计算。"""
    if supplied is not None and len(supplied) != len(groups):
        raise HTTPException(422, '证件数量与本次分组及剩余页不一致，请重新核对')
    items = []
    for index, (group, matrix) in enumerate(zip(groups, matrices, strict=True)):
        selected = [pages[n] for n in group]
        value = classify_pages(name, selected)
        heads = sum(row['certificate_features'].get('household_head_count', 0) for row in selected)
        household = household_certificate(len(group), heads)
        if supplied is not None:
            edit = supplied[index]
            if edit.category == '户口簿':
                adjusted = household_certificate(len(group), heads, documents=edit.documents)
                if value['category'] != edit.category:
                    value = adjusted
                elif adjusted['review']:
                    value['review_reasons'] = list(dict.fromkeys([
                        *value.get('review_reasons', []), *adjusted['review_reasons']]))
                    value['review'] = True
            if edit.review_confirmed and value['review']:
                value.update(review=False, review_confirmed=True,
                             review_confirmation_id=edit.review_confirmation_id)
            elif edit.category != value['category']:
                value = dict(review=False)
            value.update(category=edit.category, documents=edit.documents)
            if edit.variant:
                value['variant'] = edit.variant
        matrix['company']['documents'] = value['documents']
        items.append(dict(pages=group, certificate=value, household_certificate=household,
                          word_count_matrix=matrix))
    return items


def save_group(db, order, item, actor, *, project=False):
    value = dict(item['certificate'])
    value.pop('documents')
    order.certificate = save_certificate(db, 'project' if project else 'suborder',
                                         order, value, actor_id=actor)
    return order.certificate


def save_remaining(db, root, owner, batch, item, actor):
    certificate = save_group(db, owner, item, actor, project=root is owner) if item else None
    batch['remaining_certificate'] = certificate
    if owner is root:
        return
    state = db.get(TranslationOrderInheritance, owner.id)
    if state is None:
        from translation_order_inheritance import prepare
        state = prepare(db, root.id)[2][owner.id]
    overrides = dict(state.overrides or {})
    batch['certificate_before'] = overrides.pop('certificate', None)
    if certificate:
        overrides['certificate'] = certificate
    state.overrides = overrides
    owner.certificate = certificate


def restore_remaining(db, owner, batch):
    if 'certificate_before' not in batch:
        return
    state = db.get(TranslationOrderInheritance, owner.id)
    overrides = dict(state.overrides or {}) if state else {}
    if not state or overrides.pop('certificate', None) != batch['remaining_certificate']:
        raise HTTPException(409, '原单证件信息已变化，撤销会覆盖手工数据，请先核对')
    if batch['certificate_before']:
        overrides['certificate'] = batch['certificate_before']
    state.overrides = overrides
    owner.certificate = batch['certificate_before']


def update_review(db, entity, project_id, payload, actor):
    """已锁定的页组仅可补选流水版本、核实；不改页码、分类、工作量或整份原文件。"""
    from translation_page_split_finance import check_page_split_finance

    project = db.get(TranslationProject, project_id)
    edit = payload.certificate
    if not edit or not is_certificate_client(db, project):
        raise HTTPException(409, '请在原文件的“逐页字数”中撤销拆页后调整分类')
    for record in db.query(TranslationPageSplit).filter_by(project_id=project_id).populate_existing():
        batches = deepcopy(record.batches)
        if not batches:
            continue
        if record.source_id == entity.id:
            target, key = batches[-1], 'remaining_certificate'
        else:
            target = next((child for batch in batches for child in batch['children']
                           if child['id'] == str(entity.id)), None)
            if target is None:
                continue
            key = 'certificate'
        previous = target.get(key)
        if not previous or edit.category != previous.get('category'):
            raise HTTPException(409, '拆页后的文件类型已锁定，请先撤销拆页再修改类型')
        if (payload.expected_category != previous['category']
                or payload.expected_variant != previous.get('variant')
                or (edit.review_confirmed and not previous.get('review'))):
            raise HTTPException(409, '拆页证件信息已变化，请刷新核对')
        incoming = dict(previous)
        if previous.get('variant') != edit.variant:
            check_page_split_finance(db, project, entity)
            incoming.pop('variant', None)
            if edit.variant:
                incoming['variant'] = edit.variant
        if edit.review_confirmed:
            incoming.update(review=False, review_confirmed=True, review_confirmation_id=edit.review_confirmation_id)
        kind = 'project' if entity.id == project_id else 'suborder'
        value = save_certificate(db, kind, entity, incoming, previous, actor, payload.expected_review_reasons)
        if kind == 'suborder':
            state = db.get(TranslationOrderInheritance, entity.id)
            if not state or (state.overrides or {}).get('certificate') != previous:
                raise HTTPException(409, '子订单证件信息与拆页记录不一致，请先核对')
            state.overrides = dict(state.overrides, certificate=value)
        target[key] = value
        record.batches = batches
        record.revision = uuid4()
        entity.certificate = value
        project.__dict__.pop('_certificate_price_context', None)
        return
    raise HTTPException(409, '拆页记录已变化，请刷新核对')
