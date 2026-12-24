from form_errors import integrity_error_detail
import logging
from typing import List, Literal, Optional
from uuid import UUID
from datetime import date
from io import BytesIO
from urllib.parse import quote
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, DatabaseError

from database import get_db
from routers.translation_ai_sync import attach_ai_sync_summaries
from crud import (
    count_translation_projects, get_translation_project, get_translation_project_by_no, get_translation_projects,
    create_translation_project, update_translation_project, delete_translation_project, get_client
)
from schemas import TranslationProjectCreate, TranslationProjectUpdate, TranslationProjectResponse
from utils import generate_order_no
from language_catalog import get_searchable_language_variants
from routers.auth import get_current_user, require_module_access
from models import AppUser, TranslationProject
import translation_entry_deadlines
from inline_text_update import TextFieldRule, TextFieldUpdate, apply_text_field_update
from field_filtering import ensure_filter_fields, ensure_filter_operators, parse_field_filters
from translation_project_export_service import (
    TIME_FIELD_LABELS,
    TranslationExportEmptyError,
    TranslationExportLimitError,
    create_translation_project_export,
    create_translation_reconciliation_export,
    create_translation_translator_reconciliation_export,
)
from pagination_schemas import PageResponse, resolve_page_total

router = APIRouter(prefix="/projects/translation", tags=["translation_projects"], dependencies=[Depends(require_module_access("projects:read", "projects:write"))])
logger = logging.getLogger(__name__)


def _save_with_lock_retry(db, save):
    """仅重试数据库已中止的锁冲突事务，避免网络异常导致重复写入。"""
    from time import sleep
    for attempt in range(3):
        try:
            return save()
        except DatabaseError as error:
            db.rollback()
            from customer_translation_rates import invalidate_metadata
            from translation_quantity_basis import invalidate
            invalidate_metadata(db)
            invalidate(db)
            db.info.pop('translation_billing_tax_modes', None)
            code = getattr(error.orig, 'pgcode', None) or getattr(error.orig, 'sqlstate', None)
            if code not in {'55P03', '40P01'}:
                raise
            if attempt == 2:
                raise HTTPException(503, '当前有其他操作正在占用数据，项目尚未保存。已填写内容会保留，请稍后重试。') from error
            sleep(0.15 * (attempt + 1))

