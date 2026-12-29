import translation_ai_sync_models
from routers import translation_ai_sync
import translation_chat_delivery
import translation_project_submission
import translation_order_inheritance
import translation_folder_orders
import datetime as dt
import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from database import engine, get_db
from performance_monitoring import begin_request, end_request, finish_request_log
from auth_security import cleanup_login_security_data
from auth_security_models import (
    LoginCaptchaChallenge,
    LoginSecurityEvent,
    LoginThrottleState,
    RevokedAccessToken,
)
from manuscript_models import (
    ManuscriptArrangement,
    ManuscriptArrangementFile,
    ManuscriptDeliveryMilestone,
    ManuscriptDispatch,
)
from models import (
    AppNotification,
    ChatProjectAttachment,
    ChatProjectEnabled,
    ChatProjectMention,
    ChatProjectMessage,
    ChatProjectMessageAttachment,
    ChatProjectMessageFavorite,
    ClientContact,
    ProjectRoleAssignment,
    Role,
    RolePermission,
    TranslatorSchedule,
    TranslationSubOrderChargeItem,
)
from concurrency import StaleUpdateError
from error_localization import localize_http_detail, localize_validation_errors
from permission_registry import PERMISSION_CODES, SUPER_ROLE_NAMES
from routers import users, roles, translation_projects, interpretation_projects, annotation_projects, annotation_comparisons, annotation_notices, annotation_ops, resource_requests, recruitment_projects, project_languages, user_roles, project_files, auth, clients, client_contacts, translators, talents, talent_options, workflow, schedule, leave, consultations, finance, sub_orders, notifications, project_chat, permissions, tasks, manuscript_arrangements, word_counts
from interpretation_models import (
    InterpretationLanguage,
    InterpretationLanguageAlias,
    InterpretationProject,
    InterpretationProjectStatusHistory,
    InterpretationProjectDirectionExtraLanguage,
    InterpretationProjectInterpreter,
    InterpretationProjectLanguageDirection,
    InterpretationProjectTimeRange,
)
from interpretation_service import ensure_default_interpretation_languages
from annotation_models import (
    AnnotationProject,
    AnnotationProjectAssignee,
    AnnotationProjectLanguageItem,
    AnnotationProjectPriceItem,
)
from annotation_service import (
    ensure_translation_languages_in_catalog,
    migrate_legacy_annotation_projects,
)
from recruitment_models import (
    RecruitmentCandidate,
    RecruitmentCandidateCommunication,
    RecruitmentCandidateInterview,
    RecruitmentProject,
    RecruitmentProjectLanguageDirection,
    RecruitmentProjectProgress,
    RecruitmentResumeSource,
)
from resource_models import (
    AnnotationProfile,
    InterpretationProfile,
    ResourceCapability,
    ResourceCertificate,
    ResourceCareerProfile,
    ResourceEducationExperience,
    ResourceLanguageSkill,
    ResourcePerson,
    ResourcePersonAttachment,
    WrittenTranslationProfile,
)
from resource_service import backfill_resource_people
from recruitment_service import ensure_default_resume_sources
from task_models import DailyReport, DailyReportItem, NonProjectTask, NonProjectTaskEvent, NonProjectTaskRecurrence, WorkEntry
from workflow_models import (
    ProjectWorkbenchResponsibility,
    ProjectManagerHandoverItem,
    ProjectManagerHandoverRequest,
    WorkflowHandoverAttachment,
    WorkflowHandoverItem,
    WorkflowHandoverRequest,
)
from word_count_models import WordCountMetric
from business_mail_models import (
    BusinessMail, BusinessMailAttempt, BusinessMailRecipient,
    MailRecipientGroup, MailRecipientGroupMember,
    ProjectMailPolicy, ProjectMailPolicyGroup,
)
from daily_report_mail_models import (
    DailyReportMailAttempt,
    DailyReportMailDelivery,
    DailyReportMailPolicy,
    DailyReportMailPolicyGroup,
    DailyReportMailRecipient,
    UserMailAccount,
    UserMailProfile,
)
from annotation_ops_models import (
    AnnotationAccountAssignment,
    AnnotationAccountAssignmentImage,
    AnnotationAccountAssignmentLanguage,
    AnnotationAccountPasswordHistory,
    AnnotationAssigneeRate,
    AnnotationCustomFieldDefinition,
    AnnotationCustomFieldImage,
    AnnotationCredentialAccessLog,
    AnnotationPlatform,
    AnnotationPlatformAccount,
    AnnotationProjectStatusHistory,
    AnnotationArrangementTaskType,
    AnnotationProjectArrangementScope,
    AnnotationProjectArrangementTask,
    AnnotationArrangementDailyNote,
    AnnotationTrialFollowUp,
    AnnotationTrialRecord,
    AnnotationTrialStrategy,
)
from annotation_custom_field_image_service import cleanup_orphan_custom_field_images
from mail_inline_image_models import MailInlineImage, MailInlineImageBinding
from mail_inline_image_service import cleanup_orphan_inline_images
from resource_request_models import (
    ResourceRequest,
    ResourceRequestDailyNote,
    ResourceRequestItem,
    ResourceRequestItemExtraLanguage,
    ResourceRequestProgressLog,
)
from annotation_comparison_models import (
    AnnotationProjectComparisonGroup,
    AnnotationProjectComparisonMember,
)
from company_management_models import CompanyManagementSection, CompanyManagementAttachment
from company_management_service import ensure_company_management_sections
from routers import company_management, project_notices, editor_drafts
from annotation_notice_models import AnnotationNoticeSection
from annotation_notice_service import ensure_annotation_notice_sections
from project_audit_models import ProjectOperationAudit
from client_operator import ClientOperator
from annotation_manager_change_models import AnnotationManagerChangeLog
from project_order_no_models import ProjectOrderNoReservation
from talent_overview_models import TalentOverviewSnapshot
from routers import talent_overview_wecom
from routers import business_mails, mail_inline_images, project_audits

logger = logging.getLogger(__name__)

from routers import push

from annotation_material_lifecycle import material_lifespan
app = FastAPI(lifespan=material_lifespan)
from client_contact_privacy import ClientContactPrivacyMiddleware
app.add_middleware(ClientContactPrivacyMiddleware)
from saved_data_sync import SavedReadMiddleware,router as saved_data_router
app.add_middleware(SavedReadMiddleware)
from routers.translation_delivery import router as translation_delivery_router
app.include_router(translation_delivery_router)
# 兼容已有直接调用；常规前端统一经 /api 代理去除前缀后访问上面的路由。
app.include_router(translation_delivery_router, prefix='/api', include_in_schema=False)
app.include_router(saved_data_router)


def _configured_cors_origins() -> list[str]:
    """只允许显式配置的浏览器来源；生产环境通常通过同源 /api 访问。"""
    return [
        origin.strip()
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]


@app.exception_handler(StaleUpdateError)
async def stale_update_handler(_request: Request, exc: StaleUpdateError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(_request: Request, exc: RequestValidationError):
    from request_failure_logging import safe_value
    _request.state.failure_reason = safe_value([
        {key: item[key] for key in ('loc', 'type', 'msg') if key in item}
        for item in exc.errors()
    ])
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(localize_validation_errors(exc.errors()))},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
    from request_failure_logging import safe_value
    _request.state.failure_reason = safe_value(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": jsonable_encoder(localize_http_detail(exc.detail, exc.status_code))},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unexpected_exception_handler(request: Request, exc: Exception):
    logger.exception("未处理的服务异常：%s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务暂时异常，请稍后重试"},
    )


from sqlalchemy.exc import OperationalError, TimeoutError as DatabasePoolTimeoutError
from database_capacity import capacity_response
from database_request_capacity import DatabaseRequestCapacityMiddleware, is_chat_message_send
from database_pool_policy import integer_setting


@app.exception_handler(OperationalError)
@app.exception_handler(DatabasePoolTimeoutError)
async def database_connection_error_handler(request: Request, exc: Exception):
    if isinstance(exc, OperationalError):
        sqlstate = getattr(exc.orig, 'pgcode', None) or getattr(exc.orig, 'sqlstate', None)
        if sqlstate in {'55P03', '40P01'}:
            if is_chat_message_send(request.method, request.url.path):
                logger.warning('聊天发送事务锁冲突：%s', sqlstate)
                return JSONResponse(status_code=503, content={'detail': '会话正在处理其他消息，请稍后重试。'},
                                    headers={'Retry-After': '1'})
            route_path = getattr(request.scope.get('route'), 'path', None)
            if request.method == 'PUT' and route_path in {
                '/chat/discussions/{room_id}/preferences', '/chat/sessions/{kind}/{project_id}/preferences',
            }:
                logger.warning('会话偏好事务锁冲突：%s', sqlstate)
                return JSONResponse(status_code=503, content={'detail': '会话状态正在更新，请稍后重试。'},
                                    headers={'Retry-After': '1'})
    response=capacity_response(exc)
    if response is not None:
        logger.warning('数据库连接名额已满：%s %s',request.method,request.url.path)
        return response
    return await unexpected_exception_handler(request,exc)


