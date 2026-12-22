"""查账条件与客户汇总共用同一份筛选结果。"""
from decimal import Decimal


def process_row(row):
    """流程表只需完成情况及定位原订单的字段，不传付款凭证和完整单据快照。"""
    fields=('id','root_id','order_no','project_name','client_id','client_name','client_short_name',
            'sub_client_id','sub_client_name','sub_client_short_name','client_manager','client_manager_name',
            'billing_month','payment_method','settlement_mode','statement_required','statement_status',
            'quotation_required','billing_tax_mode','unified_billing_tax_mode','language_pair','directions',
            'source_language_id','target_language_id','language_directions','pricing_mode','price_aggregate',
            'fixed_pricing_from','adjusted_total','adjusted_total_incl_tax','amount','metric','prices',
            'word_count_matrix','ledger_word_count_filled','ledger_unit_price_filled','missing_child_orders',
            'page_split','page_split_own','billed_by_parent')
    return {**{key:row[key] for key in fields if key in row},
            'children':[process_row(child) for child in row.get('children',[])]}


def filter_rows(rows,*,word_count_state=None,unit_price_state=None,document_type=None,document_requirement=None,document_presence=None):
    from translation_customer_finance import matches_missing_fields
    def matches(node):
        for state,word,price in ((word_count_state,True,False),(unit_price_state,False,True)):
            if state and matches_missing_fields(node,word,price)!=(state=='missing'):return False
        if document_type:
            required=node.get(document_type+'_required')
            if document_requirement and required is not {'yes':True,'no':False,'unknown':None}[document_requirement]:return False
            if document_presence:
                from invoice_lifecycle_state import is_issued
                present=bool(node.get('statement_status')) if document_type=='statement' else bool(node.get('quotation_draft')) if document_type=='quotation' else is_issued(node.get('invoice_status'))
                if present!=(document_presence=='present'):return False
        return True
    for row in rows:
        row['ledger_word_count_filled']=not matches_missing_fields(row,True,False)
        row['ledger_unit_price_filled']=not matches_missing_fields(row,False,True)
    return [row for row in rows if matches(row)]


def summary(rows):
    from invoice_workflow import selected_incl_totals
    from translation_project_invoices import invoice_required
    clients={};totals={};unissued={}
    def add(target,amounts):
        for currency,value in amounts.items():target[currency]=target.get(currency,Decimal(0))+Decimal(str(value))
    for row in rows:
        key=row.get('client_id') or 'unlinked:'+row['id']
        group=clients.setdefault(key,dict(client_id=row.get('client_id'),name=row.get('client_short_name') or row.get('client_name') or '未关联客户',project_count=0,invoice_totals={}))
        group['project_count']+=1
        if invoice_required(row) is True:
            amounts=selected_incl_totals(row)
            add(totals,amounts);add(group['invoice_totals'],amounts)
            from invoice_status import status_base
            if status_base(row.get('invoice_status')) not in ('issued','reissued_void','reissued_red'):add(unissued,amounts)
    def formatted(values):return {key:f'{value:.2f}' for key,value in values.items()}
    for group in clients.values():group['invoice_totals']=formatted(group['invoice_totals'])
    return dict(project_count=len(rows),client_count=len(clients),invoice_totals=formatted(totals),unissued_totals=formatted(unissued),clients=list(clients.values()))
