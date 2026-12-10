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

from sqlalchemy import inspect, or_
from sqlalchemy.orm import Session

from chat_time import api_time, now as hk_now
from models import AppUser, EmployeeLeave, EmployeeShiftOverride, TranslationProject
from workflow_models import ProjectWorkbenchResponsibility, WorkflowInstance, WorkflowLog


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


def scan_employee_business(
    db: Session,
    employee_id: UUID,
    after_date: Optional[date] = None,
) -> dict:
    """实时扫描目标员工名下在途业务、排班、考勤与邮箱绑定。"""
    cutoff = after_date or hk_now().date()
    user = db.get(AppUser, employee_id)

    # 1. 工作流执行任务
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
    if _has_table(db, 'project_workbench_responsibility'):
        resp_rows = (
            db.query(ProjectWorkbenchResponsibility)
            .filter(ProjectWorkbenchResponsibility.assignee_id == employee_id)
            .all()
        )
        for row in resp_rows:
            proj = row.project
            status_val = getattr(proj, 'project_status', None) or getattr(proj, 'status', None)
            if status_val in TERMINAL_PROJECT_STATUSES:
                continue
            responsibility_items.append({
                'id': str(row.id),
                'kind': 'project_responsibility',
                'module': row.project_type,
                'order_no': getattr(proj, 'order_no', None) or str(row.project_id)[:8],
                'title': getattr(proj, 'project_name', None) or f'{row.project_type} 协作职责',
                'role_code': row.role_code,
                'status': status_val or 'active',
            })

    # 2. 项目经理 / 客户经理主责
    manager_projects: list[dict] = []
    if _has_table(db, 'translation_project'):
        t_rows = (
            db.query(TranslationProject)
            .filter(
                TranslationProject.project_manager_id == employee_id,
                or_(
                    TranslationProject.project_status.is_(None),
                    ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                ),
            )
            .all()
        )
        for row in t_rows:
            manager_projects.append({
                'id': str(row.id),
                'module': 'translation',
                'role': 'project_manager',
                'order_no': row.order_no,
                'title': getattr(row, 'project_name', None) or row.order_no,
                'status': row.project_status or 'pending',
            })

    if _has_table(db, 'annotation_project'):
        from annotation_models import AnnotationProject

        a_rows = (
            db.query(AnnotationProject)
            .filter(
                AnnotationProject.client_manager_id == employee_id,
                ~AnnotationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
            )
            .all()
        )
        for row in a_rows:
            manager_projects.append({
                'id': str(row.id),
                'module': 'annotation',
                'role': 'client_manager',
                'order_no': row.order_no,
                'title': row.project_name or row.order_no,
                'status': row.project_status,
            })

    if _has_table(db, 'recruitment_project'):
        from recruitment_models import RecruitmentProject

        r_rows = (
            db.query(RecruitmentProject)
            .filter(
                RecruitmentProject.client_manager_id == employee_id,
                or_(
                    RecruitmentProject.project_status.is_(None),
                    ~RecruitmentProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
                ),
            )
            .all()
        )
        for row in r_rows:
            manager_projects.append({
                'id': str(row.id),
                'module': 'recruitment',
                'role': 'client_manager',
                'order_no': getattr(row, 'order_no', None) or str(row.id)[:8],
                'title': getattr(row, 'project_name', None) or getattr(row, 'order_no', None) or '招聘项目',
                'status': getattr(row, 'project_status', None) or 'active',
            })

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


def transfer_project_managers(
    db: Session,
    employee_id: UUID,
    target_user: AppUser,
    *,
    translation_project_ids: list[UUID],
    annotation_project_ids: list[UUID],
    recruitment_project_ids: list[UUID],
    transfer_all: bool = False,
) -> dict:
    """批量转交离职员工担任项目经理/客户经理的在途项目。"""
    local_now = hk_now().replace(tzinfo=None)
    t_count = 0
    a_count = 0
    r_count = 0

    if _has_table(db, 'translation_project') and (transfer_all or translation_project_ids):
        q = db.query(TranslationProject).filter(
            TranslationProject.project_manager_id == employee_id,
            or_(
                TranslationProject.project_status.is_(None),
                ~TranslationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
            ),
        )
        if not transfer_all:
            q = q.filter(TranslationProject.id.in_(translation_project_ids))
        for proj in q.all():
            proj.project_manager_id = target_user.id
            proj.updated_at = local_now
            t_count += 1

    if _has_table(db, 'annotation_project') and (transfer_all or annotation_project_ids):
        from annotation_models import AnnotationProject

        q = db.query(AnnotationProject).filter(
            AnnotationProject.client_manager_id == employee_id,
            ~AnnotationProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
        )
        if not transfer_all:
            q = q.filter(AnnotationProject.id.in_(annotation_project_ids))
        for proj in q.all():
            proj.client_manager_id = target_user.id
            proj.updated_at = local_now
            a_count += 1

    if _has_table(db, 'recruitment_project') and (transfer_all or recruitment_project_ids):
        from recruitment_models import RecruitmentProject

        q = db.query(RecruitmentProject).filter(
            RecruitmentProject.client_manager_id == employee_id,
            or_(
                RecruitmentProject.project_status.is_(None),
                ~RecruitmentProject.project_status.in_(TERMINAL_PROJECT_STATUSES),
            ),
        )
        if not transfer_all:
            q = q.filter(RecruitmentProject.id.in_(recruitment_project_ids))
        for proj in q.all():
            proj.client_manager_id = target_user.id
            if hasattr(proj, 'client_manager_name_snapshot'):
                proj.client_manager_name_snapshot = _user_label(target_user)
            if hasattr(proj, 'updated_at'):
                proj.updated_at = local_now
            r_count += 1

    db.flush()
    return {
        'transferred_translation_projects': t_count,
        'transferred_annotation_projects': a_count,
        'transferred_recruitment_projects': r_count,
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