app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key", "X-Idempotency-Key",
                   "X-Screenshot-Grants", "X-Client-Duplicate-Confirmation"],
    expose_headers=["X-Screenshot-Grant", "X-Screenshot-Grant-Expires"],
)
from editor_screenshot_middleware import EditorScreenshotMiddleware
from routers import editor_screenshots
app.include_router(editor_screenshots.router)
app.add_middleware(EditorScreenshotMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
_is_chat_only_role = os.getenv("APP_ROLE", "all").strip().lower() == "chat"
app.add_middleware(
    DatabaseRequestCapacityMiddleware,
    transfer_limit=integer_setting('DB_REQUEST_TRANSFER_LIMIT', 3 if _is_chat_only_role else 4, 0, 32),
    chat_send_reserve=integer_setting('DB_CHAT_SEND_RESERVE', 4, 0, 32),
    chat_catalog_limit=4,
    chat_catalog_waiters=16 if _is_chat_only_role else 12,
    chat_read_reserve=integer_setting('DB_CHAT_READ_RESERVE', 6 if _is_chat_only_role else 2, 0, 32),
    chat_background_limit=6 if _is_chat_only_role else 8,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    incoming_request_id = (request.headers.get("X-Request-ID") or "").strip()
    metrics, metrics_token = begin_request(incoming_request_id[:128] or None)
    request.state.failure_request_id = metrics.request_id
    status_code = 500
    logged = False
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        total_ms = finish_request_log(request, metrics, status_code)
        logged = True
        response.headers.setdefault("X-Request-ID", metrics.request_id)
        response.headers.setdefault(
            "Server-Timing",
            f'app;dur={total_ms:.2f}, db;dur={metrics.db_ms:.2f};desc="{metrics.sql_count} queries", '
            f'capacity;dur={metrics.capacity_wait_ms:.2f}, pool_acquire;dur={metrics.pool_acquire_ms:.2f}, '
            f'loop_lag;dur={metrics.loop_lag_ms:.2f}'
            + ''.join(f', {name};dur={duration:.2f}' for name, duration in metrics.chat_timings.items()),
        )
        return response
    finally:
        if not logged:
            finish_request_log(request, metrics, status_code)
        end_request(metrics_token)

from request_failure_logging import RequestFailureLoggingMiddleware
app.add_middleware(RequestFailureLoggingMiddleware)

# 注册路由
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(push.router)
from routers import departments
app.include_router(departments.router)
app.include_router(roles.router)
app.include_router(translation_ai_sync.router)
app.include_router(translation_projects.router)
from translation_project_progress import router as translation_project_progress_router
app.include_router(translation_project_progress_router)
from project_statistics import router as project_statistics_router
app.include_router(project_statistics_router)
from project_delivery import router as project_delivery_router
app.include_router(project_delivery_router)
from translation_customer_finance import router as translation_customer_finance_router
app.include_router(translation_customer_finance_router)
from translation_revenue import router as translation_revenue_router
app.include_router(translation_revenue_router)
import client_cooperation_auto
from project_status_sync import router as project_status_sync_router
app.include_router(project_status_sync_router)
from translation_month_price_sync import router as translation_month_price_sync_router
app.include_router(translation_month_price_sync_router)
from interpretation_customer_finance import router as interpretation_customer_finance_router
app.include_router(interpretation_customer_finance_router)
from customer_finance_sync import router as customer_finance_sync_router
app.include_router(customer_finance_sync_router)
from customer_translation_rates import router as customer_translation_rates_router
app.include_router(customer_translation_rates_router)
from customer_annotation_rates import router as customer_annotation_rates_router
app.include_router(customer_annotation_rates_router)
from project_customer_finance import router as project_customer_finance_router
app.include_router(project_customer_finance_router)
from business_finance import router as business_finance_router
app.include_router(business_finance_router)
from routers.development_projects import router as development_router
app.include_router(development_router)
from customer_statements import router as customer_statements_router
app.include_router(customer_statements_router)
from geography_catalog import router as geography_catalog_router
app.include_router(geography_catalog_router)
from customer_statement_workspace import router as customer_statement_workspace_router
app.include_router(customer_statement_workspace_router)
app.include_router(interpretation_projects.router)
from interpretation_settings import router as interpretation_settings_router
app.include_router(interpretation_settings_router)
from currency_settings import router as currency_settings_router
app.include_router(currency_settings_router)
from interpretation_demand_release import router as interpretation_demand_release_router
app.include_router(interpretation_demand_release_router)
from routers import annotation_materials
app.include_router(annotation_materials.router)
from routers import annotation_office
app.include_router(annotation_office.router)
app.include_router(annotation_projects.router)
from routers.annotation_annotator_progress import router as annotator_progress_router
app.include_router(annotator_progress_router)
from routers.annotation_chat_ai import router as annotation_chat_ai_router
app.include_router(annotation_chat_ai_router)
app.include_router(annotation_comparisons.router)
from routers.annotation_transcription_report import router as annotation_transcription_report_router
app.include_router(annotation_transcription_report_router)
app.include_router(annotation_notices.router)
app.include_router(project_notices.router)
from routers import bid_qualifications
app.include_router(bid_qualifications.router)
app.include_router(company_management.router)
app.include_router(annotation_ops.router)
from routers import annotation_paired
app.include_router(annotation_paired.router)
app.include_router(resource_requests.router)
app.include_router(resource_requests.dispatch_router)
from routers import resource_development
app.include_router(resource_development.router)
from routers import resource_issues
app.include_router(resource_issues.router)
from routers import chat_topics
app.include_router(chat_topics.router)
from routers import chat_session_categories
app.include_router(chat_session_categories.router)
from routers import discussion_chat
app.include_router(discussion_chat.router)
from routers import technical_requirements
app.include_router(technical_requirements.router)
from routers import technical_development
app.include_router(technical_development.router)
from routers import ai_subscriptions as ai_subscriptions_router
app.include_router(ai_subscriptions_router.router)
from routers import development_feedback
app.include_router(development_feedback.router)
import development_notes
app.include_router(development_notes.router)
from routers import technical_task_incentives
app.include_router(technical_task_incentives.router)
import technical_task_allocations
from routers import technical_requirement_tasks
app.include_router(technical_requirement_tasks.router)
from routers import teams
app.include_router(teams.router)
from routers import referral_development
app.include_router(referral_development.router)
app.include_router(recruitment_projects.router)
app.include_router(project_languages.router)
app.include_router(user_roles.router)
app.include_router(project_files.router)
from client_consolidation import router as client_consolidation_router
app.include_router(client_consolidation_router)
from client_split import router as client_split_router
app.include_router(client_split_router)
app.include_router(clients.router)
from routers.client_management_window import router as client_management_window_router
app.include_router(client_management_window_router)
app.include_router(client_contacts.router)
app.include_router(translators.router)
from routers import talent_duplicate_review
app.include_router(talent_duplicate_review.router)
app.include_router(talents.router)
app.include_router(talent_overview_wecom.router)
app.include_router(talents.recruitment_router)
app.include_router(talent_options.router)
app.include_router(workflow.router)
app.include_router(schedule.workbench_router)
app.include_router(schedule.router)
app.include_router(leave.router)
app.include_router(consultations.router)
from routers.customer_source_analysis import router as customer_source_analysis_router
app.include_router(customer_source_analysis_router)
# 固定账户路径须先于 /finance/{finance_id} 注册，避免被当作 UUID 校验。
from finance_account_profiles import router as finance_account_profiles_router
app.include_router(finance_account_profiles_router)
app.include_router(finance.router)
app.include_router(sub_orders.router)
app.include_router(notifications.router)
app.include_router(project_chat.router)
from routers import direct_chat, chat_sessions
app.include_router(direct_chat.router)
app.include_router(chat_sessions.router)
from routers.chat_favorite_tags import router as chat_favorite_tags_router
app.include_router(chat_favorite_tags_router)
from routers.chat_project_entry import router as chat_project_entry_router
app.include_router(chat_project_entry_router)
from chat_personal_folders import router as chat_personal_folders_router
app.include_router(chat_personal_folders_router)
app.include_router(permissions.router)
app.include_router(tasks.work_items_router)
app.include_router(tasks.tasks_router)
app.include_router(tasks.entries_router)
app.include_router(tasks.reports_router)
app.include_router(editor_drafts.router)
from routers import meetings
app.include_router(meetings.router)
from routers.workflow_extensions import router as workflow_extensions_router
app.include_router(workflow_extensions_router)
from routers.technical_task_files import router as technical_task_files_router
app.include_router(technical_task_files_router)
from routers import offboarding as offboarding_router
app.include_router(offboarding_router.router)
from routers.file_preview import router as file_preview_router
app.include_router(file_preview_router)
from file_preview_office import router as file_preview_office_router
app.include_router(file_preview_office_router)
from chat_attachment_auth import router as chat_attachment_auth_router
app.include_router(chat_attachment_auth_router)
from routers import thoughts_ai
app.include_router(thoughts_ai.router)
from routers.project_arrangements import router as project_arrangements_router
app.include_router(project_arrangements_router)
from routers.monthly_shifts import router as monthly_shifts_router
app.include_router(monthly_shifts_router)
from routers.attendance import router as attendance_router
app.include_router(attendance_router)
from routers.field_work import router as field_work_router
app.include_router(field_work_router)
from attendance_corrections import router as attendance_corrections_router
app.include_router(attendance_corrections_router)
from weekend_night_duty import router as weekend_night_duty_router
app.include_router(weekend_night_duty_router)
from hr_recruitment_requirements import router as hr_recruitment_requirements_router
app.include_router(hr_recruitment_requirements_router)
from hr_recruitment_process import router as hr_recruitment_process_router
app.include_router(hr_recruitment_process_router)
from invoice_workflow import router as invoice_workflow_router
app.include_router(invoice_workflow_router)
from invoice_lifecycle import router as invoice_lifecycle_router
app.include_router(invoice_lifecycle_router)
from invoice_parties import router as invoice_parties_router
app.include_router(invoice_parties_router)
from office_management import router as office_management_router
app.include_router(office_management_router)
app.include_router(manuscript_arrangements.router)
app.include_router(word_counts.router)
from routers.document_word_counts import router as document_word_count_router
app.include_router(document_word_count_router)
app.include_router(business_mails.settings_router)
app.include_router(business_mails.mail_router)
app.include_router(mail_inline_images.router)
app.include_router(project_audits.router)
from translation_project_notes import router as translation_project_notes_router
app.include_router(translation_project_notes_router)
from translation_research import router as translation_research_router
app.include_router(translation_research_router)
from translation_simple_requirements import router as translation_simple_requirements_router
app.include_router(translation_simple_requirements_router)
from translation_requirement_dispatch import router as translation_requirement_dispatch_router
app.include_router(translation_requirement_dispatch_router)
from project_client_manager import router as project_client_manager_router
app.include_router(project_client_manager_router)
from customer_requirements import router as customer_requirements_router
app.include_router(customer_requirements_router)
from routers.customer_contracts import router as customer_contracts_router
app.include_router(customer_contracts_router)
from routers.client_contact_people import router as client_contact_people_router
app.include_router(client_contact_people_router)
from routers.business_numbers import router as business_numbers_router
from business_numbering import install_number_guards
install_number_guards()
app.include_router(business_numbers_router)
from routers.translation_quotations import router as translation_quotations_router
app.include_router(translation_quotations_router)
from routers.translation_payments import router as translation_payments_router
app.include_router(translation_payments_router)


PROJECT_FILE_PATH_COLUMN_STATEMENTS = (
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS dispatch_path TEXT",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS translation_path TEXT",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS translator_return_path TEXT",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS client_delivery_path TEXT",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS project_feedback_path TEXT",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS feedback_delivery_path TEXT",
)
PROJECT_FILE_DETAIL_COLUMN_STATEMENTS = (
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS translation_domain_level1 VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS translation_domain_level2 VARCHAR(255)",
    "ALTER TABLE project_file ALTER COLUMN file_type TYPE VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_type_secondary VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_format VARCHAR(100)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_attribute_level1 VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_attribute_level2 VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_attribute_level3 VARCHAR(255)",
    "ALTER TABLE project_file ADD COLUMN IF NOT EXISTS file_difficulty VARCHAR(100)",
)
CHAT_MESSAGE_COLUMN_STATEMENTS = (
    "ALTER TABLE chat_project_message ADD COLUMN IF NOT EXISTS message_type VARCHAR(30) NOT NULL DEFAULT 'user'",
    "ALTER TABLE chat_project_message ADD COLUMN IF NOT EXISTS content_json JSONB",
    "ALTER TABLE chat_project_message ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}'::jsonb",
    "ALTER TABLE chat_project_message ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP",
)
TRANSLATION_PROJECT_COLUMN_STATEMENTS = (
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS major_project_manager_confirmation VARCHAR(255)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS reference_file_path_one VARCHAR(500)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS customer_order_no VARCHAR(100)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS email_subject_preview TEXT",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS service_content VARCHAR(255)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS project_manager_id UUID",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS project_contract_type VARCHAR(100)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS project_contract_status VARCHAR(100)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS quotation_required BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS quotation_status VARCHAR(100)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS quotation_path TEXT",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS customer_requirement_professional TEXT",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS customer_requirement_special TEXT",
    "ALTER TABLE translation_project ALTER COLUMN language_pair TYPE VARCHAR(500)",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS sub_client_id UUID",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS annotation_project_id UUID",
    "ALTER TABLE translation_project ADD COLUMN IF NOT EXISTS annotation_migrated_at TIMESTAMP",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conname = 'fk_translation_project_sub_client'
        ) THEN
            ALTER TABLE translation_project
                ADD CONSTRAINT fk_translation_project_sub_client
                FOREIGN KEY (sub_client_id)
                REFERENCES sub_client(id)
                ON DELETE SET NULL;
        END IF;
    END
    $$
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conname = 'fk_translation_project_manager'
        ) THEN
            ALTER TABLE translation_project
                ADD CONSTRAINT fk_translation_project_manager
                FOREIGN KEY (project_manager_id)
                REFERENCES app_user(id)
                ON DELETE SET NULL;
        END IF;
    END
    $$
    """,
    "CREATE INDEX IF NOT EXISTS ix_translation_project_manager_id ON translation_project(project_manager_id)",
)
TRANSLATION_SUB_ORDER_COLUMN_STATEMENTS = (
    "ALTER TABLE translation_sub_order ALTER COLUMN language_pair TYPE VARCHAR(500)",
)
INTERPRETATION_REQUIREMENT_COLUMN_STATEMENTS = (
    "ALTER TABLE translator ADD COLUMN IF NOT EXISTS interpretation_level VARCHAR(20)",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS required_interpreter_count INTEGER",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS required_interpreter_gender VARCHAR(20)",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS required_interpretation_level VARCHAR(20)",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS interpreter_special_requirements TEXT",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS interpreter_height_requirement VARCHAR(100)",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS interpreter_appearance_requirement VARCHAR(255)",
    "ALTER TABLE interpretation_project ADD COLUMN IF NOT EXISTS interpreter_dress_requirement VARCHAR(255)",
)
ANNOTATION_PROJECT_COLUMN_STATEMENTS = (
    "ALTER TABLE annotation_project ADD COLUMN IF NOT EXISTS email_subject_preview VARCHAR(1000)",
    "ALTER TABLE annotation_project ADD COLUMN IF NOT EXISTS priority VARCHAR(10) NOT NULL DEFAULT 'medium'",
    "ALTER TABLE annotation_project ADD COLUMN IF NOT EXISTS language_region VARCHAR(255)",
    "ALTER TABLE annotation_project ADD COLUMN IF NOT EXISTS status_effective_on DATE NOT NULL DEFAULT CURRENT_DATE",
    "ALTER TABLE annotation_project ADD COLUMN IF NOT EXISTS custom_values JSONB NOT NULL DEFAULT '{}'::jsonb",
    "UPDATE annotation_project SET project_status=CASE project_status WHEN 'pending_confirmation' THEN 'initial_consultation' WHEN 'trial' THEN 'trial_in_progress' WHEN 'in_progress' THEN 'project_in_progress' ELSE project_status END WHERE project_status IN ('pending_confirmation','trial','in_progress')",
    "ALTER TABLE annotation_project ALTER COLUMN project_status SET DEFAULT 'initial_consultation'",
    "ALTER TABLE annotation_project ALTER COLUMN priority SET DEFAULT 'medium'",
    """
    DO $$ BEGIN
      IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname='ck_annotation_project_status'
          AND pg_get_constraintdef(oid) LIKE '%paused%'
          AND pg_get_constraintdef(oid) LIKE '%actively_abandoned%'
          AND pg_get_constraintdef(oid) LIKE '%trial_submitted%'
          AND pg_get_constraintdef(oid) LIKE '%ended%'
      ) THEN
        ALTER TABLE annotation_project DROP CONSTRAINT IF EXISTS ck_annotation_project_status;
        ALTER TABLE annotation_project ADD CONSTRAINT ck_annotation_project_status CHECK(project_status IN ('initial_consultation','consultation_no_result','resource_sourcing','resource_sourcing_cancelled','trial_preparation','trial_in_progress','trial_submitted','trial_passed','trial_failed','trial_partially_passed','project_in_progress','sent_to_client','client_feedback','cancelled','partially_cancelled','paused','actively_abandoned','ended'));
      END IF;
    END $$
    """,
    """
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_project_priority') THEN
        ALTER TABLE annotation_project ADD CONSTRAINT ck_annotation_project_priority CHECK(priority IN ('low','medium','high'));
      END IF;
    END $$
    """,
)
ANNOTATION_ASSIGNEE_COLUMN_STATEMENTS = (
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS assignment_role VARCHAR(30) NOT NULL DEFAULT 'annotator'",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS language_item_id UUID",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS audio_duration_value NUMERIC(18,3)",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS audio_duration_unit VARCHAR(20)",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS custom_values JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "ALTER TABLE annotation_project_assignee ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "ALTER TABLE annotation_project_assignee DROP CONSTRAINT IF EXISTS uq_annotation_project_assignee",
    """
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='fk_annotation_assignee_language_item') THEN
        ALTER TABLE annotation_project_assignee ADD CONSTRAINT fk_annotation_assignee_language_item FOREIGN KEY(language_item_id) REFERENCES annotation_project_language_item(id) ON DELETE RESTRICT;
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_assignee_role') THEN
        ALTER TABLE annotation_project_assignee ADD CONSTRAINT ck_annotation_assignee_role CHECK(assignment_role IN ('annotator','quality_inspector'));
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_assignee_audio_duration_value') THEN
        ALTER TABLE annotation_project_assignee ADD CONSTRAINT ck_annotation_assignee_audio_duration_value CHECK(audio_duration_value IS NULL OR audio_duration_value >= 0);
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_assignee_audio_duration_unit') THEN
        ALTER TABLE annotation_project_assignee ADD CONSTRAINT ck_annotation_assignee_audio_duration_unit CHECK(audio_duration_unit IS NULL OR audio_duration_unit IN ('second','minute','hour'));
      END IF;
    END $$
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_annotation_project_assignee_scope ON annotation_project_assignee(project_id, person_id, language_item_id, assignment_role) NULLS NOT DISTINCT",
)
RESOURCE_COMPAT_COLUMN_STATEMENTS = (
    "ALTER TABLE translator ADD COLUMN IF NOT EXISTS resource_person_id UUID",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_translator_resource_person ON translator(resource_person_id) WHERE resource_person_id IS NOT NULL",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS person_id UUID",
    "CREATE INDEX IF NOT EXISTS ix_recruitment_candidate_person ON recruitment_candidate(person_id)",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_translator_resource_person') THEN
            ALTER TABLE translator ADD CONSTRAINT fk_translator_resource_person
                FOREIGN KEY (resource_person_id) REFERENCES resource_person(id) ON DELETE SET NULL;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_recruitment_candidate_person') THEN
            ALTER TABLE recruitment_candidate ADD CONSTRAINT fk_recruitment_candidate_person
                FOREIGN KEY (person_id) REFERENCES resource_person(id) ON DELETE RESTRICT;
        END IF;
    END
    $$
    """,
)
RESOURCE_REQUEST_LIFECYCLE_STATEMENTS = (
    "ALTER TABLE resource_request ADD COLUMN IF NOT EXISTS demand_status VARCHAR(30) NOT NULL DEFAULT 'confirmed'",
    "UPDATE resource_request SET demand_status=CASE WHEN request_status='cancelled' THEN 'cancelled' ELSE 'confirmed' END WHERE demand_status IS NULL OR demand_status NOT IN ('draft','confirmed','paused','cancelled')",
    """
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_resource_request_demand_status') THEN
        ALTER TABLE resource_request ADD CONSTRAINT ck_resource_request_demand_status CHECK(demand_status IN ('draft','confirmed','paused','cancelled'));
      END IF;
    END $$
    """,
    "CREATE INDEX IF NOT EXISTS ix_resource_request_demand_status ON resource_request(demand_status, updated_at DESC)",
)
INTERPRETATION_LANGUAGE_COLUMN_STATEMENTS = (
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS updated_by UUID",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS code VARCHAR(30)",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS name_zh VARCHAR(100)",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS name_en VARCHAR(100)",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS short_name_zh VARCHAR(50)",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS short_name_en VARCHAR(50)",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS language_type VARCHAR(30) NOT NULL DEFAULT 'language'",
    "ALTER TABLE interpretation_language ADD COLUMN IF NOT EXISTS talent_overview_key VARCHAR(64)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_interpretation_language_code ON interpretation_language(code) WHERE code IS NOT NULL",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conname = 'fk_interpretation_language_updater'
        ) THEN
            ALTER TABLE interpretation_language
                ADD CONSTRAINT fk_interpretation_language_updater
                FOREIGN KEY (updated_by)
                REFERENCES app_user(id)
                ON DELETE SET NULL;
        END IF;
    END
    $$
    """,
    "CREATE INDEX IF NOT EXISTS ix_interpretation_language_active ON interpretation_language(is_active)",
    "CREATE INDEX IF NOT EXISTS ix_interpretation_language_talent_overview_key ON interpretation_language(talent_overview_key) WHERE talent_overview_key IS NOT NULL",
)
RECRUITMENT_PROJECT_COLUMN_STATEMENTS = (
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS position_title VARCHAR(255)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS headcount_min INTEGER",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS headcount_max INTEGER",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS client_manager_id UUID REFERENCES app_user(id) ON DELETE SET NULL",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS client_manager_name_snapshot VARCHAR(255)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS target_onboard_type VARCHAR(20) NOT NULL DEFAULT 'date'",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS target_onboard_date DATE",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS employment_start DATE",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS employment_end DATE",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_type VARCHAR(30)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_currency VARCHAR(10) DEFAULT 'CNY'",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_amount NUMERIC(14, 2)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_rate NUMERIC(7, 4)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_multiplier NUMERIC(7, 4)",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS service_fee_note TEXT",
    "ALTER TABLE recruitment_project ADD COLUMN IF NOT EXISTS project_path TEXT",
)
RECRUITMENT_CANDIDATE_COLUMN_STATEMENTS = (
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS contact_info VARCHAR(500)",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS stage VARCHAR(50) NOT NULL DEFAULT 'screening'",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS recommended_at TIMESTAMP",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS interview_at TIMESTAMP",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS offer_at TIMESTAMP",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS planned_onboard_date DATE",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS actual_onboard_date DATE",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES app_user(id) ON DELETE SET NULL",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS next_follow_up_at TIMESTAMP",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS remarks TEXT",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS resume_source_id UUID REFERENCES recruitment_resume_source(id) ON DELETE SET NULL",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS first_interview_date DATE",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS first_interview_details TEXT",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS second_interview_date DATE",
    "ALTER TABLE recruitment_candidate ADD COLUMN IF NOT EXISTS second_interview_details TEXT",
)
RECRUITMENT_COMMUNICATION_COLUMN_STATEMENTS = (
    "ALTER TABLE recruitment_candidate_communication ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "ALTER TABLE recruitment_candidate_communication ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP",
    "CREATE INDEX IF NOT EXISTS ix_recruitment_candidate_communication_candidate ON recruitment_candidate_communication(candidate_id)",
)
MANUSCRIPT_DISPATCH_COLUMN_STATEMENTS = (
    "ALTER TABLE manuscript_dispatch ADD COLUMN IF NOT EXISTS previous_order_status VARCHAR(50)",
)
MANUSCRIPT_ARRANGEMENT_COLUMN_STATEMENTS = (
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS dispatch_id UUID",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS translation_scope TEXT",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS settlement_method VARCHAR(100)",
    "ALTER TABLE manuscript_arrangement ALTER COLUMN settlement_method TYPE VARCHAR(100)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS custom_settlement_method VARCHAR(100)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS translator_pricing_method VARCHAR(100)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS translator_unit_price NUMERIC(14, 4)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS translator_total_price NUMERIC(14, 2)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS send_attempted_at TIMESTAMP",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS delivery_recipient VARCHAR(255)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS delivery_mode VARCHAR(20)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS smtp_message_id VARCHAR(255)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS send_error TEXT",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS completion_remarks VARCHAR(255)",
    "ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS file_selection_mode VARCHAR(20) NOT NULL DEFAULT 'legacy_all'",
)
RESOURCE_PERSON_PROFILE_COLUMN_STATEMENTS = (
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS ancestral_home VARCHAR(255)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS registration_source VARCHAR(255)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS wechat_account VARCHAR(100)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS wechat_groups TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS chinese_name VARCHAR(255)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS english_name VARCHAR(255)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS nickname VARCHAR(255)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS other_names JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS wechat VARCHAR(100)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS whatsapp VARCHAR(100)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS skype VARCHAR(100)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS line VARCHAR(100)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS birth_year_month VARCHAR(7)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS reported_age INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS employment_status VARCHAR(30)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS employment_detail VARCHAR(500)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS student_stage VARCHAR(50)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS enrollment_year INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS program_duration_years INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS student_grade_override VARCHAR(50)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS highest_education VARCHAR(30)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS annotation_experience TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS interpretation_experience TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS translation_experience TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS other_experience TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS annotation_willingness VARCHAR(20)",
    "UPDATE resource_person SET birth_year_month=to_char(birth_date, 'YYYY-MM') WHERE birth_year_month IS NULL AND birth_date IS NOT NULL",
    "UPDATE resource_person SET chinese_name=full_name WHERE chinese_name IS NULL AND full_name ~ '[一-龥]'",
    "UPDATE resource_person SET english_name=full_name WHERE english_name IS NULL AND chinese_name IS NULL",
)

