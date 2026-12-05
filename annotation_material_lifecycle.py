"""云端每分钟清理过期暂存和已提交的删除队列；不在启动时迁移数据库。"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from sqlalchemy.orm import Session
from database import engine
from annotation_material_service import cleanup, storage_mode
from performance_monitoring import monitor_event_loop


VALID_APP_ROLES = ('all', 'business', 'chat')


def app_role() -> str:
    raw = os.getenv('APP_ROLE', 'all').strip().lower() or 'all'
    if raw not in VALID_APP_ROLES:
        logging.getLogger(__name__).warning('未知的 APP_ROLE=%s，回退为 all', raw)
        return 'all'
    return raw


def cleanup_once():
    with Session(engine) as db:
        if storage_mode()=='local':cleanup(db)
        from editor_screenshot_service import cleanup as cleanup_screenshots
        cleanup_screenshots(db)


@asynccontextmanager
async def _noop_lifespan():
    yield


@asynccontextmanager
async def material_lifespan(app):
    from annotation_chat_ai_lifecycle import chat_ai_lifespan
    from notification_ws import notification_realtime_lifespan
    from discussion_chat_delivery import discussion_delivery_lifespan

    role = app_role()
    run_business_jobs = role in ('all', 'business')
    run_chat_delivery = role in ('all', 'chat')
    stop = asyncio.Event()
    task = None

    if run_business_jobs:
        async def worker():
            while not stop.is_set():
                try:
                    await asyncio.to_thread(cleanup_once)
                except Exception:
                    logging.getLogger(__name__).exception('项目资料清理失败，下一轮重试')
                try:
                    from interpretation_lifecycle import worker_once as interpretation_tick
                    await asyncio.to_thread(interpretation_tick)
                except Exception:
                    logging.getLogger(__name__).exception('口译项目自动状态或跟进提醒检查失败，下一轮重试')
                try:
                    await asyncio.wait_for(stop.wait(), timeout=60)
                except asyncio.TimeoutError:
                    pass

        task = asyncio.create_task(worker())

    monitor = asyncio.create_task(monitor_event_loop(stop))
    ai_ctx = chat_ai_lifespan() if run_business_jobs else _noop_lifespan()
    delivery_ctx = discussion_delivery_lifespan() if run_chat_delivery else _noop_lifespan()
    try:
        async with ai_ctx, notification_realtime_lifespan(), delivery_ctx:
            yield
    finally:
        stop.set()
        if task:
            await task
        await monitor
