import anyio
import pytest

from database_request_capacity import DatabaseRequestCapacityMiddleware


def test_small_pool_report_does_not_starve_options_or_business_lists():
    async def check():
        entered = []
        release = anyio.Event()
        async def endpoint(scope, receive, send):
            entered.append(scope['path'])
            if scope['path'] == '/translation-revenue':
                await release.wait()
            await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=3, transfer_limit=4,
            chat_send_reserve=4, chat_read_reserve=2, queue_timeout=.1)
        statuses = []
        async def invoke(path):
            async def send(message): statuses.append(message['status'])
            await middleware({'type': 'http', 'method': 'GET', 'path': path}, None, send)
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(invoke, '/translation-revenue')
            while '/translation-revenue' not in entered: await anyio.sleep(0)
            tasks.start_soon(invoke, '/translation-revenue')
            await invoke('/translation-customer-finance/manager-options')
            await invoke('/projects')
            assert statuses == [200, 200]
            assert entered.count('/translation-revenue') == 1
            release.set()
        assert statuses == [200, 200, 200, 200]
    anyio.run(check)


@pytest.mark.anyio
@pytest.mark.parametrize('anyio_backend', ['asyncio'])
async def test_chat_reads_keep_a_slot_when_background_capacity_is_busy():
    project_id = '12345678-1234-1234-1234-123456789abc'
    entered = set()
    statuses = {}
    release = anyio.Event()

    async def endpoint(scope, receive, send):
        name = scope['name']
        entered.add(name)
        if name in {'background', 'business'}:
            await release.wait()
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})

    middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=4, chat_send_reserve=1,
        chat_read_reserve=1, chat_background_limit=1, queue_timeout=.1)

    async def invoke(name, method, path):
        async def send(message):
            if message['type'] == 'http.response.start':
                statuses[name] = message['status']
        await middleware({'type': 'http', 'name': name, 'method': method, 'path': path}, None, send)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(invoke, 'background', 'POST', f'/chat/conversations/discussion/{project_id}/message-stats')
        tasks.start_soon(invoke, 'business', 'GET', '/workbench')
        with anyio.fail_after(1):
            while len(entered) < 2:
                await anyio.sleep(0)
            tasks.start_soon(invoke, 'waiting-background', 'GET', f'/chat/conversations/discussion/{project_id}/deadline-context')
            await invoke('read', 'GET', f'/chat/discussions/{project_id}/messages')
            await invoke('target', 'GET', f'/chat/mentions/{project_id}/target')
            await invoke('send', 'POST', f'/chat/discussions/{project_id}/messages')
            while 'waiting-background' not in statuses:
                await anyio.sleep(0)
            assert statuses == {'read': 200, 'target': 200, 'send': 200, 'waiting-background': 503}
            release.set()


def test_concurrent_requests_are_bounded_through_response_cleanup():
    async def check():
        active = 0
        peak = 0
        completed = []
        async def endpoint(scope, receive, send):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await anyio.sleep(.01)
            await send({'type':'http.response.start','status':200,'headers':[]})
            await anyio.sleep(.01)  # 响应体和依赖收尾仍占用业务连接。
            await send({'type':'http.response.body','body':b'ok'})
            active -= 1
            completed.append(scope['index'])
        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=2)
        async def invoke(index):
            async def receive(): return {'type':'http.request','body':b''}
            async def send(message): pass
            await middleware({'type':'http','index':index}, receive, send)
        async with anyio.create_task_group() as tasks:
            for index in range(8): tasks.start_soon(invoke,index)
        assert peak == 2 and len(completed) == 8
    anyio.run(check)


def test_websockets_do_not_hold_http_capacity_and_errors_release_it():
    async def check():
        called = []
        async def endpoint(scope, *args):
            called.append(scope['type'])
            if scope.get('fail'): raise RuntimeError('isolated failure')
        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=1)
        async def unused(*args): pass
        with pytest.raises(RuntimeError):
            await middleware({'type':'http','fail':True}, unused, unused)
        await middleware({'type':'http'}, unused, unused)
        async with middleware.capacity:
            await middleware({'type':'websocket'}, unused, unused)
        assert called == ['http','http','websocket']
    anyio.run(check)