RESOURCE_PERSON_PERFORMANCE_COLUMN_STATEMENTS = (
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS overall_score INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS cooperation_level VARCHAR(20)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS cooperation_note TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS punctuality_level VARCHAR(20)",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS punctuality_note TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS audio_annotation_score INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS audio_annotation_evaluation TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS non_audio_annotation_score INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS non_audio_annotation_evaluation TEXT",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS collection_score INTEGER",
    "ALTER TABLE resource_person ADD COLUMN IF NOT EXISTS collection_evaluation TEXT",
)


def ensure_project_file_path_columns():
    inspector = inspect(engine)
    if "project_file" not in inspector.get_table_names():
        return

    with engine.begin() as conn:
        for statement in PROJECT_FILE_PATH_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_project_file_detail_columns():
    """兼容尚未单独执行文件详情 SQL 迁移的已有部署。"""
    inspector = inspect(engine)
    if "project_file" not in inspector.get_table_names():
        return

    with engine.begin() as conn:
        for statement in PROJECT_FILE_DETAIL_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_chat_message_columns():
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "chat_project_message" in table_names:
            for statement in CHAT_MESSAGE_COLUMN_STATEMENTS:
                conn.execute(text(statement))
        if "chat_discussion_message" in table_names:
            conn.execute(text("ALTER TABLE chat_discussion_message ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP WITH TIME ZONE"))


def ensure_translation_project_columns():
    """兼容尚未单独执行 SQL 迁移的已有部署。"""
    inspector = inspect(engine)
    if "translation_project" not in inspector.get_table_names():
        return
    with engine.begin() as conn:
        for statement in TRANSLATION_PROJECT_COLUMN_STATEMENTS:
            conn.execute(text(statement))
        if "translation_sub_order" in inspector.get_table_names():
            for statement in TRANSLATION_SUB_ORDER_COLUMN_STATEMENTS:
                conn.execute(text(statement))


