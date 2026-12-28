"""离职交接手续核心业务服务：审批状态机、交接清单、邮箱释放、账号停用与定时调度。"""
from __future__ import annotations

from department_utils import ADMIN_DEPARTMENT_NAMES
import logging
import os
import secrets
from datetime import date, datetime, time
from typing import Iterable, Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, inspect, or_
from sqlalchemy.orm import Session, selectinload

from chat_time import BUSINESS_TIMEZONE as HK_TZ, api_time, now as hk_now
from hr_access import can_manage_hr
from models import AppNotification, AppUser, PushSubscription
from offboarding_models import (
    ACTIVE_OFFBOARDING_STATUSES,
    DEFAULT_CHECKLIST_TEMPLATES,
    OffboardingActionLog,
    OffboardingAttachment,
    OffboardingCase,
    OffboardingChecklistItem,
    OffboardingChecklistTemplate,
)
from offboarding_scan_service import (
    clean_employee_future_shifts,
    scan_employee_business,
    transfer_project_managers,
    transfer_workflow_and_tasks,
)
from offboarding_schemas import (
    ChecklistItemCreate,
    ChecklistItemUpdate,
    ChecklistItemsBatchCompletePayload,
    ChecklistTemplateCreate,
    ChecklistTemplateUpdate,
    CleanFutureShiftsPayload,
    OffboardingCancelPayload,
    OffboardingCaseCreate,
    OffboardingCaseUpdate,
    OffboardingCompletePayload,
    OffboardingDeactivatePayload,
    OffboardingDecisionPayload,
    OffboardingReleaseEmailPayload,
    TransferManagersPayload,
    TransferWorkflowTasksPayload,
)
from permission_registry import SUPER_ROLE_NAMES


logger = logging.getLogger(__name__)

ATTACHMENT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'offboarding_attachments')
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024


def _has_table(db: Session, table_name: str) -> bool:
    try:
        return inspect(db.connection()).has_table(table_name)
    except Exception:
        return False


def _user_name(user: Optional[AppUser]) -> str:
    if not user:
        return '系统自动执行'
    return (user.full_name or user.username or str(user.id)).strip()


def _normalize_hk_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=HK_TZ)
    return value.astimezone(HK_TZ)


def _default_deactivate_time(last_working_date: date) -> datetime:
    return datetime.combine(last_working_date, time(18, 30, 0), tzinfo=HK_TZ)


STATUS_LABELS = {
    'pending_manager': '待主管审批',
    'pending_hr': '待行政审批',
    'handover_in_progress': '交接办理中',
    'deactivated': '已停用待收尾',
    'completed': '已办结离职',
    'rejected': '已驳回',
    'cancelled': '已取消',
}


def is_hr_admin(db: Session, user: AppUser) -> bool:
    """行政与财务部成员、组织架构管理员（ethan/jimmy）或超级管理员具备全量离职管理权限。"""
    if not user or not user.is_active or getattr(user, 'is_deleted', False):
        return False
    if can_manage_hr(db, user):
        return True
    if (user.username or '').strip().lower() in {'ethan', 'jimmy'}:
        return True
    role_names = {ur.role.role_name for ur in (user.user_role or []) if ur.role}
    return bool(role_names & SUPER_ROLE_NAMES)


def require_hr_admin(db: Session, user: AppUser) -> None:
    if not is_hr_admin(db, user):
        raise HTTPException(403, '仅行政与财务部或系统管理员可执行此离职管理操作')


def _hr_recipient_ids(db: Session) -> list[UUID]:
    try:
        from organization_service import department_condition

        rows = (
            db.query(AppUser.id)
            .filter(
                AppUser.is_active.is_(True),
                AppUser.is_deleted.is_(False),
                department_condition(db, ADMIN_DEPARTMENT_NAMES),
            )
            .all()
        )
        return [row[0] for row in rows]
    except Exception:
        return []


def _queue_notifications(
    db: Session,
    recipient_ids: Iterable[UUID],
    title: str,
    content: str,
    entity_id: UUID,
    notification_type: str = 'offboarding',
) -> list[tuple[UUID, dict]]:
    moment = hk_now()
    local_now = moment.replace(tzinfo=None)
    events: list[tuple[UUID, dict]] = []
    if not _has_table(db, 'app_notification'):
        return events
    for uid in dict.fromkeys(uid for uid in recipient_ids if uid):
        notif = AppNotification(
            id=uuid4(),
            recipient_user_id=uid,
            title=title,
            content=content,
            notification_type=notification_type,
            related_entity_id=entity_id,
            is_read=False,
            created_at=local_now,
        )
        db.add(notif)
        events.append((
            uid,
            {
                'type': 'notification',
                'notification': {
                    'id': str(notif.id),
                    'recipient_user_id': str(uid),
                    'title': title,
                    'content': content,
                    'notification_type': notification_type,
                    'is_read': False,
                    'created_at': moment.isoformat(),
                    'related_entity_id': str(entity_id),
                },
            },
        ))
    return events


def _publish_notifications(events: list[tuple[UUID, dict]]) -> None:
    if not events:
        return
    from notification_ws import dispatch_personal_message

    for uid, payload in events:
        try:
            dispatch_personal_message(uid, payload)
        except Exception:
            logger.warning('offboarding notification realtime delivery skipped', exc_info=True)


def _add_log(
    db: Session,
    case: OffboardingCase,
    action: str,
    actor: Optional[AppUser],
    detail: str,
    metadata: Optional[dict] = None,
) -> None:
    db.add(
        OffboardingActionLog(
            case_id=case.id,
            action=action,
            actor_id=actor.id if actor else None,
            actor_name_snapshot=_user_name(actor),
            detail=detail,
            metadata_json=metadata,
            created_at=hk_now(),
        )
    )


def _generate_case_no(db: Session) -> str:
    prefix = f"OFF-{hk_now().strftime('%Y%m')}-"
    existing = (
        db.query(OffboardingCase.case_no)
        .filter(OffboardingCase.case_no.like(f'{prefix}%'))
        .all()
    )
    max_seq = 0
    for (code,) in existing:
        try:
            max_seq = max(max_seq, int(code.split('-')[-1]))
        except (ValueError, IndexError):
            continue
    return f'{prefix}{max_seq + 1:04d}'


def _ensure_templates_seeded(db: Session) -> list[OffboardingChecklistTemplate]:
    templates = (
        db.query(OffboardingChecklistTemplate)
        .filter(OffboardingChecklistTemplate.is_active.is_(True))
        .order_by(OffboardingChecklistTemplate.sort_order.asc(), OffboardingChecklistTemplate.created_at.asc())
        .all()
    )
    if templates:
        return templates
    if db.query(OffboardingChecklistTemplate).count() == 0:
        for tpl in DEFAULT_CHECKLIST_TEMPLATES:
            db.add(OffboardingChecklistTemplate(**tpl))
        db.flush()
        return (
            db.query(OffboardingChecklistTemplate)
            .filter(OffboardingChecklistTemplate.is_active.is_(True))
            .order_by(OffboardingChecklistTemplate.sort_order.asc())
            .all()
        )
    return []


