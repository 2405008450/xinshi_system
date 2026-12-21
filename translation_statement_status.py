"""列表按实际对账单任务归属展示状态，不以“需对账单”代替已入账。"""
from chat_metadata_cache import cached_has_table


def _postgres_workspace_query(client_id=None):
    """JSON 文本只解析一次，在数据库内裁剪状态索引不需要的存档和明细。"""
    from sqlalchemy import text
    return text("""
        SELECT w.client_id,
          (SELECT jsonb_agg(COALESCE(
              (SELECT jsonb_object_agg(f.key, f.value) FROM jsonb_each(b.value) f
               WHERE f.key = ANY(:board_fields)), '{}'::jsonb) ORDER BY b.position)
           FROM jsonb_array_elements(COALESCE(NULLIF(p.boards, 'null'::jsonb), '[]'::jsonb))
                WITH ORDINALITY AS b(value, position)) AS boards,
          (SELECT jsonb_object_agg(t.key,
              COALESCE((SELECT jsonb_object_agg(f.key, f.value) FROM jsonb_each(t.value) f
                        WHERE f.key = ANY(:task_fields)), '{}'::jsonb)
              || jsonb_build_object('rows', COALESCE(
                  (SELECT jsonb_agg(COALESCE(
                      (SELECT jsonb_object_agg(f.key, f.value) FROM jsonb_each(r.value) f
                       WHERE f.key IN ('root_id', 'order_no')), '{}'::jsonb) ORDER BY r.position)
                   FROM jsonb_array_elements(COALESCE(NULLIF(t.value->'rows', 'null'::jsonb), '[]'::jsonb))
                        WITH ORDINALITY AS r(value, position)), '[]'::jsonb)))
           FROM jsonb_each(COALESCE(NULLIF(p.tasks, 'null'::jsonb), '{}'::jsonb)) t) AS tasks,
          p.sub_client_settlement_parties, p.sub_client_document_settings
        FROM customer_statement_workspace w
        CROSS JOIN LATERAL json_to_record(w.payload) AS p(
            boards jsonb, tasks jsonb,
            sub_client_settlement_parties json, sub_client_document_settings json)
    """ + (' WHERE w.client_id=:client' if client_id else '')).bindparams(
        **({'client':client_id} if client_id else {}),
        board_fields=['id', 'name', 'status', 'activation_order', 'sub_client_id',
                      'settlement_scope', 'first_period_selection', 'billing_periods',
                      'periods_merged', 'billing_months', 'months', 'period_number',
                      'status_period_number', 'period_month', 'status_period_month'],
        task_fields=['id', 'month', 'board_id', 'pending'],
    )


def _workspace_rows(db):
    from customer_statement_workspace import StatementWorkspace
    import sub_client_finance
    if db.get_bind().dialect.name == 'postgresql':
        return db.execute(_postgres_workspace_query()).all()
    return db.query(
        StatementWorkspace.client_id,
        StatementWorkspace.payload['boards'],
        StatementWorkspace.payload['tasks'],
        StatementWorkspace.payload[sub_client_finance.PERIOD_PARTIES],
        StatementWorkspace.payload[sub_client_finance.DOCUMENT_SETTINGS],
    ).all()


def _build_workspace_index(db):
    """一次性提取对账单工作区的轻量倒排索引（只保留 board 摘要、root_id、task_id、order_no 前缀及账期归属）。"""
    from customer_statement_workspace import StatementWorkspace
    from statement_document_status import months as statement_months, normalize
    import sub_client_finance

    if not cached_has_table(db, StatementWorkspace.__tablename__):
        return {}, {}, {}, {}, {}

    customer_map = {}
    by_root_id = {}
    by_task_id = {}
    by_order_prefix = {}
    settlement_meta = {}

    rows = _workspace_rows(db)

    for client_id, board_rows, tasks, parties, doc_settings in rows:
        cid = str(client_id)
        board_list = board_rows or []
        task_map = tasks or {}
        raw_payload = {
            'boards': board_list,
            'tasks': task_map,
            sub_client_finance.PERIOD_PARTIES: parties or {},
            sub_client_finance.DOCUMENT_SETTINGS: doc_settings or {},
        }
        normalize(raw_payload)

        months_by_board = {}
        for task in task_map.values():
            months_by_board.setdefault(task.get('board_id'), set()).add(task['month'])

        customer_boards_list = []
        active_boards = {}
        numbered_boards = {}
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
            if board.get('period_number'):
                numbered_boards[bid] = (board['period_number'], frozenset(statement_months(raw_payload, board)))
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

        linked_periods = {}
        for task in task_map.values():
            bid = task.get('board_id')
            board_meta = active_boards.get(bid)
            if not board_meta:
                continue
            month = task['month']
            numbered = numbered_boards.get(bid)
            task_id_str = str(task.get('id'))
            by_task_id.setdefault(task_id_str, []).append((board_meta, month))
            seen_roots = set()
            seen_prefixes = set()
            for line in task.get('rows', []):
                root_id = line.get('root_id')
                if root_id and root_id not in seen_roots:
                    seen_roots.add(root_id)
                    by_root_id.setdefault(str(root_id), []).append((board_meta, month))
                if numbered and month in numbered[1] and root_id:
                    linked_periods.setdefault((str(root_id), month), set()).add(numbered[0])
                order_no = str(line.get('order_no', ''))
                if order_no:
                    parts = order_no.split('.')
                    for idx in range(1, len(parts) + 1):
                        prefix = '.'.join(parts[:idx])
                        if prefix not in seen_prefixes:
                            seen_prefixes.add(prefix)
                            by_order_prefix.setdefault(prefix, []).append((board_meta, month))

        settlement_meta[client_id] = {
            'boards': numbered_boards,
            'linked_periods': {k: frozenset(v) for k, v in linked_periods.items()},
            'payload_meta': {
                sub_client_finance.PERIOD_PARTIES: parties or {},
                sub_client_finance.DOCUMENT_SETTINGS: doc_settings or {},
            },
        }

    return customer_map, by_root_id, by_task_id, by_order_prefix, settlement_meta


def _workspace_index(db):
    from chat_metadata_cache import get_or_load
    return get_or_load(db, 'statement_workspace_index', 'all', lambda: _build_workspace_index(db), ttl=120.0)


def settlement_workspace_snapshot(db, client_ids):
    """复用对账单轻量索引缓存，返回指定客户的编号看板、项目账期归属及子客户主体/单据设置。"""
    if not client_ids:
        return {}
    _, _, _, _, settlement_meta = _workspace_index(db)
    return {cid: settlement_meta[cid] for cid in client_ids if cid in settlement_meta}


def customer_boards(db, client_ids):
    """按客户与真实任务月份查询已生成账单，和当前项目是否入账分开。"""
    if not client_ids:
        return {}
    customer_map, _, _, _, _ = _workspace_index(db)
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

    _, by_root_id, by_task_id, by_order_prefix, _ = _workspace_index(db)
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
