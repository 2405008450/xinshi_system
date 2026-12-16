"""笔译母订单的手选结算信息，以及客户共用设置与原笔译偏好的映射。"""
from fastapi import HTTPException
from sqlalchemy import func, inspect

from annotation_progress_time import business_now
from models import Client, SubClient, TranslationProject
from translation_billing_tax_mode import TranslationBillingTaxMode
from translation_document_requirements import TranslationProjectDocuments


CHOICES = '_project_settlement_choices'
BOOLEAN_FIELDS = ('quotation_required', 'statement_required', 'invoice_required')
METHODS = ('individual', 'monthly', 'special', 'sub_client')
SUBJECTS = ('guangzhou', 'shenzhen', 'shanghai')
TAX_MODES = ('excl_tax', 'incl_tax')


def record_project_choices(db, by_project, actor_id):
    """只记录发起变更项目的选择。被批量套用的字段用 None 标明，避免旧值回推。

    单据保存和客户默认值同步共用同一个事务。同步会移除生效字段，手选记录单独保留。
    """
    if not by_project:
        return
    model = TranslationProjectDocuments
    documents = {row.project_id: row for row in db.new if isinstance(row, model)}
    missing = by_project.keys() - documents.keys()
    if missing:
        documents.update((row.project_id, row) for row in db.query(model).filter(model.project_id.in_(missing)))
    for project_id, changes in by_project.items():
        row = documents.get(project_id)
        if row is None:
            row = model(project_id=project_id, quotation_revision=0)
            db.add(row)
        data = row.quotation_data or {}
        choices = {**(data.get(CHOICES) or {}), **changes}
        if choices != data.get(CHOICES):
            row.quotation_data = {**data, CHOICES: choices}
            row.updated_by = actor_id
            row.updated_at = business_now()


def _selected(row):
    # 旧项目只看明确保存的字段，不用客户默认值、自动分组、应开票判断或金额推导。
    selected = {
        'payment_method': row.method,
        'statement_required': row.statement_required,
        'quotation_required': row.quotation if row.quotation is not None else (True if row.quotation_required else None),
        'invoice_required': row.invoice,
        'tax_mode': row.tax_mode,
        **(row.choices or {}),
    }
    if selected.get('payment_method') == 'statement':
        selected['payment_method'] = 'monthly'
    if row.method == 'special':
        special = (row.special or {}).get(str(row.id), {})
        for key in ('invoice_required', 'statement_required', 'tax_mode'):
            if key in special:
                selected[key] = special[key]
    result = {key: selected[key] for key in BOOLEAN_FIELDS if isinstance(selected.get(key), bool)}
    for key, options in (('payment_method', METHODS), ('statement_subject_key', SUBJECTS), ('tax_mode', TAX_MODES)):
        if selected.get(key) in options:
            result[key] = selected[key]
    return result


def translation_rows(db, client_id):
    """每个在册母项目至多一票。独立结算的子客户、已转标注及未手选的项目不计。"""
    from sub_client_finance import period_party
    from translation_customer_finance import order_billing_month, settlement_period_numbers

    project, documents, tax = TranslationProject, TranslationProjectDocuments, TranslationBillingTaxMode
    if db.get_bind().dialect.name == 'sqlite':
        tables = set(inspect(db.connection()).get_table_names())
        if any(model.__tablename__ not in tables for model in (project, SubClient, documents, tax)):
            return
    data = documents.quotation_data
    rows = db.query(
        project.id, project.created_at, project.order_no, project.sub_client_id, project.quotation_required,
        documents.statement_required, data['_payment_method'].label('method'),
        data['_quotation_required'].as_boolean().label('quotation'),
        data['_invoice_required'].as_boolean().label('invoice'),
        data['_billing_period'].label('period'), data['_special_settlement'].label('special'),
        data[CHOICES].label('choices'), tax.mode.label('tax_mode'),
    ).outerjoin(SubClient, SubClient.id == project.sub_client_id).outerjoin(
        documents, documents.project_id == project.id,
    ).outerjoin(tax, tax.order_id == project.id).filter(
        func.coalesce(project.client_id, SubClient.parent_client_id) == client_id,
        project.annotation_migrated_at.is_(None),
    ).all()
    months = {row.id: (row.period or {}).get('month') or order_billing_month(row.order_no)
              for row in rows if row.sub_client_id}
    periods = settlement_period_numbers(db, [
        (row.id, client_id, months[row.id], row.period or {}) for row in rows if row.sub_client_id
    ])
    workspace = db.info.get('settlement_workspace_payloads', {}).get(client_id)
    for row in rows:
        if row.sub_client_id and period_party(workspace, row.sub_client_id, months[row.id], periods.get(row.id)) != 'client':
            continue
        selected = _selected(row)
        if selected:
            yield row.created_at, row.order_no, selected


