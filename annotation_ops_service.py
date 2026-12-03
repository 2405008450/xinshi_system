"""标注平台账号、试标、计价和状态履历服务。"""

from __future__ import annotations
from search_matching import keyword_ilike, keyword_or, matches_keywords

import logging
import math
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from annotation_custom_field_service import validate_custom_values
from annotation_custom_field_image_service import sync_assignment_image_links, validate_image_value_ownership
from annotation_models import AnnotationProject, AnnotationProjectAssignee, AnnotationProjectLanguageItem
from annotation_ops_models import (
    AnnotationAccountAssignment, AnnotationAccountAssignmentLanguage,
    AnnotationAccountPasswordHistory, AnnotationAssigneeRate,
    AnnotationArrangementTaskType, AnnotationProjectArrangementScope,
    AnnotationProjectArrangementTask,
    AnnotationCredentialAccessLog, AnnotationPlatform, AnnotationPlatformAccount,
    AnnotationProjectStatusHistory, AnnotationTrialFollowUp, AnnotationTrialRecord,
    AnnotationTrialStrategy,
)
from annotation_schemas import AnnotationProjectListResponse
from concurrency import assert_fresh
from annotation_progress_time import business_now
from models import AppUser, Client, Role, SubClient, UserRole
from project_audit_service import record_project_operation
from resource_models import ResourceAnnotationLanguageSkill, ResourceCapability, ResourcePerson
from workflow_models import ProjectWorkbenchResponsibility


logger = logging.getLogger("credential_audit")


def _normalize_url(value: str) -> str:
    value = value.strip()
    parsed = urlsplit(value if "://" in value else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("平台链接格式无效")
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"), parsed.query, ""))


def _next_sequence(db: Session, model, *conditions) -> int:
    return int(db.query(func.coalesce(func.max(model.sequence_no), 0)).filter(*conditions).scalar() or 0) + 1


def _platform_query(db: Session, client_id: UUID | None = None):
    query = db.query(AnnotationPlatform)
    if client_id is not None:
        query = query.filter(AnnotationPlatform.client_id == client_id)
    return query


def list_platforms(db: Session, client_id: UUID | None = None, skip: int = 0, limit: int = 100):
    return _platform_query(db, client_id).order_by(AnnotationPlatform.sequence_no).offset(skip).limit(limit).all()


def count_platforms(db: Session, client_id: UUID | None = None) -> int:
    return _platform_query(db, client_id).count()


def save_platform(db: Session, payload, created_by: UUID | None, platform_id: UUID | None = None):
    if payload.client_id and not db.get(Client, payload.client_id):
        raise ValueError("客户不存在")
    if payload.sub_client_id:
        sub_client = db.get(SubClient, payload.sub_client_id)
        if not sub_client or sub_client.parent_client_id != payload.client_id:
            raise ValueError("子客户不属于所选客户")
    if payload.origin_project_id and not db.get(AnnotationProject, payload.origin_project_id):
        raise ValueError("来源标注项目不存在")
    row = db.get(AnnotationPlatform, platform_id) if platform_id else AnnotationPlatform(created_by=created_by)
    if platform_id and not row:
        return None
    normalized_url = _normalize_url(payload.platform_url)
    duplicate = db.query(AnnotationPlatform.id).filter(
        AnnotationPlatform.client_id.is_(None) if payload.client_id is None else AnnotationPlatform.client_id == payload.client_id,
        AnnotationPlatform.platform_url_normalized == normalized_url,
    )
    if platform_id:
        duplicate = duplicate.filter(AnnotationPlatform.id != platform_id)
    if duplicate.first():
        raise ValueError("当前客户已存在相同平台链接")
    row.client_id = payload.client_id
    row.sub_client_id = payload.sub_client_id
    row.origin_project_id = payload.origin_project_id
    row.platform_name = (payload.platform_name or "").strip() or None
    row.platform_url = payload.platform_url.strip()
    if "platform_url2" in payload.model_fields_set:
        row.platform_url2 = _normalize_url(payload.platform_url2) if payload.platform_url2 else None
    row.platform_url_normalized = normalized_url
    row.login_notes = (payload.login_notes or "").strip() or None
    row.is_active = payload.is_active
    if not platform_id:
        row.created_at = business_now().replace(tzinfo=None)
        client_condition = AnnotationPlatform.client_id.is_(None) if payload.client_id is None else AnnotationPlatform.client_id == payload.client_id
        row.sequence_no = payload.sequence_no or _next_sequence(db, AnnotationPlatform, client_condition)
        db.add(row)
    elif payload.sequence_no:
        row.sequence_no = payload.sequence_no
    row.updated_at = business_now().replace(tzinfo=None)
    db.commit()
    db.refresh(row)
    return row


def delete_platform(db: Session, platform_id: UUID) -> bool:
    row = db.get(AnnotationPlatform, platform_id)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _active_assignment(row: AnnotationPlatformAccount):
    return next((item for item in row.assignments if item.released_on is None), None)


def _mask_login_account(value: str | None) -> str | None:
    """列表只返回可识别但不可直接使用的登录账号。"""
    if not value:
        return None
    if "@" in value:
        local, domain = value.split("@", 1)
        visible = local[:2] if len(local) > 2 else local[:1]
        return f"{visible}{'*' * max(3, len(local) - len(visible))}@{domain}"
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}{'*' * max(3, len(value) - 4)}{value[-2:]}"


def _assignment_dict(row: AnnotationAccountAssignment) -> dict:
    language_rows = sorted(row.languages, key=lambda item: str(item.language_item_id))
    return {
        "id": row.id, "account_id": row.account_id, "person_id": row.person_id,
        "person_name": getattr(row.person, "full_name", None),
        "resource_code": getattr(row.person, "resource_code", None),
        "person_gender": getattr(row.person, "gender", None),
        "project_id": row.project_id, "project_name": getattr(row.project, "project_name", None),
        "assigned_on": row.assigned_on, "released_on": row.released_on,
        "release_reason": row.release_reason, "assignment_note": row.assignment_note,
        "assigned_by": row.assigned_by,
        "language_item_ids": [item.language_item_id for item in language_rows],
        "language_labels": [getattr(item.language_item, "display", None) for item in language_rows if getattr(item, "language_item", None)],
        "custom_values": row.custom_values or {},
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def _account_dict(row: AnnotationPlatformAccount, *, reveal: bool = False) -> dict:
    assignment = _active_assignment(row)
    assignment_data = _assignment_dict(assignment) if assignment else {}
    return {
        "id": row.id, "platform_id": row.platform_id, "parent_account_id": row.parent_account_id,
        "owner_id": row.owner_id, "owner_name": (row.owner.full_name or row.owner.username) if row.owner else None,
        "nickname": row.nickname, "masked_login_account": _mask_login_account(row.login_account),
        "login_account": row.login_account if reveal else None, "password": row.password if reveal else None,
        "account_status": row.account_status,
        "registration_status": row.registration_status, "account_source": row.account_source,
        "expires_on": row.expires_on, "remarks": row.remarks, "sequence_no": row.sequence_no,
        "custom_values": row.custom_values or {}, "has_login_account": bool(row.login_account),
        "has_password": bool(row.password), "password_updated_at": row.password_updated_at,
        "platform_name": row.platform.platform_name, "platform_url": row.platform.platform_url,
        "client_id": row.platform.client_id, "sub_client_id": row.platform.sub_client_id,
        "current_assignment_id": assignment_data.get("id"),
        "person_id": assignment_data.get("person_id"), "person_name": assignment_data.get("person_name"),
        "resource_code": assignment_data.get("resource_code"), "project_id": assignment_data.get("project_id"),
        "project_name": assignment_data.get("project_name"), "assigned_on": assignment_data.get("assigned_on"),
        "person_gender": assignment_data.get("person_gender"),
        "assignment_custom_values": assignment_data.get("custom_values", {}),
        "language_item_ids": assignment_data.get("language_item_ids", []),
        "language_labels": assignment_data.get("language_labels", []),
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def _account_query(
    db: Session, *, client_id: UUID | None = None, platform_id: UUID | None = None,
    project_id: UUID | None = None, person_id: UUID | None = None,
    assignment_state: str | None = None, account_status: str | None = None,
    registration_status: str | None = None, language_item_id: UUID | None = None,
    keyword: str | None = None, eager: bool = True,
):
    query = (
        db.query(AnnotationPlatformAccount)
        .join(AnnotationPlatform, AnnotationPlatform.id == AnnotationPlatformAccount.platform_id)
        .outerjoin(
            AnnotationAccountAssignment,
            and_(AnnotationAccountAssignment.account_id == AnnotationPlatformAccount.id, AnnotationAccountAssignment.released_on.is_(None)),
        )
        .outerjoin(ResourcePerson, ResourcePerson.id == AnnotationAccountAssignment.person_id)
    )
    if eager:
        query = query.options(
            joinedload(AnnotationPlatformAccount.platform),
            joinedload(AnnotationPlatformAccount.owner),
            selectinload(AnnotationPlatformAccount.assignments).joinedload(AnnotationAccountAssignment.person),
            selectinload(AnnotationPlatformAccount.assignments).joinedload(AnnotationAccountAssignment.project),
            selectinload(AnnotationPlatformAccount.assignments).selectinload(AnnotationAccountAssignment.languages).joinedload(AnnotationAccountAssignmentLanguage.language_item),
        )
    if client_id:
        query = query.filter(AnnotationPlatform.client_id == client_id)
    if platform_id:
        query = query.filter(AnnotationPlatformAccount.platform_id == platform_id)
    if project_id:
        query = query.filter(AnnotationAccountAssignment.project_id == project_id)
    if person_id:
        query = query.filter(AnnotationAccountAssignment.person_id == person_id)
    if assignment_state == "assigned":
        query = query.filter(AnnotationAccountAssignment.person_id.is_not(None))
    elif assignment_state == "unassigned":
        query = query.filter(AnnotationAccountAssignment.person_id.is_(None))
    if account_status:
        query = query.filter(AnnotationPlatformAccount.account_status == account_status)
    if registration_status:
        query = query.filter(AnnotationPlatformAccount.registration_status == registration_status)
    if language_item_id:
        query = query.filter(AnnotationAccountAssignment.languages.any(AnnotationAccountAssignmentLanguage.language_item_id == language_item_id))
    normalized_keyword = (keyword or "").strip()
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(ResourcePerson.resource_code, _search_part),
            keyword_ilike(ResourcePerson.full_name, _search_part),
            keyword_ilike(AnnotationPlatformAccount.nickname, _search_part),
            keyword_ilike(AnnotationPlatformAccount.login_account, _search_part),
            keyword_ilike(AnnotationPlatform.platform_name, _search_part),
            keyword_ilike(AnnotationPlatform.platform_url, _search_part),
        ), pattern))
    return query


def list_accounts(db: Session, skip: int = 0, limit: int = 100, reveal: bool = False, **filters):
    rows = _account_query(db, **filters).order_by(AnnotationPlatform.sequence_no, AnnotationPlatformAccount.sequence_no).offset(skip).limit(limit).all()
    return [_account_dict(row, reveal=reveal) for row in rows]


def count_accounts(db: Session, **filters) -> int:
    return _account_query(db, eager=False, **filters).with_entities(func.count(AnnotationPlatformAccount.id)).scalar() or 0


def _ensure_unique_login(db: Session, platform_id: UUID, login_account: str, account_id: UUID | None = None):
    normalized_account = login_account.strip().casefold()
    duplicate = db.query(AnnotationPlatformAccount.id).filter(
        AnnotationPlatformAccount.platform_id == platform_id,
        AnnotationPlatformAccount.login_account_normalized == normalized_account,
    )
    if account_id:
        duplicate = duplicate.filter(AnnotationPlatformAccount.id != account_id)
    if duplicate.first():
        raise ValueError("当前平台已存在相同登录账号")


