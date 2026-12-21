"""在进入同步依赖之前限制请求并发，避免等待连接的依赖占满工作线程。"""
import anyio
import re
import os
import json
from contextlib import AsyncExitStack
from time import perf_counter

from database import engine_options
from database_pool_policy import integer_setting
from performance_monitoring import current_metrics


_MESSAGE_CREATE_PATH = re.compile(
    r'/(?:chat/(?:direct|discussions)|project-chat(?:/annotation)?)/[^/]+/messages'
)
_CHAT_READ_PATH = re.compile(
    r'/(?:chat/(?:direct|discussions)|project-chat(?:/annotation)?)/[0-9a-fA-F-]{36}/(?:messages|timeline)'
    r'|/chat/mentions/[0-9a-fA-F-]{36}/target'
)
_CHAT_AUXILIARY_PATH = re.compile(
    r'/chat/conversations/(?:annotation|translation|direct|discussion)/[0-9a-fA-F-]{36}/'
    r'(?:message-stats|message-views|deadline-context|progress-context|project-context)'
)


def is_chat_message_send(method, path):
    return method == 'POST' and _MESSAGE_CREATE_PATH.fullmatch(path.rstrip('/')) is not None


def role_capacity_settings(role):
    role = role.strip().lower()
    chat = role == 'chat'
    business = role == 'business'
    # 云端每进程默认 10 个名额。文件、发送、读消息逐层预留后，
    # 两个独立服务均保留 4 个普通名额，目录最多使用其中 3 个。
    return dict(
        transfer_limit=integer_setting('DB_REQUEST_TRANSFER_LIMIT', 1 if chat else 4, 0, 32),
        chat_send_reserve=integer_setting('DB_CHAT_SEND_RESERVE', 1 if business else 4, 0, 32),
        chat_read_reserve=integer_setting('DB_CHAT_READ_RESERVE', 1 if chat or business else 2, 0, 32),
        chat_catalog_limit=3 if chat else 4,
        chat_catalog_waiters=16 if chat else 12,
        chat_background_limit=2 if chat else 8,
    )


