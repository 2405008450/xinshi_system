"""农行手机银行「明细查询」。仅从本笔交易的指定字段读取人民币进账。"""
from hashlib import sha256
import re

from boc_receipt import _rows
from icbc_receipt import _right, _time
from receipt_amount import amount as parse_amount
from receipt_payer import payer_prefix


def _payer(rows):
    indexes = [i for i, (_,text,_) in enumerate(rows) if text.startswith('对方户名')]
    if len(indexes) != 1:
        return ''
    i = indexes[0]
    _, text, cells = rows[i]
    column = next(j for j, value in enumerate(cells) if value)
    parts = [text[4:].lstrip(' :')]
    for _, text, cells in rows[i+1:]:
        if any(cells[:column+1]) or text.startswith(('对方','交易','本次余额','账户余额','附言','用途','备注')):
            break
        parts.append(text)
    name = ''.join(''.join(parts).split())
    # 被遮挡的姓名仍可在原表核实，但不可作为完整客户名登记。
    if (name in ('查看名称','未填写','暂无','查看详情') or not re.search(r'[一-鿿a-zA-Z]', name)
            or re.search(r'[*•●□█�]', name)
            or (re.search(r'\.{2}|…', name) and not payer_prefix(name))):
        return ''
    return name


def parse_abc(table):
    rows = list(_rows(table))
    lines = [(line,text) for line,text,_ in rows]
    amounts = _right(lines, ('交易金额',))
    times = _right(lines, ('交易时间',))
    accounts = _right([(n,t) for n,t in lines if not t.startswith(('对方账户名','对方账户余额'))],
                      ('对方账户','对方账号'))
    currencies = _right(lines, ('交易币种','币种','交易币别','币别'))
    directions = _right(lines, ('交易方向','收支方向','收支类型','借贷标志','交易类型','交易摘要'))
    raw = amounts[0][1] if len(amounts) == 1 else ''
    stamp = times[0][1] if len(times) == 1 else ''
    account = ''.join(accounts[0][1].split()) if len(accounts) == 1 else ''
    account = re.sub(r'(?:复制|查看详情)$', '', account)
    payer = _payer(rows)
    # 涂抹后户名可能只剩一两个汉字，账号也只剩几位数字与 OCR 残字。
    # 此时保留原表供核实，不能将残字当作完整客户名直接入账。
    if len(payer) <= 2 and re.fullmatch(r'\d{1,4}[^0-9*]+',account):
        payer = ''
    amount, at = parse_amount(raw), _time(stamp)
    line = (amounts or times or [(1, '')])[0][0]
    result = dict(line=line, payer=payer, currency='CNY', date_only=False, serial='',
                  counterparty=account if re.search(r'\d',account) else '',
                  abc_evidence=dict(amount=raw,time=stamp))
    if at:
        result['at'] = at
    elif len(times)>1:
        result['ocr_time_text'] = ' / '.join(value for _, value in times if value)
    # 农行仅写「交易金额」，不从余额、附言或其他数字推断付款方向。
    if any(len(values)>1 for values in (amounts,times,accounts,_right(lines,('对方户名',)))):
        issue = '请仅保留一笔交易明细'
    elif any(''.join(value.split()).upper() not in ('人民币','人民币元','CNY','RMB') for _,value in currencies):
        issue = '未确认是人民币交易'
        result['currency'] = ''
    elif (any(text.startswith(('支出金额','转出金额')) for _,text in lines)
          or any(re.search(r'支出|转出|借方|消费|付款成功|^借$', value) for _,value in directions)):
        issue = '支出交易不能登记为进账'
    elif not amount or ('+' not in raw and not any(
            value in ('收入','收款','转入','贷方','贷') for _,value in directions)):
        issue = '交易金额缺失、无效或无法确认是人民币收入'
    elif not at:
        result['amount'] = amount
        issue = '交易时间缺失、无效或晚于当前时间'
    else:
        yield dict(result, amount=amount, fingerprint=sha256(f'{payer}|{at}|{amount}'.encode()).hexdigest())
        return
    yield dict(result, reason='农行' + issue + '，需人工核实')
