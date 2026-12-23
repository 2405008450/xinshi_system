"""交叉匹配中的客户名候选，绝不扩展自动入账、分派或同额命中的客户集合。"""
import re
from collections import defaultdict

from receipt_payer import client_key, payer_prefix
from incoming_candidate_pages import ordered_similarity

_NUMBER = re.compile(r'(?:[(][0-9]+[)])+$')
_PUNCTUATION = str.maketrans('', '', ".,-‐‑–—'’·、。")
_ENGLISH = re.compile('[a-z]{3,}')


def normalized(key):
    return _NUMBER.sub('', key).translate(_PUNCTUATION)


def compare(source, body, key, other):
    if not body or not other:
        return 0, ''
    if source == key:
        return 1, '全称一致'
    if body == other:
        return 1, '忽略编号或标点后一致'
    score = ordered_similarity(body, other, minimum=.5)
    short, long = sorted((body, other), key=len)
    if _ENGLISH.fullmatch(short) and short in long:
        return score, '英文姓名主体包含'
    return score, '按字符顺序相似'


def project_names(row, directory, owners, cache):
    from incoming_payments import client_root
    from incoming_comparison_dates import lacks_payer_name
    source = client_key(row.get('payer'))
    if lacks_payer_name(row) or not source:
        return {}
    body = normalized(source)
    masked = any(c in source for c in '*•●□█�×?')
    result = defaultdict(dict)
    def add(root, uid, score, name, reason):
        old = result[root].get(uid)
        if not old or score > old[0]:
            result[root][uid] = (score,name,reason)

    # 保留原有前缀、掩码和绑定命中。全称有中英文两种时按得分高的展示。
    for uid,name in owners.items():
        root = str(client_root(directory,uid))
        if row.get('bound_client'):
            add(root,uid,1,name,'已绑定支付户名')
        elif masked:
            add(root,uid,1,name,'星号位置匹配')
        else:
            names = [name,getattr(directory,'english_names',{}).get(uid)]
            match = next((n for n in names if n and client_key(n)==source),None)
            if match:
                add(root,uid,1,match,'全称一致')
            else:
                prefix = payer_prefix(source)
                hit = next((n for n in names if n and prefix and payer_prefix(n)==prefix),name)
                add(root,uid,.99,hit,'前缀匹配')
    if masked or not body or not any(c.isalnum() for c in body):
        return result

    # 每个提取批次只整理一次有台账的客户档案，按长度排除不可能达到 50% 的名称。
    if 'project_name_index' not in cache:
        index = defaultdict(list)
        roots = cache[('comparison_clients',)]
        for key, ids in directory.items():
            if not key or '*' in key:
                continue
            other = normalized(key)
            for uid in ids:
                root = str(client_root(directory,uid))
                if root not in roots:
                    continue
                uid = str(uid)
                name = next((n for n in (getattr(directory,'full_names',{}).get(uid),
                            getattr(directory,'english_names',{}).get(uid)) if n and client_key(n)==key),key)
                index[len(other)].append((root,uid,name,key,other))
        cache['project_name_index'] = index
    for size, entries in cache['project_name_index'].items():
        if size*2 < len(body) or size > len(body)*2:
            continue
        for root,uid,name,key,other in entries:
            score,reason = compare(source,body,key,other)
            if score >= .5:
                add(root,uid,score,name,reason)
    return result