def _apply_account(db: Session, payload, created_by: UUID | None, account_id: UUID | None = None, *, enforce_assignment_state: bool = True):
    platform = db.get(AnnotationPlatform, payload.platform_id)
    if not platform:
        raise ValueError("标注平台不存在")
    row = db.get(AnnotationPlatformAccount, account_id) if account_id else AnnotationPlatformAccount(platform_id=payload.platform_id, created_by=created_by)
    if account_id and not row:
        return None
    if account_id and row.platform_id != payload.platform_id:
        raise ValueError("账号创建后不能更换平台")
    owner_id = payload.owner_id or (getattr(row, "owner_id", None) if account_id else created_by)
    if payload.owner_id and not db.get(AppUser, owner_id):
        raise ValueError("负责人不存在")
    row.owner_id = owner_id
    if payload.parent_account_id:
        parent = db.get(AnnotationPlatformAccount, payload.parent_account_id)
        if not parent or parent.platform_id != payload.platform_id or parent.id == account_id:
            raise ValueError("主账号必须属于同一平台且不能指向自身")
    login_account = payload.login_account.strip() if payload.login_account else None
    password = payload.password if payload.password else None
    previous_password = row.password
    if not account_id and bool(login_account) != bool(password):
        raise ValueError("登录账号和密码必须同时填写")
    if login_account:
        _ensure_unique_login(db, payload.platform_id, login_account, account_id)
        row.login_account = login_account
        row.login_account_normalized = login_account.casefold()
    if password and password != previous_password:
        if previous_password:
            db.add(AnnotationAccountPasswordHistory(
                account_id=row.id, password=previous_password,
                effective_from=row.password_updated_at or row.created_at or datetime.now(), changed_by=created_by,
            ))
        row.password = password
        row.password_updated_at = datetime.now()
    if payload.registration_status == "registered" and (not row.login_account or not row.password):
        raise ValueError("已注册账号必须填写登录账号和密码")
    has_active_assignment = bool(account_id and db.query(AnnotationAccountAssignment.id).filter(
        AnnotationAccountAssignment.account_id == account_id,
        AnnotationAccountAssignment.released_on.is_(None),
        AnnotationAccountAssignment.person_id.is_not(None),
    ).first())
    if enforce_assignment_state:
        if has_active_assignment and payload.account_status != "assigned":
            raise ValueError("账号仍在分配中，请先释放后再修改账号状态")
        if not has_active_assignment and payload.account_status == "assigned":
            raise ValueError("只有完成分配后账号状态才能设为已分配")
    row.parent_account_id = payload.parent_account_id
    row.nickname = (payload.nickname or "").strip() or None
    row.account_status = payload.account_status
    row.registration_status = payload.registration_status
    row.account_source = payload.account_source
    row.expires_on = payload.expires_on
    row.remarks = (payload.remarks or "").strip() or None
    row.custom_values = validate_custom_values(
        db, "account", None, payload.custom_values, row.custom_values if account_id else None,
    )
    if not account_id:
        row.sequence_no = payload.sequence_no or _next_sequence(db, AnnotationPlatformAccount, AnnotationPlatformAccount.platform_id == payload.platform_id)
        db.add(row)
    elif payload.sequence_no:
        row.sequence_no = payload.sequence_no
    row.updated_at = datetime.now()
    return row


def save_account(db: Session, payload, created_by: UUID | None, account_id: UUID | None = None):
    row = _apply_account(db, payload, created_by, account_id)
    if not row:
        return None
    db.commit()
    refreshed = _account_query(db, platform_id=payload.platform_id).filter(AnnotationPlatformAccount.id == row.id).one()
    return _account_dict(refreshed)


def delete_account(db: Session, account_id: UUID) -> bool:
    row = db.get(AnnotationPlatformAccount, account_id)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _validate_assignment_languages(db: Session, project_id: UUID | None, language_item_ids) -> list[UUID]:
    language_ids = list(dict.fromkeys(language_item_ids))
    if language_ids and not project_id:
        raise ValueError("选择语种时必须指定项目")
    if language_ids:
        found = {value for (value,) in db.query(AnnotationProjectLanguageItem.id).filter(
            AnnotationProjectLanguageItem.project_id == project_id,
            AnnotationProjectLanguageItem.id.in_(language_ids),
        ).all()}
        if found != set(language_ids):
            raise ValueError("分配语种必须属于所选项目")
    return language_ids


def _validate_annotator_assignment(
    db: Session,
    *,
    person_id: UUID,
    project_id: UUID | None,
    language_ids: list[UUID],
    exclude_account_id: UUID | None = None,
) -> None:
    capability = db.query(ResourceCapability.id).filter(
        ResourceCapability.person_id == person_id,
        ResourceCapability.capability_type == "annotation",
        ResourceCapability.status == "active",
    ).first()
    if not capability:
        raise ValueError("所选人员不是有效的标注员")
    active_assignment = db.query(AnnotationAccountAssignment.id).filter(
        AnnotationAccountAssignment.person_id == person_id,
        AnnotationAccountAssignment.released_on.is_(None),
    )
    if exclude_account_id:
        active_assignment = active_assignment.filter(
            AnnotationAccountAssignment.account_id != exclude_account_id
        )
    if active_assignment.first():
        raise ValueError("该标注员已绑定其他有效账号，请先释放原账号")

    if not language_ids:
        return

    language_items = db.query(AnnotationProjectLanguageItem).filter(
        AnnotationProjectLanguageItem.id.in_(language_ids)
    ).all()
    skill_keys = {
        (row.source_language_id, row.target_language_id)
        for row in db.query(ResourceAnnotationLanguageSkill).filter(
            ResourceAnnotationLanguageSkill.person_id == person_id
        ).all()
    }
    missing_labels = [
        item.display for item in language_items
        if (item.source_language_id, item.target_language_id) not in skill_keys
    ]
    if missing_labels:
        raise ValueError(f"所选标注员未配置以下标注语言方向：{'、'.join(missing_labels)}")

def list_annotator_occupancy(db: Session, project_id: UUID | None = None):
    rows = db.query(
        AnnotationAccountAssignment.person_id,
        AnnotationAccountAssignment.account_id,
        AnnotationAccountAssignment.project_id,
        AnnotationAccountAssignmentLanguage.language_item_id,
    ).outerjoin(
        AnnotationAccountAssignmentLanguage,
        AnnotationAccountAssignmentLanguage.assignment_id == AnnotationAccountAssignment.id,
    ).filter(
        AnnotationAccountAssignment.released_on.is_(None),
        AnnotationAccountAssignment.person_id.is_not(None),
    )
    if project_id:
        rows = rows.filter(AnnotationAccountAssignment.project_id == project_id)
    rows = rows.all()
    return [
        {
            "person_id": row.person_id,
            "account_id": row.account_id,
            "project_id": row.project_id,
            "language_item_id": row.language_item_id,
        }
        for row in rows
    ]


def _apply_assignment(db: Session, account: AnnotationPlatformAccount, payload, assigned_by: UUID | None):
    if account.account_status in {"suspended", "banned", "retired"}:
        raise ValueError("暂停、封禁或退役账号不能分配")
    if db.query(AnnotationAccountAssignment.id).filter(AnnotationAccountAssignment.account_id == account.id, AnnotationAccountAssignment.released_on.is_(None)).first():
        raise ValueError("账号当前已分配，请先释放")
    if not db.get(ResourcePerson, payload.person_id):
        raise ValueError("标注人员不存在")
    if not payload.project_id:
        raise ValueError("绑定标注员时必须选择项目")
    project = db.get(AnnotationProject, payload.project_id) if payload.project_id else None
    if payload.project_id and not project:
        raise ValueError("标注项目不存在")
    if project and project.client_id != account.platform.client_id:
        raise ValueError("账号平台客户与标注项目客户不一致")
    language_ids = _validate_assignment_languages(db, payload.project_id, payload.language_item_ids)
    if not language_ids:
        raise ValueError("绑定标注员时必须选择语言方向")
    _validate_annotator_assignment(
        db,
        person_id=payload.person_id,
        project_id=payload.project_id,
        language_ids=language_ids,
        exclude_account_id=account.id,
    )
    raw_custom_values = getattr(payload, "custom_values", {}) or {}
    validate_image_value_ownership(db, payload.project_id, raw_custom_values, assigned_by)
    row = AnnotationAccountAssignment(
        account_id=account.id, person_id=payload.person_id, project_id=payload.project_id,
        assigned_on=payload.assigned_on, assignment_note=(payload.assignment_note or "").strip() or None,
        assigned_by=assigned_by,
        custom_values=validate_custom_values(
            db, "account_assignment", payload.project_id,
            raw_custom_values, None,
        ),
    )
    row.languages = [AnnotationAccountAssignmentLanguage(language_item_id=value) for value in language_ids]
    db.add(row)
    account.account_status = "assigned"
    account.updated_at = datetime.now()
    return row


def assign_account(db: Session, account_id: UUID, payload, assigned_by: UUID | None):
    account = db.get(AnnotationPlatformAccount, account_id)
    if not account:
        return None
    row = _apply_assignment(db, account, payload, assigned_by)
    db.flush()
    sync_assignment_image_links(db, row.id, row.project_id, row.custom_values)
    db.commit()
    refreshed = db.query(AnnotationAccountAssignment).options(
        joinedload(AnnotationAccountAssignment.person), joinedload(AnnotationAccountAssignment.project),
        selectinload(AnnotationAccountAssignment.languages).joinedload(AnnotationAccountAssignmentLanguage.language_item),
    ).filter(AnnotationAccountAssignment.id == row.id).one()
    return _assignment_dict(refreshed)


def _apply_release(db: Session, account: AnnotationPlatformAccount, payload):
    assignment = db.query(AnnotationAccountAssignment).filter(
        AnnotationAccountAssignment.account_id == account.id,
        AnnotationAccountAssignment.released_on.is_(None),
    ).first()
    if not assignment:
        raise ValueError("账号当前未分配")
    if payload.released_on < assignment.assigned_on:
        raise ValueError("释放日期不能早于分配日期")
    assignment.released_on = payload.released_on
    assignment.release_reason = payload.release_reason
    if payload.assignment_note is not None:
        assignment.assignment_note = payload.assignment_note.strip() or None
    assignment.updated_at = datetime.now()
    if account.account_status == "assigned":
        account.account_status = "available"
    account.updated_at = datetime.now()
    return assignment


def release_account(db: Session, account_id: UUID, payload):
    account = db.get(AnnotationPlatformAccount, account_id)
    if not account:
        return None
    assignment = _apply_release(db, account, payload)
    db.commit()
    return _assignment_dict(assignment)


def list_account_assignments(db: Session, account_id: UUID):
    rows = db.query(AnnotationAccountAssignment).options(
        joinedload(AnnotationAccountAssignment.person), joinedload(AnnotationAccountAssignment.project),
        selectinload(AnnotationAccountAssignment.languages).joinedload(AnnotationAccountAssignmentLanguage.language_item),
    ).filter(AnnotationAccountAssignment.account_id == account_id).order_by(AnnotationAccountAssignment.assigned_on.desc(), AnnotationAccountAssignment.created_at.desc()).all()
    return [_assignment_dict(row) for row in rows]