def _preferences_ready(db):
    from customer_statements import CustomerStatementPreference, CustomerStatementDefault, CustomerTranslationFinanceDefault

    key = 'translation_settlement_preferences_ready'
    if key not in db.info:
        inspector = inspect(db.connection())
        db.info[key] = all(inspector.has_table(model.__tablename__) for model in (
            Client, CustomerStatementPreference, CustomerStatementDefault, CustomerTranslationFinanceDefault,
        ))
    return db.info[key]


def read_translation_choices(db, client_id):
    from customer_statements import client_preference

    if not _preferences_ready(db):
        return {}
    values = client_preference(db, client_id)
    return {
        'revision': values['revision'],
        'payment_method': 'monthly' if values['payment_method'] == 'statement' else values['payment_method'],
        'statement_subject_key': values['statement_subject_key'],
        'statement_required': {'required': True, 'not_required': False}.get(values['statement_default']),
        'invoice_required': values['invoice_required'],
        'quotation_required': values['quotation_required'],
        'tax_mode': ('incl_tax' if values['tax_included'] else 'excl_tax') if values['revision'] else None,
    }


def apply_translation_choices(db, user, client_id, changes, *, revision=None):
    """只更新笔译客户默认值，不重置项目手选。主体联动、共用三态值和事务由调用方处理。"""
    from customer_statements import (
        CustomerStatementPreference, client_preference, record_document_defaults,
        set_customer_statement_default, write_finance_defaults,
    )

    if not _preferences_ready(db):
        raise HTTPException(503, '客户笔译财务设置尚未初始化')
    if not db.query(Client.id).filter_by(id=client_id).with_for_update().first():
        raise HTTPException(404, '客户不存在')
    row = db.query(CustomerStatementPreference).filter_by(client_id=client_id).with_for_update().populate_existing().first()
    if revision is not None and revision != (row.revision if row else 0):
        raise HTTPException(409, '客户笔译财务设置已更新，请重新加载后编辑')
    before = client_preference(db, client_id)
    defaults = {key: changes[key] for key in ('quotation_required', 'invoice_required') if key in changes}
    if 'payment_method' in changes:
        method = changes['payment_method']
        if method is not None and method not in METHODS:
            raise HTTPException(422, '请选择有效的结算模式')
        # 原笔译客户表只接受逐笔和合并，其他模式在共用设置保存。
        defaults['payment_method'] = method if method in ('individual', 'monthly') else None
    if any(changes.get(key) is not None and not isinstance(changes[key], bool) for key in BOOLEAN_FIELDS):
        raise HTTPException(422, '请选择有效的单据需求')
    if changes.get('tax_mode') not in (*TAX_MODES, None):
        raise HTTPException(422, '请选择有效的计费口径')
    if not changes.keys() & {'payment_method', 'tax_mode', *BOOLEAN_FIELDS}:
        return before['revision']
    if row is None:
        row = CustomerStatementPreference(client_id=client_id, revision=0, tax_included=False)
        db.add(row)
    if 'tax_mode' in changes:
        row.tax_included = changes['tax_mode'] == 'incl_tax'
        db.info.get('customer_statement_tax_preferences', {}).pop(client_id, None)
    row.revision += 1
    row.updated_at, row.updated_by = business_now(), user.id
    if 'statement_required' in changes:
        statement = {True: 'required', False: 'not_required', None: 'unknown'}[changes['statement_required']]
        set_customer_statement_default(db, client_id, statement, user.id)
    if defaults:
        write_finance_defaults(db, client_id, defaults)
    db.flush()
    record_document_defaults(db, client_id, user, before, 'document_defaults_client')
    return row.revision