def ensure_interpretation_requirement_columns():
    """补齐译员口译水平和口译项目译员要求字段。"""
    table_names = set(inspect(engine).get_table_names())
    if not {"translator", "interpretation_project"}.issubset(table_names):
        return
    with engine.begin() as conn:
        for statement in INTERPRETATION_REQUIREMENT_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_interpretation_language_columns():
    """补齐自定义口译语种的启停与修改审计字段。"""
    if "interpretation_language" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in INTERPRETATION_LANGUAGE_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_annotation_project_columns():
    """兼容尚未单独执行标注项目邮件主题迁移的已有部署。"""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if "annotation_project" not in table_names:
        return
    with engine.begin() as conn:
        for statement in ANNOTATION_PROJECT_COLUMN_STATEMENTS:
            conn.execute(text(statement))
        if "annotation_project_price_item" in table_names:
            conn.execute(text("ALTER TABLE annotation_project_price_item ALTER COLUMN currency DROP NOT NULL"))
            conn.execute(text("ALTER TABLE annotation_project_price_item ALTER COLUMN currency DROP DEFAULT"))
            conn.execute(text("UPDATE annotation_project_price_item SET currency = NULL WHERE currency = 'CNY'"))


def ensure_annotation_assignee_columns():
    """补齐正式标注安排第三阶段字段，并替换旧唯一约束。"""
    if "annotation_project_assignee" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in ANNOTATION_ASSIGNEE_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_annotation_status_history_seed():
    """为升级前已有项目补齐首条状态履历。"""
    required = {"annotation_project", "annotation_project_status_history"}
    if not required.issubset(set(inspect(engine).get_table_names())):
        return
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO annotation_project_status_history
                (project_id, from_status, to_status, effective_on, changed_by, changed_at)
            SELECT p.id, NULL, p.project_status,
                   COALESCE(p.status_effective_on, p.created_at::date),
                   p.created_by, p.created_at
            FROM annotation_project p
            WHERE NOT EXISTS (
                SELECT 1 FROM annotation_project_status_history h
                WHERE h.project_id = p.id
            )
        """))


def migrate_annotation_follow_up_to_status_history():
    """将旧“跟进状态”动态字段无损合并到项目状态履历。"""
    required = {
        "annotation_project",
        "annotation_project_status_history",
        "annotation_custom_field_definition",
    }
    if not required.issubset(set(inspect(engine).get_table_names())):
        return
    with engine.begin() as conn:
        conn.execute(text("""
            WITH fields AS (
                SELECT id
                FROM annotation_custom_field_definition
                WHERE table_code = 'project'
                  AND btrim(field_label) = '跟进状态'
            ), legacy_values AS (
                SELECT
                    p.id AS project_id,
                    p.project_status,
                    COALESCE(p.updated_at::date, p.status_effective_on, CURRENT_DATE) AS effective_on,
                    COALESCE(p.updated_at, p.created_at, CURRENT_TIMESTAMP) AS changed_at,
                    NULLIF(btrim(p.custom_values ->> fields.id::text), '') AS follow_up_note
                FROM annotation_project p
                CROSS JOIN fields
            )
            INSERT INTO annotation_project_status_history
                (project_id, from_status, to_status, effective_on, changed_at, changed_by, change_note)
            SELECT
                project_id,
                project_status,
                project_status,
                effective_on,
                changed_at,
                NULL,
                '历史跟进记录：' || E'\n' || follow_up_note
            FROM legacy_values
            WHERE follow_up_note IS NOT NULL
        """))
        conn.execute(text("""
            WITH fields AS (
                SELECT id
                FROM annotation_custom_field_definition
                WHERE table_code = 'project'
                  AND btrim(field_label) = '跟进状态'
            )
            UPDATE annotation_project p
            SET custom_values = p.custom_values - fields.id::text
            FROM fields
            WHERE p.custom_values ? fields.id::text
        """))
        conn.execute(text("""
            UPDATE annotation_custom_field_definition
            SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP
            WHERE table_code = 'project'
              AND btrim(field_label) = '跟进状态'
              AND is_active = TRUE
        """))


def ensure_annotation_arrangement_schema():
    """补齐项目安排表与可编辑具体进度元数据。"""
    AnnotationArrangementTaskType.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectArrangementScope.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectArrangementTask.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE annotation_project_arrangement_scope "
            "ADD COLUMN IF NOT EXISTS membership_note VARCHAR(1000)"
        ))
        conn.execute(text("""
            INSERT INTO annotation_project_arrangement_scope (
                project_id, is_active, created_at, updated_at
            )
            SELECT DISTINCT project_id, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            FROM annotation_project_arrangement_task
            ON CONFLICT (project_id) DO NOTHING
        """))
    if "annotation_project_status_history" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE annotation_project_status_history "
            "ADD COLUMN IF NOT EXISTS entry_kind VARCHAR(20)"
        ))
        conn.execute(text(
            "ALTER TABLE annotation_project_status_history "
            "ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP"
        ))
        conn.execute(text(
            "ALTER TABLE annotation_project_status_history "
            "ADD COLUMN IF NOT EXISTS updated_by UUID"
        ))
        conn.execute(text("""
            UPDATE annotation_project_status_history
            SET entry_kind = CASE WHEN from_status = to_status THEN 'progress' ELSE 'status' END
            WHERE entry_kind IS NULL
        """))
        conn.execute(text("""
            UPDATE annotation_project_status_history
            SET updated_at = changed_at
            WHERE updated_at IS NULL
        """))
        conn.execute(text(
            "ALTER TABLE annotation_project_status_history "
            "ALTER COLUMN entry_kind SET DEFAULT 'status', "
            "ALTER COLUMN entry_kind SET NOT NULL, "
            "ALTER COLUMN updated_at SET DEFAULT CURRENT_TIMESTAMP, "
            "ALTER COLUMN updated_at SET NOT NULL"
        ))
        conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_annotation_status_history_entry_kind') THEN
                    ALTER TABLE annotation_project_status_history
                    ADD CONSTRAINT ck_annotation_status_history_entry_kind
                    CHECK (entry_kind IN ('status', 'progress'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_annotation_status_history_updated_by') THEN
                    ALTER TABLE annotation_project_status_history
                    ADD CONSTRAINT fk_annotation_status_history_updated_by
                    FOREIGN KEY (updated_by) REFERENCES app_user(id) ON DELETE SET NULL;
                END IF;
            END $$
        """))


def ensure_interpretation_status_history_seed():
    """为升级前已有口译项目补齐首条状态履历。"""
    required = {"interpretation_project", "interpretation_project_status_history"}
    if not required.issubset(set(inspect(engine).get_table_names())):
        return
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO interpretation_project_status_history
                (project_id, from_status, to_status, effective_on, changed_by, changed_at)
            SELECT p.id, NULL, p.project_status, p.created_at, p.created_by, p.created_at
            FROM interpretation_project p
            WHERE NOT EXISTS (
                SELECT 1 FROM interpretation_project_status_history h
                WHERE h.project_id = p.id
            )
        """))


def ensure_annotation_status_history_constraints():
    """扩展标注项目状态后，同步刷新既有状态履历表的检查约束。"""
    if "annotation_project_status_history" not in inspect(engine).get_table_names():
        return
    status_values = (
        "'initial_consultation','consultation_no_result','resource_sourcing',"
        "'resource_sourcing_cancelled','trial_preparation','trial_in_progress','trial_submitted',"
        "'trial_passed','trial_failed','trial_partially_passed','project_in_progress',"
        "'sent_to_client','client_feedback','cancelled','partially_cancelled',"
        "'paused','actively_abandoned','ended'"
    )
    with engine.begin() as conn:
        conn.execute(text(f"""
            DO $$ BEGIN
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname='ck_annotation_status_history_from'
                  AND pg_get_constraintdef(oid) LIKE '%paused%'
                  AND pg_get_constraintdef(oid) LIKE '%actively_abandoned%'
                  AND pg_get_constraintdef(oid) LIKE '%trial_submitted%'
                  AND pg_get_constraintdef(oid) LIKE '%ended%'
              ) THEN
                ALTER TABLE annotation_project_status_history DROP CONSTRAINT IF EXISTS ck_annotation_status_history_from;
                ALTER TABLE annotation_project_status_history ADD CONSTRAINT ck_annotation_status_history_from
                  CHECK(from_status IS NULL OR from_status IN ({status_values}));
              END IF;
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname='ck_annotation_status_history_to'
                  AND pg_get_constraintdef(oid) LIKE '%paused%'
                  AND pg_get_constraintdef(oid) LIKE '%actively_abandoned%'
                  AND pg_get_constraintdef(oid) LIKE '%trial_submitted%'
                  AND pg_get_constraintdef(oid) LIKE '%ended%'
              ) THEN
                ALTER TABLE annotation_project_status_history DROP CONSTRAINT IF EXISTS ck_annotation_status_history_to;
                ALTER TABLE annotation_project_status_history ADD CONSTRAINT ck_annotation_status_history_to
                  CHECK(to_status IN ({status_values}));
              END IF;
            END $$
        """))


def ensure_annotation_trial_schema():
    """兼容未单独执行迁移的既有环境，补齐试标/试采工作台字段与约束。"""
    if "annotation_trial_record" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE annotation_trial_record
                ADD COLUMN IF NOT EXISTS language_item_id UUID,
                ADD COLUMN IF NOT EXISTS activity_type VARCHAR(30) NOT NULL DEFAULT 'trial',
                ADD COLUMN IF NOT EXISTS duty_role VARCHAR(30) NOT NULL DEFAULT 'executor',
                ADD COLUMN IF NOT EXISTS candidate_stage VARCHAR(30) NOT NULL DEFAULT 'backup',
                ADD COLUMN IF NOT EXISTS willingness_level VARCHAR(20),
                ADD COLUMN IF NOT EXISTS quote_amount NUMERIC(18, 6),
                ADD COLUMN IF NOT EXISTS quote_currency VARCHAR(3),
                ADD COLUMN IF NOT EXISTS billing_unit VARCHAR(30),
                ADD COLUMN IF NOT EXISTS started_at TIMESTAMP,
                ADD COLUMN IF NOT EXISTS deadline_at TIMESTAMP,
                ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMP,
                ADD COLUMN IF NOT EXISTS cooperation_level VARCHAR(20),
                ADD COLUMN IF NOT EXISTS cooperation_note TEXT,
                ADD COLUMN IF NOT EXISTS punctuality_level VARCHAR(20),
                ADD COLUMN IF NOT EXISTS punctuality_note TEXT,
                ADD COLUMN IF NOT EXISTS overall_score INTEGER,
                ADD COLUMN IF NOT EXISTS manager_comment TEXT
        """))
        conn.execute(text("""
            UPDATE annotation_trial_record
            SET candidate_stage = CASE trial_status
                WHEN 'in_progress' THEN 'in_progress'
                WHEN 'submitted' THEN 'submitted'
                WHEN 'reviewing' THEN 'submitted'
                WHEN 'completed' THEN 'reviewed'
                WHEN 'cancelled' THEN 'withdrawn'
                ELSE 'backup'
            END
            WHERE candidate_stage = 'backup'
              AND trial_status <> 'pending'
        """))
        conn.execute(text("""
            ALTER TABLE annotation_trial_record DROP CONSTRAINT IF EXISTS uq_annotation_trial_person_round;
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='fk_annotation_trial_language_item') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT fk_annotation_trial_language_item
                    FOREIGN KEY(language_item_id) REFERENCES annotation_project_language_item(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_activity_type') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_activity_type CHECK(activity_type IN ('trial','collection'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_duty_role') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_duty_role CHECK(duty_role IN ('executor','quality_inspector'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_candidate_stage') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_candidate_stage CHECK(candidate_stage IN ('backup','contacted','pending_confirmation','confirmed','in_progress','submitted','reviewed','withdrawn'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_willingness') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_willingness CHECK(willingness_level IS NULL OR willingness_level IN ('high','medium','low'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_quote_amount') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_quote_amount CHECK(quote_amount IS NULL OR quote_amount > 0);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_billing_unit') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_billing_unit CHECK(billing_unit IS NULL OR billing_unit IN ('occurrence','item','work_hour','effective_hour'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_cooperation') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_cooperation CHECK(cooperation_level IS NULL OR cooperation_level IN ('high','medium','low'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_punctuality') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_punctuality CHECK(punctuality_level IS NULL OR punctuality_level IN ('high','medium','low'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_overall_score') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_overall_score CHECK(overall_score IS NULL OR overall_score BETWEEN 1 AND 10);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_annotation_trial_time_range') THEN
                    ALTER TABLE annotation_trial_record ADD CONSTRAINT ck_annotation_trial_time_range CHECK(deadline_at IS NULL OR started_at IS NULL OR deadline_at >= started_at);
                END IF;
            END $$
        """))
        conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_annotation_trial_business_identity
            ON annotation_trial_record(project_id, person_id, language_item_id, activity_type, duty_role, round_no)
            NULLS NOT DISTINCT
        """))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_annotation_trial_project_stage ON annotation_trial_record(project_id, candidate_stage)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_annotation_trial_language_item ON annotation_trial_record(language_item_id)"))


def ensure_annotation_custom_field_scope_constraint():
    """确保动态字段作用域规则在数据库层同样生效。"""
    if "annotation_custom_field_definition" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text("""
            DO $$ BEGIN
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname='ck_annotation_custom_field_scope'
              ) THEN
                ALTER TABLE annotation_custom_field_definition
                  ADD CONSTRAINT ck_annotation_custom_field_scope CHECK(
                    (table_code IN ('project','account') AND project_id IS NULL) OR
                    (table_code IN ('trial','assignment','account_assignment') AND project_id IS NOT NULL)
                  );
              END IF;
            END $$
        """))


def ensure_annotation_custom_field_type_constraint():
    """为已有数据库开放仅限项目账号表使用的图片字段类型。"""
    if "annotation_custom_field_definition" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE annotation_custom_field_definition
              DROP CONSTRAINT IF EXISTS ck_annotation_custom_field_type;
            ALTER TABLE annotation_custom_field_definition
              ADD CONSTRAINT ck_annotation_custom_field_type CHECK (
                data_type IN ('text','number','date','datetime','boolean','single_select','multi_select','url')
                OR (data_type = 'image' AND table_code = 'account_assignment')
              )
        """))


