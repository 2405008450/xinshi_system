"""安排通知与安排同事务保存，提交成功后才发送实时推送。"""
from collections import defaultdict
from uuid import UUID

from business_time import business_now, business_iso

PENDING_KEY = 'resource_arrangement_notifications'


def create_arrangement_notifications(db, day, actor, changed_cells):
    from crud import create_notifications_for_users
    from resource_arrangement_service import cell_owners
    grouped = defaultdict(list)
    for cell in changed_cells:
        for owner in cell_owners(cell):
            grouped[UUID(str(owner['id']))].append(cell)
    if not grouped:
        return
    from models import AppUser
    active = {row.id for row in db.query(AppUser).filter(AppUser.id.in_(list(grouped)), AppUser.is_active.is_(True)).all()}
    moment = business_now()
    title = f'资源开拓每日安排 · {day.work_date.isoformat()}'
    pending = db.info.setdefault(PENDING_KEY, [])
    for recipient, cells in grouped.items():
        if recipient not in active:
            continue
        parts = [f'{actor.full_name or actor.username} 已安排／更新你的资源开拓工作。', f'日期：{day.work_date.isoformat()}']
        for cell in cells:
            parts.append(f'账号：{cell.platform_name}')
            targets = [target.get('label') or target.get('language_name') or {'internal':'内部安排','manual':'自选语种','request':'资源需求','request_project':'资源需求项目','recruitment_project':'招聘项目'}.get(target.get('kind'), '开拓目标') for target in cell.targets]
            if targets:
                parts.append('语种／目标：' + '、'.join(targets))
            if cell.role_tags:
                parts.append('岗位：' + '、'.join(cell.role_tags))
            if cell.remarks:
                parts.append('账号备注：' + cell.remarks)
        if day.remarks:
            parts.append('每日备注：' + day.remarks)
        parts.append('请前往“资源开拓 → 每日安排”查看并执行。')
        content = '\n'.join(parts)
        notices = create_notifications_for_users(db, [recipient], title=title, content=content,
            notification_type='resource_development_arrangement', related_project_type='resource_development',
            related_entity_id=day.id, commit=False, created_at=moment.replace(tzinfo=None))
        for notice in notices:
            pending.append((recipient, {'type':'notification', 'notification':{
                'id':str(notice.id), 'recipient_user_id':str(recipient), 'title':title, 'content':content,
                'notification_type':notice.notification_type, 'related_project_type':'resource_development',
                'related_entity_id':str(day.id), 'is_read':False, 'created_at':business_iso(moment)}}))


def dispatch_arrangement_notifications(db):
    import logging
    from notification_ws import dispatch_personal_message
    for recipient, payload in db.info.pop(PENDING_KEY, []):
        try:
            dispatch_personal_message(recipient, payload)
        except Exception:
            # 已存通知仍可在通知中心读取；推送异常不得将已保存安排伪装成保存失败。
            logging.getLogger(__name__).exception('每日安排已保存，负责人实时通知暂未完成')
