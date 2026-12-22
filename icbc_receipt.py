"""工行手机版收支详情。只从两处独立金额及交易时间明确的一张图生成一笔进账。"""
from datetime import datetime
from hashlib import sha256
from itertools import zip_longest
import re
import unicodedata

from chat_time import BUSINESS_TIMEZONE, now
from receipt_amount import amount as _amount


_STAMP = re.compile(
    r'(20[0-9]{2})[-./年]([0-9]{1,2})[-./月]([0-9]{1,2})(?:日\s*|\s+|T)'
    r'([0-9]{1,2})[:时]([0-9]{2})(?:[:分]([0-9]{2})秒?|分)?')


def _lines(table):
    # Paddle 有时将同一行的标签和值合并，也可能将连续几行放进一个带换行的单元格。
    for n, row in enumerate(table.get('rows') or [], 1):
        columns = [str(cell.get('text') or '').splitlines() for cell in row]
        for parts in zip_longest(*columns, fillvalue=''):
            text = unicodedata.normalize('NFKC', ' '.join(parts)).strip()
            if text:
                yield n, re.sub(r'(?<=[一-鿿])\s+(?=[一-鿿])', '', text)


def _right(lines, labels):
    result = []
    for n, text in lines:
        for label in labels:
            if text.startswith(label):
                result.append((n, text[len(label):].lstrip(' :')))
                break
    return result


def _time(text):
    text = re.sub(r'\s*([-./年月:时分秒])\s*', r'\1', text)
    # 无空隔时只接受日、小时均为两位，不能把「1 日 14 时」拆成「11 日 4 时」。
    text = re.sub(r'^(20[0-9]{2}[-./][0-9]{2}[-./][0-9]{2})(?=[0-9]{2}:)', r'\1T', text)
    match = _STAMP.fullmatch(text)
    if not match:
        return None
    try:
        when = datetime(*(int(v or 0) for v in match.groups()), tzinfo=BUSINESS_TIMEZONE)
    except ValueError:
        return None
    return when.isoformat() if when <= now() else None


def parse_icbc(table):
    """保留表内原行号及核对证据，人工待核实行没有可供自动匹配的指纹。"""
    lines = list(_lines(table))
    titles = [i for i, (_, text) in enumerate(lines) if '收支详情' in text]
    detail = []
    if len(titles) == 1:
        below = lines[titles[0] + 1:]
        if below and below[0][1] in ('人民币', '人民币元', '收入', '收入金额'):
            below = below[1:]
        detail = below[:1]
    transaction = _right(lines, ('交易金额',))
    times = _right(lines, ('交易时间',))

    def single(items):
        return items[0][1] if len(items) == 1 else ''

    payer = ''.join(single(_right(lines, ('对方户名','对方名称','付款人户名','付款人姓名'))).split())
    account = single(_right(lines, ('对方账号','对方卡号')))
    serial = single(_right(lines, ('交易流水号','银行流水号','流水号','交易序号')))
    raw_detail, raw_transaction = single(detail), single(transaction)
    first, second = _amount(raw_detail), _amount(raw_transaction)
    summaries = _right(lines, ('业务摘要',))
    outgoing = any(re.search(r'支出|转出|借方|付款成功|汇出', text) for _, text in lines)
    if (not (first and second) and not outgoing and '+' in raw_detail
            and single(summaries) in ('他行汇入', '跨行汇入', '本行汇入')):
        # 仅纠正千分位标点。两处均须完整到分，保留原始 OCR 文本供复核。
        digits = re.sub(r'[^0-9]', '', raw_detail)
        if digits == re.sub(r'[^0-9]', '', raw_transaction) and not digits.startswith('0'):
            left = _amount(raw_detail, check_grouping=True)
            right = _amount(raw_transaction, check_grouping=True)
            if left and left == right and digits == left.replace('.', ''):
                first, second = left, right
    at = _time(single(times))
    result = dict(line=(transaction or detail or times or [(1, '')])[0][0], payer=payer,
                  counterparty=account, serial=serial, date_only=False,
                  icbc_detail_amount=first, icbc_transaction_amount=second,
                  icbc_evidence={key:[dict(line=n, text=t) for n,t in items] for key,items in
                                 [('detail',detail),('transaction',transaction),('time',times),('summary',summaries)]})
    if at:
        result['at'] = at
    if any(len(items) > 1 for items in (titles, transaction, times)):
        issue = '识别到多组收支详情、交易金额或交易时间，请每张截图保留一笔交易'
    elif (outgoing
          or any(t.upper() not in ('人民币','人民币元','CNY','RMB') for _,t in _right(lines, ('币种','交易币种')))):
        issue = '未确认是人民币收入'
    elif not first or not second:
        missing = '、'.join(label for label,v in [('收支详情下方金额',first),('交易金额右侧数值',second)] if not v)
        issue = missing + '未识别为有效正数'
    elif first != second:
        issue = '收支详情金额与交易金额不一致'
    elif not at:
        result['ocr_income'] = first
        issue = '交易时间缺失、无效或晚于当前时间'
    else:
        result.update(amount=first, fingerprint=sha256(f'{payer}|{at}|{first}'.encode()).hexdigest())
        yield result
        return
    yield dict(result, reason='工行' + issue + '，需人工核实')
