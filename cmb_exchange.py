"""招行人民币进账的外币候选参考价。只读取公司汇率，不改变原币应收和实付。"""
from bisect import bisect_right
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from annotation_progress_time import business_datetime
from currency_settings import CurrencyRateAudit, snapshot


def _business_day(day):
    if isinstance(day, str):
        day = datetime.fromisoformat(day)
    if isinstance(day, datetime):
        return business_datetime(day).date()
    if isinstance(day, date):
        return day
    raise ValueError('请提供有效的交易日期')


def _rate(value):
    try:
        rate = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('缺少有效的人民币汇率') from None
    if not rate.is_finite() or not 0 < rate <= 1000000 or rate.as_tuple().exponent < -8:
        raise ValueError('缺少有效的人民币汇率')
    return rate


def _reference(item):
    if isinstance(item, dict):
        try:
            return _business_day(item.get('reference_date')), format(_rate(item.get('rate')), 'f')
        except (ValueError, OverflowError):
            pass
    return None


def _history(db):
    cached = db.info.get('cmb_rate_history')
    if cached and cached[0] is db.get_transaction():
        return cached[1]
    settings = snapshot(db)
    current = {code: _reference(settings['rates'].get(code)) for code in ('USD', 'EUR')}
    values = {code: {} for code in current}
    if settings.get('ready') and settings['revision']:
        # 只读本次快照以内的版本。同日反复调整时采用最后保存的版本。
        query = (db.query(CurrencyRateAudit.changes)
                 .filter(CurrencyRateAudit.revision <= settings['revision'])
                 .order_by(CurrencyRateAudit.revision))
        for changes, in query:
            for change in changes:
                code = change.get('currency')
                if code not in values:
                    continue
                for key in ('before', 'after'):
                    if item := _reference(change.get(key)):
                        values[code][item[0]] = item[1]
    for code, item in current.items():
        if item:
            values[code][item[0]] = item[1]
    history = {code: (sorted(rows), rows, current[code]) for code, rows in values.items()}
    db.info['cmb_rate_history'] = db.get_transaction(), history
    return history


def exchange_rates(db, day):
    """按 UTC+8 交易日向前查最近的参考日期。无同期记录时沿用公司当前参考值及其原日期。"""
    day = _business_day(day)
    result = {}
    for code, (days, rates, current) in _history(db).items():
        pos = bisect_right(days, day)
        if pos:
            ref = days[pos - 1]
            result[code] = dict(rate=rates[ref], day=ref.isoformat())
        elif current:
            result[code] = dict(rate=current[1], day=current[0].isoformat())
    return result


def convert(amount, rate):
    """1 单位外币兑人民币，保留汇率原精度，最后按分四舍五入。"""
    factor = _rate(rate.get('rate') if isinstance(rate, dict) else rate)
    try:
        value = Decimal(str(amount))
        if value.is_finite():
            return format((value * factor).quantize(Decimal('.01'), rounding=ROUND_HALF_UP), '.2f')
    except InvalidOperation:
        pass
    raise ValueError('请提供有效的外币金额')
