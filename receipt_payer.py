"""进账原表和客户档案共用的名称比较规则，保留原始文字用于显示和查重。"""
import re
import unicodedata


_PREFIX = re.compile(r'^(?:[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002fa1f]{8}|[a-z]{12})')
_MASK = re.compile(r'[*•●□█�×?]')


def clean(value):
    return ''.join(unicodedata.normalize('NFKC', str(value or '')).split())


def client_key(name):
    return clean(name).casefold()


def payer_prefix(name):
    """从开头连续取字，不能跨过数字、标点或掩码凑足长度。"""
    key = client_key(name)
    if _MASK.search(key):
        return None
    match = _PREFIX.match(key)
    return match[0] if match else None
