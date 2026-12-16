"""本人下一个实际出勤日 16:00 的会话铃铛提醒。"""
import logging
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import and_, func, inspect, select, union_all

from attendance_models import AttendanceClockSession, AttendanceDay
from chat_time import api_time
from models import AppNotification, AppUser
from notification_ws import dispatch_personal_message
from permission_service import role_permission_condition
from schemas import NotificationResponse
from task_models import DailyReport
from work_report_dates import makeup_deadline


def send_due(db, moment):
    moment = api_time(moment)
    if moment.hour < 16:
        return 0
    today = moment.date()
    inspector = inspect(db.connection())
    models = [m for m in (AttendanceClockSession, AttendanceDay) if inspector.has_table(m.__tablename__)]
    if not models:
        return 0
    # 今日有打卡才是本人的下一工作日，未打卡的休息日和全天请假日跳过。
    present = union_all(*(select(m.user_id).where(m.day == today, m.check_in.isnot(None)) for m in models))
    users = db.query(AppUser.id, AppUser.created_at).filter(
        AppUser.id.in_(present), AppUser.is_active.is_(True), AppUser.is_deleted.is_(False),
        role_permission_condition('reports:read'),
    )
    created = {uid: api_time(start).date() if start else None for uid, start in users}
    # 固定主键与调度事务锁共同防止重复推送，包括已读后重跑和服务重启。
    keys = {uid: uuid5(NAMESPACE_URL, f'xinshi/work-report-reminder/{uid}/{today}') for uid in created}
    if not keys:
        return 0
    sent = {key for key, in db.query(AppNotification.id).filter(AppNotification.id.in_(list(keys.values())))}
    pending = [uid for uid, key in keys.items() if key not in sent]
    if not pending:
        return 0
    history = union_all(*(select(m.user_id, m.day).where(
        m.user_id.in_(pending), m.day < today, m.check_in.isnot(None)
    ) for m in models)).subquery()
    previous = select(history.c.user_id, func.max(history.c.day).label('day')).group_by(history.c.user_id).subquery()
    missing = db.query(previous.c.user_id, previous.c.day).select_from(previous).outerjoin(
        DailyReport, and_(DailyReport.user_id == previous.c.user_id, DailyReport.report_date == previous.c.day,
                          DailyReport.status == 'finalized')
    ).filter(DailyReport.id.is_(None))
    messages = []
    for uid, day in missing:
        if created[uid] and day < created[uid]:
            continue
        notice = AppNotification(
            id=keys[uid], recipient_user_id=uid, notification_type='work_report_reminder',
            title=f'工作报告补填提醒 · {day}',
            content=(f'你上一个工作日（{day}）的工作报告尚未提交。今天是最后一个补填工作日，'
                     f'请在香港时间 {makeup_deadline(today):%Y-%m-%d %H:%M} 前补填并确认提交，'
                     '逾期无法补填。也别忘了填写今天的工作报告。'),
            is_read=False, created_at=moment.replace(tzinfo=None),
        )
        db.add(notice)
        messages.append((uid, NotificationResponse.model_validate(notice).model_dump(mode='json')))
    db.commit()
    for uid, payload in messages:
        try:
            dispatch_personal_message(uid, {'type': 'notification', 'notification': payload})
        except Exception:
            logging.getLogger(__name__).exception('工作报告补填提醒已保存，实时推送失败')
    return len(messages)
