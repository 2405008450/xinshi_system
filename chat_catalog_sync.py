"""Stateless catalog deltas. Only compare after applying all visibility rules."""
from hashlib import blake2s
import json
from zlib import crc32


_SLOTS = '0123456789abcdefghijklmnopqrstuv'
_WIDTH = 24


def encode_catalog(data, user_id, versions):
    # Keep order separate so inserting a conversation doesn't invalidate every block.
    blocks = [[] for _ in _SLOTS]
    order = []
    for row in data['items']:
        slot = crc32(row['key'].encode()) % len(blocks)
        blocks[slot].append(row)
        order.append(_SLOTS[slot])
    meta = {k: v for k, v in data.items() if k != 'items'}
    meta['order'] = ''.join(order)
    if len(versions) != (len(blocks) + 1) * _WIDTH:
        versions = ''
    result = {'sync': 'blocks1', 'blocks': [], 'schemas': []}
    stamps = []
    schemas = {}
    for index, value in enumerate([*blocks, meta]):
        raw = json.dumps([user_id, index, value], default=str, ensure_ascii=False,
                         sort_keys=True, separators=(',', ':')).encode()
        stamp = blake2s(raw, digest_size=_WIDTH // 2).hexdigest()
        stamps.append(stamp)
        if stamp == versions[index * _WIDTH:(index + 1) * _WIDTH]:
            continue
        if index == len(blocks):
            result['meta'] = meta
            continue
        # One field map per row shape. The standard client converts its keys to camelCase.
        packed = []
        for row in value:
            fields = tuple(row)
            if fields not in schemas:
                schemas[fields] = len(schemas)
                result['schemas'].append({name: i for i, name in enumerate(fields)})
            packed.append([schemas[fields], *row.values()])
        # An empty replacement explicitly removes the last row in this block.
        result['blocks'].append([index, packed])
    result['versions'] = ''.join(stamps)
    return result
