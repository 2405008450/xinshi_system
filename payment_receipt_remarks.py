"""从还原的 OCR 表取流水备注，不参与金额识别、身份去重或自动匹配。"""
from itertools import zip_longest
import re


_LABEL = (r'(?:(?:付\s*款|收\s*款|汇\s*款|支\s*付|转\s*账|转\s*帐|打款|对方|交\s*易|银行|'
          r'商户|客户|用户|订单|业务|本人|我的|汇入|汇出|资金|汇兑|转入|转出|微信|支付宝)\s*(?:方|人)?\s*)?'
          r'(?:备\s*注|附\s*言|用\s*途)(?:信息|内容)?')
_MARK = re.compile(r'(?:^|[\s;；，,]|(?<=\d))(?P<label>' + _LABEL + ')' +
                   r'(?!名|栏|为空|功能|设置|修改|说明|提示|仅|最多|不超过|为选填)(?:[ \t]*[:：])?[ \t]*')
_HEADER = re.compile(_LABEL + r'(?:[/／、]' + _LABEL + ')*')
_MERGED = re.compile(r'(?=.*(?:备注|附言|用途))(?=.*(?:摘要|操作))(?:' + _LABEL + r'|(?:交易)?摘要|操作|[/／、])+')
_FIELD = (r'(?:交易|记账|入账|收款|到账|付款|转账|汇款|支付|订单|银行)(?:时间|日期|编号|流水号|单号|账号|'
          r'金额|状态|币种|渠道|方式|类型|摘要|详情|信息|账户|号)|(?:对方|收款人|付款人)(?:账号|户名|名称|姓名|卡号|账户|银行)|'
          r'收入金额|支出金额|金额|余额|币种|摘要|操作|流水号|收入|支出|借贷标志|账户名称|客户名称|付款人|收款人|序号|日期')
_ACCOUNT_FIELD = (r'(?:(?:本人|本方|我方|我的|客户|公司|个人|对方|对手|交易对方|交易对手|'
                  r'付款|收款|转账|汇款|支付|转入|转出|入账)(?:人|方)?)?(?:银行)?'
                  r'(?:[账帐](?:户|号)(?:名称|名|号码|号|余额)?|卡号|户名|开户名|开户行)')
_FIELD_START = re.compile(r'^(?:' + _FIELD + '|' + _ACCOUNT_FIELD + r')(?=$|[\s:：\d（(*])')
_FIELD_HEADER = re.compile(r'(?:' + _FIELD + r')(?:[（(][^()（）]+[）)])?')
_NEXT_FIELD = re.compile(r'(?:\t| +)(?:' + _FIELD + '|' + _ACCOUNT_FIELD + r')(?=[:：\s]|$)|(?:交易摘要|摘要|操作)[:：]')
_NO_VALUE = re.compile(
    r'[-—–/·]+|(?:无|暂无|未填写|未添加)(?:' + _LABEL + r')?|'
    r'(?:请|点击)?(?:添加|填写|修改|编辑|输入|选择|查看)(?:' + _LABEL + r'|详情)?|'
    r'[（(]?(?:选填|可选|非必填|仅自己可见|限\d+字)[）)]?|温馨提示[:：].*|(?:请勿|请不要)在.*填写.*')
_BREAK = re.compile(
    r'^(?:(?:\d{4}[-./年])?\d{1,2}[-./月]\d{1,2}日?(?:$|星期|周)|\d{1,2}日$|'
    r'共(?:收款|收入|支出)?\d+笔|合计|总计|累计|收入详情|收支详情|交易详情|收钱码收款|来自|'
    r'查看(?:详情|账单|记录|回单|电子回单|账号|账户)|复制|返回|更多服务|温馨提示|常见问题|对本笔|对此订单|如有疑问|注[:：]|提示[:：])')
_MONEY = re.compile(r'(?:[￥¥$€+＋][\d,]+(?:\.\d+)?|[\-−][\d,]+\.\d{2})(?:元)?$')


def _value(text):
    text = ' '.join(_NEXT_FIELD.split(text, 1)[0].strip(' \t:：;；').split())
    return '' if _NO_VALUE.fullmatch(text) else text


def _lines(rows):
    for row in rows:
        for i, parts in enumerate(zip_longest(*(s.splitlines() for s in row), fillvalue='')):
            text = '\t'.join(p.strip() for p in parts if p.strip())
            if text:
                yield i, text


def _boundary(text):
    compact = ''.join(text.split())
    return _BREAK.match(compact) or _MONEY.search(compact)


def _remark_lines(rows):
    for row in rows:
        # 长附言右栏折行时，Paddle 可能把每一行还原成一行独立的表格。
        indented = len(row)>1 and not row[0].strip()
        for i,text in _lines([row]):
            yield bool(i or indented),text


