import asyncio
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
import pytest
from test_chat_participant_access import environment


@pytest.mark.parametrize('role', ['all', 'business', 'chat'])
def test_local_background_jobs_switch_preserves_realtime_without_writes(environment, monkeypatch, role):
    import annotation_material_lifecycle as lifecycle
    entered=[]
    def context(name):
        @asynccontextmanager
        async def run():
            entered.append(name)
            yield
        return run
    monkeypatch.setenv('APP_ROLE', role)
    monkeypatch.setenv('APP_BACKGROUND_JOBS_ENABLED', 'false')
    monkeypatch.setitem(sys.modules,'annotation_chat_ai_lifecycle',SimpleNamespace(chat_ai_lifespan=context('ai')))
    monkeypatch.setitem(sys.modules,'discussion_chat_delivery',SimpleNamespace(discussion_delivery_lifespan=context('delivery')))
    monkeypatch.setitem(sys.modules,'notification_ws',SimpleNamespace(notification_realtime_lifespan=context('realtime')))
    monkeypatch.setattr(lifecycle,'cleanup_once',lambda:pytest.fail('read-only diagnosis must not run cleanup'))
    monkeypatch.setattr(lifecycle,'run_interpretation_tick_once',lambda:pytest.fail('read-only diagnosis must not update projects'))
    async def monitor(stop):await stop.wait()
    monkeypatch.setattr(lifecycle,'monitor_event_loop',monitor)
    async def run():
        async with lifecycle.material_lifespan(None):
            await asyncio.sleep(0)
    asyncio.run(run())
    assert entered==['realtime']
