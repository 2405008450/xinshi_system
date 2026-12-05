"""列表按实际对账单任务归属展示状态，不以“需对账单”代替已入账。"""
from sqlalchemy import inspect


def _build_workspace_index(db):
    """一次性提取对账单工作区的轻量倒排索引（只保留 board 摘要、root_id、task_id、order_no 前缀）。"""
    from customer_statement_workspace import StatementWorkspace
    from statement_document_status import normalize

    if not inspect(db.connection()).has_table(StatementWorkspace.__tablename__):
        return {}, {}, {}, {}

    customer_map = {}
    by_root_id = {}
    by_task_id = {}
    by_order_prefix = {}

    rows = db.query(
        StatementWorkspace.client_id,
        StatementWorkspace.payload['boards'],
        StatementWorkspace.payload['tasks'],
    ).all()

    for client_id, board_rows, tasks in rows:
        cid = str(client_id)
        board_list = board_rows or []
        task_map = tasks or {}
        normalize({'boards': board_list, 'tasks': task_map})

        months_by_board = {}
        for task in task_map.values():
            months_by_board.setdefault(task.get('board_id'), set()).add(task['month'])

        customer_boards_list = []
        active_boards = {}
        for board in board_list:
            if board.get('status') == 'void':
                continue
            bid = board['id']
            active_boards[bid] = {
                'client_id': cid,
                'board_id': bid,
                'board_name': board['name'],
                **({'billing_periods': list(board['billing_periods']), 'periods_merged': True} if board.get('periods_merged') else {}),
                **({'period_number': board.get('period_number') or board.get('status_period_number')}
                   if board.get('period_number') or board.get('status_period_number') else {}),
            }
            if months_by_board.get(bid):
                customer_boards_list.append({
                    'client_id': cid,
                    'board_id': bid,
                    'board_name': board['name'],
                    'months': sorted(months_by_board[bid]),
                    'period_number': board.get('period_number') or board.get('status_period_number'),
                })
        if customer_boards_list:
            customer_map[cid] = customer_boards_list

        for task in task_map.values():
            bid = task.get('board_id')
            board_meta = active_boards.get(bid)
            if not board_meta:
                continue
            month = task['month']
            task_id_str = str(task.get('id'))
            by_task_id.setdefault(task_id_str, []).append((board_meta, month))
            seen_roots = set()
            seen_prefixes = set()
            for line in task.get('rows', []):
                root_id = line.get('root_id')
                if root_id and root_id not in seen_roots:
                    seen_roots.add(root_id)
                    by_root_id.setdefault(str(root_id), []).append((board_meta, month))
                order_no = str(line.get('order_no', ''))
                if order_no:
                    parts = order_no.split('.')
                    for idx in range(1, len(parts) + 1):
                        prefix = '.'.join(parts[:idx])
                        if prefix not in seen_prefixes:
                            seen_prefixes.add(prefix)
                            by_order_prefix.setdefault(prefix, []).append((board_meta, month))

    return customer_map, by_root_id, by_task_id, by_order_prefix


def _workspace_index(db):
    from chat_metadata_cache import get_or_load
    return get_or_load(db, 'statement_workspace_index', 'all', lambda: _build_workspace_index(db), ttl=120.0)


def customer_boards(db, client_ids):
    """按客户与真实任务月份查询已生成账单，和当前项目是否入账分开。"""
    if not client_ids:
        return {}
    customer_map, _, _, _ = _workspace_index(db)
    wanted = {str(cid) for cid in client_ids}
    return {
        cid: [dict(item, months=list(item['months'])) for item in boards]
        for cid, boards in customer_map.items()
        if cid in wanted
    }


def attach(db, projects):
    if not projects:
        return
    owners = {str(owner.id): owner for project in projects for owner in [project, *project.sub_orders]}
    by_number = {getattr(owner, 'sub_order_no', None): key for key, owner in owners.items() if getattr(owner, 'sub_order_no', None)}
    for owner in owners.values():
        owner.statement_status = []

    _, by_root_id, by_task_id, by_order_prefix = _workspace_index(db)
    by_id = {str(project.id): project for project in projects}

    # 按 (owner_id, client_id, board_id) 归并月份，保持与原逻辑完全一致的语义与排序。
    grouped = {}
    board_meta_by_key = {}

    def record(owner_id, board_meta, month):
        key = (owner_id, board_meta['client_id'], board_meta['board_id'])
        grouped.setdefault(key, set()).add(month)
        board_meta_by_key[key] = board_meta

    for root_id in by_id:
        for board_meta, month in by_root_id.get(root_id, ()):
            record(root_id, board_meta, month)

    for owner_id in owners:
        for board_meta, month in by_task_id.get(owner_id, ()):
            record(owner_id, board_meta, month)

    for number, owner_id in by_number.items():
        for board_meta, month in by_order_prefix.get(number, ()):
            record(owner_id, board_meta, month)

    for key, months in grouped.items():
        owner_id = key[0]
        meta = board_meta_by_key[key]
        entry = {
            'client_id': meta['client_id'],
            'board_id': meta['board_id'],
            'board_name': meta['board_name'],
            'months': sorted(months),
        }
        if meta.get('periods_merged'):
            entry['billing_periods'] = list(meta['billing_periods'])
            entry['periods_merged'] = True
        if meta.get('period_number') is not None:
            entry['period_number'] = meta['period_number']
        owners[owner_id].statement_status.append(entry)

    for owner in owners.values():
        owner.statement_status.sort(key=lambda item: (item['months'], item['board_name'], item['board_id']))
        if owner.statement_status:
            owner.statement_required = True
