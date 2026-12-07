"""验证聊天与业务进程隔离、角色开关及跨容器业务广播转发。"""
import asyncio
import json
from pathlib import Path
from uuid import uuid4

import yaml

from annotation_material_lifecycle import app_role
from chat_realtime_bus import ChatRealtimeBus


ROOT = Path(__file__).resolve().parents[1]


def test_app_role_defaults_and_validation(monkeypatch):
    monkeypatch.delenv('APP_ROLE', raising=False)
    assert app_role() == 'all'
    for value in ('all', 'business', 'chat'):
        monkeypatch.setenv('APP_ROLE', value.upper())
        assert app_role() == value
    monkeypatch.setenv('APP_ROLE', 'unknown-role')
    assert app_role() == 'all'


def test_realtime_bus_relays_business_broadcasts_between_containers():
    origin = uuid4().hex
    received_status = []
    received_saved = []

    bus = object.__new__(ChatRealtimeBus)
    bus.origin = origin
    bus.broadcast_handlers = {
        'project_status': lambda items: _collect(received_status, items),
        'saved_data': lambda resources: _collect(received_saved, resources),
    }

    async def _collect(target, value):
        target.append(value)

    async def deliver(_recipients, _payload):
        raise AssertionError('广播事件不应走按用户投递通道')

    bus.deliver = deliver

    status_envelope = {
        'origin': uuid4().hex,
        'scope': 'project_status',
        'data': [{'projectType': 'translation', 'id': str(uuid4()), 'status': '进行中'}],
    }
    saved_envelope = {
        'origin': uuid4().hex,
        'scope': 'saved_data',
        'data': ['translation-projects', 'finance'],
    }
    self_envelope = {**saved_envelope, 'origin': origin}

    async def scenario():
        await bus.receive(json.dumps(self_envelope).encode())
        await bus.receive(json.dumps(status_envelope).encode())
        await bus.receive(json.dumps(saved_envelope).encode())

    asyncio.run(scenario())
    assert received_status == [status_envelope['data']]
    assert received_saved == [saved_envelope['data']]


def test_cloud_compose_splits_chat_and_business_within_pg_budget():
    compose = yaml.safe_load((ROOT / 'deploy/docker-compose.cloud.yml').read_text(encoding='utf-8'))
    services = compose['services']
    assert 'backend' in services and 'backend-chat' in services and 'pgbouncer' in services
    pgb_env = services['pgbouncer']['environment']
    assert pgb_env['POOL_MODE'] == 'transaction'
    assert pgb_env['MAX_DB_CONNECTIONS'] == '${PGBOUNCER_MAX_DB_CONNECTIONS:-35}'
    backend_env = services['backend']['environment']
    chat_env = services['backend-chat']['environment']
    assert backend_env['APP_ROLE'] == '${BACKEND_APP_ROLE:-business}'
    assert backend_env['UVICORN_WORKERS'] == '${BACKEND_WORKERS:-2}'
    assert backend_env['CHAT_DISCUSSION_ASYNC_DELIVERY'] == 'false'
    assert chat_env['APP_ROLE'] == 'chat'
    assert chat_env['UVICORN_WORKERS'] == '${CHAT_WORKERS:-3}'
    assert chat_env['CHAT_DISCUSSION_ASYNC_DELIVERY'] == '${CHAT_DISCUSSION_ASYNC_DELIVERY:-true}'
    assert 'backend-chat' in services['frontend']['depends_on']

    nginx_conf = (ROOT / 'frontend/nginx.conf').read_text(encoding='utf-8')
    assert 'proxy_pass http://backend-chat:8000/notifications/ws' in nginx_conf
    assert 'location /api/chat/' in nginx_conf
    assert 'location /api/project-chat/' in nginx_conf
    assert 'location ^~ /api/chat/' not in nginx_conf
    assert 'location ^~ /api/project-chat/' not in nginx_conf
