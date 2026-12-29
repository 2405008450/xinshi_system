"""按项目统计客户结算选项。每个母项目的每个已选字段只计一票。"""
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import func, inspect, select

from annotation_progress_time import business_datetime, BUSINESS_TIMEZONE
from models import SubClient


_MODULES = ('translation', 'interpretation', 'annotation', 'recruitment','development')
_OPTIONS = {
    'payment_method': ('individual', 'monthly', 'sub_client', 'special'),
    'statement_subject_key': ('guangzhou', 'shenzhen', 'shanghai'),
    'quotation_required': (True, False),
    'statement_required': (True, False),
    'invoice_required': (True, False),
    'tax_mode': ('excl_tax', 'incl_tax'),
}


def _project_rows(db, client_id, module, sub_client_id):
    """一次取出每个在册母项目的最新设置，不读取单价、附件或已套用客户默认值的视图。"""
    from interpretation_customer_finance import InterpretationCustomerFinance
    from interpretation_models import InterpretationProject
    from project_customer_finance import MODELS, ProjectCustomerFinanceHistory

    model = InterpretationProject if module == 'interpretation' else MODELS[module]
    columns = [model.id, model.order_no, model.created_at, model.sub_client_id]
    if module == 'interpretation':
        columns.extend([model.customer_confirmation_time, model.customer_consultation_time])
    query = db.query(*columns).outerjoin(SubClient, SubClient.id == model.sub_client_id).filter(
        func.coalesce(model.client_id, SubClient.parent_client_id) == client_id,
    )
    if sub_client_id is not None:
        query = query.filter(model.sub_client_id == sub_client_id, SubClient.parent_client_id == client_id)
    if module == 'annotation':
        query = query.filter(model.parent_project_id.is_(None))

    if module == 'interpretation':
        finance = InterpretationCustomerFinance
        query = query.join(finance, finance.project_id == model.id)
        payload = finance.payload
    else:
        history = ProjectCustomerFinanceHistory
        # 与 business_finance.latest 一致，跳过只含项目报价的历史版本。
        latest = select(history.id).where(
            history.module == module, history.project_id == model.id,
            history.after['_ledger'].as_string().is_not(None),
        ).order_by(history.created_at.desc(), history.id.desc()).correlate(model).limit(1).scalar_subquery()
        query = query.join(history, history.id == latest)
        payload = history.after['_ledger']
    return query.add_columns(
        payload['settlement'].label('settlement'),
        payload['_settlement_mode_explicit'].as_boolean().label('explicit_mode'),
        payload['_project_settlement_choices'].label('choices'),
    )


def selection_defaults(values, sub_client_id=None):
    """与项目结算应用范围一致，母客户新设的共享字段不下发给独立结算子客户。"""
    from interpretation_settlement_settings import preferences
    defaults = dict(preferences(values, 'client', None))
    if sub_client_id is not None:
        # 从开票窗口同步的主体和旧档案可能没有 _shared_fields 标记。
        # 独立结算的子客户只能使用自身或项目登记的主体。
        defaults.pop('statement_subject_key', None)
        for key in defaults.get('_shared_fields', ()):
            defaults.pop(key, None)
        child = preferences(values, 'sub-client', sub_client_id)
        defaults.update({key: value for key, value in child.items() if value is not None})
    return defaults


def selected_fields(setting, explicit_mode, choices, defaults):
    """旧快照仅采纳有选择依据的值。明确清空的字段不可从计算结果中再推断。"""
    setting = setting or {}
    choices = choices or {}
    defaults = defaults or {}
    result = {}
    method = setting.get('payment_method')
    special = method == 'special'
    # 旧订单的逐笔、合并、子客户结算均可能由系统自动产生。
    inferred = {
        'payment_method': method if explicit_mode or special or method == 'statement' else None,
        'statement_subject_key': setting.get('statement_subject_key'),
        'quotation_required': True if setting.get('quotation_required') is True else None,
        'statement_required': False if setting.get('statement_required') is False else None,
        'invoice_required': setting.get('invoice_requirement_override'),
        'tax_mode': setting.get('tax_basis'),
    }
    for key, options in _OPTIONS.items():
        value = choices.get(key, inferred[key])
        if key == 'payment_method' and value == 'statement':
            value = 'monthly'
        if key.endswith('_required') and not isinstance(value, bool):
            continue
        if value not in options:
            continue
        if key not in choices and not (key == 'payment_method' and explicit_mode):
            # 特殊结算不套用普通项目的单据及税口径，结算模式本身仍可来自客户。
            if (not special or key == 'payment_method') and value == defaults.get(key):
                continue
        result[key] = value
    return result