@pytest.mark.parametrize('path', ['/notifications', '/project-chat/attachments/file-id'])
def test_queue_timeout_returns_retryable_error_without_running_endpoint(path):
    async def check():
        called=[];messages=[]
        async def endpoint(*args):called.append(True)
        async def unused(*args):pass
        async def send(message):messages.append(message)
        middleware=DatabaseRequestCapacityMiddleware(endpoint,limit=2,transfer_limit=1,queue_timeout=.02)
        async def blocked():await middleware({'type':'http','path':path},unused,send)
        capacity=middleware.transfer_capacity if middleware.is_transfer({'path':path}) else middleware.capacity
        borrowers=[object() for _ in range(capacity.total_tokens)]
        for borrower in borrowers:await capacity.acquire_on_behalf_of(borrower)
        try:
            async with anyio.create_task_group() as tasks:tasks.start_soon(blocked)
        finally:
            for borrower in borrowers:capacity.release_on_behalf_of(borrower)
        assert not called
        assert messages[0]['status']==503
        assert (b'retry-after',b'1') in messages[0]['headers']
        assert (b'x-request-not-started',b'1') in messages[0]['headers']
        await middleware({'type':'http','path':path},unused,send)
        assert called==[True]
    anyio.run(check)


def test_auth_can_run_when_business_capacity_is_full_and_remains_bounded():
    async def check():
        called = []
        messages = []
        async def endpoint(scope, *args): called.append(scope['path'])
        async def unused(*args): pass
        async def send(message): messages.append(message)
        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=1, queue_timeout=.01)
        async with middleware.capacity:
            await middleware({'type': 'http', 'path': '/auth/session'}, unused, send)
            await middleware({'type': 'http', 'path': '/auth/login/json'}, unused, send)
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(middleware, {'type': 'http', 'path': '/work-items/my'}, unused, send)
        assert called == ['/auth/session', '/auth/login/json']
        assert messages[0]['status'] == 503
        async with middleware.auth_capacity:
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(middleware, {'type': 'http', 'path': '/auth/session'}, unused, send)
        assert messages[-2]['status'] == 503
        assert middleware.auth_capacity.borrowed_tokens == 0
    anyio.run(check)


def test_catalog_surge_leaves_capacity_for_all_four_chat_send_routes():
    async def check():
        catalog_started = anyio.Event()
        all_sends_started = anyio.Event()
        release = anyio.Event()
        scopes = {
            'catalog': ('GET', '/chat/sessions/'),
            'history': ('GET', '/chat/sessions/history'),
            'business': ('GET', '/work-items/my'),
            'direct': ('POST', '/chat/direct/id/messages'),
            'discussion': ('POST', '/chat/discussions/id/messages'),
            'translation': ('POST', '/project-chat/id/messages'),
            'annotation': ('POST', '/project-chat/annotation/id/messages/'),
        }
        sends = {'direct', 'discussion', 'translation', 'annotation'}
        started_sends = set()
        results = {}

        async def endpoint(scope, receive, send):
            name = scope['name']
            if name == 'catalog':
                catalog_started.set()
            elif name in sends:
                started_sends.add(name)
                if started_sends == sends:
                    all_sends_started.set()
            await release.wait()
            await send({'type': 'http.response.start', 'status': 200, 'headers': []})

        async def invoke(name, index=0):
            method, path = scopes[name]

            async def send(message):
                if message['type'] == 'http.response.start':
                    results[name, index] = message

            await middleware({'type': 'http', 'name': name, 'method': method, 'path': path}, None, send)

        middleware = DatabaseRequestCapacityMiddleware(
            endpoint, limit=5, chat_send_reserve=4, chat_catalog_limit=1, queue_timeout=.05,
        )
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(invoke, 'catalog')
            await catalog_started.wait()
            for index in range(44):
                tasks.start_soon(invoke, 'history', index)
            tasks.start_soon(invoke, 'business')
            for name in sends:
                tasks.start_soon(invoke, name)
            with anyio.fail_after(1):
                await all_sends_started.wait()
                while len(results) < 45:
                    await anyio.sleep(.005)
            release.set()

        assert len(results) == 50
        assert all(results[name, 0]['status'] == 200 for name in sends | {'catalog'})
        assert results['business', 0]['status'] == 503
        assert all(results['history', index]['status'] == 429 for index in range(44))
        assert (b'retry-after', b'3') in results['history', 0]['headers']
        assert all(limiter.borrowed_tokens == 0 for limiter in [
            middleware.capacity, middleware.non_send_capacity, middleware.catalog_capacity,
        ])

    anyio.run(check)