def ensure_resource_request_view():
    """创建资源需求统一展示视图。"""
    required = {"resource_request", "annotation_project", "recruitment_project", "interpretation_project", "translation_project"}
    if not required.issubset(set(inspect(engine).get_table_names())):
        return
    with engine.begin() as conn:
        # 视图中的 r.* 会在创建时展开；主表增加列后 CREATE OR REPLACE 无法在
        # 中间插入新列，因此先删除再创建，确保展示视图与主表字段同步。
        conn.execute(text("DROP VIEW IF EXISTS v_resource_request_display"))
        conn.execute(text("""
            CREATE VIEW v_resource_request_display AS
            SELECT r.*,
              COALESCE(ap.project_status, rp.project_status, ip.project_status, tp.project_status) AS current_project_status,
              COALESCE(ap.order_no, rp.order_no, ip.order_no, tp.order_no) AS current_order_no,
              COALESCE(ap.project_name, rp.project_name, ip.project_name, tp.project_name, r.other_source_name) AS current_project_name
            FROM resource_request r
            LEFT JOIN annotation_project ap ON ap.id=r.annotation_project_id
            LEFT JOIN recruitment_project rp ON rp.id=r.recruitment_project_id
            LEFT JOIN interpretation_project ip ON ip.id=r.interpretation_project_id
            LEFT JOIN translation_project tp ON tp.id=r.translation_project_id
        """))


def ensure_recruitment_project_columns():
    """补齐早期招聘模拟表与正式招聘项目域之间的字段差异。"""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "recruitment_project" in table_names:
            for statement in RECRUITMENT_PROJECT_COLUMN_STATEMENTS:
                conn.execute(text(statement))
            columns = {item["name"] for item in inspect(conn).get_columns("recruitment_project")}
            if "position_name_type" in columns:
                conn.execute(text("UPDATE recruitment_project SET position_title = COALESCE(position_title, position_name_type)"))
            if "recruitment_headcount" in columns:
                conn.execute(text("UPDATE recruitment_project SET headcount_min = COALESCE(headcount_min, recruitment_headcount), headcount_max = COALESCE(headcount_max, recruitment_headcount)"))
                conn.execute(text("ALTER TABLE recruitment_project ALTER COLUMN recruitment_headcount SET DEFAULT 0"))
            if "proposed_start_date" in columns:
                conn.execute(text("UPDATE recruitment_project SET target_onboard_date = COALESCE(target_onboard_date, proposed_start_date)"))
            if "service_fee" in columns:
                conn.execute(text("UPDATE recruitment_project SET service_fee_note = COALESCE(service_fee_note, service_fee)"))
        if "recruitment_candidate" in table_names:
            for statement in RECRUITMENT_CANDIDATE_COLUMN_STATEMENTS:
                conn.execute(text(statement))
            columns = {item["name"] for item in inspect(conn).get_columns("recruitment_candidate")}
            if "sequence_no" in columns:
                conn.execute(text("ALTER TABLE recruitment_candidate ALTER COLUMN sequence_no DROP NOT NULL"))
            conn.execute(text("UPDATE recruitment_candidate SET first_interview_date = interview_at::date WHERE first_interview_date IS NULL AND interview_at IS NOT NULL"))
            if "entry_date" in columns:
                conn.execute(text("UPDATE recruitment_candidate SET actual_onboard_date = COALESCE(actual_onboard_date, entry_date)"))
            if "resume_source" in columns:
                conn.execute(text("""
                    INSERT INTO recruitment_resume_source (label, is_custom)
                    SELECT DISTINCT trim(candidate.resume_source), TRUE
                    FROM recruitment_candidate candidate
                    WHERE candidate.resume_source IS NOT NULL AND trim(candidate.resume_source) <> ''
                    ON CONFLICT DO NOTHING
                """))
                conn.execute(text("""
                    UPDATE recruitment_candidate candidate
                    SET resume_source_id = source.id
                    FROM recruitment_resume_source source
                    WHERE candidate.resume_source_id IS NULL
                      AND lower(trim(candidate.resume_source)) = lower(trim(source.label))
                """))


def ensure_recruitment_communication_columns():
    """兼容早期招聘候选人沟通表。"""
    if "recruitment_candidate_communication" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in RECRUITMENT_COMMUNICATION_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_resource_compat_columns():
    """为旧译员、招聘候选记录补齐统一人才主档关联。"""
    tables = set(inspect(engine).get_table_names())
    if not {"translator", "recruitment_candidate", "resource_person"}.issubset(tables):
        return
    with engine.begin() as conn:
        for statement in RESOURCE_COMPAT_COLUMN_STATEMENTS:
            conn.execute(text(statement))


def ensure_resource_person_profile_columns():
    """补齐人才主档的姓名、联系方式、职业、教育摘要与标注意愿字段。"""
    if "resource_person" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in RESOURCE_PERSON_PROFILE_COLUMN_STATEMENTS:
            conn.execute(text(statement))
        conn.execute(text("""
            DO $$ BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'ck_resource_person_annotation_willingness'
                ) THEN
                    ALTER TABLE resource_person
                        ADD CONSTRAINT ck_resource_person_annotation_willingness
                        CHECK (
                            annotation_willingness IS NULL
                            OR annotation_willingness IN ('high', 'medium', 'low')
                        );
                END IF;
            END $$;
        """))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_resource_person_annotation_willingness "
            "ON resource_person (annotation_willingness)"
        ))


def ensure_resource_person_performance_columns():
    """补齐人才综合表现字段、约束与评分索引。"""
    if "resource_person" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in RESOURCE_PERSON_PERFORMANCE_COLUMN_STATEMENTS:
            conn.execute(text(statement))
        conn.execute(text("""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_overall_score') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_overall_score
                        CHECK (overall_score IS NULL OR overall_score BETWEEN 1 AND 10);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_audio_annotation_score') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_audio_annotation_score
                        CHECK (audio_annotation_score IS NULL OR audio_annotation_score BETWEEN 1 AND 10);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_non_audio_annotation_score') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_non_audio_annotation_score
                        CHECK (non_audio_annotation_score IS NULL OR non_audio_annotation_score BETWEEN 1 AND 10);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_collection_score') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_collection_score
                        CHECK (collection_score IS NULL OR collection_score BETWEEN 1 AND 10);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_cooperation_level') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_cooperation_level
                        CHECK (cooperation_level IS NULL OR cooperation_level IN ('high', 'medium', 'low'));
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_resource_person_punctuality_level') THEN
                    ALTER TABLE resource_person ADD CONSTRAINT ck_resource_person_punctuality_level
                        CHECK (punctuality_level IS NULL OR punctuality_level IN ('high', 'medium', 'low'));
                END IF;
            END $$;
        """))
        for column in (
            "overall_score", "audio_annotation_score",
            "non_audio_annotation_score", "collection_score",
        ):
            conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS ix_resource_person_{column} "
                f"ON resource_person ({column})"
            ))


def ensure_resource_request_lifecycle_columns():
    """补齐资源需求草稿、发送与取消的独立生命周期字段。"""
    if "resource_request" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        for statement in RESOURCE_REQUEST_LIFECYCLE_STATEMENTS:
            conn.execute(text(statement))


def ensure_manuscript_arrangement_columns():
    """补齐已有稿件安排表的状态快照及邮件投递审计字段。"""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "manuscript_dispatch" in table_names:
            for statement in MANUSCRIPT_DISPATCH_COLUMN_STATEMENTS:
                conn.execute(text(statement))
        if "manuscript_arrangement" in table_names:
            for statement in MANUSCRIPT_ARRANGEMENT_COLUMN_STATEMENTS:
                conn.execute(text(statement))


def backfill_manuscript_dispatches():
    """把旧的一译员一记录数据无损转换为单译员批次。"""
    inspector = inspect(engine)
    required_tables = {
        "manuscript_dispatch",
        "manuscript_arrangement",
        "manuscript_delivery_milestone",
    }
    if not required_tables.issubset(set(inspector.get_table_names())):
        return
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO manuscript_dispatch (
                id,
                entity_type,
                translation_project_id,
                sub_order_id,
                order_no_snapshot,
                project_name_snapshot,
                status,
                remarks,
                created_by,
                created_by_name,
                created_at,
                updated_at,
                confirmed_at,
                cancelled_at
            )
            SELECT
                ma.id,
                ma.entity_type,
                ma.translation_project_id,
                ma.sub_order_id,
                ma.order_no_snapshot,
                ma.project_name_snapshot,
                CASE
                    WHEN ma.status = 'sent' THEN 'sent'
                    WHEN ma.status = 'cancelled' THEN 'cancelled'
                    WHEN ma.status = 'draft' THEN 'draft'
                    ELSE 'ready'
                END,
                NULL,
                ma.created_by,
                ma.created_by_name,
                ma.created_at,
                ma.updated_at,
                CASE
                    WHEN ma.status = 'draft' THEN NULL
                    ELSE COALESCE(ma.updated_at, ma.created_at)
                END,
                CASE
                    WHEN ma.status = 'cancelled' THEN COALESCE(ma.updated_at, ma.created_at)
                    ELSE NULL
                END
            FROM manuscript_arrangement ma
            WHERE ma.dispatch_id IS NULL
            ON CONFLICT (id) DO NOTHING
        """))
        conn.execute(text("""
            UPDATE manuscript_arrangement
            SET dispatch_id = id
            WHERE dispatch_id IS NULL
        """))
        conn.execute(text("""
            INSERT INTO manuscript_delivery_milestone (
                arrangement_id,
                milestone_type,
                name,
                sequence_no,
                planned_at
            )
            SELECT
                ma.id,
                'final',
                '全稿',
                1,
                ma.planned_delivery_at
            FROM manuscript_arrangement ma
            WHERE ma.planned_delivery_at IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM manuscript_delivery_milestone mdm
                  WHERE mdm.arrangement_id = ma.id
                    AND mdm.milestone_type = 'final'
              )
        """))


def ensure_manuscript_constraints():
    """为通过启动兼容逻辑升级的旧表补齐关键约束。"""
    inspector = inspect(engine)
    if "manuscript_arrangement" not in inspector.get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'fk_manuscript_arrangement_dispatch'
                ) THEN
                    ALTER TABLE manuscript_arrangement
                        ADD CONSTRAINT fk_manuscript_arrangement_dispatch
                        FOREIGN KEY (dispatch_id)
                        REFERENCES manuscript_dispatch(id) ON DELETE CASCADE;
                END IF;

                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'uq_manuscript_arrangement_dispatch_translator'
                ) THEN
                    ALTER TABLE manuscript_arrangement
                        ADD CONSTRAINT uq_manuscript_arrangement_dispatch_translator
                        UNIQUE (dispatch_id, translator_id);
                END IF;

                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'ck_manuscript_arrangement_file_selection_mode'
                ) THEN
                    ALTER TABLE manuscript_arrangement
                        ADD CONSTRAINT ck_manuscript_arrangement_file_selection_mode
                        CHECK (file_selection_mode IN ('legacy_all', 'selected'));
                END IF;

            END $$;
        """))
        conn.execute(text("""
            ALTER TABLE manuscript_arrangement
            ALTER COLUMN dispatch_id SET NOT NULL
        """))