def _instantiate_checklist_items(db: Session, case: OffboardingCase) -> list[OffboardingChecklistItem]:
    if case.checklist_items:
        return list(case.checklist_items)
    templates = _ensure_templates_seeded(db)
    created: list[OffboardingChecklistItem] = []
    for tpl in templates:
        assignee_id = None
        if tpl.default_assignee_type == 'specific_user':
            assignee_id = tpl.default_assignee_user_id
        elif tpl.default_assignee_type == 'manager':
            assignee_id = case.manager_approver_id or case.hr_owner_id
        else:
            assignee_id = case.hr_owner_id
        item = OffboardingChecklistItem(
            case_id=case.id,
            template_id=tpl.id,
            category=tpl.category,
            title=tpl.title,
            description=tpl.description,
            assignee_user_id=assignee_id,
            is_required_before_complete=tpl.is_required_before_complete,
            is_required_before_deactivate=tpl.is_required_before_deactivate,
            sort_order=tpl.sort_order,
            status='pending',
        )
        db.add(item)
        created.append(item)
    db.flush()
    return created


def _employee_snapshot(db: Session, employee: AppUser) -> dict:
    position = None
    hire_date = None
    if _has_table(db, 'system_department_member'):
        from department_models import DepartmentMember

        member = (
            db.query(DepartmentMember)
            .filter(DepartmentMember.user_id == employee.id)
            .first()
        )
        if member and member.position:
            position = member.position
    if _has_table(db, 'employee_employment'):
        from employee_employment import EmployeeEmployment

        emp = db.get(EmployeeEmployment, employee.id)
        if emp:
            hire_date = emp.hire_date
    return {
        'employee_name_snapshot': _user_name(employee),
        'username_snapshot': employee.username,
        'department_snapshot': employee.department,
        'position_snapshot': position,
        'hire_date_snapshot': hire_date,
    }


def _load_case(db: Session, case_id: UUID, *, for_update: bool = False) -> OffboardingCase:
    q = (
        db.query(OffboardingCase)
        .options(
            selectinload(OffboardingCase.employee),
            selectinload(OffboardingCase.initiator),
            selectinload(OffboardingCase.manager_approver),
            selectinload(OffboardingCase.hr_owner),
            selectinload(OffboardingCase.hr_approver),
            selectinload(OffboardingCase.account_deactivator),
            selectinload(OffboardingCase.email_releaser),
            selectinload(OffboardingCase.checklist_items).selectinload(OffboardingChecklistItem.assignee),
            selectinload(OffboardingCase.checklist_items).selectinload(OffboardingChecklistItem.completer),
            selectinload(OffboardingCase.attachments).selectinload(OffboardingAttachment.uploader),
            selectinload(OffboardingCase.action_logs),
        )
        .filter(OffboardingCase.id == case_id)
    )
    if for_update and db.get_bind().dialect.name == 'postgresql':
        q = q.with_for_update()
    case = q.first()
    if not case:
        raise HTTPException(404, '离职办理单不存在')
    return case


def can_view_case(db: Session, user: AppUser, case: OffboardingCase) -> bool:
    if is_hr_admin(db, user):
        return True
    if case.employee_id == user.id or case.initiator_id == user.id:
        return True
    if case.manager_approver_id == user.id or case.hr_owner_id == user.id:
        return True
    return any(item.assignee_user_id == user.id for item in (case.checklist_items or []))


def serialize_case_summary(case: OffboardingCase) -> dict:
    items = case.checklist_items or []
    total_items = len(items)
    done_items = sum(1 for item in items if item.status in ('completed', 'not_applicable'))
    required_pending = sum(
        1 for item in items if item.is_required_before_complete and item.status == 'pending'
    )
    deactivate_blocker_pending = sum(
        1 for item in items if item.is_required_before_deactivate and item.status == 'pending'
    )
    emp = case.employee
    current_email = emp.email if emp else None
    return api_time({
        'id': str(case.id),
        'case_no': case.case_no,
        'employee_id': str(case.employee_id),
        'employee_name': case.employee_name_snapshot,
        'username': case.username_snapshot,
        'department': case.department_snapshot,
        'position': case.position_snapshot,
        'hire_date': case.hire_date_snapshot.isoformat() if case.hire_date_snapshot else None,
        'employee_is_active': bool(emp.is_active) if emp else False,
        'current_email': current_email,
        'released_email': case.released_email,
        'email_released_at': case.email_released_at,
        'initiate_source': case.initiate_source,
        'initiator_id': str(case.initiator_id) if case.initiator_id else None,
        'initiator_name': _user_name(case.initiator) if case.initiator else None,
        'manager_approver_id': str(case.manager_approver_id) if case.manager_approver_id else None,
        'manager_approver_name': _user_name(case.manager_approver) if case.manager_approver else None,
        'hr_owner_id': str(case.hr_owner_id) if case.hr_owner_id else None,
        'hr_owner_name': _user_name(case.hr_owner) if case.hr_owner else None,
        'resignation_type': case.resignation_type,
        'resignation_reason': case.resignation_reason,
        'apply_date': case.apply_date.isoformat(),
        'last_working_date': case.last_working_date.isoformat(),
        'scheduled_deactivate_at': case.scheduled_deactivate_at,
        'auto_deactivate_enabled': case.auto_deactivate_enabled,
        'release_email_on_deactivate': case.release_email_on_deactivate,
        'clean_future_shifts_on_deactivate': case.clean_future_shifts_on_deactivate,
        'status': case.status,
        'account_deactivated_at': case.account_deactivated_at,
        'deactivation_mode': case.deactivation_mode,
        'future_shifts_cleaned_at': case.future_shifts_cleaned_at,
        'remarks': case.remarks,
        'checklist_progress': {
            'total': total_items,
            'completed': done_items,
            'required_pending': required_pending,
            'deactivate_blocker_pending': deactivate_blocker_pending,
        },
        'created_at': case.created_at,
        'updated_at': case.updated_at,
        'completed_at': case.completed_at,
    })


