"""只给进账核对详情分组、排序，不决定入账或分派。"""
import re
from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal

from chat_time import api_time, now
from incoming_layers import workday_window


def uses_ranked_dates(row):
    from icbc_matching import COMPANY, PERSONAL
    return row.get('account') in PERSONAL or row.get('account') in COMPANY


def lacks_payer_name(row):
    from icbc_matching import ACCOUNT, SHOP
    return row.get('account') in (ACCOUNT, SHOP)


def business_day(value):
    try:
        return api_time(datetime.fromisoformat(value)).date()
    except (ValueError, TypeError, OverflowError):
        return None


def _time_evidence(row):
    raw = row.get('ocr_time_text')
    if not raw:
        for key in ('shop_evidence', 'icbc_evidence', 'boc_evidence', 'abc_evidence'):
            raw = (row.get(key) or {}).get('time')
            if raw:
                break
    if isinstance(raw, list):
        raw = ' / '.join(str(v['text']) for v in raw if isinstance(v, dict) and v.get('text'))
    return str(raw or '').strip()


def comparison_day(row):
    """只供候选比对，绝不回填 at、交易指纹或入账凭证。"""
    if row.get('at'):
        return business_day(row['at'])
    raw = _time_evidence(row)
    if ' / ' in raw:
        return None
    match = re.fullmatch(r'(20\d{2})[-./年](\d{1,2})[-./月](\d{1,2})日?(?:[ T]*\d{1,2}:[^\s]*)?', raw)
    if not match:
        return None
    try:
        day = date(*map(int, match.groups()))
    except ValueError:
        return None
    limit = business_day(row.get('processed_at')) or now().date()
    return day if day <= min(limit, now().date()) else None


def comparison_clock(row):
    if row.get('at'):
        return None
    raw = _time_evidence(row)
    if re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?', raw):
        return raw.zfill(8 if raw.count(':') == 2 else 5)
    return None


def clock_distance(clock, stamp):
    """只有钟点时比较表盘时间，不推断日期。"""
    def seconds(t):
        return t.hour*3600 + t.minute*60 + t.second
    return abs(seconds(time.fromisoformat(clock)) - seconds(stamp))


def timing(day, start, end, interval):
    """以半天为单位计算到区间中心的距离，保留偶数天区间的半日差。"""
    if not day:
        return None, '交易日期待核实'
    try:
        first = date.fromisoformat(start)
        last = date.fromisoformat(end) if interval else first
        if last < first:
            raise ValueError
    except (TypeError, ValueError):
        return None, '日期待核实'
    if interval:
        if not first <= day <= last:
            return None, f'交易日期不在 {first} 至 {last} 区间内'
        gap = abs((first-day).days + (last-day).days)
        return gap, f'符合付款区间 {first} 至 {last}，距区间中心 {gap/2:g} 天'
    gap = abs((first-day).days)
    return (gap*2 if gap <= 5 else None), f'{first}，相差 {gap} 个自然日，' + ('符合 5 天内' if gap <= 5 else '超过 5 天')


def proof_recommendation_key(row, day, item):
    """前三推荐和讨论选人共用。无时间点时只按自然日距离排序。"""
    from icbc_matching import _matches_account
    from payment_proof_comparison import PROOF_WINDOW_SECONDS
    proof = item['proof']
    gap = proof.get('gap')
    days = None
    if proof.get('mode') == 'A':
        days = int(bool(proof.get('cross_day')))
    elif day and proof.get('mode') != 'B':
        start = proof.get('day') or item.get('start_date')
        end = item.get('end_date') if not proof.get('day') and item.get('is_range') else start
        try:
            first, last = date.fromisoformat(start), date.fromisoformat(end)
            if first <= last:
                days = max(0, (first-day).days, (day-last).days)
        except (TypeError, ValueError):
            pass
    if days is None and gap is None and (clock := comparison_clock(row)) and proof.get('at'):
        try:
            gap = clock_distance(clock, api_time(datetime.fromisoformat(proof['at'])))
        except (TypeError, ValueError):
            pass
    amount = proof.get('amount')
    if proof.get('kind') == 'amount' or not amount or (
            row.get('amount') and Decimal(str(amount)) != Decimal(str(row['amount']))):
        tier = 6
    elif days is None:
        tier = 5
    elif days:
        tier = 4
    elif gap is None:
        tier = 2
    else:
        tier = 1 if gap <= PROOF_WINDOW_SECONDS else 3
    same = bool(item.get('method') and _matches_account(row, item))
    distance = gap if gap is not None else (days or 0)*86400
    return [tier, int(not same), float(proof.get('delta') or 0), int(gap is None and days is None), distance]


