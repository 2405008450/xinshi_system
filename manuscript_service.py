"""稿件安排模块的业务逻辑。"""
from __future__ import annotations
from search_matching import keyword_ilike, keyword_or
from business_time import business_now

import datetime
import re
from html import escape, unescape
from pathlib import Path
from typing import Optional
from uuid import UUID

from sqlalchemy import Integer, and_, case, cast, false, func, or_
from sqlalchemy.orm import Session, aliased, joinedload, noload, selectinload
from field_filtering import blank_condition

from crud import create_translator as create_translator_record, get_user_roles_with_role_names
from leave_service import assignment_disabled_reason, get_active_leave
from concurrency import assert_fresh
from mail_service import MailAttachment, SmtpSettings, send_plain_text_email
from manuscript_archive import (
    build_manuscript_path_archive,
    list_manuscript_directory,
    resolve_selected_dispatch_file,
    validate_manuscript_mail_size,
)
from mail_inline_image_service import (
    bind_images,
    bound_images,
    plain_text_to_html,
    previewable_body_html,
    prepare_trusted_mail_html,
    sanitize_body_html,
    serialize_inline_image,
)
from manuscript_models import (
    ManuscriptArrangement,
    ManuscriptArrangementFile,
    ManuscriptDeliveryMilestone,
    ManuscriptDispatch,
    ManuscriptDispatchNumber,
)
from manuscript_dispatch_numbers import (
    check_dispatch_targets, ensure_dispatch_numbers, former_suborder_file_name, former_suborder_languages, numbers_ready,
)
from manuscript_schemas import (
    ManuscriptArrangementCreate,
    ManuscriptArrangementUpdate,
    ManuscriptAssignmentInput,
    ManuscriptCompletionUpdate,
    ManuscriptDispatchCreate,
    ManuscriptDispatchUpdate,
    ManuscriptMailPathsUpdate,
    ManuscriptQuickTranslatorCreate,
    ManuscriptReassignmentCreate,
    ManuscriptSelectedFileInput,
    ManuscriptSelectedFilesUpdate,
    ManuscriptSettlementUpdate,
)
from models import (
    AppUser,
    Client,
    ProjectFile,
    ProjectRoleAssignment,
    TranslationProject,
    TranslationSubOrder,
    Translator,
)
from project_roles import get_stage_role
from schemas import TranslatorCreate
from word_count_service import (
    METRIC_TYPES,
    attach_arrangement_matrices,
    entity_matrix_values,
    replace_arrangement_values,
)
from word_count_schemas import WordCountValues
from workflow_models import WorkflowInstance


ORDER_STATUS_TRANSLATOR_ASSIGNED = "translator_assigned"
ORDER_STATUS_SENT_TO_TRANSLATOR = "sent_to_translator"
ORDER_STATUS_CONFIRMED = "confirmed"
MANUSCRIPT_MANAGED_ORDER_STATUSES = {
    ORDER_STATUS_TRANSLATOR_ASSIGNED,
    ORDER_STATUS_SENT_TO_TRANSLATOR,
}
PENDING_ORDER_STATUSES = ("", "pending", "pending_confirmation")
TERMINAL_REASSIGNMENT_ORDER_STATUSES = {
    "completed",
    "cancelled",
    "terminated",
    "partially_cancelled",
}
WORD_COUNT_LABELS = {
    "words": "字数",
    "characters_no_spaces": "字符数（不计空格）",
    "cjk_chars_korean_words": "中文字符和朝鲜语单词",
    "foreign_words": "外文字数",
    "documents": "份数",
    "pages": "页数",
}
MANUSCRIPT_ADMIN_ROLES = {"admin", "超级管理员"}


def _manuscript_smtp_settings() -> SmtpSettings:
    """稿件安排固定使用板块专用 SMTP，不解析当前用户的个人邮箱。"""
    return SmtpSettings.from_env()


def _serialize_manuscript_translator(row: Translator) -> dict:
    return {
        "id": row.id,
        "translator_code": row.translator_code,
        "translator_name": row.translator_name,
        "cooperation_type": row.cooperation_type,
        "status": row.status,
        "languages": row.languages,
        "translation_type": row.translation_type,
        "direction": row.direction,
        "quality_score": row.quality_score,
        "email1": row.email1,
        "email2": row.email2,
        "available_time_slot": row.available_time_slot,
        "daily_word_capacity": row.daily_word_capacity,
        "can_cloud_edit": row.can_cloud_edit,
        "can_revision": row.can_revision,
        "domain_skills": row.domain_skills or [],
        "remarks": row.remarks,
    }


def create_quick_translator(
    db: Session,
    payload: ManuscriptQuickTranslatorCreate,
) -> dict:
    """从稿件安排现场建立最小笔译档案，并同步到统一人才资源库。"""
    email = str(payload.email).strip().lower()
    existing = (
        db.query(Translator)
        .filter(
            or_(
                func.lower(Translator.email1) == email,
                func.lower(Translator.email2) == email,
            )
        )
        .first()
    )
    if existing:
        raise ValueError(
            f"邮箱 {email} 已属于译员“{existing.translator_name}”，请直接搜索并选择该译员"
        )

    translator = create_translator_record(
        db,
        TranslatorCreate(
            translator_name=payload.translator_name,
            cooperation_type=payload.cooperation_type,
            translation_type="笔译",
            languages=payload.languages,
            direction=payload.direction,
            phone=payload.phone,
            email1=email,
            remarks=payload.remarks,
            status="standby",
        ),
    )
    return _serialize_manuscript_translator(translator)


def _project_assistant_actor_state(
    db: Session,
    current_user: AppUser,
) -> tuple[bool, Optional[str], bool]:
    """项目助理操作人必须仍拥有对应角色，且当前不在请假中。"""
    roles = set(get_user_roles_with_role_names(db, current_user.id))
    if roles & MANUSCRIPT_ADMIN_ROLES:
        return True, None, True
    if "项目助理" not in roles:
        return False, "当前账号没有“项目助理”角色，不能操作稿件安排", False
    active_leave = get_active_leave(db, current_user.id)
    if active_leave:
        return (
            False,
            assignment_disabled_reason(active_leave) or "当前账号正在请假，不能操作稿件安排",
            False,
        )
    return True, None, False


def _project_assistant_responsibility_summary(
    current_user: AppUser,
    *,
    fixed_assignment: Optional[ProjectRoleAssignment],
    workflow: Optional[WorkflowInstance],
    actor_state: tuple[bool, Optional[str], bool],
) -> dict:
    """展示项目助理责任信息；派稿权限只取决于操作人的系统角色。"""
    fixed_user = fixed_assignment.assignee if fixed_assignment else None
    fixed_id = fixed_assignment.assignee_id if fixed_assignment else None
    fixed_name = (
        (fixed_user.full_name or fixed_user.username) if fixed_user else None
    )
    stage_role = get_stage_role(workflow.current_stage_key) if workflow else {
        "role_code": None,
        "role_name": None,
    }
    result = {
        "project_assistant_id": fixed_id,
        "project_assistant_name": fixed_name,
        "project_assistant_assignment_type": "direct" if fixed_id else "role_pool",
        "current_stage_role_code": stage_role["role_code"],
        "current_stage_role_name": stage_role["role_name"],
        "can_manage_manuscript": False,
        "manuscript_access_reason": None,
    }

    actor_eligible, actor_reason, is_super_admin = actor_state
    if is_super_admin:
        result["can_manage_manuscript"] = True
        result["manuscript_access_reason"] = "超级管理员应急操作权限"
        return result
    if not actor_eligible:
        result["manuscript_access_reason"] = actor_reason
        return result

    # 项目归属和流程认领只用于展示责任人，不再限制派稿操作。
    result["can_manage_manuscript"] = True
    result["manuscript_access_reason"] = "当前账号具有“项目助理”角色，可操作全部项目的稿件安排"
    return result


def _get_project_assistant_assignment(
    db: Session,
    project_id: UUID,
) -> Optional[ProjectRoleAssignment]:
    return (
        db.query(ProjectRoleAssignment)
        .options(joinedload(ProjectRoleAssignment.assignee))
        .filter(
            ProjectRoleAssignment.translation_project_id == project_id,
            ProjectRoleAssignment.role_code == "project_assistant",
        )
        .first()
    )


def _get_entity_workflow(
    db: Session,
    project_id: UUID,
    sub_order_id: Optional[UUID],
) -> Optional[WorkflowInstance]:
    query = db.query(WorkflowInstance).options(
        joinedload(WorkflowInstance.current_assignee)
    )
    if sub_order_id:
        query = query.filter(WorkflowInstance.sub_order_id == sub_order_id)
    else:
        query = query.filter(
            WorkflowInstance.translation_project_id == project_id,
            WorkflowInstance.sub_order_id.is_(None),
        )
    return query.first()


def _resolve_manuscript_responsibility(
    db: Session,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
    current_user: AppUser,
) -> dict:
    return _project_assistant_responsibility_summary(
        current_user,
        fixed_assignment=_get_project_assistant_assignment(db, project.id),
        workflow=_get_entity_workflow(
            db,
            project.id,
            sub_order.id if sub_order else None,
        ),
        actor_state=_project_assistant_actor_state(db, current_user),
    )


def _ensure_can_manage_manuscript(
    db: Session,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
    current_user: AppUser,
) -> dict:
    responsibility = _resolve_manuscript_responsibility(
        db, project, sub_order, current_user
    )
    if not responsibility["can_manage_manuscript"]:
        raise PermissionError(
            responsibility["manuscript_access_reason"] or "当前用户不能操作该项目的稿件安排"
        )
    return responsibility


def _normalize_settlement_method(method, custom_method=None) -> Optional[str]:
    """兼容旧的“其他 + 自定义”结构，统一保存为自由文本。"""
    normalized = (method or "").strip()
    custom = (custom_method or "").strip()
    if normalized == "other" and custom:
        return custom
    return normalized or None


def _word_count_summary(values) -> str:
    source = values.model_dump() if hasattr(values, "model_dump") else (values or {})
    items = [
        f"{WORD_COUNT_LABELS[metric_type]} {int(source[metric_type]):,}"
        for metric_type in METRIC_TYPES
        if source.get(metric_type) is not None
    ]
    if not items:
        return "待确认"
    return items[0] if len(items) == 1 else f"{items[0]}（另有 {len(items) - 1} 项）"


def _validate_stored_arrangement_required_fields(
    arrangement: ManuscriptArrangement,
) -> None:
    """确认历史草稿前补做必填校验，防止绕过新版表单规则。"""
    planned = getattr(arrangement, "planned", None)
    source = planned.model_dump() if hasattr(planned, "model_dump") else (planned or {})
    if not any(source.get(metric_type) is not None for metric_type in METRIC_TYPES):
        raise ValueError(
            f"{arrangement.translator_name_snapshot}：工作量与结算至少需要填写一个计量数值"
        )
    final_milestone = next(
        (
            item
            for item in arrangement.milestones
            if item.milestone_type == "final"
        ),
        None,
    )
    if final_milestone is None or final_milestone.planned_at is None:
        raise ValueError(
            f"{arrangement.translator_name_snapshot}：必须填写全稿预定时间"
        )
    if not (arrangement.settlement_method or "").strip():
        raise ValueError(f"{arrangement.translator_name_snapshot}：必须填写译员结账方式")


def _effective_order_status_expression(sub_order_id_column):
    """按稿件安排的实际操作对象返回状态字段：子订单优先于母项目。"""
    return case(
        (sub_order_id_column.is_not(None), TranslationSubOrder.status),
        else_=TranslationProject.project_status,
    )