def serialize_case_detail(
    db: Session,
    case: OffboardingCase,
    current_user: AppUser,
    include_scan: bool = True,
    include_terminal: bool = False,
) -> dict:
    base = serialize_case_summary(case)
    hr_flag = is_hr_admin(db, current_user)
    base['manager_approved_at'] = case.manager_approved_at
    base['manager_decision_note'] = case.manager_decision_note
    base['hr_approved_at'] = case.hr_approved_at
    base['hr_approved_by_name'] = _user_name(case.hr_approver) if case.hr_approver else None
    base['hr_decision_note'] = case.hr_decision_note
    base['account_deactivated_by_name'] = _user_name(case.account_deactivator) if case.account_deactivator else (
        '系统自动执行' if case.account_deactivated_at else None
    )
    base['email_released_by_name'] = _user_name(case.email_releaser) if case.email_releaser else (
        '系统自动执行' if case.email_released_at else None
    )
    base['checklist_items'] = [
        {
            'id': str(item.id),
            'category': item.category,
            'title': item.title,
            'description': item.description,
            'assignee_user_id': str(item.assignee_user_id) if item.assignee_user_id else None,
            'assignee_name': _user_name(item.assignee) if item.assignee else None,
            'is_required_before_complete': item.is_required_before_complete,
            'is_required_before_deactivate': item.is_required_before_deactivate,
            'sort_order': item.sort_order,
            'status': item.status,
            'completed_by_name': _user_name(item.completer) if item.completer else None,
            'completed_at': item.completed_at,
            'note': item.note,
            'can_operate': bool(
                case.status in ('handover_in_progress', 'deactivated')
                and (hr_flag or item.assignee_user_id == current_user.id)
            ),
        }
        for item in (case.checklist_items or [])
    ]
    base['attachments'] = [
        {
            'id': str(att.id),
            'checklist_item_id': str(att.checklist_item_id) if att.checklist_item_id else None,
            'attachment_type': att.attachment_type,
            'original_name': att.original_name,
            'content_type': att.content_type,
            'file_size': att.file_size,
            'uploaded_by_name': _user_name(att.uploader) if att.uploader else None,
            'uploaded_at': att.uploaded_at,
        }
        for att in (case.attachments or [])
    ]
    base['action_logs'] = [
        {
            'id': str(log.id),
            'action': log.action,
            'actor_name': log.actor_name_snapshot,
            'detail': log.detail,
            'metadata': log.metadata_json,
            'created_at': log.created_at,
        }
        for log in (case.action_logs or [])
    ]
    base['permissions'] = {
        'is_hr_admin': hr_flag,
        'can_approve': bool(
            (case.status == 'pending_manager' and (case.manager_approver_id == current_user.id or hr_flag))
            or (case.status == 'pending_hr' and hr_flag)
        ),
        'can_cancel': bool(
            case.status in ('pending_manager', 'pending_hr', 'handover_in_progress')
            and case.account_deactivated_at is None
            and (hr_flag or case.employee_id == current_user.id)
        ),
        'can_manage_handover': bool(hr_flag and case.status in ('handover_in_progress', 'deactivated')),
        'can_transfer_business': bool(
            (hr_flag or case.manager_approver_id == current_user.id)
            and case.status in ('handover_in_progress', 'deactivated')
        ),
        'can_deactivate': bool(hr_flag and case.status == 'handover_in_progress' and case.account_deactivated_at is None),
        'can_release_email': bool(
            hr_flag
            and case.status in ('handover_in_progress', 'deactivated')
            and case.email_released_at is None
        ),
        'can_complete': bool(hr_flag and case.status in ('handover_in_progress', 'deactivated')),
    }
    if include_scan:
        if case.status == 'completed' and case.business_scan_snapshot and not include_terminal:
            base['business_scan'] = case.business_scan_snapshot
        else:
            base['business_scan'] = scan_employee_business(
                db,
                case.employee_id,
                case.last_working_date,
                include_terminal=include_terminal,
            )
    return api_time(base)