def get_account_person_profile(db: Session, person_id: UUID) -> dict | None:
    person = (
        db.query(ResourcePerson)
        .options(selectinload(ResourcePerson.annotation_profile))
        .filter(ResourcePerson.id == person_id)
        .first()
    )
    if not person:
        return None
    age = None
    if person.birth_date:
        today = date.today()
        age = today.year - person.birth_date.year - (
            (today.month, today.day) < (person.birth_date.month, person.birth_date.day)
        )
    profile = person.annotation_profile
    return {
        "id": person.id,
        "resource_code": person.resource_code,
        "full_name": person.full_name,
        "gender": person.gender,
        "birth_date": person.birth_date,
        "age": age,
        "native_place": person.native_place,
        "residence_address": person.residence_address,
        "dialects": list(person.dialects or []),
        "dialect_regions": list(person.dialect_regions or []),
        "nationality": person.nationality,
        "ethnicity": person.ethnicity,
        "cooperation_type": person.cooperation_type,
        "status": person.status,
        "annotation_task_types": list(profile.task_types or []) if profile else [],
        "annotation_data_modalities": list(profile.data_modalities or []) if profile else [],
        "annotation_tools": list(profile.tools or []) if profile else [],
        "annotation_quality_score": profile.quality_score if profile else None,
        "annotation_remarks": profile.remarks if profile else None,
    }


def reveal_credential(db: Session, account_id: UUID, user: AppUser, access_reason: str | None = None, client_ip: str | None = None):
    row = db.get(AnnotationPlatformAccount, account_id)
    if not row:
        return None
    if not row.login_account or not row.password:
        raise ValueError("账号尚未设置完整凭据")
    cleartext = {
        "login_account": row.login_account,
        "password": row.password,
    }
    db.add(AnnotationCredentialAccessLog(
        account_id=account_id, user_id=user.id, access_reason=(access_reason or "").strip() or None,
        client_ip=client_ip,
    ))
    db.commit()
    logger.info("credential_reveal user_id=%s account_id=%s", user.id, row.id)
    return cleartext


def reveal_credentials_batch(db: Session, account_ids: list[UUID], user: AppUser, access_reason: str | None = None, client_ip: str | None = None):
    unique_ids = list(dict.fromkeys(account_ids))
    rows = db.query(AnnotationPlatformAccount).filter(AnnotationPlatformAccount.id.in_(unique_ids)).all()
    row_map = {row.id: row for row in rows}
    result = []
    for account_id in unique_ids:
        row = row_map.get(account_id)
        if not row:
            continue
        db.add(AnnotationCredentialAccessLog(
            account_id=account_id, user_id=user.id,
            access_reason=(access_reason or "").strip() or None, client_ip=client_ip,
        ))
        result.append({"id": row.id, "login_account": row.login_account, "password": row.password})
    db.commit()
    logger.info("credential_batch_reveal user_id=%s account_count=%s", user.id, len(result))
    return result


def _active_assignment_for_update(db: Session, account_id: UUID):
    return db.query(AnnotationAccountAssignment).options(
        selectinload(AnnotationAccountAssignment.languages),
    ).filter(
        AnnotationAccountAssignment.account_id == account_id,
        AnnotationAccountAssignment.released_on.is_(None),
    ).first()


def batch_save_accounts(db: Session, client_id: UUID, items, user_id: UUID | None):
    processed = []
    seen_keys = set()
    seen_assignment_keys = set()
    for item in items:
        if item.row_key in seen_keys:
            processed.append((item.row_key, None, "批量数据中存在重复行标识"))
            continue
        seen_keys.add(item.row_key)
        try:
            with db.begin_nested():
                platform = db.get(AnnotationPlatform, item.account.platform_id)
                if not platform or platform.client_id != client_id:
                    raise ValueError("所选平台不属于当前客户")
                if item.project_id and not item.language_item_ids:
                    raise ValueError("选择项目时必须同时选择账号适用语言")
                if item.language_item_ids and not item.project_id:
                    raise ValueError("选择语种时必须同时选择项目")
                if item.person_id and not item.project_id:
                    raise ValueError("绑定标注员时必须选择项目")
                if item.person_id and not item.language_item_ids:
                    raise ValueError("绑定标注员时必须选择语言方向")
                project = db.get(AnnotationProject, item.project_id) if item.project_id else None
                if item.project_id and not project:
                    raise ValueError("标注项目不存在")
                if project and project.client_id != platform.client_id:
                    raise ValueError("账号平台客户与标注项目客户不一致")
                desired_languages = _validate_assignment_languages(
                    db, item.project_id, item.language_item_ids,
                )
                assignment_keys = {
                    (item.person_id, item.project_id, language_id)
                    for language_id in item.language_item_ids
                } if item.person_id else set()
                if assignment_keys & seen_assignment_keys:
                    raise ValueError("同一批次中，该标注员已在当前项目的所选语言方向绑定其他账号")

                account = _apply_account(
                    db, item.account, user_id, item.id, enforce_assignment_state=False,
                )
                if not account:
                    raise ValueError("平台账号不存在")
                db.flush()
                active = _active_assignment_for_update(db, account.id)

                if not item.project_id:
                    if active:
                        _apply_release(db, account, SimpleNamespace(
                            released_on=date.today(), release_reason="other",
                            assignment_note="在线表格清除项目分配",
                        ))
                        # SessionLocal 关闭了 autoflush；先落库再复查，避免把已解除账号误判为仍在分配。
                        db.flush()
                elif active and active.person_id == item.person_id and active.project_id == item.project_id:
                    current_languages = {row.language_item_id for row in active.languages}
                    if current_languages != set(desired_languages):
                        _validate_assignment_languages(db, item.project_id, desired_languages)
                        if item.person_id:
                            _validate_annotator_assignment(
                                db,
                                person_id=item.person_id,
                                project_id=item.project_id,
                                language_ids=desired_languages,
                                exclude_account_id=account.id,
                            )
                        active.languages = [
                            AnnotationAccountAssignmentLanguage(language_item_id=value)
                            for value in desired_languages
                        ]
                        active.updated_at = datetime.now()
                    validate_image_value_ownership(
                        db, item.project_id, item.assignment_custom_values,
                        user_id, active.custom_values,
                    )
                    active.custom_values = validate_custom_values(
                        db, "account_assignment", item.project_id,
                        item.assignment_custom_values, active.custom_values,
                    )
                else:
                    if active:
                        _apply_release(db, account, SimpleNamespace(
                            released_on=date.today(), release_reason="reassigned",
                            assignment_note="在线表格重新分配",
                        ))
                        db.flush()
                    account.account_status = "available"
                    if item.person_id:
                        _apply_assignment(db, account, SimpleNamespace(
                            person_id=item.person_id, project_id=item.project_id,
                            assigned_on=date.today(), assignment_note="在线表格分配",
                            language_item_ids=desired_languages,
                            custom_values=item.assignment_custom_values,
                        ), user_id)
                    # 未选择标注员时账号保持“可用”，不创建 person_id=NULL 的伪分配。
                    # 分配自定义字段与适用语言只有在真实人员分配建立后才有业务含义。
                    db.flush()

                active_after_save = _active_assignment_for_update(db, account.id)
                if active_after_save and item.project_id:
                    sync_assignment_image_links(
                        db,
                        active_after_save.id,
                        item.project_id,
                        active_after_save.custom_values,
                    )
                has_person_assignment = bool(active_after_save and active_after_save.person_id)
                account.account_status = "assigned" if has_person_assignment else (
                    "available" if item.account.account_status == "assigned" else item.account.account_status
                )
                account.updated_at = datetime.now()
                db.flush()
                seen_assignment_keys.update(assignment_keys)
                processed.append((item.row_key, account.id, None))
        except (ValueError, IntegrityError) as exc:
            message = str(exc.orig) if isinstance(exc, IntegrityError) else str(exc)
            processed.append((item.row_key, None, message))

    db.commit()
    results = []
    for row_key, account_id, error in processed:
        if error:
            results.append({"row_key": row_key, "success": False, "error": error})
            continue
        refreshed = _account_query(db).filter(AnnotationPlatformAccount.id == account_id).one()
        results.append({"row_key": row_key, "success": True, "account": _account_dict(refreshed)})
    return {"results": results}


def _account_stats_query(db: Session, client_id: UUID | None = None, expiring_days: int = 30):
    deadline = date.today() + timedelta(days=expiring_days)
    query = db.query(
        AnnotationPlatform.id.label("platform_id"), AnnotationPlatform.platform_name,
        AnnotationPlatform.platform_url, func.count(AnnotationPlatformAccount.id).label("total"),
        func.sum(case((AnnotationPlatformAccount.account_status == "available", 1), else_=0)).label("available"),
        func.sum(case((AnnotationPlatformAccount.account_status == "assigned", 1), else_=0)).label("assigned"),
        func.sum(case((AnnotationPlatformAccount.account_status == "suspended", 1), else_=0)).label("suspended"),
        func.sum(case((AnnotationPlatformAccount.account_status == "banned", 1), else_=0)).label("banned"),
        func.sum(case((AnnotationPlatformAccount.account_status == "retired", 1), else_=0)).label("retired"),
        func.sum(case((and_(AnnotationPlatformAccount.expires_on.is_not(None), AnnotationPlatformAccount.expires_on <= deadline, AnnotationPlatformAccount.expires_on >= date.today()), 1), else_=0)).label("expiring_soon"),
    ).outerjoin(AnnotationPlatformAccount, AnnotationPlatformAccount.platform_id == AnnotationPlatform.id)
    if client_id:
        query = query.filter(AnnotationPlatform.client_id == client_id)
    return query.group_by(AnnotationPlatform.id).order_by(AnnotationPlatform.sequence_no)


def account_stats(db: Session, client_id: UUID | None = None, expiring_days: int = 30):
    rows = _account_stats_query(db, client_id, expiring_days).all()
    return [{
        "platform_id": row.platform_id, "platform_name": row.platform_name,
        "platform_url": row.platform_url, "total": int(row.total or 0),
        "available": int(row.available or 0), "assigned": int(row.assigned or 0),
        "suspended": int(row.suspended or 0), "banned": int(row.banned or 0),
        "retired": int(row.retired or 0), "expiring_soon": int(row.expiring_soon or 0),
    } for row in rows]


def list_person_accounts(db: Session, person_id: UUID, include_history: bool = False, reveal: bool = False):
    if include_history:
        ids = db.query(AnnotationAccountAssignment.account_id).filter(AnnotationAccountAssignment.person_id == person_id)
        rows = _account_query(db).filter(AnnotationPlatformAccount.id.in_(ids)).all()
        return [_account_dict(row, reveal=reveal) for row in rows]
    return list_accounts(db, person_id=person_id, skip=0, limit=500, reveal=reveal)


def release_all_person_accounts(db: Session, person_id: UUID, payload):
    rows = db.query(AnnotationAccountAssignment).filter(
        AnnotationAccountAssignment.person_id == person_id,
        AnnotationAccountAssignment.released_on.is_(None),
    ).all()
    for assignment in rows:
        if payload.released_on < assignment.assigned_on:
            raise ValueError("释放日期不能早于分配日期")
        assignment.released_on = payload.released_on
        assignment.release_reason = payload.release_reason
        if payload.assignment_note is not None:
            assignment.assignment_note = payload.assignment_note.strip() or None
        assignment.updated_at = datetime.now()
        account = assignment.account
        if account.account_status == "assigned":
            account.account_status = "available"
            account.updated_at = datetime.now()
    db.commit()
    return len(rows)


