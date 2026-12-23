"""聊天与权限高频不变元数据的线程安全进程内短 TTL 缓存。

设计约束：
- 按数据库引擎实例 id(db.get_bind()) 隔离，防止多测试库或隔离 Schema 之间串数据。
- 只缓存纯 Python 不可变值（tuple / frozenset / dict 快照），绝不缓存 ORM 实例。
- 默认 TTL 30 秒，支持变更入口按命名空间主动失效，亦可通过 CHAT_METADATA_CACHE_TTL_SECONDS=0 关闭。
"""
import os
from itertools import chain
from threading import RLock
from time import monotonic

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

_LOCK = RLock()
_STORE: dict[tuple, tuple[float, object]] = {}
_LOADING: dict[tuple, object] = {}
_MAX_ENTRIES = 4096
_PENDING_KEYS = '_chat_metadata_pending_keys'

_PERMISSION_TABLES = frozenset({
    'role', 'user_role', 'role_permission', 'app_user', 'system_department', 'system_department_member',
})
_ROOM_TABLES = frozenset({
    'chat_session_category',
    'chat_session_category_folder',
    'annotation_technical_room',
    'technical_task_conversation',
    'translation_project_conversation',
    'project_chat_dispatch',
})
_MEMBER_TABLES = frozenset({'chat_discussion_member', 'chat_project_member_pref', 'annotation_chat_member'})
_STATEMENT_TABLES = frozenset({'customer_statement_workspace'})
_RATE_TABLES = frozenset({'customer_translation_rate', 'customer_translation_rate_tax', 'sub_client_translation_rate'})


def _install_invalidation_hooks() -> None:
    @event.listens_for(Session, 'after_transaction_end')
    def _clear_pending_keys(session, transaction):
        if transaction.parent is not None:
            return
        keys = session.info.pop(_PENDING_KEYS, None)
        if keys:
            with _LOCK:
                for key in keys:
                    _STORE.pop(key, None)
                    _LOADING.pop(key, None)

    @event.listens_for(Session, 'after_flush')
    def _invalidate_on_flush(session, _flush_context):
        changed_all = set()
        changed_membership = set()
        for obj in session.new:
            t = getattr(obj, '__tablename__', None)
            if t:
                changed_all.add(t)
                changed_membership.add(t)
        for obj in session.deleted:
            t = getattr(obj, '__tablename__', None)
            if t:
                changed_all.add(t)
                changed_membership.add(t)
        for obj in session.dirty:
            t = getattr(obj, '__tablename__', None)
            if t:
                changed_all.add(t)
        if not changed_all:
            return
        if not _PERMISSION_TABLES.isdisjoint(changed_all):
            invalidate('user_permissions', db=session)
            invalidate('discussion_eligible', db=session)
        if not _ROOM_TABLES.isdisjoint(changed_all):
            invalidate('room_specs', db=session)
            invalidate('restricted_ids', db=session)
            invalidate('discussion_eligible', db=session)
        # 成员表仅在增删成员时影响成员列表，单纯更新 last_read_id/pinned/starred 不误失效缓存。
        if not _MEMBER_TABLES.isdisjoint(changed_membership):
            invalidate('members', db=session)
            invalidate('room_specs', db=session)
            invalidate('discussion_eligible', db=session)
        if not _STATEMENT_TABLES.isdisjoint(changed_all):
            invalidate('statement_workspace_index', db=session)
        if not _RATE_TABLES.isdisjoint(changed_all):
            invalidate('customer_rates', db=session)
        # 同一事务内如果有写入，清理请求级临时结算候选缓存，避免读到旧状态。
        session.info.pop('_settlement_candidates_cache', None)


_install_invalidation_hooks()


def _ttl_seconds() -> float:
    raw = os.getenv('CHAT_METADATA_CACHE_TTL_SECONDS', '30').strip()
    try:
        value = float(raw)
    except ValueError:
        return 30.0
    return max(0.0, value)


def _bind_scope(db) -> int:
    try:
        bind = db.get_bind()
    except Exception:
        return 0
    return id(bind)


def invalidate_after_transaction(db, namespace: str, key) -> None:
    """事务内直接读库，不把未提交的变更写进共享缓存。提交或回滚后清除旧值。"""
    db.info.setdefault(_PENDING_KEYS, set()).add((_bind_scope(db), namespace, key))


def invalidate_missing_members(bind, kind, conversation_id, recipients) -> None:
    """其他后端已发出提及。若本进程的名单缺少收件人，下次访问须重新核实成员资格。"""
    full_key = (id(bind), 'members', (kind, str(conversation_id)))
    with _LOCK:
        hit = _STORE.get(full_key)
        if hit is not None and not hit[1].issuperset(recipients):
            _STORE.pop(full_key, None)
        _LOADING.pop(full_key, None)


def get_or_load(db, namespace: str, key, loader, *, ttl: float | None = None):
    effective_ttl = _ttl_seconds() if ttl is None else max(0.0, float(ttl))
    if effective_ttl <= 0:
        return loader()
    full_key = (_bind_scope(db), namespace, key)
    if full_key in getattr(db, 'info', {}).get(_PENDING_KEYS, ()):
        return loader()
    now = monotonic()
    with _LOCK:
        hit = _STORE.get(full_key)
        if hit is not None and hit[0] > now:
            return hit[1]
        token = _LOADING.setdefault(full_key, object())
    try:
        value = loader()
        expires_at = monotonic() + effective_ttl
        with _LOCK:
            # 查询期间可能已提交新成员或有其他查询先返回，旧快照不能再写回。
            if _LOADING.get(full_key) is not token:
                return value
            if len(_STORE) >= _MAX_ENTRIES:
                expired = [k for k, (exp, _) in _STORE.items() if exp <= now]
                for k in expired:
                    _STORE.pop(k, None)
                if len(_STORE) >= _MAX_ENTRIES:
                    _STORE.clear()
            _STORE[full_key] = (expires_at, value)
            del _LOADING[full_key]
        return value
    finally:
        with _LOCK:
            if _LOADING.get(full_key) is token:
                del _LOADING[full_key]


def invalidate(namespace: str | None = None, *, db=None) -> None:
    scope = _bind_scope(db) if db is not None else None
    with _LOCK:
        if namespace is None and scope is None:
            _STORE.clear()
            _LOADING.clear()
            return
        to_delete = [
            k for k in chain(_STORE, _LOADING)
            if (scope is None or k[0] == scope) and (namespace is None or k[1] == namespace)
        ]
        for k in to_delete:
            _STORE.pop(k, None)
            _LOADING.pop(k, None)


def cached_has_table(db, table_name: str) -> bool:
    """复用数据库引擎的结构探测缓存及其失效规则。"""
    return inspect(db.connection()).has_table(table_name)
