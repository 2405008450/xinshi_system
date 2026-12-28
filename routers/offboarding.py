"""离职交接手续与账号自动停用 API 路由。"""
from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from models import AppUser
from offboarding_models import ATTACHMENT_TYPES
from offboarding_scan_service import scan_employee_business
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
from offboarding_service import (
    _load_case,
    add_checklist_item,
    approve_offboarding_case,
    batch_complete_checklist_items,
    can_view_case,
    cancel_offboarding_case,
    complete_offboarding_case,
    create_offboarding_case,
    create_template,
    delete_attachment,
    delete_template,
    get_attachment_for_download,
    handle_clean_future_shifts,
    handle_transfer_managers,
    handle_transfer_tasks,
    is_hr_admin,
    list_cases,
    list_my_offboarding,
    list_templates,
    manual_deactivate_case,
    manual_release_email_case,
    reject_offboarding_case,
    save_attachment,
    serialize_case_detail,
    update_checklist_item,
    update_offboarding_case,
    update_template,
)
from routers.auth import get_current_user


router = APIRouter(prefix='/offboarding', tags=['offboarding'])


@router.get('/people-options')
def get_people_options(
    keyword: Optional[str] = Query(None, max_length=100),
    exclude_self: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """供员工发起离职选主管、或行政选离职员工/交接人使用的在职人员列表。"""
    q = db.query(AppUser).filter(AppUser.is_deleted.is_(False), AppUser.is_active.is_(True))
    if exclude_self:
        q = q.filter(AppUser.id != current_user.id)
    if keyword and keyword.strip():
        pat = f'%{keyword.strip()}%'
        q = q.filter(
            or_(
                AppUser.full_name.ilike(pat),
                AppUser.username.ilike(pat),
                AppUser.department.ilike(pat),
            )
        )
    rows = q.order_by(AppUser.department.asc(), AppUser.full_name.asc(), AppUser.username.asc()).limit(200).all()
    return [
        {
            'id': str(u.id),
            'display_name': u.full_name or u.username,
            'username': u.username,
            'department': u.department or '',
            'email': u.email or '',
            'same_department': bool(current_user.department and u.department == current_user.department),
        }
        for u in rows
    ]


@router.get('/cases')
def list_offboarding_cases(
    keyword: Optional[str] = Query(None, max_length=100),
    status_filter: Optional[str] = Query(None, alias='status'),
    resignation_type: Optional[str] = Query(None),
    department: Optional[str] = Query(None, max_length=100),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    account_deactivated: Optional[bool] = Query(None),
    email_released: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return list_cases(
        db,
        current_user,
        keyword=keyword,
        status=status_filter,
        resignation_type=resignation_type,
        department=department,
        date_from=date_from,
        date_to=date_to,
        account_deactivated=account_deactivated,
        email_released=email_released,
        skip=skip,
        limit=limit,
    )


@router.get('/cases/my')
def get_my_offboarding(
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return list_my_offboarding(db, current_user)


@router.post('/cases', status_code=status.HTTP_201_CREATED)
def create_case(
    payload: OffboardingCaseCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return create_offboarding_case(db, current_user, payload)


@router.get('/cases/{case_id}')
def get_case_detail(
    case_id: UUID,
    include_scan: bool = Query(True),
    include_terminal: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    case = _load_case(db, case_id)
    if not can_view_case(db, current_user, case):
        raise HTTPException(403, '无权查看此离职办理单')
    return serialize_case_detail(
        db,
        case,
        current_user,
        include_scan=include_scan,
        include_terminal=include_terminal,
    )


@router.put('/cases/{case_id}')
def update_case(
    case_id: UUID,
    payload: OffboardingCaseUpdate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return update_offboarding_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/approve')
def approve_case(
    case_id: UUID,
    payload: OffboardingDecisionPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return approve_offboarding_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/reject')
def reject_case(
    case_id: UUID,
    payload: OffboardingDecisionPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return reject_offboarding_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/cancel')
def cancel_case(
    case_id: UUID,
    payload: OffboardingCancelPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return cancel_offboarding_case(db, case_id, current_user, payload)


@router.get('/cases/{case_id}/business-scan')
def get_case_business_scan(
    case_id: UUID,
    include_terminal: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    case = _load_case(db, case_id)
    if not can_view_case(db, current_user, case):
        raise HTTPException(403, '无权查看此离职单业务扫描数据')
    return scan_employee_business(
        db,
        case.employee_id,
        case.last_working_date,
        include_terminal=include_terminal,
    )


@router.post('/cases/{case_id}/transfer-tasks')
def transfer_case_tasks(
    case_id: UUID,
    payload: TransferWorkflowTasksPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return handle_transfer_tasks(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/transfer-managers')
def transfer_case_managers(
    case_id: UUID,
    payload: TransferManagersPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return handle_transfer_managers(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/clean-future-shifts')
def clean_case_future_shifts(
    case_id: UUID,
    payload: CleanFutureShiftsPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return handle_clean_future_shifts(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/release-email')
def release_case_email(
    case_id: UUID,
    payload: OffboardingReleaseEmailPayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return manual_release_email_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/deactivate-account')
def deactivate_case_account(
    case_id: UUID,
    payload: OffboardingDeactivatePayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return manual_deactivate_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/complete')
def complete_case(
    case_id: UUID,
    payload: OffboardingCompletePayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return complete_offboarding_case(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/checklist-items', status_code=status.HTTP_201_CREATED)
def create_case_checklist_item(
    case_id: UUID,
    payload: ChecklistItemCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return add_checklist_item(db, case_id, current_user, payload)


@router.post('/cases/{case_id}/checklist-items/complete-all')
def complete_all_case_checklist_items(
    case_id: UUID,
    payload: ChecklistItemsBatchCompletePayload,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return batch_complete_checklist_items(db, case_id, current_user, payload)


@router.patch('/checklist-items/{item_id}')
def patch_checklist_item(
    item_id: UUID,
    payload: ChecklistItemUpdate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return update_checklist_item(db, item_id, current_user, payload)


@router.get('/templates')
def get_templates(
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return list_templates(db, current_user)


@router.post('/templates', status_code=status.HTTP_201_CREATED)
def post_template(
    payload: ChecklistTemplateCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return create_template(db, current_user, payload)


@router.put('/templates/{template_id}')
def put_template(
    template_id: UUID,
    payload: ChecklistTemplateUpdate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return update_template(db, template_id, current_user, payload)


@router.delete('/templates/{template_id}', status_code=status.HTTP_204_NO_CONTENT)
def remove_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    delete_template(db, template_id, current_user)


@router.post('/cases/{case_id}/attachments', status_code=status.HTTP_201_CREATED)
async def upload_case_attachment(
    case_id: UUID,
    file: UploadFile = File(...),
    attachment_type: str = Form('other'),
    checklist_item_id: Optional[UUID] = Form(None),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    if attachment_type not in ATTACHMENT_TYPES:
        raise HTTPException(422, '无效的附件类型')
    return await save_attachment(db, case_id, current_user, file, attachment_type, checklist_item_id)


@router.get('/attachments/{attachment_id}/download')
def download_attachment(
    attachment_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    att, full_path = get_attachment_for_download(db, attachment_id, current_user)
    return FileResponse(path=full_path, filename=att.original_name, media_type=att.content_type)


@router.delete('/attachments/{attachment_id}', status_code=status.HTTP_204_NO_CONTENT)
def remove_attachment(
    attachment_id: UUID,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    delete_attachment(db, attachment_id, current_user)
