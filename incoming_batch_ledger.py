"""短时复用同一操作人、同一批次的候选台账。写入判断不信任跨请求快照。"""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from threading import Lock
from time import monotonic


_active = ContextVar('incoming_batch', default=None)
_snapshots = OrderedDict()
_lock = Lock()
_lifetime = 120


@contextmanager
def batch(db, user, kind, batch_id):
    key = (db.get_bind(), user.id, kind, batch_id) if batch_id else None
    token = _active.set(key)
    try:
        yield
    finally:
        _active.reset(token)


def _payments(db):
    # records 由本次进账锁内的事务读取，不能使用旧批次的占用状态。
    from incoming_payments import records
    return tuple(sorted((str(r.get('image')),str(r.get('line')),str(r.get('processed_at')),
                         str(r.get('reviewed_at')),str(r.get('amount')),str(r.get('stage')),
                         str(r['target'].get('key')),str((r.get('registered_link') or {}).get('payment_id')))
                        for r in records(db) if r.get('target') and not r.get('excluded')))


def read_units(db, cache, load):
    key = _active.get()
    if not key:
        return load()
    version = _payments(db)
    with _lock:
        now = monotonic()
        for old in list(_snapshots):
            if now - _snapshots[old][0] >= _lifetime:
                del _snapshots[old]
        saved = _snapshots.get(key)
    if saved and saved[1] == version:
        cache['_reused_ledger'] = True
        return deepcopy(saved[2])
    units = load()
    snapshot = deepcopy(units)
    with _lock:
        _snapshots[key] = monotonic(), version, snapshot
        _snapshots.move_to_end(key)
        while len(_snapshots) > 3:
            _snapshots.popitem(last=False)
    return units


def invalidate():
    with _lock:
        _snapshots.pop(_active.get(), None)