def _remark_items(lines):
    """同格、左侧或上一行的真实标签和内容。只在原行右栏续行时延长同一项。"""
    items = []
    active = None
    for wrapped, text in _remark_lines(lines):
        markers = list(_MARK.finditer(text))
        if not markers:
            if (active is None or (active['value'] and not wrapped) or _boundary(text)
                    or _FIELD_START.match(text) or re.match(r'^\d{1,2}[:：]\d\d', text)
                    or (not wrapped and re.match(r'^[^:：]{1,12}[:：]', text))):
                active = None
                continue
            if value := _value(text):
                active['value'] = (active['value'] + '\n' + value).strip()
            else:
                active = None
            continue
        for j, marker in enumerate(markers):
            raw = text[marker.end():markers[j+1].start() if j+1 < len(markers) else None]
            active = None
            value = _value(raw)
            if not _FIELD_START.match(raw) and (value or not raw.strip()):
                active = dict(label=''.join(marker['label'].split()),value=value)
                items.append(active)
    return items


def _store(entry, items):
    # OCR 可能把一处内容折行。只在去重时归并空白，显示保留首格原文。
    labels, values = {}, {}
    for item in items:
        if item['value']:
            key = ' '.join(item['value'].split())
            labels.setdefault((item['label'],key),item)
            values.setdefault(key,item['value'])
    entry['transaction_remark_items'] = list(labels.values())
    entry['transaction_remark'] = '\n'.join(values.values())


def extract_remarks(lines):
    entry = {}
    _store(entry,_remark_items(lines))
    return entry['transaction_remark']


def _table_rows(rows, by_line, *, pingan_web):
    """明确的表头优先按列取值，跳过出账等没有生成流水的行，避免向上串单。"""
    columns = None
    for line, row in enumerate(rows, 1):
        labels = [''.join(cell.split()).strip('↑↓→←▲▼⇅↕φ:：') for cell in row]
        # 只认独立的用途列。早期原表中「用途 摘要 操作」挤在同一格，不能当成备注。
        headers = [i for i,label in enumerate(labels) if _HEADER.fullmatch(label)]
        fields = sum(bool(_FIELD_HEADER.fullmatch(label)) for label in labels)
        merged = any(_MERGED.fullmatch(label) for label in labels)
        unknown = sum(bool(label) for label in labels) - len(headers) - fields
        new_header = (merged or (fields and headers and (fields >= 2 or unknown <= 1))
                      or (len(headers) >= 2 and not unknown) or (columns is not None and fields >= 2))
        if new_header and not any(re.search(r'\d', label) for label in labels):
            # 跨页遇到没有备注列的新表头时，不能沿用上一页的列号。
            columns = {i:labels[i] for i in headers}
            width = len(row)
            continue
        if columns and line in by_line:
            if pingan_web and len(row) != width:
                continue  # 表头分列但内容行仍合并时，不推测合并格里的用途范围。
            notes = []
            for i,label in columns.items():
                if i < len(row):
                    content = row[i].strip()
                    note = extract_remarks([[content]]) if _MARK.match(content) else content
                    if note and not _NO_VALUE.fullmatch(note):
                        notes.append(dict(label=label,value=note))
            _store(by_line[line],notes)
    return columns is not None


def attach_remarks(table, entries, *, auto=True, account=None):
    """按 OCR 的 1 起始行号原地补备注。未启用解析器时每个非空行均有一个占位条目。"""
    cells = table.get('rows') or []
    rows = [[str(cell.get('text') or '') for cell in row] for row in cells]
    by_line = {}
    for entry in entries:
        entry['transaction_remark'] = ''
        entry['transaction_remark_items'] = []
        if 0 < (entry.get('line') or 0) <= len(rows):
            by_line[entry['line']] = entry
    pingan_web = account == 'sz_pa_web' if account is not None else table.get('layout') == 'pingan_web'
    if not by_line or _table_rows(rows, by_line, pingan_web=pingan_web):
        return

    # 单笔详情的金额行可能在备注后面。多笔明细严格以每一笔的起点划分。
    detail = len(by_line) == 1 and any(
        s.strip() in ('收支详情', '收入详情', '交易详情', '明细查询') for row in rows for s in row)
    groups = {}
    active = None
    for line, row in enumerate(rows, 1):
        text = '\t'.join(s.strip() for s in row if s.strip())
        if not text:
            continue
        if detail:
            active = next(iter(by_line))
        elif line in by_line and (auto or not _MARK.search(text) and _MONEY.search(''.join(text.split()))):
            active = line
        elif not _MARK.search(text) and _boundary(text):
            active = None
        owner = active if active else (line if not auto and line in by_line else None)
        if owner:
            groups.setdefault(owner, []).append(row)
            if not active and _MARK.search(text) and line < len(rows) and not _MARK.search('\t'.join(rows[line])):
                groups[owner].append(rows[line])
    for line, entry in by_line.items():
        # 平安手机表中姓名/尾号/时间已压缩为一行，原始行仅保留本笔 OCR 文字。
        original = cells[line-1][0].get('ocr_lines') if cells[line-1] else None
        _store(entry,_remark_items(original or groups.get(line, [])))
