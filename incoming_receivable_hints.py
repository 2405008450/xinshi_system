"""跨客户应收金额提示。结果不含入账签名，只能由人工重新选择客户并核实。"""
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime
from incoming_layers import date_priority, eligible_at
from chat_time import api_time
from decimal import Decimal


def amounts(unit):
    pricing = unit.get('_pricing') or {}
    received = Decimal(unit['received'])
    deposit = Decimal(unit.get('deposit_amount') or 0)
    yield '待收金额', Decimal(unit['remaining'])
    bases = [('实际结算金额' if unit.get('special') else '应收金额', unit['amount']),
             *pricing.get('bases', ())]
    if pricing.get('total') is not None:
        bases.append(('项目计费金额合计', pricing['total']))
    for label, value in bases:
        number = Decimal(str(value))
        yield label, number
        if 0 < received < number:
            yield label + '－实收金额', number - received
        if deposit != received and 0 < deposit < number:
            yield label + '－已付定金', number - deposit
    for _, order, _, value in pricing.get('items', ()):
        yield (order + ' 项目计费金额').strip(), Decimal(str(value))
    schedule = pricing.get('schedule') or {}
    for item in schedule.get('items', ()):
        if not item['paid']:
            yield '付款计划·' + item['label'] + ('（待调平）' if schedule.get('warning') else ''), Decimal(item['amount'])


def build_index(units):
    from icbc_matching import currency_unit
    grouped = defaultdict(lambda: defaultdict(list))
    for raw in units:
        if raw.get('full'):
            continue
        code = raw.get('currency') or 'CNY'
        if 'balances' in raw:
            if len(raw['balances']) != 1:
                continue
            code = raw['balances'][0]['currency']
            unit = currency_unit(raw, code)
        else:
            unit = raw
        if not unit or Decimal(unit['remaining']) <= 0:
            continue
        labels = defaultdict(dict)
        for label, amount in amounts(unit):
            if amount > 0:
                labels[amount][label] = None
        for amount, names in labels.items():
            grouped[code][amount].append((unit, '、'.join(names)))
    return {code:(sorted(group),group) for code,group in grouped.items()}


def suggestions(row, units, directory, cache, *, all_hints=False):
    from incoming_payments import client_full_name
    if ('receivable_index',) not in cache:
        cache[('receivable_index',)] = build_index(units)
    numbers, groups = cache[('receivable_index',)].get(row.get('currency') or 'CNY', ([], {}))
    value = Decimal(row['amount'])
    at = datetime.fromisoformat(row['at'])
    right = bisect_left(numbers, value)
    left = right - 1
    seen, hits = set(), []
    near = 0
    while left >= 0 or right < len(numbers):
        if left >= 0 and (right == len(numbers) or value-numbers[left] <= numbers[right]-value):
            amount = numbers[left]
            left -= 1
        else:
            amount = numbers[right]
            right += 1
        gap = abs(amount-value)
        for unit, basis in groups[amount]:
            day = unit['date']
            if unit['key'] in seen or not eligible_at(row,unit,at):
                continue
            name = client_full_name(directory,unit['client'],unit.get('clientName'))
            if not name:
                continue
            seen.add(unit['key'])
            hits.append(dict(key=unit['key'],client=unit['client'],clientName=name,module=unit['module'],label=unit['label'],
                             period=unit['period'],date=day,remaining=unit['remaining'],basis=basis,
                             net_gap=format(abs(Decimal(unit['remaining'])-value),'.2f'),
                             reference=format(amount,'.2f'),gap=format(gap,'.2f'),exact=not gap))
            if gap:
                near += 1
        if not all_hints and near >= 10:
            break
    hits.sort(key=lambda hit:date_priority(api_time(at).date(),date.fromisoformat(hit['date'])))
    hits.sort(key=lambda hit:Decimal(hit['gap']))
    return hits if all_hints else hits[:len(hits)-near+10]


def explain(result, row, units, directory, cache):
    hits = suggestions(row,units,directory,cache)
    exact = sum(hit['exact'] for hit in hits)
    message = f'跨四类项目核对应收：同额 {exact} 个，近似 {len(hits)-exact} 个'
    if exact:
        message += '。金额一致，客户名称未匹配，须人工确认'
    elif hits:
        message += '。最近相差 ' + hits[0]['gap'] + '，须人工核实'
    else:
        message += '。截至交易后首个工作日，未找到同币种未结清单元'
    steps = ['未确定客户，已改按金额跨客户查询' if step=='户名未能确定客户，未核对应收金额'
             else step for step in result.get('match_details',[])]
    return dict(result, match_details=[*steps,message])