def create_offboarding_case(db: Session, current_user: AppUser, payload: OffboardingCaseCreate) -> dict:
    hr_flag = is_hr_admin(db, current_user)
    if payload.initiate_source == 'hr_direct':
        if not hr_flag:
            raise HTTPException(403, '仅行政与财务部或系统管理员可直接发起员工离职办理')
        if not payload.employee_id:
            raise HTTPException(422, '请选择离职员工')
        target_employee_id = payload.employee_id
    else:
        target_employee_id = current_user.id
        if not payload.manager_approver_id:
            raise HTTPException(422, '请选择直属主管/部门审批人')

    employee = db.query(AppUser).filter(AppUser.id == target_employee_id, AppUser.is_deleted.is_(False)).first()
    if not employee:
        raise HTTPException(404, '目标员工不存在')
    if not employee.is_active:
        raise HTTPException(400, '该员工账号已停用，无法重复发起离职办理')

    existing = (
        db.query(OffboardingCase)
        .filter(
            OffboardingCase.employee_id == employee.id,
            OffboardingCase.status.in_(ACTIVE_OFFBOARDING_STATUSES),
        )
        .first()
    )
    if existing:
        raise HTTPException(409, f'该员工已有进行中的离职单（{existing.case_no}），请勿重复发起')

    if payload.manager_approver_id == employee.id:
        raise HTTPException(422, '直属主管审批人不能选择离职员工本人')

    apply_date = payload.apply_date or hk_now().date()
    scheduled_at = (
        _normalize_hk_datetime(payload.scheduled_deactivate_at)
        if payload.scheduled_deactivate_at
        else _default_deactivate_time(payload.last_working_date)
    )
    initial_status = 'handover_in_progress' if payload.initiate_source == 'hr_direct' else 'pending_manager'
    hr_owner_id = payload.hr_owner_id or (current_user.id if hr_flag else None)

    snapshot = _employee_snapshot(db, employee)
    case = OffboardingCase(
        case_no=_generate_case_no(db),
        employee_id=employee.id,
        **snapshot,
        initiate_source=payload.initiate_source,
        initiator_id=current_user.id,
        manager_approver_id=payload.manager_approver_id,
        hr_owner_id=hr_owner_id,
        resignation_type=payload.resignation_type,
        resignation_reason=payload.resignation_reason,
        apply_date=apply_date,
        last_working_date=payload.last_working_date,
        scheduled_deactivate_at=scheduled_at,
        auto_deactivate_enabled=payload.auto_deactivate_enabled,
        release_email_on_deactivate=payload.release_email_on_deactivate,
        clean_future_shifts_on_deactivate=payload.clean_future_shifts_on_deactivate,
        status=initial_status,
        hr_approved_at=hk_now() if initial_status == 'handover_in_progress' else None,
        hr_approved_by=current_user.id if initial_status == 'handover_in_progress' else None,
        remarks=payload.remarks,
    )
    db.add(case)
    db.flush()

    source_text = '行政直接发起离职办理' if payload.initiate_source == 'hr_direct' else '员工提交离职申请'
    _add_log(
        db,
        case,
        'created',
        current_user,
        f'{source_text}，最后工作日 {payload.last_working_date.isoformat()}，计划停用时间 {scheduled_at.strftime("%Y-%m-%d %H:%M")}（UTC+8）',
    )

    events: list[tuple[UUID, dict]] = []
    if initial_status == 'pending_manager':
        if case.manager_approver_id:
            events.extend(
                _queue_notifications(
                    db,
                    [case.manager_approver_id],
                    f'离职审批待办 · {case.employee_name_snapshot}',
                    f'{case.employee_name_snapshot} 提交了离职申请（{case.case_no}），最后工作日 {case.last_working_date.isoformat()}，请尽快审批。',
                    case.id,
                )
            )
    else:
        items = _instantiate_checklist_items(db, case)
        notify_targets = {case.employee_id}
        if case.manager_approver_id:
            notify_targets.add(case.manager_approver_id)
        for item in items:
            if item.assignee_user_id:
                notify_targets.add(item.assignee_user_id)
        events.extend(
            _queue_notifications(
                db,
                notify_targets,
                f'离职交接已开启 · {case.employee_name_snapshot}',
                f'离职单 {case.case_no} 已进入交接办理阶段，最后工作日 {case.last_working_date.isoformat()}，请及时办理负责的交接事项。',
                case.id,
            )
        )

    kicked_user_id = None
    if initial_status == 'handover_in_progress' and payload.deactivate_immediately:
        _, deact_events, kicked_user_id = execute_account_deactivation(
            db,
            case,
            current_user,
            mode='manual',
            note='管理人员发起离职时选择立即停用账号',
            force_ignore_blockers=True,
            complete_immediately=False,
        )
        events.extend(deact_events)

    db.commit()
    _publish_notifications(events)
    if kicked_user_id:
        from notification_ws import dispatch_force_disconnect

        dispatch_force_disconnect(kicked_user_id, '您的账号已被管理人员停用并进入离职交接程序')
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def update_offboarding_case(db: Session, case_id: UUID, current_user: AppUser, payload: OffboardingCaseUpdate) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status in ('completed', 'rejected', 'cancelled'):
        raise HTTPException(400, '已终结的离职单不可修改')

    changes: list[str] = []
    data = payload.model_dump(exclude_unset=True)
    if 'scheduled_deactivate_at' in data and data['scheduled_deactivate_at'] is not None:
        data['scheduled_deactivate_at'] = _normalize_hk_datetime(data['scheduled_deactivate_at'])
    for field, value in data.items():
        if getattr(case, field) != value:
            setattr(case, field, value)
            changes.append(field)
    if changes:
        case.updated_at = hk_now()
        _add_log(db, case, 'updated', current_user, f'更新离职单配置：{", ".join(changes)}')
        db.commit()
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def approve_offboarding_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingDecisionPayload,
) -> dict:
    case = _load_case(db, case_id, for_update=True)
    hr_flag = is_hr_admin(db, current_user)
    moment = hk_now()
    events: list[tuple[UUID, dict]] = []

    if case.status == 'pending_manager':
        if case.manager_approver_id != current_user.id and not hr_flag:
            raise HTTPException(403, '仅指定直属主管或行政与财务部可审批此离职申请')
        case.status = 'pending_hr'
        case.manager_approved_at = moment
        case.manager_decision_note = payload.note
        case.updated_at = moment
        _add_log(db, case, 'manager_approved', current_user, f'主管审批通过。{payload.note or ""}'.strip())
        events.extend(
            _queue_notifications(
                db,
                _hr_recipient_ids(db) + ([case.hr_owner_id] if case.hr_owner_id else []),
                f'离职待行政终审 · {case.employee_name_snapshot}',
                f'{case.employee_name_snapshot} 的离职申请（{case.case_no}）已通过主管审批，请行政/人事终审并开启交接。',
                case.id,
            )
        )
    elif case.status == 'pending_hr':
        require_hr_admin(db, current_user)
        if payload.last_working_date:
            case.last_working_date = payload.last_working_date
        if payload.scheduled_deactivate_at:
            case.scheduled_deactivate_at = _normalize_hk_datetime(payload.scheduled_deactivate_at)
        if payload.hr_owner_id:
            case.hr_owner_id = payload.hr_owner_id
        elif not case.hr_owner_id:
            case.hr_owner_id = current_user.id
        case.status = 'handover_in_progress'
        case.hr_approved_at = moment
        case.hr_approved_by = current_user.id
        case.hr_decision_note = payload.note
        case.updated_at = moment
        items = _instantiate_checklist_items(db, case)
        _add_log(
            db,
            case,
            'hr_approved',
            current_user,
            f'行政/人事终审通过，进入交接办理阶段（共生成 {len(items)} 项交接清单）。{payload.note or ""}'.strip(),
        )
        notify_targets = {case.employee_id}
        if case.manager_approver_id:
            notify_targets.add(case.manager_approver_id)
        for item in items:
            if item.assignee_user_id:
                notify_targets.add(item.assignee_user_id)
        events.extend(
            _queue_notifications(
                db,
                notify_targets,
                f'离职交接已开启 · {case.employee_name_snapshot}',
                f'离职单 {case.case_no} 已通过终审并进入交接办理阶段，请相关经办人按期完成交接事项。',
                case.id,
            )
        )
    else:
        raise HTTPException(400, '当前状态不支持审批通过')

    db.commit()
    _publish_notifications(events)
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def reject_offboarding_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingDecisionPayload,
) -> dict:
    case = _load_case(db, case_id, for_update=True)
    hr_flag = is_hr_admin(db, current_user)
    moment = hk_now()
    if case.status == 'pending_manager':
        if case.manager_approver_id != current_user.id and not hr_flag:
            raise HTTPException(403, '仅指定直属主管或行政与财务部可驳回此申请')
        case.manager_decision_note = payload.note
        action = 'manager_rejected'
    elif case.status == 'pending_hr':
        require_hr_admin(db, current_user)
        case.hr_decision_note = payload.note
        action = 'hr_rejected'
    else:
        raise HTTPException(400, '当前状态不可驳回')

    case.status = 'rejected'
    case.updated_at = moment
    _add_log(db, case, action, current_user, f'审批驳回。原因：{payload.note or "未填写"}')
    events = _queue_notifications(
        db,
        [case.employee_id],
        f'离职申请已驳回 · {case.case_no}',
        f'您的离职申请（{case.case_no}）已被 {_user_name(current_user)} 驳回。原因：{payload.note or "未填写"}',
        case.id,
    )
    db.commit()
    _publish_notifications(events)
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def cancel_offboarding_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingCancelPayload,
) -> dict:
    case = _load_case(db, case_id, for_update=True)
    hr_flag = is_hr_admin(db, current_user)
    if not (hr_flag or case.employee_id == current_user.id):
        raise HTTPException(403, '仅行政与财务部或申请人本人可撤回/取消离职单')
    if case.account_deactivated_at is not None or case.status not in ('pending_manager', 'pending_hr', 'handover_in_progress'):
        raise HTTPException(400, '账号已停用或离职单已终结，无法取消')

    case.status = 'cancelled'
    case.updated_at = hk_now()
    _add_log(db, case, 'cancelled', current_user, f'取消离职单。原因：{payload.reason or "未填写"}')
    targets = {case.employee_id}
    if case.manager_approver_id:
        targets.add(case.manager_approver_id)
    if case.hr_owner_id:
        targets.add(case.hr_owner_id)
    targets.discard(current_user.id)
    events = _queue_notifications(
        db,
        targets,
        f'离职单已取消 · {case.employee_name_snapshot}',
        f'离职单 {case.case_no} 已被 {_user_name(current_user)} 取消。原因：{payload.reason or "未填写"}',
        case.id,
    )
    db.commit()
    _publish_notifications(events)
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def release_employee_email(
    db: Session,
    case: OffboardingCase,
    actor: Optional[AppUser],
    note: Optional[str] = None,
) -> dict:
    """归档并释放离职员工企业邮箱，删除发件邮箱授权，以便新员工无缝复用。"""
    if case.email_released_at is not None:
        return {
            'already_released': True,
            'released_email': case.released_email,
            'mail_account_deleted': False,
        }

    employee = db.get(AppUser, case.employee_id)
    moment = hk_now()
    previous_email = (employee.email or '').strip() if employee else ''
    mail_account_deleted = False

    if _has_table(db, 'user_mail_account'):
        from daily_report_mail_models import UserMailAccount

        acc = db.get(UserMailAccount, case.employee_id)
        if acc is not None:
            if not previous_email and acc.email_snapshot:
                previous_email = acc.email_snapshot.strip()
            db.delete(acc)
            mail_account_deleted = True

    if _has_table(db, 'user_mail_profile'):
        from daily_report_mail_models import UserMailProfile

        profile = db.get(UserMailProfile, case.employee_id)
        if profile is not None:
            profile.signature_enabled = False
            profile.updated_at = moment.replace(tzinfo=None)

    if employee and employee.email:
        employee.email = None
        employee.updated_at = moment.replace(tzinfo=None)

    case.released_email = previous_email or None
    case.email_released_at = moment
    case.email_released_by = actor.id if actor else None
    case.updated_at = moment

    detail = (
        f'已归档并释放企业邮箱 {previous_email}（可供新员工复用）'
        if previous_email
        else '员工未绑定企业邮箱，已标记邮箱检查与清理完成'
    )
    if mail_account_deleted:
        detail += '，并已注销个人发件邮箱授权'
    if note:
        detail += f'。备注：{note}'
    _add_log(
        db,
        case,
        'email_released',
        actor,
        detail,
        metadata={'released_email': previous_email or None, 'mail_account_deleted': mail_account_deleted},
    )
    db.flush()
    return {
        'already_released': False,
        'released_email': previous_email or None,
        'mail_account_deleted': mail_account_deleted,
    }