def _validate_trial_member(
    db: Session, project_id: UUID, person_id: UUID,
    account_id: UUID | None = None, *, language_item_id: UUID | None = None,
):
    project = db.get(AnnotationProject, project_id)
    if not project:
        raise ValueError("标注项目不存在")

    capability = db.query(ResourceCapability.id).filter(
        ResourceCapability.person_id == person_id,
        ResourceCapability.capability_type == "annotation",
        ResourceCapability.status == "active",
    ).first()
    if not capability:
        raise ValueError("所选人员不是有效的标注员")

    project_language_items = db.query(
        AnnotationProjectLanguageItem.id,
        AnnotationProjectLanguageItem.source_language_id,
        AnnotationProjectLanguageItem.target_language_id,
    ).filter(
        AnnotationProjectLanguageItem.project_id == project_id
    ).all()
    if project_language_items:
        selected_language_items = project_language_items
        if language_item_id is not None:
            selected_language_items = [
                item for item in project_language_items if item[0] == language_item_id
            ]
            if not selected_language_items:
                raise ValueError("请选择当前项目的语言方向")
        required_language_ids = {
            value for item in selected_language_items for value in item[1:3]
            if value is not None
        }
        person_language_ids = set()
        person_language_rows = db.query(ResourceAnnotationLanguageSkill).filter(
            ResourceAnnotationLanguageSkill.person_id == person_id
        ).all()
        for row in person_language_rows:
            values = (
                (row.source_language_id, row.target_language_id)
                if hasattr(row, "source_language_id") else row[0:2]
            )
            person_language_ids.update(value for value in values if value is not None)
        if required_language_ids.isdisjoint(person_language_ids):
            raise ValueError("所选标注员语言方向与项目语种不匹配（需掌握其中任一语种）")

    if not account_id:
        return
    account = db.get(AnnotationPlatformAccount, account_id)
    assignment = db.query(AnnotationAccountAssignment).filter(
        AnnotationAccountAssignment.account_id == account_id,
        AnnotationAccountAssignment.person_id == person_id,
        AnnotationAccountAssignment.project_id == project_id,
        AnnotationAccountAssignment.released_on.is_(None),
    ).first()
    if not account or not assignment:
        raise ValueError("平台账号必须是“标注员账号”中该项目与标注员当前绑定的账号")


def _trial_dict(db: Session, row: AnnotationTrialRecord) -> dict:
    person = db.get(ResourcePerson, row.person_id)
    project = db.get(AnnotationProject, row.project_id)
    account = db.get(AnnotationPlatformAccount, row.platform_account_id) if row.platform_account_id else None
    platform = db.get(AnnotationPlatform, account.platform_id) if account else None
    language_item = db.get(AnnotationProjectLanguageItem, row.language_item_id) if row.language_item_id else None
    latest_follow_up = db.query(AnnotationTrialFollowUp).filter(
        AnnotationTrialFollowUp.trial_id == row.id
    ).order_by(AnnotationTrialFollowUp.created_at.desc(), AnnotationTrialFollowUp.id.desc()).first()
    latest_user = db.get(AppUser, latest_follow_up.created_by) if latest_follow_up and latest_follow_up.created_by else None
    follow_up_count = db.query(func.count(AnnotationTrialFollowUp.id)).filter(
        AnnotationTrialFollowUp.trial_id == row.id
    ).scalar() or 0
    return {key: getattr(row, key) for key in (
        "id", "project_id", "person_id", "language_item_id", "platform_account_id", "round_no", "sequence_no",
        "activity_type", "duty_role", "candidate_stage", "willingness_level", "willingness_text",
        "quote_amount", "quote_currency", "billing_unit", "started_at", "deadline_at", "submitted_at",
        "trial_status", "trial_result", "result_note", "cooperation_level", "cooperation_note",
        "punctuality_level", "punctuality_note", "overall_score", "manager_comment", "custom_values",
        "created_by", "created_at", "updated_at"
    )} | {
        "person_name": getattr(person, "full_name", None),
        "resource_code": getattr(person, "resource_code", None),
        "project_order_no": getattr(project, "order_no", None),
        "project_name": getattr(project, "project_name", None),
        "project_status": getattr(project, "project_status", None),
        "client_short_name": getattr(project, "client_short_name", None),
        "platform_name": getattr(platform, "platform_name", None),
        "platform_account_nickname": getattr(account, "nickname", None),
        "language_display": getattr(language_item, "display", None),
        "source_language_id": getattr(language_item, "source_language_id", None),
        "target_language_id": getattr(language_item, "target_language_id", None),
        "latest_follow_up_by_name": (latest_user.full_name or latest_user.username) if latest_user else None,
        "latest_follow_up_at": getattr(latest_follow_up, "created_at", None),
        "latest_follow_up_content": getattr(latest_follow_up, "content", None),
        "follow_up_count": int(follow_up_count),
    }


def _trial_query(
    db: Session, project_id: UUID | None = None, keyword: str | None = None,
    trial_status: str | None = None, person_id: UUID | None = None,
    language_item_id: UUID | None = None, activity_type: str | None = None,
    duty_role: str | None = None, candidate_stage: str | None = None,
    trial_result: str | None = None,
):
    query = (
        db.query(AnnotationTrialRecord)
        .join(ResourcePerson, ResourcePerson.id == AnnotationTrialRecord.person_id)
        .join(AnnotationProject, AnnotationProject.id == AnnotationTrialRecord.project_id)
    )
    if project_id:
        query = query.filter(AnnotationTrialRecord.project_id == project_id)
    normalized_keyword = (keyword or "").strip()
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(ResourcePerson.resource_code, _search_part),
            keyword_ilike(ResourcePerson.full_name, _search_part),
            keyword_ilike(AnnotationTrialRecord.willingness_text, _search_part),
            keyword_ilike(AnnotationTrialRecord.result_note, _search_part),
            keyword_ilike(AnnotationProject.order_no, _search_part),
            keyword_ilike(AnnotationProject.project_name, _search_part),
        ), pattern))
    if trial_status:
        query = query.filter(AnnotationTrialRecord.trial_status == trial_status)
    if person_id:
        query = query.filter(AnnotationTrialRecord.person_id == person_id)
    if language_item_id:
        query = query.filter(AnnotationTrialRecord.language_item_id == language_item_id)
    if activity_type:
        query = query.filter(AnnotationTrialRecord.activity_type == activity_type)
    if duty_role:
        query = query.filter(AnnotationTrialRecord.duty_role == duty_role)
    if candidate_stage:
        query = query.filter(AnnotationTrialRecord.candidate_stage == candidate_stage)
    if trial_result:
        query = query.filter(AnnotationTrialRecord.trial_result == trial_result)
    return query


def list_trials(
    db: Session, project_id: UUID | None = None, skip: int = 0, limit: int = 100,
    keyword: str | None = None, trial_status: str | None = None,
    person_id: UUID | None = None, language_item_id: UUID | None = None,
    activity_type: str | None = None, duty_role: str | None = None,
    candidate_stage: str | None = None, trial_result: str | None = None,
):
    rows = _trial_query(
        db, project_id, keyword, trial_status, person_id, language_item_id,
        activity_type, duty_role, candidate_stage, trial_result,
    ).order_by(AnnotationTrialRecord.updated_at.desc(), AnnotationTrialRecord.round_no, AnnotationTrialRecord.sequence_no).offset(skip).limit(limit).all()
    return [_trial_dict(db, row) for row in rows]


def count_trials(
    db: Session, project_id: UUID | None = None, keyword: str | None = None,
    trial_status: str | None = None, person_id: UUID | None = None,
    language_item_id: UUID | None = None, activity_type: str | None = None,
    duty_role: str | None = None, candidate_stage: str | None = None,
    trial_result: str | None = None,
) -> int:
    return _trial_query(
        db, project_id, keyword, trial_status, person_id, language_item_id,
        activity_type, duty_role, candidate_stage, trial_result,
    ).count()


def get_trial_summary(db: Session, project_id: UUID) -> dict:
    if not db.get(AnnotationProject, project_id):
        raise ValueError("标注项目不存在")
    rows = db.query(AnnotationTrialRecord).filter(
        AnnotationTrialRecord.project_id == project_id
    ).all()
    grouped: dict[UUID | None, dict] = {}
    contacted_stages = {"contacted", "pending_confirmation", "confirmed", "in_progress", "submitted", "reviewed", "withdrawn"}
    confirmed_stages = {"confirmed", "in_progress", "submitted", "reviewed"}
    submitted_stages = {"submitted", "reviewed"}
    for row in rows:
        item = grouped.setdefault(row.language_item_id, {
            "language_item_id": row.language_item_id,
            "candidate_count": 0,
            "contacted_count": 0,
            "confirmed_count": 0,
            "submitted_count": 0,
            "passed_count": 0,
        })
        item["candidate_count"] += 1
        item["contacted_count"] += int(row.candidate_stage in contacted_stages)
        item["confirmed_count"] += int(row.candidate_stage in confirmed_stages)
        item["submitted_count"] += int(row.candidate_stage in submitted_stages)
        item["passed_count"] += int(row.trial_result == "passed")
    return {"project_id": project_id, "total": len(rows), "items": list(grouped.values())}


def save_trial(db: Session, payload, created_by: UUID | None, trial_id: UUID | None = None):
    _validate_trial_member(
        db, payload.project_id, payload.person_id,
        payload.platform_account_id, language_item_id=payload.language_item_id,
    )
    # 同一项目的序号分配串行执行，避免并发新增读到相同的最大序号。
    db.query(AnnotationProject.id).filter(
        AnnotationProject.id == payload.project_id,
    ).with_for_update().first()
    row = db.get(AnnotationTrialRecord, trial_id) if trial_id else AnnotationTrialRecord(project_id=payload.project_id, created_by=created_by)
    if trial_id and not row:
        return None
    if trial_id and row.project_id != payload.project_id:
        raise ValueError("试标记录创建后不能更换项目")
    previous_round = row.round_no if trial_id else None
    duplicate = db.query(AnnotationTrialRecord.id).filter(
        AnnotationTrialRecord.project_id == payload.project_id,
        AnnotationTrialRecord.person_id == payload.person_id,
        AnnotationTrialRecord.language_item_id.is_(None) if payload.language_item_id is None else AnnotationTrialRecord.language_item_id == payload.language_item_id,
        AnnotationTrialRecord.activity_type == payload.activity_type,
        AnnotationTrialRecord.duty_role == payload.duty_role,
        AnnotationTrialRecord.round_no == payload.round_no,
        AnnotationTrialRecord.id != trial_id if trial_id else True,
    ).first()
    if duplicate:
        raise ValueError("该人员在相同语言方向、业务类型、职责和轮次下已存在记录")
    data = payload.model_dump(exclude={"sequence_no", "custom_values"})
    stage_status_map = {
        "backup": "pending", "contacted": "pending", "pending_confirmation": "pending",
        "confirmed": "pending", "in_progress": "in_progress", "submitted": "submitted",
        "reviewed": "completed", "withdrawn": "cancelled",
    }
    data["trial_status"] = stage_status_map[payload.candidate_stage]
    for key, value in data.items():
        setattr(row, key, value)
    row.custom_values = validate_custom_values(
        db, "trial", payload.project_id, payload.custom_values,
        row.custom_values if trial_id else None,
    )
    if not trial_id or previous_round != payload.round_no:
        # 编辑轮次时，旧轮次的序号不能直接复用到新轮次。
        row.sequence_no = (payload.sequence_no if not trial_id else None) or _next_sequence(db, AnnotationTrialRecord, AnnotationTrialRecord.project_id == payload.project_id, AnnotationTrialRecord.round_no == payload.round_no)
    elif payload.sequence_no:
        row.sequence_no = payload.sequence_no
    row.updated_at = datetime.now()
    if not trial_id:
        db.add(row)
    db.commit()
    db.refresh(row)
    return _trial_dict(db, row)