def test_catalog_queue_absorbs_burst_and_preserves_capacity_for_sends():
    async def check():
        entered = anyio.Event()
        release = anyio.Event()
        results = {}

        async def endpoint(scope, receive, send):
            if scope['method'] == 'GET':
                entered.set()
                await release.wait()
            await send({'type': 'http.response.start', 'status': 200, 'headers': []})

        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=2, chat_send_reserve=1,
            chat_catalog_limit=1, chat_catalog_waiters=2, queue_timeout=.5)

        async def invoke(index, method='GET', path='/chat/sessions'):
            async def send(message):
                if message['type'] == 'http.response.start':
                    results[index] = message['status']
            await middleware({'type': 'http', 'method': method, 'path': path}, None, send)

        async with anyio.create_task_group() as tasks:
            tasks.start_soon(invoke, 1)
            await entered.wait()
            tasks.start_soon(invoke, 2)
            tasks.start_soon(invoke, 3)
            with anyio.fail_after(.4):
                while middleware.catalog_admission.borrowed_tokens < 3:
                    await anyio.sleep(0)
                await invoke(4)
                await invoke(5, 'POST', '/chat/discussions/id/messages')
            assert results == {4: 429, 5: 200}
            release.set()

        assert results == {1: 200, 2: 200, 3: 200, 4: 429, 5: 200}
        assert middleware.catalog_admission.borrowed_tokens == middleware.catalog_capacity.borrowed_tokens == 0

    anyio.run(check)


@pytest.mark.parametrize('role', ['chat', 'business'])
def test_cloud_background_concurrency(role, monkeypatch):
    from database_request_capacity import role_capacity_settings
    for key in ('DB_REQUEST_TRANSFER_LIMIT', 'DB_CHAT_SEND_RESERVE', 'DB_CHAT_READ_RESERVE'):
        monkeypatch.delenv(key, raising=False)

    async def check():
        entered = []
        release = anyio.Event()

        async def endpoint(scope, receive, send):
            entered.append(scope['path'])
            await release.wait()

        middleware = DatabaseRequestCapacityMiddleware(endpoint, limit=10, **role_capacity_settings(role))
        uid = '12345678-1234-1234-1234-123456789abc'
        requests = [('GET', '/notifications/unread-count')] * 3 + [('PATCH', '/translation-customer-finance/project/' + uid + '/table')]
        if role == 'chat':
            requests = [('GET', '/chat/sessions')] * 3 + [
                ('POST', f'/chat/conversations/discussion/{uid}/message-stats'),
                ('GET', f'/chat/discussions/{uid}/messages'),
                ('POST', f'/chat/discussions/{uid}/messages')]
        async with anyio.create_task_group() as group:
            for method, path in requests:
                group.start_soon(middleware, dict(type='http', method=method, path=path), None, None)
            with anyio.fail_after(2):
                while len(entered) < len(requests):
                    await anyio.sleep(.001)
            release.set()

    anyio.run(check)
