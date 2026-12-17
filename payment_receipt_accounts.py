"""从收款截图提取带标签的账户及交易信息，仅供展示和检索，不参与交易识别或入账。"""
import re

from payment_receipt_remarks import (
    _FIELD, _FIELD_HEADER, _FIELD_START, _MARK, _boundary, _lines,
)


_ROLE = (r'(?:(?:付款|收款|汇款|打款|支付|转账|转入|转出|入账|汇入|汇出|交易对手|交易对方|交易|对手|对方|'
         r'本人|本方|我方|我的|本次|用户|客户|商户|公司|个人|支付宝|微信)(?:方|人)?(?:银行)?|银行)?')
_ACCOUNT = _ROLE + r'(?:账(?:户|号)(?:名称|名|号码|号)?|开户名|户名|卡号)'
_INFO = r'(?:(?:交易|业务)?摘要|(?:交易)?类型|(?:交易)?渠道(?:/场所)?)'
_INFO_LABEL = re.compile(_INFO)
_LABEL = re.compile(_ACCOUNT + '|' + _INFO)
# 仅合并标签内的 OCR 字间空格，不跨越字段和值之间的制表符。
_SPACED_LABEL = re.compile(r'(?<!\S)(?:' + re.sub('[一-鿿]', lambda m: m[0] + ' *', _LABEL.pattern) + ')')
_PARTY_ID = re.compile(r'(?:交易)?对(?:方|手)(?:银行)?(?:账户|账号|卡号)')
_PARTY_NAME = re.compile(r'(?:交易)?对(?:方|手)(?:银行)?(?:户名|开户名|账户名|账户名称)')
_OTHER = r'(?:' + _FIELD + r'|账户余额|账号余额|操作|复制|用途|明细|开户行|交易卡种|商品名称)'
_TOKEN = re.compile(r'(?:^|[\s;；]|(?<=\d))(?:(?P<label>' + _ACCOUNT +
                    r')(?!\s*(?:余额|类型|管理|信息|详情|设置|状态|币种|开户行|备注|列表|/))|'
                    r'(?P<info>' + _INFO + r')(?!\s*(?:操作|备注|附言|用途|/))|' +
                    _OTHER + r'(?=$|[\s:：\d]))[ :：]*')
_SKIP = re.compile(r'^(?:查看|点击|复制|展开|隐藏|显示|操作|更多|明细|选择|请输入|暂无|未填写|未设置|'
                   r'温馨提示|不适用|付款备注|备注|附言|交易成功|支付成功)|'
                   r'^[-—–/·]+$|^\d{1,2}:\d{2}')
_ACCOUNT_META = re.compile(r'^(?:余额|账[户号]\s*(?:余额|类型|状态|币种|管理))')
_NON_ACCOUNT = re.compile(r'^(?:请?点击|请?查看|复制|操作|用途)')
# “摘要 | 转账 | 备注”中间的转账属于摘要，不与下一格合成“转账备注”。
_REMARK = re.compile(_MARK.pattern.replace(r'\s*', ' *'))
_NOTE = re.compile(r'(?:^|[\s;；])(?:凭证|业务|付款人|付款方|客户)?(?:备注|附言)(?:信息|内容)?[:：]?\s*')
_PLACEHOLDER = re.compile(r'无|暂无|无内容|未提供|未识别|无数据|未填写|不详|未知|空|选填|请选择|N/?A|null|none|[*＊·. …]+', re.I)


def _clean(value, label):
    value = ' '.join(value.strip(' \t:：;；').split())
    value = re.sub(r'\s*(?:复制|点击查看|查看账号|查看账户|查看完整账号)$', '', value).strip()
    if not value or _PLACEHOLDER.fullmatch(value) or _SKIP.search(value) or _boundary(value):
        return ''
    if not _INFO_LABEL.fullmatch(label) and (_FIELD_START.match(value) or _ACCOUNT_META.match(value)):
        return ''
    return value