def _snapshots(db, client_id, module, sub_client_id, pending):
    """项目首次提交可能尚无财务记录，后续提交也不能让旧快照重复计票。"""
    current = pending[0] if pending else None
    for row in _project_rows(db, client_id, module, sub_client_id):
        if current is None or row.id != current.id:
            yield row, row.settlement or {}, row.explicit_mode, row.choices
    if current is None or getattr(current, 'parent_project_id', None):
        return
    if sub_client_id is not None and current.sub_client_id != sub_client_id:
        return
    if current.client_id and current.client_id != client_id:
        return
    if not current.client_id or sub_client_id is not None:
        child = db.get(SubClient, current.sub_client_id) if current.sub_client_id else None
        if not child or child.parent_client_id != client_id:
            return
    payload = pending[1]
    yield (current, payload.get('settlement') or {}, payload.get('_settlement_mode_explicit'),
           payload.get('_project_settlement_choices'))


def _module_rows(db, client_id, module, sub_client_id, pending):
    if module == 'translation':
        from translation_settlement_choices import translation_rows
        yield from translation_rows(db, client_id)
        return

    from interpretation_settlement_settings import state, party_value, project_month

    if db.get_bind().dialect.name == 'sqlite':
        # 独立 SQLite 用例可能仅创建了本模块表。
        required = {'sub_client', 'interpretation_customer_finance', f'{module}_project'}
        if module != 'interpretation':
            required.add('project_customer_finance_history')
        if not required.issubset(inspect(db.connection()).get_table_names()):
            return

    values = state(db, client_id, module)
    defaults = selection_defaults(values, sub_client_id)
    snapshots = _snapshots(db, client_id, module, sub_client_id, pending)
    subject_checked = bool(defaults.get('statement_subject_key'))
    for row, setting, explicit_mode, choices in snapshots:
        if row.sub_client_id:
            month = setting.get('billing_month') or project_month(row, {}, module)
            party = party_value(values, row.sub_client_id, month, setting.get('period_number'))
            if party != ('client' if sub_client_id is None else 'sub_client'):
                continue
        # 普通项目还会从对账单工作区带入主体，旧记录未必有模块内的主体设置。
        if (not subject_checked and setting.get('statement_subject_key')
                and 'statement_subject_key' not in (choices or {}) and setting.get('payment_method') != 'special'):
            from statement_subject_sync import preload, read
            preload(db, [client_id])
            defaults['statement_subject_key'] = read(db, client_id, sub_client_id)
            subject_checked = True
        yield row.created_at, row.order_no, selected_fields(setting, explicit_mode, choices, defaults)


def project_choices(db, client_id, module, sub_client_id=None, pending=None):
    """跨模块仍按项目计票。同票时采用最近登记项目的选择，登记时间相同再比较订单号。"""
    if module not in (*_MODULES, 'all') or (sub_client_id is not None and module in ('all', 'translation')):
        raise ValueError('该结算对象不支持指定的项目范围')
    counts = defaultdict(Counter)
    newest = {}
    sources = _MODULES if module == 'all' else (module,)
    for source in sources:
        replacement = pending
        if pending and pending[0].__tablename__ != f'{source}_project':
            replacement = None
        for created_at, order_no, fields in _module_rows(db, client_id, source, sub_client_id, replacement):
            stamp = business_datetime(created_at) or datetime.min.replace(tzinfo=BUSINESS_TIMEZONE)
            origin = (stamp, order_no or '', source)
            for key, value in fields.items():
                if value not in _OPTIONS.get(key, ()):
                    continue
                counts[key][value] += 1
                if (key, value) not in newest or origin > newest[key, value]:
                    newest[key, value] = origin

    result = {}
    for key, votes in counts.items():
        value = max(votes, key=lambda option: (votes[option], newest[key, option]))
        count = votes[value]
        _, order_no, source = newest[key, value]
        result[key] = dict(value=value, count=count, total=sum(votes.values()),
                           tie=list(votes.values()).count(count) > 1, order_no=order_no, module=source)
    return result
