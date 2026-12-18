"""笔译对账单的价格说明。账单底稿保留原有收费行，展示行只用于预览和输出。"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import re


def cents(value):
    return Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def discount_label(rate):
    return format((Decimal(str(rate)) / 10).normalize(), 'f') + '折'


def record_price(rows, item, kind, *, fixed=False):
    """保留本级折扣和原价，不能从最终收费倒推折扣。上下级各自记录一次。"""
    adjustment = item.get('total_adjustment') or {}
    currency = adjustment.get('currency') or item['currency']
    lines = [line for line in rows if line['currency'] == currency and line.get('counted_in_total', True)]
    if not lines or any(line['subtotal'] is None for line in lines):
        return
    target = lines[-1]
    if fixed:
        amount = item.get('calculated_totals_' + kind, {}).get(currency)
        if amount is not None and cents(amount) != cents(target['subtotal']):
            target['price_original'] = str(cents(amount))
    rate = adjustment.get(kind.replace('_tax', '_discount'))
    discounted = (item.get('discounted_totals') or {}).get(kind)
    if not rate or discounted is None:
        return
    # 母单折扣基数为下级实际收费（已含下级折扣和调整），不能再次对原价打折。
    if item.get('price_aggregate'):
        base = sum(cents(line['subtotal']) for line in lines if line['task_id'] != item['id']
                   or not is_delta(line))
    else:
        base = item.get('calculated_totals_' + kind, {}).get(currency)
    if base is not None:
        target.setdefault('price_discounts', []).append(
            dict(rate=rate, amount=str(cents(discounted) - cents(base)), order=item['order_no']))


def is_delta(row):
    return (row.get('basis') or '').startswith('总价调整') and row.get('unit_price') is None


def with_metric_original(row):
    """只用单据自身的工作量、计价单位和单价还原明细，旧单缺少依据时保留已有小计。"""
    if ('price_original' in row or not row.get('counted_in_total', True)
            or not (row.get('basis') or '').startswith(('客户统计 · ', '我司统计 · '))
            or any(row.get(key) is None for key in ('quantity', 'unit_price', 'unit_size', 'subtotal'))):
        return row
    try:
        size = Decimal(str(row['unit_size']))
        if size <= 0:
            return row
        original = cents(Decimal(str(row['unit_price'])) * Decimal(str(row['quantity'])) / size)
        if original.is_finite() and original != cents(row['subtotal']):
            return {**row, 'price_original': str(original)}
    except ArithmeticError:
        pass
    return row


def breakdown(rows):
    """使用当次单据的有效金额，局部调价、历史版本和已拆出的任务不查询当前项目价格。"""
    lines = [row for row in rows if row.get('counted_in_total', True)]
    if not lines or any(row.get('subtotal') is None for row in lines):
        return None
    original = final = Decimal('0.00')
    discounts = []
    has_detail = False
    for row in lines:
        value = cents(row['subtotal'])
        final += value
        discounts.extend(row.get('price_discounts') or [])
        if is_delta(row):
            # 旧版底稿把百分数 90 写成“90折”。只在有原始折扣标识时恢复。
            match = re.fullmatch(r'总价调整（(\d{2})折）', row['basis'])
            if match and not row.get('price_discounts'):
                discounts.append(dict(rate=int(match[1]), amount=str(value), order=row['order_no']))
            continue
        has_detail = True
        original += cents(row.get('price_original', value))
    if not has_detail or (not discounts and original == final):
        return None
    return original, discounts, final


def parent_price(row, members):
    """只显示母订单时保留同一份价格说明，不沿用首个子项的折扣。"""
    row.pop('price_original', None)
    row.pop('price_discounts', None)
    if row.get('counted_in_total') and (info := breakdown(map(with_metric_original, members))):
        original, discounts, _ = info
        row.update(price_original=str(original), price_discounts=discounts)


def summary_rows(lines, info):
    original, discounts, final = info
    first = lines[0]
    task_ids = list(dict.fromkeys(uid for line in lines for uid in line.get('task_ids', [line['task_id']])))
    keys = ('root_id', 'task_id', 'order_no', 'billing_month', 'currency', 'unit_label',
            'origin_client_id', 'origin_client_name', 'settlement_period_number')
    common = {key:first[key] for key in keys if key in first}
    common.update(task_ids=task_ids, project_name='', language_pair='', quantity=None, unit_price=None,
                  unit_size='1', basis='', remarks='', received_date=None, pricing_mode='summary')
    def emit(kind, label, value, index=0):
        uid = f"price:{first['line_id']}:{first['currency']}:{kind}:{index}"
        return dict(common, line_id=uid, _row_id=uid, price_summary=kind, price_label=label,
                    subtotal=format(value, '.2f'), counted_in_total=kind == 'final')

    yield emit('original', '原价合计', original)
    intermediate = original
    for index, entry in enumerate(discounts):
        delta = cents(entry['amount'])
        intermediate += delta
        label = '折扣（' + discount_label(entry['rate']) + '）'
        if len(discounts) > 1:
            label = entry['order'] + ' · ' + label
        yield emit('discount', label, delta, index)
    if discounts:
        yield emit('discounted', '折后金额', intermediate)
    if final != intermediate:
        yield emit('adjustment', '金额调整', final - intermediate)
    yield emit('final', '本项目合计', final)


def present(rows):
    """方向合并前还原每一行的原价，按项目、月份及币种分别计算，汇总行不参与方向合并。"""
    groups = defaultdict(list)
    for index, line in enumerate(rows):
        if not line.get('root_id') or not line.get('currency'):
            continue
        key = (line['root_id'], line.get('origin_client_id'), line.get('billing_month'), line['currency'])
        groups[key].append(index)
    changes = {}
    for indexes in groups.values():
        lines = [with_metric_original(rows[i]) for i in indexes]
        if not any('price_original' in r or r.get('price_discounts') or is_delta(r) for r in lines):
            continue
        info = breakdown(lines)
        if not info:
            continue
        for i, line in zip(indexes, lines):
            if is_delta(line):
                changes[i] = []
            elif line.get('counted_in_total', True):
                changes[i] = [dict(line, price_detail=True, counted_in_total=False,
                                   subtotal=line.get('price_original', line['subtotal']))]
            else:
                changes[i] = [dict(line, price_detail=True, subtotal=None)]
        changes[indexes[-1]].extend(summary_rows(lines, info))
    if not changes:
        return rows
    return [entry for i,row in enumerate(rows) for entry in changes.get(i, [row])]
