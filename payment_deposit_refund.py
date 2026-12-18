"""已收定金后又收到应收全额的只读展示。付款阶段仍为 full，原登记不变。"""
from decimal import Decimal


FILTER = 'full_deposit_refund'
LABEL = '已付全款（可能需退定金）'


def incoming_receipt_total(confirmation):
    """进账时保存的 prior_received 已包含手工及银行定金，不再累加付款明细。"""
    if not confirmation.get('possible_deposit_refund') or confirmation.get('full_payment_amount') is None:
        return None
    prior = confirmation.get('prior_received') or confirmation.get('deposit_amount') or 0
    return (confirmation.get('full_payment_currency') or 'CNY',
            Decimal(str(confirmation['full_payment_amount'])) + Decimal(str(prior)))


def refund_fields(confirmation):
    if not confirmation.get('possible_deposit_refund'):
        return {}
    return {key:confirmation[key] for key in ('possible_deposit_refund','deposit_amount','prior_received','deposit_refund_board')
            if key in confirmation}


def statement_member(node, board_id):
    """只在原匹配单据统计进账，避免拆单后重复带入其他单据。"""
    source = node.get('incoming_board') or node.get('deposit_refund_board')
    if not source or not board_id or str(source) == str(board_id):
        return node
    item = dict(node)
    for key in (*refund_fields(node), 'incoming_board', 'incoming_note', 'payment_confirmation', 'ledger_payment_source_id'):
        item.pop(key, None)
    item.update(payment_status='unpaid', payment_received_totals={}, received_totals={},
                payment_actual_total=None, payment_amount_mismatch=False)
    return item


def attach_project(db, row):
    """口译、标注、招聘的单据和合并单元只在首个母订单计入一份实收。"""
    from incoming_payments import index
    from finance_settlement_ledger import payment_difference
    confirmation = ((row['payload'].get('payment_registration') or {}).get('confirmation') or {})
    total = incoming_receipt_total(confirmation)
    if total:
        row.update(refund_fields(confirmation))
        source = (index(db).get(str(row['id'])) or {}) if db is not None else {}
        target = source.get('target') or {}
        roots = target.get('roots') or [row['id']]
        code, amount = total
        receipts = dict(row.get('received_totals') or {})
        if str(roots[0]) == str(row['id']):
            receipts[code] = format(amount,'.2f')
        else:
            receipts.pop(code,None)
        row.update(received_totals=receipts,
                   payment_difference=payment_difference(receipts,row.get('billing_totals') or {}))
    return row
