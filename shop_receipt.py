"""店铺公司微信收款详情。以支付金额和交易时间识别一笔收款。"""
from hashlib import sha256
from decimal import Decimal, InvalidOperation
import re

from icbc_receipt import _lines, _right, _time
from receipt_amount import CURRENCY, amount


_TITLE = re.compile(rf'支付金额(?:\((?:{CURRENCY}|元)\))?:?', re.I)
_SUCCESS = {'支付成功', '交易成功', '收款成功', '付款成功', '已支付', '已收款', '已完成'}
_FAILED = re.compile(r'(?:支付|交易|付款|收款)失败|交易关闭|已撤销|待支付|未支付|已退回|已退还|退款|支出|转出')


def _single(items):
    return items[0][1] if len(items) == 1 else ''


def _serial(lines):
    # 打码后 OCR 可能只读到一小段数字。有间隔或遮挡时不能拼成交易单号，也不用商户单号替代。
    text = _single(_right(lines, ('微信支付交易单号', '交易单号'))).removesuffix('复制').strip()
    return text if re.fullmatch(r'[0-9]{20,32}', text) else ''


def payment_difference(payment, actual):
    """缺少实付栏时沿用单金额规则。无法解析的值不能通过容差校验。"""
    if actual is None:
        return Decimal(0)
    try:
        paid, received = Decimal(str(payment)), Decimal(str(actual))
        if paid.is_finite() and received.is_finite() and min(paid, received)>0:
            return abs(paid-received)
    except InvalidOperation:
        pass
    return Decimal('Infinity')


def parse_shop(table):
    lines = list(_lines(table))
    titles = [i for i, (_, text) in enumerate(lines) if _TITLE.fullmatch(''.join(text.split()))]
    payments = [lines[i + 1] for i in titles if i + 1 < len(lines)]
    actuals = _right(lines, ('用户实付金额',))
    times = _right(lines, ('交易时间',))
    statuses = _right(lines, ('交易状态', '支付状态', '收款状态'))
    payment = amount(_single(payments))
    actual = amount(_single(actuals))
    at = _time(_single(times))
    payer = ''.join(_single(_right(lines, ('付款人姓名', '付款人户名', '对方户名', '对方名称'))).split())
    evidence = {'payment': payments, 'actual': actuals, 'time': times, 'status': statuses}
    row = dict(line=(payments or times or [(1, '')])[0][0], payer=payer, counterparty='',
               serial=_serial(lines), currency='CNY', date_only=False,
               shop_payment_amount=payment, shop_actual_amount=actual,
               shop_evidence={key: [dict(line=n, text=t) for n, t in items] for key, items in evidence.items()})
    if at:
        row['at'] = at
    elif not any(value for _, value in times):
        # 只展示交易时间标签附近的残片，支付时间、订单号、其他日期不得代替交易时间。
        fragments = []
        for i, (_, text) in enumerate(lines):
            match = re.fullmatch(r'交易时[间問问間]?\s*:?\s*(.*)', text)
            if not match:
                continue
            value = match[1] or (lines[i+1][1] if i+1 < len(lines) else '')
            if re.match(r'^(?:20\d{2}[-年./]|\d{1,2}[:时])', value):
                fragments.append(value)
        row['ocr_time_text'] = ' / '.join(fragments)
    if any(len(items) > 1 for items in (titles, actuals, times, statuses)):
        issue = '识别到多组明细，请每张截图保留一笔交易'
    elif (statuses and _single(statuses) not in _SUCCESS) or any(
            _FAILED.search(text) for _, text in lines if text not in ('发起退款', '申请退款')):
        issue = '交易状态未确认成功或存在退款、支出记录'
    elif any(not re.fullmatch(CURRENCY, text, re.I) for _, text in _right(lines, ('币种', '交易币种', '支付币种'))):
        issue = '币种未确认为人民币'
    elif not payment:
        issue = '支付金额下一行未识别到有效人民币收入'
    elif actuals and not actual:
        issue = '用户实付金额未识别为有效人民币收入'
    elif payment_difference(payment,actual) >= 1:
        issue = '支付金额与用户实付金额不一致'
    elif not at:
        row['ocr_income'] = payment
        issue = ('交易时间未通过校验，请对照原图核实日期和时分秒'
                 if _single(times) or row.get('ocr_time_text') else '未识别到交易时间，请对照原图补充')
    else:
        if difference := payment_difference(payment,actual):
            row['shop_difference'] = format(difference,'.2f')
        row.update(amount=payment, fingerprint=sha256(f'{payer}|{at}|{payment}'.encode()).hexdigest())
        yield row
        return
    yield dict(row, reason='店铺公司微信' + issue + '，需人工核实')
