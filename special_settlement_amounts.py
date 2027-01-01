"""Internal reconciliation for special boards. Never add reasons to customer documents."""
from collections import defaultdict
from decimal import Decimal
from fastapi import HTTPException


def add(amounts, currency, amount):
    if amount is not None:
        amounts[currency] += Decimal(str(amount))


def money(values):
    return {code: format(value, '.2f') for code, value in sorted(values.items())}


def counted(rows):
    return (row for row in rows if row.get('counted_in_total', True))


def translation_rows(payload, board):
    return [row for task in payload['tasks'].values()
            if task.get('board_id') == board['id'] and not task.get('pending')
            for row in task['rows']]


def original_rows(payload, board):
    if 'tasks' in payload:
        for task in payload['tasks'].values():
            if task.get('board_id') == board['id'] and not task.get('pending'):
                yield from task.get('original', task)['rows']
    else:
        # Older documents predate the per-project snapshot. Use the earliest retained row.
        prior = {}
        for event in reversed(payload.get('history', [])):
            if event.get('group') != board['group']:
                continue
            for old in event.get('before', []):
                for row in old['statement']['rows']:
                    prior.setdefault(row['line_id'], row)
        for row in board['statement']['rows']:
            yield row if 'source_billing' in row else prior.get(row['line_id'], row)


def summary(payload, board, statement):
    original = defaultdict(Decimal)
    seen = set()
    incomplete = False
    for row in original_rows(payload, board):
        if 'source_billing' in row:
            key = row['task_id'] if 'tasks' in payload else row['root_id']
            if key in seen:
                continue
            seen.add(key)
            incomplete |= not row['source_billing']
            for code, value in row['source_billing'].items():
                add(original, code, value)
        elif row.get('counted_in_total', True):
            incomplete |= row.get('subtotal') is None
            add(original, row['currency'], row.get('subtotal'))
    actual = statement['totals']
    pending = incomplete or bool(statement.get('pending'))
    difference = {} if pending else money({
        code: Decimal(str(actual.get(code, 0))) - original.get(code, 0)
        for code in set(original) | set(actual)
    })
    return dict(original=money(original), actual=actual, difference=difference,
                pending=pending, reason=board.get('difference_reason', ''))


def reconcile(before, payload, reason, group=None, target=None):
    previous = {b['id']: b for b in before['boards']}
    def calculate(state, board):
        if group is None:
            from customer_statement_workspace import display_data
            paper = display_data(state, board, group_directions=False)
        else:
            from interpretation_statement_workspace import rendered
            paper = rendered(board)['statement']
        return summary(state, board, paper)

    missing = []
    for board in payload['boards']:
        if board.get('status') == 'void':
            continue
        if group is None:
            if board.get('settlement_scope') != 'special':
                continue
        elif board['group'] != group or board['mode'] != 'special':
            continue
        old = previous.get(board['id'])
        if old == board and target != board['id'] and (group or translation_rows(before, old) == translation_rows(payload, board)):
            continue
        current = calculate(payload, board)
        if not any(Decimal(value) for value in current['difference'].values()):
            board.pop('difference_reason', None)
            continue
        if old and old.get('status') != 'void' and target != board['id']:
            prior = calculate(before, old)
            if prior['difference'] == current['difference'] and prior['reason']:
                board['difference_reason'] = prior['reason']
                continue
        if not reason.strip():
            missing.append(dict(name=board['name'], difference=current['difference']))
        else:
            board['difference_reason'] = reason.strip()
    if missing:
        raise HTTPException(422, dict(code='special_difference_reason', boards=missing))