def execute_account_deactivation(
    db: Session,
    case: OffboardingCase,
    actor: Optional[AppUser],
    *,
    mode: str = 'manual',
    note: Optional[str] = None,
    force_ignore_blockers: bool = False,
    complete_immediately: bool = False,
    release_email: Optional[bool] = None,
    clean_future_shifts: Optional[bool] = None,
) -> tuple[dict, list[tuple[UUID, dict]], Optional[UUID]]:
    """执行账号停用、邮箱释放、未来排班清理及推送订阅注销（幂等）。"""
    if case.account_deactivated_at is not None:
        return {'already_deactivated': True}, [], None

    if mode == 'manual' and not force_ignore_blockers:
        blockers = [
            item.title
            for item in (case.checklist_items or [])
            if item.is_required_before_deactivate and item.status == 'pending'
        ]
        if blockers:
            raise HTTPException(
                400,
                f'尚有停用前必办交接项未完成：{", ".join(blockers[:5])}。请先完成交接或勾选忽略阻塞项强制停用。',
            )

    moment = hk_now()
    employee = db.get(AppUser, case.employee_id)
    if not employee:
        raise HTTPException(404, '目标员工账号不存在')

    # 1. 停用账号（软停用，保留历史记录）
    employee.is_active = False
    employee.updated_at = moment.replace(tzinfo=None)

    # 2. 清理 Web Push 订阅
    deleted_push = 0
    if _has_table(db, 'push_subscription'):
        deleted_push = (
            db.query(PushSubscription)
            .filter(PushSubscription.user_id == employee.id)
            .delete(synchronize_session=False)
        )

    # 3. 释放企业邮箱
    should_release_email = case.release_email_on_deactivate if release_email is None else release_email
    email_result = None
    if should_release_email and case.email_released_at is None:
        email_result = release_employee_email(db, case, actor, note='随账号停用自动释放')

    # 4. 清理未来排班与值班
    should_clean_shifts = case.clean_future_shifts_on_deactivate if clean_future_shifts is None else clean_future_shifts
    shift_result = None
    if should_clean_shifts and case.future_shifts_cleaned_at is None:
        shift_result = clean_employee_future_shifts(db, case.employee_id, case.last_working_date, actor.id if actor else None)
        case.future_shifts_cleaned_at = moment
        _add_log(
            db,
            case,
            'shifts_cleaned',
            actor,
            (
                f'已清理 {case.last_working_date.isoformat()} 之后的未来排班与值班：'
                f'单日排班 {shift_result["removed_shift_overrides"]} 条，'
                f'周末值班 {shift_result["removed_weekend_duties"]} 条，'
                f'周末夜班 {shift_result["removed_night_duties"]} 条'
            ),
            metadata=shift_result,
        )

    # 5. 固化业务扫描快照
    case.business_scan_snapshot = scan_employee_business(db, case.employee_id, case.last_working_date)
    case.account_deactivated_at = moment
    case.account_deactivated_by = actor.id if actor else None
    case.deactivation_mode = mode
    case.updated_at = moment

    # 判断是否直接办结
    pending_required = [
        item for item in (case.checklist_items or [])
        if item.is_required_before_complete and item.status == 'pending'
    ]
    if complete_immediately and not pending_required:
        case.status = 'completed'
        case.completed_at = moment
    else:
        case.status = 'deactivated'

    mode_label = '定时自动停用' if mode == 'scheduled' else '行政手动停用'
    log_detail = f'已执行{mode_label}，账号已禁止登录并清理 {deleted_push} 条推送订阅。'
    if note:
        log_detail += f' 备注：{note}'
    _add_log(
        db,
        case,
        'account_deactivated',
        actor,
        log_detail,
        metadata={
            'mode': mode,
            'deleted_push_subscriptions': deleted_push,
            'email_result': email_result,
            'shift_result': shift_result,
        },
    )
    if case.status == 'completed':
        _add_log(db, case, 'completed', actor, '停用账号并同步办结离职档案')

    notify_targets = set(_hr_recipient_ids(db))
    if case.hr_owner_id:
        notify_targets.add(case.hr_owner_id)
    if case.manager_approver_id:
        notify_targets.add(case.manager_approver_id)
    events = _queue_notifications(
        db,
        notify_targets,
        f'离职账号已停用 · {case.employee_name_snapshot}',
        f'员工 {case.employee_name_snapshot}（{case.case_no}）账号已通过{mode_label}生效，当前状态：{STATUS_LABELS.get(case.status, case.status)}。',
        case.id,
    )
    db.flush()
    return (
        {
            'already_deactivated': False,
            'status': case.status,
            'email_result': email_result,
            'shift_result': shift_result,
            'deleted_push_subscriptions': deleted_push,
        },
        events,
        employee.id,
    )


def manual_deactivate_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingDeactivatePayload,
) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '仅交接办理中的离职单可执行停用')
    _, events, kicked_user_id = execute_account_deactivation(
        db,
        case,
        current_user,
        mode='manual',
        note=payload.note,
        force_ignore_blockers=payload.force_ignore_blockers,
        complete_immediately=payload.complete_immediately,
        release_email=payload.release_email,
        clean_future_shifts=payload.clean_future_shifts,
    )
    db.commit()
    _publish_notifications(events)
    if kicked_user_id:
        from notification_ws import dispatch_force_disconnect

        dispatch_force_disconnect(kicked_user_id, '您的账号已因离职办理停用，系统已自动退出登录')
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def manual_release_email_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingReleaseEmailPayload,
) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不支持释放企业邮箱')
    release_employee_email(db, case, current_user, note=payload.note)
    db.commit()
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def complete_offboarding_case(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: OffboardingCompletePayload,
) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不可办结离职单')

    pending_required = [
        item.title
        for item in (case.checklist_items or [])
        if item.is_required_before_complete and item.status == 'pending'
    ]
    if pending_required:
        raise HTTPException(400, f'尚有必办交接项未完成：{", ".join(pending_required[:5])}')

    events: list[tuple[UUID, dict]] = []
    kicked_user_id = None
    if case.account_deactivated_at is None:
        _, events, kicked_user_id = execute_account_deactivation(
            db,
            case,
            current_user,
            mode='manual',
            note=payload.note,
            force_ignore_blockers=True,
            complete_immediately=True,
        )
    else:
        moment = hk_now()
        case.status = 'completed'
        case.completed_at = moment
        case.updated_at = moment
        case.business_scan_snapshot = scan_employee_business(db, case.employee_id, case.last_working_date)
        _add_log(db, case, 'completed', current_user, f'行政确认办结离职档案。{payload.note or ""}'.strip())

    db.commit()
    _publish_notifications(events)
    if kicked_user_id:
        from notification_ws import dispatch_force_disconnect

        dispatch_force_disconnect(kicked_user_id, '您的账号已因离职办结停用，系统已自动退出登录')
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def run_scheduled_offboarding_deactivation_once(db: Session) -> int:
    """后台每分钟轮询：自动停用到期的离职员工账号。"""
    if not _has_table(db, 'offboarding_case'):
        return 0
    moment = hk_now()
    due_ids = [
        row[0]
        for row in (
            db.query(OffboardingCase.id)
            .filter(
                OffboardingCase.status == 'handover_in_progress',
                OffboardingCase.auto_deactivate_enabled.is_(True),
                OffboardingCase.account_deactivated_at.is_(None),
                OffboardingCase.scheduled_deactivate_at <= moment,
            )
            .all()
        )
    ]
    processed = 0
    for case_id in due_ids:
        case = _load_case(db, case_id, for_update=True)
        if case.account_deactivated_at is not None or case.status != 'handover_in_progress':
            continue
        _, events, kicked_user_id = execute_account_deactivation(
            db,
            case,
            None,
            mode='scheduled',
            note='到达预定离职停用时间，系统自动停用账号',
            force_ignore_blockers=True,
        )
        db.commit()
        _publish_notifications(events)
        if kicked_user_id:
            from notification_ws import dispatch_force_disconnect

            dispatch_force_disconnect(kicked_user_id, '已到达离职生效时间，您的账号已自动停用')
        processed += 1
    return processed


