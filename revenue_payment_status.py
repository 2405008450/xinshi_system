"""营收按项目当前收款阶段筛选，不把计划付款当成实收金额。"""
from decimal import Decimal
from business_finance_payment import registration


def payment_state(payload,received=None):
    value=registration(payload);confirmation=value['confirmation'];payments=value['payments']
    if confirmation.get('is_paid') and confirmation.get('payment_option')=='full':return 'full'
    if any(row.get('stage_type')=='final' and row.get('actual_amount') is not None for row in payments):return 'full'
    if confirmation.get('is_paid'):return 'partial'
    if any(row.get('actual_amount') is not None and Decimal(str(row['actual_amount']))>0 for row in payments):return 'partial'
    if any(Decimal(str(amount))>0 for amount in (received or {}).values()):return 'partial'
    return 'unpaid'


def matches_payment(state,condition,*,refund=False):
    if condition=='full_deposit_refund':
        return state=='full' and bool(refund)
    return condition=='all' or (state!='unpaid' if condition=='paid' else state=='full' if condition=='full' else state=='unpaid')


def board_payment_states(db,items,module,*,refund_ids=None):
    from interpretation_board_payments import ledger_units
    units,covered=ledger_units(db,items,module)
    result={}
    for uid in covered:
        related=[unit for unit in units if uid in unit['project_ids']]
        if refund_ids is not None and any(unit.get('possible_deposit_refund') for unit in related):
            refund_ids.add(uid)
        result[uid]='full' if all(unit['paid_full'] for unit in related) else 'partial' if any(unit['paid_full'] or any(Decimal(str(amount))>0 for amount in unit['received_totals'].values()) for unit in related) else 'unpaid'
    return result
