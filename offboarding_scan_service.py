"""离职交接系统业务全景扫描与一键联动服务。

扫描并支持一键转交/清理：
1. 项目执行任务（WorkflowInstance / ProjectWorkbenchResponsibility）
2. 项目经理与客户经理主责（TranslationProject / AnnotationProject / RecruitmentProject）
3. 非项目个人任务与周期任务（NonProjectTask / NonProjectTaskRecurrence）
4. 未来排班、周末值班与周末夜班（EmployeeShiftOverride / WeekendDutyPlan / NightDutyPlan）
5. 未审批考勤与年假余额参考（AttendanceCompTimeRequest / EmployeeLeave / EmployeeEmployment）
6. 企业邮箱与发件授权状态（AppUser.email / UserMailAccount / UserMailProfile）
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import func, inspect, or_, select
from sqlalchemy.orm import Session

from chat_time import api_time, now as hk_now
from models import AppUser, EmployeeLeave, EmployeeShiftOverride, TranslationProject
from workflow_models import ProjectWorkbenchResponsibility, WorkflowInstance, WorkflowLog


MODULE_LABELS = {
    'translation': '笔译项目',
    'interpretation': '口译项目',
    'annotation': '标注项目',
    'recruitment': '招聘项目',
}

TERMINAL_PROJECT_STATUSES = {
    'ended',
    'settled',
    'closed',
    'cancelled',
    'terminated',
    'actively_abandoned',
    'resource_sourcing_cancelled',
    'completed',
    '已结束',
    '已结款',
    '已取消',
    '项目结案',
}


def _has_table(db: Session, table_name: str) -> bool:
    try:
        return inspect(db.connection()).has_table(table_name)
    except Exception:
        return False


def _user_label(user: Optional[AppUser]) -> str:
    if not user:
        return ''
    return (user.full_name or user.username or '').strip()


def _client_short_name(proj) -> str:
    direct = getattr(proj, 'client_short_name', None)
    if direct:
        return str(direct).strip()
    client = getattr(proj, 'client', None)
    if client:
        return (getattr(client, 'short_name', None) or getattr(client, 'full_name', None) or '').strip()
    return ''


def _latest_project_client_manager_ids(db: Session, project_type: str, employee_id: UUID) -> list[UUID]:
    if not _has_table(db, 'project_client_manager_change'):
        return []
    from project_client_manager import ProjectClientManagerChange

    row = ProjectClientManagerChange
    ranked = (
        select(
            row.project_id,
            row.new_manager_id,
            func.row_number()
            .over(partition_by=row.project_id, order_by=row.revision.desc())
            .label('rank'),
        )
        .where(row.project_type == project_type)
        .subquery()
    )
    return [
        item[0]
        for item in db.execute(
            select(ranked.c.project_id).where(ranked.c.rank == 1, ranked.c.new_manager_id == employee_id)
        ).all()
    ]


def _make_manager_entry(module: str, role: str, proj, status_val: Optional[str], fallback_title: str) -> dict:
    order_no = getattr(proj, 'order_no', None) or str(proj.id)[:8]
    title = getattr(proj, 'project_name', None) or getattr(proj, 'source_file_name', None) or order_no or fallback_title
    status_str = status_val or 'active'
    return {
        'key': f'{module}:{role}:{proj.id}',
        'id': str(proj.id),
        'module': module,
        'role': role,
        'order_no': order_no,
        'title': title,
        'client_short_name': _client_short_name(proj),
        'status': status_str,
        'is_terminal': status_str in TERMINAL_PROJECT_STATUSES,
    }


def scan_employee_business(
    db: Session,
    employee_id: UUID,
    after_date: Optional[date] = None,
    include_terminal: bool = False,
) -> dict:
    """实时扫描目标员工名下在途（或含历史）业务、排班、考勤与邮箱绑定。"""
    cutoff = after_date or hk_now().date()
    user = db.get(AppUser, employee_id)

    # 1. 工作流执行任务 & 非主责协作职责
    workflow_items: list[dict] = []
    if _has_table(db, 'workflow_instance'):
        rows = (
            db.query(WorkflowInstance)
            .filter(
                WorkflowInstance.current_assignee_id == employee_id,
                or_(
                    WorkflowInstance.project_status.is_(None),
                    ~WorkflowInstance.project_status.in_(TERMINAL_PROJECT_STATUSES),
                ),
            )
            .all()
        )
        for row in rows:
            proj = row.translation_project
            workflow_items.append({
                'id': str(row.id),
                'kind': 'workflow_instance',
                'module': 'translation',
                'order_no': getattr(proj, 'order_no', None) or str(row.id)[:8],
                'title': getattr(proj, 'project_name', None) or '笔译执行任务',
                'stage': row.current_stage_key,
                'status': row.project_status or 'pending',
            })

    responsibility_items: list[dict] = []
    manager_projects: list[dict] = []
    seen_manager_keys: set[tuple[str, str, UUID]] = set()

    def _append_manager(module: str, role: str, proj, status_val: Optional[str], fallback_title: str) -> None:
        if proj is None:
            return
        if not include_terminal and status_val in TERMINAL_PROJECT_STATUSES:
            return
        dedup_key = (module, role, proj.id)
        if dedup_key in seen_manager_keys:
            return
        seen_manager_keys.add(dedup_key)
        manager_projects.append(_make_manager_entry(module, role, proj, status_val, fallback_title))

    if _has_table(db, 'project_workbench_responsibility'):
        resp_rows = (
            db.query(ProjectWorkbenchResponsibility)
            .filter(ProjectWorkbenchResponsibility.assignee_id == employee_id)
            .all()
        )
        for row in resp_rows:
            proj = row.project
            if proj is None:
                continue
            status_val = getattr(proj, 'project_status', None) or getattr(proj, 'status', None)
            # 标注/口译/招聘的项目经理职责统一归入「项目经理 / 客户经理主责」，与各板块离职交接对齐
            if row.role_code == 'project_manager' and row.project_type in ('annotation', 'interpretation', 'recruitment'):
                _append_manager(
                    row.project_type,
                    'project_manager',
                    proj,
                    status_val,
                    f"{MODULE_LABELS.get(row.project_type, row.project_type)}",
                )
                continue
            if status_val in TERMINAL_PROJECT_STATUSES:
                continue
            responsibility_items.append({
                'id': str(row.id),
                'kind': 'project_responsibility',
                'module': row.project_type,
                'order_no': getattr(proj, 'order_no', None) or str(row.project_id)[:8],
                'title': getattr(proj, 'project_name', None) or f"{MODULE_LABELS.get(row.project_type, row.project_type)}协作职责",
                'role_code': row.role_code,
                'status': status_val or 'active',
            })

    # 2. 四大板块项目经理 / 客户经理主责
    if _has_table(db, 'translation_project'):
        t_q = db.query(TranslationProject).filter(TranslationProject.project_manager_id == employee_id)
        if not include_terminal:
            t_q = t_q.filter(
                or_(
                    TranslationProject.project_status.is_(None),
                    ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                )
            )
        for row in t_q.all():
            _append_manager('translation', 'project_manager', row, row.project_status or 'pending', '笔译项目')

        t_cm_ids = _latest_project_client_manager_ids(db, 'translation', employee_id)
        if t_cm_ids:
            t_cm_q = db.query(TranslationProject).filter(TranslationProject.id.in_(t_cm_ids))
            if not include_terminal:
                t_cm_q = t_cm_q.filter(
                    or_(
                        TranslationProject.project_status.is_(None),
                        ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                    )
                )
            for row in t_cm_q.all():
                _append_manager('translation', 'client_manager', row, row.project_status or 'pending', '笔译项目')

    if _has_table(db, 'annotation_project'):
        from annotation_models import AnnotationProject

        a_q = db.query(AnnotationProject).filter(AnnotationProject.client_manager_id == employee_id)
        if not include_terminal:
            a_q = a_q.filter(~AnnotationProject.project_status.in_(TERMINAL_PROJECT_STATUSES))
        for row in a_q.all():
            _append_manager('annotation', 'client_manager', row, row.project_status, '标注项目')

    if _has_table(db, 'interpretation_project'):
        from interpretation_models import InterpretationProject

        i_cm_ids = _latest_project_client_manager_ids(db, 'interpretation', employee_id)
        if i_cm_ids:
            i_cm_q = db.query(InterpretationProject).filter(InterpretationProject.id.in_(i_cm_ids))
            if not include_terminal:
                i_cm_q = i_cm_q.filter(
                    or_(
                        InterpretationProject.project_status.is_(None),
                        ~InterpretationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                    )
                )
            for row in i_cm_q.all():
                _append_manager('interpretation', 'client_manager', row, getattr(row, 'project_status', None) or 'active', '口译项目')

    if _has_table(db, 'recruitment_project'):
        from recruitment_models import RecruitmentProject

        r_q = db.query(RecruitmentProject).filter(RecruitmentProject.client_manager_id == employee_id)
        if not include_terminal:
            r_q = r_q.filter(
                or_(
                    RecruitmentProject.project_status.is_(None),
                    ~RecruitmentProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                )
            )
        for row in r_q.all():
            _append_manager('recruitment', 'client_manager', row, getattr(row, 'project_status', None) or 'active', '招聘项目')

    manager_projects.sort(key=lambda item: (item['module'], item['role'], item['order_no']))

    # 3. 非项目个人任务与周期任务
    non_project_tasks: list[dict] = []
    active_recurrences: list[dict] = []
    if _has_table(db, 'non_project_task'):
        from task_models import NonProjectTask

        task_rows = (
            db.query(NonProjectTask)
            .filter(
                NonProjectTask.assignee_id == employee_id,
                NonProjectTask.status.in_(['pending', 'in_progress']),
            )
            .all()
        )
        for row in task_rows:
            planned = getattr(row, 'planned_completion_at', None)
            non_project_tasks.append({
                'id': str(row.id),
                'title': getattr(row, 'task_name', None) or '非项目任务',
                'status': row.status,
                'due_date': planned.date().isoformat() if planned else None,
            })

    if _has_table(db, 'non_project_task_recurrence'):
        from task_models import NonProjectTaskRecurrence

        rec_rows = (
            db.query(NonProjectTaskRecurrence)
            .filter(
                NonProjectTaskRecurrence.assignee_id == employee_id,
                NonProjectTaskRecurrence.is_active.is_(True),
            )
            .all()
        )
        for row in rec_rows:
            active_recurrences.append({
                'id': str(row.id),
                'title': getattr(row, 'task_name', None) or '周期任务模板',
            })

    # 4. 未来排班、周末值班与周末夜班
    future_shift_overrides: list[dict] = []
    if _has_table(db, 'employee_shift_override'):
        override_rows = (
            db.query(EmployeeShiftOverride)
            .filter(
                EmployeeShiftOverride.user_id == employee_id,
                EmployeeShiftOverride.schedule_date > cutoff,
            )
            .order_by(EmployeeShiftOverride.schedule_date.asc())
            .all()
        )
        for row in override_rows:
            future_shift_overrides.append({
                'id': str(row.id),
                'date': row.schedule_date.isoformat(),
                'shift_code': row.shift_code,
            })

    future_weekend_duties: list[dict] = []
    if _has_table(db, 'weekend_duty_plan'):
        from weekend_duty import WeekendDutyPlan

        month_start = cutoff.replace(day=1)
        plans = db.query(WeekendDutyPlan).filter(WeekendDutyPlan.month >= month_start).all()
        for plan in plans:
            for entry in plan.assignments or []:
                if str(entry.get('user_id')) == str(employee_id) and str(entry.get('date', '')) > cutoff.isoformat():
                    future_weekend_duties.append({
                        'month': plan.month.strftime('%Y-%m'),
                        'date': entry.get('date'),
                        'department': entry.get('department'),
                    })

    future_night_duties: list[dict] = []
    if _has_table(db, 'weekend_night_duty_plan'):
        from weekend_night_duty import NightDutyPlan

        month_start = cutoff.replace(day=1)
        night_plans = db.query(NightDutyPlan).filter(NightDutyPlan.month >= month_start).all()
        for plan in night_plans:
            seen_dates: set[str] = set()
            for entry in (plan.assignments or []) + (plan.published or []):
                d = str(entry.get('date', ''))
                if str(entry.get('user_id')) == str(employee_id) and d > cutoff.isoformat() and d not in seen_dates:
                    seen_dates.add(d)
                    future_night_duties.append({
                        'month': plan.month.strftime('%Y-%m'),
                        'date': d,
                        'mode': entry.get('mode'),
                    })

    # 5. 考勤待办与年假参考
    pending_comp_time_count = 0
    if _has_table(db, 'attendance_comp_time_request'):
        from attendance_models import AttendanceCompTimeRequest

        pending_comp_time_count = (
            db.query(AttendanceCompTimeRequest)
            .filter(
                AttendanceCompTimeRequest.user_id == employee_id,
                AttendanceCompTimeRequest.status == 'pending',
            )
            .count()
        )

    future_leave_count = 0
    if _has_table(db, 'employee_leave'):
        cutoff_dt = datetime.combine(cutoff, datetime.max.time())
        future_leave_count = (
            db.query(EmployeeLeave)
            .filter(
                EmployeeLeave.employee_id == employee_id,
                EmployeeLeave.end_date > cutoff_dt,
            )
            .count()
        )

    employment_info = {
        'hire_date': None,
        'annual_leave_year': cutoff.year,
        'annual_leave_days': None,
        'annual_leave_next_increase': None,
    }
    if _has_table(db, 'employee_employment'):
        from employee_employment import EmployeeEmployment, values as employment_values

        emp_row = db.get(EmployeeEmployment, employee_id)
        if emp_row and emp_row.hire_date:
            raw_emp = employment_values(emp_row.hire_date, cutoff)
            employment_info = {
                'hire_date': raw_emp['hire_date'].isoformat() if raw_emp.get('hire_date') else None,
                'annual_leave_year': raw_emp.get('annual_leave_year'),
                'annual_leave_days': raw_emp.get('annual_leave_days'),
                'annual_leave_next_increase': (
                    raw_emp['annual_leave_next_increase'].isoformat()
                    if raw_emp.get('annual_leave_next_increase')
                    else None
                ),
            }

    # 6. 企业邮箱与发件授权状态
    mail_info = {
        'email': user.email if user else None,
        'mail_account_bound': False,
        'mail_account_verified': False,
        'mail_profile_configured': False,
    }
    if user and _has_table(db, 'user_mail_account'):
        from daily_report_mail_models import UserMailAccount, UserMailProfile

        acc = db.get(UserMailAccount, employee_id)
        if acc is not None:
            mail_info['mail_account_bound'] = True
            mail_info['mail_account_verified'] = bool(acc.is_verified)
        if _has_table(db, 'user_mail_profile'):
            prof = db.get(UserMailProfile, employee_id)
            mail_info['mail_profile_configured'] = prof is not None

    summary = {
        'workflow_task_count': len(workflow_items) + len(responsibility_items),
        'manager_project_count': len(manager_projects),
        'non_project_task_count': len(non_project_tasks),
        'active_recurrence_count': len(active_recurrences),
        'future_shift_count': len(future_shift_overrides) + len(future_weekend_duties) + len(future_night_duties),
        'pending_attendance_count': pending_comp_time_count + future_leave_count,
        'has_bound_email': bool(mail_info['email'] or mail_info['mail_account_bound']),
    }

    return api_time({
        'cutoff_date': cutoff.isoformat(),
        'summary': summary,
        'workflow_tasks': workflow_items,
        'project_responsibilities': responsibility_items,
        'manager_projects': manager_projects,
        'non_project_tasks': non_project_tasks,
        'active_recurrences': active_recurrences,
        'future_shift_overrides': future_shift_overrides,
        'future_weekend_duties': future_weekend_duties,
        'future_night_duties': future_night_duties,
        'attendance': {
            'pending_comp_time_count': pending_comp_time_count,
            'future_leave_count': future_leave_count,
            **employment_info,
        },
        'mail': mail_info,
    })


def transfer_workflow_and_tasks(
    db: Session,
    employee_id: UUID,
    target_user: AppUser,
    actor: AppUser,
    *,
    workflow_instance_ids: list[UUID],
    responsibility_ids: list[UUID],
    non_project_task_ids: list[UUID],
    disable_recurrence_ids: list[UUID],
    transfer_all: bool = False,
    note: Optional[str] = None,
) -> dict:
    """批量转交离职员工的执行任务、项目协作职责、非项目任务，并可停用周期任务。"""
    moment = hk_now()
    local_now = moment.replace(tzinfo=None)
    transferred_wf = 0
    transferred_resp = 0
    transferred_tasks = 0
    disabled_recurrences = 0

    if _has_table(db, 'workflow_instance') and (transfer_all or workflow_instance_ids):
        q = db.query(WorkflowInstance).filter(
            WorkflowInstance.current_assignee_id == employee_id,
            or_(
                WorkflowInstance.project_status.is_(None),
                ~WorkflowInstance.project_status.in_(TERMINAL_PROJECT_STATUSES),
            ),
        )
        if not transfer_all:
            q = q.filter(WorkflowInstance.id.in_(workflow_instance_ids))
        for inst in q.all():
            inst.current_assignee_id = target_user.id
            inst.updated_at = local_now
            if _has_table(db, 'workflow_log'):
                db.add(
                    WorkflowLog(
                        id=uuid4(),
                        workflow_instance_id=inst.id,
                        operator_id=actor.id,
                        from_stage=inst.current_stage_key,
                        to_stage=inst.current_stage_key,
                        direction='forward',
                        description=f'离职交接自动转交至 {_user_label(target_user)}',
                        note=note or '离职交接转交',
                        next_assignee_id=target_user.id,
                        created_at=local_now,
                    )
                )
            transferred_wf += 1

    if _has_table(db, 'project_workbench_responsibility') and (transfer_all or responsibility_ids):
        q = db.query(ProjectWorkbenchResponsibility).filter(
            ProjectWorkbenchResponsibility.assignee_id == employee_id
        )
        if not transfer_all:
            q = q.filter(ProjectWorkbenchResponsibility.id.in_(responsibility_ids))
        for resp in q.all():
            if resp.role_code == 'project_manager' and resp.project_type in ('annotation', 'interpretation', 'recruitment'):
                continue
            proj = resp.project
            status_val = getattr(proj, 'project_status', None) or getattr(proj, 'status', None)
            if status_val in TERMINAL_PROJECT_STATUSES:
                continue
            resp.assignee_id = target_user.id
            resp.updated_at = local_now
            transferred_resp += 1

    if _has_table(db, 'non_project_task') and (transfer_all or non_project_task_ids):
        from task_models import NonProjectTask

        q = db.query(NonProjectTask).filter(
            NonProjectTask.assignee_id == employee_id,
            NonProjectTask.status.in_(['pending', 'in_progress']),
        )
        if not transfer_all:
            q = q.filter(NonProjectTask.id.in_(non_project_task_ids))
        for task in q.all():
            task.assignee_id = target_user.id
            if hasattr(task, 'updated_at'):
                task.updated_at = local_now
            transferred_tasks += 1

    if _has_table(db, 'non_project_task_recurrence') and (transfer_all or disable_recurrence_ids):
        from task_models import NonProjectTaskRecurrence

        q = db.query(NonProjectTaskRecurrence).filter(
            NonProjectTaskRecurrence.assignee_id == employee_id,
            NonProjectTaskRecurrence.is_active.is_(True),
        )
        if not transfer_all:
            q = q.filter(NonProjectTaskRecurrence.id.in_(disable_recurrence_ids))
        for rec in q.all():
            rec.is_active = False
            if hasattr(rec, 'updated_at'):
                rec.updated_at = local_now
            disabled_recurrences += 1

    db.flush()
    return {
        'transferred_workflow_instances': transferred_wf,
        'transferred_responsibilities': transferred_resp,
        'transferred_non_project_tasks': transferred_tasks,
        'disabled_recurrences': disabled_recurrences,
        'target_user_id': str(target_user.id),
        'target_user_name': _user_label(target_user),
    }


def _reject_pending_handover_requests(
    db: Session,
    *,
    actor_id: Optional[UUID],
    now_dt: datetime,
    responsibility_ids: Optional[list[UUID]] = None,
    annotation_project_ids: Optional[list[UUID]] = None,
    manager_role: Optional[str] = None,
    note: str,
) -> None:
    if not (_has_table(db, 'project_manager_handover_request') and _has_table(db, 'project_manager_handover_item')):
        return
    from workflow_models import ProjectManagerHandoverItem, ProjectManagerHandoverRequest

    q = (
        db.query(ProjectManagerHandoverRequest)
        .join(ProjectManagerHandoverItem, ProjectManagerHandoverItem.request_id == ProjectManagerHandoverRequest.id)
        .filter(ProjectManagerHandoverRequest.status == 'pending')
    )
    if manager_role:
        q = q.filter(ProjectManagerHandoverRequest.manager_role == manager_role)
    if responsibility_ids:
        q = q.filter(ProjectManagerHandoverItem.project_responsibility_id.in_(responsibility_ids))
    elif annotation_project_ids:
        q = q.filter(ProjectManagerHandoverItem.annotation_project_id.in_(annotation_project_ids))
    else:
        return

    for pending in q.all():
        pending.status = 'rejected'
        pending.decision_note = note
        pending.decided_by = actor_id
        pending.decided_at = now_dt


def _create_direct_handover_request(
    db: Session,
    *,
    actor_id: Optional[UUID],
    target_user_id: UUID,
    manager_role: str,
    reason: str,
    now_dt: datetime,
    items_payload: list[dict],
) -> Optional[UUID]:
    if not items_payload or not (
        _has_table(db, 'project_manager_handover_request') and _has_table(db, 'project_manager_handover_item')
    ):
        return None
    from workflow_models import ProjectManagerHandoverItem, ProjectManagerHandoverRequest

    req = ProjectManagerHandoverRequest(
        id=uuid4(),
        requester_id=actor_id or target_user_id,
        target_manager_id=target_user_id,
        handover_mode='admin_direct',
        manager_role=manager_role,
        reason=reason,
        status='accepted',
        decided_by=actor_id or target_user_id,
        decided_at=now_dt,
    )
    req.items = [ProjectManagerHandoverItem(id=uuid4(), **item) for item in items_payload]
    db.add(req)
    db.flush()
    return req.id


def transfer_project_managers(
    db: Session,
    employee_id: UUID,
    target_user: AppUser,
    *,
    translation_project_ids: Optional[list[UUID]] = None,
    annotation_project_ids: Optional[list[UUID]] = None,
    interpretation_project_ids: Optional[list[UUID]] = None,
    recruitment_project_ids: Optional[list[UUID]] = None,
    items: Optional[list[dict]] = None,
    transfer_all: bool = False,
    include_terminal: bool = False,
    actor: Optional[AppUser] = None,
    reason: Optional[str] = None,
) -> dict:
    """批量转交离职员工在四大板块担任的项目经理 / 客户经理归属，对齐各板块原生审计与联动。"""
    local_now = hk_now().replace(tzinfo=None)
    actor_id = actor.id if actor else None
    normalized_reason = (reason or '').strip() or '离职办理统一交接'

    # 归类需要转交的 (module, role) -> set[UUID]
    selected: dict[tuple[str, str], set[UUID]] = {}
    if items:
        for entry in items:
            mod = entry['module'] if isinstance(entry, dict) else entry.module
            role = entry['role'] if isinstance(entry, dict) else entry.role
            pid = entry['project_id'] if isinstance(entry, dict) else entry.project_id
            selected.setdefault((mod, role), set()).add(pid)
    if translation_project_ids:
        selected.setdefault(('translation', 'project_manager'), set()).update(translation_project_ids)
        selected.setdefault(('translation', 'client_manager'), set()).update(translation_project_ids)
    if annotation_project_ids:
        selected.setdefault(('annotation', 'project_manager'), set()).update(annotation_project_ids)
        selected.setdefault(('annotation', 'client_manager'), set()).update(annotation_project_ids)
    if interpretation_project_ids:
        selected.setdefault(('interpretation', 'project_manager'), set()).update(interpretation_project_ids)
        selected.setdefault(('interpretation', 'client_manager'), set()).update(interpretation_project_ids)
    if recruitment_project_ids:
        selected.setdefault(('recruitment', 'project_manager'), set()).update(recruitment_project_ids)
        selected.setdefault(('recruitment', 'client_manager'), set()).update(recruitment_project_ids)

    def _want(module: str, role: str) -> tuple[bool, Optional[set[UUID]]]:
        if transfer_all:
            return True, None
        ids = selected.get((module, role))
        return (bool(ids), ids)

    t_pm_count = 0
    t_cm_count = 0
    a_pm_count = 0
    a_cm_count = 0
    i_pm_count = 0
    i_cm_count = 0
    r_pm_count = 0
    r_cm_count = 0

    # 1. 笔译 · 项目经理
    want, ids = _want('translation', 'project_manager')
    if want and _has_table(db, 'translation_project'):
        q = db.query(TranslationProject).filter(TranslationProject.project_manager_id == employee_id)
        if not include_terminal:
            q = q.filter(
                or_(
                    TranslationProject.project_status.is_(None),
                    ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                )
            )
        if ids is not None:
            q = q.filter(TranslationProject.id.in_(ids))
        for proj in q.all():
            proj.project_manager_id = target_user.id
            proj.updated_at = local_now
            t_pm_count += 1

    # 2. 笔译 · 客户经理（走 project_client_manager.apply 写入不可覆盖变更记录）
    want, ids = _want('translation', 'client_manager')
    if want and _has_table(db, 'translation_project') and _has_table(db, 'project_client_manager_change'):
        from project_client_manager import apply as apply_project_client_manager

        cm_ids = _latest_project_client_manager_ids(db, 'translation', employee_id)
        if ids is not None:
            cm_ids = [pid for pid in cm_ids if pid in ids]
        if cm_ids:
            q = db.query(TranslationProject).filter(TranslationProject.id.in_(cm_ids))
            if not include_terminal:
                q = q.filter(
                    or_(
                        TranslationProject.project_status.is_(None),
                        ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                    )
                )
            for proj in q.all():
                apply_project_client_manager(db, 'translation', proj, target_user.id, normalized_reason, actor_id)
                proj.updated_at = local_now
                t_cm_count += 1

    # 3. 标注 · 项目经理（对齐标注离职直接移交：去重 + 失效待确认 + 变更日志 + 群聊/审计同步）
    want, ids = _want('annotation', 'project_manager')
    if want and _has_table(db, 'project_workbench_responsibility') and _has_table(db, 'annotation_project'):
        q = db.query(ProjectWorkbenchResponsibility).filter(
            ProjectWorkbenchResponsibility.annotation_project_id.isnot(None),
            ProjectWorkbenchResponsibility.role_code == 'project_manager',
            ProjectWorkbenchResponsibility.assignee_id == employee_id,
        )
        if ids is not None:
            q = q.filter(ProjectWorkbenchResponsibility.annotation_project_id.in_(ids))
        rows = []
        for row in q.all():
            proj = row.project
            if proj is None:
                continue
            status_val = getattr(proj, 'project_status', None)
            if not include_terminal and status_val in TERMINAL_PROJECT_STATUSES:
                continue
            rows.append(row)

        if rows:
            rows.sort(key=lambda r: getattr(r.project, 'order_level', 0) or 0, reverse=True)
            _reject_pending_handover_requests(
                db,
                actor_id=actor_id,
                now_dt=local_now,
                responsibility_ids=[r.id for r in rows],
                note='离职办理已执行项目经理统一交接，原待确认交接自动失效',
            )
            existing_targets: dict[UUID, Optional[ProjectWorkbenchResponsibility]] = {}
            snapshots = {}
            can_inline_sync = _has_table(db, 'project_operation_audit')
            if can_inline_sync:
                from annotation_inheritance_service import snapshot as annotation_snapshot

            for row in rows:
                proj = row.project
                existing_targets[row.id] = (
                    db.query(ProjectWorkbenchResponsibility)
                    .filter(
                        ProjectWorkbenchResponsibility.annotation_project_id == row.annotation_project_id,
                        ProjectWorkbenchResponsibility.role_code == 'project_manager',
                        ProjectWorkbenchResponsibility.assignee_id == target_user.id,
                    )
                    .first()
                )
                if can_inline_sync:
                    try:
                        snapshots[proj.id] = annotation_snapshot(proj)
                    except Exception:
                        can_inline_sync = False

            request_id = _create_direct_handover_request(
                db,
                actor_id=actor_id,
                target_user_id=target_user.id,
                manager_role='project_manager',
                reason=normalized_reason,
                now_dt=local_now,
                items_payload=[
                    {
                        'project_responsibility_id': (
                            existing_targets[row.id].id if existing_targets.get(row.id) else row.id
                        ),
                        'expected_manager_id': employee_id,
                    }
                    for row in rows
                ],
            )
            has_change_log = _has_table(db, 'annotation_manager_change_log')
            if has_change_log:
                from annotation_manager_change_service import record_annotation_manager_change

            for row in rows:
                proj = row.project
                if has_change_log:
                    record_annotation_manager_change(
                        db,
                        project=proj,
                        manager_role='project_manager',
                        previous_manager_id=employee_id,
                        new_manager_id=target_user.id,
                        change_mode='direct_transfer',
                        actor_user_id=actor_id,
                        reason=normalized_reason,
                        source_request_id=request_id,
                    )
                if existing_targets.get(row.id):
                    db.delete(row)
                else:
                    row.assignee_id = target_user.id
                    row.updated_at = local_now
                proj.updated_at = local_now
                if can_inline_sync and proj.id in snapshots:
                    try:
                        from annotation_inheritance_service import finish_inline_change

                        db.flush()
                        db.expire(proj, ['workbench_responsibilities'])
                        finish_inline_change(
                            db,
                            proj,
                            snapshots[proj.id],
                            actor_id,
                            manager_change_reason=normalized_reason,
                        )
                    except Exception:
                        pass
                a_pm_count += 1

    # 4. 标注 · 客户经理（对齐标注离职直接移交：失效待确认 + 变更日志 + 子单共享字段同步）
    want, ids = _want('annotation', 'client_manager')
    if want and _has_table(db, 'annotation_project'):
        from annotation_models import AnnotationProject

        q = db.query(AnnotationProject).filter(AnnotationProject.client_manager_id == employee_id)
        if not include_terminal:
            q = q.filter(~AnnotationProject.project_status.in_(TERMINAL_PROJECT_STATUSES))
        if ids is not None:
            q = q.filter(AnnotationProject.id.in_(ids))
        projects = q.all()
        if projects:
            _reject_pending_handover_requests(
                db,
                actor_id=actor_id,
                now_dt=local_now,
                annotation_project_ids=[p.id for p in projects],
                manager_role='client_manager',
                note='离职办理已执行客户经理统一交接，原待确认交接自动失效',
            )
            request_id = _create_direct_handover_request(
                db,
                actor_id=actor_id,
                target_user_id=target_user.id,
                manager_role='client_manager',
                reason=normalized_reason,
                now_dt=local_now,
                items_payload=[
                    {
                        'annotation_project_id': proj.id,
                        'expected_manager_id': employee_id,
                    }
                    for proj in projects
                ],
            )
            has_change_log = _has_table(db, 'annotation_manager_change_log')
            if has_change_log:
                from annotation_manager_change_service import record_annotation_manager_change

            for proj in projects:
                if has_change_log:
                    record_annotation_manager_change(
                        db,
                        project=proj,
                        manager_role='client_manager',
                        previous_manager_id=employee_id,
                        new_manager_id=target_user.id,
                        change_mode='direct_transfer',
                        actor_user_id=actor_id,
                        reason=normalized_reason,
                        source_request_id=request_id,
                    )
                proj.client_manager_id = target_user.id
                proj.updated_at = local_now
                try:
                    from annotation_service import _sync_child_shared_fields

                    _sync_child_shared_fields(
                        db,
                        proj,
                        employee_id,
                        actor_id,
                        manager_change_reason=normalized_reason,
                    )
                except Exception:
                    pass
                a_cm_count += 1

    # 5. 口译 · 项目经理
    want, ids = _want('interpretation', 'project_manager')
    if want and _has_table(db, 'project_workbench_responsibility') and _has_table(db, 'interpretation_project'):
        q = db.query(ProjectWorkbenchResponsibility).filter(
            ProjectWorkbenchResponsibility.interpretation_project_id.isnot(None),
            ProjectWorkbenchResponsibility.role_code == 'project_manager',
            ProjectWorkbenchResponsibility.assignee_id == employee_id,
        )
        if ids is not None:
            q = q.filter(ProjectWorkbenchResponsibility.interpretation_project_id.in_(ids))
        for row in q.all():
            proj = row.project
            if proj is None:
                continue
            status_val = getattr(proj, 'project_status', None)
            if not include_terminal and status_val in TERMINAL_PROJECT_STATUSES:
                continue
            dup = (
                db.query(ProjectWorkbenchResponsibility)
                .filter(
                    ProjectWorkbenchResponsibility.interpretation_project_id == row.interpretation_project_id,
                    ProjectWorkbenchResponsibility.role_code == 'project_manager',
                    ProjectWorkbenchResponsibility.assignee_id == target_user.id,
                )
                .first()
            )
            if dup:
                db.delete(row)
            else:
                row.assignee_id = target_user.id
                row.updated_at = local_now
            i_pm_count += 1

    # 6. 口译 · 客户经理
    want, ids = _want('interpretation', 'client_manager')
    if want and _has_table(db, 'interpretation_project') and _has_table(db, 'project_client_manager_change'):
        from interpretation_models import InterpretationProject
        from project_client_manager import apply as apply_project_client_manager

        cm_ids = _latest_project_client_manager_ids(db, 'interpretation', employee_id)
        if ids is not None:
            cm_ids = [pid for pid in cm_ids if pid in ids]
        if cm_ids:
            q = db.query(InterpretationProject).filter(InterpretationProject.id.in_(cm_ids))
            if not include_terminal:
                q = q.filter(
                    or_(
                        InterpretationProject.project_status.is_(None),
                        ~InterpretationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                    )
                )
            for proj in q.all():
                apply_project_client_manager(db, 'interpretation', proj, target_user.id, normalized_reason, actor_id)
                if hasattr(proj, 'updated_at'):
                    proj.updated_at = local_now
                i_cm_count += 1

    # 7. 招聘 · 项目经理
    want, ids = _want('recruitment', 'project_manager')
    if want and _has_table(db, 'project_workbench_responsibility') and _has_table(db, 'recruitment_project'):
        q = db.query(ProjectWorkbenchResponsibility).filter(
            ProjectWorkbenchResponsibility.recruitment_project_id.isnot(None),
            ProjectWorkbenchResponsibility.role_code == 'project_manager',
            ProjectWorkbenchResponsibility.assignee_id == employee_id,
        )
        if ids is not None:
            q = q.filter(ProjectWorkbenchResponsibility.recruitment_project_id.in_(ids))
        for row in q.all():
            proj = row.project
            if proj is None:
                continue
            status_val = getattr(proj, 'project_status', None)
            if not include_terminal and status_val in TERMINAL_PROJECT_STATUSES:
                continue
            dup = (
                db.query(ProjectWorkbenchResponsibility)
                .filter(
                    ProjectWorkbenchResponsibility.recruitment_project_id == row.recruitment_project_id,
                    ProjectWorkbenchResponsibility.role_code == 'project_manager',
                    ProjectWorkbenchResponsibility.assignee_id == target_user.id,
                )
                .first()
            )
            if dup:
                db.delete(row)
            else:
                row.assignee_id = target_user.id
                row.updated_at = local_now
            r_pm_count += 1

    # 8. 招聘 · 客户经理（走 project_client_manager.apply + 更新快照）
    want, ids = _want('recruitment', 'client_manager')
    if want and _has_table(db, 'recruitment_project'):
        from recruitment_models import RecruitmentProject

        q = db.query(RecruitmentProject).filter(RecruitmentProject.client_manager_id == employee_id)
        if not include_terminal:
            q = q.filter(
                or_(
                    RecruitmentProject.project_status.is_(None),
                    ~RecruitmentProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                )
            )
        if ids is not None:
            q = q.filter(RecruitmentProject.id.in_(ids))
        has_cm_log = _has_table(db, 'project_client_manager_change')
        if has_cm_log:
            from project_client_manager import apply as apply_project_client_manager
        for proj in q.all():
            if has_cm_log:
                apply_project_client_manager(db, 'recruitment', proj, target_user.id, normalized_reason, actor_id)
            else:
                proj.client_manager_id = target_user.id
            if hasattr(proj, 'client_manager_name_snapshot'):
                proj.client_manager_name_snapshot = _user_label(target_user)
            if hasattr(proj, 'updated_at'):
                proj.updated_at = local_now
            r_cm_count += 1

    db.flush()
    total_t = t_pm_count + t_cm_count
    total_a = a_pm_count + a_cm_count
    total_i = i_pm_count + i_cm_count
    total_r = r_pm_count + r_cm_count
    return {
        'transferred_translation_projects': total_t,
        'transferred_annotation_projects': total_a,
        'transferred_interpretation_projects': total_i,
        'transferred_recruitment_projects': total_r,
        'transferred_annotation_project_managers': a_pm_count,
        'transferred_annotation_client_managers': a_cm_count,
        'total_transferred': total_t + total_a + total_i + total_r,
        'reason': normalized_reason,
        'target_user_id': str(target_user.id),
        'target_user_name': _user_label(target_user),
    }


def clean_employee_future_shifts(
    db: Session,
    employee_id: UUID,
    after_date: date,
    actor_id: Optional[UUID] = None,
) -> dict:
    """清理离职生效日之后的单日排班覆盖、周末值班与周末夜班安排。"""
    moment = hk_now()
    cutoff_str = after_date.isoformat()
    month_start = after_date.replace(day=1)
    removed_overrides = 0
    removed_weekend_duties = 0
    removed_night_duties = 0

    if _has_table(db, 'employee_shift_override'):
        removed_overrides = (
            db.query(EmployeeShiftOverride)
            .filter(
                EmployeeShiftOverride.user_id == employee_id,
                EmployeeShiftOverride.schedule_date > after_date,
            )
            .delete(synchronize_session=False)
        )

    if _has_table(db, 'weekend_duty_plan'):
        from weekend_duty import WeekendDutyPlan

        plans = db.query(WeekendDutyPlan).filter(WeekendDutyPlan.month >= month_start).all()
        for plan in plans:
            original = list(plan.assignments or [])
            kept = [
                entry
                for entry in original
                if not (str(entry.get('user_id')) == str(employee_id) and str(entry.get('date', '')) > cutoff_str)
            ]
            if len(kept) != len(original):
                removed_weekend_duties += len(original) - len(kept)
                plan.assignments = kept
                plan.revision = (plan.revision or 0) + 1
                plan.updated_at = moment
                if actor_id:
                    plan.updated_by = actor_id

    if _has_table(db, 'weekend_duty_draft'):
        import weekend_duty_management as duty_mgmt

        drafts = db.query(duty_mgmt.WeekendDutyDraft).filter(duty_mgmt.WeekendDutyDraft.month >= month_start).all()
        for draft in drafts:
            original = list(draft.assignments or [])
            kept = [
                entry
                for entry in original
                if not (str(entry.get('user_id')) == str(employee_id) and str(entry.get('date', '')) > cutoff_str)
            ]
            if len(kept) != len(original):
                draft.assignments = kept
                draft.revision = (draft.revision or 0) + 1
                draft.updated_at = moment
                if actor_id:
                    draft.updated_by = actor_id

    if _has_table(db, 'weekend_night_duty_plan'):
        from weekend_night_duty import NightDutyPlan

        night_plans = db.query(NightDutyPlan).filter(NightDutyPlan.month >= month_start).all()
        for plan in night_plans:
            changed = False
            orig_a = list(plan.assignments or [])
            kept_a = [
                entry
                for entry in orig_a
                if not (str(entry.get('user_id')) == str(employee_id) and str(entry.get('date', '')) > cutoff_str)
            ]
            if len(kept_a) != len(orig_a):
                removed_night_duties += len(orig_a) - len(kept_a)
                plan.assignments = kept_a
                changed = True

            orig_p = list(plan.published or [])
            kept_p = [
                entry
                for entry in orig_p
                if not (str(entry.get('user_id')) == str(employee_id) and str(entry.get('date', '')) > cutoff_str)
            ]
            if len(kept_p) != len(orig_p):
                plan.published = kept_p
                changed = True

            if changed:
                plan.revision = (plan.revision or 0) + 1
                plan.updated_at = moment
                if actor_id:
                    plan.updated_by = actor_id

    db.flush()
    return {
        'after_date': cutoff_str,
        'removed_shift_overrides': removed_overrides,
        'removed_weekend_duties': removed_weekend_duties,
        'removed_night_duties': removed_night_duties,
    }
