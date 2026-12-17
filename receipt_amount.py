"""收款截图的人民币金额格式。仅接受正向收入，保留分，不四舍五入。"""
from decimal import Decimal
import re
import unicodedata


CURRENCY = r'(?:人民币元?|CNY|RMB|¥)'
_MONEY = re.compile(
    rf'(?:\+?{CURRENCY}?|{CURRENCY}\+)'
    r'([0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})(\.[0-9]{1,2}0*)?'
    r'(?:元|人民币元?|CNY|RMB)?', re.I)


def amount(text, *, check_grouping=False, allow_zero=False):
    text = unicodedata.normalize('NFKC', text)
    # 不拼接两段独立的数字，不用余额、手续费或任意一处金额补齐另一处。
    if re.search(r'[0-9]\s+[0-9]', text):
        return None
    text = re.sub(r'^\((?:人民币元?|元|CNY|RMB)\):?', '', ''.join(text.split()), flags=re.I)
    if check_grouping:
        # 仅工行有两处独立金额可交叉验证小数点与千分逗号混淆。
        text = re.sub(r'\.(?=[0-9]{3}(?:\.[0-9]{3})*\.[0-9]{2}(?![0-9.]))', ',', text)
    match = _MONEY.fullmatch(text)
    if not match:
        return None
    value = Decimal(match[1].replace(',', '') + (match[2] or ''))
    return format(value, '.2f') if allow_zero or value > 0 else None


# 先确定金额的起点，再交给 amount() 整段校验，不从错误金额末尾截取一个“有效”数值。
_START = re.compile(
    rf'(?:{CURRENCY}|[+−–—-])(?=\s*(?:{CURRENCY}|[+−–—\d$€-]))'
    r'|(?<!\S)\d[\d,.\s]*(?:元)?$', re.I)


def split_receipt_amount(text):
    """分开姓名和右侧金额，同时保留币种及正负号（包括 ￥+、+￥ 和分列符号）。"""
    text = unicodedata.normalize('NFKC', text).strip()
    match = _START.search(text)
    if not match:
        return text, ''
    return text[:match.start()].strip(), text[match.start():]