def delete_trial(db: Session, trial_id: UUID) -> bool:
    row = db.get(AnnotationTrialRecord, trial_id)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _strategy_dict(row: AnnotationTrialStrategy, language_item: AnnotationProjectLanguageItem | None = None) -> dict:
    rate = float(row.conversion_rate)
    return {
        "id": row.id,
        "project_id": row.project_id,
        "language_item_id": row.language_item_id,
        "planned_headcount": row.planned_headcount,
        "conversion_rate": row.conversion_rate,
        "strategy_note": row.strategy_note,
        "language_display": language_item.display if language_item else None,
        "suggested_contact_count": math.ceil(row.planned_headcount / rate),
        "updated_by": row.updated_by,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_trial_strategies(db: Session, project_id: UUID) -> list[dict]:
    project = db.get(AnnotationProject, project_id)
    if not project:
        raise ValueError("标注项目不存在")
    language_items = db.query(AnnotationProjectLanguageItem).filter(
        AnnotationProjectLanguageItem.project_id == project_id
    ).order_by(AnnotationProjectLanguageItem.sequence_no).all()
    existing = {
        row.language_item_id: row for row in db.query(AnnotationTrialStrategy).filter(
            AnnotationTrialStrategy.project_id == project_id
        ).all()
    }
    result = []
    for language_item in language_items:
        row = existing.get(language_item.id)
        if row is None:
            result.append({
                "id": None,
                "project_id": project_id,
                "language_item_id": language_item.id,
                "planned_headcount": 1,
                "conversion_rate": 0.1,
                "strategy_note": None,
                "language_display": language_item.display,
                "suggested_contact_count": 10,
                "updated_by": None,
                "created_at": datetime.now(),
                "updated_at": datetime.now(),
            })
        else:
            result.append(_strategy_dict(row, language_item))
    return result


def save_trial_strategies(db: Session, project_id: UUID, payload, updated_by: UUID | None) -> list[dict]:
    project = db.get(AnnotationProject, project_id)
    if not project:
        raise ValueError("标注项目不存在")
    language_items = {
        item.id: item for item in db.query(AnnotationProjectLanguageItem).filter(
            AnnotationProjectLanguageItem.project_id == project_id
        ).all()
    }
    payload_ids = {item.language_item_id for item in payload.items}
    if not payload_ids.issubset(language_items):
        raise ValueError("人数策略包含不属于当前项目的语言方向")
    existing = {
        row.language_item_id: row for row in db.query(AnnotationTrialStrategy).filter(
            AnnotationTrialStrategy.project_id == project_id
        ).all()
    }
    now = datetime.now()
    for item in payload.items:
        row = existing.get(item.language_item_id)
        if row is None:
            row = AnnotationTrialStrategy(
                project_id=project_id, language_item_id=item.language_item_id,
                created_at=now,
            )
            db.add(row)
            existing[item.language_item_id] = row
        row.planned_headcount = item.planned_headcount
        row.conversion_rate = item.conversion_rate
        row.strategy_note = (item.strategy_note or "").strip() or None
        row.updated_by = updated_by
        row.updated_at = now
    db.commit()
    rows = db.query(AnnotationTrialStrategy).filter(
        AnnotationTrialStrategy.project_id == project_id
    ).order_by(AnnotationTrialStrategy.language_item_id).all()
    return [_strategy_dict(row, language_items.get(row.language_item_id)) for row in rows]


def _follow_up_dict(db: Session, row: AnnotationTrialFollowUp) -> dict:
    user = db.get(AppUser, row.created_by) if row.created_by else None
    return {
        "id": row.id,
        "trial_id": row.trial_id,
        "follow_up_type": row.follow_up_type,
        "content": row.content,
        "next_follow_up_at": row.next_follow_up_at,
        "created_by": row.created_by,
        "created_by_name": (user.full_name or user.username) if user else None,
        "created_at": row.created_at,
    }


def list_trial_follow_ups(db: Session, trial_id: UUID) -> list[dict]:
    if not db.get(AnnotationTrialRecord, trial_id):
        raise ValueError("试标/试采记录不存在")
    rows = db.query(AnnotationTrialFollowUp).filter(
        AnnotationTrialFollowUp.trial_id == trial_id
    ).order_by(AnnotationTrialFollowUp.created_at.desc(), AnnotationTrialFollowUp.id.desc()).all()
    return [_follow_up_dict(db, row) for row in rows]


def create_trial_follow_up(db: Session, trial_id: UUID, payload, created_by: UUID | None) -> dict:
    trial = db.get(AnnotationTrialRecord, trial_id)
    if not trial:
        raise ValueError("试标/试采记录不存在")
    row = AnnotationTrialFollowUp(
        trial_id=trial_id,
        follow_up_type=payload.follow_up_type,
        content=payload.content,
        next_follow_up_at=payload.next_follow_up_at,
        created_by=created_by,
    )
    db.add(row)
    trial.updated_at = datetime.now()
    db.commit()
    db.refresh(row)
    return _follow_up_dict(db, row)


def save_assignee_rate(db: Session, assignee_id: UUID, payload):
    from annotation_service import _lock_annotation_order_numbers, get_annotation_project
    from annotation_inheritance_service import snapshot, finish_inline_change
    _lock_annotation_order_numbers(db)
    if not db.get(AnnotationProjectAssignee, assignee_id):
        return None
    assignee = db.get(AnnotationProjectAssignee, assignee_id)
    db.query(AnnotationProject).filter_by(id=assignee.project_id).with_for_update().populate_existing().first()
    project = get_annotation_project(db, assignee.project_id)
    before = snapshot(project)
    row = db.query(AnnotationAssigneeRate).filter(AnnotationAssigneeRate.assignee_id == assignee_id).first()
    if not row:
        row = AnnotationAssigneeRate(assignee_id=assignee_id)
        db.add(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_at = business_now().replace(tzinfo=None)
    assignee.rate = row
    finish_inline_change(db, project, before)
    db.commit()
    db.refresh(row)
    return row


def delete_assignee_rate(db: Session, assignee_id: UUID) -> bool:
    from annotation_service import _lock_annotation_order_numbers, get_annotation_project
    from annotation_inheritance_service import snapshot, finish_inline_change
    _lock_annotation_order_numbers(db)
    row = db.query(AnnotationAssigneeRate).filter(AnnotationAssigneeRate.assignee_id == assignee_id).first()
    if not row:
        return False
    assignee = db.get(AnnotationProjectAssignee, assignee_id)
    db.query(AnnotationProject).filter_by(id=assignee.project_id).with_for_update().populate_existing().first()
    project = get_annotation_project(db, assignee.project_id)
    before = snapshot(project)
    assignee.rate = None
    finish_inline_change(db, project, before)
    db.commit()
    return True


def _workflow_dict(row: AnnotationProjectAssignee) -> dict:
    rate = row.rate
    project = row.project
    return {
        "id": row.id,
        "project_id": row.project_id,
        "person_id": row.person_id,
        "sequence_no": row.sequence_no,
        "resource_code": row.resource_code,
        "person_name": row.person_name,
        "language_item_id": row.language_item_id,
        "language_display": row.language_item.display if row.language_item else None,
        "assignment_role": row.assignment_role,
        "audio_duration_value": row.audio_duration_value,
        "audio_duration_unit": row.audio_duration_unit,
        "amount": rate.amount if rate else None,
        "unit": rate.unit if rate else None,
        "currency": (rate.currency if rate else None) or "CNY",
        "custom_values": row.custom_values or {},
        "assignment_status": row.assignment_status,
        "quality_score": row.quality_score,
        "evaluation_note": row.evaluation_note,
        "project_order_no": project.order_no,
        "project_name": project.project_name,
        "project_status": project.project_status,
        "client_short_name": project.client_short_name,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_annotation_workflow(
    db: Session, project_id: UUID | None = None, language_item_id: UUID | None = None,
    keyword: str | None = None, assignment_role: str | None = None,
    assignment_status: str | None = None,
) -> list[dict]:
    query = (
        db.query(AnnotationProjectAssignee)
        .join(ResourcePerson, ResourcePerson.id == AnnotationProjectAssignee.person_id)
        .options(
            joinedload(AnnotationProjectAssignee.person),
            joinedload(AnnotationProjectAssignee.language_item),
            joinedload(AnnotationProjectAssignee.rate),
            joinedload(AnnotationProjectAssignee.project).joinedload(AnnotationProject.client),
            joinedload(AnnotationProjectAssignee.project).joinedload(AnnotationProject.sub_client),
        )
    )
    if project_id:
        query = query.filter(AnnotationProjectAssignee.project_id == project_id)
    if language_item_id:
        query = query.filter(AnnotationProjectAssignee.language_item_id == language_item_id)
    if assignment_role:
        query = query.filter(AnnotationProjectAssignee.assignment_role == assignment_role)
    if assignment_status:
        query = query.filter(AnnotationProjectAssignee.assignment_status == assignment_status)
    normalized_keyword = (keyword or "").strip()
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(ResourcePerson.resource_code, _search_part),
            keyword_ilike(ResourcePerson.full_name, _search_part),
            AnnotationProjectAssignee.project.has(keyword_ilike(AnnotationProject.order_no, _search_part)),
            AnnotationProjectAssignee.project.has(keyword_ilike(AnnotationProject.project_name, _search_part)),
        ), pattern))
    return [_workflow_dict(row) for row in query.order_by(AnnotationProjectAssignee.updated_at.desc(), AnnotationProjectAssignee.sequence_no).all()]


def save_annotation_workflow(
    db: Session, project_id: UUID, payload, assignee_id: UUID | None = None,
) -> dict | None:
    if not db.get(AnnotationProject, project_id):
        raise ValueError("标注项目不存在")
    if not db.get(ResourcePerson, payload.person_id):
        raise ValueError("所选标注员不存在")
    if payload.language_item_id:
        language_item = db.get(AnnotationProjectLanguageItem, payload.language_item_id)
        if not language_item or language_item.project_id != project_id:
            raise ValueError("所选语种不属于当前标注项目")

    row = db.get(AnnotationProjectAssignee, assignee_id) if assignee_id else None
    if assignee_id and (not row or row.project_id != project_id):
        return None
    if not row:
        row = AnnotationProjectAssignee(
            project_id=project_id,
            sequence_no=_next_sequence(
                db, AnnotationProjectAssignee,
                AnnotationProjectAssignee.project_id == project_id,
            ),
            assignment_role=payload.assignment_role,
            assignment_status="assigned",
            custom_values={},
        )
        db.add(row)

    row.person_id = payload.person_id
    row.assignment_role = payload.assignment_role
    row.language_item_id = payload.language_item_id
    row.audio_duration_value = payload.audio_duration_value
    row.audio_duration_unit = payload.audio_duration_unit
    row.assignment_status = payload.assignment_status
    row.quality_score = payload.quality_score.strip() or None if payload.quality_score else None
    row.evaluation_note = payload.evaluation_note.strip() or None if payload.evaluation_note else None
    row.custom_values = validate_custom_values(
        db, "assignment", project_id, payload.custom_values,
        row.custom_values if assignee_id else None,
    )
    row.updated_at = datetime.now()
    db.flush()

    has_rate = payload.amount is not None
    rate = row.rate
    if has_rate:
        if not rate:
            rate = AnnotationAssigneeRate(assignee_id=row.id)
            db.add(rate)
        rate.amount = payload.amount
        rate.unit = payload.unit
        rate.currency = payload.currency
        rate.updated_at = datetime.now()
    elif rate:
        db.delete(rate)

    db.commit()
    refreshed = (
        db.query(AnnotationProjectAssignee)
        .options(
            joinedload(AnnotationProjectAssignee.person),
            joinedload(AnnotationProjectAssignee.language_item),
            joinedload(AnnotationProjectAssignee.rate),
            joinedload(AnnotationProjectAssignee.project).joinedload(AnnotationProject.client),
            joinedload(AnnotationProjectAssignee.project).joinedload(AnnotationProject.sub_client),
        )
        .filter(AnnotationProjectAssignee.id == row.id)
        .one()
    )
    return _workflow_dict(refreshed)


