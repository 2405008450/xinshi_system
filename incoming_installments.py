"""进账核对的进度款期次。定金、尾款及付款明细的全局行号均不占进度款期次。"""
from decimal import Decimal


def numbered_plans(plans):
    # 新入账的期次固定。旧明细依照付款窗口的排列顺序编号，合并单元的重复投影只计一次。
    used = {p['mid_no'] for p in plans if p.get('stage_type') == 'mid' and p.get('mid_no')}
    seen = set()
    number = 1
    for plan in plans:
        if plan.get('stage_type') != 'mid':
            yield None, plan
            continue
        identity = plan.get('incoming_fingerprint') or plan.get('id')
        if identity:
            if identity in seen:
                continue
            seen.add(identity)
        current = plan.get('mid_no')
        if not current:
            while number in used:
                number += 1
            current = number
            number += 1
        yield current, plan


def open_installments(plans, occupied, row, unit_key=None):
    """从未实收且金额、币种相符的计划中选择。另提供续期和撤销后空出的期次。"""
    slots = {n: p for n, p in numbered_plans(plans) if n}
    # 部分结算单元只能读取原付款计划，补上未投影的进账，已关联的原付款不再计一次。
    projected = {p.get('incoming_fingerprint') for p in slots.values()}
    for payment in occupied:
        if payment.get('registered_link') or payment.get('stage') != 'mid':
            continue
        if payment.get('account', 'gz_gf') + ':' + payment['fingerprint'] in projected:
            continue
        target = payment['target']
        number = target.get('mid_no') or max(slots, default=0) + 1
        slots[number] = {'actual_amount': payment['amount']}
    options = []
    numbers = set(range(1, max(slots, default=0) + 2))
    current = row.get('target') or {}
    if current.get('key') == unit_key and current.get('mid_no'):
        numbers.add(current['mid_no'])
    for number in sorted(numbers):
        plan = slots.get(number)
        if plan is not None:
            if plan.get('actual_amount') is not None or plan.get('incoming_matched'):
                continue
            if (plan.get('currency') or 'CNY') != (row.get('currency') or 'CNY'):
                continue
            if plan.get('planned_amount') is not None and Decimal(str(plan['planned_amount'])) != Decimal(row['amount']):
                continue
        option = {'mid_no': number}
        if plan and plan.get('id'):
            option['payment_id'] = str(plan['id'])
        options.append(option)
    return options
