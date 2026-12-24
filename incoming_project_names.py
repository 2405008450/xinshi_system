"""交叉匹配中的客户名候选，绝不扩展自动入账、分派或同额命中的客户集合。"""
import re
from collections import defaultdict

from receipt_payer import client_key, payer_prefix

MIN_SIMILARITY = .5

def ordered_similarity(source, target, *, minimum):
    size = max(len(source),len(target))
    if not size or min(len(source),len(target)) < size*minimum:
        return 0
    masks = {}
    for i,c in enumerate(source):
        masks[c] = masks.get(c,0) | (1<<i)
    bits = 0
    for c in target:
        union = bits | masks.get(c,0)
        bits = union & ~(union-((bits<<1)|1))
    return bits.bit_count()/size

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
    score = ordered_similarity(body, other, minimum=MIN_SIMILARITY)
    short, long = sorted((body, other), key=len)
    if _ENGLISH.fullmatch(short) and short in long:
        return score, '英文姓名主体包含'
    return score, '按字符顺序相似'


def display_hits(source, candidates):
    # 同一客户的中英文名、多个项目只计一次。仅供显示，不写入分派使用的 similar。
    size = len(normalized(client_key(source)))
    hits = []
    for group in candidates.values():
        for score, name, reason in group.values():
            length = max(size, len(normalized(client_key(name))))
            hits.append(dict(name=name, matched=round(score*length), length=length,
                             percent=round(score*100, 2), basis=reason))
    return sorted(hits, key=lambda hit: (-hit['matched']/hit['length'], hit['name']))


def project_names(row, directory, owners, cache):
    from incoming_payments import client_root, short_name_ids
    from incoming_comparison_dates import lacks_payer_name
    source = client_key(row.get('payer'))
    if lacks_payer_name(row) or not source:
        return {}
    body = normalized(source)
    masked = any(c in source for c in '*•●□█�×?')
    result = defaultdict(dict)
    def add(root, uid, score, name, reason):
        uid = str(uid)
        old = result[root].get(uid)
        if not old or score > old[0]:
            result[root][uid] = (score,name,reason)

    # 保留原有前缀、掩码和绑定命中。全称有中英文两种时按得分高的展示。
    aliases = {str(uid) for uid in short_name_ids(directory, source)}
    for uid,name in owners.items():
        root = str(client_root(directory,uid))
        if row.get('bound_client'):
            add(root,uid,1,name,'已绑定支付户名')
        elif uid in aliases:
            add(root,uid,1,name,'客户简称一致')
        elif masked:
            add(root,uid,1,name,'星号位置匹配')
        else:
            names = [name,getattr(directory,'english_names',{}).get(uid)]
            match = next((n for n in names if n and client_key(n)==source),None)
            if match:
                primary = getattr(directory,'primary_names',{}).get(str(uid))
                reason = '英文全称一致' if primary != match and getattr(directory,'english_names',{}).get(str(uid))==match else '全称一致'
                add(root,uid,1,match,reason)
            else:
                prefix = payer_prefix(source)
                hit = next((n for n in names if n and prefix and payer_prefix(n)==prefix),name)
                add(root,uid,.99,hit,'前缀匹配')
    if masked or not body or not any(c.isalnum() for c in body):
        return result

    # 每个提取批次只整理一次客户档案（含暂无项目的客户），按长度排除不可能达到 50% 的名称。
    if 'project_name_index' not in cache:
        index = defaultdict(list)
        for key, ids in directory.items():
            if not key or '*' in key:
                continue
            other = normalized(key)
            for uid in ids:
                root = str(client_root(directory,uid))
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
            if score >= MIN_SIMILARITY:
                add(root,uid,score,name,reason)
    return result