def delete_annotation_workflow(db: Session, project_id: UUID, assignee_id: UUID) -> bool:
    row = db.get(AnnotationProjectAssignee, assignee_id)
    if not row or row.project_id != project_id:
        return False
    db.delete(row)
    db.commit()
    return True


def list_status_history(db: Session, project_id: UUID):
    from chat_saved_sources import source_map
    rows = db.query(AnnotationProjectStatusHistory).filter(AnnotationProjectStatusHistory.project_id == project_id).order_by(AnnotationProjectStatusHistory.effective_on.desc(), AnnotationProjectStatusHistory.changed_at.desc()).all()
    users = {row.changed_by: db.get(AppUser, row.changed_by) for row in rows if row.changed_by}
    sources=source_map(db,'annotation-progress',[row.id for row in rows])
    records = [{
        "id": row.id, "chat_sources": sources.get(row.id,[]), "project_id": row.project_id, "from_status": row.from_status,
        "to_status": row.to_status, "effective_on": row.effective_on, "changed_at": row.changed_at,
        "changed_by": row.changed_by, "changed_by_name": getattr(users.get(row.changed_by), "full_name", None) or getattr(users.get(row.changed_by), "username", None),
        "change_note": row.change_note,
        "entry_kind": getattr(row, "entry_kind", None) or ("progress" if row.from_status == row.to_status else "status"),
        "updated_at": getattr(row, "updated_at", None) or row.changed_at,
        "updated_by": getattr(row, "updated_by", None),
    } for row in rows]
    from annotation_progress_record_audit import include_deleted_records
    return include_deleted_records(db, project_id, records)


def _locked_progress_record(db, history_id):
    if isinstance(db, Session):
        return db.query(AnnotationProjectStatusHistory).filter_by(id=history_id).with_for_update().populate_existing().first()
    return db.get(AnnotationProjectStatusHistory, history_id)


def update_progress_history(db: Session, history_id: UUID, payload, user_id: UUID):
    row = _locked_progress_record(db, history_id)
    if not row:
        return None
    entry_kind = getattr(row, "entry_kind", None) or (
        "progress" if row.from_status == row.to_status else "status"
    )
    is_note = getattr(payload, 'record_part', 'progress') == 'status_note'
    if entry_kind != "progress" and not is_note:
        raise ValueError("状态流转记录不可在项目安排中修改")
    assert_fresh(row, payload.expected_updated_at)
    from annotation_progress_record_audit import require_edit_audit_ready, record_snapshot
    require_edit_audit_ready(db)
    project = db.get(AnnotationProject, row.project_id)
    if not project:
        return None
    before = record_snapshot(row)
    # 状态说明编辑不更改状态的发生时间，也不修改当前项目状态。
    if entry_kind == 'progress':
        row.effective_on = payload.effective_on
    row.change_note = payload.change_note
    row.updated_by = user_id
    row.updated_at = business_now().replace(tzinfo=None)
    record_project_operation(db, project_type='annotation', operation_type='progress_edit', project=project,
        actor_user_id=user_id, operation_source='progress_record_edit', change_reason=getattr(payload, 'reason', None),
        snapshot_extra={'before_progress_record': before, 'after_progress_record': record_snapshot(row),
                        'record_part': 'status_note' if entry_kind != 'progress' else 'progress'})
    db.commit()
    return list_status_history(db, row.project_id)


def delete_progress_history(db: Session, history_id: UUID, payload, user_id: UUID):
    row = _locked_progress_record(db, history_id)
    if not row:
        return None
    entry_kind = getattr(row, "entry_kind", None) or (
        "progress" if row.from_status == row.to_status else "status"
    )
    is_note = getattr(payload, 'record_part', 'progress') == 'status_note'
    if entry_kind != "progress" and not is_note:
        raise ValueError("状态流转记录不可删除")
    assert_fresh(row, payload.expected_updated_at)
    project = db.get(AnnotationProject, row.project_id)
    if not project:
        return None

    record_project_operation(
        db,
        project_type="annotation",
        operation_type="progress_delete",
        project=project,
        actor_user_id=user_id,
        operation_source="progress_record_delete",
        change_reason=payload.reason,
        snapshot_extra={
            "record_part": 'status_note' if entry_kind != 'progress' else 'progress',
            "deleted_progress_record": {
                "id": row.id,
                "from_status": row.from_status,
                "to_status": row.to_status,
                "effective_on": row.effective_on,
                "changed_at": row.changed_at,
                "changed_by": row.changed_by,
                "change_note": row.change_note,
                "entry_kind": entry_kind,
                "updated_at": getattr(row, "updated_at", None),
                "updated_by": getattr(row, "updated_by", None),
            }
        },
    )
    project_id = row.project_id
    if entry_kind == 'progress':
        db.delete(row)
    else:
        row.change_note = None
        row.updated_by = user_id
        row.updated_at = business_now().replace(tzinfo=None)
    db.commit()
    return list_status_history(db, project_id)


def _normalized_task_type_name(value: str) -> str:
    return " ".join(value.strip().split()).casefold()


def list_arrangement_task_types(db: Session):
    return db.query(AnnotationArrangementTaskType).order_by(
        AnnotationArrangementTaskType.is_active.desc(),
        AnnotationArrangementTaskType.name.asc(),
    ).all()


def create_arrangement_task_type(db: Session, payload, user_id: UUID):
    normalized = _normalized_task_type_name(payload.name)
    if db.query(AnnotationArrangementTaskType.id).filter(
        AnnotationArrangementTaskType.normalized_name == normalized,
    ).first():
        raise ValueError("任务类型已存在")
    now = datetime.now()
    row = AnnotationArrangementTaskType(
        name=payload.name,
        normalized_name=normalized,
        is_active=True,
        created_by=user_id,
        updated_by=user_id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_arrangement_task_type(db: Session, task_type_id: UUID, payload, user_id: UUID):
    row = db.get(AnnotationArrangementTaskType, task_type_id)
    if not row:
        return None
    assert_fresh(row, payload.expected_updated_at)
    normalized = _normalized_task_type_name(payload.name)
    duplicate = db.query(AnnotationArrangementTaskType.id).filter(
        AnnotationArrangementTaskType.normalized_name == normalized,
        AnnotationArrangementTaskType.id != row.id,
    ).first()
    if duplicate:
        raise ValueError("任务类型已存在")
    row.name = payload.name
    row.normalized_name = normalized
    row.updated_by = user_id
    row.updated_at = datetime.now()
    db.commit()
    return row


def set_arrangement_task_type_state(db: Session, task_type_id: UUID, payload, user_id: UUID):
    row = db.get(AnnotationArrangementTaskType, task_type_id)
    if not row:
        return None
    assert_fresh(row, payload.expected_updated_at)
    row.is_active = payload.is_active
    row.updated_by = user_id
    row.updated_at = datetime.now()
    db.commit()
    return row


def _arrangement_task_dict(row: AnnotationProjectArrangementTask) -> dict:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "execution_date": row.execution_date,
        "task_type_id": row.task_type_id,
        "task_type_name": row.task_type.name,
        "assignee_id": row.assignee_id,
        "assignee_name": row.assignee.full_name or row.assignee.username,
        "task_content": row.task_content,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _arrangement_assignees(db: Session) -> list[dict]:
    from department_service import alias_map
    hr_department = alias_map(db).get('HR部','HR部')
    users = db.query(AppUser).filter(AppUser.is_active.is_(True)).all()
    manager_ids = {
        user_id for (user_id,) in db.query(UserRole.user_id).join(
            Role, Role.id == UserRole.role_id
        ).filter(Role.role_name == "项目经理").all()
    }

    def group(user):
        if user.id in manager_ids:
            return "project_manager"
        if (user.department or "").strip() == hr_department:
            return "hr"
        return "other"

    priority = {"project_manager": 0, "hr": 1, "other": 2}
    users.sort(key=lambda user: (
        priority[group(user)],
        (user.full_name or user.username).casefold(),
    ))
    return [{
        "id": user.id,
        "display_name": user.full_name or user.username,
        "department": user.department,
        "priority_group": group(user),
    } for user in users]


def get_arrangement_context(db: Session, project_ids: list[UUID]) -> dict:
    unique_ids = list(dict.fromkeys(project_ids))
    projects = db.query(AnnotationProject).options(
        joinedload(AnnotationProject.client),
        joinedload(AnnotationProject.sub_client),
    ).filter(AnnotationProject.id.in_(unique_ids)).all() if unique_ids else []
    project_map = {row.id: row for row in projects}
    if len(project_map) != len(unique_ids):
        raise ValueError("所选标注项目不存在或已被删除")
    task_rows = db.query(AnnotationProjectArrangementTask).options(
        joinedload(AnnotationProjectArrangementTask.task_type),
        joinedload(AnnotationProjectArrangementTask.assignee),
    ).filter(
        AnnotationProjectArrangementTask.project_id.in_(unique_ids)
    ).order_by(
        AnnotationProjectArrangementTask.execution_date.asc(),
        AnnotationProjectArrangementTask.created_at.asc(),
    ).all() if unique_ids else []
    tasks_by_project: dict[UUID, list[dict]] = {project_id: [] for project_id in unique_ids}
    for row in task_rows:
        tasks_by_project[row.project_id].append(_arrangement_task_dict(row))
    return {
        "projects": [{
            "id": project.id,
            "order_no": project.order_no,
            "client_name": project.client_short_name or project.client_full_name,
            "project_name": project.project_name,
            "task_description": project.task_description,
            "project_status": project.project_status,
            "tasks": tasks_by_project[project.id],
        } for project in (project_map[project_id] for project_id in unique_ids)],
        "task_types": list_arrangement_task_types(db),
        "assignees": _arrangement_assignees(db),
    }


ARRANGEMENT_INACTIVE_PROJECT_STATUSES = {
    "consultation_no_result",
    "resource_sourcing_cancelled",
    "cancelled",
    "actively_abandoned",
    "ended",
}


def _arrangement_client_name(project: AnnotationProject) -> str | None:
    selected = project.sub_client or project.client
    return (selected.client_short_name or selected.client_name) if selected else None


def _arrangement_project_manager(project: AnnotationProject):
    return next((
        item.assignee for item in (project.workbench_responsibilities or [])
        if item.role_code == "project_manager" and item.assignee
    ), None)


def _arrangement_project_query(
    db: Session,
    *,
    keyword: str | None = None,
    project_status: str | None = None,
    client_id: UUID | None = None,
    project_type: str | None = None,
    project_manager_id: UUID | None = None,
    client_manager_id: UUID | None = None,
    include_inactive: bool = False,
):
    query = db.query(AnnotationProject).outerjoin(
        Client, Client.id == AnnotationProject.client_id,
    ).outerjoin(
        SubClient, SubClient.id == AnnotationProject.sub_client_id,
    )
    if project_status:
        query = query.filter(AnnotationProject.project_status == project_status)
    elif not include_inactive:
        query = query.filter(
            AnnotationProject.project_status.notin_(ARRANGEMENT_INACTIVE_PROJECT_STATUSES)
        )
    if keyword and keyword.strip():
        pattern = f"%{_escape_like_keyword(keyword.strip())}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(AnnotationProject.order_no, _search_part, escape="\\"),
            keyword_ilike(AnnotationProject.project_name, _search_part, escape="\\"),
            keyword_ilike(Client.client_name, _search_part, escape="\\"),
            keyword_ilike(Client.client_short_name, _search_part, escape="\\"),
            keyword_ilike(SubClient.client_name, _search_part, escape="\\"),
            keyword_ilike(SubClient.client_short_name, _search_part, escape="\\"),
        ), pattern))
    if client_id:
        query = query.filter(AnnotationProject.client_id == client_id)
    if project_type:
        query = query.filter(AnnotationProject.project_types.contains([project_type]))
    if client_manager_id:
        query = query.filter(AnnotationProject.client_manager_id == client_manager_id)
    if project_manager_id:
        query = query.filter(AnnotationProject.workbench_responsibilities.any(and_(
            ProjectWorkbenchResponsibility.role_code == "project_manager",
            ProjectWorkbenchResponsibility.assignee_id == project_manager_id,
        )))
    return query