def add_checklist_item(db: Session, case_id: UUID, current_user: AppUser, payload: ChecklistItemCreate) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不可增补交接项')
    item = OffboardingChecklistItem(
        case_id=case.id,
        category=payload.category,
        title=payload.title.strip(),
        description=payload.description,
        assignee_user_id=payload.assignee_user_id or case.hr_owner_id,
        is_required_before_complete=payload.is_required_before_complete,
        is_required_before_deactivate=payload.is_required_before_deactivate,
        sort_order=payload.sort_order,
        status='pending',
    )
    db.add(item)
    case.updated_at = hk_now()
    _add_log(db, case, 'checklist_added', current_user, f'增补交接项：{item.title}')
    events = []
    if item.assignee_user_id:
        events = _queue_notifications(
            db,
            [item.assignee_user_id],
            f'新增离职交接事项 · {case.employee_name_snapshot}',
            f'您被指派办理离职单 {case.case_no} 的交接项「{item.title}」。',
            case.id,
        )
    db.commit()
    _publish_notifications(events)
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def update_checklist_item(db: Session, item_id: UUID, current_user: AppUser, payload: ChecklistItemUpdate) -> dict:
    item = db.get(OffboardingChecklistItem, item_id)
    if not item:
        raise HTTPException(404, '交接项不存在')
    case = _load_case(db, item.case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前离职单状态不可更新交接项')
    hr_flag = is_hr_admin(db, current_user)
    if not (hr_flag or item.assignee_user_id == current_user.id):
        raise HTTPException(403, '仅该交接项经办人或行政与财务部可办理此项')

    data = payload.model_dump(exclude_unset=True)
    if not hr_flag:
        for restricted in ('assignee_user_id', 'is_required_before_complete', 'is_required_before_deactivate'):
            data.pop(restricted, None)

    moment = hk_now()
    if 'assignee_user_id' in data:
        item.assignee_user_id = data['assignee_user_id']
    if 'is_required_before_complete' in data:
        item.is_required_before_complete = data['is_required_before_complete']
    if 'is_required_before_deactivate' in data:
        item.is_required_before_deactivate = data['is_required_before_deactivate']
    if 'note' in data:
        item.note = data['note']
    if 'status' in data and data['status'] is not None:
        item.status = data['status']
        if data['status'] in ('completed', 'not_applicable'):
            item.completed_by = current_user.id
            item.completed_at = moment
        else:
            item.completed_by = None
            item.completed_at = None

    item.updated_at = moment
    case.updated_at = moment
    status_map = {'pending': '重置为待处理', 'completed': '已确认完成', 'not_applicable': '标记不涉及'}
    _add_log(
        db,
        case,
        'checklist_updated',
        current_user,
        f'交接项「{item.title}」{status_map.get(item.status, item.status)}。{item.note or ""}'.strip(),
    )
    db.commit()
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def batch_complete_checklist_items(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    payload: ChecklistItemsBatchCompletePayload,
) -> dict:
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前离职单状态不可更新交接项')

    hr_flag = is_hr_admin(db, current_user)
    all_items = list(case.checklist_items or [])
    operable_items = (
        all_items
        if hr_flag
        else [item for item in all_items if item.assignee_user_id == current_user.id]
    )
    if not hr_flag and not operable_items:
        raise HTTPException(403, '仅交接项经办人或行政与财务部可执行一键办结')

    pending_items = [item for item in operable_items if item.status == 'pending']
    if not pending_items:
        raise HTTPException(400, '当前没有待处理的交接项')

    moment = hk_now()
    note_text = (payload.note or '').strip()
    for item in pending_items:
        item.status = 'completed'
        item.completed_by = current_user.id
        item.completed_at = moment
        item.updated_at = moment
        if note_text:
            item.note = note_text

    case.updated_at = moment
    titles = [item.title for item in pending_items]
    preview = '、'.join(titles[:5]) + (' 等' if len(titles) > 5 else '')
    detail_text = f'一键办结 {len(pending_items)} 项待处理交接事项：{preview}。'
    if note_text:
        detail_text += f' 备注：{note_text}'
    _add_log(
        db,
        case,
        'checklist_batch_completed',
        current_user,
        detail_text,
        metadata={
            'completed_count': len(pending_items),
            'item_ids': [str(item.id) for item in pending_items],
        },
    )
    db.commit()
    return serialize_case_detail(db, _load_case(db, case.id), current_user)


def handle_transfer_tasks(db: Session, case_id: UUID, current_user: AppUser, payload: TransferWorkflowTasksPayload) -> dict:
    case = _load_case(db, case_id, for_update=True)
    if not (is_hr_admin(db, current_user) or case.manager_approver_id == current_user.id):
        raise HTTPException(403, '仅行政与财务部或直属主管可执行一键任务转交')
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不可执行业务转交')
    target = db.query(AppUser).filter(AppUser.id == payload.target_user_id, AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).first()
    if not target or target.id == case.employee_id:
        raise HTTPException(422, '请选择有效的在职交接人（不能是离职员工本人）')

    result = transfer_workflow_and_tasks(
        db,
        case.employee_id,
        target,
        current_user,
        workflow_instance_ids=payload.workflow_instance_ids,
        responsibility_ids=payload.responsibility_ids,
        non_project_task_ids=payload.non_project_task_ids,
        disable_recurrence_ids=payload.disable_recurrence_ids,
        transfer_all=payload.transfer_all,
        note=payload.note,
    )
    _add_log(
        db,
        case,
        'business_transferred',
        current_user,
        (
            f'已转交任务至 {_user_name(target)}：'
            f'执行任务 {result["transferred_workflow_instances"]} 项，'
            f'协作职责 {result["transferred_responsibilities"]} 项，'
            f'非项目任务 {result["transferred_non_project_tasks"]} 项，'
            f'停用周期模板 {result["disabled_recurrences"]} 项'
        ),
        metadata=result,
    )
    case.updated_at = hk_now()
    events = _queue_notifications(
        db,
        [target.id],
        f'离职工作交接通知 · {case.employee_name_snapshot}',
        f'{_user_name(current_user)} 已将 {case.employee_name_snapshot} 的在途任务批量交接给您，请前往工作台查看。',
        case.id,
    )
    db.commit()
    _publish_notifications(events)
    return {'result': result, 'case': serialize_case_detail(db, _load_case(db, case.id), current_user)}


def handle_transfer_managers(db: Session, case_id: UUID, current_user: AppUser, payload: TransferManagersPayload) -> dict:
    case = _load_case(db, case_id, for_update=True)
    if not (is_hr_admin(db, current_user) or case.manager_approver_id == current_user.id):
        raise HTTPException(403, '仅行政与财务部或直属主管可执行项目主责转交')
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不可执行主责转交')
    target = db.query(AppUser).filter(AppUser.id == payload.target_user_id, AppUser.is_active.is_(True), AppUser.is_deleted.is_(False)).first()
    if not target or target.id == case.employee_id:
        raise HTTPException(422, '请选择有效的在职接收人')

    reason_text = (payload.note or '').strip() or f'离职办理统一交接（{case.case_no}）'
    result = transfer_project_managers(
        db,
        case.employee_id,
        target,
        translation_project_ids=payload.translation_project_ids,
        annotation_project_ids=payload.annotation_project_ids,
        interpretation_project_ids=payload.interpretation_project_ids,
        recruitment_project_ids=payload.recruitment_project_ids,
        items=[item.model_dump() for item in payload.items],
        transfer_all=payload.transfer_all,
        include_terminal=payload.include_terminal,
        actor=current_user,
        reason=reason_text,
    )
    _add_log(
        db,
        case,
        'business_transferred',
        current_user,
        (
            f'已批量转交项目主负责人至 {_user_name(target)}：'
            f'标注 {result["transferred_annotation_projects"]} 个（项目经理 {result["transferred_annotation_project_managers"]} / 客户经理 {result["transferred_annotation_client_managers"]}），'
            f'笔译 {result["transferred_translation_projects"]} 个，'
            f'口译 {result["transferred_interpretation_projects"]} 个，'
            f'招聘 {result["transferred_recruitment_projects"]} 个。原因：{reason_text}'
        ),
        metadata=result,
    )
    case.updated_at = hk_now()
    events = _queue_notifications(
        db,
        [target.id],
        f'离职项目主责交接通知 · {case.employee_name_snapshot}',
        f'{_user_name(current_user)} 已将 {case.employee_name_snapshot} 负责的 {result["total_transferred"]} 项项目归属转交给您。交接原因：{reason_text}',
        case.id,
    )
    db.commit()
    _publish_notifications(events)
    return {
        'result': result,
        'case': serialize_case_detail(
            db,
            _load_case(db, case.id),
            current_user,
            include_terminal=payload.include_terminal,
        ),
    }


def handle_clean_future_shifts(db: Session, case_id: UUID, current_user: AppUser, payload: CleanFutureShiftsPayload) -> dict:
    require_hr_admin(db, current_user)
    case = _load_case(db, case_id, for_update=True)
    if case.status not in ('handover_in_progress', 'deactivated'):
        raise HTTPException(400, '当前状态不可清理未来排班')
    cutoff = payload.after_date or case.last_working_date
    result = clean_employee_future_shifts(db, case.employee_id, cutoff, current_user.id)
    case.future_shifts_cleaned_at = hk_now()
    case.updated_at = hk_now()
    _add_log(
        db,
        case,
        'shifts_cleaned',
        current_user,
        (
            f'手动清理 {cutoff.isoformat()} 之后的排班与值班：'
            f'单日排班 {result["removed_shift_overrides"]} 条，'
            f'周末值班 {result["removed_weekend_duties"]} 条，'
            f'周末夜班 {result["removed_night_duties"]} 条'
        ),
        metadata=result,
    )
    db.commit()
    return {'result': result, 'case': serialize_case_detail(db, _load_case(db, case.id), current_user)}


def list_cases(
    db: Session,
    current_user: AppUser,
    *,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    resignation_type: Optional[str] = None,
    department: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    account_deactivated: Optional[bool] = None,
    email_released: Optional[bool] = None,
    skip: int = 0,
    limit: int = 20,
) -> dict:
    require_hr_admin(db, current_user)
    q = db.query(OffboardingCase).options(
        selectinload(OffboardingCase.employee),
        selectinload(OffboardingCase.initiator),
        selectinload(OffboardingCase.manager_approver),
        selectinload(OffboardingCase.hr_owner),
        selectinload(OffboardingCase.checklist_items),
    )
    if keyword and keyword.strip():
        pat = f'%{keyword.strip()}%'
        q = q.filter(
            or_(
                OffboardingCase.case_no.ilike(pat),
                OffboardingCase.employee_name_snapshot.ilike(pat),
                OffboardingCase.username_snapshot.ilike(pat),
                OffboardingCase.department_snapshot.ilike(pat),
                OffboardingCase.released_email.ilike(pat),
            )
        )
    if status:
        q = q.filter(OffboardingCase.status == status)
    if resignation_type:
        q = q.filter(OffboardingCase.resignation_type == resignation_type)
    if department and department.strip():
        q = q.filter(OffboardingCase.department_snapshot.ilike(f'%{department.strip()}%'))
    if date_from:
        q = q.filter(OffboardingCase.last_working_date >= date_from)
    if date_to:
        q = q.filter(OffboardingCase.last_working_date <= date_to)
    if account_deactivated is True:
        q = q.filter(OffboardingCase.account_deactivated_at.is_not(None))
    elif account_deactivated is False:
        q = q.filter(OffboardingCase.account_deactivated_at.is_(None))
    if email_released is True:
        q = q.filter(OffboardingCase.email_released_at.is_not(None))
    elif email_released is False:
        q = q.filter(OffboardingCase.email_released_at.is_(None))

    total = q.count()
    rows = q.order_by(OffboardingCase.created_at.desc()).offset(skip).limit(limit).all()

    # 顶部统计看板
    all_status_counts = dict(
        db.query(OffboardingCase.status, func.count(OffboardingCase.id))
        .group_by(OffboardingCase.status)
        .all()
    )
    today = hk_now().date()
    soon_cutoff = datetime.combine(today, time(23, 59, 59), tzinfo=HK_TZ)
    from datetime import timedelta
    soon_count = (
        db.query(OffboardingCase)
        .filter(
            OffboardingCase.status == 'handover_in_progress',
            OffboardingCase.account_deactivated_at.is_(None),
            OffboardingCase.scheduled_deactivate_at <= soon_cutoff + timedelta(days=3),
        )
        .count()
    )

    return {
        'items': [serialize_case_summary(row) for row in rows],
        'total': total,
        'stats': {
            'pending_approval': all_status_counts.get('pending_manager', 0) + all_status_counts.get('pending_hr', 0),
            'handover_in_progress': all_status_counts.get('handover_in_progress', 0),
            'deactivating_soon': soon_count,
            'deactivated': all_status_counts.get('deactivated', 0),
            'completed': all_status_counts.get('completed', 0),
        },
    }


def list_my_offboarding(db: Session, current_user: AppUser) -> dict:
    """个人中心视角：本人的离职单 + 待我审批 + 待我核销的交接项。"""
    my_cases = (
        db.query(OffboardingCase)
        .options(
            selectinload(OffboardingCase.employee),
            selectinload(OffboardingCase.manager_approver),
            selectinload(OffboardingCase.hr_owner),
            selectinload(OffboardingCase.checklist_items),
        )
        .filter(OffboardingCase.employee_id == current_user.id)
        .order_by(OffboardingCase.created_at.desc())
        .all()
    )

    hr_flag = is_hr_admin(db, current_user)
    approval_filter = (
        (OffboardingCase.status == 'pending_manager') & (OffboardingCase.manager_approver_id == current_user.id)
    )
    if hr_flag:
        approval_filter = or_(approval_filter, OffboardingCase.status == 'pending_hr')

    pending_approvals = (
        db.query(OffboardingCase)
        .options(
            selectinload(OffboardingCase.employee),
            selectinload(OffboardingCase.manager_approver),
            selectinload(OffboardingCase.hr_owner),
            selectinload(OffboardingCase.checklist_items),
        )
        .filter(approval_filter)
        .order_by(OffboardingCase.created_at.desc())
        .all()
    )

    my_checklist_items = (
        db.query(OffboardingChecklistItem)
        .join(OffboardingCase, OffboardingCase.id == OffboardingChecklistItem.case_id)
        .options(selectinload(OffboardingChecklistItem.case))
        .filter(
            OffboardingChecklistItem.assignee_user_id == current_user.id,
            OffboardingChecklistItem.status == 'pending',
            OffboardingCase.status.in_(['handover_in_progress', 'deactivated']),
        )
        .order_by(OffboardingCase.last_working_date.asc(), OffboardingChecklistItem.sort_order.asc())
        .all()
    )

    return api_time({
        'my_cases': [serialize_case_summary(row) for row in my_cases],
        'pending_approvals': [serialize_case_summary(row) for row in pending_approvals],
        'pending_checklist_items': [
            {
                'id': str(item.id),
                'case_id': str(item.case_id),
                'case_no': item.case.case_no,
                'employee_name': item.case.employee_name_snapshot,
                'last_working_date': item.case.last_working_date.isoformat(),
                'category': item.category,
                'title': item.title,
                'description': item.description,
                'is_required_before_complete': item.is_required_before_complete,
                'is_required_before_deactivate': item.is_required_before_deactivate,
            }
            for item in my_checklist_items
        ],
    })


def list_templates(db: Session, current_user: AppUser) -> list[dict]:
    require_hr_admin(db, current_user)
    _ensure_templates_seeded(db)
    db.commit()
    rows = (
        db.query(OffboardingChecklistTemplate)
        .options(selectinload(OffboardingChecklistTemplate.default_assignee))
        .order_by(OffboardingChecklistTemplate.sort_order.asc(), OffboardingChecklistTemplate.created_at.asc())
        .all()
    )
    return api_time([
        {
            'id': str(row.id),
            'category': row.category,
            'title': row.title,
            'description': row.description,
            'default_assignee_type': row.default_assignee_type,
            'default_assignee_user_id': str(row.default_assignee_user_id) if row.default_assignee_user_id else None,
            'default_assignee_name': _user_name(row.default_assignee) if row.default_assignee else None,
            'is_required_before_complete': row.is_required_before_complete,
            'is_required_before_deactivate': row.is_required_before_deactivate,
            'sort_order': row.sort_order,
            'is_active': row.is_active,
        }
        for row in rows
    ])


def create_template(db: Session, current_user: AppUser, payload: ChecklistTemplateCreate) -> dict:
    require_hr_admin(db, current_user)
    row = OffboardingChecklistTemplate(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return api_time({'id': str(row.id), 'title': row.title, 'category': row.category})


def update_template(db: Session, template_id: UUID, current_user: AppUser, payload: ChecklistTemplateUpdate) -> dict:
    require_hr_admin(db, current_user)
    row = db.get(OffboardingChecklistTemplate, template_id)
    if not row:
        raise HTTPException(404, '交接清单模板不存在')
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    row.updated_at = hk_now()
    db.commit()
    return api_time({'id': str(row.id), 'title': row.title, 'category': row.category})


def delete_template(db: Session, template_id: UUID, current_user: AppUser) -> None:
    require_hr_admin(db, current_user)
    row = db.get(OffboardingChecklistTemplate, template_id)
    if not row:
        raise HTTPException(404, '交接清单模板不存在')
    db.delete(row)
    db.commit()


async def save_attachment(
    db: Session,
    case_id: UUID,
    current_user: AppUser,
    file: UploadFile,
    attachment_type: str = 'other',
    checklist_item_id: Optional[UUID] = None,
) -> dict:
    case = _load_case(db, case_id)
    if not can_view_case(db, current_user, case):
        raise HTTPException(403, '无权上传此离职单附件')
    content = await file.read()
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(413, '单个附件大小不能超过 20MB')
    os.makedirs(ATTACHMENT_ROOT, exist_ok=True)
    ext = os.path.splitext(file.filename or '')[1][:20]
    storage_name = f'{uuid4().hex}_{secrets.token_hex(4)}{ext}'
    full_path = os.path.join(ATTACHMENT_ROOT, storage_name)
    with open(full_path, 'wb') as fp:
        fp.write(content)

    att = OffboardingAttachment(
        case_id=case.id,
        checklist_item_id=checklist_item_id,
        attachment_type=attachment_type,
        original_name=(file.filename or 'attachment')[:255],
        storage_name=storage_name,
        content_type=(file.content_type or 'application/octet-stream')[:255],
        file_size=len(content),
        uploaded_by=current_user.id,
        uploaded_at=hk_now(),
    )
    db.add(att)
    _add_log(db, case, 'attachment_uploaded', current_user, f'上传离职附件：{att.original_name}')
    db.commit()
    return api_time({
        'id': str(att.id),
        'original_name': att.original_name,
        'attachment_type': att.attachment_type,
        'file_size': att.file_size,
        'uploaded_at': att.uploaded_at,
    })


def get_attachment_for_download(db: Session, attachment_id: UUID, current_user: AppUser) -> tuple[OffboardingAttachment, str]:
    att = db.get(OffboardingAttachment, attachment_id)
    if not att:
        raise HTTPException(404, '附件不存在')
    case = _load_case(db, att.case_id)
    if not can_view_case(db, current_user, case):
        raise HTTPException(403, '无权下载此附件')
    full_path = os.path.join(ATTACHMENT_ROOT, att.storage_name)
    if not os.path.isfile(full_path):
        raise HTTPException(404, '附件文件不存在')
    return att, full_path


def delete_attachment(db: Session, attachment_id: UUID, current_user: AppUser) -> None:
    att = db.get(OffboardingAttachment, attachment_id)
    if not att:
        raise HTTPException(404, '附件不存在')
    if not (is_hr_admin(db, current_user) or att.uploaded_by == current_user.id):
        raise HTTPException(403, '仅上传人或行政与财务部可删除此附件')
    full_path = os.path.join(ATTACHMENT_ROOT, att.storage_name)
    db.delete(att)
    db.commit()
    try:
        if os.path.isfile(full_path):
            os.remove(full_path)
    except OSError:
        logger.warning('failed to delete offboarding attachment file: %s', full_path)
