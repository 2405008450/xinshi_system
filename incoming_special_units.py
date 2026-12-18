"""进账核对的特殊结算范围。未出单项目不生成虚拟对账单或发票。"""
from collections import Counter, defaultdict

from finance_settlement_ledger import money_sum, payment_difference


def _scope(unit):
    member = unit['audit_projects'][0]
    period = member.get('second_billing_period') or member.get('first_billing_period') or {}
    settlement = (unit.get('payload') or {}).get('settlement') or {}
    month = unit.get('billing_month') or period.get('month')
    number = unit.get('settlement_period_number', settlement.get('period_number', period.get('number')))
    return str(unit['client_id']), month, number


def _combined(scope, rows):
    client, month, period = scope
    members = [member for row in rows for member in row['audit_projects']]
    # 查账台账将尚未出单的特殊结算标为待核对。仅在此处按财务母订单回退，
    # 避免缺价的项目被当成零元，或将同一母单下的子订单再算一次。
    complete = all(member.get('billing_totals') and None not in member['billing_totals'].values()
                   for member in members)
    amounts = money_sum(member['billing_totals'] for member in members) if complete else {}
    receipts = money_sum(row.get('ledger_received_totals') for row in rows)
    paid = {row.get('payment_status') or 'unpaid' for row in rows}
    state = ('full' if paid == {'full'} else 'unpaid' if paid == {'unpaid'}
             else 'deposit' if paid <= {'deposit', 'unpaid'} else 'mid')
    return dict(id=f'special-merged:{client}:{month}:{period or 0}', client_id=client,
                invoice_scope='special', mode='special', ledger_kind='merged', ledger_board_id=None,
                ledger_label='特殊结算 · 未出单费用汇总', ledger_months=[month],
                ledger_root_ids=[p['id'] for p in members], audit_projects=members,
                items=[item for row in rows for item in row.get('items', [])],
                ledger_orders=[order for row in rows for order in row.get('ledger_orders', [])],
                ledger_amounts=amounts, ledger_pending=not complete,
                ledger_received_totals=receipts, ledger_payment_difference=payment_difference(receipts, amounts),
                payment_status=state, paid_full=state == 'full',
                ledger_payment_label={'unpaid':'未付款', 'full':'已付全款'}.get(state, '部分已付款'))


def with_special_units(standard, special):
    """优先保留有效对账单，未出单部分按同客户、账单月和期次合计。"""
    boards = {unit['ledger_board_id']: unit for unit in special}
    covered = Counter(root for unit in special for root in unit['ledger_root_ids'])
    for unit in special:
        if any(covered[root] > 1 for root in unit['ledger_root_ids']):
            unit['split_special_roots'] = True
    groups = defaultdict(list)
    result = []
    for unit in standard:
        board = unit.get('ledger_board_id')
        if board in boards:
            # 对账单和财务主表各自保留金额。口译、标注和招聘的原价在 items 中。
            if unit.get('items'):
                boards[board]['items'] = unit['items']
            continue
        if board or 'special' not in (unit.get('mode'), unit.get('payment_method'), unit.get('settlement_mode')):
            result.append(unit)
            continue
        if not unit.get('client_id') or not unit.get('audit_projects') or any(root in covered for root in unit['ledger_root_ids']):
            continue
        scope = _scope(unit)
        if scope[1]:
            groups[scope].append(unit)
    return result + special + [_combined(scope, rows) for scope, rows in groups.items()]


def linked_payment(db, module, board_id, roots):
    """同范围项目先收款再出单时沿用原进账，不把一笔付款复制到拆分后的多张单。"""
    from incoming_payments import grouped, records
    keys = set(map(str, roots))
    payments = []
    for row in records(db):
        target = row.get('target') or {}
        if row.get('registered_link') or not target.get('special') or target.get('module') != module:
            continue
        if target.get('board'):
            if target['board'] == board_id:
                payments.append(row)
        elif keys and keys == set(target['roots']):
            payments.append(row)
    return grouped(payments)
