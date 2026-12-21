"""微信收款明细。按日期区段和客户名下方的时分秒配对，保留原表行号。"""
from datetime import datetime
from hashlib import sha256
from itertools import zip_longest
import re
import unicodedata

from chat_time import BUSINESS_TIMEZONE, api_time, now
from receipt_amount import amount as _amount, split_receipt_amount


_DAY = re.compile(r'^(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日')
_CLOCK = re.compile(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$')
_IGNORE = re.compile(r'共收款|收款\d+笔|收款金额|合计|总计|总额|汇总|累计|备注|支出|退款|转出|余额|提现')


def _reference(table):
    # 历史原表以提取时的香港年月为基准，跨年查看不能改变原来的流水指纹。
    stamp = table.get('wechat_reference_at') or table.get('read_at')
    if not stamp:
        return now()
    if isinstance(stamp, str):
        try:
            stamp = datetime.fromisoformat(stamp)
        except ValueError:
            return None
    return api_time(stamp) if isinstance(stamp, datetime) else None


def _lines(table):
    for line, row in enumerate(table.get('rows') or (), 1):
        columns = [str(cell.get('text') or '').splitlines() for cell in row]
        for parts in zip_longest(*columns, fillvalue=''):
            cells = [unicodedata.normalize('NFKC', text).strip() for text in parts]
            if any(cells):
                yield line, cells


def _date(match, reference):
    if not match or not reference:
        return None
    year, month, day = match.groups()
    if not year:
        year = reference.year - int(reference.month in (1, 2) and int(month) in (11, 12))
    try:
        return datetime(int(year), int(month), int(day), tzinfo=BUSINESS_TIMEZONE)
    except ValueError:
        return None


def _transaction(line, cells, below, day, reference):
    # 姓名与下方时间在同一列。左边头像也常被 OCR 读成一两个字，不拼入姓名。
    clocks = [(i, m) for i, text in enumerate(below) if (m := _CLOCK.fullmatch(''.join(text.split())))]
    col, clock = clocks[0] if len(clocks) == 1 else (None, None)
    left = max(i for i, text in enumerate(cells) if text)
    name, money = split_receipt_amount(cells[left])
    if not money or (money[0].isdigit() and (not clock or not left)):
        return None
    # 币种、正负号、数字有时各占一列。向左取到姓名为止，不跨过时间所在列读头像。
    first = col if col is not None and len(below) > 1 else 0
    while not name and left > first:
        left -= 1
        if len(below) == 1 and not cells[left]:
            # 时间只有一格时不能定位姓名列，姓名留空也不能越过它去取左边的头像。
            break
        name, money = split_receipt_amount(cells[left] + ' ' + money)
    if not money or money[0] in '-−–—':
        return None
    # 同一姓名可能拆为“甲”“**”“乙”几格。以时间列为左界，允许星号单独偏到前一格。
    if col is not None and len(below) > 1 and col < left:
        name = ' '.join([*cells[col:left], name])
        left = col
    while left and re.fullmatch(r'(?:\*\s*)+', cells[left - 1]):
        left -= 1
        name = cells[left] + name
    # OCR 可能把头像上的文字和只剩星号的姓名合并成一格。无时间列可定位时
    # 不从星号左侧补名字。保留连续星号，避免将头像文字当成可见姓名生成候选。
    if len(below) == 1 and (masked := re.fullmatch(r'[^*]+\s+((?:\*\s*)+)', name)):
        name = masked[1]
    else:
        name = re.sub(r'^头像\s+(?=\*)', '', name)
    payer = ''.join(name.split())
    amount = _amount(money)
    row = dict(line=line, payer=payer, currency='CNY', counterparty='', serial='', date_only=False)
    # 保留户名内部空格，不能将被分隔的姓名当作连续完整包含。
    if name.strip() != payer:
        row['wechat_payer_text'] = name.strip()
    if amount:
        row['amount'] = amount
    if day and clock:
        try:
            when = day.replace(hour=int(clock[1]), minute=int(clock[2]), second=int(clock[3] or 0))
            if when <= reference:
                row['at'] = when.isoformat()
        except ValueError:
            pass
    issues = []
    if (not re.search(r'\w', payer) or re.search(r'[¥$€]|美元|欧元|USD|EUR', payer, re.I)
            or ('*' in payer and not re.search(r'[一-鿿A-Za-z]', payer))):
        issues.append('客户名称缺失或不明确')
    if not amount:
        issues.append('人民币收入金额无效')
    if not row.get('at'):
        issues.append('交易日期或时间缺失、无效或晚于提取时间')
    if issues:
        if not row.get('at'):
            parts = [day.date().isoformat()] if day else []
            parts.extend(t for t in below if re.fullmatch(r'[\d: OolI?*]+', t) and ':' in t)
            row['ocr_time_text'] = ' '.join(parts)
        if not amount:
            row['ocr_amount_text'] = money
        row.update(wechat_evidence=True, reason='微信' + '、'.join(issues) + '，需人工核实')
    else:
        row['fingerprint'] = sha256(f"{payer}|{row['at']}|{amount}".encode()).hexdigest()
    return row


def parse_wechat(table):
    reference = _reference(table)
    lines = list(_lines(table))
    entries = {}
    day = None
    for i, (line, cells) in enumerate(lines):
        text = ''.join(''.join(cells).split())
        if re.match(r'^(?:20\d{2}年)?\d{1,2}月', text):
            day = _date(_DAY.match(text), reference)
            continue
        if _IGNORE.search(text):
            continue
        below = lines[i + 1][1] if i + 1 < len(lines) else []
        row = _transaction(line, cells, below, day, reference)
        if row:
            if line in entries:
                row = dict(line=line, payer='', currency='CNY', counterparty='', serial='', date_only=False,
                           wechat_evidence=True, reason='微信同一行识别到多笔收款，需人工核实')
            entries[line] = row
    yield from entries.values()