@router.get('/work-report/pending')
def pending_creation_reports(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from translation_project_work_report import pending
    return pending(db, user)


@router.get('/{project_id}/work-report')
def creation_report_context(project_id: UUID, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from translation_project_work_report import capture_context
    return capture_context(db, user, project_id)


from consultation_work_report import ConsultationReportWrite


@router.post('/{project_id}/work-report')
def save_creation_report(project_id: UUID, payload: ConsultationReportWrite, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    from translation_project_work_report import submit
    return submit(db, user, project_id, payload)

TRANSLATION_TEXT_FIELDS = {
    "project_name": TextFieldRule(max_length=255, required=True),
    "source_file_name": TextFieldRule(max_length=255, required=True),
    "email_subject_preview": TextFieldRule(),
    "task_type": TextFieldRule(max_length=50),
    "service_content": TextFieldRule(max_length=255),
    "customer_order_no": TextFieldRule(max_length=100),
    "file_type_secondary": TextFieldRule(max_length=100),
    "project_contract_type": TextFieldRule(max_length=100),
    "project_contract_status": TextFieldRule(max_length=100),
    "quotation_status": TextFieldRule(max_length=100),
    "quotation_path": TextFieldRule(managed_path=True),
    "customer_requirement_professional": TextFieldRule(),
    "customer_requirement_special": TextFieldRule(),
    "client_feedback": TextFieldRule(),
    "remarks": TextFieldRule(),
}

TRANSLATION_FILTER_FIELDS = {
    "managed_user_id", "excluded_project_status", "non_zh_en_research",
    "order_no", "project_name", "source_file_name", "service_content", "task_type", "client_name", "client_short_name",
    "client_code", "sub_client_name", "sub_client_short_name", "sub_client_code", "customer_order_no", "project_manager_id", "client_manager",
    "manager_contact", "contact_name", "project_status", "file_type_secondary", "project_contract_type",
    "project_contract_status", "quotation_required", "quotation_status",
    "customer_requirement_professional", "customer_requirement_special", "language_pair",
    "priority", "word_count", "word_count_dimension", "word_count_metric_type", "customer_reception_time", "customer_deadline_time",
    "translator_return_time", "translator_assigned",
    "sent_to_client_time", "major_project_manager_confirmation", "translator_id", "translator_name",
    "translator_assignment_time", "translator_delivery_progress", "pre_review_qc_progress",
    "review1_progress", "review2_progress", "post_review_qc_progress", "layout_progress",
    "consolidation_progress", "client_feedback", "remarks", "created_at", "updated_at",
    "project_specialist_name", "project_assistant_name", "layout_specialist_name",
    "project_specialist_id", "project_assistant_id", "layout_specialist_id",
    "project_file_translation_domain_level1", "project_file_translation_domain_level2",
    "project_file_type_level1", "project_file_type_level2", "project_file_format",
    "project_file_attribute_level1", "project_file_attribute_level2",
    "project_file_attribute_level3", "project_file_difficulty", "pm_confirmed_by",
}


def _field_filters(raw: Optional[str]):
    value = parse_field_filters(raw)
    ensure_filter_fields(value, TRANSLATION_FILTER_FIELDS)
    ranges = {"word_count", "customer_reception_time", "customer_deadline_time", "translator_return_time", "sent_to_client_time", "translator_assignment_time", "created_at", "updated_at", "translator_delivery_progress", "pre_review_qc_progress", "review1_progress", "review2_progress", "post_review_qc_progress", "layout_progress", "consolidation_progress"}
    enums = {"excluded_project_status", "managed_user_id", "service_content", "task_type", "project_manager_id", "project_status", "priority", "translator_id", "pm_confirmed_by", "word_count_dimension", "word_count_metric_type", "project_specialist_id", "project_assistant_id", "layout_specialist_id"}
    booleans = {"quotation_required", "translator_assigned", "non_zh_en_research"}
    ensure_filter_operators(value, {field: ({"between"} if field in ranges else {"in"} if field in enums else {"eq"} if field in booleans else {"contains"}) for field in TRANSLATION_FILTER_FIELDS})
    return value


def _export_field_filters(
    raw: Optional[str],
    *,
    time_field: str,
    date_start: date,
    date_end: date,
) -> dict:
    if date_start > date_end:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")
    filters = dict(_field_filters(raw))
    filters[time_field] = {
        "op": "between",
        "from": date_start.isoformat(),
        "to": date_end.isoformat(),
    }
    return filters


@router.get("/word-count-deadline")
def word_count_deadline(
    received_on: date,
    manager_id: UUID,
    file_count: int = Query(ge=1),
    word_count: int = Query(ge=0),
    db: Session = Depends(get_db),
):
    """按客户接单日期、统计档和客户经理请休假计算填写截止日。"""
    return translation_entry_deadlines.deadline(db, received_on, manager_id, file_count, word_count)


@router.post("/{project_id}/entry-deadlines")
def translation_entry_deadline_status(project_id: UUID, db: Session = Depends(get_db)):
    result = translation_entry_deadlines.project_status(db, project_id)
    if result is None:
        raise HTTPException(404, "笔译项目不存在")
    db.commit()
    return result


@router.get("/customer-history")
def translation_customer_history_endpoint(
    client_id: UUID,
    period: Literal['week','month','year','all']='week',
    keyword: str=Query('',max_length=255),
    skip: int=Query(0,ge=0),limit: int=Query(20,ge=1,le=100),
    exclude_project_id: Optional[UUID]=None,
    db: Session=Depends(get_db),
):
    from translation_customer_history import history
    return history(db,client_id,period,keyword,skip,limit,exclude_project_id)


@router.get("/statistics")
def translation_statistics_endpoint(
    start: date, end: date,
    granularity: Literal['day','week','month']='month',
    date_basis: Literal['order','reception']='order',
    tax_basis: Literal['both','excl_tax','incl_tax']='both',
    client_keyword: str=Query('',max_length=255),
    db: Session=Depends(get_db),
):
    from translation_statistics import report
    return report(db,start=start,end=end,granularity=granularity,date_basis=date_basis,tax_basis=tax_basis,client_keyword=client_keyword)


@router.get("/sub-client-projects")
def translation_sub_client_customers(
    months: str = Query('', max_length=287),
    keyword: str = Query('', max_length=200),
    presence: Literal['all', 'with', 'without'] = 'all',
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from translation_sub_client_query import customer_groups
    try:
        return customer_groups(db, months=months, keyword=keyword, presence=presence, skip=skip, limit=limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/sub-client-projects/orders")
def translation_sub_client_orders(
    client: UUID | Literal['unlinked'],
    months: str = Query('', max_length=287),
    keyword: str = Query('', max_length=200),
    presence: Literal['all', 'with', 'without'] = 'all',
    project_keyword: str = Query('', max_length=200),
    sub_client_id: UUID | None = None,
    sort_by: Literal['order_no', 'project_name', 'sub_client', 'received_at'] = 'received_at',
    sort_direction: Literal['asc', 'desc'] = 'desc',
    skip: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from translation_sub_client_query import customer_projects
    try:
        return customer_projects(db, months=months, keyword=keyword, client=client,
                                 presence=presence, skip=skip, limit=limit,
                                 project_keyword=project_keyword, sub_client_id=sub_client_id,
                                 sort_by=sort_by, sort_direction=sort_direction)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/next-order-no")
def get_next_order_no(db: Session = Depends(get_db)):
    """获取下一个订单号"""
    return {"orderNo": generate_order_no(db)}


@router.get("/language-variants")
def get_language_variants():
    """返回可搜索的受控语种及地区变体。"""
    return get_searchable_language_variants()


def _creation_result(db, user_id, key, project=None):
    existing = db.query(TranslationProject).filter_by(idempotency_key=key).first()
    if not existing:
        return None
    if existing.created_by != user_id:
        raise HTTPException(409, '该创建请求不属于当前账号')
    if project is not None:
        from project_audit_models import ProjectOperationAudit
        from translation_project_submission import creation_fingerprint
        audit = db.query(ProjectOperationAudit).filter_by(
            project_type='translation', project_id=existing.id,
            operation_type='create', operation_source='project_form',
        ).first()
        original = (audit.project_snapshot or {}).get('creation_fingerprint') if audit else None
        if not original or original != creation_fingerprint(project):
            raise HTTPException(409, f'创建标识已用于订单 {existing.order_no}，无法确认提交内容一致。请保留草稿并核对原订单。')
    return get_translation_project(db, existing.id)


@router.get('/creation-result', response_model=Optional[TranslationProjectResponse])
def creation_result(
    idempotency_key: str = Header(..., alias='X-Idempotency-Key', min_length=8, max_length=128),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    return _creation_result(db, current_user.id, idempotency_key)


@router.post('/creation-result', response_model=Optional[TranslationProjectResponse])
def verify_creation_result(
    project: TranslationProjectCreate,
    idempotency_key: str = Header(..., alias='X-Idempotency-Key', min_length=8, max_length=128),
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """仅核对超时的请求，禁止在此重发创建或写入项目。"""
    return _creation_result(db, current_user.id, idempotency_key, project)


@router.post("/", response_model=TranslationProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    project: TranslationProjectCreate,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(
        default=None, alias="X-Idempotency-Key", min_length=8, max_length=128,
    ),
):
    def save_once():
        if idempotency_key:
            # 每次事务重试都重新检查。并发请求不能再次进入子单创建流程。
            if db.get_bind().dialect.name == 'postgresql':
                acquired = db.scalar(text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"),
                                     {'key': 'translation-create:' + idempotency_key})
                if not acquired:
                    raise HTTPException(409, '同一次项目创建仍在处理中，请保留草稿稍后核对')
            existing = _creation_result(db, current_user.id, idempotency_key, project)
            if existing:
                return existing
        project_to_create = project.model_copy(update={"created_by": current_user.id})
        return create_translation_project(db=db, project=project_to_create, idempotency_key=idempotency_key)

    try:
        return _save_with_lock_retry(db, save_once)
    except HTTPException:
        raise
    except IntegrityError as e:
        db.rollback()
        if idempotency_key:
            existing = _creation_result(db, current_user.id, idempotency_key, project)
            if existing:
                return existing
        logger.exception("创建笔译项目时触发数据库约束")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=integrity_error_detail(e, "项目数据不符合保存要求，请检查后重试")
        )
    except DatabaseError:
        db.rollback()
        logger.exception("创建笔译项目时数据库异常")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="项目保存失败，请稍后重试"
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception:
        db.rollback()
        logger.exception("创建笔译项目时发生未知异常")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="项目保存失败，请稍后重试"
        )


@router.get("/count", deprecated=True)
def read_project_count(
    keyword: Optional[str] = None,
    created_by: Optional[UUID] = None,
    project_name: Optional[str] = None,
    order_no: Optional[str] = None,
    project_status: Optional[str] = None,
    client_short_name: Optional[str] = None,
    task_type: Optional[str] = None,
    service_content: Optional[str] = None,
    priority: Optional[str] = None,
    project_manager_id: Optional[UUID] = None,
    customer_deadline_date_start: Optional[date] = None,
    customer_deadline_date_end: Optional[date] = None,
    created_date_start: Optional[date] = None,
    created_date_end: Optional[date] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return {
        "total": count_translation_projects(
            db,
            keyword=keyword,
            created_by=created_by,
            project_name=project_name,
            order_no=order_no,
            project_status=project_status,
            client_short_name=client_short_name,
            task_type=task_type,
            service_content=service_content,
            priority=priority,
            project_manager_id=project_manager_id,
            customer_deadline_date_start=customer_deadline_date_start,
            customer_deadline_date_end=customer_deadline_date_end,
            created_date_start=created_date_start,
            created_date_end=created_date_end,
            field_filters=_field_filters(field_filters),
        )
    }


@router.get('/list-children/{project_id}')
def read_project_list_children(project_id: UUID, fields: str = Query('', max_length=1000), db: Session = Depends(get_db)):
    from translation_list_projection import child_items, response_values
    return response_values(child_items(db, project_id, fields))


@router.get("/list-page")
def read_project_list_page(
    fields: str = Query(..., max_length=4000),
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    keyword: Optional[str] = None,
    created_by: Optional[UUID] = None,
    project_name: Optional[str] = None,
    order_no: Optional[str] = None,
    project_status: Optional[str] = None,
    client_short_name: Optional[str] = None,
    task_type: Optional[str] = None,
    service_content: Optional[str] = None,
    priority: Optional[str] = None,
    project_manager_id: Optional[UUID] = None,
    customer_deadline_date_start: Optional[date] = None,
    customer_deadline_date_end: Optional[date] = None,
    created_date_start: Optional[date] = None,
    created_date_end: Optional[date] = None,
    sort: Optional[Literal[
        "order_no_desc", "unfinished_first_order_no_desc",
        "customer_deadline_time_asc", "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    filters = dict(
        keyword=keyword, created_by=created_by, project_name=project_name,
        order_no=order_no, project_status=project_status,
        client_short_name=client_short_name, task_type=task_type,
        service_content=service_content, priority=priority,
        project_manager_id=project_manager_id,
        customer_deadline_date_start=customer_deadline_date_start,
        customer_deadline_date_end=customer_deadline_date_end,
        created_date_start=created_date_start, created_date_end=created_date_end,
        field_filters=_field_filters(field_filters),
    )
    from translation_list_projection import parse_fields, project_items, response_values
    selected = parse_fields(fields)
    items = get_translation_projects(db, skip=skip, limit=limit, sort=sort, list_fields=selected, **filters)
    return response_values({
        "items": project_items(db, items, selected),
        "total": resolve_page_total(
            items, skip, lambda: count_translation_projects(db, **filters),
        ),
    })


@router.get("/page", response_model=PageResponse[TranslationProjectResponse])
def read_project_page(
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    keyword: Optional[str] = None,
    created_by: Optional[UUID] = None,
    project_name: Optional[str] = None,
    order_no: Optional[str] = None,
    project_status: Optional[str] = None,
    client_short_name: Optional[str] = None,
    task_type: Optional[str] = None,
    service_content: Optional[str] = None,
    priority: Optional[str] = None,
    project_manager_id: Optional[UUID] = None,
    customer_deadline_date_start: Optional[date] = None,
    customer_deadline_date_end: Optional[date] = None,
    created_date_start: Optional[date] = None,
    created_date_end: Optional[date] = None,
    sort: Optional[Literal[
        "order_no_desc", "unfinished_first_order_no_desc",
        "customer_deadline_time_asc", "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    filters = dict(
        keyword=keyword, created_by=created_by, project_name=project_name,
        order_no=order_no, project_status=project_status,
        client_short_name=client_short_name, task_type=task_type,
        service_content=service_content, priority=priority,
        project_manager_id=project_manager_id,
        customer_deadline_date_start=customer_deadline_date_start,
        customer_deadline_date_end=customer_deadline_date_end,
        created_date_start=created_date_start, created_date_end=created_date_end,
        field_filters=_field_filters(field_filters),
    )
    items = get_translation_projects(db, skip=skip, limit=limit, sort=sort, **filters)
    attach_ai_sync_summaries(db, items)
    return {
        "items": items,
        "total": resolve_page_total(
            items, skip, lambda: count_translation_projects(db, **filters),
        ),
    }


@router.get("/", response_model=List[TranslationProjectResponse], deprecated=True)
def read_projects(
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    keyword: Optional[str] = None,
    created_by: Optional[UUID] = None,
    project_name: Optional[str] = None,
    order_no: Optional[str] = None,
    project_status: Optional[str] = None,
    client_short_name: Optional[str] = None,
    task_type: Optional[str] = None,
    service_content: Optional[str] = None,
    priority: Optional[str] = None,
    project_manager_id: Optional[UUID] = None,
    customer_deadline_date_start: Optional[date] = None,
    customer_deadline_date_end: Optional[date] = None,
    created_date_start: Optional[date] = None,
    created_date_end: Optional[date] = None,
    sort: Optional[Literal[
        "order_no_desc",
        "unfinished_first_order_no_desc",
        "customer_deadline_time_asc",
        "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    projects = get_translation_projects(
        db,
        skip=skip,
        limit=limit,
        keyword=keyword,
        created_by=created_by,
        project_name=project_name,
        order_no=order_no,
        project_status=project_status,
        client_short_name=client_short_name,
        task_type=task_type,
        service_content=service_content,
        priority=priority,
        project_manager_id=project_manager_id,
        customer_deadline_date_start=customer_deadline_date_start,
        customer_deadline_date_end=customer_deadline_date_end,
        created_date_start=created_date_start,
        created_date_end=created_date_end,
        field_filters=_field_filters(field_filters),
        sort=sort,
    )
    return attach_ai_sync_summaries(db, projects)


@router.get("/export")
def export_projects(
    time_field: Literal[
        "customer_reception_time",
        "customer_deadline_time",
        "created_at",
    ],
    date_start: date,
    date_end: date,
    keyword: Optional[str] = None,
    sort: Optional[Literal[
        "order_no_desc",
        "unfinished_first_order_no_desc",
        "customer_deadline_time_asc",
        "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """按项目时间范围导出当前筛选命中的母订单和全部子订单。"""
    filters = _export_field_filters(
        field_filters,
        time_field=time_field,
        date_start=date_start,
        date_end=date_end,
    )
    try:
        content = create_translation_project_export(
            db,
            keyword=keyword,
            field_filters=filters,
            sort=sort,
        )
    except TranslationExportEmptyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranslationExportLimitError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    time_label = TIME_FIELD_LABELS[time_field]
    filename = f"笔译项目导出_{time_label}_{date_start.isoformat()}_至_{date_end.isoformat()}.xlsx"
    ascii_filename = f"translation-projects-{date_start.isoformat()}-{date_end.isoformat()}.xlsx"
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{quote(filename)}'
            )
        },
    )


@router.get("/reconciliation-export")
def export_reconciliation(
    time_field: Optional[Literal[
        "customer_reception_time",
        "customer_deadline_time",
        "created_at",
    ]] = None,
    date_start: Optional[date] = None,
    date_end: Optional[date] = None,
    client_id: Optional[UUID] = None,
    keyword: Optional[str] = None,
    sort: Optional[Literal[
        "order_no_desc",
        "unfinished_first_order_no_desc",
        "customer_deadline_time_asc",
        "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """按项目时间范围或单个母客户导出内部对账清单。"""
    client = None
    if client_id:
        client = get_client(db, client_id)
        if client is None:
            raise HTTPException(status_code=404, detail="客户不存在")
        filters = dict(_field_filters(field_filters))
        filters["client_id"] = {"op": "eq", "value": str(client_id)}
    else:
        if time_field is None or date_start is None or date_end is None:
            raise HTTPException(status_code=422, detail="请选择完整的时间口径和时间范围")
        filters = _export_field_filters(
            field_filters,
            time_field=time_field,
            date_start=date_start,
            date_end=date_end,
        )
    try:
        content = create_translation_reconciliation_export(
            db,
            keyword=keyword,
            field_filters=filters,
            sort=sort,
        )
    except TranslationExportEmptyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranslationExportLimitError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if client is not None:
        client_label = client.client_short_name or client.client_name or client.client_code
        safe_client_label = "".join(
            "_" if char in '\\/:*?"<>|' else char
            for char in client_label
        )
        filename = f"笔译项目对账单_客户_{safe_client_label}.xlsx"
        ascii_filename = f"translation-reconciliation-client-{client_id}.xlsx"
    else:
        time_label = TIME_FIELD_LABELS[time_field]
        filename = f"笔译项目对账单_{time_label}_{date_start.isoformat()}_至_{date_end.isoformat()}.xlsx"
        ascii_filename = f"translation-reconciliation-{date_start.isoformat()}-{date_end.isoformat()}.xlsx"
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{quote(filename)}'
            )
        },
    )


@router.get("/translator-reconciliation-export")
def export_translator_reconciliation(
    time_field: Literal[
        "customer_reception_time",
        "customer_deadline_time",
        "created_at",
    ],
    date_start: date,
    date_end: date,
    keyword: Optional[str] = None,
    sort: Optional[Literal[
        "order_no_desc",
        "unfinished_first_order_no_desc",
        "customer_deadline_time_asc",
        "translator_return_time_asc", "customer_deadline_time_desc", "translator_return_time_desc", "assigned_translator_name_asc", "assigned_translator_name_desc",
    ]] = None,
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """按项目时间范围导出当前筛选命中的有效译员派稿对账单。"""
    filters = _export_field_filters(
        field_filters,
        time_field=time_field,
        date_start=date_start,
        date_end=date_end,
    )
    try:
        content = create_translation_translator_reconciliation_export(
            db,
            keyword=keyword,
            field_filters=filters,
            sort=sort,
        )
    except TranslationExportEmptyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TranslationExportLimitError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    time_label = TIME_FIELD_LABELS[time_field]
    filename = f"笔译项目译员对账单_{time_label}_{date_start.isoformat()}_至_{date_end.isoformat()}.xlsx"
    ascii_filename = (
        f"translation-translator-reconciliation-"
        f"{date_start.isoformat()}-{date_end.isoformat()}.xlsx"
    )
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{quote(filename)}'
            )
        },
    )


@router.get("/{project_id}", response_model=TranslationProjectResponse)
def read_project(project_id: UUID, db: Session = Depends(get_db)):
    db_project = get_translation_project(db, project_id=project_id)
    if db_project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="笔译项目不存在"
        )
    return db_project


@router.put("/{project_id}", response_model=TranslationProjectResponse)
def update_project_endpoint(
    project_id: UUID,
    project_update: TranslationProjectUpdate,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        db_project = _save_with_lock_retry(db, lambda: update_translation_project(db, project_id=project_id, project_update=project_update, actor_user_id=current_user.id))
    except ValueError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    if db_project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="笔译项目不存在"
        )
    return db_project


@router.patch("/{project_id}/text-field", response_model=TranslationProjectResponse)
def update_project_text_field(
    project_id: UUID,
    payload: TextFieldUpdate,
    db: Session = Depends(get_db),
):
    project = db.get(TranslationProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="笔译项目不存在")
    try:
        if payload.field == "project_name":
            payload = payload.model_copy(update={"field": "source_file_name"})
        changed = apply_text_field_update(project, payload, TRANSLATION_TEXT_FIELDS)
        if payload.field == "source_file_name":
            from translation_project_identity import sync_translation_file_name
            alias_changed = sync_translation_file_name(project, project.source_file_name)
            if alias_changed and not changed:
                from datetime import datetime, timedelta
                previous = project.updated_at
                project.updated_at = max(datetime.now(), previous + timedelta(microseconds=1)) if previous else datetime.now()
            changed = alias_changed or changed
        if changed:
            db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_translation_project(db, project_id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_endpoint(
    project_id: UUID, db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    try:
        success = delete_translation_project(
            db, project_id=project_id, actor_user_id=current_user.id,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="无法删除该笔译项目：仍被资源需求等业务数据引用，请先处理关联记录",
        )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="笔译项目不存在"
        )
    return None
