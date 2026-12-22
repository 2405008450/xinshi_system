"""中行手机版收入明细。币种只取收入金额标题，发生时间只取交易时间。"""
from hashlib import sha256
from itertools import zip_longest
import re
import unicodedata

from icbc_receipt import _amount, _time

SUPPORTED_CURRENCIES = ('CNY','USD','EUR')


def boc_fingerprint(payer, at, amount, currency):
    name = ''.join(unicodedata.normalize('NFKC', payer or '').split())
    return sha256(f'{name}|{at}|{amount}|{currency}'.encode()).hexdigest()


def _rows(table):
    # 同一单元格可含多行。保留空列以区分右侧户名的续行与下一项左侧标题。
    for line, row in enumerate(table.get('rows') or [], 1):
        columns = [str(cell.get('text') or '').splitlines() for cell in row]
        for fields in zip_longest(*columns, fillvalue=''):
            cells = [unicodedata.normalize('NFKC', value).strip() for value in fields]
            text = ' '.join(filter(None, cells))
            if text:
                yield line, re.sub(r'(?<=[一-鿿])\s+(?=[一-鿿])', '', text), cells


def _currency(title):
    tag = ''.join(title.split()).upper()
    if re.fullmatch(r'收入金额:?\((?:人民币元?|CNY|RMB)\):?', tag):
        return 'CNY'
    if re.fullmatch(r'收入金额:?\((?:美元|USD)(?:/现?[汇钞])?\):?', tag):
        return 'USD'
    if re.fullmatch(r'收入金额:?\((?:欧元|EUR)(?:/现?[汇钞])?\):?', tag):
        return 'EUR'
    return ''


def _income(text, currency):
    text = unicodedata.normalize('NFKC',text)
    if currency == 'CNY':
        return _amount(text)
    if currency not in SUPPORTED_CURRENCIES:
        return None
    # 币种只由标题决定，金额旁的符号必须与标题一致。
    token = r'(?:USD|US\$|\$|美元)' if currency == 'USD' else r'(?:EUR|€|欧元)'
    match = re.fullmatch(rf'(?:\+?\s*{token}?|{token}\s*\+)\s*([0-9][0-9.,\s]*?)\s*{token}?', text, re.I)
    return _amount(match[1]) if match else None


def _payer(rows):
    indices = [i for i,(_,text,_) in enumerate(rows) if text.startswith('对方名称')]
    if len(indices) != 1:
        return ''
    i = indices[0]
    line, text, cells = rows[i]
    parts = [text[len('对方名称'):].lstrip(' :')]
    column = next(j for j, value in enumerate(cells) if value)
    for n, text, cells in rows[i+1:]:
        if text.startswith(('对方账号','对方账户','对方开户行','交易时间','记账时间','交易流水号',
                            '交易类型','交易金额','交易摘要','交易币种','交易渠道','附言','备注')):
            break
        if n != line and any(cells[:column+1]):
            break
        parts.append(text)
    name = ''.join(''.join(parts).split())
    if name in ('查看名称','未填写','暂无') or not re.search(r'[A-Za-z0-9一-鿿]', name):
        return ''
    return name


def parse_boc(table):
    rows = list(_rows(table))
    headers = [i for i,(_,text,_) in enumerate(rows) if text.startswith('收入金额')]
    times = []
    for i, (n, text, _) in enumerate(rows):
        if not text.startswith('交易时间'):
            continue
        value = text[4:].lstrip(' :')
        # 页脚的“交易时间”为该笔交易的提交时间，OCR 可能漏掉左引号。
        # 只排除说明文字，保留无法解析的第二个时间字段供人工核实。
        description = value
        if value in ('', '”', '"') and i + 1 < len(rows):
            description += rows[i+1][1]
        if re.match(r'^["”’」』]?\s*(?:为|是|指|表示|即|与记账时间|和记账时间)', description):
            continue
        times.append((n, value))
    index = headers[0] if len(headers) == 1 else None
    title = rows[index][1] if index is not None else ''
    currency = _currency(title)
    line, raw, _ = rows[index+1] if index is not None and index+1 < len(rows) else (1,'',[])
    amount = _income(raw, currency)
    # 同一笔明细重复读到相同的有效时间，保留首次出现的原表行号。
    at = _time(times[0][1]) if times else None
    if len(times) > 1:
        if at and all(_time(value) == at for _, value in times[1:]):
            times = times[:1]
        else:
            at = None

    def right(labels):
        values = [text[len(label):].lstrip(' :') for _, text, _ in rows for label in labels if text.startswith(label)]
        return ''.join(values[0].split()) if len(values) == 1 else ''

    payer = _payer(rows)
    account = right(('对方账号','对方账户'))
    serial = right(('交易流水号','银行流水号','流水号','交易序号'))
    result = dict(line=line, payer=payer, currency=currency, date_only=False,
                  counterparty=account if re.search(r'[0-9]', account) else '', serial=serial,
                  boc_evidence=dict(title=title, amount=raw, time=times[0][1] if len(times)==1 else '',
                                    time_line=times[0][0] if len(times)==1 else None,
                                    amount_line=line if raw else None))
    if at:
        result['at'] = at
    elif len(times)>1:
        result['ocr_time_text'] = ' / '.join(value for _, value in times if value)
    if len(headers) > 1:
        issue = '收入金额标题重复，无法确定金额和币种'
    elif len(times) > 1:
        issue = '交易时间识别结果不一致（原表第 ' + '、'.join(str(n) for n, _ in times) + ' 行）'
    elif any(t.startswith('支出金额') for _, t, _ in rows):
        issue = '识别到支出金额，无法确认收支方向'
    elif not currency:
        issue = '收入金额标题的币种缺失或无法识别，仅支持人民币、美元和欧元'
    elif not amount:
        issue = '收入金额下方未识别到币种一致的有效正数'
    elif not at:
        issue = '交易时间缺失、无效或晚于当前时间'
    else:
        yield dict(result, amount=amount, fingerprint=boc_fingerprint(payer,at,amount,currency))
        return
    if amount and currency and len(headers)==1 and not any(t.startswith('支出金额') for _,t,_ in rows):
        result['ocr_income'] = amount
    yield dict(result, reason='中行' + issue + '，需人工核实')
