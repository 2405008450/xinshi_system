"""进账核对的进度款期次。定金、尾款及付款明细的全局行号均不占进度款期次。"""
from decimal import Decimal

from settlement_payment_plan import plan_dict


def numbered_plans(plans):
    # 新入账的期次固定。旧明细依照付款窗口的排列顺序编号，合并单元的重复投影只计一次。
    used = {p['mid_no'] for p in plans if p.get('stage_type') == 'mid' and p.get('mid_no')}
    seen = set()
    number = 1
    for plan in plans:
        if plan.get('stage_type') != 'mid' or plan.get('plan_stage') == 'final':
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
        if (payment.get('registered_link') or payment.get('stage') != 'mid'
                or payment['target'].get('plan_stage') == 'final'):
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


def payment_schedule(sources, payments, unit, code, *, shared=False):
    """以有效应收为准。约定金额不计入实收，同一结算单元多份相同计划只使用一次。"""
    sources = [value for value in sources if value]
    if not sources:
        return None
    warning = ''
    schedules = []
    for value in sources:
        try:
            plan = plan_dict(value)
        except ValueError:
            warning = '付款计划格式有误，请重新调整'
            continue
        if plan['currency'] != code:
            warning = '付款计划币种与应收币种不一致，请重新调整'
            continue
        if unit.get('missing_projects'):
            warning = '结算单元金额尚未填齐，请核实付款计划'
        elif plan['mode'] == 'once':
            plan['items'][0]['amount'] = plan['total'] = unit['amount']
        elif Decimal(plan['total']) != Decimal(unit['amount']):
            warning = '分期付款计划合计与当前应收不一致，请重新调整付款计划'
        if plan not in schedules:
            schedules.append(plan)
    if shared or len(schedules) > 1:
        warning = '付款计划对应多张单据或同一结算单元的付款计划不一致，请人工核实'
    # 中期款的编号独立于定金、尾款及付款明细的全局行号。
    slots = {}
    for number, payment in numbered_plans(payments):
        kind = payment.get('plan_stage') or payment.get('stage_type')
        slots.setdefault((kind, number), []).append(payment)
    items = []
    for index, plan in enumerate(schedules, 1):
        prefix = '付款计划' if len(schedules) == 1 else f'付款计划{index}'
        for i, item in enumerate(plan['items']):
            stage = item['stage']
            number = i if stage == 'mid' else None
            label = {'deposit':'定金', 'mid':f'中期款{number}', 'final':'尾款', 'full':'一次性付款'}[stage]
            details = slots.get((stage, number), [])
            paid = unit['full'] or any(p.get('actual_amount') is not None or p.get('incoming_matched')
                                       for p in details)
            value = dict(item, label=prefix+' · '+label, paid=paid, mid_no=number)
            if not paid and details:
                if any((p.get('currency') or 'CNY') != code or p.get('planned_amount') is not None and
                       Decimal(str(p['planned_amount'])) != Decimal(item['amount']) for p in details):
                    warning = '付款计划与原付款明细不一致，请人工核实'
                if number and details[0].get('id'):
                    value['payment_id'] = str(details[0]['id'])
            items.append(value)
    projected = {p['incoming_fingerprint'] for p in payments if p.get('incoming_fingerprint')}
    return dict(items=items, warning=warning, projected=projected)


def manual_schedule(unit, amount):
    """给人工查询提供所有可选的同额期次。没有计划的单元仍沿用原进度款选项。"""
    if not unit.get('plan_items') or unit.get('plan_warning'):
        return
    hits = [item for item in unit['plan_items'] if not item['paid'] and Decimal(item['amount']) == amount]
    mids = [item for item in hits if item['mid_no']]
    if mids:
        unit['mid_options'] = [{key: item[key] for key in ('mid_no', 'payment_id') if key in item}
                               for item in mids]
    if len(hits) == 1:
        item = hits[0]
        if item['stage'] == 'final' and amount != Decimal(unit['remaining']):
            unit['plan_warning'] = '前期款尚未收齐，请人工核实尾款'
        elif not (unit['paid'] and item['stage'] == 'deposit'):
            unit['matched_stage'] = item['stage']


def selected_installment(target, stage, amount):
    """仅为实际选中的期次写入核对依据。其他计划金额不存入流水快照。"""
    items = target.pop('plan_items', [])
    target.pop('matched_stage', None)
    if target.pop('plan_warning', None):
        return
    for item in items:
        if (item['stage'] == stage and item['mid_no'] == target.get('mid_no')
                and not item['paid'] and Decimal(item['amount']) == amount):
            target.update(match_basis=item['label'], matched_stage=stage, plan_stage=stage,
                          remaining_after=format(max(0, Decimal(target['remaining'])-amount),'.2f'))
            return
