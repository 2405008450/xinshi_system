"""财务数据变更后更新有效普通单据；特殊结算、废除单及历史快照不变。"""
from copy import deepcopy
from collections import defaultdict
from uuid import UUID, uuid4
from sqlalchemy import inspect, cast, String, or_
from annotation_progress_time import business_now

MONEY_FIELDS = ('quantity','basis','unit_size','unit_price','unit_label','currency','subtotal','counted_in_total','pricing_mode','fixed_workload','remarks')


def replace_rows(previous, current, remarks=None):
    """只替换原单内订单的收费明细，保留手工日期、名称及账期归属。"""
    previous = [{k:v for k,v in line.items() if k not in ('price_original','price_discounts')} for line in previous]
    if not current:
        return [{**line,'unit_price':None,'subtotal':None,'quantity':None,
                 **({'remarks':remarks} if remarks is not None else {})} for line in previous]
    old = {line['line_id']: line for line in previous}
    return [{**old.get(line['line_id'], {}), **line,
             **{name: old[line['line_id']][name] for name in ('received_date','received_date_reason','project_name')
                if line['line_id'] in old and name in old[line['line_id']]}}
            for line in current]


def translation_lines(db, project_id):
    import crud
    import customer_statements as source
    from translation_customer_finance import tree
    project = crud.get_translation_project(db, project_id)
    if not project:return []
    nodes = []
    def visit(node):
        nodes.append(node)
        for child in node.get('children', []):visit(child)
    visit(tree(project)['item'])
    months = {node.get('billing_month') for node in nodes if node.get('billing_month')}
    return [line for month in sorted(months) for line in source.build_statement(db, project_id, None, month, 'project', 'all', group_directions=False)['rows']]


def translation(db, user, project_id):
    from customer_statement_workspace import StatementWorkspace, StatementWorkspaceHistory
    from translation_document_requirements import TranslationProjectDocuments, quotation_value
    if not inspect(db.connection()).has_table(StatementWorkspace.__tablename__):return
    rows = None
    for saved in db.query(StatementWorkspace).filter(cast(StatementWorkspace.payload,String).contains(str(project_id))).order_by(StatementWorkspace.client_id).with_for_update().all():
        previous = deepcopy(saved.payload)
        payload = deepcopy(previous)
        active = {board['id'] for board in payload.get('boards', []) if board.get('status') != 'void' and board.get('settlement_scope') != 'special'}
        changed_tasks = []
        for task in payload.get('tasks', {}).values():
            if task.get('board_id') not in active or not any(line.get('root_id') == str(project_id) for line in task.get('rows', [])):continue
            if rows is None:rows = translation_lines(db, project_id)
            owners = {line.get('task_id') for line in task['rows']}
            replacement = [line for line in rows if line.get('task_id') in owners]
            task['rows'] = replace_rows(task['rows'], replacement)
            changed_tasks.append(task['id'])
        if not changed_tasks:continue
        for board in payload['boards']:
            if board['id'] not in active:continue
            for line_id, fields in board.get('overrides', {}).items():
                if any(line_id == line['line_id'] for uid in changed_tasks for line in previous['tasks'][uid]['rows']):
                    for key in MONEY_FIELDS:fields.pop(key, None)
        if payload == previous:continue
        saved.payload = payload
        saved.revision += 1
        saved.updated_by, saved.updated_at = user.id, business_now()
        db.add(StatementWorkspaceHistory(id=uuid4(), client_id=saved.client_id, revision=saved.revision,
            actor_id=user.id, actor_name=user.full_name or user.username, action='财务主表自动同步单价金额和客户说明',
            changes={'project_id':str(project_id)}, before=previous, after=deepcopy(payload), created_at=business_now()))
    if not inspect(db.connection()).has_table(TranslationProjectDocuments.__tablename__):return
    document = db.get(TranslationProjectDocuments, project_id)
    if document is not None and quotation_value(document):
        from translation_document_requirements import payment_method
        import crud
        project = crud.get_translation_project(db, project_id)
        if payment_method(project) == 'special':return
        if rows is None:rows = translation_lines(db, project_id)
        items = quotation_items(rows)
        if not items:items=[{**item,'unit_price':None} for item in quotation_value(document).get('items',[])]
        if items:
            value = deepcopy(document.quotation_data)
            value['items'] = items
            if value != document.quotation_data:
                document.quotation_data = value
                document.quotation_revision += 1
                document.updated_by, document.updated_at = user.id, business_now()