def _arrangement_task_conditions(
    execution_date: date,
    task_type_id: UUID | None = None,
    assignee_id: UUID | None = None,
):
    conditions = [AnnotationProjectArrangementTask.execution_date == execution_date]
    if task_type_id:
        conditions.append(AnnotationProjectArrangementTask.task_type_id == task_type_id)
    if assignee_id:
        conditions.append(AnnotationProjectArrangementTask.assignee_id == assignee_id)
    return conditions


def _arrangement_project_dict(
    project: AnnotationProject,
    tasks: list[dict],
    *,
    scope_state: str = "included",
) -> dict:
    project_manager = _arrangement_project_manager(project)
    client_manager = project.client_manager
    result = AnnotationProjectListResponse.model_validate(project).model_dump()
    result.update({
        "client_name": _arrangement_client_name(project),
        "client_manager_name": (
            (client_manager.full_name or client_manager.username) if client_manager else None
        ),
        "project_manager_id": project_manager.id if project_manager else None,
        "project_manager_name": (
            (project_manager.full_name or project_manager.username) if project_manager else None
        ),
        "arrangement_scope_state": scope_state,
        "arrangement_status": "arranged" if tasks else "unarranged",
        "task_count": len(tasks),
        "assignee_names": list(dict.fromkeys(task["assignee_name"] for task in tasks)),
        "tasks": tasks,
    })
    return result


