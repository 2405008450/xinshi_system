"""招行手机流水，按截图中的年月、日期分区和每笔下方的时间还原进账。"""
from datetime import datetime
from hashlib import sha256
import re

from chat_time import BUSINESS_TIMEZONE, now
from icbc_receipt import _lines
from receipt_amount import amount as _amount, split_receipt_amount


_MONTH = re.compile(r'^(20\d{2})[-./年](\d{1,2})月?(?![\d./月-])')
_DAY = re.compile(r'^(?:(20\d{2})[-./年])?(\d{1,2})[-./月](\d{1,2})日?(?!\d)')
_CLOCK = re.compile(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?![:\d])')
_ACCOUNT = re.compile(r'(?:\s+|^)[\d*]{4,}\.{2,}$')


def _transaction(line, text, day, below):
    # 左侧 ¥ 是图标。姓名与金额间可能还有独立的卡号片段，不能并入对方姓名。
    body = text.removeprefix('¥').strip()
    left, money = split_receipt_amount(body)
    payer = ''.join(_ACCOUNT.sub('', left).split())
    amount = _amount(money) if '+' in money else None
    times = _CLOCK.findall(below)
    row = dict(line=line, payer=payer, currency='CNY', counterparty='', serial='', date_only=not times)
    if amount:
        row['amount'] = amount
    issue = ''
    if not text.startswith('¥') or not payer or not re.search(r'[一-鿿A-Za-z]', payer):
        issue = '未识别到人民币图标右侧的对方户名'
    elif not amount or re.search(r'[-−–—¥$€]|美元|欧元|USD|EUR', payer):
        issue = '未识别到户名右侧的人民币正向收入'
    elif not day:
        issue = '缺少明确的交易日期或标题年月不一致'
    elif len(times) > 1 or below.count(':') != sum(2 if s else 1 for _, _, s in times):
        issue = '交易时间不明确'
    else:
        try:
            hour, minute, second = times[0] if times else ('0', '0', '0')
            at = datetime(*day, int(hour), int(minute), int(second or 0), tzinfo=BUSINESS_TIMEZONE)
            if at > now():
                raise ValueError
        except ValueError:
            issue = '交易日期或时间无效或晚于当前时间'
        else:
            row['at'] = at.isoformat()
            row['fingerprint'] = sha256(f"{payer}|{row['at']}|{amount}".encode()).hexdigest()
    if issue:
        row['reason'] = f'招行{issue}，需人工核实'
    return row


def parse_cmb(table):
    """一张图可含多笔，保留各笔金额在原表中的行号。日期可共用，时分仅属于紧邻的交易。"""
    lines = list(_lines(table))
    month = day = None
    entries = {}
    for i, (line, text) in enumerate(lines):
        compact = ''.join(text.split())
        date = _DAY.match(compact)
        title = _MONTH.match(compact)
        if date:
            year, m, d = date.groups()
            if year:
                day = int(year), int(m), int(d)
            elif month and int(m) == month[1]:
                day = (*month, int(d))
            else:
                day = None
        elif title:
            month = tuple(map(int, title.groups()))
            day = None
        elif re.fullmatch(r'\d{1,2}日', compact):
            day = (*month, int(compact[:-1])) if month else None
        elif re.match(r'^\d{1,4}[-./年月]', compact):
            # 日期部分读错时不能沿用上一笔的日期。
            day = None
        elif text.startswith('¥') or '+¥' in compact:
            if line in entries:
                entries[line] = dict(line=line, payer='', currency='CNY', counterparty='', serial='',
                                     reason='招行同一行识别到多笔交易，需人工核实')
                continue
            below = lines[i + 1][1] if i + 1 < len(lines) else ''
            if '¥' in below or _DAY.match(below) or _MONTH.match(below):
                below = ''
            entries[line] = _transaction(line, text, day, re.sub(r'\s*:\s*', ':', below))
    yield from entries.values()
    if not entries:
        yield dict(line=1, payer='', currency='CNY', counterparty='', serial='',
                   reason='招行未识别到人民币进账明细，需人工核实')