class DatabaseRequestCapacityMiddleware:
    def __init__(self, app, limit=None, transfer_limit=0, queue_timeout=None,
                 chat_send_reserve=0, chat_catalog_limit=0, chat_catalog_waiters=0, chat_catalog_queue_timeout=1.25,
                 chat_read_reserve=0, chat_background_limit=0):
        self.app = app
        if limit is None:
            size = int(engine_options.get('pool_size', 5))
            overflow = int(engine_options.get('max_overflow', 5))
            # 给 WebSocket 鉴权及后台任务留出连接；截图授权使用独立连接池。
            reserve = min(2,max(1,size//3))
            limit = max(1, size + max(0, overflow) - reserve)
        # 使用预留连接中的一个名额，避免业务列表把登录和会话校验饿死。
        self.auth_capacity = anyio.CapacityLimiter(1)
        self.queue_timeout = float(queue_timeout if queue_timeout is not None else os.getenv('DB_REQUEST_QUEUE_TIMEOUT_SECONDS', '5'))
        # 文件请求单独使用预算内的少量名额，慢下载不能占满普通列表额度。
        # 小连接池无法承担固定分区：三个业务名额再预留两个文件名额，
        # 会让报表独占唯一普通名额。此时共享总预算，只限制重报表并发。
        small_budget = limit <= 3
        transfer_limit = 0 if small_budget else min(transfer_limit, max(0, limit - 1))
        self.capacity = anyio.CapacityLimiter(limit - transfer_limit)
        self.transfer_capacity = anyio.CapacityLimiter(transfer_limit) if transfer_limit else self.capacity
        self.shared_transfer_capacity = anyio.CapacityLimiter(1) if small_budget else None
        ordinary_limit = limit - transfer_limit
        reserve = 0 if small_budget else min(chat_send_reserve, max(0, ordinary_limit - 1))
        read_limit = ordinary_limit - reserve
        self.non_send_capacity = anyio.CapacityLimiter(read_limit) if reserve else None
        read_reserve = 0 if small_budget else min(chat_read_reserve, read_limit - 1)
        background_budget = read_limit - read_reserve
        self.non_read_capacity = anyio.CapacityLimiter(background_budget) if read_reserve else None
        auxiliary_budget = 1 if small_budget else background_budget
        self.chat_background_capacity = (anyio.CapacityLimiter(min(chat_background_limit, auxiliary_budget))
                                         if chat_background_limit else None)
        self.catalog_capacity = anyio.CapacityLimiter(min(chat_catalog_limit, auxiliary_budget)) if chat_catalog_limit else None
        self.catalog_admission = (anyio.CapacityLimiter(self.catalog_capacity.total_tokens + chat_catalog_waiters)
                                  if self.catalog_capacity and chat_catalog_waiters else self.catalog_capacity)
        self.catalog_queue_timeout = min(self.queue_timeout, chat_catalog_queue_timeout)
        self.report_capacity = anyio.CapacityLimiter(1)

    @staticmethod
    def is_transfer(scope):
        path = scope.get('path', '')
        return path == '/project-files/source-path/inspect' or bool(re.search(
            r'/(?:files|attachments|images|material-uploads)(?:/[^/]+)?$|'
            r'/versions/[^/]+/download$|/office/sessions/[^/]+/source$|^/editor-screenshots(?:/[^/]+)?$', path))

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope.get('path') == '/':
            return await self.app(scope, receive, send)
        started = perf_counter()
        auth_paths = {'/auth/session', '/auth/login', '/auth/login/json', '/auth/captcha', '/auth/captcha/required'}
        path = scope.get('path', '').rstrip('/')
        method = scope.get('method')
        is_catalog = method == 'GET' and path in {'/chat/sessions', '/chat/sessions/history'}
        queued_catalog = is_catalog and self.catalog_admission is not self.catalog_capacity
        is_send = is_chat_message_send(method, path)
        is_chat_read = method == 'GET' and (path == '/chat/sessions/updates' or _CHAT_READ_PATH.fullmatch(path))
        if path in auth_paths:
            capacities = [self.auth_capacity]
        elif self.is_transfer(scope):
            capacities = ([self.shared_transfer_capacity, self.capacity] if self.shared_transfer_capacity
                          else [self.transfer_capacity])
        else:
            capacities = []
            # 等待报表名额时不占普通请求预算，让列表和下拉仍可响应。
            if method == 'GET' and path == '/translation-revenue':
                capacities.append(self.report_capacity)
            if self.chat_background_capacity and _CHAT_AUXILIARY_PATH.fullmatch(path):
                capacities.append(self.chat_background_capacity)
            if self.non_read_capacity and not (is_send or is_chat_read):
                capacities.append(self.non_read_capacity)
            if self.non_send_capacity and not is_send:
                capacities.append(self.non_send_capacity)
            capacities.append(self.capacity)

        async with AsyncExitStack() as acquired:
            if is_catalog and self.catalog_admission:
                try:
                    self.catalog_admission.acquire_nowait()
                except anyio.WouldBlock:
                    return await self.reject(send, 429, b'3', '会话目录繁忙，请稍后刷新')
                acquired.callback(self.catalog_admission.release)
            with anyio.move_on_after(self.catalog_queue_timeout if queued_catalog else self.queue_timeout) as waiting:
                if queued_catalog:
                    # 先排目录专属队列，排队时不占用业务和消息发送名额。
                    await acquired.enter_async_context(self.catalog_capacity)
                for capacity in capacities:
                    await acquired.enter_async_context(capacity)
            # 响应体发送和依赖清理结束后才归还名额。
            metrics = current_metrics()
            if metrics is not None:
                metrics.capacity_wait_ms += (perf_counter() - started) * 1000
            if waiting.cancel_called:
                if queued_catalog:
                    return await self.reject(send, 429, b'3', '会话目录繁忙，请稍后刷新')
                return await self.reject(send, 503, b'1', '服务繁忙，请稍后重试')
            await self.app(scope, receive, send)

    @staticmethod
    async def reject(send, status, retry_after, detail):
        body = json.dumps({'detail': detail}, ensure_ascii=False).encode('utf-8')
        await send({'type': 'http.response.start', 'status': status, 'headers': [
            (b'content-type', b'application/json; charset=utf-8'), (b'retry-after', retry_after),
            # 仅入口排队拒绝使用此标记；业务尚未执行，客户端可安全重新发送。
            (b'x-request-not-started', b'1')]})
        await send({'type': 'http.response.body', 'body': body})