def ensure_customer_charge_item_columns():
    """兼容本地历史库：将客户收费项扩展到母订单并补齐对账字段。"""
    inspector = inspect(engine)
    if "translation_sub_order_charge_item" not in inspector.get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE translation_sub_order_charge_item
                ADD COLUMN IF NOT EXISTS translation_project_id UUID,
                ADD COLUMN IF NOT EXISTS billing_month VARCHAR(7),
                ADD COLUMN IF NOT EXISTS unit_price_excl_tax NUMERIC(14, 4),
                ADD COLUMN IF NOT EXISTS unit_price_incl_tax NUMERIC(14, 4),
                ADD COLUMN IF NOT EXISTS total_excl_tax NUMERIC(14, 2),
                ADD COLUMN IF NOT EXISTS total_incl_tax NUMERIC(14, 2)
        """))
        conn.execute(text("""
            ALTER TABLE translation_sub_order_charge_item
            ALTER COLUMN sub_order_id DROP NOT NULL
        """))
        conn.execute(text("""
            UPDATE translation_sub_order_charge_item
            SET unit_price_excl_tax = unit_price
            WHERE unit_price_excl_tax IS NULL AND unit_price IS NOT NULL
        """))
        conn.execute(text("""
            UPDATE translation_sub_order_charge_item
            SET total_excl_tax = amount_override
            WHERE total_excl_tax IS NULL AND amount_override IS NOT NULL
        """))
        conn.execute(text("""
            UPDATE translation_sub_order_charge_item item
            SET total_excl_tax = ROUND(
                metric.count_value::NUMERIC / item.unit_size * item.unit_price, 2
            )
            FROM word_count_metric metric
            WHERE item.total_excl_tax IS NULL
              AND item.pricing_mode = 'metric'
              AND item.sub_order_id = metric.sub_order_id
              AND metric.dimension = 'customer'
              AND item.metric_type = metric.metric_type
              AND item.unit_size IS NOT NULL
              AND item.unit_price IS NOT NULL
        """))
        conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_sub_order_charge_item_project') THEN
                    ALTER TABLE translation_sub_order_charge_item
                        ADD CONSTRAINT fk_sub_order_charge_item_project
                        FOREIGN KEY (translation_project_id)
                        REFERENCES translation_project(id) ON DELETE CASCADE;
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_sub_order_charge_item_single_owner') THEN
                    ALTER TABLE translation_sub_order_charge_item
                        ADD CONSTRAINT ck_sub_order_charge_item_single_owner
                        CHECK (num_nonnulls(translation_project_id, sub_order_id) = 1);
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_sub_order_charge_item_billing_month') THEN
                    ALTER TABLE translation_sub_order_charge_item
                        ADD CONSTRAINT ck_sub_order_charge_item_billing_month
                        CHECK (billing_month IS NULL OR billing_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$');
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_customer_charge_item_prices_nonnegative') THEN
                    ALTER TABLE translation_sub_order_charge_item
                        ADD CONSTRAINT ck_customer_charge_item_prices_nonnegative
                        CHECK (
                            (unit_price_excl_tax IS NULL OR unit_price_excl_tax >= 0)
                            AND (unit_price_incl_tax IS NULL OR unit_price_incl_tax >= 0)
                            AND (total_excl_tax IS NULL OR total_excl_tax >= 0)
                            AND (total_incl_tax IS NULL OR total_incl_tax >= 0)
                        );
                END IF;
            END $$
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_sub_order_charge_item_project
            ON translation_sub_order_charge_item(translation_project_id, sequence_no)
        """))


def cleanup_orphan_chat_attachments():
    cutoff = dt.datetime.utcnow() - dt.timedelta(hours=24)
    upload_dir = Path(os.getenv('CHAT_UPLOAD_DIR', 'data/chat_uploads')).resolve()
    with Session(engine) as db:
        orphans = (
            db.query(ChatProjectAttachment)
            .outerjoin(
                ChatProjectMessageAttachment,
                ChatProjectMessageAttachment.attachment_id == ChatProjectAttachment.id,
            )
            .outerjoin(
                WorkflowHandoverAttachment,
                WorkflowHandoverAttachment.attachment_id == ChatProjectAttachment.id,
            )
            .filter(
                ChatProjectMessageAttachment.id == None,
                WorkflowHandoverAttachment.id == None,
                ChatProjectAttachment.created_at < cutoff,
            )
            .all()
        )
        for attachment in orphans:
            (upload_dir / attachment.storage_name).unlink(missing_ok=True)
            db.delete(attachment)
        if orphans:
            db.commit()


def ensure_role_permission_table():
    """首次引入 RBAC 时保留普通角色原有业务访问能力，之后由管理员收紧。"""
    inspector = inspect(engine)
    table_existed = "role_permission" in inspector.get_table_names()
    RolePermission.__table__.create(bind=engine, checkfirst=True)
    if table_existed:
        return

    legacy_permissions = sorted(
        code for code in PERMISSION_CODES
        if not code.startswith(("system:", "talents:", "recruitment_talents:", "company_management:"))
    )
    with Session(engine) as db:
        roles = db.query(Role).filter(~Role.role_name.in_(SUPER_ROLE_NAMES)).all()
        for role in roles:
            db.add_all(
                RolePermission(role_id=role.id, permission_code=code)
                for code in legacy_permissions
            )
        db.commit()


def ensure_consultation_project_intake_columns():
    """兼容直接启动升级，正式部署仍应执行对应 SQL 迁移。"""
    statements = (
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS sub_client_id UUID",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS contact_name VARCHAR(255)",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS customer_order_no VARCHAR(150)",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS project_name VARCHAR(500)",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS project_intake JSONB NOT NULL DEFAULT '{}'::jsonb",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS project_intake_version INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128)",
        "ALTER TABLE consultation ADD COLUMN IF NOT EXISTS consultation_method_detail VARCHAR(255)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_consultation_idempotency_key ON consultation(idempotency_key) WHERE idempotency_key IS NOT NULL",
    )
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def ensure_personal_task_permissions():
    """为普通角色开放个人任务/日报，项目经理额外获得分配权限。"""
    default_codes = ("tasks:read", "tasks:self_write", "reports:read", "reports:export")
    with Session(engine) as db:
        roles = db.query(Role).filter(~Role.role_name.in_(SUPER_ROLE_NAMES)).all()
        existing = {
            (row.role_id, row.permission_code)
            for row in db.query(RolePermission).filter(
                RolePermission.permission_code.in_((*default_codes, "tasks:assign"))
            )
        }
        for role in roles:
            for code in default_codes:
                if (role.id, code) not in existing:
                    db.add(RolePermission(role_id=role.id, permission_code=code))
            if role.role_name == "项目经理" and (role.id, "tasks:assign") not in existing:
                db.add(RolePermission(role_id=role.id, permission_code="tasks:assign"))
        db.commit()


def ensure_talent_permission_compatibility():
    """把原译员资源权限平滑映射到统一人才资源库。"""
    mapping = {
        "translators:read": "talents:read",
        "translators:write": "talents:write",
        "projects:read": "recruitment_talents:read",
        "projects:write": "recruitment_talents:write",
    }
    with Session(engine) as db:
        existing = {
            (row.role_id, row.permission_code)
            for row in db.query(RolePermission).filter(
                RolePermission.permission_code.in_(tuple(mapping) + tuple(mapping.values()))
            ).all()
        }
        for role_id, old_code in list(existing):
            new_code = mapping.get(old_code)
            if new_code and (role_id, new_code) not in existing:
                db.add(RolePermission(role_id=role_id, permission_code=new_code))
        db.commit()


