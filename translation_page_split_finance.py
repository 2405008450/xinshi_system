"""拆页文件按剩余工作量独立计价。与拆页记录同一事务保存和回退收费快照。"""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm.attributes import set_committed_value

from annotation_progress_time import business_now
from chat_metadata_cache import cached_has_table
from models import FinanceRecord, TranslationSubOrderChargeItem as Charge
import customer_translation_rates as rates
import pricing_scope_metadata as scopes
import translation_document_requirements as documents
import translation_quantity_basis as basis


def role(value):
    split = value.get('page_split') if isinstance(value, dict) else getattr(value, 'page_split', None)
    return (split or {}).get('role')


def billable_children(children):
    """汇总只向上穿透拆页文件一层，不影响普通文件夹、方向子单或其他汇总节点。"""
    for child in children:
        yield child
        if role(child) == 'source':
            yield from child['children']


def certificate_preview(db, root, owner, items):
    """按与财务表相同的客户价目和口径预览。仅计算本次页组，不写收费记录。"""
    from models import Client
    import translation_certificate_rates as certificates
    from translation_customer_finance import fill_certificate_price, statement_client_id
    from translation_service_content import project_subtypes

    def notes(message):
        return [dict(prices=[], price_note=message) for _ in items]

    if not items:
        return []
    client_id = statement_client_id(root)
    client = db.get(Client, client_id) if client_id else None
    catalog = certificates.catalog(db, client) if client else None
    if not catalog:
        return notes('未找到客户证件价目')
    doc = db.get(documents.TranslationProjectDocuments, root.id) if documents.ready(db) else None
    data = (doc.quotation_data or {}) if doc else {}
    key = str(owner.id)
    if key in data.get('_cleared_price_orders', []):
        return notes('原单已手动清空单价，拆页后仍留空')
    if (data.get('_order_pricing_modes', {}).get(key) == 'fixed'
            or key in data.get('_order_total_adjustments', {})
            or any(row.pricing_mode == 'fixed' or any(getattr(row, field) is not None for field in _AMOUNTS)
                   for row in owner.customer_charge_items)):
        return notes('原单有固定收费或调整金额，沿用原拆页分摊规则')
    if owner is not root and not hasattr(owner, 'service_content'):
        from translation_order_inheritance import attach
        attach(db, sub_orders=[owner])
    direction = owner.language_pair or root.language_pair
    saved = rates.order_rates(db, owner, direction)
    subtypes = project_subtypes(getattr(owner, 'service_content', None) or root.service_content)
    result = []
    for item in items:
        matrix = item['word_count_matrix']
        node = dict(client_short_name=certificates.CLIENT, language_pair=direction, project_subtypes=subtypes,
                    certificate=item.get('certificate'), word_count_matrix=matrix)
        prices = deepcopy(saved)
        if prices:
            if not all(fill_certificate_price(catalog, node, price) for price in prices):
                result.append(dict(prices=[], price_note='保留原单已保存的单价和统计口径'))
                continue
        else:
            prices = certificates.automatic_prices(catalog, node)
        preview = dict(prices=[])
        if not prices:
            preview['price_note'] = '未匹配证件单价，请核对翻译方向、项目子类型和我司工作量'
        for price in prices:
            count, _, metric, error = basis.resolve(matrix, price['metric'])
            quantity = Decimal(str(count)) / Decimal(price['unit_size']) if count is not None else None
            unit = {'pages': '页', 'documents': '份', 'characters_no_spaces': '千字符'}[metric]
            unit_price = str(price['amount']) if price['amount'] is not None else None
            amount = None
            if unit_price is None:
                preview['price_note'] = '银行流水需选择版本'
            elif error:
                preview['price_note'] = error
            else:
                amount = str((quantity * Decimal(unit_price)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
            preview['prices'].append(dict(project_subtype=price['project_subtype'], unit_price=unit_price, unit=unit,
                                          quantity=format(quantity, 'f') if quantity is not None else None, amount=amount))
        result.append(preview)
    return result


def finish_source(node):
    # 母订单本身是文件时，支付、发票及项目统计仍取整个项目金额；文件行只显示自身金额。
    from translation_price_rollup import sum_child_amounts
    fields = ('totals', 'adjusted_totals', 'totals_excl_tax', 'totals_incl_tax', 'calculated_totals_excl_tax',
              'calculated_totals_incl_tax', 'adjusted_totals_excl_tax', 'adjusted_totals_incl_tax', 'billing_totals')
    own = node['page_split_own'] = {key: node[key] for key in (*fields, 'incomplete') if key in node}
    if node['id'] != node['root_id']:
        return
    parts = [own, *node['children']]
    for key in fields:
        if key in own:
            node[key] = sum_child_amounts(parts, key)
    node['incomplete'] = any(part['incomplete'] for part in parts)


def check_page_split_finance(db, project, owner):
    """直接核对当前锁定项目的业务单据，避免使用可能滞后的列表缓存。"""
    from customer_statement_workspace import StatementWorkspace
    from invoice_workflow import InvoiceRequest
    from translation_payment_confirmation import TranslationPaymentConfirmation
    uid = str(project.id)
    if cached_has_table(db, StatementWorkspace.__tablename__):
        matches = db.query(StatementWorkspace.payload['boards'], StatementWorkspace.payload['tasks']).filter(
            cast(StatementWorkspace.payload['tasks'], String).contains(uid))
        for boards, tasks in matches:
            active = {row['id'] for row in boards or [] if row.get('status') != 'void'}
            if any(task.get('board_id') in active and any(line.get('root_id') == uid for line in task.get('rows', []))
                   for task in (tasks or {}).values()):
                raise HTTPException(409, '项目已加入有效对账单，请先核对并移出对账单，再拆页或撤销拆页。')
    record = db.query(FinanceRecord.id).filter(FinanceRecord.project_id == project.id,
            FinanceRecord.invoice_status.notin_(['unissued', 'voided', 'red_credited'])).first()
    doc = db.get(documents.TranslationProjectDocuments, project.id) if documents.ready(db) else None
    data = (doc.quotation_data or {}) if doc else {}
    invoices = [data.get('_invoice') or {}, *(data.get('_special_settlement') or {}).values()]
    if record or any(item.get('invoice_status') not in (None, 'unissued', 'voided', 'red_credited') for item in invoices):
        raise HTTPException(409, '项目已有开票记录，请先核对发票结算，不能直接拆页或撤销拆页。')
    if cached_has_table(db, InvoiceRequest.__tablename__):
        requests = db.query(InvoiceRequest.project_id, InvoiceRequest.snapshot).filter(or_(
            InvoiceRequest.project_id == project.id, cast(InvoiceRequest.snapshot, String).contains(uid)))
        for anchor, req in requests:
            entries = req.get('projects') or [{'project_id':str(anchor)}]
            if any((item.get('root_id') or item['project_id']) == uid and item['project_id'] not in req.get('deliveries', {})
                   for item in entries):
                raise HTTPException(409, '项目有未完成的开票申请，请先处理申请，再拆页或撤销拆页。')
    if cached_has_table(db, TranslationPaymentConfirmation.__tablename__):
        paid = db.get(TranslationPaymentConfirmation, project.id)
        if paid and paid.is_paid and paid.payment_option == 'full':
            raise HTTPException(409, '项目已确认全款，请先核对收款结算，再拆页或撤销拆页。')
    number = getattr(owner, 'sub_order_no', project.order_no)
    fixed = {key for key, mode in data.get('_order_pricing_modes', {}).items() if mode == 'fixed'}
    if fixed and any(str(row.id) in fixed and number.startswith(getattr(row, 'sub_order_no', project.order_no) + '.')
                     for row in [project, *project.sub_orders]):
        raise HTTPException(409, '上级订单采用固定收费，请先切换为子订单汇总，才能对文件和拆页分别计价。')


def _allocate(value, weights, precision='.01'):
    """按本批拆页前实际剩余页数分配，分位尾差留在原单。全拆时原单严格为零。"""
    if value is None:
        return [None] * len(weights)
    amount = remaining = Decimal(str(value))
    total = sum(weights)
    allocated = []
    for index, count in enumerate(weights[1:], 1):
        share = (amount * count / total).quantize(Decimal(precision), rounding=ROUND_HALF_UP)
        if not weights[0] and index == len(weights)-1:
            share = remaining
        share = min(remaining, share)
        allocated.append(share)
        remaining -= share
    return [remaining, *allocated]


_AMOUNTS = ('total_excl_tax', 'total_incl_tax', 'amount_override')
_MAPS = ('_order_total_adjustments', '_additional_service_fees', '_order_statement_requirements',
         '_order_invoice_requirements', '_order_pricing_modes', '_special_settlement')


def _child_finance_digest(db, project, children):
    """按批次比较当前收费、附表及单据设置。按表批查，防止撤销时丢失后来录入的信息。"""
    import translation_billing_tax_mode as tax
    from translation_finance_notes import TranslationFinanceNote
    ids = [item.id for item in children]
    keys = {str(uid) for uid in ids}
    state = {}

    def collect(model, condition):
        if not cached_has_table(db, model.__tablename__):
            return []
        columns = [col for col in model.__table__.columns if col.name not in ('created_at','updated_at','updated_by')]
        query = select(*columns).where(condition).order_by(*model.__table__.primary_key.columns)
        items = [dict(row) for row in db.execute(query).mappings()]
        if items:
            state[model.__tablename__] = items
        return items

    charges = collect(Charge, Charge.sub_order_id.in_(ids))
    if charges:
        charge_ids = [row['id'] for row in charges]
        for model in (rates.TranslationChargeDirection, basis.TranslationChargeQuantityBasis):
            collect(model, model.charge_id.in_(charge_ids))
        scope = scopes.PricingScopeMetadata
        collect(scope, (scope.kind == 'translation_charge') & scope.entity_id.in_(charge_ids))
    collect(tax.TranslationBillingTaxMode, tax.TranslationBillingTaxMode.order_id.in_(ids))
    collect(TranslationFinanceNote, TranslationFinanceNote.sub_order_id.in_(ids))
    doc = db.get(documents.TranslationProjectDocuments, project.id) if documents.ready(db) else None
    data = (doc.quotation_data or {}) if doc else {}
    for field in _MAPS:
        entries = {key:val for key,val in (data.get(field) or {}).items() if key in keys}
        if entries:
            state[field] = entries
    state['cleared'] = sorted(keys.intersection(data.get('_cleared_price_orders', [])))
    return sha256(json.dumps(state,sort_keys=True,default=str).encode()).hexdigest()


def _settings(db, project, owner, children, weights, snapshot, undo, actor_id):
    doc = db.get(documents.TranslationProjectDocuments, project.id) if documents.ready(db) else None
    if not doc:
        return
    data = deepcopy(doc.quotation_data or {})
    source = str(owner.id)
    targets = [str(row.id) for row in children]
    for field in _MAPS:
        values = data.get(field) or {}
        if undo:
            for key in targets:
                values.pop(key, None)
            if field in snapshot:
                if values.get(source) != snapshot[field]['after']:
                    raise HTTPException(409, '拆页后原文件的金额或附加收费已修改，请先核对并恢复该笔调整。')
                values[source] = snapshot[field]['before']
        elif source in values and field != '_order_pricing_modes':
            original = deepcopy(values[source])
            for key in targets:
                values[key] = deepcopy(original)
                if field == '_special_settlement':
                    values[key] = {name: val for name, val in original.items()
                                   if name in ('tax_mode', 'statement_required', 'invoice_required')}
            if field == '_order_total_adjustments':
                for side in ('excl_tax', 'incl_tax'):
                    if original.get(side) is not None:
                        for key, share in zip([source, *targets], _allocate(original[side], weights)):
                            values[key][side] = format(share, '.2f')
            if field == '_additional_service_fees':
                for name, fee in original.items():
                    if fee and fee.get('quantity_mode') == 'manual' and fee.get('quantity_override') is not None:
                        for key, share in zip([source, *targets], _allocate(fee['quantity_override'], weights, '.0001')):
                            values[key][name]['quantity_override'] = format(share, '.4f')
            if values[source] != original:
                snapshot[field] = {'before':original, 'after':values[source]}
    cleared = set(data.get('_cleared_price_orders', []))
    if undo or source in cleared:
        if '_cleared_price_orders' in data:
            data['_cleared_price_orders'] = sorted(cleared.difference(targets) if undo else cleared.union(targets))
    if data != (doc.quotation_data or {}):
        doc.quotation_data = data
        doc.updated_by = actor_id
        doc.updated_at = business_now()
        for field in _MAPS[:-1]:
            setattr(project, field[1:], data.get(field, {}))
        project.cleared_price_orders = set(data.get('_cleared_price_orders', []))


def _copy_charges(db, owner, children, weights, snapshot):
    originals = list(owner.customer_charge_items)
    ids = [row.id for row in originals]
    directions = rates.metadata(db, ids) if ids else {}
    modes = basis.metadata(db, ids) if ids else {}
    metadata = scopes.read_many(db, 'translation_charge', ids)
    moment = business_now().replace(tzinfo=None)
    extra = []
    for original in originals:
        shares = {key:_allocate(getattr(original, key), weights) for key in _AMOUNTS}
        if any(values[0] != getattr(original, key) for key, values in shares.items()):
            snapshot['charges'][str(original.id)] = {
                key:[str(getattr(original, key)), str(values[0])] for key, values in shares.items()
                if values[0] != getattr(original, key)}
            for key, values in shares.items():
                setattr(original, key, values[0])
            original.updated_at = moment
        pricing = {key:getattr(original, key) for key in ('sequence_no', 'item_name', 'pricing_mode', 'metric_type',
                   'unit_size', 'unit_price', 'unit_price_excl_tax', 'unit_price_incl_tax', 'currency', 'billing_month')}
        for index, child in enumerate(children, 1):
            uid = uuid4()
            db.add(Charge(id=uid, sub_order_id=child.id, created_at=moment, updated_at=moment, **pricing,
                          **{key:values[index] for key, values in shares.items()}))
            if direction := directions.get(original.id):
                extra.append(rates.TranslationChargeDirection(charge_id=uid, language_pair=direction.language_pair,
                    reference_id=direction.reference_id, reference_revision=direction.reference_revision))
            if mode := modes.get(original.id):
                extra.append(basis.TranslationChargeQuantityBasis(charge_id=uid, mode=mode))
            if info := metadata.get(original.id):
                extra.append(scopes.PricingScopeMetadata(kind='translation_charge', entity_id=uid, payload=deepcopy(info)))
    if originals:
        db.flush()
        db.add_all(extra)
        for child in children:
            db.expire(child, ['customer_charge_items'])


def _clear_children(db, children):
    import translation_billing_tax_mode as tax
    from translation_finance_notes import TranslationFinanceNote
    child_ids = [row.id for row in children]
    query = db.query(Charge).filter(Charge.sub_order_id.in_(child_ids))
    ids = [uid for uid, in query.with_entities(Charge.id)]
    if ids:
        for model in (rates.TranslationChargeDirection, basis.TranslationChargeQuantityBasis):
            if cached_has_table(db, model.__tablename__):
                db.query(model).filter(model.charge_id.in_(ids)).delete(synchronize_session=False)
        if scopes.ready(db):
            db.query(scopes.PricingScopeMetadata).filter_by(kind='translation_charge').filter(
                scopes.PricingScopeMetadata.entity_id.in_(ids)).delete(synchronize_session=False)
        query.delete(synchronize_session='fetch')
        for child in children:
            set_committed_value(child, 'customer_charge_items', [])
    if tax.ready(db):
        db.query(tax.TranslationBillingTaxMode).filter(tax.TranslationBillingTaxMode.order_id.in_(child_ids)).delete(synchronize_session=False)
    if cached_has_table(db, TranslationFinanceNote.__tablename__):
        db.query(TranslationFinanceNote).filter(TranslationFinanceNote.sub_order_id.in_(child_ids)).delete(synchronize_session=False)


def after_page_split(db, project, owner, children, undo=False, snapshot=None, actor_id=None):
    import translation_billing_tax_mode as tax
    if undo:
        snapshot = snapshot or {}
        if snapshot.get('children') != _child_finance_digest(db, project, children):
            raise HTTPException(409, '拆页子订单的收费或财务资料已变动，撤销会丢失这些内容，请先核对并恢复。')
        charges = {str(row.id):row for row in owner.customer_charge_items}
        for uid, fields in snapshot.get('charges', {}).items():
            row = charges.get(uid)
            for key, (before, after) in fields.items():
                if row is None or getattr(row, key) != Decimal(after):
                    raise HTTPException(409, '拆页后原文件的收费金额已修改，无法安全恢复原价，请先核对。')
                setattr(row, key, Decimal(before))
            row.updated_at = business_now().replace(tzinfo=None)
        _settings(db, project, owner, children, None, snapshot, True, actor_id)
        _clear_children(db, children)
    else:
        snapshot = {'charges':{}}
        weights = [len(item.page_split['pages']) for item in [owner, *children]]
        _copy_charges(db, owner, children, weights, snapshot)
        _settings(db, project, owner, children, weights, snapshot, False, actor_id)
        if tax.ready(db) and (mode := db.get(tax.TranslationBillingTaxMode, owner.id)):
            db.add_all([tax.TranslationBillingTaxMode(order_id=child.id, project_id=project.id, mode=mode.mode,
                        updated_by=actor_id or mode.updated_by, updated_at=business_now()) for child in children])
    db.flush()
    if not undo:
        snapshot['children'] = _child_finance_digest(db, project, children)
    rates.invalidate_metadata(db)
    basis.invalidate(db)
    project.__dict__.pop('_certificate_price_context', None)
    db.info.pop('translation_billing_tax_modes', None)
    db.info.pop('translation_monthly_tax_modes', None)
    return snapshot
