"""公司支付宝余额明细，一笔收入占两行，金额行与下一行的交易时间成对读取。"""
from hashlib import sha256
import re

from icbc_receipt import _lines, _time
from receipt_amount import amount as _amount, split_receipt_amount
from receipt_payer import payer_prefix


_STAMP = re.compile(
    r'(?<!\d)20\d{2}[-./年]\d{1,2}[-./月]\d{1,2}日?[\sT]*'
    r'\d{1,2}[:时]\d{2}(?:[:分]\d{2}秒?|分)?(?![\d:])')
_OUTGOING = re.compile(r'支出|转出|提现|退款|付款给|付款码|消费|合计|汇总|余额')
_ICON = r'(?:[Qq?¥￥]\s*)?'
_QR_INCOMPLETE = re.compile(r'^'+_ICON+r'收钱码收款\s*[-−–—]?\s*来\s*')
_OTHER_CREDIT = re.compile(r'^'+_ICON+r'([一-鿿]{0,14}银行转账|转账收入|转账到账|转入|其他收入|转账)\s*(\+\s*¥?\s*[\d,.]+)$')
_DEBIT = re.compile(r'[-−–—]\s*[¥$€]?\s*\d')
_REDACTED = re.compile(r'[•●×□…?]|\.{2,}|[¥$€]|(?:USD|EUR|美元|欧元)', re.I)


def _timestamp(text):
    if '来自' in text or '收钱码收款' in text:
        return None
    # OCR 可能把日期和小时粘连，也可能把余额、左侧图标识别到同一行。
    text = re.sub(r'\s*([-./年月:时分秒])\s*', r'\1', text.partition('余额')[0])
    stamps = _STAMP.findall(text)
    return _time(stamps[0]) if len(stamps) == 1 else None


def _transaction(line, text, below):
    # 只取姓名右侧收入，绝不用下行的余额、月度合计或其他流水补全。
    text = text.partition('余额')[0].strip()
    prefix, marker, body = text.partition('来自')
    if _OUTGOING.search(prefix) or _DEBIT.search(body or text):
        return None
    if not marker:
        # 截图打码时可能只剩“收钱码收款-来”和金额。保留证据，但不能自动匹配。
        if '收钱码收款' not in prefix or '来' not in prefix or '+' not in prefix:
            return None
        # 只在收钱码的固定前缀后容忍漏读“自”，不能把任意含“来”的备注当户名。
        missing = _QR_INCOMPLETE.match(prefix)
        body = prefix
        if missing:
            candidate = prefix[missing.end():]
            raw_name, income = split_receipt_amount(candidate)
            compact = ''.join(raw_name.split())
            if (income.startswith('+') and not _OUTGOING.search(candidate)
                    and re.fullmatch(r'[一-鿿A-Za-z*]+(?:[.·][一-鿿A-Za-z*]+)*', compact)
                    and len(compact) >= 2):
                marker, body = '来', candidate
    body = body.lstrip(' :')
    name, money = split_receipt_amount(body)
    payer = ''.join(name.split()) if marker else ''
    amount = _amount(money)
    at = _timestamp(below)
    row = dict(line=line, payer=payer, currency='CNY', counterparty='', serial='', date_only=False)
    if amount:
        row['amount'] = amount
    if at:
        row['at'] = at
    issues = []
    # 星号的个数和位置都参与姓名匹配，至少要有一个可见的汉字或字母。
    visible = len(re.findall(r'[一-鿿A-Za-z]', payer))
    if '*' in payer:
        valid_name = visible > 0 and re.fullmatch(r'[一-鿿A-Za-z*]+', payer)
    else:
        valid_name = visible >= 2
    visible_name = payer.rstrip('.…') if payer_prefix(payer) else payer
    if not marker or not valid_name or _REDACTED.search(visible_name):
        issues.append('“来自”后的客户名称缺失或不完整')
    elif '*' in payer:
        row['masked_payer'] = True
    if not amount or text.count('来自') > 1:
        issues.append('收入金额缺失或不明确')
    if not at:
        issues.append('下一行交易时间缺失、无效或晚于当前时间')
    if issues:
        if not at and '来自' not in below and '收钱码收款' not in below:
            fragment = below.partition('余额')[0].strip()
            if re.search(r'20\d{2}[-./年]|\d[:时]', fragment):
                row['ocr_time_text'] = fragment
        if not amount:
            row['ocr_amount_text'] = money
        if not payer and '收钱码收款' in text:
            row['ocr_payer_text'] = re.sub(r'^.*?收钱码收款\s*[-−–—]?\s*来自?', '', name).strip()
        row.update(alipay_evidence=True, reason='支付宝' + '、'.join(issues) + '，需人工核实')
    else:
        row['fingerprint'] = sha256(f'{payer}|{at}|{amount}'.encode()).hexdigest()
    return row


def parse_alipay(table):
    """按 OCR 原表行号定位。缺失或有歧义的“来自”明细保留可读信息，交由人工核实。"""
    lines = list(_lines(table))
    entries = {}
    for i, (line, text) in enumerate(lines):
        below = lines[i + 1][1] if i + 1 < len(lines) else ''
        if '来自' in text or '收钱码收款' in text:
            row = _transaction(line, text, below)
        else:
            # 无付款方的转入可为自有资金，保留原文但不生成自动入账指纹。
            credit = _OTHER_CREDIT.fullmatch(text)
            if not credit or _OUTGOING.search(text):
                continue
            amount, at = _amount(credit[2]), _timestamp(below)
            if not amount or not at:
                continue
            row = dict(line=line, payer='', currency='CNY', counterparty='', serial='',
                       amount=amount, at=at, date_only=False, alipay_evidence=True,
                       alipay_other_income=credit[1], name_review=True,
                       reason='支付宝其他收入（'+credit[1]+'），请人工核实是否为客户付款')
        if row is None:
            continue
        if line in entries:
            row = dict(line=line, payer='', currency='CNY', counterparty='', serial='', date_only=False,
                       alipay_evidence=True, reason='支付宝同一行识别到多笔交易，需人工核实')
        entries[line] = row
    yield from entries.values()