def ensure_multitype_workbench_schema():
    """兼容未单独执行 20260825 工作台迁移的部署。"""
    tables = set(inspect(engine).get_table_names())
    required_projects = {"interpretation_project", "annotation_project", "recruitment_project"}
    if not required_projects.issubset(tables):
        return
    ProjectWorkbenchResponsibility.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE project_workbench_responsibility
                DROP CONSTRAINT IF EXISTS uq_workbench_resp_annotation_role
        """))
        conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_workbench_resp_annotation_single_role
            ON project_workbench_responsibility (annotation_project_id, role_code)
            WHERE annotation_project_id IS NOT NULL
              AND role_code <> 'project_manager'
        """))
        conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_workbench_resp_annotation_manager
            ON project_workbench_responsibility (annotation_project_id, role_code, assignee_id)
            WHERE annotation_project_id IS NOT NULL
              AND role_code = 'project_manager'
              AND assignee_id IS NOT NULL
        """))
        if "workflow_handover_item" in tables:
            conn.execute(text("ALTER TABLE workflow_handover_item ADD COLUMN IF NOT EXISTS project_responsibility_id UUID"))
            conn.execute(text("ALTER TABLE workflow_handover_item ALTER COLUMN workflow_instance_id DROP NOT NULL"))
            conn.execute(text("""
                DO $$ BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'ck_wf_handover_item_exactly_one_source'
                          AND position('project_responsibility_id' in pg_get_constraintdef(oid)) = 0
                    ) THEN
                        ALTER TABLE workflow_handover_item DROP CONSTRAINT ck_wf_handover_item_exactly_one_source;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_wf_handover_item_exactly_one_source') THEN
                        ALTER TABLE workflow_handover_item ADD CONSTRAINT ck_wf_handover_item_exactly_one_source CHECK (
                            (workflow_instance_id IS NOT NULL AND project_responsibility_id IS NULL) OR
                            (workflow_instance_id IS NULL AND project_responsibility_id IS NOT NULL)
                        );
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_wf_handover_item_responsibility') THEN
                        ALTER TABLE workflow_handover_item ADD CONSTRAINT fk_wf_handover_item_responsibility
                            FOREIGN KEY (project_responsibility_id) REFERENCES project_workbench_responsibility(id) ON DELETE CASCADE;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_wf_handover_item_responsibility') THEN
                        ALTER TABLE workflow_handover_item ADD CONSTRAINT uq_wf_handover_item_responsibility
                            UNIQUE (request_id, project_responsibility_id);
                    END IF;
                END $$;
            """))
        if "project_manager_handover_item" in tables:
            conn.execute(text("ALTER TABLE project_manager_handover_item ADD COLUMN IF NOT EXISTS project_responsibility_id UUID"))
            conn.execute(text("ALTER TABLE project_manager_handover_item ADD COLUMN IF NOT EXISTS annotation_project_id UUID"))
            conn.execute(text("ALTER TABLE project_manager_handover_item ALTER COLUMN translation_project_id DROP NOT NULL"))
            conn.execute(text("""
                DO $$ BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'ck_pm_handover_item_exactly_one_source'
                          AND position('annotation_project_id' in pg_get_constraintdef(oid)) = 0
                    ) THEN
                        ALTER TABLE project_manager_handover_item DROP CONSTRAINT ck_pm_handover_item_exactly_one_source;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_pm_handover_item_exactly_one_source') THEN
                        ALTER TABLE project_manager_handover_item ADD CONSTRAINT ck_pm_handover_item_exactly_one_source CHECK (
                            (CASE WHEN translation_project_id IS NOT NULL THEN 1 ELSE 0 END +
                             CASE WHEN project_responsibility_id IS NOT NULL THEN 1 ELSE 0 END +
                             CASE WHEN annotation_project_id IS NOT NULL THEN 1 ELSE 0 END) = 1
                        );
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_pm_handover_item_responsibility') THEN
                        ALTER TABLE project_manager_handover_item ADD CONSTRAINT fk_pm_handover_item_responsibility
                            FOREIGN KEY (project_responsibility_id) REFERENCES project_workbench_responsibility(id) ON DELETE CASCADE;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_pm_handover_item_responsibility') THEN
                        ALTER TABLE project_manager_handover_item ADD CONSTRAINT uq_pm_handover_item_responsibility
                            UNIQUE (request_id, project_responsibility_id);
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_pm_handover_item_annotation_project') THEN
                        ALTER TABLE project_manager_handover_item ADD CONSTRAINT fk_pm_handover_item_annotation_project
                            FOREIGN KEY (annotation_project_id) REFERENCES annotation_project(id) ON DELETE CASCADE;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_pm_handover_item_annotation_project') THEN
                        ALTER TABLE project_manager_handover_item ADD CONSTRAINT uq_pm_handover_item_annotation_project
                            UNIQUE (request_id, annotation_project_id);
                    END IF;
                END $$;
            """))
        if "project_manager_handover_request" in tables:
            conn.execute(text(
                "ALTER TABLE project_manager_handover_request "
                "ADD COLUMN IF NOT EXISTS handover_mode VARCHAR(20) NOT NULL DEFAULT 'approval'"
            ))
            conn.execute(text(
                "ALTER TABLE project_manager_handover_request "
                "ADD COLUMN IF NOT EXISTS manager_role VARCHAR(30) NOT NULL DEFAULT 'project_manager'"
            ))
            conn.execute(text("""
                DO $$ BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'ck_pm_handover_request_mode'
                    ) THEN
                        ALTER TABLE project_manager_handover_request
                            ADD CONSTRAINT ck_pm_handover_request_mode
                            CHECK (handover_mode IN ('approval', 'admin_direct'));
                    END IF;
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'ck_pm_handover_request_manager_role'
                    ) THEN
                        ALTER TABLE project_manager_handover_request
                            ADD CONSTRAINT ck_pm_handover_request_manager_role
                            CHECK (manager_role IN ('project_manager', 'client_manager'));
                    END IF;
                END $$;
            """))
        if "work_entry" in tables:
            conn.execute(text("ALTER TABLE work_entry ADD COLUMN IF NOT EXISTS project_responsibility_id UUID"))
            conn.execute(text("""
                DO $$ BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'ck_work_entry_exactly_one_source'
                          AND position('project_responsibility_id' in pg_get_constraintdef(oid)) = 0
                    ) THEN
                        ALTER TABLE work_entry DROP CONSTRAINT ck_work_entry_exactly_one_source;
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_work_entry_exactly_one_source') THEN
                        ALTER TABLE work_entry ADD CONSTRAINT ck_work_entry_exactly_one_source CHECK (
                            (CASE WHEN workflow_instance_id IS NOT NULL THEN 1 ELSE 0 END +
                             CASE WHEN project_responsibility_id IS NOT NULL THEN 1 ELSE 0 END +
                             CASE WHEN non_project_task_id IS NOT NULL THEN 1 ELSE 0 END) = 1
                        );
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_work_entry_project_responsibility') THEN
                        ALTER TABLE work_entry ADD CONSTRAINT fk_work_entry_project_responsibility
                            FOREIGN KEY (project_responsibility_id) REFERENCES project_workbench_responsibility(id) ON DELETE CASCADE;
                    END IF;
                END $$;
            """))
        if "app_notification" in tables:
            conn.execute(text("ALTER TABLE app_notification ADD COLUMN IF NOT EXISTS related_project_type VARCHAR(30)"))
            conn.execute(text("ALTER TABLE app_notification ADD COLUMN IF NOT EXISTS related_entity_id UUID"))
            conn.execute(text("""
                UPDATE app_notification
                SET related_project_type = 'translation', related_entity_id = related_project_id
                WHERE related_project_id IS NOT NULL AND related_entity_id IS NULL
            """))
        conn.execute(text("""
            INSERT INTO project_workbench_responsibility (interpretation_project_id, role_code)
            SELECT p.id, r.role_code FROM interpretation_project p
            CROSS JOIN (VALUES ('project_manager'), ('project_specialist'), ('project_assistant')) r(role_code)
            WHERE p.project_status IN ('initial_follow_up', 'deal_pending_execution', 'in_progress') ON CONFLICT DO NOTHING
        """))
        conn.execute(text("""
            INSERT INTO project_workbench_responsibility (annotation_project_id, role_code)
            SELECT p.id, r.role_code FROM annotation_project p
            CROSS JOIN (VALUES ('project_manager'), ('project_specialist'), ('project_assistant')) r(role_code)
            WHERE p.project_status IN ('initial_consultation', 'resource_sourcing', 'trial_preparation', 'trial_in_progress', 'trial_submitted', 'trial_passed', 'trial_partially_passed', 'project_in_progress', 'sent_to_client', 'client_feedback')
            AND NOT EXISTS (
                SELECT 1 FROM project_workbench_responsibility existing
                WHERE existing.annotation_project_id = p.id AND existing.role_code = r.role_code
            ) ON CONFLICT DO NOTHING
        """))
        conn.execute(text("""
            INSERT INTO project_workbench_responsibility (recruitment_project_id, role_code)
            SELECT p.id, r.role_code FROM recruitment_project p
            CROSS JOIN (VALUES ('project_manager'), ('project_specialist'), ('project_assistant')) r(role_code)
            WHERE p.project_status <> 'closed' ON CONFLICT DO NOTHING
        """))


def ensure_project_idempotency_columns() -> None:
    """在显式迁移窗口补齐核心创建接口的幂等键及唯一约束。"""
    tables = (
        ("translation_project", "uq_translation_project_idempotency_key"),
        ("interpretation_project", "uq_interpretation_project_idempotency_key"),
        ("annotation_project", "uq_annotation_project_idempotency_key"),
        ("recruitment_project", "uq_recruitment_project_idempotency_key"),
        ("resource_request", "uq_resource_request_idempotency_key"),
        ("client", "uq_client_idempotency_key"),
        ("sub_client", "uq_sub_client_idempotency_key"),
        ("client_contact", "uq_client_contact_idempotency_key"),
        ("resource_person", "uq_resource_person_idempotency_key"),
        ("translation_sub_order", "uq_translation_sub_order_idempotency_key"),
    )
    with engine.begin() as conn:
        for table_name, constraint_name in tables:
            conn.execute(text(
                f"ALTER TABLE {table_name} "
                "ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128)"
            ))
            conn.execute(text(f"""
                DO $$ BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint WHERE conname = '{constraint_name}'
                    ) THEN
                        ALTER TABLE {table_name}
                        ADD CONSTRAINT {constraint_name} UNIQUE (idempotency_key);
                    END IF;
                END $$;
            """))


def ensure_project_order_no_schema() -> None:
    """建立永久占号表、回填标注订单号并扩展改号审计。"""
    ProjectOrderNoReservation.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        duplicate_key = conn.execute(text("""
            SELECT upper(btrim(order_no)) AS order_no_key
            FROM annotation_project
            GROUP BY upper(btrim(order_no))
            HAVING count(*) > 1
            LIMIT 1
        """)).scalar()
        if duplicate_key:
            raise RuntimeError(
                f"标注项目存在忽略大小写后的重复订单号 {duplicate_key}，无法建立永久占用记录"
            )
        conn.execute(text("""
            INSERT INTO project_order_no_reservation (
                project_type, project_id, order_no, order_no_key,
                assignment_source, assigned_by, assigned_at
            )
            SELECT
                'annotation', id, btrim(order_no), upper(btrim(order_no)),
                'backfill', created_by, created_at
            FROM annotation_project
            ON CONFLICT (project_type, order_no_key) DO NOTHING
        """))
        conn.execute(text("""
            INSERT INTO project_order_no_reservation (
                project_type, project_id, order_no, order_no_key,
                assignment_source, assigned_by, assigned_at
            )
            SELECT DISTINCT ON (upper(btrim(order_no)))
                'annotation', project_id, btrim(order_no), upper(btrim(order_no)),
                'audit_backfill', actor_user_id, occurred_at
            FROM project_operation_audit
            WHERE project_type = 'annotation' AND btrim(order_no) <> ''
            ORDER BY upper(btrim(order_no)), occurred_at ASC
            ON CONFLICT (project_type, order_no_key) DO NOTHING
        """))
        conn.execute(text(
            "ALTER TABLE project_operation_audit "
            "ADD COLUMN IF NOT EXISTS previous_order_no VARCHAR(80)"
        ))
        conn.execute(text(
            "ALTER TABLE project_operation_audit "
            "ADD COLUMN IF NOT EXISTS change_reason VARCHAR(500)"
        ))
        conn.execute(text(
            "ALTER TABLE project_operation_audit "
            "DROP CONSTRAINT IF EXISTS ck_project_operation_audit_operation"
        ))
        conn.execute(text("""
            ALTER TABLE project_operation_audit
            ADD CONSTRAINT ck_project_operation_audit_operation
            CHECK (operation_type IN ('create','delete','order_no_change','progress_delete'))
        """))


def run_runtime_migrations():
    """执行历史运行时迁移。

    该函数不得注册为 FastAPI 启动钩子，只允许本地迁移工具显式调用。
    """
    LoginThrottleState.__table__.create(bind=engine, checkfirst=True)
    LoginSecurityEvent.__table__.create(bind=engine, checkfirst=True)
    RevokedAccessToken.__table__.create(bind=engine, checkfirst=True)
    LoginCaptchaChallenge.__table__.create(bind=engine, checkfirst=True)
    import ai_subscriptions
    ai_subscriptions.create_tables(engine)
    with Session(engine) as db:
        cleanup_login_security_data(db)
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_app_user_email_normalized
            ON app_user (lower(btrim(email)))
            WHERE email IS NOT NULL AND btrim(email) <> ''
        """))
    ensure_consultation_project_intake_columns()
    ClientContact.__table__.create(bind=engine, checkfirst=True)
    AppNotification.__table__.create(bind=engine, checkfirst=True)
    ChatProjectEnabled.__table__.create(bind=engine, checkfirst=True)
    ChatProjectMessage.__table__.create(bind=engine, checkfirst=True)
    ChatProjectMention.__table__.create(bind=engine, checkfirst=True)
    ChatProjectMessageFavorite.__table__.create(bind=engine, checkfirst=True)
    ensure_chat_message_columns()
    ChatProjectAttachment.__table__.create(bind=engine, checkfirst=True)
    ChatProjectMessageAttachment.__table__.create(bind=engine, checkfirst=True)
    WorkflowHandoverRequest.__table__.create(bind=engine, checkfirst=True)
    WorkflowHandoverAttachment.__table__.create(bind=engine, checkfirst=True)
    NonProjectTaskRecurrence.__table__.create(bind=engine, checkfirst=True)
    NonProjectTask.__table__.create(bind=engine, checkfirst=True)
    NonProjectTaskEvent.__table__.create(bind=engine, checkfirst=True)
    DailyReport.__table__.create(bind=engine, checkfirst=True)
    DailyReportItem.__table__.create(bind=engine, checkfirst=True)
    UserMailProfile.__table__.create(bind=engine, checkfirst=True)
    ManuscriptDispatch.__table__.create(bind=engine, checkfirst=True)
    ManuscriptArrangement.__table__.create(bind=engine, checkfirst=True)
    ensure_manuscript_arrangement_columns()
    ManuscriptArrangementFile.__table__.create(bind=engine, checkfirst=True)
    ManuscriptDeliveryMilestone.__table__.create(bind=engine, checkfirst=True)
    WordCountMetric.__table__.create(bind=engine, checkfirst=True)
    TranslationSubOrderChargeItem.__table__.create(bind=engine, checkfirst=True)
    ensure_customer_charge_item_columns()
    backfill_manuscript_dispatches()
    ensure_manuscript_constraints()
    cleanup_orphan_chat_attachments()
    TranslatorSchedule.__table__.create(bind=engine, checkfirst=True)
    ensure_role_permission_table()
    ProjectOperationAudit.__table__.create(bind=engine, checkfirst=True)
    AnnotationManagerChangeLog.__table__.create(bind=engine, checkfirst=True)
    ensure_personal_task_permissions()
    ensure_talent_permission_compatibility()
    ResourcePerson.__table__.create(bind=engine, checkfirst=True)
    TalentOverviewSnapshot.__table__.create(bind=engine, checkfirst=True)
    ensure_resource_person_profile_columns()
    # 显式迁移时安装自动编号并补齐历史空值，不在 API 启动时执行。
    numbering_sql = (Path(__file__).parent / "data/migrations/20261011_auto_talent_resource_code.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(numbering_sql.strip().removeprefix("BEGIN;").removesuffix("COMMIT;")))
    ensure_resource_person_performance_columns()
    duplicate_name_sql = (Path(__file__).parent / "data/migrations/20261012_talent_name_duplicate.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(duplicate_name_sql.strip().removeprefix("BEGIN;").removesuffix("COMMIT;")))
        normalized_name_sql = (Path(__file__).parent / "data/migrations/20261013_normalize_talent_duplicate_names.sql").read_text(encoding="utf-8")
        conn.execute(text(normalized_name_sql.strip().removeprefix("BEGIN;").removesuffix("COMMIT;")))
    ResourceCapability.__table__.create(bind=engine, checkfirst=True)
    WrittenTranslationProfile.__table__.create(bind=engine, checkfirst=True)
    InterpretationProfile.__table__.create(bind=engine, checkfirst=True)
    AnnotationProfile.__table__.create(bind=engine, checkfirst=True)
    ResourceCareerProfile.__table__.create(bind=engine, checkfirst=True)
    ensure_project_file_path_columns()
    ensure_project_file_detail_columns()
    ensure_translation_project_columns()
    ProjectRoleAssignment.__table__.create(bind=engine, checkfirst=True)
    ProjectManagerHandoverRequest.__table__.create(bind=engine, checkfirst=True)
    InterpretationLanguage.__table__.create(bind=engine, checkfirst=True)
    ensure_interpretation_language_columns()
    InterpretationLanguageAlias.__table__.create(bind=engine, checkfirst=True)
    ResourceEducationExperience.__table__.create(bind=engine, checkfirst=True)
    ResourceLanguageSkill.__table__.create(bind=engine, checkfirst=True)
    ResourceCertificate.__table__.create(bind=engine, checkfirst=True)
    ResourcePersonAttachment.__table__.create(bind=engine, checkfirst=True)
    InterpretationProject.__table__.create(bind=engine, checkfirst=True)
    InterpretationProjectStatusHistory.__table__.create(bind=engine, checkfirst=True)
    ensure_interpretation_status_history_seed()
    InterpretationProjectTimeRange.__table__.create(bind=engine, checkfirst=True)
    InterpretationProjectLanguageDirection.__table__.create(bind=engine, checkfirst=True)
    InterpretationProjectDirectionExtraLanguage.__table__.create(bind=engine, checkfirst=True)
    InterpretationProjectInterpreter.__table__.create(bind=engine, checkfirst=True)
    ensure_interpretation_requirement_columns()
    AnnotationProject.__table__.create(bind=engine, checkfirst=True)
    from annotation_material_models import MATERIAL_TABLES
    for table in MATERIAL_TABLES:
        table.create(bind=engine, checkfirst=True)
    from annotation_office_models import OFFICE_TABLES
    for table in OFFICE_TABLES:
        table.create(bind=engine, checkfirst=True)
    folder_sql = (Path(__file__).parent / 'data/migrations/20261016_annotation_material_folders.sql').read_text(encoding='utf-8')
    with engine.begin() as conn:
        conn.execute(text(folder_sql.strip().removeprefix('BEGIN;').removesuffix('COMMIT;')))
    ensure_annotation_project_columns()
    ensure_project_order_no_schema()
    AnnotationProjectLanguageItem.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectPriceItem.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectAssignee.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectComparisonGroup.__table__.create(bind=engine, checkfirst=True)
    AnnotationProjectComparisonMember.__table__.create(bind=engine, checkfirst=True)
    ensure_annotation_assignee_columns()
    AnnotationProjectStatusHistory.__table__.create(bind=engine, checkfirst=True)
    ensure_annotation_arrangement_schema()
    ensure_annotation_status_history_constraints()
    ensure_annotation_status_history_seed()
    CompanyManagementSection.__table__.create(bind=engine, checkfirst=True)
    CompanyManagementAttachment.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as db:
        ensure_company_management_sections(db)
    AnnotationNoticeSection.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as db:
        ensure_annotation_notice_sections(db)
    AnnotationPlatform.__table__.create(bind=engine, checkfirst=True)
    AnnotationPlatformAccount.__table__.create(bind=engine, checkfirst=True)
    AnnotationAccountAssignment.__table__.create(bind=engine, checkfirst=True)
    AnnotationAccountAssignmentLanguage.__table__.create(bind=engine, checkfirst=True)
    AnnotationAccountPasswordHistory.__table__.create(bind=engine, checkfirst=True)
    AnnotationCredentialAccessLog.__table__.create(bind=engine, checkfirst=True)
    AnnotationTrialRecord.__table__.create(bind=engine, checkfirst=True)
    ensure_annotation_trial_schema()
    AnnotationTrialStrategy.__table__.create(bind=engine, checkfirst=True)
    AnnotationTrialFollowUp.__table__.create(bind=engine, checkfirst=True)
    AnnotationAssigneeRate.__table__.create(bind=engine, checkfirst=True)
    AnnotationCustomFieldDefinition.__table__.create(bind=engine, checkfirst=True)
    ensure_annotation_custom_field_scope_constraint()
    ensure_annotation_custom_field_type_constraint()
    migrate_annotation_follow_up_to_status_history()
    AnnotationCustomFieldImage.__table__.create(bind=engine, checkfirst=True)
    AnnotationAccountAssignmentImage.__table__.create(bind=engine, checkfirst=True)
    cleanup_orphan_custom_field_images()
    RecruitmentResumeSource.__table__.create(bind=engine, checkfirst=True)
    RecruitmentProject.__table__.create(bind=engine, checkfirst=True)
    ensure_recruitment_project_columns()
    ensure_multitype_workbench_schema()
    WorkflowHandoverItem.__table__.create(bind=engine, checkfirst=True)
    ProjectManagerHandoverItem.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO annotation_manager_change_log (
                source_request_id, project_id, order_no, project_name, manager_role,
                previous_manager_id, previous_manager_name, new_manager_id, new_manager_name,
                change_mode, reason, actor_user_id, actor_username_snapshot,
                actor_name_snapshot, changed_at
            )
            SELECT
                request.id,
                project.id,
                project.order_no,
                project.project_name,
                request.manager_role,
                item.expected_manager_id,
                COALESCE(NULLIF(previous_user.full_name, ''), previous_user.username),
                request.target_manager_id,
                COALESCE(NULLIF(target_user.full_name, ''), target_user.username),
                'direct_transfer',
                request.reason,
                request.requester_id,
                actor.username,
                COALESCE(NULLIF(actor.full_name, ''), actor.username),
                COALESCE(request.decided_at, request.created_at, CURRENT_TIMESTAMP)
            FROM project_manager_handover_request AS request
            JOIN project_manager_handover_item AS item ON item.request_id = request.id
            LEFT JOIN project_workbench_responsibility AS responsibility
                ON responsibility.id = item.project_responsibility_id
            JOIN annotation_project AS project
                ON project.id = COALESCE(item.annotation_project_id, responsibility.annotation_project_id)
            LEFT JOIN app_user AS previous_user ON previous_user.id = item.expected_manager_id
            LEFT JOIN app_user AS target_user ON target_user.id = request.target_manager_id
            LEFT JOIN app_user AS actor ON actor.id = request.requester_id
            WHERE request.handover_mode = 'admin_direct'
              AND request.status = 'accepted'
              AND request.manager_role IN ('client_manager', 'project_manager')
            ON CONFLICT (source_request_id, project_id, manager_role) DO NOTHING
        """))
    WorkEntry.__table__.create(bind=engine, checkfirst=True)
    MailRecipientGroup.__table__.create(bind=engine, checkfirst=True)
    MailRecipientGroupMember.__table__.create(bind=engine, checkfirst=True)
    ProjectMailPolicy.__table__.create(bind=engine, checkfirst=True)
    ProjectMailPolicyGroup.__table__.create(bind=engine, checkfirst=True)
    BusinessMail.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE business_mail ADD COLUMN IF NOT EXISTS body_html TEXT"))
    BusinessMailRecipient.__table__.create(bind=engine, checkfirst=True)
    BusinessMailAttempt.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE business_mail_attempt ADD COLUMN IF NOT EXISTS sender_user_id UUID"))
        conn.execute(text("ALTER TABLE business_mail_attempt ADD COLUMN IF NOT EXISTS sender_name_snapshot VARCHAR(255)"))
        conn.execute(text("ALTER TABLE business_mail_attempt ADD COLUMN IF NOT EXISTS sender_email_snapshot VARCHAR(255)"))
        conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'fk_business_mail_attempt_sender'
                ) THEN
                    ALTER TABLE business_mail_attempt
                    ADD CONSTRAINT fk_business_mail_attempt_sender
                    FOREIGN KEY (sender_user_id) REFERENCES app_user(id) ON DELETE SET NULL;
                END IF;
            END $$
        """))
    UserMailAccount.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE user_mail_account ADD COLUMN IF NOT EXISTS email_snapshot VARCHAR(255)"))
        conn.execute(text("UPDATE user_mail_account SET email_snapshot = app_user.email FROM app_user WHERE user_mail_account.user_id = app_user.id AND user_mail_account.email_snapshot IS NULL"))
        conn.execute(text("ALTER TABLE user_mail_account ALTER COLUMN email_snapshot SET NOT NULL"))
    DailyReportMailPolicy.__table__.create(bind=engine, checkfirst=True)
    DailyReportMailPolicyGroup.__table__.create(bind=engine, checkfirst=True)
    DailyReportMailDelivery.__table__.create(bind=engine, checkfirst=True)
    DailyReportMailRecipient.__table__.create(bind=engine, checkfirst=True)
    DailyReportMailAttempt.__table__.create(bind=engine, checkfirst=True)
    MailInlineImage.__table__.create(bind=engine, checkfirst=True)
    MailInlineImageBinding.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE manuscript_arrangement ADD COLUMN IF NOT EXISTS email_body_html TEXT"))
    with Session(engine) as db:
        cleanup_orphan_inline_images(db, prune_missing_scopes=True)
    RecruitmentProjectLanguageDirection.__table__.create(bind=engine, checkfirst=True)
    RecruitmentProjectProgress.__table__.create(bind=engine, checkfirst=True)
    RecruitmentCandidate.__table__.create(bind=engine, checkfirst=True)
    ensure_resource_compat_columns()
    RecruitmentCandidateCommunication.__table__.create(bind=engine, checkfirst=True)
    ensure_recruitment_communication_columns()
    RecruitmentCandidateInterview.__table__.create(bind=engine, checkfirst=True)
    ResourceRequest.__table__.create(bind=engine, checkfirst=True)
    ResourceRequestItem.__table__.create(bind=engine, checkfirst=True)
    ResourceRequestItemExtraLanguage.__table__.create(bind=engine, checkfirst=True)
    ResourceRequestProgressLog.__table__.create(bind=engine, checkfirst=True)
    ResourceRequestDailyNote.__table__.create(bind=engine, checkfirst=True)
    AnnotationArrangementDailyNote.__table__.create(bind=engine, checkfirst=True)
    ensure_resource_request_lifecycle_columns()
    ensure_project_idempotency_columns()
    ensure_resource_request_view()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO recruitment_candidate_interview
                (candidate_id, round_no, interview_date, details)
            SELECT id, 1, first_interview_date, first_interview_details
            FROM recruitment_candidate
            WHERE (first_interview_date IS NOT NULL OR first_interview_details IS NOT NULL)
            ON CONFLICT (candidate_id, round_no) DO NOTHING
        """))
        conn.execute(text("""
            INSERT INTO recruitment_candidate_interview
                (candidate_id, round_no, interview_date, details)
            SELECT id, 1, NULL, NULL
            FROM recruitment_candidate
            WHERE (second_interview_date IS NOT NULL OR second_interview_details IS NOT NULL)
            ON CONFLICT (candidate_id, round_no) DO NOTHING
        """))
        conn.execute(text("""
            INSERT INTO recruitment_candidate_interview
                (candidate_id, round_no, interview_date, details)
            SELECT id, 2, second_interview_date, second_interview_details
            FROM recruitment_candidate
            WHERE (second_interview_date IS NOT NULL OR second_interview_details IS NOT NULL)
            ON CONFLICT (candidate_id, round_no) DO NOTHING
        """))
    with Session(engine) as db:
        ensure_default_interpretation_languages(db)
        ensure_translation_languages_in_catalog(db)
        migrate_legacy_annotation_projects(db)
        ensure_default_resume_sources(db)
        backfill_resource_people(db)


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}


@app.get("/health/db")
def db_healthcheck(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}

# 对账单专门授权与跨客户编排
from statement_access import router as statement_access_router
app.include_router(statement_access_router)
from statement_reorganization import router as statement_reorganization_router
app.include_router(statement_reorganization_router)

# 本项目内置文件统计，不依赖外部统计服务。
from routers.document_word_counts import router as document_word_count_router
app.include_router(document_word_count_router)
from system_change_audit import router as system_change_audit_router
app.include_router(system_change_audit_router)

from finance_collection_followup import router as finance_collection_followup_router
app.include_router(finance_collection_followup_router)
from finance_payment_screenshots import router as payment_screenshots_router
app.include_router(payment_screenshots_router)
from incoming_assignments import router as incoming_assignments_router, install_client_notifications
from database import SessionLocal as incoming_session_factory
install_client_notifications(incoming_session_factory)
app.include_router(incoming_assignments_router)
from incoming_threads import router as incoming_threads_router
app.include_router(incoming_threads_router)
from finance_delegated_invoice import router as finance_delegated_invoice_router
app.include_router(finance_delegated_invoice_router)
from business_options import router as business_options_router
app.include_router(business_options_router)