def _pairs(rows):
    """一笔内的标签在值左侧或上方。备注、交易时间和操作控件终止取值。"""
    pending = None
    ignore_rest = skip_note_value = False
    for subline, text in _lines(rows):
        if skip_note_value and not re.match(_INFO, text):
            skip_note_value = False
            ignore_rest = True
            continue
        if subline and ignore_rest:
            continue
        ignore_rest = skip_note_value = False
        if _NON_ACCOUNT.match(text):
            pending = None
            ignore_rest = True
            continue
        text = re.sub(r' *[/／] *', '/', text.replace('帐', '账'))
        text = _SPACED_LABEL.sub(lambda m: ''.join(m[0].split()) + (' ' if m[0][-1].isspace() else ''), text)
        remark = _REMARK.search(text) or _NOTE.search(text)
        if remark:
            skip_note_value = not text[remark.end():].strip()
            text = text[:remark.start()]
            ignore_rest = True
        if not text:
            pending = None
            continue
        tokens = []
        for token in _TOKEN.finditer(text):
            if token['info'] and text[:token.start()].rstrip().endswith(('账户','账号')):
                continue
            if tokens and tokens[-1]['info']:
                raw = text[tokens[-1].end():token.start()].strip()
                # “摘要：转入 对方账户”等是摘要原文。只有值之后独立成列的标签才算另一个字段。
                if token['label'] and (not raw or text[token.start()] not in '\t;；'):
                    continue
                if not raw and token[0].strip() in ('收入', '支出'):
                    continue
            tokens.append(token)
        if pending and not tokens and (value := _clean(text, pending)):
            yield pending, value
        pending = None
        for i, token in enumerate(tokens):
            label = token['label'] or token['info']
            if not label:
                continue
            end = tokens[i+1].start() if i+1 < len(tokens) else len(text)
            raw = text[token.end():end].strip()
            if not raw and i == len(tokens)-1 and not remark:
                pending = label
            elif value := _clean(raw, label):
                yield label, value


def _header(row):
    labels = [''.join(cell.split()).replace('帐', '账').replace('／','/').strip('↑↓→←▲▼⇅↕φ:：') for cell in row]
    columns = {i: label for i, label in enumerate(labels) if _LABEL.fullmatch(label)}
    fields = sum(bool(_FIELD_HEADER.fullmatch(label) or _MARK.fullmatch(label))
                 for i, label in enumerate(labels) if i not in columns)
    if not fields and len(columns) < sum(bool(label) for label in labels):
        return None  # “交易摘要 | 代付 | 交易类型 | 转账”是并排的两组明细，不是表头。
    if fields + len(columns) >= 2 and not any(re.search(r'\d', label) for label in labels):
        return columns
    return None


def attach_accounts(table, entries, *, auto=True, account=None):
    """按原表行号补全账户字段，保留本人、收付款方和交易账户各自的原标签。"""
    cells = table.get('rows') or []
    rows = [[str(c.get('text') or '') for c in row] for row in cells]
    by_line = {}
    for entry in entries:
        entry['transaction_accounts'] = ''
        entry['transaction_fields'] = []
        if 0 < (entry.get('line') or 0) <= len(rows):
            by_line[entry['line']] = entry
    if not by_line:
        return

    fields = {line: [] for line in by_line}
    groups = {line: [] for line in by_line}
    detail = len(by_line) == 1 and (
        account in ('zzf_icbc', 'zzf_boc', 'ljq_boc', 'zzf_abc', 'shop')
        or any(cell.strip() in ('收支详情', '收入详情', '交易详情', '收款详情', '支付金额')
               for row in rows for cell in row))
    columns = active = None
    for line, row in enumerate(rows, 1):
        header = None if detail or active else _header(row)
        if header is not None:
            columns, width = header, len(row)
            active = None
            continue
        if line in by_line and cells[line-1] and (original := cells[line-1][0].get('ocr_lines')):
            groups[line].extend(original)
        if columns is not None:
            # 平安网银的“对方账号/户名”是组合列，不按两个独立字段读取。
            if line in by_line and len(row) == width:
                for col, label in columns.items():
                    raw = re.sub(r'^' + label + r'\s*[:：]\s*', '', row[col].strip())
                    if value := _clean(raw, label):
                        fields[line].append((label, value))
            continue
        text = '\t'.join(cell.strip() for cell in row if cell.strip())
        if not text:
            continue
        if detail:
            active = next(iter(by_line))
        elif line in by_line and auto:
            active = line
        elif _boundary(text):
            active = line if line in by_line else None
        owner = active or (line if not auto and line in by_line else None)
        if owner:
            groups[owner].append(row)
            if not active and line < len(rows) and _LABEL.fullmatch(text.rstrip(' :：')):
                groups[owner].append(rows[line])
    for line, entry in by_line.items():
        fields[line].extend(_pairs(groups[line]))
        counterparty = ''.join(str(entry.get('counterparty') or '').split())
        payer = str(entry.get('payer') or '').strip()
        unique = {}
        for label, value in fields[line]:
            compact = ''.join(value.split())
            if _PARTY_NAME.fullmatch(label) and value == payer:
                continue
            unique.setdefault((label, compact), value)
        entry['transaction_fields'] = [dict(label=label, value=value) for (label, _), value in unique.items()]
        entry['transaction_accounts'] = '\n'.join(
            f'{label}：{value}' for (label, compact), value in unique.items()
            if not (_PARTY_ID.fullmatch(label) and compact == counterparty))