def _arrangement_membership_dict(row: AnnotationProjectArrangementScope) -> dict:
    return {
        "project_id": row.project_id,
        "included": row.is_active,
        "membership_note": row.membership_note,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def set_arrangement_membership(
    db: Session,
    project_id: UUID,
    payload,
    user_id: UUID,
) -> dict:
    if not db.get(AnnotationProject, project_id):
        raise ValueError("标注项目不存在或已被删除")
    row = db.get(AnnotationProjectArrangementScope, project_id)
    now = datetime.now()
    if row:
        if row.is_active == payload.included:
            return _arrangement_membership_dict(row)
        assert_fresh(row, payload.expected_updated_at)
        row.is_active = payload.included
        if payload.included:
            row.membership_note = payload.membership_note
        row.updated_by = user_id
        row.updated_at = now
    else:
        row = AnnotationProjectArrangementScope(
            project_id=project_id,
            is_active=payload.included,
            membership_note=payload.membership_note if payload.included else None,
            created_by=user_id,
            updated_by=user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return _arrangement_membership_dict(row)


def get_arrangement_overview(
    db: Session,
    *,
    execution_date: date,
    arrangement_status: str = "all",
    keyword: str | None = None,
    project_status: str | None = None,
    client_id: UUID | None = None,
    project_type: str | None = None,
    project_manager_id: UUID | None = None,
    client_manager_id: UUID | None = None,
    task_type_id: UUID | None = None,
    assignee_id: UUID | None = None,
    skip: int = 0,
    limit: int = 20,
    sort: str = "order_no_desc",
) -> dict:
    task_conditions = _arrangement_task_conditions(
        execution_date, task_type_id, assignee_id,
    )
    matching_project_ids = db.query(
        AnnotationProjectArrangementTask.project_id,
    ).filter(*task_conditions).distinct()
    any_date_project_ids = db.query(
        AnnotationProjectArrangementTask.project_id,
    ).filter(
        AnnotationProjectArrangementTask.execution_date == execution_date,
    ).distinct()
    active_scope_project_ids = db.query(
        AnnotationProjectArrangementScope.project_id,
    ).filter(
        AnnotationProjectArrangementScope.is_active.is_(True),
    )
    base_query = _arrangement_project_query(
        db,
        keyword=keyword,
        project_status=project_status,
        client_id=client_id,
        project_type=project_type,
        project_manager_id=project_manager_id,
        client_manager_id=client_manager_id,
        include_inactive=True,
    ).filter(or_(
        AnnotationProject.id.in_(active_scope_project_ids),
        AnnotationProject.id.in_(any_date_project_ids),
    ))
    if not project_status:
        base_query = base_query.filter(or_(
            AnnotationProject.project_status.notin_(ARRANGEMENT_INACTIVE_PROJECT_STATUSES),
            AnnotationProject.id.in_(any_date_project_ids),
        ))
    if task_type_id or assignee_id:
        base_query = base_query.filter(AnnotationProject.id.in_(matching_project_ids))

    summary_query = base_query.distinct()
    project_total = summary_query.count()
    arranged_project_count = summary_query.filter(
        AnnotationProject.id.in_(any_date_project_ids)
    ).count()
    summary_project_ids = summary_query.with_entities(AnnotationProject.id).subquery()
    task_summary_query = db.query(AnnotationProjectArrangementTask).filter(
        AnnotationProjectArrangementTask.project_id.in_(select(summary_project_ids.c.id)),
        *task_conditions,
    )
    summary = {
        "project_total": project_total,
        "arranged_project_count": arranged_project_count,
        "unarranged_project_count": max(project_total - arranged_project_count, 0),
        "task_count": task_summary_query.count(),
        "assignee_count": task_summary_query.with_entities(
            func.count(func.distinct(AnnotationProjectArrangementTask.assignee_id))
        ).scalar() or 0,
    }

    list_query = base_query.distinct().options(
        joinedload(AnnotationProject.client),
        joinedload(AnnotationProject.sub_client),
        joinedload(AnnotationProject.client_manager),
        joinedload(AnnotationProject.workbench_responsibilities).joinedload(
            ProjectWorkbenchResponsibility.assignee
        ),
        joinedload(AnnotationProject.arrangement_scope),
        selectinload(AnnotationProject.language_items),
        selectinload(AnnotationProject.price_items),
        selectinload(AnnotationProject.assignees).joinedload(AnnotationProjectAssignee.person),
    )
    if arrangement_status == "arranged":
        list_query = list_query.filter(AnnotationProject.id.in_(any_date_project_ids))
    elif arrangement_status == "unarranged":
        list_query = list_query.filter(~AnnotationProject.id.in_(any_date_project_ids))
    total = list_query.count()
    task_count_expression = db.query(func.count(AnnotationProjectArrangementTask.id)).filter(
        AnnotationProjectArrangementTask.project_id == AnnotationProject.id,
        *task_conditions,
    ).correlate(AnnotationProject).scalar_subquery()
    order_by = {
        "order_no_asc": (AnnotationProject.order_no.asc(),),
        "order_no_desc": (AnnotationProject.order_no.desc(),),
        "project_name_asc": (AnnotationProject.project_name.asc().nullslast(), AnnotationProject.order_no.desc()),
        "task_count_desc": (task_count_expression.desc(), AnnotationProject.order_no.desc()),
    }[sort]
    projects = list_query.order_by(*order_by).offset(skip).limit(limit).all()
    project_ids = [project.id for project in projects]
    task_rows = db.query(AnnotationProjectArrangementTask).options(
        joinedload(AnnotationProjectArrangementTask.task_type),
        joinedload(AnnotationProjectArrangementTask.assignee),
    ).filter(
        AnnotationProjectArrangementTask.project_id.in_(project_ids),
        *task_conditions,
    ).order_by(
        AnnotationProjectArrangementTask.created_at.asc(),
    ).all() if project_ids else []
    tasks_by_project: dict[UUID, list[dict]] = {project_id: [] for project_id in project_ids}
    for task in task_rows:
        tasks_by_project[task.project_id].append(_arrangement_task_dict(task))
    return {
        "items": [
            _arrangement_project_dict(
                project,
                tasks_by_project[project.id],
                scope_state=(
                    "included" if project.arrangement_included else "history_only"
                ),
            )
            for project in projects
        ],
        "total": total,
        "summary": summary,
        "task_types": list_arrangement_task_types(db),
        "assignees": _arrangement_assignees(db),
    }


def get_arrangement_workloads(
    db: Session,
    *,
    execution_date: date,
    keyword: str | None = None,
    load_state: str = "all",
    project_keyword: str | None = None,
    project_status: str | None = None,
    client_id: UUID | None = None,
    project_type: str | None = None,
    project_manager_id: UUID | None = None,
    client_manager_id: UUID | None = None,
    task_type_id: UUID | None = None,
    assignee_id: UUID | None = None,
    skip: int = 0,
    limit: int = 20,
) -> dict:
    date_project_ids = db.query(
        AnnotationProjectArrangementTask.project_id,
    ).filter(
        AnnotationProjectArrangementTask.execution_date == execution_date,
    ).distinct()
    active_scope_project_ids = db.query(
        AnnotationProjectArrangementScope.project_id,
    ).filter(
        AnnotationProjectArrangementScope.is_active.is_(True),
    )
    project_query = _arrangement_project_query(
        db,
        keyword=project_keyword,
        project_status=project_status,
        client_id=client_id,
        project_type=project_type,
        project_manager_id=project_manager_id,
        client_manager_id=client_manager_id,
        include_inactive=True,
    ).filter(or_(
        AnnotationProject.id.in_(active_scope_project_ids),
        AnnotationProject.id.in_(date_project_ids),
    ))
    if not project_status:
        project_query = project_query.filter(or_(
            AnnotationProject.project_status.notin_(ARRANGEMENT_INACTIVE_PROJECT_STATUSES),
            AnnotationProject.id.in_(date_project_ids),
        ))
    project_ids = project_query.with_entities(AnnotationProject.id).distinct().subquery()
    task_conditions = _arrangement_task_conditions(execution_date, task_type_id, assignee_id)
    aggregate_rows = db.query(
        AnnotationProjectArrangementTask.assignee_id,
        func.count(AnnotationProjectArrangementTask.id),
        func.count(func.distinct(AnnotationProjectArrangementTask.project_id)),
    ).filter(
        AnnotationProjectArrangementTask.project_id.in_(select(project_ids.c.id)),
        *task_conditions,
    ).group_by(AnnotationProjectArrangementTask.assignee_id).all()
    counts = {
        assignee_id: (int(task_count), int(project_count))
        for assignee_id, task_count, project_count in aggregate_rows
    }
    normalized_keyword = (keyword or "").strip().casefold()
    assignees = []
    for assignee in _arrangement_assignees(db):
        if assignee_id and assignee["id"] != assignee_id:
            continue
        if normalized_keyword and not matches_keywords(" ".join(filter(None, (
            assignee["display_name"], assignee.get("department"),
        ))).casefold(), normalized_keyword):
            continue
        task_count, project_count = counts.get(assignee["id"], (0, 0))
        if load_state == "assigned" and not task_count:
            continue
        if load_state == "unassigned" and task_count:
            continue
        assignees.append({
            "assignee_id": assignee["id"],
            "assignee_name": assignee["display_name"],
            "department": assignee.get("department"),
            "priority_group": assignee["priority_group"],
            "task_count": task_count,
            "project_count": project_count,
            "project_names": [],
            "tasks": [],
        })
    priority = {"project_manager": 0, "hr": 1, "other": 2}
    assignees.sort(key=lambda item: (
        -item["task_count"], priority[item["priority_group"]], item["assignee_name"].casefold(),
    ))
    total = len(assignees)
    items = assignees[skip:skip + limit]
    assignee_ids = [item["assignee_id"] for item in items]
    task_rows = db.query(AnnotationProjectArrangementTask).options(
        joinedload(AnnotationProjectArrangementTask.task_type),
        joinedload(AnnotationProjectArrangementTask.assignee),
    ).join(
        AnnotationProject, AnnotationProject.id == AnnotationProjectArrangementTask.project_id,
    ).options(
        joinedload(AnnotationProjectArrangementTask.assignee),
    ).filter(
        AnnotationProjectArrangementTask.assignee_id.in_(assignee_ids),
        AnnotationProjectArrangementTask.project_id.in_(select(project_ids.c.id)),
        *task_conditions,
    ).order_by(
        AnnotationProjectArrangementTask.created_at.asc(),
    ).all() if assignee_ids else []
    task_map: dict[UUID, list[dict]] = {assignee_id: [] for assignee_id in assignee_ids}
    project_name_map: dict[UUID, list[str]] = {assignee_id: [] for assignee_id in assignee_ids}
    task_project_ids = list({task.project_id for task in task_rows})
    projects = db.query(AnnotationProject).options(
        joinedload(AnnotationProject.client),
        joinedload(AnnotationProject.sub_client),
    ).filter(AnnotationProject.id.in_(task_project_ids)).all() if task_project_ids else []
    projects_by_id = {project.id: project for project in projects}
    for task in task_rows:
        project = projects_by_id[task.project_id]
        task_map[task.assignee_id].append({
            **_arrangement_task_dict(task),
            "order_no": project.order_no,
            "project_name": project.project_name,
            "client_name": _arrangement_client_name(project),
            "project_status": project.project_status,
        })
        project_label = project.project_name or project.order_no
        if project_label not in project_name_map[task.assignee_id]:
            project_name_map[task.assignee_id].append(project_label)
    for item in items:
        item["tasks"] = task_map[item["assignee_id"]]
        item["project_names"] = project_name_map[item["assignee_id"]]
    return {"items": items, "total": total}


def save_arrangement_batch(db: Session, payload, user_id: UUID) -> list[dict]:
    item_ids = [item.id for item in payload.items if item.id]
    deleted_ids = [item.id for item in payload.deleted_items]
    if len(item_ids) != len(set(item_ids)) or len(deleted_ids) != len(set(deleted_ids)):
        raise ValueError("项目安排中存在重复记录")
    if set(item_ids) & set(deleted_ids):
        raise ValueError("同一项目安排不能同时保存和删除")

    existing_rows = {
        row.id: row for row in db.query(AnnotationProjectArrangementTask).filter(
            AnnotationProjectArrangementTask.id.in_([*item_ids, *deleted_ids])
        ).all()
    } if item_ids or deleted_ids else {}
    if len(existing_rows) != len(set([*item_ids, *deleted_ids])):
        raise ValueError("项目安排记录不存在或已被删除")

    project_ids = {item.project_id for item in payload.items}
    existing_project_ids = {
        project_id for (project_id,) in db.query(AnnotationProject.id).filter(
            AnnotationProject.id.in_(project_ids)
        ).all()
    } if project_ids else set()
    if existing_project_ids != project_ids:
        raise ValueError("所选标注项目不存在或已被删除")

    new_project_ids = {item.project_id for item in payload.items if not item.id}
    active_scope_project_ids = {
        project_id for (project_id,) in db.query(
            AnnotationProjectArrangementScope.project_id,
        ).filter(
            AnnotationProjectArrangementScope.project_id.in_(new_project_ids),
            AnnotationProjectArrangementScope.is_active.is_(True),
        ).all()
    } if new_project_ids else set()
    if active_scope_project_ids != new_project_ids:
        raise ValueError("项目尚未加入安排池，不能新增安排任务")

    task_type_ids = {item.task_type_id for item in payload.items}
    task_types = {
        row.id: row for row in db.query(AnnotationArrangementTaskType).filter(
            AnnotationArrangementTaskType.id.in_(task_type_ids)
        ).all()
    } if task_type_ids else {}
    if set(task_types) != task_type_ids:
        raise ValueError("所选任务类型不存在")

    assignee_ids = {item.assignee_id for item in payload.items}
    active_assignees = {
        user_id_value for (user_id_value,) in db.query(AppUser.id).filter(
            AppUser.id.in_(assignee_ids), AppUser.is_active.is_(True)
        ).all()
    } if assignee_ids else set()
    if active_assignees != assignee_ids:
        raise ValueError("执行人不存在或已停用")

    now = datetime.now()
    saved_ids: list[UUID] = []
    for item in payload.items:
        row = existing_rows.get(item.id) if item.id else None
        if row:
            if row.project_id != item.project_id:
                raise ValueError("项目安排与标注项目不匹配")
            assert_fresh(row, item.expected_updated_at)
            if row.task_type_id != item.task_type_id and not task_types[item.task_type_id].is_active:
                raise ValueError("停用的任务类型不能用于新安排")
        else:
            if not task_types[item.task_type_id].is_active:
                raise ValueError("停用的任务类型不能用于新安排")
            row = AnnotationProjectArrangementTask(
                project_id=item.project_id,
                created_by=user_id,
                created_at=now,
            )
            db.add(row)
        row.execution_date = item.execution_date
        row.task_type_id = item.task_type_id
        row.assignee_id = item.assignee_id
        row.task_content = item.task_content
        row.updated_by = user_id
        row.updated_at = now
        db.flush()
        saved_ids.append(row.id)

    for deleted in payload.deleted_items:
        row = existing_rows[deleted.id]
        assert_fresh(row, deleted.expected_updated_at)
        db.delete(row)

    db.commit()
    rows = db.query(AnnotationProjectArrangementTask).options(
        joinedload(AnnotationProjectArrangementTask.task_type),
        joinedload(AnnotationProjectArrangementTask.assignee),
    ).filter(AnnotationProjectArrangementTask.id.in_(saved_ids)).all() if saved_ids else []
    row_map = {row.id: row for row in rows}
    return [_arrangement_task_dict(row_map[row_id]) for row_id in saved_ids]


def _escape_like_keyword(value: str) -> str:
    """将用户输入转义为 ILIKE 的普通文本，避免 %、_ 被当作通配符。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _status_history_search_query(db: Session):
    changed_by_user = aliased(AppUser)
    client_manager_user = aliased(AppUser)
    project_manager_user = aliased(AppUser)
    project_manager_assignment = aliased(ProjectWorkbenchResponsibility)
    project_manager_display_name = func.coalesce(
        func.nullif(func.btrim(project_manager_user.full_name), ""),
        project_manager_user.username,
    )
    # 标注项目允许配置多位项目经理，责任表与进度记录是一对多关系。
    # 通过相关子查询聚合负责人，避免直接联表导致一条进度被放大为多行。
    project_manager_names = (
        select(func.string_agg(func.distinct(project_manager_display_name), "、"))
        .select_from(project_manager_assignment)
        .join(project_manager_user, project_manager_user.id == project_manager_assignment.assignee_id)
        .where(
            project_manager_assignment.annotation_project_id == AnnotationProject.id,
            project_manager_assignment.role_code == "project_manager",
            project_manager_assignment.assignee_id.isnot(None),
        )
        .correlate(AnnotationProject)
        .scalar_subquery()
    )

    return (
        db.query(
            AnnotationProjectStatusHistory.id.label("id"),
            AnnotationProjectStatusHistory.project_id.label("project_id"),
            AnnotationProjectStatusHistory.from_status.label("from_status"),
            AnnotationProjectStatusHistory.to_status.label("to_status"),
            AnnotationProjectStatusHistory.effective_on.label("effective_on"),
            AnnotationProjectStatusHistory.changed_at.label("changed_at"),
            AnnotationProjectStatusHistory.changed_by.label("changed_by"),
            AnnotationProjectStatusHistory.change_note.label("change_note"),
            AnnotationProjectStatusHistory.entry_kind.label("entry_kind"),
            AnnotationProjectStatusHistory.updated_at.label("updated_at"),
            AnnotationProjectStatusHistory.updated_by.label("updated_by"),
            AnnotationProject.order_no.label("project_order_no"),
            AnnotationProject.project_name.label("project_name"),
            AnnotationProject.project_status.label("project_current_status"),
            func.coalesce(
                func.nullif(func.btrim(changed_by_user.full_name), ""),
                changed_by_user.username,
            ).label("changed_by_name"),
            func.coalesce(
                func.nullif(func.btrim(client_manager_user.full_name), ""),
                client_manager_user.username,
            ).label("client_manager_name"),
            project_manager_names.label("project_manager_name"),
            func.count(AnnotationProjectStatusHistory.id).over().label("page_total"),
        )
        .join(AnnotationProject, AnnotationProject.id == AnnotationProjectStatusHistory.project_id)
        .outerjoin(changed_by_user, changed_by_user.id == AnnotationProjectStatusHistory.changed_by)
        .outerjoin(client_manager_user, client_manager_user.id == AnnotationProject.client_manager_id)
    )


def _status_history_search_items(rows,db):
    from chat_saved_sources import source_map
    sources=source_map(db,'annotation-progress',[row.id for row in rows])
    return [{
        "id": row.id, "chat_sources": sources.get(row.id,[]),
        "project_id": row.project_id,
        "from_status": row.from_status,
        "to_status": row.to_status,
        "effective_on": row.effective_on,
        "changed_at": row.changed_at,
        "changed_by": row.changed_by,
        "changed_by_name": row.changed_by_name,
        "change_note": row.change_note,
        "entry_kind": getattr(row, "entry_kind", None) or ("progress" if row.from_status == row.to_status else "status"),
        "updated_at": getattr(row, "updated_at", None) or row.changed_at,
        "updated_by": getattr(row, "updated_by", None),
        "project_order_no": row.project_order_no,
        "project_name": row.project_name,
        "project_current_status": row.project_current_status,
        "client_manager_name": row.client_manager_name,
        "project_manager_name": row.project_manager_name,
        "record_type": "progress" if (getattr(row, "entry_kind", None) or ("progress" if row.from_status == row.to_status else "status")) == "progress" else "status_change",
    } for row in rows]


def list_recent_status_history(db: Session, skip: int = 0, limit: int = 10):
    query = _status_history_search_query(db).filter(
        AnnotationProjectStatusHistory.change_note.isnot(None),
        func.btrim(AnnotationProjectStatusHistory.change_note) != "",
    )
    rows = (
        query
        .order_by(
            AnnotationProjectStatusHistory.changed_at.desc(),
            AnnotationProjectStatusHistory.id.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    total = int(rows[0].page_total) if rows else (
        query.with_entities(func.count(AnnotationProjectStatusHistory.id)).order_by(None).scalar()
        if skip > 0 else 0
    )
    return {"items": _status_history_search_items(rows,db), "total": int(total or 0)}


def search_status_history(
    db: Session,
    *,
    keyword: str,
    date_from: date,
    date_to: date,
    skip: int = 0,
    limit: int = 20,
):
    start_at = datetime.combine(date_from, datetime.min.time())
    end_at = datetime.combine(date_to + timedelta(days=1), datetime.min.time())
    pattern = f"%{_escape_like_keyword(keyword)}%"
    query = _status_history_search_query(db).filter(
        AnnotationProjectStatusHistory.effective_on >= start_at,
        AnnotationProjectStatusHistory.effective_on < end_at,
        AnnotationProjectStatusHistory.change_note.isnot(None),
        func.btrim(AnnotationProjectStatusHistory.change_note) != "",
        keyword_ilike(AnnotationProjectStatusHistory.change_note, pattern, escape="\\"),
    )
    rows = (
        query.order_by(
            AnnotationProjectStatusHistory.effective_on.desc(),
            AnnotationProjectStatusHistory.changed_at.desc(),
            AnnotationProjectStatusHistory.id.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    total = int(rows[0].page_total) if rows else (
        query.with_entities(func.count(AnnotationProjectStatusHistory.id)).order_by(None).scalar()
        if skip > 0 else 0
    )
    return {"items": _status_history_search_items(rows,db), "total": int(total or 0)}
