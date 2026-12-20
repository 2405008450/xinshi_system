"""折叠单据工作区的轻量项目索引，不传价格明细、附件或历史正文。"""

SUMMARY_FIELDS = (
    'id', 'module', 'order_no', 'project_name', 'client_id', 'client_name',
    'client_full_name', 'client_short_name', 'client_code', 'sub_client_id',
    'sub_client_name', 'sub_client_full_name', 'sub_client_short_name', 'sub_client_code',
    'client_manager', 'client_manager_name', 'current_client_manager','client_primary_manager_names','manager_roles',
    'project_status', 'billing_month', 'settlement_mode', 'revision',
    'dispatch_cycle','billing_totals', 'billed_by_parent', 'effective_period_number',
    'possible_deposit_refund', 'deposit_amount', 'prior_received',
)


def finance_disclosure_summary(row):
    value = {key: row[key] for key in SUMMARY_FIELDS if key in row}
    settings = row.get('payload', {}).get('settlement', {})
    value['payload'] = {'settlement': {
        key: settings[key] for key in ('statement_required', 'period_number') if key in settings
    }}
    if 'children' in row:
        value['children'] = [finance_disclosure_summary(child) for child in row['children']]
    value['_summary'] = True
    return value
