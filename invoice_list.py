"""发票窗口的项目预览和结算单元摘要。完整发票只在打开详情时返回。"""
from collections import OrderedDict
from threading import Lock
from time import monotonic
from uuid import uuid4

_FIELDS = frozenset("""
id mode root_id name order_no project_name project_status client_id client_name client_short_name client_full_name
parent_client_short_name sub_client_id sub_client_short_name sub_client_name sub_client_full_name
client_manager client_manager_name client_primary_manager_names client_managers project_manager
billing_month first_billing_period second_billing_period settlement_period_number statement_status
settlement_party word_count_filled unit_price_filled statement_required payment_method settlement_mode pricing_mode billing_totals currency page_split
invoice_required invoice_status invoice_version invoice_scope ledger_kind ledger_root_ids ledger_label
ledger_board_id ledger_board_client_id ledger_amounts ledger_months ledger_pending audit_requires_statement
totals_incl_tax totals_excl_tax amount_decimals decimal_places finance_decimal_places
""".split())


def preview(db, user, module, managers, mine, basis, client, excluded):
    if module == 'translation':
        import crud
        from finance_manager_scope import manager_fields
        fields = manager_fields(db, user, managers, mine, None, basis, excluded_customers=excluded)
        if client:
            fields['finance_client_id'] = {'value': str(client)}
        rows = crud.get_translation_projects(db, skip=0, limit=20, finance_only=True,
                                             finance_overview=True, field_filters=fields)
    else:
        from business_finance import ledger_projects
        query, model = ledger_projects(db, user, module, client, mine, '', excluded, basis, managers)
        rows = query.with_entities(model.id, model.order_no, model.project_name).order_by(model.order_no.desc()).limit(20)
    return [{'id': str(row.id), 'order_no': row.order_no,
             'project_name': getattr(row, 'source_file_name', None) or row.project_name} for row in rows]


def fields(row):
    data = {key: row[key] for key in _FIELDS.intersection(row) if row[key] is not None}
    if row.get('dispatch_cycle'):
        data['dispatch_cycle'] = row['dispatch_cycle']
    return data


def summary(unit):
    data = fields(unit)
    data['invoice_summary'] = True
    data['audit_projects'] = [fields(p) for p in unit.get('audit_projects') or unit.get('items') or [unit]]
    invoice = unit['unit_invoice']
    brief = {k: invoice[k] for k in ('invoice_status', 'customer_sent', 'pending_issue_request',
             'multi_request_id', 'multi_unit_count', 'pending_adjustment', 'request_number') if k in invoice}
    if invoice.get('pending_adjustment'):
        brief['events'] = [{k: event.get(k) for k in ('request_id', 'kind', 'name', 'request_number')}
                           for event in invoice.get('events', []) if event.get('request_id') == invoice['pending_adjustment']]
    data['unit_invoice'] = brief
    if unit.get('invoice_request_records'):
        data['invoice_request_records'] = [{'request_number': unit['invoice_request_records'][0].get('request_number')}]
    if unit.get('special_document'):
        data['special_document'] = {'statement': {'period_number': unit['special_document']['statement'].get('period_number')}}
    return data


# 只为同一次打开的后续分页保留摘要。跨进程或过期时返回完整新摘要，避免拼接不同版本。
_pages = OrderedDict()
_lock = Lock()


def page(scope, token, offset, rows=None):
    with _lock:
        now = monotonic()
        while _pages and next(iter(_pages.values()))[0] <= now:
            _pages.popitem(last=False)
        if rows is None:
            saved = _pages.get(token)
            if not saved or saved[1] != scope:
                return None
            rows = saved[2]
        elif token:
            return dict(items=rows, total=len(rows), offset=0)
        elif len(rows) > 20:
            token = uuid4().hex
            _pages[token] = (now + 120, scope, rows)
            if len(_pages) > 16:
                _pages.popitem(last=False)
        end = offset + (200 if offset else 20)
        return dict(items=rows[offset:end], total=len(rows), offset=offset, cursor=token if end < len(rows) else None)