def _revenue_workspaces(db, model, field, clients, translation):
    if translation and db.get_bind().dialect.name == 'postgresql':
        # 只传回有效特殊结算单及所属任务，不传印章、历史版本或普通对账单。
        from sqlalchemy import text
        return db.execute(text("""
            SELECT b.boards, (
                SELECT json_object_agg(t.key, json_build_object(
                    'board_id', t.value->'board_id', 'rows', t.value->'rows'))
                FROM json_each(CASE WHEN json_typeof(p.tasks)='object' THEN p.tasks ELSE '{}'::json END) t
                WHERE t.value->>'board_id' = ANY(b.ids)
                  AND COALESCE(t.value->>'pending', 'false') <> 'true'
            )
            FROM customer_statement_workspace w
            CROSS JOIN LATERAL json_to_record(w.payload) AS p(boards json, tasks json)
            CROSS JOIN LATERAL (
                SELECT json_agg(json_build_object('id', board->'id',
                    'settlement_scope', 'special')) AS boards, array_agg(board->>'id') AS ids
                FROM json_array_elements(CASE WHEN json_typeof(p.boards)='array' THEN p.boards ELSE '[]'::json END) board
                WHERE board->>'settlement_scope' = 'special'
                  AND board->>'status' IS DISTINCT FROM 'void'
            ) b
            WHERE w.client_id = ANY(:clients) AND b.ids IS NOT NULL
        """), {'clients': list(clients)})
    columns = [model.payload[field]]
    if translation:
        columns.append(model.payload['tasks'])
    return db.query(*columns).filter(model.client_id.in_(clients))


def apply_revenue(db, entries):
    # Restrict both workspace reads and returned amounts to authorized projects.
    from uuid import UUID
    from customer_statement_workspace import StatementWorkspace
    from interpretation_customer_finance import InterpretationCustomerFinance
    selected = {row['id']: row for row in entries if row.get('special')}
    if not selected:
        return
    by_root = defaultdict(lambda: defaultdict(Decimal))
    by_task = defaultdict(lambda: defaultdict(Decimal))
    incomplete = set()
    for translation, model, field in [(True, StatementWorkspace, 'boards'),
                                      (False, InterpretationCustomerFinance, '_oral_workspace')]:
        clients = {UUID(row['client_id']) for row in selected.values()
                   if row['client_id'] and (row['module'] == 'translation') == translation}
        if not clients:
            continue
        for values in _revenue_workspaces(db, model, field, clients, translation):
            boards = values[0] if translation else (values[0] or {}).get('boards')
            for board in boards or []:
                if board.get('status') == 'void':
                    continue
                if translation:
                    if board.get('settlement_scope') != 'special':
                        continue
                    module = 'translation'
                    rows = translation_rows({'tasks': values[1] or {}}, board)
                else:
                    if board.get('mode') != 'special' or board.get('status') != 'active':
                        continue
                    module = board['group'].split(':')[0]
                    rows = board['statement']['rows']
                for row in counted(rows):
                    key = module + ':' + row['root_id']
                    if key not in selected:
                        continue
                    if row.get('subtotal') is None:
                        incomplete.add(key)
                        continue
                    add(by_root[key], row['currency'], row['subtotal'])
                    add(by_task[(key, row.get('task_id'))], row['currency'], row['subtotal'])
    for key, entry in selected.items():
        amounts = money(by_root[key]) if key not in incomplete else {}
        entry['billing_totals'] = amounts
        if not amounts:
            entry['missing_orders'] = [dict(order_no=entry['order_no'], project_name=entry['project_name'],
                                             reasons=['特殊结算金额待核对'])]
        for order in entry.get('order_details', []):
            order['billing_totals'] = amounts if not order['depth'] else money(by_task[key, order['id']])


def settlement_documents(ws, group, mode, month, period):
    from statement_periods import periods
    from interpretation_statement_workspace import rendered
    documents = []
    for board in ws['boards']:
        if board['group'] != group or board['status'] != 'active':
            continue
        if mode == 'special':
            if month not in board['months']:
                continue
        elif (month, period) not in periods({}, board):
            continue
        item = {key: board.get(key) for key in ('id', 'name', 'number')}
        if mode == 'special':
            item['fee_summary'] = summary(ws, board, rendered(board)['statement'])
        documents.append(item)
    return documents


def translation_invoice_amounts(db, client_id, root_id, order_id):
    from customer_statement_workspace import StatementWorkspace
    from uuid import UUID
    workspace = db.get(StatementWorkspace, UUID(str(client_id))) if client_id else None
    totals = defaultdict(Decimal)
    if not workspace:
        return {}
    for board in workspace.payload['boards']:
        if board.get('settlement_scope') != 'special' or board.get('status') == 'void':
            continue
        for row in counted(translation_rows(workspace.payload, board)):
            if row['root_id'] != str(root_id) or (str(order_id) != str(root_id) and row['task_id'] != str(order_id)):
                continue
            if row.get('subtotal') is None:
                return {}
            add(totals, row['currency'], row['subtotal'])
    return money(totals)
