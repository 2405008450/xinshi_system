"""按结算单元比较进账。单项金额只用来定位，收款仍挂在原结算单元上。"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from chat_time import api_time
from decimal import Decimal


def pricing(unit, members, code, bases, projects):
    """仅在本次查询中缓存金额，避免把整份价格资料写入截图历史。"""
    statement = bool(unit.get('statement_totals'))
    items = []
    for member in members:
        uid = str(member['id'])
        totals = member.get('billing_totals') or {}
        if set(totals) != {code} or totals[code] is None:
            continue
        child = getattr(projects.get(uid), 'sub_client_id', None)
        items.append((uid, member.get('order_no') or '', str(child or ''), Decimal(str(totals[code]))))
    complete = len(items) == len(unit['ledger_root_ids']) and bool(items)
    return dict(statement=statement, items=items, bases=bases,
                total=sum(item[-1] for item in items) if complete else None)


def restrict_payer(option, directory, uid):
    """合并单有多个子客户时，不能拿另一个子客户的单项自动入账。"""
    key = str(uid)
    if key not in getattr(directory, 'roots', {}) or '_pricing' not in option:
        return option
    prices = option['_pricing']
    items = [item for item in prices['items'] if item[2] == key or directory.parents.get(item[2]) == key]
    return dict(option, _pricing=dict(prices, items=items))


def _hit(prices, due, received, amount, occupied):
    """返回层级、依据、单项标识、订单号。必须先跨全部结算单元比层级，再处理同层重名。"""
    statement = prices.get('statement')
    if due == amount:
        return (1, '有效对账单最终金额', '', '') if statement else (4, '结算单元应收合计', '', '')
    total = prices.get('total')
    if amount == total:
        return (2 if statement else 4, '项目计费金额合计', '', '')
    used = {r['target'].get('matched_root') for r in occupied}
    matched = [item for item in prices.get('items', ()) if item[-1] == amount]
    if matched:
        for root, number, _, _ in matched:
            if root not in used:
                return (3 if statement else 5, '项目计费金额', root, number)
        return (3 if statement else 5, '该项目已有收款', '', '')
    if received > 0:
        if amount + received == due:
            return (6, '应收金额－实收金额', '', '')
        for label, base in prices.get('bases', ()):
            if amount + received == base:
                return (6, label+'－实收金额', '', '')
    return None


def _current(option, occupied, code):
    # 本张图内的前几笔还没有写入数据库，不能重复叠加历史进账或只关联的手工实付。
    new = [r for r in occupied if r.get('_batch_credit') and not r.get('registered_link')
           and r['target']['key'] == option['key'] and (r.get('currency') or 'CNY') == code]
    if not new:
        return option
    received = Decimal(option['received']) + sum(Decimal(r['amount']) for r in new)
    current = dict(option, paid=True, received=format(received,'.2f'),
                   remaining=format(max(0, Decimal(option['amount'])-received),'.2f'),
                   full=option['full'] or any(r.get('stage','full') in ('full','final') for r in new),
                   has_progress=True, deposit_currency=code,
                   prior_at=max([option.get('prior_at') or '', *[r['at'] for r in new]]))
    if all(r['target'].get('plan_stage') == 'deposit' for r in new):
        current['has_progress'] = option.get('has_progress',False)
        for key in ('deposit_amount','incoming_deposit_amount'):
            current[key] = format(Decimal(option.get(key) or 0)+received-Decimal(option['received']),'.2f')
        current['prior_received'] = current['received']
    return current


def _plan_hits(row, option, active, amount, remaining, schedule):
    """计划按阶段和中期款序号占用。同图尚未写库的前一笔也占用对应期次。"""
    code = row.get('currency') or 'CNY'
    used = {(r['target'].get('plan_stage') or r.get('stage','full'), r['target'].get('mid_no'))
            for r in active}
    # 未出单时先收款，出单后 key 会变化。仅认可已带入当前有效单、母订单集合不变的原流水。
    previous_keys = {p['target']['key'] for p in active if option.get('board') and not p['target'].get('board')
                     and p['target'].get('key') and p.get('fingerprint')
                     and p['target'].get('module') == option.get('module')
                     and set(p['target']['roots']) == set(option['roots'])
                     and p.get('account','gz_gf')+':'+p['fingerprint'] in schedule.get('projected',())}
    allowed_keys = previous_keys | {option['key']}
    # 撤销前期收款后，尾款暂按部分收款展示。补回原流水时允许恢复先后顺序。
    restores_tail = any(p['target'].get('plan_stage') == 'final' and p.get('stage') == 'mid'
                        and p['at'] > row['at'] for p in active)
    hits = []
    for item in schedule['items']:
        stage, number = item['stage'], item['mid_no']
        if item['paid'] or (stage,number) in used or Decimal(item['amount']) != amount:
            continue
        review = schedule['warning']
        if (option.get('deposit_currency', code) != code
                or any(p['target'].get('key') not in allowed_keys or (p.get('currency') or 'CNY') != code
                       or p.get('stage', 'full') in ('full','final') for p in active)):
            review = '已有收款所属单元或币种不同，请人工核实'
        elif not restores_tail and option.get('prior_at') and (
                datetime.fromisoformat(option['prior_at']) > datetime.fromisoformat(row['at'])):
            review = '已收款的交易先后顺序需人工核实'
        elif stage == 'final' and amount != remaining:
            review = review or '尾款命中付款计划，但前期款尚未收齐或与实收不符，请人工核实'
        elif stage in ('mid','deposit') and (amount > remaining or amount == remaining and not restores_tail):
            review = review or '本期金额达到或超过有效待收，请人工核实'
        elif stage == 'deposit' and option['paid'] and not restores_tail:
            review = review or '该结算单元已有付款登记，请人工核实定金'
        elif not Decimal(option['received']) and (option['paid'] or active):
            review = review or '已有付款登记，保留原记录，请人工核实'
        target = {k:v for k,v in option.items() if k != '_pricing'}
        target.update(match_basis=item['label'], plan_stage=stage, matched_stage=stage,
                      remaining_after=format(max(0,remaining-amount),'.2f'))
        if number:
            target['mid_no'] = number
            if item.get('payment_id'):
                target['mid_payment_id'] = item['payment_id']
        if stage == 'final':
            target['prior_incoming'] = format(sum((Decimal(p['amount']) for p in active), Decimal(0)),'.2f')
            if previous_keys:
                target['prior_unbilled'] = sorted(previous_keys)
        hits.append((target,review))
    return hits


@lru_cache(maxsize=2048)
def workday_window(day):
    """按香港业务日计算，周末保留在连续查询区间内。"""
    start = end = day
    for _ in range(2):
        start -= timedelta(days=1)
        while start.weekday() >= 5:
            start -= timedelta(days=1)
    end += timedelta(days=1)
    while end.weekday() >= 5:
        end += timedelta(days=1)
    return start, end


def date_priority(day, candidate):
    start,end = workday_window(day)
    group = 0 if start <= candidate <= day else 1 if day < candidate <= end else 2
    return group, abs((candidate-day).days)


def eligible_at(row, original, at=None):
    """来单日和建单日均不得晚于交易后首个工作日，含当天全天。"""
    day = api_time(at or datetime.fromisoformat(row['at'])).date()
    return eligible_on(day, original)


def eligible_on(day, original):
    end = workday_window(day)[1]
    return (original.get('date','') <= end.isoformat()
            and (not original.get('created') or api_time(datetime.fromisoformat(original['created'])).date() <= end))


def ranked_matches(row, options, previous, *, require_unique=False, manual=False):
    """按层挑选可登记的款项。差额只用同币种的实收，预定付款不冲减应收。"""
    from incoming_payments import prior_match, PROGRESS_REVIEW
    amount = Decimal(row['amount'])
    code = row.get('currency') or 'CNY'
    at = datetime.fromisoformat(row['at'])
    by_root = defaultdict(list)
    for payment in previous:
        if payment.get('target') and not payment.get('excluded'):
            for root in payment['target']['roots']:
                by_root[root].append(payment)
    choices, skipped, installments = defaultdict(list), [], []
    for original in options:
        if not eligible_at(row, original, at):
            continue
        occupied = list({id(p):p for root in original['roots'] for p in by_root.get(root, ())}.values())
        option = _current(original, occupied, code)
        due = Decimal(option['amount'])
        received = Decimal(option.get('received') or '0')
        if due <= 0 or amount <= 0:
            continue
        prices = option.get('_pricing', {})
        schedule = prices.get('schedule')
        active = [p for p in occupied if not p.get('registered_link')]
        remaining = due-received
        if schedule and not option.get('full') and remaining > 0 and received >= 0:
            if any(item['stage'] != 'full' and Decimal(item['amount']) == amount for item in schedule['items']):
                hits = _plan_hits(row, option, active, amount, remaining, schedule)
                if hits:
                    installments.extend(hits)
                else:
                    # 已收期次不能再按同额项目、小计或差额重复收款。
                    skipped.append((0, {k:v for k,v in option.items() if k != '_pricing'}))
                continue
        hit = _hit(prices, due, received, amount, occupied)
        if not hit:
            continue
        level, basis, root, number = hit
        target = {k:v for k,v in option.items() if k != '_pricing'}
        if (option.get('full') or remaining <= 0 or received < 0
                or any(p['target']['key'] != option['key'] or (p.get('currency') or 'CNY') != code
                       or p.get('stage', 'full') in ('full','final') for p in active)):
            skipped.append((level,target))
            continue
        prior = prior_match(row, option, occupied)
        review = ''
        if prior == 'progress':
            review = PROGRESS_REVIEW
        elif prior == 'deposit':
            target['possible_deposit_refund'] = True
        elif (not received and (option['paid'] or occupied)) or basis == '该项目已有收款':
            skipped.append((level,target))
            continue
        elif received and (option.get('deposit_currency', code) != code
                or not root and option.get('prior_at') and datetime.fromisoformat(option['prior_at']) > at):
            review = '已收款的币种或交易先后顺序需人工核实'
        elif amount != remaining and (not root or amount > remaining):
            review = f'{basis}命中 {code} {amount:.2f}，与有效待收 {code} {remaining:.2f} 不一致，请人工核实'
        if prior == 'deposit' or not received and amount == due:
            stage = 'full'
        elif amount == remaining:
            # 撤销过的前序项目款重新入账时，原尾款会随之恢复，不能再生成第二笔尾款。
            restores_tail = any(p.get('stage') == 'mid' and p['target'].get('prior_incoming')
                                and p['at'] > row['at'] for p in active)
            stage = 'mid' if restores_tail else 'final'
        else:
            stage = 'mid'
        if option.get('missing_projects'):
            # 已填小计不代表最终应收；同金额有完整匹配时优先完整单元。
            stage = 'mid'
            if basis == '结算单元应收合计':
                basis = '已填项目小计'
        if '_pricing' in option:
            if schedule and not schedule['warning'] and any(
                    item['stage'] == 'full' and Decimal(item['amount']) == amount for item in schedule['items']):
                target['plan_stage'] = 'full'
                basis = '付款计划 · 一次性付款'
            target.update(match_level=level, match_basis=basis, matched_stage=stage,
                          remaining_after=format(max(0,remaining-amount),'.2f'))
            if root:
                target.update(matched_root=root, matched_order=number)
            if stage == 'final':
                # 以后撤销前一笔时，尾款不能独自维持整单已付状态。
                target['prior_incoming'] = format(sum((Decimal(p['amount']) for p in active), Decimal(0)), '.2f')
        choices[level + (6 if option.get('missing_projects') else 0)].append((target,review))
    if installments or any(o.get('plan_stage') for group in choices.values() for o,_ in group):
        candidates = installments + [hit for group in choices.values() for hit in group]
        possible = [target for target,_ in candidates]
        if len(candidates) > 1 and not manual:
            return [], possible, '同金额命中多个付款期次或结算单元，请人工选择'
        available = [target for target,reason in candidates if not reason]
        return available, possible, '' if available else candidates[0][1]
    if not choices:
        return [], [o for _,o in skipped], ''
    level = min(choices)
    hits = choices[level]
    available = [o for o,reason in hits if not reason]
    possible = [o for o,_ in hits] + [o for rank,o in skipped if rank == level]
    if require_unique and available:
        keys = {o['key'] for o in possible}
        if len(keys) > 1:
            return [], possible, f'同名母子客户有 {len(keys)} 个同额结算单元，请人工选择'
        available = available[:1]
    return available, possible, '' if available else hits[0][1]
