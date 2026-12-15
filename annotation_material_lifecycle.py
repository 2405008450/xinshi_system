"""云端每分钟清理过期暂存和已提交的删除队列；不在启动时迁移数据库。"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from sqlalchemy import text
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


def _try_job_lock(db: Session, job_key: int) -> bool:
    if db.get_bind().dialect.name != 'postgresql':
        return True
    return bool(db.execute(text('SELECT pg_try_advisory_xact_lock(73420, :key)'), {'key': job_key}).scalar())


def cleanup_once():
    with Session(engine) as db:
        if not _try_job_lock(db, 1):
            db.rollback()
            return
        if storage_mode()=='local':cleanup(db)
        from editor_screenshot_service import cleanup as cleanup_screenshots
        cleanup_screenshots(db)


def run_interpretation_tick_once():
    with Session(engine) as db:
        if not _try_job_lock(db, 2):
            db.rollback()
            return
    from interpretation_lifecycle import worker_once as interpretation_tick
    interpretation_tick()


def run_offboarding_tick_once():
    with Session(engine) as db:
        if not _try_job_lock(db, 3):
            db.rollback()
            return
        from offboarding_service import run_scheduled_offboarding_deactivation_once
        run_scheduled_offboarding_deactivation_once(db)


def run_report_reminders_once():
    from chat_time import now
    moment = now()
    if moment.hour < 16:
        return
    from work_report_reminders import send_due
    with Session(engine) as db:
        if _try_job_lock(db, 4):
            send_due(db, moment)


@asynccontextmanager
async def _noop_lifespan():
    yield


@asynccontextmanager
async def material_lifespan(app):
    from annotation_chat_ai_lifecycle import chat_ai_lifespan
    from notification_ws import notification_realtime_lifespan
    from discussion_chat_delivery import discussion_delivery_lifespan

    role = app_role()
    # 多台开发机共享业务库时，可只在本机关闭维护/调度任务，保留 API 和实时通知。
    jobs_enabled = os.getenv('APP_BACKGROUND_JOBS_ENABLED', 'true').strip().lower() in {'1', 'true', 'yes', 'on'}
    run_business_jobs = jobs_enabled and role in ('all', 'business')
    run_chat_delivery = jobs_enabled and role in ('all', 'chat')
    stop = asyncio.Event()
    task = None

    if run_business_jobs:
        async def worker():
            while not stop.is_set():
                try:
                    await asyncio.to_thread(run_report_reminders_once)
                except Exception:
                    logging.getLogger(__name__).exception('工作报告补填提醒检查失败，下一轮重试')
                try:
                    await asyncio.to_thread(cleanup_once)
                except Exception:
                    logging.getLogger(__name__).exception('项目资料清理失败，下一轮重试')
                try:
                    await asyncio.to_thread(run_interpretation_tick_once)
                except Exception:
                    logging.getLogger(__name__).exception('口译项目自动状态或跟进提醒检查失败，下一轮重试')
                try:
                    await asyncio.to_thread(run_offboarding_tick_once)
                except Exception:
                    logging.getLogger(__name__).exception('离职到期账号自动停用检查失败，下一轮重试')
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