def quotation_items(rows):
    # 用最终应收小计生成报价项，保证折扣、固定收费和调整后金额全部纳入。
    from decimal import Decimal
    result=[]
    for line in rows:
        if not line.get('counted_in_total',True):continue
        quantity=line.get('quantity');price=line.get('unit_price')
        quantity=Decimal(str(quantity))/Decimal(str(line.get('unit_size') or 1)) if quantity is not None else None
        exact=quantity is not None and price is not None and line.get('subtotal') is not None and (quantity*Decimal(str(price))).quantize(Decimal('.01'))==Decimal(str(line['subtotal']))
        result.append(dict(description=line.get('project_name') or '客户收费',language_pair=line.get('language_pair') or '',quantity=str(quantity) if exact else 1,unit=(line.get('basis') or '项')[:50] if exact else '项',unit_price=price if exact else line.get('subtotal'),currency=line['currency']))
    return result[:100]


def business(db, user, module, project_id):
    import interpretation_customer_finance as oral
    import business_finance_source as source
    from customer_finance_sync import store_oral
    if not inspect(db.connection()).has_table(oral.InterpretationCustomerFinance.__tablename__):return
    token = source.MODULE.set(module)
    try:
        project = source.owner(db, project_id)
        # 汇总母订单可能是已生成单据中的结算对象。
        roots = {project_id}
        if module == 'annotation':
            from business_finance_hierarchy import billing_root
            roots.add(billing_root(db, project).id)
        for saved in db.query(oral.InterpretationCustomerFinance).filter(oral.InterpretationCustomerFinance.client_id.is_not(None),or_(*[cast(oral.InterpretationCustomerFinance.payload,String).contains(str(root)) for root in roots])).order_by(oral.InterpretationCustomerFinance.client_id).with_for_update().all():
            previous = deepcopy(saved.payload)
            payload = deepcopy(previous)
            ws = payload.get('_oral_workspace')
            if not ws:continue
            before = deepcopy(ws)
            for board in ws.get('boards', []):
                if board.get('status') != 'active' or board.get('mode') == 'special' or not board.get('group', '').startswith(module+':'):continue
                members = {UUID(line['root_id']) for line in board['statement']['rows']} & roots
                for root in members:
                    entity = source.owner(db, root)
                    current = source.record(db, root)
                    basis = current.payload.get('settlement', {}).get('tax_basis', 'legacy')
                    lines = source.lines(entity, current.payload, basis)
                    old = [line for line in board['statement']['rows'] if line['root_id'] == str(root)]
                    board['statement']['rows'] = [line for line in board['statement']['rows'] if line['root_id'] != str(root)] + replace_rows(old, lines,current.payload.get('settlement',{}).get('customer_explanation',''))
            if ws != before:
                ws['revision'] += 1
                previous_boards={board['id']:board for board in before['boards']}
                groups={board['group'] for board in ws['boards'] if board!=previous_boards.get(board['id'])}
                for group in sorted(groups):
                    ws.setdefault('history', []).insert(0, dict(id=str(uuid4()), revision=ws['revision'],
                        group=group, action='财务主表自动同步单价金额和客户说明', actor_name=user.full_name or user.username,
                        created_at=business_now().isoformat(), before=[board for board in before['boards'] if board['group']==group], before_pending=[item for item in before.get('pending',[]) if item['group']==group]))
                ws['history'] = ws['history'][:50]
                store_oral(db, user, 'client', saved.client_id, payload, saved)
        if module == 'interpretation':
            row = oral.record(db, 'project', project_id)
            if row and row.payload.get('quotation') and row.payload.get('settlement', {}).get('payment_method') != 'special':
                from types import SimpleNamespace
                payload = deepcopy(row.payload)
                fresh = oral.quotation_context(project, SimpleNamespace(payload={}, revision=row.revision), payload)['document']
                fresh.update({key:payload['quotation'][key] for key in ('title','notes','client_name') if key in payload['quotation']})
                if fresh != payload['quotation']:
                    payload['quotation'] = fresh
                    store_oral(db, user, 'project', project_id, payload, row)
    finally:
        source.MODULE.reset(token)


def synchronize(db, user, module, project_id):
    if db.info.get('financial_document_sync'):return
    db.info['financial_document_sync'] = True
    try:
        db.flush()
        if module == 'translation':translation(db,user,project_id)
        else:business(db,user,module,project_id)
        db.flush()
    finally:
        db.info.pop('financial_document_sync', None)
