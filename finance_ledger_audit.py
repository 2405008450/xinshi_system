"""查账条件与客户汇总共用同一份筛选结果。"""
from decimal import Decimal
from uuid import UUID


def has_customer_proof(registration):
    from editor_screenshot_service import references
    registration = registration or {}
    confirmation = registration.get('confirmation') or {}
    return bool(references(confirmation.get('proofs') or '')
                or references(confirmation.get('payment_details_proofs') or {})
                or any(references(item.get('proofs') or '') for item in registration.get('payments') or []))


def linked_payment_roots(entries, module):
    roots = set()
    for entry in entries:
        target = entry.get('target') or {}
        if (not target or target.get('module', 'translation') != module or entry.get('excluded')
                or entry.get('duplicate_of') or entry.get('resolution') == '已取消核对'):
            continue
        link = entry.get('registered_link') or {}
        source = (link.get('payment_id') or '').split(':')
        if len(source) >= 4 and source[:2] == [module, 'project']:
            roots.add(source[2])
        else:
            roots.update(map(str, target.get('roots') or []))
    return roots


def attach_process_payments(db, module, items, *, projects=None):
    """仅流程查询使用。按计费母单批量读取，不传递原图或触发核对。"""
    if not items:
        return
    from incoming_payments import records
    def walk(rows):
        for row in rows:
            yield row
            yield from walk(row.get('children') or [])

    rows = list(walk(items))
    def root(row):
        return str(row.get('billing_root_id') or row.get('root_id') or row['id'])

    proofs = set()
    if module == 'translation':
        # attach_documents 已按页加载付款登记和流水，复用本次结果。
        for project in projects:
            if has_customer_proof({'confirmation': project.payment_confirmation}):
                proofs.add(str(project.id))
        special = [row for row in rows if row.get('payment_method') == 'special' and row.get('client_id')]
        if special:
            from customer_statement_workspace import StatementWorkspace as Workspace
            clients = {UUID(str(row['client_id'])) for row in special}
            states = {str(uid): data or {} for uid, data in db.query(
                Workspace.client_id, Workspace.payload['special_payments']).filter(Workspace.client_id.in_(clients))}
            for row in special:
                payments = states.get(str(row['client_id']), {})
                periods = {0, row.get('settlement_period_number') or 0}
                periods.update(b.get('period_number') or 0 for b in row.get('statement_status') or [])
                if any(has_customer_proof(payments.get(f"{row['billing_month']}:{part}")) for part in periods):
                    proofs.add(root(row))
    else:
        from interpretation_customer_finance import InterpretationCustomerFinance as Finance, ready
        for row in rows:
            if has_customer_proof(row['payload'].get('payment_registration')):
                proofs.add(root(row))
        clients = {UUID(str(row['client_id'])) for row in rows if row.get('client_id')}
        if clients and ready(db):
            for boards, in db.query(Finance.payload['_oral_workspace']['boards']).filter(Finance.client_id.in_(clients)):
                for board in boards or []:
                    if (board.get('status') == 'active' and board.get('group','').startswith(module + ':')
                            and has_customer_proof(board.get('payment_registration'))):
                        proofs.update(str(line['root_id']) for line in board['statement']['rows']
                                      if line.get('counted_in_total', True))
    incoming = linked_payment_roots(records(db), module)
    for row in rows:
        row['has_payment_proof'] = root(row) in proofs
        row['has_incoming'] = root(row) in incoming


def process_row(row):
    """流程表只需完成情况及定位原订单的字段，不传付款凭证和完整单据快照。"""
    fields=('id','root_id','order_no','project_name','client_id','client_name','client_short_name',
            'sub_client_id','sub_client_name','sub_client_short_name','client_manager','client_manager_name',
            'billing_month','payment_method','settlement_mode','statement_required','statement_status',
            'quotation_required','billing_tax_mode','unified_billing_tax_mode','language_pair','directions',
            'source_language_id','target_language_id','language_directions','pricing_mode','price_aggregate',
            'fixed_pricing_from','adjusted_total','adjusted_total_incl_tax','amount','metric','prices',
            'word_count_matrix','ledger_word_count_filled','ledger_unit_price_filled','missing_child_orders',
            'page_split','page_split_own','billed_by_parent','has_payment_proof','has_incoming')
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
