import asyncio
from collections import defaultdict
from collections.abc import Iterable
from typing import Dict, Set
from uuid import UUID
from time import monotonic
from threading import RLock
import re
import os
import logging
from contextlib import asynccontextmanager

from fastapi import WebSocket


_main_event_loop: asyncio.AbstractEventLoop | None = None
_chat_bus = None


def connection_client_type(websocket, client_type=''):
    agent = getattr(websocket, 'headers', {}).get('user-agent', '')
    return client_type if client_type in ('desktop', 'mobile') else (
        'mobile' if re.search(r'Android|iPhone|iPad|iPod|Mobile', agent, re.I) else 'desktop' if agent else 'unknown')


class NotificationConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self.annotation_subscriptions = {}
        self.project_status_subscriptions = {}
        self.saved_data_subscriptions = {}
        self.connection_presence = {}
        self.presence_lock = RLock()

    def touch(self, user_id, websocket):
        with self.presence_lock:
            key = (str(user_id), websocket)
            if key in self.connection_presence:
                kind, _ = self.connection_presence[key]
                self.connection_presence[key] = (kind, monotonic())

    def desktop_presence(self, user_ids):
        now = monotonic()
        with self.presence_lock:
            online = {uid for (uid, _), (kind, seen) in self.connection_presence.items()
                      if kind == 'desktop' and now - seen < 75}
        return {str(uid): str(uid) in online for uid in user_ids}

    def annotation_viewers(self, project_id):
        return {UUID(user_id) for (user_id, _), projects in list(self.annotation_subscriptions.items()) if project_id in projects}

    def watch_annotation(self, user_id, websocket, project_id, active):
        key = (str(user_id), websocket)
        projects = self.annotation_subscriptions.setdefault(key, set())
        if active:
            projects.add(str(project_id))
        else:
            projects.discard(str(project_id))

    async def connect(self, user_id: UUID, websocket: WebSocket, client_type: str = '') -> None:
        global _main_event_loop
        _main_event_loop = asyncio.get_running_loop()
        await websocket.accept()
        self.active_connections[str(user_id)].add(websocket)
        kind = connection_client_type(websocket, client_type)
        with self.presence_lock:
            self.connection_presence[(str(user_id), websocket)] = (kind, monotonic())

    def disconnect(self, user_id: UUID, websocket: WebSocket) -> None:
        self.project_status_subscriptions.pop((str(user_id),websocket),None)
        self.saved_data_subscriptions.pop((str(user_id),websocket),None)
        with self.presence_lock:
            self.connection_presence.pop((str(user_id), websocket), None)
        self.annotation_subscriptions.pop((str(user_id), websocket), None)
        user_connections = self.active_connections.get(str(user_id))
        if not user_connections:
            return
        user_connections.discard(websocket)
        if not user_connections:
            self.active_connections.pop(str(user_id), None)

    async def send_personal_message(self, user_id: UUID, payload: dict) -> None:
        stale_connections = []
        for websocket in list(self.active_connections.get(str(user_id), set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                stale_connections.append(websocket)
        for websocket in stale_connections:
            self.disconnect(user_id, websocket)

    async def broadcast_to_users(self, user_ids: Iterable[UUID], payload: dict) -> None:
        recipients = dict.fromkeys(user_ids)
        if (payload.get('relayed') and payload.get('type') == 'chat_mention_notification'
                and payload.get('projectType') in ('annotation', 'translation', 'discussion')):
            # 先让旧成员名单失效，防止点击刚收到的邀请提醒时仍被当成群外人员。
            from chat_metadata_cache import invalidate_missing_members
            from database import engine
            invalidate_missing_members(engine, payload['projectType'], payload['projectId'], recipients)
        for user_id in recipients:
            await self.send_personal_message(user_id, payload)

    async def force_disconnect_user(self, user_id: UUID, reason: str = '账号已停用') -> None:
        """向目标用户所有在线连接推送强制下线指令并关闭 WebSocket。"""
        sockets = list(self.active_connections.get(str(user_id), set()))
        for websocket in sockets:
            try:
                await websocket.send_json({'type': 'auth_force_logout', 'reason': reason})
            except Exception:
                pass
            try:
                await websocket.close(code=4003, reason='account_deactivated')
            except Exception:
                pass
            self.disconnect(user_id, websocket)

    def watch_project_status(self,user_id,websocket,items):
        self.project_status_subscriptions[(str(user_id),websocket)]={(item['projectType'],str(item['id'])) for item in items}

    async def send_project_status(self,items):
        for (user_id,websocket),keys in list(self.project_status_subscriptions.items()):
            changed=[item for item in items if (item['projectType'],item['id']) in keys]
            if not changed:continue
            try:await websocket.send_json({'type':'project_status_changed','items':changed})
            except Exception:self.disconnect(user_id,websocket)

    async def send_saved_data(self,resources):
        for (user_id,websocket),wanted in list(self.saved_data_subscriptions.items()):
            if '__all__' not in wanted and not wanted.intersection(resources):continue
            try:await websocket.send_json({'type':'saved_data_changed','resources':resources})
            except Exception:self.disconnect(user_id,websocket)


notification_manager = NotificationConnectionManager()


@asynccontextmanager
async def notification_realtime_lifespan():
    global _main_event_loop, _chat_bus
    loop = asyncio.get_running_loop()
    _main_event_loop = loop
    url = os.getenv('CHAT_REALTIME_REDIS_URL', '').strip()
    bus = None
    if url:
        from chat_realtime_bus import ChatRealtimeBus, DEFAULT_CHANNEL

        async def recovered():
            await notification_manager.broadcast_to_users(
                tuple(notification_manager.active_connections), {'type': 'chat_realtime_recovered'},
            )

        try:
            channel = os.getenv('CHAT_REALTIME_CHANNEL', '').strip() or DEFAULT_CHANNEL
            bus = ChatRealtimeBus(
                url, channel, notification_manager.broadcast_to_users, recovered,
                broadcast_handlers={
                    'project_status': notification_manager.send_project_status,
                    'saved_data': notification_manager.send_saved_data,
                },
            )
        except ValueError:
            logging.getLogger(__name__).warning('聊天 Redis 连接配置无效，使用常规会话补拉')
    _chat_bus = bus
    try:
        yield
    finally:
        if _chat_bus is bus:
            _chat_bus = None
        if _main_event_loop is loop:
            _main_event_loop = None
        if bus is not None:
            await bus.close()


def dispatch_project_status(items):
    _dispatch_on_main_loop(lambda:notification_manager.send_project_status(items))
    bus = _chat_bus
    if bus is not None and items:
        bus.enqueue_broadcast('project_status', list(items))

def dispatch_saved_data(resources):
    _dispatch_on_main_loop(lambda:notification_manager.send_saved_data(resources))
    bus = _chat_bus
    if bus is not None and resources:
        bus.enqueue_broadcast('saved_data', list(resources))


def _dispatch_on_main_loop(coroutine_factory) -> None:
    """把线程池中的同步端点消息安全派发回 WebSocket 所属事件循环。"""
    loop = _main_event_loop
    if loop is None or loop.is_closed():
        return

    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None

    coroutine = coroutine_factory()
    if running_loop is loop:
        loop.create_task(coroutine)
    else:
        asyncio.run_coroutine_threadsafe(coroutine, loop)


def dispatch_personal_message(user_id: UUID, payload: dict) -> None:
    _dispatch_on_main_loop(lambda: notification_manager.send_personal_message(user_id, payload))
    bus = _chat_bus
    if bus is not None and payload.get('type') == 'notification':
        bus.enqueue((user_id,), payload)


def broadcast_to_users(user_ids: Iterable[UUID], payload: dict) -> None:
    recipients = tuple(dict.fromkeys(user_ids))
    if not recipients:
        return
    _dispatch_on_main_loop(lambda: notification_manager.broadcast_to_users(recipients, payload))
    bus = _chat_bus
    if bus is not None:
        bus.enqueue(recipients, payload)


def dispatch_force_disconnect(user_id: UUID, reason: str = '账号已停用') -> None:
    _dispatch_on_main_loop(lambda: notification_manager.force_disconnect_user(user_id, reason))
    bus = _chat_bus
    if bus is not None:
        bus.enqueue((user_id,), {'type': 'auth_force_logout', 'reason': reason})