def registration(row, day, payment):
    from icbc_matching import _matches_account
    start, end = payment.get('start_date'), payment.get('end_date')
    distance, hint = timing(day, start, end, payment.get('is_range', bool(end and end != start)))
    method = payment.get('method')
    same = bool(method and _matches_account(row, payment))
    label = ('支付方式一致' if same else '支付方式不一致') + ' · ' + method if method else '支付方式未登记，无法核实'
    return dict(payment, method_same=same, method_hint=label, distance=distance, date_hint='付款登记 · '+hint)


def project_date(day, created):
    created = business_day(created)
    if not day or not created:
        return None, None, '建单日期待核实' if not created else '交易日期待核实'
    start, end = workday_window(day)
    delta = (created-day).days
    difference = '建单与交易同日' if not delta else f'建单比交易{"早" if delta < 0 else "晚"} {abs(delta)} 个自然日'
    if created < start:
        return 'F', abs(delta), difference+'，早于交易前第 2 个工作日'
    if created == day:
        return 'C', 0, difference
    if created < day:
        return 'D', abs(delta), difference+'，交易日前 2 个工作日内'
    if created <= end:
        return 'E', delta, difference+'，交易后 1 个工作日内'
    return None, delta, difference+'，晚于交易后第 1 个工作日'


def ranked_details(row, details):
    from incoming_candidate_pages import similarity
    from receipt_payer import client_key
    if not uses_ranked_dates(row):
        return {}
    day = comparison_day(row)
    payments = [registration(row, day, p) for p in details['payments']]
    payments.sort(key=lambda p: (p['distance'] is None, p['distance']))

    by_key = defaultdict(list)
    units = {item['key']: item for item in details['exact']}
    for p in payments:
        by_key[p['key']].append(p)
        if p['key'] not in units:
            units[p['key']] = dict(p, registration_only=True, net_exact=False)
    ranked = []
    for key, item in units.items():
        records = by_key[key]
        same = [p for p in records if p['method_same']]
        preferred = same or records
        rule, days, difference = project_date(day, item.get('created'))
        distance = days
        hints = []
        plans = []
        for plan in item.get('schedule_dates', []):
            gap, text = timing(day, plan.get('date') or plan.get('start'), plan.get('end'), 'start' in plan)
            hints.append(('B · ' if gap is not None else '')+plan['label']+' · '+text)
            if gap is not None:
                plans.append(gap)
        if preferred and preferred[0]['distance'] is not None:
            rule, distance = 'A', preferred[0]['distance']
        elif plans:
            rule, distance = 'B', min(plans)
        ranked.append(dict(item, registrations=records, plan_hints=hints, method_same=bool(same),
                           rule=rule, distance=distance, created_gap=days, difference=difference))
    source = client_key(row.get('payer'))
    def closeness(item):
        names = [item.get('clientName'), *item.get('names', [])]
        score = item.get('name_score')
        if score is None:
            score = max(similarity(source, client_key(n)) for n in names)
        gaps = [abs(Decimal(str(balance['remaining']))-Decimal(row['amount']))
                for balance in item.get('balances', []) if balance.get('currency') == details['currency']
                and balance.get('remaining') is not None and row.get('amount')]
        return -score, min(gaps, default=Decimal('Infinity'))
    return dict(ranked=ranked, projects=sorted(details['projects'], key=closeness))