def _ensure_order_can_be_arranged(
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> None:
    """待确认订单只属于咨询阶段，不允许进入稿件安排流程。"""
    current_status = sub_order.status if sub_order else project.project_status
    if str(current_status or "").strip() in PENDING_ORDER_STATUSES:
        raise ValueError("待确认状态的订单不能进行稿件安排，请先将状态调整为已确认")


def _preferred_email(translator: Translator) -> Optional[str]:
    """优先使用邮箱 1，邮箱 1 为空时使用邮箱 2。"""
    for value in (translator.email1, translator.email2):
        normalized = (value or "").strip()
        if normalized:
            return normalized
    return None


def _default_subject(translator_name: str) -> str:
    return f"信实翻译派发稿件 -- {translator_name}"


def _default_body(
    translator_name: str,
    order_no: str,
    project_name: str,
    planned_delivery_at: Optional[datetime.datetime],
    *,
    translation_scope: Optional[str] = None,
    planned=None,
) -> str:
    delivery_text = (
        planned_delivery_at.strftime("%Y-%m-%d %H:%M")
        if planned_delivery_at
        else "待确认"
    )
    scope_text = (translation_scope or "").strip() or "以项目经理提供的稿件为准"
    word_text = _word_count_summary(planned)
    return (
        f"{translator_name}您好：\n\n"
        f"现安排您处理以下稿件：\n"
        f"派稿单号：{order_no}\n"
        f"项目名称：{project_name}\n"
        f"需翻译部分：{scope_text}\n"
        f"预定字数：{word_text}\n"
        f"全稿预定时间：{delivery_text}\n\n"
        "请以项目经理提供的稿件文件和最终要求为准。"
    )


def _arrangement_options(with_numbers: bool):
    """按页加载外派号，兼容尚未初始化编号表的只读环境。"""
    load_number = selectinload if with_numbers else noload
    return (
        joinedload(ManuscriptArrangement.milestones),
        joinedload(ManuscriptArrangement.selected_files),
        load_number(ManuscriptArrangement.number_record),
    )


def _number_match(with_numbers: bool, pattern: str):
    if not with_numbers:
        return false()
    return ManuscriptArrangement.number_record.has(
        keyword_ilike(ManuscriptDispatchNumber.dispatch_order_no, pattern)
    )


def _load_dispatch(
    db: Session,
    dispatch_id: UUID,
    *,
    lock: bool = False,
) -> Optional[ManuscriptDispatch]:
    if lock:
        # 编辑草稿会删除并重建明细。先锁批次，再读取当前明细，避免与确认发号并发。
        db.query(ManuscriptDispatch.id).filter(
            ManuscriptDispatch.id == dispatch_id
        ).with_for_update().first()
    dispatch = (
        db.query(ManuscriptDispatch)
        .options(
            joinedload(ManuscriptDispatch.arrangements).options(
                *_arrangement_options(numbers_ready(db))
            ),
        )
        .filter(ManuscriptDispatch.id == dispatch_id)
        .populate_existing()
        .first()
    )
    if dispatch is not None:
        attach_arrangement_matrices(db, list(dispatch.arrangements))
        _attach_reassignment_metadata(db, list(dispatch.arrangements))
    return dispatch


def _attach_reassignment_metadata(
    db: Session,
    arrangements: list[ManuscriptArrangement],
) -> None:
    """附加改派链两端的展示字段，不改变持久化模型。"""
    if not arrangements:
        return
    by_id = {item.id: item for item in arrangements}
    for item in arrangements:
        item.reassigned_from_translator_name = None
        item.reassigned_to_arrangement_id = None
        item.reassigned_to_translator_name = None
        item.reassigned_to_reason = None

    source_ids = {
        item.reassigned_from_arrangement_id
        for item in arrangements
        if item.reassigned_from_arrangement_id
    }
    missing_source_ids = source_ids.difference(by_id)
    if missing_source_ids:
        for source in (
            db.query(ManuscriptArrangement)
            .filter(ManuscriptArrangement.id.in_(missing_source_ids))
            .all()
        ):
            by_id[source.id] = source

    arrangement_ids = {item.id for item in arrangements}
    replacements = [
        item for item in arrangements if item.reassigned_from_arrangement_id
    ]
    missing_replacements = (
        db.query(ManuscriptArrangement)
        .filter(
            ManuscriptArrangement.reassigned_from_arrangement_id.in_(
                arrangement_ids
            )
        )
        .all()
    )
    replacements.extend(
        item
        for item in missing_replacements
        if item.id not in {row.id for row in replacements}
    )
    for replacement in replacements:
        source = by_id.get(replacement.reassigned_from_arrangement_id)
        if source is not None:
            source.reassigned_to_arrangement_id = replacement.id
            source.reassigned_to_translator_name = replacement.translator_name_snapshot
            source.reassigned_to_reason = replacement.reassignment_reason
        if replacement.id in arrangement_ids:
            origin = by_id.get(replacement.reassigned_from_arrangement_id)
            replacement.reassigned_from_translator_name = (
                origin.translator_name_snapshot if origin else None
            )


def _load_entity(
    db: Session,
    entity_type: str,
    translation_project_id: UUID,
    sub_order_id: Optional[UUID],
) -> tuple[TranslationProject, Optional[TranslationSubOrder]]:
    project = (
        db.query(TranslationProject)
        .filter(TranslationProject.id == translation_project_id)
        .first()
    )
    if not project:
        raise LookupError("项目不存在")

    sub_order = None
    if entity_type == "suborder":
        sub_order = (
            db.query(TranslationSubOrder)
            .filter(
                TranslationSubOrder.id == sub_order_id,
                TranslationSubOrder.parent_project_id == project.id,
            )
            .first()
        )
        if not sub_order:
            raise LookupError("子订单不存在或不属于所选项目")
    elif sub_order_id is not None:
        raise ValueError("母订单稿件安排不能提供子订单 ID")
    _ensure_order_can_be_arranged(project, sub_order)
    return project, sub_order


def _ensure_dispatch_granularity(
    db: Session,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> None:
    if sub_order is not None:
        return
    has_sub_orders = db.query(TranslationSubOrder.id).filter(
        TranslationSubOrder.parent_project_id == project.id
    ).first()
    if has_sub_orders:
        raise ValueError("该母订单已有子订单，请选择具体子订单进行稿件安排")


def list_dispatch_files(
    db: Session,
    project_id: UUID,
    *,
    relative_directory: str,
    limit: int,
    current_user: AppUser,
) -> dict:
    project = db.query(TranslationProject).filter(TranslationProject.id == project_id).first()
    if not project:
        raise LookupError("项目不存在")
    _ensure_can_manage_manuscript(db, project, None, current_user)
    dispatch_path = _get_project_dispatch_path(db, project.id)
    if not dispatch_path:
        raise ValueError("请先在笔译项目中填写派稿文路径")
    return list_manuscript_directory(
        dispatch_path, relative_directory, limit=limit,
    )


def _validate_selected_file_snapshots(
    arrangement: ManuscriptArrangement,
    dispatch_path: Optional[str],
    *,
    require_selection: bool = True,
) -> None:
    if arrangement.file_selection_mode != "selected":
        return
    if not arrangement.selected_files:
        if require_selection:
            raise ValueError(f"{arrangement.translator_name_snapshot} 尚未选择派稿文件")
        return
    if not dispatch_path:
        raise ValueError("请先填写母订单派稿文路径")
    for selected in arrangement.selected_files:
        file_path = resolve_selected_dispatch_file(
            Path(dispatch_path), selected.relative_path,
        )
        stat = file_path.stat()
        changed = (
            stat.st_size != selected.file_size
            or abs(stat.st_mtime - selected.modified_at.timestamp()) > 1
        )
        if changed:
            raise ValueError(f"派稿文件已发生变化，请重新选择并确认：{selected.relative_path}")


def _entity_values(
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
    *,
    dispatch_path: Optional[str] = None,
) -> dict:
    if sub_order:
        return {
            "order_no": sub_order.sub_order_no,
            "project_name": sub_order.sub_project_name or project.project_name,
            "language_pair": sub_order.language_pair or project.language_pair,
            "customer_requirement_special": getattr(
                project, "customer_requirement_special", None
            ),
            "dispatch_path": dispatch_path,
            "reference_file_path_one": project.reference_file_path_one,
            "customer_deadline_time": (
                sub_order.customer_deadline_time or project.customer_deadline_time
            ),
        }
    return {
        "order_no": project.order_no,
        "project_name": project.project_name,
        "language_pair": project.language_pair,
        "customer_requirement_special": getattr(
            project, "customer_requirement_special", None
        ),
        "dispatch_path": dispatch_path,
        "reference_file_path_one": project.reference_file_path_one,
        "customer_deadline_time": project.customer_deadline_time,
    }


def _entity_file_name(
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> Optional[str]:
    """返回稿件安排当前订单层级对应的文件名称。"""
    return sub_order.sub_project_name if sub_order else project.source_file_name


def _sync_entity_file_name(
    payload: ManuscriptDispatchCreate,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> None:
    """仅在新接口显式提交文件名称时回写订单，兼容未传字段的旧调用方。"""
    if "file_name" not in payload.model_fields_set:
        return
    from translation_file_name_rules import normalize_single_file_name
    file_name = normalize_single_file_name(payload.file_name)
    now = datetime.datetime.now()
    if sub_order:
        sub_order.sub_project_name = file_name
        sub_order.updated_at = now
    else:
        from translation_project_identity import sync_translation_file_name
        sync_translation_file_name(project, file_name)
        project.updated_at = now


def _get_project_file(db: Session, translation_project_id: UUID) -> Optional[ProjectFile]:
    """按项目外键取得项目详情中的唯一文件记录。"""
    return (
        db.query(ProjectFile)
        .filter(ProjectFile.translation_project_id == translation_project_id)
        .order_by(ProjectFile.created_at.asc(), ProjectFile.id.asc())
        .first()
    )


def _get_project_dispatch_path(db: Session, translation_project_id: UUID) -> Optional[str]:
    project_file = _get_project_file(db, translation_project_id)
    if not project_file:
        return None
    return (project_file.dispatch_path or "").strip() or None


_INTERNAL_MAIL_TEXT_LINE = re.compile(
    r"(?m)^[ \t]*(?:派稿文路径|参考文件路径一)[：:].*(?:\r?\n|$)"
)
_EMPTY_OPTIONAL_MILESTONE_TEXT_LINE = re.compile(
    r"(?m)^[ \t]*(?:译员交稿_预定时间(?:[2-9]|\d{2,})|译员交稿_?全稿预定时间)[：:]待确认[ \t]*(?:\r?\n|$)"
)
_INTERNAL_MAIL_HTML_BLOCK = re.compile(
    r"<(?P<tag>p|div)>\s*(?:派稿文路径|参考文件路径一)[：:].*?</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)
_EMPTY_OPTIONAL_MILESTONE_HTML_BLOCK = re.compile(
    r"<(?P<tag>p|div)>\s*(?:译员交稿_预定时间(?:[2-9]|\d{2,})|译员交稿_?全稿预定时间)[：:]待确认\s*</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)


def _strip_internal_mail_text(body: str) -> str:
    """移除仅供内部跟进的信息，以及历史模板生成的空阶段节点。"""
    cleaned = _INTERNAL_MAIL_TEXT_LINE.sub("", body or "")
    return _EMPTY_OPTIONAL_MILESTONE_TEXT_LINE.sub("", cleaned).strip()


def _strip_internal_mail_html(body_html: Optional[str]) -> Optional[str]:
    if not body_html:
        return body_html
    cleaned = _INTERNAL_MAIL_HTML_BLOCK.sub("", body_html)
    return _EMPTY_OPTIONAL_MILESTONE_HTML_BLOCK.sub("", cleaned)


_MAIL_LABEL = r"(?P<label>(?:派稿|外派)(?:订单号|单号)|订单号)"
_MAIL_VALUE = r"(?P<value>RC[0-9]{6,}-TP[0-9]{6}-[0-9]{2,}|TP-(?:20)?[0-9]{6}-[0-9]+(?:\.[0-9]+)*|确认后自动生成|发送时自动补录)"
_MAIL_ORDER_LINE = re.compile(r"(?m)^[ \t]*" + _MAIL_LABEL + r"[ \t]*[：:][ \t]*" + _MAIL_VALUE + r"[ \t]*\r?$")
_MAIL_INLINE = r"(?:[ \t]|&nbsp;|\xa0|</?(?:b|i|u|strong|em|span|font)\b[^>\n]*>)*"
_MAIL_ORDER_HTML = re.compile(
    r"(?m)(?:^|<(?:p|div|br)\b[^>\n]*>)" + _MAIL_INLINE + _MAIL_LABEL + _MAIL_INLINE
    + r"[：:]" + _MAIL_INLINE + _MAIL_VALUE + _MAIL_INLINE + r"(?=\r?$|</?(?:p|div|br)\b)",
    re.IGNORECASE,
)


def _mail_field_html(label: str) -> re.Pattern:
    return re.compile(
        r"(?m)(?:^|<(?:p|div|br)\b[^>\n]*>)" + _MAIL_INLINE + label + _MAIL_INLINE
        + "[：:]" + _MAIL_INLINE + r"(?P<value>[^<\n]+)(?=" + _MAIL_INLINE + r"(?:\r?$|</?(?:p|div|br)\b))",
        re.IGNORECASE,
    )


_MAIL_PROJECT_HTML = _mail_field_html("项目名称")
_MAIL_LANGUAGE_HTML = _mail_field_html("(?:语种|翻译方向|语种方向)")
_LEGACY_MAIL_HEADER = re.compile(r"(?:[^\r\n]{0,120}您好[：:！!，,]?\s*)?(?:现安排您处理以下稿件[：:])?")


def _numbered_mail_body(
    body: str, number: str, *, order_no: Optional[str] = None, html: bool = False,
    former_order_no: Optional[str] = None,
) -> str:
    """仅修改一处派稿字段。旧模板借用的 TP 号须匹配本条派稿快照及模板位置。"""
    value = escape(number) if html else number
    candidate = None
    for match in (_MAIL_ORDER_HTML if html else _MAIL_ORDER_LINE).finditer(body):
        old = match["value"]
        if old.upper().startswith("TP-") and old not in (order_no, former_order_no):
            continue
        if match["label"] != "订单号":
            candidate = match
            break
        if candidate is None:
            prefix = body[:match.start()]
            if html:
                prefix = re.sub(r"<[^>]*>", " ", prefix).replace("&nbsp;", " ")
            if _LEGACY_MAIL_HEADER.fullmatch(prefix.strip()):
                candidate = match
    if candidate:
        return body[:candidate.start("value")] + value + body[candidate.end("value"):]
    # 自定义正文缺少可确认的编号字段时单独补一行，不动客户订单、历史引用、文件名等。
    return (f"<p>派稿单号：{value}</p>" if html else f"派稿单号：{value}\n") + body


def _assign_numbers(
    db: Session,
    lines: list[ManuscriptArrangement],
    actor_id: UUID,
    assigned_at: Optional[datetime.datetime],
) -> None:
    ensure_dispatch_numbers(db, lines, actor_id=actor_id, assigned_at=assigned_at)
    for line in lines:
        if line.email_body:
            line.email_body = _numbered_mail_body(line.email_body, line.dispatch_order_no, order_no=line.order_no_snapshot)


def _mail_preview_values(
    db: Session,
    arrangement: ManuscriptArrangement,
    *,
    dispatch_languages: Optional[dict[str, str]] = None,
) -> dict:
    """生成邮件预览；实际发送前也调用这里，保证预览与投递内容一致。"""
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    entity_values = _entity_values(
        project,
        sub_order,
        dispatch_path=_get_project_dispatch_path(db, project.id),
    )
    translator = (
        db.query(Translator)
        .filter(Translator.id == arrangement.translator_id)
        .first()
    )
    if not translator:
        raise LookupError("译员不存在")

    milestone_lines = []
    for milestone in sorted(
        arrangement.milestones,
        key=lambda item: item.sequence_no,
    ):
        if not milestone.planned_at:
            continue
        label = (
            "译员交稿全稿预定时间"
            if milestone.milestone_type == "final"
            else milestone.name
        )
        milestone_lines.append(
            f"{label}：{milestone.planned_at.strftime('%Y-%m-%d %H:%M')}"
        )

    dispatch_path = (entity_values["dispatch_path"] or "").strip()
    reference_path = (entity_values["reference_file_path_one"] or "").strip()
    scope_text = (arrangement.translation_scope or "").strip() or "以项目经理提供的稿件为准"
    word_text = _word_count_summary(getattr(arrangement, "planned", None))
    customer_requirement_special = (
        entity_values["customer_requirement_special"] or ""
    ).strip()
    dispatch_order_no = getattr(arrangement, "dispatch_order_no", None)
    previous_no = getattr(getattr(arrangement, "number_record", None), "previous_order_no", None)
    dispatch_name = former_suborder_file_name(arrangement, project.order_no, previous_no)
    if dispatch_languages is None:
        dispatch_languages = former_suborder_languages(db, [
            (arrangement, project.order_no, previous_no, dispatch_order_no),
        ])
    dispatch_language = dispatch_languages.get(dispatch_order_no)
    saved_html = _strip_internal_mail_html(getattr(arrangement, "email_body_html", None))
    if saved_html and (dispatch_name or dispatch_language):
        # 历史富文本优先于纯文本模板。只替换独立字段中的母单值，保留自定义正文和已投递的原件。
        for pattern, original, replacement in (
            (_MAIL_PROJECT_HTML, (project.project_name, project.source_file_name), dispatch_name),
            (_MAIL_LANGUAGE_HTML, (entity_values["language_pair"], "待确认"), dispatch_language),
        ):
            field = pattern.search(saved_html)
            if replacement and field and unescape(field["value"]).strip() in original:
                saved_html = saved_html[:field.start("value")] + escape(replacement) + saved_html[field.end("value"):]
    if saved_html and dispatch_order_no:
        # 仅在预览副本识别原派稿的子单号，已投递的邮件正文保持原样。
        saved_html = _numbered_mail_body(
            saved_html, dispatch_order_no, order_no=arrangement.order_no_snapshot, html=True,
            former_order_no=previous_no if dispatch_name else None,
        )
    detail_lines = [
        f"派稿单号：{dispatch_order_no or '发送时自动补录'}",
        f"项目名称：{dispatch_name or entity_values['project_name']}",
        f"语种：{dispatch_language or entity_values['language_pair'] or '待确认'}",
        f"需翻译部分：{scope_text}",
        f"预定译员结算字数：{word_text}",
        *(
            [f"客户特殊要求：{customer_requirement_special}"]
            if customer_requirement_special
            else []
        ),
        *milestone_lines,
    ]
    detail_text = "\n".join(detail_lines)
    body = (
        f"{translator.translator_name}您好：\n\n"
        "现安排您处理以下稿件：\n"
        f"{detail_text}\n\n"
        "请以项目经理提供的稿件文件和最终要求为准。"
    )
    return {
        "arrangement_id": arrangement.id,
        "dispatch_order_no": dispatch_order_no,
        "recipient_email": _preferred_email(translator),
        "subject": _default_subject(translator.translator_name),
        "body": body,
        "body_html": saved_html,
        "dispatch_path": dispatch_path or None,
        "reference_file_path_one": reference_path or None,
    }


def update_dispatch_mail_paths(
    db: Session,
    dispatch_id: UUID,
    payload: ManuscriptMailPathsUpdate,
    current_user: AppUser,
) -> Optional[dict]:
    """从稿件安排页更新项目详情中的派稿及参考文件路径。"""
    dispatch = _load_dispatch(db, dispatch_id)
    if not dispatch:
        return None
    if dispatch.status == "cancelled":
        raise ValueError("已取消的派稿批次不能修改发送路径")

    project, sub_order = _load_entity(
        db,
        dispatch.entity_type,
        dispatch.translation_project_id,
        dispatch.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    project_file = _get_project_file(db, project.id)
    if not project_file:
        # 项目文件实际按“每个项目一组路径”维护。首次从稿件安排填写时，
        # 直接创建路径组，避免要求用户先跳转项目详情做一次空壳初始化。
        project_file = ProjectFile(
            translation_project_id=project.id,
            file_name=(project.order_no or project.project_name or "项目文件").strip(),
            # 兼容 project_file 的历史非空约束；原文路径仍可稍后在项目详情补充。
            storage_path="",
            uploaded_by=current_user.id,
        )
        db.add(project_file)

    project_file.dispatch_path = (payload.dispatch_path or "").strip() or None
    project.reference_file_path_one = (
        (payload.reference_file_path_one or "").strip() or None
    )
    project.updated_at = datetime.datetime.now()
    db.commit()
    db.refresh(project_file)
    return {
        "translation_project_id": project.id,
        "project_file_id": project_file.id,
        "dispatch_path": project_file.dispatch_path,
        "reference_file_path_one": project.reference_file_path_one,
    }


def get_arrangement_mail_preview(
    db: Session,
    arrangement_id: UUID,
) -> Optional[dict]:
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return None
    if arrangement.status == "draft":
        raise ValueError("确认安排后才能生成邮件预览")
    if arrangement.status == "cancelled":
        raise ValueError("已取消的译员明细不能生成邮件预览")
    preview = _mail_preview_values(db, arrangement)
    images = bound_images(db, "manuscript_arrangement", arrangement.id)
    preview["body_html"] = previewable_body_html(preview["body_html"]) or plain_text_to_html(preview["body"])
    preview["inline_images"] = [serialize_inline_image(item) for item in images]
    return preview


def _final_delivery_at(
    milestones: list,
) -> Optional[datetime.datetime]:
    final = next(
        (item for item in milestones if item.milestone_type == "final"),
        None,
    )
    return final.planned_at if final else None


def _validate_deadline_warning(
    assignment: ManuscriptAssignmentInput,
    customer_deadline_time: Optional[datetime.datetime],
) -> bool:
    """返回是否超过客户交稿时间；该规则只用于提示，不阻止保存。"""
    if not customer_deadline_time:
        return False
    final_at = _final_delivery_at(assignment.milestones)
    return bool(final_at and final_at > customer_deadline_time)


def _apply_milestones(
    arrangement: ManuscriptArrangement,
    assignment: ManuscriptAssignmentInput,
) -> None:
    arrangement.milestones.clear()
    for item in sorted(assignment.milestones, key=lambda row: row.sequence_no):
        arrangement.milestones.append(
            ManuscriptDeliveryMilestone(
                milestone_type=item.milestone_type,
                name=item.name.strip(),
                sequence_no=item.sequence_no,
                planned_at=item.planned_at,
            )
        )
    arrangement.planned_delivery_at = _final_delivery_at(assignment.milestones)


def _build_selected_file_snapshots(
    root: str,
    selected_files: list[ManuscriptSelectedFileInput],
) -> list[dict]:
    """校验文件并生成当前共享目录中的派稿文件快照。"""
    seen_paths = set()
    snapshots = []
    for selected in selected_files:
        if selected.relative_path in seen_paths:
            raise ValueError("同一译员不能重复选择同一个派稿文件")
        seen_paths.add(selected.relative_path)
        file_path = resolve_selected_dispatch_file(Path(root), selected.relative_path)
        stat = file_path.stat()
        snapshots.append({
            "relative_path": selected.relative_path,
            "file_name": file_path.name,
            "file_size": stat.st_size,
            "modified_at": datetime.datetime.fromtimestamp(stat.st_mtime),
        })

    return snapshots


def _create_arrangement_line(
    db: Session,
    dispatch: ManuscriptDispatch,
    assignment: ManuscriptAssignmentInput,
    current_user: AppUser,
    entity_values: dict,
) -> ManuscriptArrangement:
    translator = (
        db.query(Translator)
        .filter(Translator.id == assignment.translator_id)
        .first()
    )
    if not translator:
        raise LookupError("译员不存在")
    if translator.status == "inactive":
        raise ValueError("已停用的译员不能安排稿件")
    from resource_service import translator_has_capability
    if not translator_has_capability(db, assignment.translator_id, "written_translation"):
        raise ValueError("所选人员已停用或不具备有效的笔译能力")

    final_delivery_at = _final_delivery_at(assignment.milestones)
    email_subject = (assignment.email_subject or "").strip() or _default_subject(
        translator.translator_name
    )
    email_body = (assignment.email_body or "").strip() or _default_body(
        translator.translator_name,
        "确认后自动生成",
        entity_values["project_name"],
        final_delivery_at,
        translation_scope=assignment.translation_scope,
        planned=assignment.planned,
    )
    arrangement = ManuscriptArrangement(
        entity_type=dispatch.entity_type,
        translation_project_id=dispatch.translation_project_id,
        sub_order_id=dispatch.sub_order_id,
        translator_id=translator.id,
        order_no_snapshot=entity_values["order_no"],
        project_name_snapshot=entity_values["project_name"],
        translator_name_snapshot=translator.translator_name,
        cooperation_type_snapshot=translator.cooperation_type,
        recipient_email=_preferred_email(translator),
        translation_scope=(assignment.translation_scope or "").strip() or None,
        settlement_method=_normalize_settlement_method(
            assignment.settlement_method,
            assignment.custom_settlement_method,
        ),
        custom_settlement_method=None,
        translator_pricing_method=(
            assignment.translator_pricing_method or ""
        ).strip() or None,
        translator_unit_price=assignment.translator_unit_price,
        translator_total_price=assignment.translator_total_price,
        file_selection_mode=assignment.file_selection_mode,
        manuscript_source_path=entity_values["dispatch_path"],
        email_subject=email_subject,
        email_body=email_body,
        remarks=assignment.remarks,
        status="draft",
        created_by=current_user.id,
        created_by_name=current_user.full_name or current_user.username,
    )
    _apply_milestones(arrangement, assignment)
    root = entity_values.get("dispatch_path")
    if assignment.file_selection_mode == "selected" and assignment.selected_files:
        if not root:
            raise ValueError("请先填写母订单派稿文路径后再选择派稿文件")
        arrangement.selected_files.extend(
            ManuscriptArrangementFile(**snapshot)
            for snapshot in _build_selected_file_snapshots(
                root, assignment.selected_files
            )
        )
    return arrangement


def _get_active_manuscript_projects(
    db: Session,
    *,
    limit: int,
    current_user: AppUser,
    keyword: Optional[str] = None,
    field_filters: Optional[dict] = None,
) -> dict:
    """查询稿件安排页所需的进行中母订单和子订单。"""
    child_sub_order = aliased(TranslationSubOrder)
    deadline = func.coalesce(
        TranslationSubOrder.customer_deadline_time,
        TranslationProject.customer_deadline_time,
    )
    # 与笔译项目列表保持一致：优先按订单号中的日期、母单流水号展示新项目。
    # 子订单沿用母订单日期和流水号，再按完整订单号倒序排列。
    effective_order_no = func.coalesce(
        TranslationSubOrder.sub_order_no,
        TranslationProject.order_no,
    )
    order_date_part = func.substring(
        effective_order_no,
        r"^TP-([0-9]{6}|[0-9]{8})-",
    )
    normalized_order_date = case(
        (func.length(order_date_part) == 6, func.concat("20", order_date_part)),
        else_=order_date_part,
    )
    order_date_key = case(
        (order_date_part.isnot(None), normalized_order_date),
        else_=func.to_char(WorkflowInstance.updated_at, "YYYYMMDD"),
    )
    order_sequence = case(
        (
            order_date_part.isnot(None),
            cast(
                func.substring(
                    effective_order_no,
                    r"^TP-[0-9]{6,8}-([0-9]+)",
                ),
                Integer,
            ),
        ),
        else_=None,
    )
    query = (
        db.query(
            WorkflowInstance,
            TranslationProject,
            TranslationSubOrder,
            Client.client_short_name,
            AppUser.full_name,
            AppUser.username,
        )
        .options(joinedload(WorkflowInstance.current_assignee))
        .outerjoin(
            TranslationSubOrder,
            WorkflowInstance.sub_order_id == TranslationSubOrder.id,
        )
        .join(
            TranslationProject,
            or_(
                WorkflowInstance.translation_project_id == TranslationProject.id,
                TranslationSubOrder.parent_project_id == TranslationProject.id,
            ),
        )
        .outerjoin(Client, TranslationProject.client_id == Client.id)
        .outerjoin(AppUser, WorkflowInstance.current_assignee_id == AppUser.id)
        .filter(WorkflowInstance.current_stage_key != "completed")
        .filter(
            func.coalesce(WorkflowInstance.project_status, "").notin_(
                ["completed", "terminated", "cancelled"]
            )
        )
        .filter(
            func.coalesce(TranslationProject.project_status, "").notin_(
                ["completed", "terminated", "cancelled", "partially_cancelled"]
            )
        )
        .filter(
            func.coalesce(
                _effective_order_status_expression(WorkflowInstance.sub_order_id),
                "",
            ).notin_(PENDING_ORDER_STATUSES)
        )
        .filter(
            or_(
                WorkflowInstance.sub_order_id.is_not(None),
                ~db.query(child_sub_order.id).filter(
                    child_sub_order.parent_project_id == TranslationProject.id
                ).exists(),
            )
        )
    )

    if keyword:
        pattern = f"%{keyword.strip()}%"
        with_numbers = numbers_ready(db)
        query = query.filter(
            keyword_or(lambda _search_part: or_(
                keyword_ilike(TranslationProject.order_no, _search_part),
                db.query(ManuscriptArrangement.id).filter(
                    ManuscriptArrangement.translation_project_id == TranslationProject.id,
                    ManuscriptArrangement.sub_order_id.is_not_distinct_from(WorkflowInstance.sub_order_id),
                    _number_match(with_numbers, _search_part),
                ).exists(),
                keyword_ilike(TranslationProject.project_name, _search_part),
                keyword_ilike(TranslationProject.source_file_name, _search_part),
                keyword_ilike(TranslationSubOrder.sub_order_no, _search_part),
                keyword_ilike(TranslationSubOrder.sub_project_name, _search_part),
                keyword_ilike(Client.client_short_name, _search_part),
                keyword_ilike(AppUser.full_name, _search_part),
                keyword_ilike(AppUser.username, _search_part),
            ), pattern)
        )

    field_filters = field_filters or {}
    for field, descriptor in field_filters.items():
        if descriptor.get("op") == "is_empty":
            if field == "project_assistant_id":
                query = query.filter(~db.query(ProjectRoleAssignment.id).filter(
                    ProjectRoleAssignment.translation_project_id == TranslationProject.id,
                    ProjectRoleAssignment.role_code == "project_assistant", ProjectRoleAssignment.assignee_id.is_not(None),
                ).exists())
            elif field == "project_summary":
                query = query.filter(*(blank_condition(column) for column in (TranslationProject.project_name, TranslationSubOrder.sub_project_name, Client.client_short_name)))
            else:
                columns = {
                    "order_no": (effective_order_no, "string"),
                    "language_pair": (func.coalesce(TranslationSubOrder.language_pair, TranslationProject.language_pair), "string"),
                    "customer_deadline_time": (deadline, "datetime"),
                    "project_status": (func.coalesce(TranslationSubOrder.status, TranslationProject.project_status), "string"),
                }
                query = query.filter(blank_condition(*columns[field]))
            continue
        if field == "order_no":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(keyword_ilike(effective_order_no, f"%{value}%"))
        elif field == "project_summary":
            value = str(descriptor.get("value") or "").strip()
            if value:
                pattern = f"%{value}%"
                query = query.filter(keyword_or(lambda _search_part: or_(
                    keyword_ilike(TranslationProject.project_name, _search_part),
                    keyword_ilike(TranslationSubOrder.sub_project_name, _search_part),
                    keyword_ilike(Client.client_short_name, _search_part),
                ), pattern))
        elif field == "project_assistant_id":
            values = [UUID(str(value)) for value in descriptor.get("value") or []]
            if values:
                query = query.filter(db.query(ProjectRoleAssignment.id).filter(
                    ProjectRoleAssignment.translation_project_id == TranslationProject.id,
                    ProjectRoleAssignment.role_code == "project_assistant",
                    ProjectRoleAssignment.assignee_id.in_(values),
                ).exists())
        elif field == "language_pair":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(keyword_ilike(func.coalesce(
                    TranslationSubOrder.language_pair,
                    TranslationProject.language_pair,
                    "",
                ), f"%{value}%"))
        elif field == "customer_deadline_time":
            start_value = descriptor.get("from")
            end_value = descriptor.get("to")
            if start_value:
                query = query.filter(deadline >= datetime.datetime.combine(
                    datetime.date.fromisoformat(str(start_value)), datetime.time.min,
                ))
            if end_value:
                query = query.filter(deadline < datetime.datetime.combine(
                    datetime.date.fromisoformat(str(end_value)) + datetime.timedelta(days=1),
                    datetime.time.min,
                ))
        elif field == "project_status":
            values = [str(value) for value in descriptor.get("value") or []]
            if values:
                query = query.filter(func.coalesce(
                    TranslationSubOrder.status,
                    TranslationProject.project_status,
                    "",
                ).in_(values))

    now = business_now()
    due_soon = now + datetime.timedelta(hours=24)
    total = query.count()
    overdue_total = query.filter(deadline.is_not(None), deadline < now).count()
    due_soon_total = query.filter(
        deadline.is_not(None),
        deadline >= now,
        deadline <= due_soon,
    ).count()
    rows = (
        query.order_by(
            order_date_key.desc(),
            order_sequence.desc().nullslast(),
            effective_order_no.desc(),
            WorkflowInstance.updated_at.desc(),
            WorkflowInstance.id.desc(),
        )
        .limit(limit)
        .all()
    )

    project_ids = {project.id for _, project, *_ in rows}
    project_assistant_by_project_id = {}
    if project_ids:
        project_assistant_by_project_id = {
            assignment.translation_project_id: assignment
            for assignment in (
                db.query(ProjectRoleAssignment)
                .options(joinedload(ProjectRoleAssignment.assignee))
                .filter(
                    ProjectRoleAssignment.translation_project_id.in_(project_ids),
                    ProjectRoleAssignment.role_code == "project_assistant",
                )
                .all()
            )
        }
    actor_state = _project_assistant_actor_state(db, current_user)
    project_file_by_project_id = {}
    if project_ids:
        project_files = (
            db.query(ProjectFile)
            .filter(ProjectFile.translation_project_id.in_(project_ids))
            .order_by(ProjectFile.created_at.asc(), ProjectFile.id.asc())
            .all()
        )
        for project_file in project_files:
            project_file_by_project_id.setdefault(
                project_file.translation_project_id,
                project_file,
            )

    from word_count_service import attach_entity_matrices
    attach_entity_matrices(db, [project for _, project, *_ in rows])
    items = []
    for workflow, project, sub_order, client_short_name, full_name, username in rows:
        is_sub_order = workflow.sub_order_id is not None
        project_file = project_file_by_project_id.get(project.id)
        responsibility = _project_assistant_responsibility_summary(
            current_user,
            fixed_assignment=project_assistant_by_project_id.get(project.id),
            workflow=workflow,
            actor_state=actor_state,
        )
        items.append(
            {
                "workflow_instance_id": workflow.id,
                "entity_type": "suborder" if is_sub_order else "project",
                "translation_project_id": project.id,
                "sub_order_id": sub_order.id if is_sub_order and sub_order else None,
                "order_no": (
                    sub_order.sub_order_no
                    if is_sub_order and sub_order
                    else project.order_no
                ),
                "project_name": project.project_name,
                "sub_project_name": (
                    sub_order.sub_project_name
                    if is_sub_order and sub_order
                    else None
                ),
                "file_name": _entity_file_name(project, sub_order if is_sub_order else None),
                "client_short_name": client_short_name,
                "current_stage_key": workflow.current_stage_key,
                "current_assignee_id": workflow.current_assignee_id,
                "current_assignee_name": full_name or username,
                "group_assign_role": workflow.group_assign_role,
                **responsibility,
                "project_manager_id": project.project_manager_id,
                "project_manager_name": project.project_manager_name,
                "project_status": workflow.project_status,
                "customer_deadline_time": (
                    sub_order.customer_deadline_time
                    if is_sub_order and sub_order
                    else project.customer_deadline_time
                ),
                "language_pair": (
                    sub_order.language_pair or project.language_pair
                    if is_sub_order and sub_order
                    else project.language_pair
                ),
                "file_type_secondary": (
                    sub_order.file_type_secondary or project.file_type_secondary
                    if is_sub_order and sub_order
                    else project.file_type_secondary
                ),
                "priority": (
                    sub_order.priority or project.priority
                    if is_sub_order and sub_order
                    else project.priority
                ),
                "word_count_matrix": (sub_order if is_sub_order and sub_order else project).word_count_matrix,
                "dispatch_path": project_file.dispatch_path if project_file else None,
                "network_file_path": (
                    sub_order.network_file_path or project.network_file_path
                    if is_sub_order and sub_order
                    else project.network_file_path
                ),
                "reference_file_path_one": project.reference_file_path_one,
                "updated_at": workflow.updated_at,
            }
        )

    return {
        "items": items,
        "total": total,
        "overdue_total": overdue_total,
        "due_soon_total": due_soon_total,
    }


def get_arrangement_context(
    db: Session,
    *,
    current_user: AppUser,
    keyword: Optional[str] = None,
    project_limit: int = 100,
    project_field_filters: Optional[dict] = None,
) -> dict:
    active_projects = _get_active_manuscript_projects(
        db,
        limit=project_limit,
        current_user=current_user,
        keyword=keyword,
        field_filters=project_field_filters,
    )
    project_ids = {
        item["translation_project_id"]
        for item in active_projects["items"]
    }
    sub_order_ids = {
        item["sub_order_id"]
        for item in active_projects["items"]
        if item["entity_type"] == "suborder" and item["sub_order_id"]
    }
    project_status_map = {
        row.id: row.project_status
        for row in (
            db.query(TranslationProject.id, TranslationProject.project_status)
            .filter(TranslationProject.id.in_(project_ids))
            .all()
            if project_ids
            else []
        )
    }
    sub_order_status_map = {
        row.id: row.status
        for row in (
            db.query(TranslationSubOrder.id, TranslationSubOrder.status)
            .filter(TranslationSubOrder.id.in_(sub_order_ids))
            .all()
            if sub_order_ids
            else []
        )
    }
    for item in active_projects["items"]:
        item["project_status"] = (
            sub_order_status_map.get(item["sub_order_id"])
            if item["entity_type"] == "suborder"
            else project_status_map.get(item["translation_project_id"])
        )

    from resource_models import ResourceCapability
    translators = (
        db.query(Translator)
        .join(ResourceCapability, ResourceCapability.person_id == Translator.resource_person_id)
        .filter(
            ResourceCapability.capability_type == "written_translation",
            ResourceCapability.status == "active",
        )
        .filter(or_(Translator.status != "inactive", Translator.status.is_(None)))
        .order_by(
            Translator.default_priority.asc().nullslast(),
            Translator.translator_name.asc(),
        )
        .all()
    )
    return {
        "active_projects": active_projects,
        "translators": [_serialize_manuscript_translator(row) for row in translators],
    }


def _attach_dispatch_responsibilities(
    db: Session,
    dispatches: list[ManuscriptDispatch],
    current_user: AppUser,
) -> None:
    """批量附加当前项目助理及当前用户操作权限，避免记录列表逐行查询。"""
    if not dispatches:
        return
    project_ids = {dispatch.translation_project_id for dispatch in dispatches}
    sub_order_ids = {
        dispatch.sub_order_id for dispatch in dispatches if dispatch.sub_order_id
    }
    project_by_id = {
        project.id: project
        for project in (
            db.query(TranslationProject)
            .filter(TranslationProject.id.in_(project_ids))
            .all()
        )
    }
    sub_order_by_id = {
        sub_order.id: sub_order
        for sub_order in (
            db.query(TranslationSubOrder)
            .filter(TranslationSubOrder.id.in_(sub_order_ids))
            .all()
        )
    } if sub_order_ids else {}
    assignment_by_project_id = {
        assignment.translation_project_id: assignment
        for assignment in (
            db.query(ProjectRoleAssignment)
            .options(joinedload(ProjectRoleAssignment.assignee))
            .filter(
                ProjectRoleAssignment.translation_project_id.in_(project_ids),
                ProjectRoleAssignment.role_code == "project_assistant",
            )
            .all()
        )
    }
    workflow_filter = and_(
        WorkflowInstance.translation_project_id.in_(project_ids),
        WorkflowInstance.sub_order_id.is_(None),
    )
    if sub_order_ids:
        workflow_filter = or_(
            workflow_filter,
            WorkflowInstance.sub_order_id.in_(sub_order_ids),
        )
    workflows = (
        db.query(WorkflowInstance)
        .options(joinedload(WorkflowInstance.current_assignee))
        .filter(workflow_filter)
        .all()
    )
    workflow_by_project_id = {
        workflow.translation_project_id: workflow
        for workflow in workflows
        if workflow.translation_project_id and not workflow.sub_order_id
    }
    workflow_by_sub_order_id = {
        workflow.sub_order_id: workflow
        for workflow in workflows
        if workflow.sub_order_id
    }
    actor_state = _project_assistant_actor_state(db, current_user)
    for dispatch in dispatches:
        project = project_by_id.get(dispatch.translation_project_id)
        sub_order = sub_order_by_id.get(dispatch.sub_order_id)
        dispatch.file_name = (
            _entity_file_name(project, sub_order)
            if project else None
        )
        workflow = (
            workflow_by_sub_order_id.get(dispatch.sub_order_id)
            if dispatch.sub_order_id else
            workflow_by_project_id.get(dispatch.translation_project_id)
        )
        responsibility = _project_assistant_responsibility_summary(
            current_user,
            fixed_assignment=assignment_by_project_id.get(
                dispatch.translation_project_id
            ),
            workflow=workflow,
            actor_state=actor_state,
        )
        for field in (
            "project_assistant_id",
            "project_assistant_name",
            "project_assistant_assignment_type",
            "can_manage_manuscript",
            "manuscript_access_reason",
        ):
            setattr(dispatch, field, responsibility[field])


def _load_dispatch_for_actor(
    db: Session,
    dispatch_id: UUID,
    current_user: AppUser,
) -> Optional[ManuscriptDispatch]:
    dispatch = _load_dispatch(db, dispatch_id)
    if dispatch:
        _attach_dispatch_responsibilities(db, [dispatch], current_user)
    return dispatch


def _dispatch_list_query(
    db: Session,
    *,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    field_filters: Optional[dict] = None,
) -> list[ManuscriptDispatch]:
    with_numbers = numbers_ready(db)
    query = (
        db.query(ManuscriptDispatch)
        .options(
            joinedload(ManuscriptDispatch.arrangements).options(
                *_arrangement_options(with_numbers)
            ),
        )
        .join(
            TranslationProject,
            ManuscriptDispatch.translation_project_id == TranslationProject.id,
        )
        .outerjoin(
            TranslationSubOrder,
            ManuscriptDispatch.sub_order_id == TranslationSubOrder.id,
        )
        .filter(
            func.coalesce(
                _effective_order_status_expression(ManuscriptDispatch.sub_order_id),
                "",
            ).notin_(PENDING_ORDER_STATUSES)
        )
    )
    if status:
        query = query.filter(ManuscriptDispatch.status == status)
    from search_matching import search_terms
    for _search_term in search_terms(keyword):
        pattern = f"%{_search_term}%"
        matching_dispatch_ids = (
            db.query(ManuscriptArrangement.dispatch_id)
            .filter(
                keyword_or(lambda _search_part: or_(
                    keyword_ilike(ManuscriptArrangement.translator_name_snapshot, _search_part),
                    keyword_ilike(ManuscriptArrangement.recipient_email, _search_part),
                    _number_match(with_numbers, _search_part),
                ), pattern)
            )
        )
        query = query.filter(
            or_(
                keyword_ilike(ManuscriptDispatch.order_no_snapshot, pattern),
                keyword_ilike(ManuscriptDispatch.project_name_snapshot, pattern),
                ManuscriptDispatch.id.in_(matching_dispatch_ids),
            )
        )
    field_filters = field_filters or {}
    for field, descriptor in field_filters.items():
        if field == "dispatch_order_no":
            if descriptor.get("op") == "is_empty":
                if with_numbers:
                    query = query.filter(~ManuscriptDispatch.arrangements.any(
                        ManuscriptArrangement.number_record.has()
                    ))
            else:
                value = str(descriptor.get("value") or "").strip()
                if value:
                    query = query.filter(ManuscriptDispatch.arrangements.any(
                        _number_match(with_numbers, f"%{value}%")
                    ))
            continue
        if descriptor.get("op") == "is_empty":
            if field in {"translator_name", "delivery_status", "completion_status", "completion_remarks"}:
                columns = {"translator_name": ManuscriptArrangement.translator_name_snapshot,
                           "delivery_status": ManuscriptArrangement.status,
                           "completion_status": ManuscriptArrangement.completion_remarks,
                           "completion_remarks": ManuscriptArrangement.completion_remarks}
                query = query.filter(~ManuscriptDispatch.arrangements.any(~blank_condition(columns[field])))
            else:
                columns = {"order_no": (ManuscriptDispatch.order_no_snapshot, "string"),
                           "project_name": (ManuscriptDispatch.project_name_snapshot, "string"),
                           "status": (ManuscriptDispatch.status, "string"),
                           "created_by": (ManuscriptDispatch.created_by, "uuid"),
                           "created_at": (ManuscriptDispatch.created_at, "datetime")}
                query = query.filter(blank_condition(*columns[field]))
            continue
        if field == "order_no":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(keyword_ilike(ManuscriptDispatch.order_no_snapshot, f"%{value}%"))
        elif field == "project_name":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(keyword_ilike(ManuscriptDispatch.project_name_snapshot, f"%{value}%"))
        elif field == "translator_name":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(ManuscriptDispatch.arrangements.any(
                    keyword_ilike(ManuscriptArrangement.translator_name_snapshot, f"%{value}%")
                ))
        elif field == "status":
            values = [str(value) for value in descriptor.get("value") or []]
            if values:
                query = query.filter(ManuscriptDispatch.status.in_(values))
        elif field == "delivery_status":
            values = [str(value) for value in descriptor.get("value") or []]
            if values:
                query = query.filter(ManuscriptDispatch.arrangements.any(
                    ManuscriptArrangement.status.in_(values)
                ))
        elif field == "completion_status":
            values = {str(value) for value in descriptor.get("value") or []}
            if values and values != {"completed", "pending"}:
                completed = func.length(func.trim(func.coalesce(
                    ManuscriptArrangement.completion_remarks, "",
                ))) > 0
                condition = completed if "completed" in values else ~completed
                query = query.filter(ManuscriptDispatch.arrangements.any(condition))
        elif field == "completion_remarks":
            value = str(descriptor.get("value") or "").strip()
            if value:
                query = query.filter(ManuscriptDispatch.arrangements.any(
                    keyword_ilike(ManuscriptArrangement.completion_remarks, f"%{value}%")
                ))
        elif field == "created_by":
            values = [UUID(str(value)) for value in descriptor.get("value") or []]
            if values:
                query = query.filter(ManuscriptDispatch.created_by.in_(values))
        elif field == "created_at":
            start_value = descriptor.get("from")
            end_value = descriptor.get("to")
            if start_value:
                query = query.filter(ManuscriptDispatch.created_at >= datetime.datetime.combine(
                    datetime.date.fromisoformat(str(start_value)), datetime.time.min,
                ))
            if end_value:
                query = query.filter(ManuscriptDispatch.created_at < datetime.datetime.combine(
                    datetime.date.fromisoformat(str(end_value)) + datetime.timedelta(days=1),
                    datetime.time.min,
                ))
    return query


def _hydrate_dispatches(db, rows, current_user):
    attach_arrangement_matrices(
        db, [arrangement for dispatch in rows for arrangement in dispatch.arrangements],
    )
    _attach_reassignment_metadata(
        db, [arrangement for dispatch in rows for arrangement in dispatch.arrangements],
    )
    _attach_dispatch_responsibilities(db, rows, current_user)
    return rows


def list_dispatches(
    db: Session, *, current_user: AppUser, skip: int = 0, limit: int = 200,
    keyword: Optional[str] = None, status: Optional[str] = None,
    field_filters: Optional[dict] = None,
) -> list[ManuscriptDispatch]:
    query = _dispatch_list_query(db, keyword=keyword, status=status, field_filters=field_filters)
    rows = (
        query.order_by(ManuscriptDispatch.created_at.desc(), ManuscriptDispatch.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return _hydrate_dispatches(db, rows, current_user)


def get_dispatch_page(
    db: Session, *, current_user: AppUser, skip: int = 0, limit: int = 10,
    keyword: Optional[str] = None, status: Optional[str] = None,
    field_filters: Optional[dict] = None,
    project_id: Optional[UUID] = None, sub_order_id: Optional[UUID] = None,
    selected_dispatch_id: Optional[UUID] = None,
) -> dict:
    """记录分页和工作台分开取数；工作台最多保留四个相关批次。"""
    query = _dispatch_list_query(db, keyword=keyword, status=status, field_filters=field_filters)
    total = query.count()
    # 数据减少后回退到有效末页，筛选与总数使用同一查询。
    skip = min(skip, ((total - 1) // limit) * limit) if total else 0
    items = query.order_by(ManuscriptDispatch.created_at.desc(), ManuscriptDispatch.id.desc()).offset(skip).limit(limit).all()
    workbench = []
    if project_id is not None:
        scoped = _dispatch_list_query(db).filter(ManuscriptDispatch.translation_project_id == project_id)
        scoped = scoped.filter(ManuscriptDispatch.sub_order_id == sub_order_id) if sub_order_id else scoped.filter(ManuscriptDispatch.sub_order_id.is_(None))
        ids = set()
        # 优先草稿，其次最新有效批次；取消批次仅作为重新安排的参数来源。
        for condition in (ManuscriptDispatch.status == 'draft', ManuscriptDispatch.status != 'cancelled', ManuscriptDispatch.status == 'cancelled'):
            row = scoped.with_entities(ManuscriptDispatch.id).filter(condition).order_by(ManuscriptDispatch.created_at.desc(), ManuscriptDispatch.id.desc()).first()
            if row:
                ids.add(row.id)
        if selected_dispatch_id:
            ids.add(selected_dispatch_id)
        if ids:
            workbench = scoped.filter(ManuscriptDispatch.id.in_(ids)).order_by(ManuscriptDispatch.created_at.desc(), ManuscriptDispatch.id.desc()).all()
    combined = list({row.id: row for row in [*items, *workbench]}.values())
    _hydrate_dispatches(db, combined, current_user)
    creators = _dispatch_list_query(db).with_entities(
        ManuscriptDispatch.created_by, ManuscriptDispatch.created_by_name,
    ).filter(ManuscriptDispatch.created_by.is_not(None)).distinct().all()
    return dict(items=items, total=total, skip=skip, limit=limit, workbench_items=workbench,
        creator_options=[dict(value=uid, label=name or '未命名用户') for uid, name in creators])


def list_arrangements(
    db: Session,
    *,
    skip: int = 0,
    limit: int = 200,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
) -> list[ManuscriptArrangement]:
    with_numbers = numbers_ready(db)
    query = (
        db.query(ManuscriptArrangement)
        .options(*_arrangement_options(with_numbers))
        .join(
            TranslationProject,
            ManuscriptArrangement.translation_project_id == TranslationProject.id,
        )
        .outerjoin(
            TranslationSubOrder,
            ManuscriptArrangement.sub_order_id == TranslationSubOrder.id,
        )
        .filter(
            func.coalesce(
                _effective_order_status_expression(ManuscriptArrangement.sub_order_id),
                "",
            ).notin_(PENDING_ORDER_STATUSES)
        )
    )
    if status:
        query = query.filter(ManuscriptArrangement.status == status)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.filter(
            keyword_or(lambda _search_part: or_(
                keyword_ilike(ManuscriptArrangement.order_no_snapshot, _search_part),
                _number_match(with_numbers, _search_part),
                keyword_ilike(ManuscriptArrangement.project_name_snapshot, _search_part),
                keyword_ilike(ManuscriptArrangement.translator_name_snapshot, _search_part),
                keyword_ilike(ManuscriptArrangement.recipient_email, _search_part),
            ), pattern)
        )
    rows = (
        query.order_by(ManuscriptArrangement.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    attach_arrangement_matrices(db, rows)
    _attach_reassignment_metadata(db, rows)
    return rows


def get_arrangement(
    db: Session,
    arrangement_id: UUID,
    *,
    lock: bool = False,
) -> Optional[ManuscriptArrangement]:
    if lock:
        # 两个发送窗口可能同时打开。锁批次后刷新明细，后到请求直接读取已发送结果。
        db.query(ManuscriptDispatch.id).filter(
            ManuscriptDispatch.id == db.query(ManuscriptArrangement.dispatch_id)
            .filter(ManuscriptArrangement.id == arrangement_id).scalar_subquery()
        ).with_for_update().first()
        db.query(ManuscriptArrangement.id).filter(
            ManuscriptArrangement.id == arrangement_id
        ).with_for_update().first()
    arrangement = (
        db.query(ManuscriptArrangement)
        .options(*_arrangement_options(numbers_ready(db)))
        .filter(ManuscriptArrangement.id == arrangement_id)
        .populate_existing()
        .first()
    )
    if arrangement is not None:
        attach_arrangement_matrices(db, [arrangement])
        _attach_reassignment_metadata(db, [arrangement])
    return arrangement


def create_dispatch(
    db: Session,
    payload: ManuscriptDispatchCreate,
    current_user: AppUser,
) -> ManuscriptDispatch:
    project, sub_order = _load_entity(
        db,
        payload.entity_type,
        payload.translation_project_id,
        payload.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    _ensure_dispatch_granularity(db, project, sub_order)
    check_dispatch_targets(db, project.id, payload.sub_order_id,
                           [item.translator_id for item in payload.arrangements])
    _sync_entity_file_name(payload, project, sub_order)
    values = _entity_values(
        project,
        sub_order,
        dispatch_path=_get_project_dispatch_path(db, project.id),
    )
    dispatch = ManuscriptDispatch(
        entity_type=payload.entity_type,
        translation_project_id=project.id,
        sub_order_id=sub_order.id if sub_order else None,
        order_no_snapshot=values["order_no"],
        project_name_snapshot=values["project_name"],
        status="draft",
        remarks=payload.remarks,
        created_by=current_user.id,
        created_by_name=current_user.full_name or current_user.username,
    )
    db.add(dispatch)
    for assignment in payload.arrangements:
        _validate_deadline_warning(
            assignment,
            values["customer_deadline_time"],
        )
        dispatch.arrangements.append(
            _create_arrangement_line(
                db,
                dispatch,
                assignment,
                current_user,
                values,
            )
        )
    db.flush()
    for arrangement, assignment in zip(dispatch.arrangements, payload.arrangements):
        replace_arrangement_values(db, arrangement.id, "planned", assignment.planned, updated_by=current_user.id)
        replace_arrangement_values(db, arrangement.id, "actual", assignment.actual, updated_by=current_user.id)
    db.commit()
    return _load_dispatch_for_actor(db, dispatch.id, current_user)


def update_dispatch(
    db: Session,
    dispatch_id: UUID,
    payload: ManuscriptDispatchUpdate,
    current_user: AppUser,
) -> Optional[ManuscriptDispatch]:
    dispatch = _load_dispatch(db, dispatch_id, lock=True)
    if not dispatch:
        return None
    if dispatch.status != "draft":
        raise ValueError("只有草稿批次可以整体编辑")
    assert_fresh(dispatch, payload.expected_updated_at)

    existing_project, existing_sub_order = _load_entity(
        db,
        dispatch.entity_type,
        dispatch.translation_project_id,
        dispatch.sub_order_id,
    )
    _ensure_can_manage_manuscript(
        db, existing_project, existing_sub_order, current_user
    )

    project, sub_order = _load_entity(
        db,
        payload.entity_type,
        payload.translation_project_id,
        payload.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    _ensure_dispatch_granularity(db, project, sub_order)
    check_dispatch_targets(db, project.id, payload.sub_order_id,
                           [item.translator_id for item in payload.arrangements])
    _sync_entity_file_name(payload, project, sub_order)
    values = _entity_values(
        project,
        sub_order,
        dispatch_path=_get_project_dispatch_path(db, project.id),
    )
    dispatch.entity_type = payload.entity_type
    dispatch.translation_project_id = project.id
    dispatch.sub_order_id = sub_order.id if sub_order else None
    dispatch.order_no_snapshot = values["order_no"]
    dispatch.project_name_snapshot = values["project_name"]
    dispatch.remarks = payload.remarks
    dispatch.updated_at = business_now()
    dispatch.arrangements.clear()
    db.flush()
    for assignment in payload.arrangements:
        dispatch.arrangements.append(
            _create_arrangement_line(
                db,
                dispatch,
                assignment,
                current_user,
                values,
            )
        )
    db.flush()
    for arrangement, assignment in zip(dispatch.arrangements, payload.arrangements):
        replace_arrangement_values(db, arrangement.id, "planned", assignment.planned, updated_by=current_user.id)
        replace_arrangement_values(db, arrangement.id, "actual", assignment.actual, updated_by=current_user.id)
    db.commit()
    return _load_dispatch_for_actor(db, dispatch.id, current_user)


def _sync_dispatch_status(dispatch: ManuscriptDispatch) -> None:
    if dispatch.status == "cancelled":
        return
    active = [item for item in dispatch.arrangements if item.status != "cancelled"]
    if not active:
        dispatch.status = "cancelled"
    elif all(item.status == "sent" for item in active):
        dispatch.status = "sent"
    elif any(item.status == "sent" for item in active):
        dispatch.status = "partially_sent"
    elif dispatch.confirmed_at:
        dispatch.status = "ready"
    else:
        dispatch.status = "draft"
    dispatch.updated_at = business_now()


def _set_order_status(
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
    target_status: str,
) -> None:
    """在当前事务内直接更新母项目或对应子订单的业务状态。"""
    now = business_now()
    if sub_order:
        sub_order.status = target_status
        sub_order.updated_at = now
    else:
        project.project_status = target_status
        project.updated_at = now


def _get_order_status(
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> Optional[str]:
    return sub_order.status if sub_order else project.project_status


def _get_previous_order_status(
    db: Session,
    dispatch: ManuscriptDispatch,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> str:
    """保存确认安排前的状态；多批次沿用首次派稿前的状态。"""
    current_status = _get_order_status(project, sub_order)
    if current_status not in MANUSCRIPT_MANAGED_ORDER_STATUSES:
        return current_status or ORDER_STATUS_CONFIRMED

    query = db.query(ManuscriptDispatch).filter(
        ManuscriptDispatch.id != dispatch.id,
        ManuscriptDispatch.translation_project_id == project.id,
        ManuscriptDispatch.status != "cancelled",
        ManuscriptDispatch.confirmed_at.is_not(None),
    )
    if sub_order:
        query = query.filter(ManuscriptDispatch.sub_order_id == sub_order.id)
    else:
        query = query.filter(ManuscriptDispatch.sub_order_id.is_(None))
    previous_dispatch = query.order_by(
        ManuscriptDispatch.confirmed_at.desc()
    ).first()
    previous_status = (
        previous_dispatch.previous_order_status if previous_dispatch else None
    )
    if previous_status in MANUSCRIPT_MANAGED_ORDER_STATUSES:
        return ORDER_STATUS_CONFIRMED
    return previous_status or ORDER_STATUS_CONFIRMED


def _sync_order_status(
    db: Session,
    project: TranslationProject,
    sub_order: Optional[TranslationSubOrder],
) -> Optional[str]:
    query = (
        db.query(ManuscriptArrangement)
        .join(
            ManuscriptDispatch,
            ManuscriptDispatch.id == ManuscriptArrangement.dispatch_id,
        )
        .filter(
            ManuscriptArrangement.translation_project_id == project.id,
            ManuscriptArrangement.status != "cancelled",
            ManuscriptDispatch.status != "cancelled",
            ManuscriptDispatch.confirmed_at.is_not(None),
        )
    )
    if sub_order:
        query = query.filter(ManuscriptArrangement.sub_order_id == sub_order.id)
    else:
        query = query.filter(ManuscriptArrangement.sub_order_id.is_(None))
    lines = query.all()
    if not lines:
        return None
    target_status = (
        ORDER_STATUS_SENT_TO_TRANSLATOR
        if all(item.status == "sent" for item in lines)
        else ORDER_STATUS_TRANSLATOR_ASSIGNED
    )
    _set_order_status(project, sub_order, target_status)
    return target_status


def confirm_dispatch(
    db: Session,
    dispatch_id: UUID,
    current_user: AppUser,
) -> Optional[ManuscriptDispatch]:
    dispatch = _load_dispatch(db, dispatch_id, lock=True)
    if not dispatch:
        return None
    if dispatch.status != "draft":
        raise ValueError("只有草稿批次可以确认")
    if not dispatch.arrangements:
        raise ValueError("派稿批次至少需要一位译员")

    project, sub_order = _load_entity(
        db,
        dispatch.entity_type,
        dispatch.translation_project_id,
        dispatch.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    _ensure_dispatch_granularity(db, project, sub_order)
    check_dispatch_targets(db, project.id, dispatch.sub_order_id,
                           [item.translator_id for item in dispatch.arrangements], lock=True)
    if sub_order is not None:
        matrix = entity_matrix_values(db, "suborder", sub_order.id)
        if not any(
            value is not None and value > 0
            for values in matrix.values()
            for value in values.values()
        ):
            raise ValueError("请先填写子订单独立工作量统计，再确认稿件安排")
    now = business_now()
    for arrangement in dispatch.arrangements:
        _validate_stored_arrangement_required_fields(arrangement)
        _validate_selected_file_snapshots(
            arrangement,
            _get_project_dispatch_path(db, project.id),
            require_selection=False,
        )
        translator = (
            db.query(Translator)
            .filter(Translator.id == arrangement.translator_id)
            .first()
        )
        if not translator:
            raise LookupError(f"译员 {arrangement.translator_name_snapshot} 不存在")
        if translator.status == "inactive":
            raise ValueError(
                f"已停用的译员 {translator.translator_name} 不能确认派稿"
            )
        from resource_service import translator_has_capability
        if not translator_has_capability(db, arrangement.translator_id, "written_translation"):
            raise ValueError(
                f"人员 {translator.translator_name} 已不具备有效的笔译能力"
            )
        arrangement.translator_name_snapshot = translator.translator_name
        arrangement.cooperation_type_snapshot = translator.cooperation_type
        arrangement.recipient_email = _preferred_email(translator)
        arrangement.status = "ready"
        arrangement.updated_at = now

    dispatch.status = "ready"
    dispatch.confirmed_at = now
    dispatch.updated_at = now
    _assign_numbers(db, dispatch.arrangements, current_user.id, now)
    project.major_project_manager_confirmation = current_user.username
    dispatch.previous_order_status = _get_previous_order_status(
        db,
        dispatch,
        project,
        sub_order,
    )
    # “确认安排”是明确的业务动作，直接写入“已排译员”，不依赖回查时的自动刷新。
    _set_order_status(project, sub_order, ORDER_STATUS_TRANSLATOR_ASSIGNED)
    assignment_target = sub_order or project
    if assignment_target.translator_assignment_time is None:
        assignment_target.translator_assignment_time = now
    if hasattr(assignment_target, "updated_at"):
        assignment_target.updated_at = now
    db.commit()
    return _load_dispatch_for_actor(db, dispatch.id, current_user)


def cancel_dispatch(
    db: Session,
    dispatch_id: UUID,
    current_user: AppUser,
) -> Optional[ManuscriptDispatch]:
    dispatch = _load_dispatch(db, dispatch_id, lock=True)
    if not dispatch:
        return None
    if any(item.sent_at is not None for item in dispatch.arrangements):
        raise ValueError("包含已发送明细的批次不能整体取消")
    project, sub_order = _load_entity(
        db,
        dispatch.entity_type,
        dispatch.translation_project_id,
        dispatch.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    was_confirmed = dispatch.confirmed_at is not None
    now = business_now()
    for arrangement in dispatch.arrangements:
        arrangement.status = "cancelled"
        arrangement.updated_at = now
    dispatch.status = "cancelled"
    dispatch.cancelled_at = now
    dispatch.updated_at = now
    # Session 关闭了 autoflush，必须先落盘取消状态，后续回查才不会把本批次误算为有效安排。
    db.flush()
    remaining_status = _sync_order_status(db, project, sub_order)
    current_status = _get_order_status(project, sub_order)
    if (
        was_confirmed
        and remaining_status is None
        and current_status in MANUSCRIPT_MANAGED_ORDER_STATUSES
    ):
        rollback_status = dispatch.previous_order_status or ORDER_STATUS_CONFIRMED
        if rollback_status in MANUSCRIPT_MANAGED_ORDER_STATUSES:
            rollback_status = ORDER_STATUS_CONFIRMED
        _set_order_status(project, sub_order, rollback_status)
    db.commit()
    return _load_dispatch_for_actor(db, dispatch.id, current_user)


def reassign_arrangement(
    db: Session,
    dispatch_id: UUID,
    arrangement_id: UUID,
    payload: ManuscriptReassignmentCreate,
    current_user: AppUser,
) -> tuple[ManuscriptDispatch, UUID]:
    """保留原派稿审计记录，在同一批次内创建待发送的替代译员明细。"""
    dispatch = (
        db.query(ManuscriptDispatch)
        .filter(ManuscriptDispatch.id == dispatch_id)
        .with_for_update()
        .first()
    )
    if not dispatch:
        raise LookupError("派稿批次不存在")
    source = (
        db.query(ManuscriptArrangement)
        .filter(
            ManuscriptArrangement.id == arrangement_id,
            ManuscriptArrangement.dispatch_id == dispatch_id,
        )
        .with_for_update()
        .first()
    )
    if not source:
        raise LookupError("译员派稿明细不存在")
    assert_fresh(source, payload.expected_updated_at)
    if dispatch.status == "cancelled" or dispatch.confirmed_at is None:
        raise ValueError("只有已确认且未取消的派稿批次可以改派")
    if source.status not in {"ready", "failed", "sent"}:
        raise ValueError("只有待发送、发送失败或已发送的译员明细可以改派")
    already_reassigned = (
        db.query(ManuscriptArrangement.id)
        .filter(
            ManuscriptArrangement.reassigned_from_arrangement_id == source.id
        )
        .first()
    )
    if already_reassigned:
        raise ValueError("该译员明细已经改派，请刷新后查看最新记录")

    project, sub_order = _load_entity(
        db,
        source.entity_type,
        source.translation_project_id,
        source.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    current_order_status = str(_get_order_status(project, sub_order) or "").strip()
    if current_order_status in TERMINAL_REASSIGNMENT_ORDER_STATUSES:
        raise ValueError("已完成、已取消或已终止的订单不能改派")

    new_translator_id = payload.replacement.translator_id
    if new_translator_id == source.translator_id:
        raise ValueError("新译员不能与原译员相同")
    active_duplicate = (
        db.query(ManuscriptArrangement.id)
        .filter(
            ManuscriptArrangement.dispatch_id == dispatch.id,
            ManuscriptArrangement.translator_id == new_translator_id,
            ManuscriptArrangement.status != "cancelled",
        )
        .first()
    )
    if active_duplicate:
        raise ValueError("该译员已在当前批次的有效安排中")
    check_dispatch_targets(db, project.id, source.sub_order_id, [new_translator_id], lock=True)

    replacement_input = payload.replacement.model_copy(
        update={
            "actual": WordCountValues(),
            "email_subject": None,
            "email_body": None,
        }
    )
    values = _entity_values(
        project,
        sub_order,
        dispatch_path=_get_project_dispatch_path(db, project.id),
    )
    _validate_deadline_warning(
        replacement_input,
        values["customer_deadline_time"],
    )
    replacement = _create_arrangement_line(
        db,
        dispatch,
        replacement_input,
        current_user,
        values,
    )
    now = business_now()
    replacement.status = "ready"
    replacement.reassigned_from_arrangement_id = source.id
    replacement.reassignment_reason = payload.reason
    replacement.reassigned_at = now
    replacement.reassigned_by = current_user.id
    replacement.reassigned_by_name = current_user.full_name or current_user.username
    replacement.updated_at = now

    source.status = "cancelled"
    source.updated_at = now
    dispatch.arrangements.append(replacement)
    dispatch.updated_at = now
    db.flush()
    _assign_numbers(db, [replacement], current_user.id, now)
    replace_arrangement_values(
        db,
        replacement.id,
        "planned",
        replacement_input.planned,
        updated_by=current_user.id,
    )
    replace_arrangement_values(
        db,
        replacement.id,
        "actual",
        WordCountValues(),
        updated_by=current_user.id,
    )
    db.flush()
    _sync_dispatch_status(dispatch)
    _sync_order_status(db, project, sub_order)
    db.commit()
    return _load_dispatch_for_actor(db, dispatch.id, current_user), replacement.id


def create_arrangement(
    db: Session,
    payload: ManuscriptArrangementCreate,
    current_user: AppUser,
) -> ManuscriptArrangement:
    milestones = []
    if payload.planned_delivery_at:
        from manuscript_schemas import ManuscriptMilestoneInput

        milestones = [
            ManuscriptMilestoneInput(
                milestone_type="phase",
                name="译员交稿_预定时间1",
                sequence_no=1,
                planned_at=payload.planned_delivery_at,
            ),
            ManuscriptMilestoneInput(
                milestone_type="final",
                name="全稿",
                sequence_no=2,
                planned_at=payload.planned_delivery_at,
            )
        ]
    dispatch_payload = ManuscriptDispatchCreate(
        entity_type=payload.entity_type,
        translation_project_id=payload.translation_project_id,
        sub_order_id=payload.sub_order_id,
        remarks=None,
        arrangements=[
            ManuscriptAssignmentInput(
                translator_id=payload.translator_id,
                planned=payload.planned,
                actual=payload.actual,
                translation_scope=payload.translation_scope,
                settlement_method=payload.settlement_method,
                custom_settlement_method=payload.custom_settlement_method,
                translator_pricing_method=payload.translator_pricing_method,
                translator_unit_price=payload.translator_unit_price,
                translator_total_price=payload.translator_total_price,
                email_subject=payload.email_subject,
                email_body=payload.email_body,
                remarks=payload.remarks,
                milestones=milestones,
                file_selection_mode=payload.file_selection_mode,
                selected_files=payload.selected_files,
            )
        ],
    )
    dispatch = create_dispatch(db, dispatch_payload, current_user)
    confirmed = confirm_dispatch(db, dispatch.id, current_user)
    return confirmed.arrangements[0]


def send_arrangement(
    db: Session,
    arrangement_id: UUID,
    current_user: AppUser,
    attachment: Optional[MailAttachment] = None,
    subject_override: Optional[str] = None,
    body_override: Optional[str] = None,
    body_html: Optional[str] = None,
    inline_images: Optional[list] = None,
    append_inline_html: Optional[str] = None,
    *,
    dispatch_languages: Optional[dict[str, str]] = None,
) -> Optional[ManuscriptArrangement]:
    arrangement = get_arrangement(db, arrangement_id, lock=True)
    if not arrangement:
        return None
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status == "sent":
        return arrangement
    if arrangement.status not in {"ready", "failed"}:
        raise ValueError("只有已确认安排或发送失败的稿件才能执行发送")
    check_dispatch_targets(db, project.id, arrangement.sub_order_id, [arrangement.translator_id],
                           current_line=arrangement.id)

    translator = (
        db.query(Translator)
        .filter(Translator.id == arrangement.translator_id)
        .first()
    )
    if not translator:
        raise LookupError("译员不存在")
    if translator.status == "inactive":
        raise ValueError("已停用的译员不能发送稿件")
    from resource_service import translator_has_capability
    if not translator_has_capability(db, arrangement.translator_id, "written_translation"):
        raise ValueError("该人员已不具备有效的笔译能力")

    if not arrangement.dispatch_order_no:
        # 未补录的旧单按原项目日期发号，另外保留实际安排时间。
        _assign_numbers(db, [arrangement], current_user.id, None)
    number = arrangement.dispatch_order_no
    if not number:
        raise ValueError("缺少派稿订单号，无法发送")
    preview = _mail_preview_values(db, arrangement, dispatch_languages=dispatch_languages)
    if not preview["dispatch_path"]:
        raise ValueError("请先在项目详情中填写派稿文路径，再发送稿件")
    if not preview["recipient_email"]:
        raise ValueError("译员资料中缺少收件邮箱")
    _validate_selected_file_snapshots(arrangement, preview["dispatch_path"])

    # 发送前按项目与派稿明细的最新数据重新生成，确保实际邮件与预览一致。
    arrangement.recipient_email = preview["recipient_email"]
    arrangement.manuscript_source_path = preview["dispatch_path"]
    arrangement.email_subject = (subject_override or "").strip() or preview["subject"]
    arrangement.email_body = _numbered_mail_body(
        _strip_internal_mail_text((body_override or "").strip() or preview["body"]), number,
        order_no=arrangement.order_no_snapshot,
    )
    selected_images = list(inline_images or [])
    if not selected_images and arrangement.status == "failed":
        selected_images = bound_images(db, "manuscript_arrangement", arrangement.id)
    if append_inline_html is not None:
        safe_fragment = sanitize_body_html(append_inline_html, "", selected_images) if selected_images else ""
        arrangement.email_body_html = plain_text_to_html(arrangement.email_body) + safe_fragment
    elif body_html is not None or selected_images:
        arrangement.email_body_html = sanitize_body_html(body_html, arrangement.email_body, selected_images)
    elif body_override is not None:
        arrangement.email_body_html = plain_text_to_html(arrangement.email_body)
    else:
        arrangement.email_body_html = preview["body_html"] or plain_text_to_html(arrangement.email_body)
    arrangement.email_body_html = _numbered_mail_body(
        _strip_internal_mail_html(arrangement.email_body_html) or "", number,
        order_no=arrangement.order_no_snapshot, html=True,
    )
    bind_images(db, selected_images, "manuscript_arrangement", arrangement.id)

    path_archive = build_manuscript_path_archive(
        preview["dispatch_path"],
        preview["reference_file_path_one"],
        filename_stem=number,
        selected_dispatch_files=(
            [item.relative_path for item in arrangement.selected_files]
            if arrangement.file_selection_mode == "selected"
            else None
        ),
    )
    mail_attachments = [path_archive]
    if attachment:
        mail_attachments.insert(0, attachment)
    validate_manuscript_mail_size(mail_attachments, selected_images)

    now = business_now()
    arrangement.send_attempted_at = now
    arrangement.send_error = None
    arrangement.updated_at = now
    message_id = f"<manuscript-{arrangement.id}@xinshi-system.local>"
    try:
        # 稿件安排始终使用该板块专用的固定 SMTP 邮箱，不跟随当前用户的个人邮箱。
        sender_settings = _manuscript_smtp_settings()
        rendered_html, inline_parts = prepare_trusted_mail_html(
            arrangement.email_body_html,
            selected_images,
        )
        send_result = send_plain_text_email(
            recipient_email=arrangement.recipient_email,
            subject=arrangement.email_subject,
            body=arrangement.email_body,
            html_body=rendered_html,
            inline_images=inline_parts,
            attachments=mail_attachments,
            message_id=message_id,
            cc_emails=[sender_settings.sender_email],
            settings=sender_settings,
        )
    except Exception as exc:
        arrangement.status = "failed"
        arrangement.send_error = str(exc)[:5000]
        if arrangement.dispatch:
            _sync_dispatch_status(arrangement.dispatch)
        _sync_order_status(db, project, sub_order)
        db.commit()
        raise

    arrangement.delivery_recipient = send_result.delivery_recipient
    arrangement.delivery_mode = send_result.delivery_mode
    arrangement.smtp_message_id = send_result.message_id
    arrangement.status = "sent"
    arrangement.sent_at = now
    arrangement.updated_at = now
    if arrangement.dispatch:
        _sync_dispatch_status(arrangement.dispatch)
    _sync_order_status(db, project, sub_order)
    db.commit()
    return get_arrangement(db, arrangement.id)


def send_dispatch(
    db: Session,
    dispatch_id: UUID,
    current_user: AppUser,
    attachment: Optional[MailAttachment] = None,
    subject_override: Optional[str] = None,
    body_override: Optional[str] = None,
    inline_images: Optional[list] = None,
    append_inline_html: Optional[str] = None,
) -> tuple[ManuscriptDispatch, int, int, int]:
    dispatch = _load_dispatch(db, dispatch_id)
    if not dispatch:
        raise LookupError("派稿批次不存在")
    project, sub_order = _load_entity(
        db,
        dispatch.entity_type,
        dispatch.translation_project_id,
        dispatch.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if dispatch.status not in {"ready", "partially_sent"}:
        raise ValueError("只有已确认或部分发送的批次可以批量发送")

    # 批量编辑以其中一封预览为样例。不要将样例中的派稿号发给其他资源。
    batch_numbers = {
        line.id: line.dispatch_order_no for line in dispatch.arrangements if line.dispatch_order_no
    }
    sample_numbers = sorted(set(batch_numbers.values()), key=len, reverse=True)
    dispatch_languages = former_suborder_languages(db, (
        (line, project.order_no, line.number_record.previous_order_no, batch_numbers[line.id])
        for line in dispatch.arrangements if line.id in batch_numbers
    ))

    def personalized_subject(value: Optional[str], line_id: UUID) -> Optional[str]:
        if not value or not sample_numbers:
            return value
        number = batch_numbers.get(line_id, "发送时自动补录")
        return re.sub(
            r"(?<![\w.-])(?:" + "|".join(map(re.escape, sample_numbers)) + r")(?![\w.-])",
            lambda _: number, value, count=1,
        )

    sent_count = 0
    failed_count = 0
    skipped_count = 0
    for arrangement in list(dispatch.arrangements):
        if arrangement.status == "sent" or arrangement.status == "cancelled":
            skipped_count += 1
            continue
        try:
            send_arrangement(
                db,
                arrangement.id,
                current_user,
                attachment=attachment,
                subject_override=personalized_subject(subject_override, arrangement.id),
                body_override=body_override,  # 由 send_arrangement 仅替换本封的派稿字段。
                inline_images=inline_images,
                append_inline_html=append_inline_html,
                dispatch_languages=dispatch_languages,
            )
            sent_count += 1
        except Exception:
            db.rollback()
            failed_count += 1
    refreshed = _load_dispatch_for_actor(db, dispatch_id, current_user)
    return refreshed, sent_count, failed_count, skipped_count


def update_selected_files(
    db: Session,
    arrangement_id: UUID,
    payload: ManuscriptSelectedFilesUpdate,
    current_user: AppUser,
) -> Optional[ManuscriptArrangement]:
    """在发送阶段为已确认译员明细重新选择派稿文件。"""
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return None
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status == "sent":
        raise ValueError("该译员稿件已发送，不能再修改派稿文件")
    if arrangement.status == "cancelled":
        raise ValueError("已取消的译员明细不能修改派稿文件")

    root = _get_project_dispatch_path(db, arrangement.translation_project_id)
    if not root:
        raise ValueError("请先保存派稿文路径，再选择派稿文件")
    snapshots = _build_selected_file_snapshots(root, payload.selected_files)

    # 先删除旧快照并刷入数据库，避免重新选择同一路径时触发唯一约束。
    arrangement.selected_files.clear()
    db.flush()
    arrangement.selected_files.extend(
        ManuscriptArrangementFile(**snapshot) for snapshot in snapshots
    )
    arrangement.file_selection_mode = "selected"
    arrangement.manuscript_source_path = root
    arrangement.updated_at = datetime.datetime.now()
    db.commit()
    return get_arrangement(db, arrangement.id)


def update_settlement(
    db: Session,
    arrangement_id: UUID,
    payload: ManuscriptSettlementUpdate,
    current_user: AppUser,
) -> Optional[ManuscriptArrangement]:
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return None
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status == "cancelled":
        raise ValueError("已取消的译员明细不能更新结算信息")
    update_data = payload.model_dump(exclude_unset=True)
    actual_values = update_data.pop("actual", None)
    if "settlement_method" in update_data or "custom_settlement_method" in update_data:
        custom_method = update_data.pop("custom_settlement_method", None)
        update_data["settlement_method"] = _normalize_settlement_method(
            update_data.get("settlement_method", arrangement.settlement_method),
            custom_method,
        )
        update_data["custom_settlement_method"] = None
    for field, value in update_data.items():
        setattr(arrangement, field, value)
    if actual_values is not None:
        replace_arrangement_values(db, arrangement.id, "actual", actual_values)
    arrangement.updated_at = datetime.datetime.now()
    db.commit()
    return get_arrangement(db, arrangement.id)


def update_completion(
    db: Session,
    arrangement_id: UUID,
    payload: ManuscriptCompletionUpdate,
    current_user: AppUser,
) -> Optional[ManuscriptArrangement]:
    """登记单次派稿中对应译员的任务完成情况。"""
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return None
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status == "cancelled":
        raise ValueError("已取消的译员明细不能登记任务完成情况")

    value = payload.completion_remarks
    arrangement.completion_remarks = value.strip() if value and value.strip() else None
    arrangement.updated_at = datetime.datetime.now()
    db.commit()
    return get_arrangement(db, arrangement.id)


def update_arrangement(
    db: Session,
    arrangement_id: UUID,
    payload: ManuscriptArrangementUpdate,
    current_user: AppUser,
) -> Optional[ManuscriptArrangement]:
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return None
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status not in {"draft", "failed", "sent", "ready"}:
        raise ValueError("当前状态的稿件安排不能修改")

    update_data = payload.model_dump(exclude_unset=True)
    actual_values = update_data.pop("actual", None)
    if "settlement_method" in update_data or "custom_settlement_method" in update_data:
        custom_method = update_data.pop("custom_settlement_method", None)
        update_data["settlement_method"] = _normalize_settlement_method(
            update_data.get("settlement_method", arrangement.settlement_method),
            custom_method,
        )
        update_data["custom_settlement_method"] = None
    for field, value in update_data.items():
        setattr(arrangement, field, value)
    if actual_values is not None:
        replace_arrangement_values(db, arrangement.id, "actual", actual_values)
    if "planned_delivery_at" in update_data:
        final = next(
            (
                item
                for item in arrangement.milestones
                if item.milestone_type == "final"
            ),
            None,
        )
        if final:
            final.planned_at = update_data["planned_delivery_at"]
            final.updated_at = datetime.datetime.now()
    arrangement.updated_at = datetime.datetime.now()
    db.commit()
    return get_arrangement(db, arrangement.id)


def delete_arrangement(
    db: Session,
    arrangement_id: UUID,
    current_user: AppUser,
) -> bool:
    arrangement = get_arrangement(db, arrangement_id)
    if not arrangement:
        return False
    project, sub_order = _load_entity(
        db,
        arrangement.entity_type,
        arrangement.translation_project_id,
        arrangement.sub_order_id,
    )
    _ensure_can_manage_manuscript(db, project, sub_order, current_user)
    if arrangement.status not in {"draft", "failed", "cancelled"}:
        raise ValueError("只有未发送的稿件安排可以删除")
    dispatch = arrangement.dispatch
    db.delete(arrangement)
    db.flush()
    if dispatch and not dispatch.arrangements:
        db.delete(dispatch)
    elif dispatch:
        _sync_dispatch_status(dispatch)
    db.commit()
    return True
