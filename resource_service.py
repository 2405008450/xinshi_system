"""统一人才资源库查询、写入、兼容同步与历史回填。"""

from __future__ import annotations
from search_matching import search_terms, keyword_ilike, keyword_or, matches_keywords

import re
from datetime import date, datetime
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import String, and_, cast, func, inspect, or_, select, text, union_all
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload, Load

from interpretation_models import InterpretationLanguage
from resource_models import (
    AnnotationProfile,
    InterpretationProfile,
    ResourceAnnotationLanguageSkill,
    ResourceCapability,
    ResourceCertificate,
    ResourceCareerProfile,
    ResourceEducationExperience,
    ResourceLanguageSkill,
    ResourcePerson,
    ResourcePersonAttachment,
    WrittenTranslationProfile,
)
from resource_schemas import ResourcePersonCreate, ResourcePersonUpdate
from field_filtering import apply_scalar_specs, blank_condition
from talent_wechat_accounts import ACCOUNT_FIELDS, lock_account_writes, write_talent_accounts
from talent_duplicate_service import (
    active_query, archive_options, assert_writable, canonical_id, family_ids,
    prepare_person, review_ready,
)
from business_time import business_now
from talent_evaluation_audit import evaluation_snapshot, record_evaluation_changes
from talent_edit_audit import begin_edit, finish_edit
from talent_settlement import save_settlement
from talent_resume_profile import save_resume_profile


PROFILE_FIELDS = {
    "written_profile": WrittenTranslationProfile,
    "interpretation_profile": InterpretationProfile,
    "annotation_profile": AnnotationProfile,
    "career_profile": ResourceCareerProfile,
}

TALENT_PERFORMANCE_FIELDS = {
    "interpretation_rating", "interpretation_rating_note", "interpretation_domains", "written_translation_score", "written_translation_evaluation",
    "talent_grade",
    "overall_score", "overall_rating", "cooperation_level", "cooperation_note",
    "punctuality_level", "punctuality_note", "audio_annotation_score",
    "audio_annotation_evaluation", "non_audio_annotation_score",
    "non_audio_annotation_evaluation", "collection_score", "collection_evaluation",
}
TALENT_MANAGED_FIELDS = TALENT_PERFORMANCE_FIELDS | {"annotation_willingness"}

EDUCATION_LABELS = {
    "high_school_or_below": "高中及以下",
    "secondary_vocational": "中专/职高",
    "associate": "专科",
    "bachelor": "本科",
    "master": "硕士研究生",
    "doctor": "博士研究生",
    "other": "其他",
}


class TalentDuplicateError(ValueError):
    def __init__(self, duplicates: list[dict]):
        super().__init__("发现联系方式相同的人才档案，请确认是否复用")
        self.duplicates = duplicates


class TalentDeleteConflictError(ValueError):
    """人才仍被业务记录引用时拒绝物理删除，避免破坏历史数据。"""


_OWNED_PERSON_TABLES = {
    "talent_resume_profile",
    "talent_settlement",
    "talent_evaluation_change",
    "resource_capability",
    "resource_written_translation_profile",
    "resource_interpretation_profile",
    "resource_annotation_profile",
    "resource_annotation_language_skill",
    "resource_career_profile",
    "resource_education_experience",
    "resource_language_skill",
    "resource_certificate",
    "resource_person_attachment",
}

_REFERENCE_LABELS = {
    "annotation_account_assignment": "标注账号分配",
    "annotation_project_assignee": "标注项目人员",
    "annotation_trial_record": "试标记录",
    "interpretation_project_interpreter": "口译项目人员",
    "recruitment_candidate": "招聘候选人",
    "translator": "历史译员档案",
}


def normalize_phone(value: Optional[str]) -> Optional[str]:
    digits = re.sub(r"\D", "", value or "")
    return digits or None


def normalize_email(value: Optional[str]) -> Optional[str]:
    normalized = (value or "").strip().lower()
    return normalized or None


def extract_contact_identifiers(value: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    text = value or ""
    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)
    phone_matches = re.findall(r"(?:\+?\d[\d\s()-]{6,}\d)", text)
    phone = normalize_phone(phone_matches[0]) if phone_matches else None
    email = normalize_email(email_match.group(0)) if email_match else None
    return phone, email


def _person_options():
    return (
        selectinload(ResourcePerson.capabilities),
        joinedload(ResourcePerson.written_profile),
        joinedload(ResourcePerson.interpretation_profile),
        joinedload(ResourcePerson.annotation_profile),
        selectinload(ResourcePerson.annotation_language_skills).joinedload(
            ResourceAnnotationLanguageSkill.source_language
        ),
        selectinload(ResourcePerson.annotation_language_skills).joinedload(
            ResourceAnnotationLanguageSkill.target_language
        ),
        joinedload(ResourcePerson.career_profile),
        selectinload(ResourcePerson.education_experiences),
        selectinload(ResourcePerson.language_skills).joinedload(ResourceLanguageSkill.language),
        selectinload(ResourcePerson.certificates).joinedload(ResourceCertificate.language),
        selectinload(ResourcePerson.attachments),
    )


def get_talent(db: Session, person_id: UUID) -> Optional[ResourcePerson]:
    return prepare_person(db, (
        db.query(ResourcePerson)
        .options(*_person_options(), *archive_options(db))
        .filter(ResourcePerson.id == person_id)
        .populate_existing()
        .first()
    ))


def _person_reference_labels(db: Session, person_id: UUID) -> list[str]:
    """从真实数据库外键发现引用，新增业务表后也能自动纳入删除保护。"""
    bind = db.get_bind()
    inspector = inspect(bind)
    preparer = bind.dialect.identifier_preparer
    labels: list[str] = []
    for table_name in inspector.get_table_names():
        if table_name in _OWNED_PERSON_TABLES or table_name == ResourcePerson.__tablename__:
            continue
        for foreign_key in inspector.get_foreign_keys(table_name):
            if foreign_key.get("referred_table") != ResourcePerson.__tablename__:
                continue
            constrained = foreign_key.get("constrained_columns") or []
            referred = foreign_key.get("referred_columns") or []
            for column_name, referred_column in zip(constrained, referred):
                if referred_column != "id":
                    continue
                table_sql = preparer.quote(table_name)
                column_sql = preparer.quote(column_name)
                found = db.execute(
                    text(f"SELECT 1 FROM {table_sql} WHERE {column_sql} = :person_id LIMIT 1"),
                    {"person_id": person_id},
                ).first()
                if found:
                    labels.append(_REFERENCE_LABELS.get(table_name, "其他业务记录"))
                break
    return list(dict.fromkeys(labels))


def delete_talent(db: Session, person_id: UUID) -> bool:
    lock_account_writes(db)
    person = db.query(ResourcePerson).filter(ResourcePerson.id == person_id).first()
    if not person:
        return False
    assert_writable(db, person)
    if review_ready(db) and db.query(ResourcePerson.id).filter(ResourcePerson.archived_into_id == person_id).first():
        raise TalentDeleteConflictError("此人才有归档来源，必须保留核重追溯关系，不能删除")
    references = _person_reference_labels(db, person_id)
    if references:
        raise TalentDeleteConflictError(
            f"无法删除人才“{person.full_name}”：仍被{'、'.join(references)}引用。"
            "请先解除关联，或将人才状态改为停用以保留历史记录。"
        )
    attachment_names = [item.storage_name for item in person.attachments]
    from talent_retention_service import ensure_attachment_retained
    for attachment in person.attachments:
        ensure_attachment_retained(db, person_id, attachment.id)
    try:
        db.delete(person)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise TalentDeleteConflictError(
            f"无法删除人才“{person.full_name}”：仍存在关联业务记录，请先解除关联或改为停用。"
        ) from exc
    if attachment_names:
        from talent_attachment_service import attachment_path
        for storage_name in attachment_names:
            attachment_path(storage_name).unlink(missing_ok=True)
    return True


def _education_summary_condition(keyword: str):
    from search_matching import search_terms
    terms=search_terms(keyword)
    if len(terms)>1:return and_(*(_education_summary_condition(term) for term in terms))
    pattern = f"%{keyword}%"
    normalized = keyword.casefold()
    matching_levels = [
        value for value, label in EDUCATION_LABELS.items()
        if normalized in value.casefold() or normalized in label.casefold()
    ]
    highest_education_conditions = [keyword_ilike(ResourcePerson.highest_education, pattern)]
    if matching_levels:
        highest_education_conditions.append(ResourcePerson.highest_education.in_(matching_levels))
    return or_(
        *highest_education_conditions,
        ResourcePerson.education_experiences.any(keyword_or(lambda _search_part: or_(
            keyword_ilike(ResourceEducationExperience.institution, _search_part),
            keyword_ilike(ResourceEducationExperience.major, _search_part),
            keyword_ilike(ResourceEducationExperience.minor_major, _search_part),
        ), pattern)),
    )


def _project_situation_condition(keyword: str, *, include_archived: bool = False, with_numbers: bool = False):
    """在分页前按真实项目关联匹配项目名称或订单号。"""
    from annotation_models import AnnotationProject, AnnotationProjectAssignee
    from annotation_ops_models import AnnotationTrialRecord
    from interpretation_models import InterpretationProject, InterpretationProjectInterpreter
    from manuscript_models import ManuscriptArrangement, ManuscriptDispatch, ManuscriptDispatchNumber
    from models import TranslationProject, TranslationSubOrder, Translator
    from recruitment_models import RecruitmentCandidate, RecruitmentProject

    pattern = f"%{keyword}%"
    linked_person_id = func.coalesce(Translator.resource_person_id, Translator.id).label("person_id")
    project_people = union_all(
        select(linked_person_id).select_from(TranslationProject).join(
            Translator, Translator.id == TranslationProject.translator_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(TranslationProject.project_name, _search_part),
            keyword_ilike(TranslationProject.order_no, _search_part),
        ), pattern)),
        select(linked_person_id).select_from(TranslationSubOrder).join(
            Translator, Translator.id == TranslationSubOrder.translator_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(TranslationSubOrder.sub_project_name, _search_part),
            keyword_ilike(TranslationSubOrder.sub_order_no, _search_part),
        ), pattern)),
        select(linked_person_id).select_from(ManuscriptArrangement).join(
            Translator, Translator.id == ManuscriptArrangement.translator_id,
        ).join(ManuscriptDispatch, ManuscriptDispatch.id == ManuscriptArrangement.dispatch_id).where(
            ManuscriptArrangement.status.in_(("ready", "failed", "sent")),
            ManuscriptDispatch.confirmed_at.is_not(None), ManuscriptDispatch.status != "cancelled",
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(ManuscriptArrangement.project_name_snapshot, _search_part),
            keyword_ilike(ManuscriptArrangement.order_no_snapshot, _search_part),
            ManuscriptArrangement.number_record.has(
                keyword_ilike(ManuscriptDispatchNumber.dispatch_order_no, _search_part)
            ) if with_numbers else False,
        ), pattern)),
        select(linked_person_id).select_from(InterpretationProjectInterpreter).join(
            Translator, Translator.id == InterpretationProjectInterpreter.translator_id,
        ).join(
            InterpretationProject,
            InterpretationProject.id == InterpretationProjectInterpreter.project_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(InterpretationProject.project_name, _search_part),
            keyword_ilike(InterpretationProject.order_no, _search_part),
        ), pattern)),
        select(AnnotationProjectAssignee.person_id.label("person_id")).join(
            AnnotationProject, AnnotationProject.id == AnnotationProjectAssignee.project_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(AnnotationProject.project_name, _search_part),
            keyword_ilike(AnnotationProject.order_no, _search_part),
        ), pattern)),
        select(AnnotationTrialRecord.person_id.label("person_id")).join(
            AnnotationProject, AnnotationProject.id == AnnotationTrialRecord.project_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(AnnotationProject.project_name, _search_part),
            keyword_ilike(AnnotationProject.order_no, _search_part),
        ), pattern)),
        select(RecruitmentCandidate.person_id.label("person_id")).join(
            RecruitmentProject, RecruitmentProject.id == RecruitmentCandidate.project_id,
        ).where(keyword_or(lambda _search_part: or_(
            keyword_ilike(RecruitmentProject.project_name, _search_part),
            keyword_ilike(RecruitmentProject.order_no, _search_part),
        ), pattern)),
    ).subquery("talent_project_people")
    if include_archived:
        from sqlalchemy.orm import aliased
        source = aliased(ResourcePerson)
        return select(project_people.c.person_id).outerjoin(source, source.id == project_people.c.person_id).where(or_(
            project_people.c.person_id == ResourcePerson.id,
            source.archived_into_id == ResourcePerson.id,
        )).exists()
    return select(project_people.c.person_id).where(
        project_people.c.person_id == ResourcePerson.id
    ).exists()


def _apply_talent_detail_filters(query, field_filters):
    """同组明细条件放入一个 EXISTS，避免跨教育经历、语言或证书误匹配。"""
    education_specs = {
        "education_level": (ResourceEducationExperience.education_level, "string"),
        "education_institution": (ResourceEducationExperience.institution, "string"),
        "education_major": (ResourceEducationExperience.major, "string"),
        "education_institution_category": (ResourceEducationExperience.institution_category, "string"),
        "education_major_category": (ResourceEducationExperience.major_category, "string"),
        "education_graduation_year": (ResourceEducationExperience.graduation_year, "integer"),
        "education_minor_major": (ResourceEducationExperience.minor_major, "string"),
        "education_degree_name": (ResourceEducationExperience.degree_name, "string"),
    }
    language_specs = {
        "language_role": (ResourceLanguageSkill.role, "string"),
        "language_proficiency": (ResourceLanguageSkill.proficiency, "string"),
    }
    certificate_specs = {
        "certificate_type": (ResourceCertificate.certificate_type, "string"),
        "certificate_name": (ResourceCertificate.name, "string"),
        "certificate_issuer": (ResourceCertificate.issuer, "string"),
        "certificate_received": (ResourceCertificate.material_received, "boolean"),
    }
    for model, relationship, specs, language_field in (
        (ResourceEducationExperience, ResourcePerson.education_experiences, education_specs, None),
        (ResourceLanguageSkill, ResourcePerson.language_skills, language_specs, "language_skills"),
        (ResourceCertificate, ResourcePerson.certificates, certificate_specs, "certificate_language"),
    ):
        conditions = apply_scalar_specs(select(model.id), field_filters, specs)
        language_descriptor = field_filters.get(language_field, {})
        if language_descriptor:
            value = str(language_descriptor.get("value") or "").strip()
            if value:
                conditions = conditions.where(model.language.has(keyword_ilike(InterpretationLanguage.label, f"%{value}%")))
            elif language_descriptor.get("op") == "is_empty":
                conditions = conditions.where(~model.language.has(~blank_condition(InterpretationLanguage.label)))
        if conditions.whereclause is not None:
            relevant = [descriptor for field, descriptor in field_filters.items() if field in specs or field == language_field]
            match = relationship.any(conditions.whereclause)
            query = query.filter(or_(match, ~relationship.any()) if all(item.get("op") == "is_empty" for item in relevant) else match)
    return query


def _talent_query(
    db: Session,
    *,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    statuses: Optional[Sequence[str]] = None,
    capability_type: Optional[str] = None,
    capability_status: Optional[str] = None,
    cooperation_type: Optional[str] = None,
    industry_keyword: Optional[str] = None,
    review_required: Optional[bool] = None,
    field_filters: Optional[dict] = None,
    include_contact_search: bool = True,
):
    query = active_query(db, db.query(ResourcePerson))
    if capability_type:
        query = query.filter(ResourcePerson.capabilities.any(and_(
            ResourceCapability.capability_type == capability_type,
            ResourceCapability.status == (capability_status or "active"),
        )))
    if keyword:
        for term in search_terms(keyword):
            pattern = f"%{term}%"
            keyword_columns = [
                keyword_ilike(ResourcePerson.resource_code, pattern),
                keyword_ilike(ResourcePerson.full_name, pattern),
                keyword_ilike(ResourcePerson.chinese_name, pattern),
                keyword_ilike(ResourcePerson.english_name, pattern),
                keyword_ilike(ResourcePerson.nickname, pattern),
                keyword_ilike(cast(ResourcePerson.other_names, String), pattern),
            ]
            if include_contact_search:
                keyword_columns.extend([
                    keyword_ilike(ResourcePerson.primary_phone, pattern),
                    keyword_ilike(ResourcePerson.primary_email, pattern),
                    keyword_ilike(ResourcePerson.wechat, pattern),
                    keyword_ilike(ResourcePerson.whatsapp, pattern),
                    keyword_ilike(ResourcePerson.skype, pattern),
                    keyword_ilike(ResourcePerson.line, pattern),
                    keyword_ilike(ResourcePerson.contact_info, pattern),
                ])
                if review_ready(db):
                    from sqlalchemy.orm import aliased
                    source = aliased(ResourcePerson)
                    keyword_columns.append(db.query(source.id).filter(
                        source.archived_into_id == ResourcePerson.id,
                        keyword_or(lambda _search_part: or_(*(keyword_ilike(getattr(source, field), _search_part) for field in (
                            "primary_phone", "secondary_phone", "primary_email", "secondary_email",
                            "wechat", "whatsapp", "skype", "line", "contact_info", "other_contact"))), pattern),
                    ).exists())
            query = query.filter(or_(*keyword_columns))
    if status:
        query = query.filter(ResourcePerson.status == status)
    elif statuses:
        query = query.filter(ResourcePerson.status.in_(tuple(statuses)))
    if cooperation_type:
        query = query.filter(ResourcePerson.cooperation_type == cooperation_type)
    if industry_keyword:
        query = query.filter(ResourcePerson.career_profile.has(
            keyword_ilike(ResourceCareerProfile.industries.cast(String), f"%{industry_keyword.strip()}%")
        ))
    if review_required is not None:
        query = query.filter(or_(
            ResourcePerson.duplicate_review_required == review_required,
            ResourcePerson.capabilities.any(ResourceCapability.review_required == review_required),
        ))
    field_filters = field_filters or {}
    query = _apply_talent_detail_filters(query, field_filters)
    query = apply_scalar_specs(query, field_filters, {
        "resource_code": (ResourcePerson.resource_code, "string"),
        "full_name": (ResourcePerson.full_name, "string"),
        "status": (ResourcePerson.status, "string"),
        "cooperation_type": (ResourcePerson.cooperation_type, "string"),
        "primary_phone": (ResourcePerson.primary_phone, "string"),
        "primary_email": (ResourcePerson.primary_email, "string"),
        "identity_number": (ResourcePerson.identity_number, "string"),
        "eyesight": (ResourcePerson.eyesight, "string"),
        "gender": (ResourcePerson.gender, "string"),
        "employment_status": (ResourcePerson.employment_status, "string"),
        "highest_education": (ResourcePerson.highest_education, "string"),
        "ancestral_home": (ResourcePerson.ancestral_home, "string"),
        "native_place": (ResourcePerson.native_place, "string"),
        "registration_source": (ResourcePerson.registration_source, "string"),
        "wechat_account": (ResourcePerson.wechat_account, "string"),
        "wechat_groups": (ResourcePerson.wechat_groups, "string"),
        "wecom_large_groups": (ResourcePerson.wecom_large_groups, "string"),
        "residence_timezone": (ResourcePerson.residence_timezone, "string"),
        "contact_availability": (ResourcePerson.contact_availability, "string"),
        "residence_address": (ResourcePerson.residence_address, "string"),
        "nationality": (ResourcePerson.nationality, "string"),
        "annotation_willingness": (ResourcePerson.annotation_willingness, "string"),
        "overall_score": (ResourcePerson.overall_score, "number"),
        "overall_rating": (ResourcePerson.overall_rating, "string"),
        "interpretation_rating": (ResourcePerson.interpretation_rating, "number"),
        "interpretation_rating_note": (ResourcePerson.interpretation_rating_note, "string"),
        "interpretation_domains": (ResourcePerson.interpretation_domains, "string"),
        "written_translation_score": (ResourcePerson.written_translation_score, "number"),
        "written_translation_evaluation": (ResourcePerson.written_translation_evaluation, "string"),
        "audio_annotation_score": (ResourcePerson.audio_annotation_score, "number"),
        "non_audio_annotation_score": (ResourcePerson.non_audio_annotation_score, "number"),
        "collection_score": (ResourcePerson.collection_score, "number"),
        "first_contact_date": (ResourcePerson.first_contact_date, "datetime"),
        "updated_at": (ResourcePerson.updated_at, "datetime"),
        "operator_name": (ResourcePerson.operator_name, "string"),
        "operated_at": (ResourcePerson.operated_at, "datetime"),
        "duplicate_review_required": (ResourcePerson.duplicate_review_required, "boolean"),
        "resume_path_registered": (func.length(func.trim(func.coalesce(ResourcePerson.resume_path, ""), " \t\r\n\u3000")) > 0, "boolean"),
    })
    for field, descriptor in field_filters.items():
        empty = descriptor.get("op") == "is_empty"
        if field == "capability_types":
            values = descriptor.get("value") or []
            match = ResourcePerson.capabilities.any(and_(
                ~blank_condition(ResourceCapability.capability_type) if empty else ResourceCapability.capability_type.in_(values),
                ResourceCapability.status != "inactive",
            ))
            query = query.filter(~match if empty else match)
        elif field == "language_directions":
            if empty:
                query = query.filter(~ResourcePerson.written_profile.has(~blank_condition(WrittenTranslationProfile.languages)),
                                     ~ResourcePerson.interpretation_profile.has(~blank_condition(InterpretationProfile.languages)))
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(keyword_or(lambda _search_part: or_(
                ResourcePerson.written_profile.has(keyword_ilike(WrittenTranslationProfile.languages, _search_part)),
                ResourcePerson.interpretation_profile.has(keyword_ilike(InterpretationProfile.languages, _search_part)),
            ), pattern))
        elif field == "annotation_language_directions":
            if empty:
                query = query.filter(~ResourcePerson.annotation_language_skills.any())
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(ResourcePerson.annotation_language_skills.any(keyword_or(lambda _search_part: or_(
                ResourceAnnotationLanguageSkill.source_language.has(keyword_ilike(InterpretationLanguage.label, _search_part)),
                ResourceAnnotationLanguageSkill.target_language.has(keyword_ilike(InterpretationLanguage.label, _search_part)),
            ), pattern)))
        elif field in {"industries", "job_titles"}:
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            column = ResourceCareerProfile.industries if field == "industries" else ResourceCareerProfile.job_titles
            query = query.filter(~ResourcePerson.career_profile.has(~blank_condition(column, "collection")) if empty else
                                 ResourcePerson.career_profile.has(keyword_ilike(cast(column, String), pattern)))
        elif field == "years_experience":
            if empty:
                query = query.filter(~ResourcePerson.career_profile.has(ResourceCareerProfile.years_experience.is_not(None)))
                continue
            conditions = []
            if descriptor.get("min") not in (None, ""):
                conditions.append(ResourceCareerProfile.years_experience >= float(descriptor["min"]))
            if descriptor.get("max") not in (None, ""):
                conditions.append(ResourceCareerProfile.years_experience <= float(descriptor["max"]))
            if conditions:
                query = query.filter(ResourcePerson.career_profile.has(and_(*conditions)))
        elif field == "age":
            if empty:
                query = query.filter(blank_condition(ResourcePerson.birth_year_month), ResourcePerson.birth_date.is_(None), ResourcePerson.reported_age.is_(None))
                continue
            today = date.today()
            minimum, maximum = descriptor.get("min"), descriptor.get("max")
            if minimum not in (None, ""):
                cutoff = today.replace(year=today.year - int(minimum))
                month_cutoff = f"{cutoff.year:04d}-{cutoff.month:02d}"
                query = query.filter(or_(
                    ResourcePerson.birth_year_month <= month_cutoff,
                    and_(ResourcePerson.birth_year_month.is_(None), ResourcePerson.birth_date <= cutoff),
                    and_(ResourcePerson.birth_year_month.is_(None), ResourcePerson.birth_date.is_(None), ResourcePerson.reported_age >= int(minimum)),
                ))
            if maximum not in (None, ""):
                cutoff = today.replace(year=today.year - int(maximum) - 1)
                month_cutoff = f"{cutoff.year:04d}-{cutoff.month:02d}"
                query = query.filter(or_(
                    ResourcePerson.birth_year_month > month_cutoff,
                    and_(ResourcePerson.birth_year_month.is_(None), ResourcePerson.birth_date > cutoff),
                    and_(ResourcePerson.birth_year_month.is_(None), ResourcePerson.birth_date.is_(None), ResourcePerson.reported_age <= int(maximum)),
                ))
        elif field in {"dialects", "dialect_regions"}:
            column = ResourcePerson.dialects if field == "dialects" else ResourcePerson.dialect_regions
            query = query.filter(blank_condition(column, "collection") if empty else keyword_ilike(cast(column, String), f"%{str(descriptor.get('value') or '').strip()}%"))
        elif field == "region_summary":
            if empty:
                query = query.filter(*(blank_condition(column) for column in (ResourcePerson.ancestral_home, ResourcePerson.native_place, ResourcePerson.residence_address)))
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(keyword_or(lambda _search_part: or_(
                keyword_ilike(ResourcePerson.ancestral_home, _search_part),
                keyword_ilike(ResourcePerson.native_place, _search_part),
                keyword_ilike(ResourcePerson.residence_address, _search_part),
            ), pattern))
        elif field == "education_summary":
            if empty:
                query = query.filter(blank_condition(ResourcePerson.highest_education), ~ResourcePerson.education_experiences.any(or_(
                    *(~blank_condition(column) for column in (ResourceEducationExperience.institution, ResourceEducationExperience.major, ResourceEducationExperience.minor_major)))))
                continue
            value = str(descriptor.get("value") or "").strip()
            query = query.filter(_education_summary_condition(value))
        elif field == "language_summary":
            if empty:
                query = query.filter(~ResourcePerson.language_skills.any(), ~ResourcePerson.certificates.any())
                continue
            pattern = f"%{str(descriptor.get('value') or '').strip()}%"
            query = query.filter(keyword_or(lambda _search_part: or_(
                ResourcePerson.language_skills.any(
                    ResourceLanguageSkill.language.has(keyword_ilike(InterpretationLanguage.label, _search_part))
                ),
                ResourcePerson.certificates.any(or_(
                    keyword_ilike(ResourceCertificate.name, _search_part),
                    keyword_ilike(ResourceCertificate.issuer, _search_part),
                    ResourceCertificate.language.has(keyword_ilike(InterpretationLanguage.label, _search_part)),
                )),
            ), pattern))
        elif field == "project_situation":
            value = str(descriptor.get("value") or "").strip()
            from manuscript_dispatch_numbers import numbers_ready
            match = _project_situation_condition(value, include_archived=review_ready(db), with_numbers=numbers_ready(db))
            query = query.filter(match.is_not(True) if empty else match)
    # 关联筛选使用 EXISTS，人员主表不会产生重复行；避免对 JSON 字段做 DISTINCT。
    return query


def _talent_ordering(sort: str):
    score_columns = {
        "overall_score": ResourcePerson.overall_score,
        "audio_annotation_score": ResourcePerson.audio_annotation_score,
        "non_audio_annotation_score": ResourcePerson.non_audio_annotation_score,
        "collection_score": ResourcePerson.collection_score,
    }
    if sort == "updated_desc":
        return ResourcePerson.updated_at.desc(), ResourcePerson.id.desc()
    field, _, direction = sort.rpartition("_")
    column = score_columns.get(field)
    if column is None or direction not in {"asc", "desc"}:
        return ResourcePerson.updated_at.desc(), ResourcePerson.id.desc()
    primary = column.asc().nullslast() if direction == "asc" else column.desc().nullslast()
    return primary, ResourcePerson.updated_at.desc(), ResourcePerson.id.desc()


def get_talents(
    db: Session, *, skip: int = 0, limit: int = 100,
    sort: str = "updated_desc", person_ids: Optional[list[UUID]] = None,
    annotate_reviews: bool = True, **filters,
) -> list[ResourcePerson]:
    query = _talent_query(db, **filters)
    if person_ids is not None:
        query = query.filter(ResourcePerson.id.in_(person_ids))
    # 只在主键和排序列上统计、分页，避免窗口函数暂存所有匹配档案的长文本和 JSON。
    ordering = _talent_ordering(sort)
    page = (query.with_entities(ResourcePerson.id, func.count().over().label("_page_total"))
            .order_by(*ordering).offset(skip).limit(limit).subquery())
    rows = (db.query(ResourcePerson, page.c._page_total)
            .join(page, page.c.id == ResourcePerson.id)
            .options(*_person_options(), *archive_options(db))
            .order_by(*ordering).all())
    people = []
    for person, page_total in rows:
        prepare_person(db, person)
        person.__dict__["_page_total"] = int(page_total or 0)
        people.append(person)
    if annotate_reviews:
        # 同名核重结论需为整组成员计算比对指纹，开销大；不展示该状态的调用方应关闭。
        from talent_duplicate_service import annotate_review_states
        annotate_review_states(db, people)
    return people


def get_talent_path_page(db: Session, *, registered: bool | None, skip: int, limit: int):
    from resource_schemas import TalentPathRecordResponse
    filters = {} if registered is None else {"resume_path_registered": {"op": "eq", "value": registered}}
    query = _talent_query(db, field_filters=filters)
    columns = [getattr(ResourcePerson, key) for key in TalentPathRecordResponse.model_fields if key != "contact_restricted"]
    rows = query.with_entities(*columns).order_by(ResourcePerson.updated_at.desc(), ResourcePerson.id.desc()).offset(skip).limit(limit).all()
    return {"items": [dict(row._mapping) for row in rows], "total": query.count()}


def count_talents(db: Session, **filters) -> int:
    return _talent_query(db, **filters).with_entities(ResourcePerson.id).count()


def _project_history_sort_value(item: dict) -> datetime:
    value = item.get("participated_at")
    if value is None:
        return datetime.min
    return value.replace(tzinfo=None) if getattr(value, "tzinfo", None) else value


def _merge_talent_project_history_event(
    histories: dict[UUID, dict[tuple, dict]], person_id: UUID, key: tuple, *,
    project_type: str, project_id: UUID | None, project_name: str | None,
    order_no: str | None, role: str | None, source: str, status: str | None,
    participated_at: datetime | None, trial_increment: int = 0,
) -> None:
    """把一条真实业务参与记录合并到人员的逻辑项目中。"""
    if person_id not in histories:
        return
    current = histories[person_id].get(key)
    if current is None:
        current = {
            "project_type": project_type,
            "project_id": project_id,
            "project_name": project_name,
            "order_no": order_no,
            "role": role,
            "roles": [],
            "participation_sources": [],
            "status": status,
            "participated_at": participated_at,
            "trial_count": 0,
            "performance_available": project_type == "annotation",
        }
        histories[person_id][key] = current
    if role and role not in current["roles"]:
        current["roles"].append(role)
    if source not in current["participation_sources"]:
        current["participation_sources"].append(source)
    current["trial_count"] += trial_increment
    if project_name and not current.get("project_name"):
        current["project_name"] = project_name
    if order_no and not current.get("order_no"):
        current["order_no"] = order_no
    if status:
        current["status"] = status
    if participated_at and (
        not current.get("participated_at")
        or _project_history_sort_value({"participated_at": participated_at})
        > _project_history_sort_value(current)
    ):
        current["participated_at"] = participated_at


def get_talent_project_histories(
    db: Session, person_ids: Sequence[UUID],
) -> dict[UUID, list[dict]]:
    """批量汇总人才真实参与的业务项目，避免人才列表出现逐行查询。"""
    from annotation_models import AnnotationProject, AnnotationProjectAssignee
    from annotation_ops_models import AnnotationTrialRecord
    from interpretation_models import InterpretationProject, InterpretationProjectInterpreter
    from manuscript_models import ManuscriptArrangement, ManuscriptDispatch
    from models import TranslationProject, TranslationSubOrder, Translator
    from recruitment_models import RecruitmentCandidate, RecruitmentProject

    requested_ids = list(dict.fromkeys(person_ids))
    if review_ready(db) and requested_ids and not db.info.get("talent_history_direct", False):
        # 一次取得当前页主档及其归档来源，避免每行重复查询主档与来源。
        family_rows = db.query(ResourcePerson.id, ResourcePerson.archived_into_id).filter(or_(
            ResourcePerson.id.in_(requested_ids), ResourcePerson.archived_into_id.in_(requested_ids),
        )).all()
        active_ids = {identifier for identifier, parent in family_rows
                      if identifier in requested_ids and parent is None}
        source_map = {identifier: identifier for identifier in requested_ids}
        source_map.update({identifier: parent for identifier, parent in family_rows
                           if parent in active_ids and identifier not in requested_ids})
        # 递归调用只负责旧的真实业务关联读取，最后按业务键归并到有效主档。
        db.info["talent_history_direct"] = db.info.get("talent_history_direct", False)
        if not db.info["talent_history_direct"] and set(source_map) != set(requested_ids):
            db.info["talent_history_direct"] = True
            try:
                direct = get_talent_project_histories(db, list(source_map))
            finally:
                db.info["talent_history_direct"] = False
            merged = {target: {} for target in requested_ids}
            for source, events in direct.items():
                target = source_map[source]
                for event in events:
                    key = (event.get("project_type"), event.get("project_id"), event.get("order_no"))
                    if key not in merged[target]:
                        merged[target][key] = event.copy()
                    else:
                        current = merged[target][key]
                        current["trial_count"] = current.get("trial_count", 0) + event.get("trial_count", 0)
                        for field in ("roles", "participation_sources", "dispatch_order_nos"):
                            current[field] = list(dict.fromkeys(current.get(field, []) + event.get(field, [])))
                        current["role"] = "、".join(current["roles"]) or current.get("role")
                        if _project_history_sort_value(event) > _project_history_sort_value(current):
                            current["participated_at"] = event.get("participated_at")
            return {target: sorted(events.values(), key=_project_history_sort_value, reverse=True) for target, events in merged.items()}
    histories: dict[UUID, dict[tuple, dict]] = {person_id: {} for person_id in requested_ids}
    if not requested_ids:
        return {}

    def add(
        person_id: UUID, key: tuple, *, project_type: str, project_id: UUID | None,
        project_name: str | None, order_no: str | None, role: str | None,
        source: str, status: str | None, participated_at: datetime | None,
        trial_increment: int = 0,
    ) -> None:
        _merge_talent_project_history_event(
            histories, person_id, key, project_type=project_type,
            project_id=project_id, project_name=project_name, order_no=order_no,
            role=role, source=source, status=status,
            participated_at=participated_at, trial_increment=trial_increment,
        )

    translator_to_people: dict[UUID, set[UUID]] = {}
    translator_rows = db.query(Translator.id, Translator.resource_person_id).filter(or_(
        Translator.resource_person_id.in_(requested_ids),
        Translator.id.in_(requested_ids),
    )).all()
    for translator_id, resource_person_id in translator_rows:
        person_id = resource_person_id if resource_person_id in histories else translator_id
        if person_id in histories:
            translator_to_people.setdefault(translator_id, set()).add(person_id)
    translator_ids = list(translator_to_people)
    if translator_ids:
        for project in db.query(TranslationProject).filter(
            TranslationProject.translator_id.in_(translator_ids)
        ).all():
            for person_id in translator_to_people.get(project.translator_id, ()):
                add(
                    person_id, ("translation", project.id, project.order_no),
                    project_type="translation", project_id=project.id,
                    project_name=project.project_name, order_no=project.order_no,
                    role="译员", source="project_assignment", status=project.project_status,
                    participated_at=project.created_at,
                )
        for sub_order in db.query(TranslationSubOrder).filter(
            TranslationSubOrder.translator_id.in_(translator_ids)
        ).all():
            for person_id in translator_to_people.get(sub_order.translator_id, ()):
                add(
                    person_id, ("translation", sub_order.parent_project_id, sub_order.sub_order_no),
                    project_type="translation", project_id=sub_order.parent_project_id,
                    project_name=sub_order.sub_project_name, order_no=sub_order.sub_order_no,
                    role="译员", source="suborder_assignment",
                    status=getattr(sub_order, "status", None), participated_at=sub_order.created_at,
                )
        from manuscript_dispatch_numbers import numbers_ready
        # 与工作量、结算和主表相同，取消记录仅在稿件安排历史中追溯。
        lines = db.query(ManuscriptArrangement).join(
            ManuscriptDispatch, ManuscriptDispatch.id == ManuscriptArrangement.dispatch_id,
        ).filter(
            ManuscriptArrangement.status.in_(("ready", "failed", "sent")),
            ManuscriptDispatch.confirmed_at.is_not(None), ManuscriptDispatch.status != "cancelled",
        )
        with_numbers = numbers_ready(db)
        if with_numbers:
            lines = lines.options(selectinload(ManuscriptArrangement.number_record))
        for assignment in lines.filter(
            ManuscriptArrangement.translator_id.in_(translator_ids)
        ).order_by(ManuscriptArrangement.created_at, ManuscriptArrangement.id).all():
            for person_id in translator_to_people.get(assignment.translator_id, ()):
                key = ("translation", assignment.translation_project_id, assignment.order_no_snapshot)
                add(
                    person_id, key,
                    project_type="translation", project_id=assignment.translation_project_id,
                    project_name=assignment.project_name_snapshot,
                    order_no=assignment.order_no_snapshot, role="稿件译员",
                    source="manuscript_assignment", status=assignment.status,
                    participated_at=assignment.created_at,
                )
                if with_numbers and assignment.dispatch_order_no:
                    histories[person_id][key].setdefault("dispatch_order_nos", []).append(assignment.dispatch_order_no)
        for assignment, project in db.query(
            InterpretationProjectInterpreter, InterpretationProject,
        ).join(
            InterpretationProject,
            InterpretationProject.id == InterpretationProjectInterpreter.project_id,
        ).filter(InterpretationProjectInterpreter.translator_id.in_(translator_ids)).all():
            for person_id in translator_to_people.get(assignment.translator_id, ()):
                add(
                    person_id, ("interpretation", project.id),
                    project_type="interpretation", project_id=project.id,
                    project_name=project.project_name, order_no=project.order_no,
                    role="口译员", source="project_assignment", status=project.project_status,
                    participated_at=getattr(assignment, "created_at", None) or project.created_at,
                )

    # 人才项目汇总只加载需要的项目摘要字段，避免批量推荐加载整份订单及未启用的新模块字段。
    annotation_summary = Load(AnnotationProject).load_only(
        AnnotationProject.id, AnnotationProject.project_name, AnnotationProject.order_no,
        AnnotationProject.project_status,
    )
    for assignment, project in db.query(
        AnnotationProjectAssignee, AnnotationProject,
    ).join(
        AnnotationProject, AnnotationProject.id == AnnotationProjectAssignee.project_id,
    ).filter(AnnotationProjectAssignee.person_id.in_(requested_ids)).options(annotation_summary).all():
        add(
            assignment.person_id, ("annotation", project.id),
            project_type="annotation", project_id=project.id,
            project_name=project.project_name, order_no=project.order_no,
            role=assignment.assignment_role, source="formal_assignment",
            status=project.project_status, participated_at=assignment.created_at,
        )
    for trial, project in db.query(
        AnnotationTrialRecord, AnnotationProject,
    ).join(
        AnnotationProject, AnnotationProject.id == AnnotationTrialRecord.project_id,
    ).filter(AnnotationTrialRecord.person_id.in_(requested_ids)).options(annotation_summary).all():
        add(
            trial.person_id, ("annotation", project.id),
            project_type="annotation", project_id=project.id,
            project_name=project.project_name, order_no=project.order_no,
            role="试标/试采", source="trial", status=project.project_status,
            participated_at=trial.created_at, trial_increment=1,
        )
    from annotation_paired_service import talent_participations
    for participant_id, project, stage, moment in talent_participations(db, requested_ids):
        add(participant_id, ("annotation", project.id), project_type="annotation", project_id=project.id,
            project_name=project.project_name, order_no=project.order_no, role="采集" if stage == "collection" else "标注",
            source="paired_workspace", status=project.project_status, participated_at=moment)
    for candidate, project in db.query(
        RecruitmentCandidate, RecruitmentProject,
    ).join(
        RecruitmentProject, RecruitmentProject.id == RecruitmentCandidate.project_id,
    ).filter(RecruitmentCandidate.person_id.in_(requested_ids)).all():
        add(
            candidate.person_id, ("recruitment", project.id),
            project_type="recruitment", project_id=project.id,
            project_name=project.project_name, order_no=project.order_no,
            role="招聘候选人", source="candidate", status=candidate.stage or project.project_status,
            participated_at=candidate.created_at,
        )

    result: dict[UUID, list[dict]] = {}
    for person_id, items in histories.items():
        rows = list(items.values())
        for item in rows:
            item["role"] = "、".join(item["roles"]) or None
        result[person_id] = sorted(rows, key=_project_history_sort_value, reverse=True)
    return result


def get_talent_project_history(db: Session, person_id: UUID) -> list[dict]:
    """汇总单个人才在各业务项目中的真实关联，不接受手工维护。"""
    return get_talent_project_histories(db, [person_id]).get(person_id, [])


def get_talent_project_situations(
    db: Session, person_ids: Sequence[UUID],
) -> dict[UUID, dict]:
    histories = get_talent_project_histories(db, person_ids)
    return {
        person_id: {"total": len(rows), "primary": rows[0] if rows else None}
        for person_id, rows in histories.items()
    }


def get_talent_project_history_page(
    db: Session, person_id: UUID, *, keyword: str | None = None,
    project_type: str | None = None, status: str | None = None,
    skip: int = 0, limit: int = 20,
) -> dict:
    rows = get_talent_project_history(db, person_id)
    normalized_keyword = (keyword or "").strip().casefold()
    if normalized_keyword:
        rows = [item for item in rows if matches_keywords(' '.join(
            str(value or '') for value in (item.get("project_name"), item.get("order_no"), item.get("role"),
                                           *item.get("dispatch_order_nos", []))
        ), normalized_keyword)]
    if project_type:
        rows = [item for item in rows if item.get("project_type") == project_type]
    if status:
        rows = [item for item in rows if item.get("status") == status]
    return {"items": rows[skip:skip + limit], "total": len(rows)}


def get_talent_annotation_project_performance(
    db: Session, person_id: UUID, project_id: UUID,
) -> dict | None:
    """返回指定标注项目内某个人才的试标与正式安排表现。"""
    from annotation_models import (
        AnnotationProject, AnnotationProjectAssignee, AnnotationProjectLanguageItem,
    )
    from annotation_ops_models import AnnotationCustomFieldDefinition, AnnotationTrialRecord

    project = db.get(AnnotationProject, project_id)
    related_person_ids = family_ids(db, person_id)
    if not project:
        return None
    trials = db.query(AnnotationTrialRecord).filter(
        AnnotationTrialRecord.project_id == project_id,
        AnnotationTrialRecord.person_id.in_(related_person_ids),
    ).order_by(AnnotationTrialRecord.round_no, AnnotationTrialRecord.sequence_no).all()
    assignments = db.query(AnnotationProjectAssignee).options(
        joinedload(AnnotationProjectAssignee.language_item).joinedload(
            AnnotationProjectLanguageItem.source_language
        ),
        joinedload(AnnotationProjectAssignee.language_item).joinedload(
            AnnotationProjectLanguageItem.target_language
        ),
    ).filter(
        AnnotationProjectAssignee.project_id == project_id,
        AnnotationProjectAssignee.person_id.in_(related_person_ids),
    ).order_by(AnnotationProjectAssignee.sequence_no).all()
    from annotation_paired_service import talent_records
    paired_records = talent_records(db, related_person_ids, project_id)
    if not trials and not assignments and not paired_records:
        return None
    definitions = db.query(AnnotationCustomFieldDefinition).filter(
        AnnotationCustomFieldDefinition.project_id == project_id,
        AnnotationCustomFieldDefinition.table_code.in_(("trial", "assignment")),
    ).order_by(
        AnnotationCustomFieldDefinition.table_code,
        AnnotationCustomFieldDefinition.sequence_no,
    ).all()
    roles: list[str] = []
    sources: list[str] = []
    for value in [*(item.assignment_role for item in assignments), *("试标/试采" for _ in trials)]:
        if value and value not in roles:
            roles.append(value)
    if assignments:
        sources.append("formal_assignment")
    if trials:
        sources.append("trial")
    if paired_records:
        sources.append("paired_workspace")
        roles.extend(dict.fromkeys("采集" if item["stage"] == "collection" else "标注" for item in paired_records))
    timestamps = [
        item.created_at for item in [*trials, *assignments] if item.created_at is not None
    ]
    project_summary = {
        "project_type": "annotation", "project_id": project.id,
        "project_name": project.project_name, "order_no": project.order_no,
        "role": "、".join(roles) or None, "roles": roles,
        "participation_sources": sources, "status": project.project_status,
        "participated_at": max(timestamps) if timestamps else project.created_at,
        "trial_count": len(trials), "performance_available": True,
    }
    field_rows = lambda table_code: [
        {
            "id": item.id, "field_label": item.field_label,
            "data_type": item.data_type, "sequence_no": item.sequence_no,
        }
        for item in definitions if item.table_code == table_code
    ]
    return {
        "person_id": person_id,
        "paired_records": paired_records,
        "project": project_summary,
        "trial_fields": field_rows("trial"),
        "assignment_fields": field_rows("assignment"),
        "trials": [{
            "id": item.id, "round_no": item.round_no,
            "activity_type": item.activity_type,
            "duty_role": item.duty_role,
            "candidate_stage": item.candidate_stage,
            "language_label": (
                db.get(AnnotationProjectLanguageItem, item.language_item_id).display
                if item.language_item_id else None
            ),
            "trial_status": item.trial_status, "trial_result": item.trial_result,
            "willingness_level": item.willingness_level,
            "willingness_text": item.willingness_text,
            "quote_amount": item.quote_amount,
            "quote_currency": item.quote_currency,
            "billing_unit": item.billing_unit,
            "started_at": item.started_at,
            "deadline_at": item.deadline_at,
            "submitted_at": item.submitted_at,
            "result_note": item.result_note,
            "cooperation_level": item.cooperation_level,
            "cooperation_note": item.cooperation_note,
            "punctuality_level": item.punctuality_level,
            "punctuality_note": item.punctuality_note,
            "overall_score": item.overall_score,
            "manager_comment": item.manager_comment,
            "custom_values": item.custom_values or {}, "created_at": item.created_at,
            "updated_at": item.updated_at,
        } for item in trials],
        "assignments": [{
            "id": item.id, "assignment_role": item.assignment_role,
            "assignment_status": item.assignment_status,
            "language_label": item.language_item.display if item.language_item else None,
            "quality_score": item.quality_score, "evaluation_note": item.evaluation_note,
            "custom_values": item.custom_values or {}, "created_at": item.created_at,
            "updated_at": item.updated_at,
        } for item in assignments],
    }


def find_duplicate_talents(
    db: Session,
    *,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    exclude_id: Optional[UUID] = None,
) -> list[dict]:
    normalized_phone = normalize_phone(phone)
    normalized_email = normalize_email(email)
    if not normalized_phone and not normalized_email:
        return []
    # 归档来源的联系方式仍指向有效主档，防止同一人被重新建档。
    query = db.query(ResourcePerson)
    conditions = []
    bind = db.get_bind()
    is_postgresql = bind is not None and bind.dialect.name == "postgresql"
    if normalized_phone and is_postgresql:
        conditions.extend([
            func.regexp_replace(ResourcePerson.primary_phone, r"\D", "", "g") == normalized_phone,
            func.regexp_replace(ResourcePerson.secondary_phone, r"\D", "", "g") == normalized_phone,
        ])
    if normalized_email:
        conditions.extend([
            func.lower(func.trim(ResourcePerson.primary_email)) == normalized_email,
            func.lower(func.trim(ResourcePerson.secondary_email)) == normalized_email,
        ])
    if conditions and not (normalized_phone and not is_postgresql):
        query = query.filter(or_(*conditions))
    if exclude_id:
        query = query.filter(ResourcePerson.id != exclude_id)
    result = []
    for person in query.limit(500).all():
        match_fields = []
        if normalized_phone in {normalize_phone(person.primary_phone), normalize_phone(person.secondary_phone)}:
            match_fields.append("phone")
        if normalized_email in {normalize_email(person.primary_email), normalize_email(person.secondary_email)}:
            match_fields.append("email")
        if not match_fields:
            continue
        effective_id = canonical_id(db, person.id)
        if exclude_id and effective_id == canonical_id(db, exclude_id):
            continue
        if effective_id != person.id:
            person = get_talent(db, effective_id)
        existing = next((item for item in result if item["id"] == str(person.id)), None)
        if existing:
            existing["match_fields"] = list(dict.fromkeys(existing["match_fields"] + match_fields))
            continue
        result.append({
            "id": str(person.id),
            "resource_code": person.resource_code,
            "full_name": person.full_name,
            "primary_phone": person.primary_phone,
            "primary_email": person.primary_email,
            "match_fields": match_fields,
        })
        if len(result) >= 20:
            break
    return result


def _sync_capabilities(db: Session, person: ResourcePerson, payload) -> None:
    existing = {item.capability_type: item for item in person.capabilities}
    incoming = {item.capability_type: item for item in payload.capabilities}
    for capability_type, capability in incoming.items():
        values = capability.model_dump()
        row = existing.get(capability_type)
        if row:
            for key, value in values.items():
                setattr(row, key, value)
            row.updated_at = business_now()
        else:
            person.capabilities.append(ResourceCapability(source="manual", **values))
    for capability_type, row in existing.items():
        if capability_type not in incoming:
            row.status = "inactive"
            row.updated_at = business_now()


def _sync_profiles(db: Session, person: ResourcePerson, payload) -> None:
    for field, model in PROFILE_FIELDS.items():
        profile_input = getattr(payload, field)
        current = getattr(person, field)
        if profile_input is None:
            continue
        values = profile_input.model_dump()
        if current is None:
            setattr(person, field, model(**values))
        else:
            for key, value in values.items():
                setattr(current, key, value)


def _sync_annotation_language_skills(db: Session, person: ResourcePerson, payload) -> None:
    incoming = payload.annotation_language_skills
    language_ids = {
        value
        for item in incoming
        for value in (item.source_language_id, item.target_language_id)
        if value is not None
    }
    if language_ids:
        found = {
            value for (value,) in db.query(InterpretationLanguage.id)
            .filter(InterpretationLanguage.id.in_(language_ids)).all()
        }
        if found != language_ids:
            raise ValueError("标注语种/方言中包含不存在的语种")
    existing_by_key = {
        (item.source_language_id, item.target_language_id): item
        for item in person.annotation_language_skills
    }
    incoming_by_key = {
        (item.source_language_id, item.target_language_id): item
        for item in incoming
    }
    for key, row in list(existing_by_key.items()):
        if key not in incoming_by_key:
            person.annotation_language_skills.remove(row)
    for key, item in incoming_by_key.items():
        if key not in existing_by_key:
            person.annotation_language_skills.append(
                ResourceAnnotationLanguageSkill(**item.model_dump())
            )


def _sync_display_name(person: ResourcePerson) -> None:
    candidates = [
        person.chinese_name, person.english_name, person.nickname,
        *(person.other_names or []), person.full_name,
    ]
    person.full_name = next((str(value).strip() for value in candidates if str(value or "").strip()), "未命名人才")


def _sync_owned_collections(db: Session, person: ResourcePerson, payload) -> None:
    language_ids = {
        item.language_id for item in payload.language_skills
    } | {
        item.language_id for item in payload.certificates if item.language_id is not None
    }
    if language_ids:
        found = {
            value for (value,) in db.query(InterpretationLanguage.id)
            .filter(InterpretationLanguage.id.in_(language_ids)).all()
        }
        if found != language_ids:
            raise ValueError("人才语言或证书中包含不存在的语种")

    def sync(items, incoming, model):
        existing = {item.id: item for item in items}
        incoming_ids = {item.id for item in incoming if item.id is not None}
        unknown = incoming_ids - set(existing)
        if unknown:
            raise ValueError("提交的数据包含不属于当前人才的子记录")
        for row in list(items):
            if row.id not in incoming_ids:
                items.remove(row)
        for value in incoming:
            data = value.model_dump(exclude={"id", "period"})
            if model is ResourceLanguageSkill and "accent" not in value.model_fields_set:
                data.pop("accent", None)
            if value.id is None:
                items.append(model(**data))
            else:
                row = existing[value.id]
                if model is ResourceLanguageSkill and "expected_accent" in value.model_fields_set and (row.accent or "") != (value.expected_accent or ""):
                    raise ValueError("语言口音已被其他人修改，请保留草稿并重新加载人才资料")
                for key, field_value in data.items():
                    setattr(row, key, field_value)

    sync(person.education_experiences, payload.education_experiences, ResourceEducationExperience)
    sync(person.language_skills, payload.language_skills, ResourceLanguageSkill)
    sync(person.certificates, payload.certificates, ResourceCertificate)


def _legacy_translation_type(capability_types: set[str]) -> Optional[str]:
    if {"written_translation", "interpretation"}.issubset(capability_types):
        return "笔译/口译"
    if "interpretation" in capability_types:
        return "口译"
    if "written_translation" in capability_types:
        return "笔译"
    return None


def _sync_legacy_translator(db: Session, person: ResourcePerson) -> None:
    """为旧项目外键和排期保留 translator 兼容记录。"""
    from models import Translator

    capability_types = {
        item.capability_type for item in person.capabilities if item.status != "inactive"
    }
    translator = db.query(Translator).filter(Translator.id == person.id).first()
    if not capability_types.intersection({"written_translation", "interpretation"}):
        return
    written = person.written_profile
    oral = person.interpretation_profile
    values = {
        "translator_code": person.resource_code,
        "translator_name": person.full_name,
        "cooperation_type": person.cooperation_type,
        "contact_info": person.contact_info,
        "translation_type": _legacy_translation_type(capability_types),
        "interpretation_level": oral.interpretation_level if oral else None,
        "quality_score": (written.quality_score if written else None) or (oral.quality_score if oral else None),
        "direction": (written.direction if written else None) or (oral.direction if oral else None),
        "languages": (written.languages if written else None) or (oral.languages if oral else None),
        "gender": person.gender,
        "height": person.height,
        "appearance": person.appearance,
        "nationality": person.nationality,
        "ethnicity": person.ethnicity,
        "phone": person.primary_phone,
        "phone2": person.secondary_phone,
        "email1": person.primary_email,
        "email2": person.secondary_email,
        "resume_path": person.resume_path,
        "other_contact": person.other_contact,
        "overall_rating": person.overall_rating,
        "first_contact_date": person.first_contact_date,
        "remarks": person.remarks,
        "status": person.status,
        "resource_person_id": person.id,
        "default_priority": written.default_priority if written else 0,
        "schedule_remarks": written.schedule_remarks if written else None,
        "available_time_slot": written.available_time_slot if written else None,
        "daily_accept_count": written.daily_accept_count if written else None,
        "hourly_speed": written.hourly_speed if written else None,
        "daily_word_capacity": written.daily_word_capacity if written else None,
        "can_cloud_edit": written.can_cloud_edit if written else None,
        "can_revision": written.can_revision if written else None,
        "domain_skills": (written.domain_skills if written else None) or (oral.domain_skills if oral else []),
        "availability_updated_at": written.availability_updated_at if written else None,
    }
    if translator is None:
        translator = Translator(id=person.id, **values)
        db.add(translator)
    else:
        for key, value in values.items():
            setattr(translator, key, value)


def _record_talent_operation(person: ResourcePerson, actor) -> None:
    """记录实际保存档案的登录用户，保留姓名快照以便溯源。"""
    if actor is None:
        return
    person.operated_by = actor.id
    person.operator_name = (actor.full_name or "").strip() or actor.username
    person.operated_at = business_now()


def create_talent(
    db: Session, payload: ResourcePersonCreate, idempotency_key: Optional[str] = None,
    *, commit: bool = True, actor=None,
) -> ResourcePerson:
    lock_account_writes(db)
    duplicates = find_duplicate_talents(
        db, phone=payload.primary_phone, email=payload.primary_email
    )
    if duplicates and not payload.allow_duplicate:
        raise TalentDuplicateError(duplicates)
    data = payload.model_dump(exclude={
        "resume_processing_source", "resume_profile", "settlement", "capabilities", "written_profile", "interpretation_profile",
        "annotation_profile", "annotation_language_skills", "career_profile",
        "education_experiences", "language_skills", "certificates", "allow_duplicate",
        *ACCOUNT_FIELDS,
    })
    person = ResourcePerson(
        duplicate_review_required=bool(duplicates and payload.allow_duplicate),
        idempotency_key=idempotency_key, **data,
    )
    _record_talent_operation(person, actor)
    db.add(person)
    db.flush()
    write_talent_accounts(db, person, payload, actor=actor, creating=True)
    _sync_capabilities(db, person, payload)
    _sync_profiles(db, person, payload)
    _sync_annotation_language_skills(db, person, payload)
    _sync_owned_collections(db, person, payload)
    _sync_display_name(person)
    save_resume_profile(db, person, payload, actor)
    save_settlement(db, person, payload, actor)
    record_evaluation_changes(db, person, {}, actor)
    db.flush()
    _sync_legacy_translator(db, person)
    if payload.resume_processing_source:
        from resume_processing_service import sync_person
        if payload.resume_processing_source not in ('口译项目','标注项目'):
            raise ValueError('简历处理来源无效')
        sync_person(db, person, payload.resume_processing_source, actor_id=actor.id if actor else None)
    if commit:
        db.commit()
    else:
        db.flush()
    return get_talent(db, person.id)


def update_talent_name(
    db: Session, person_id: UUID, full_name: str, *, actor=None,
) -> Optional[ResourcePerson]:
    """只修改姓名，避免账号页快速纠错时覆盖人才档案的其他字段。"""
    lock_account_writes(db)
    person = get_talent(db, person_id)
    assert_writable(db, person)
    if not person:
        return None
    edit_before = begin_edit(db, person, None)
    if person.full_name != full_name:
        _record_talent_operation(person, actor)
        person.full_name = full_name
        person.updated_at = business_now()
        db.flush()
        _sync_legacy_translator(db, person)
        finish_edit(db, person, edit_before, actor, 'quick_name')
        db.commit()
        return get_talent(db, person.id)
    return person


def update_talent_status(
    db: Session, person_id: UUID, status: str, *, actor=None,
) -> Optional[ResourcePerson]:
    lock_account_writes(db)
    person = get_talent(db, person_id)
    assert_writable(db, person)
    if not person:
        return None
    edit_before = begin_edit(db, person, None)
    if person.status != status:
        _record_talent_operation(person, actor)
        person.status = status
        person.updated_at = business_now()
        db.flush()
        _sync_legacy_translator(db, person)
        finish_edit(db, person, edit_before, actor, 'quick_status')
        db.commit()
        return get_talent(db, person.id)
    return person


def update_talent(
    db: Session,
    person_id: UUID,
    payload: ResourcePersonUpdate,
    *,
    check_contact_duplicates: bool = True,
    actor=None,
    audit_source: str = 'manual',
) -> Optional[ResourcePerson]:
    lock_account_writes(db)
    person = get_talent(db, person_id)
    assert_writable(db, person)
    if not person:
        return None
    edit_before = begin_edit(db, person, getattr(payload, 'expected_updated_at', None))
    evaluation_before = evaluation_snapshot(person)
    db.refresh(person, attribute_names=["wechat_account", "wechat_accounts", "wechat_accounts_revision", "wechat_contact_state"])
    write_talent_accounts(db, person, payload, actor=actor)
    duplicates = find_duplicate_talents(
        db, phone=payload.primary_phone, email=payload.primary_email, exclude_id=person_id
    ) if check_contact_duplicates else []
    if duplicates and not payload.allow_duplicate:
        raise TalentDuplicateError(duplicates)
    data = payload.model_dump(exclude={
        "expected_updated_at", "resume_profile", "settlement", "capabilities", "written_profile", "interpretation_profile",
        "annotation_profile", "annotation_language_skills", "career_profile",
        "education_experiences", "language_skills", "certificates", "allow_duplicate",
        *ACCOUNT_FIELDS,
    })
    # 空编号由数据库生成；编辑已有档案时不清空稳定标识。
    if 'reported_age' not in payload.model_fields_set:
        data.pop('reported_age', None)
    if not data.get("resource_code") and person.resource_code:
        data.pop("resource_code", None)
    for key, value in data.items():
        setattr(person, key, value)
    if duplicates and payload.allow_duplicate:
        person.duplicate_review_required = True
    _sync_capabilities(db, person, payload)
    _sync_profiles(db, person, payload)
    _sync_annotation_language_skills(db, person, payload)
    _sync_owned_collections(db, person, payload)
    _sync_display_name(person)
    record_evaluation_changes(db, person, evaluation_before, actor)
    save_resume_profile(db, person, payload, actor)
    save_settlement(db, person, payload, actor)
    _record_talent_operation(person, actor)
    person.updated_at = business_now()
    db.flush()
    _sync_legacy_translator(db, person)
    finish_edit(db, person, edit_before, actor, audit_source)
    db.commit()
    return get_talent(db, person.id)


def update_recruitment_talent(
    db: Session,
    person_id: UUID,
    payload: ResourcePersonUpdate,
    *,
    check_contact_duplicates: bool = True,
    actor=None,
) -> Optional[ResourcePerson]:
    """招聘端只更新人员主档与职业档案，不改写专业能力。"""
    lock_account_writes(db)
    person = get_talent(db, person_id)
    assert_writable(db, person)
    if not person:
        return None
    edit_before = begin_edit(db, person, getattr(payload, 'expected_updated_at', None))
    db.refresh(person, attribute_names=["wechat_account", "wechat_accounts", "wechat_accounts_revision", "wechat_contact_state"])
    write_talent_accounts(db, person, payload, actor=actor)
    duplicates = find_duplicate_talents(
        db, phone=payload.primary_phone, email=payload.primary_email, exclude_id=person_id
    ) if check_contact_duplicates else []
    if duplicates and not payload.allow_duplicate:
        raise TalentDuplicateError(duplicates)
    data = payload.model_dump(exclude={
        "expected_updated_at", "resume_profile", "settlement", "capabilities", "written_profile", "interpretation_profile",
        "annotation_profile", "annotation_language_skills", "career_profile",
        "education_experiences", "language_skills", "certificates", "allow_duplicate",
        *TALENT_MANAGED_FIELDS,
        *ACCOUNT_FIELDS,
    })
    # 空编号由数据库生成；编辑已有档案时不清空稳定标识。
    if not data.get("resource_code") and person.resource_code:
        data.pop("resource_code", None)
    for key, value in data.items():
        setattr(person, key, value)
    if duplicates and payload.allow_duplicate:
        person.duplicate_review_required = True
    if payload.career_profile is not None:
        values = payload.career_profile.model_dump()
        if person.career_profile is None:
            person.career_profile = ResourceCareerProfile(**values)
        else:
            for key, value in values.items():
                setattr(person.career_profile, key, value)
    _sync_owned_collections(db, person, payload)
    _sync_display_name(person)
    save_resume_profile(db, person, payload, actor, allow_cat=False)
    save_settlement(db, person, payload, actor)
    _record_talent_operation(person, actor)
    person.updated_at = business_now()
    db.flush()
    _sync_legacy_translator(db, person)
    finish_edit(db, person, edit_before, actor, 'recruitment')
    db.commit()
    return get_talent(db, person.id)


def talent_has_capability(
    db: Session,
    person_id: UUID,
    capability_type: str,
    *,
    active_only: bool = True,
) -> bool:
    query = db.query(ResourceCapability.id).join(ResourcePerson).filter(
        ResourceCapability.person_id == person_id,
        ResourceCapability.capability_type == capability_type,
        ResourcePerson.status != "inactive",
    )
    if active_only:
        query = query.filter(ResourceCapability.status == "active")
    return query.first() is not None


def translator_has_capability(db: Session, translator_id: UUID, capability_type: str) -> bool:
    from models import Translator

    person_id = db.query(Translator.resource_person_id).filter(Translator.id == translator_id).scalar()
    return bool(person_id and talent_has_capability(db, person_id, capability_type))


def sync_legacy_translator_to_talent(db: Session, translator) -> ResourcePerson:
    """旧译员接口新增或修改后同步统一人才主档。"""
    lock_account_writes(db)
    person = db.query(ResourcePerson).filter(ResourcePerson.id == translator.id).first()
    assert_writable(db, person)
    if person is None:
        person = ResourcePerson(id=translator.id, full_name=translator.translator_name)
        db.add(person)
    person.resource_code = translator.translator_code or person.resource_code
    person.full_name = translator.translator_name
    person.cooperation_type = translator.cooperation_type
    person.contact_info = translator.contact_info
    person.primary_phone = translator.phone
    person.secondary_phone = translator.phone2
    person.primary_email = normalize_email(translator.email1)
    person.secondary_email = normalize_email(translator.email2)
    person.other_contact = translator.other_contact
    person.resume_path = translator.resume_path
    person.gender = translator.gender
    person.height = translator.height
    person.appearance = translator.appearance
    person.nationality = translator.nationality
    person.ethnicity = translator.ethnicity
    person.overall_rating = translator.overall_rating
    person.first_contact_date = translator.first_contact_date
    person.remarks = translator.remarks
    person.status = translator.status or "standby"
    # 兼容表是已持久化记录，必须先确保新主档已插入，
    # 再更新其外键；否则 PostgreSQL 会在同一次 flush 中先执行 UPDATE。
    db.flush([person])
    db.refresh(person, attribute_names=["resource_code"])
    if not translator.translator_code:
        translator.translator_code = person.resource_code
    translator.resource_person_id = translator.id

    raw_type = (translator.translation_type or "").strip()
    oral = any(token in raw_type for token in ("口译", "同传", "交传"))
    written = "笔译" in raw_type or not oral or "/" in raw_type
    existing = {item.capability_type: item for item in person.capabilities}
    for capability_type in (["written_translation"] if written else []) + (["interpretation"] if oral else []):
        if capability_type not in existing:
            person.capabilities.append(ResourceCapability(
                capability_type=capability_type,
                status="active",
                source="legacy_translator",
                review_required=not bool(raw_type),
            ))
    if written:
        if person.written_profile is None:
            person.written_profile = WrittenTranslationProfile()
        profile = person.written_profile
        for key in (
            "languages", "direction", "domain_skills", "quality_score", "default_priority",
            "daily_accept_count", "hourly_speed", "daily_word_capacity", "can_cloud_edit",
            "can_revision", "available_time_slot", "schedule_remarks", "availability_updated_at",
        ):
            setattr(profile, key, getattr(translator, key))
    if oral:
        if person.interpretation_profile is None:
            person.interpretation_profile = InterpretationProfile()
        profile = person.interpretation_profile
        profile.languages = translator.languages
        profile.direction = translator.direction
        profile.interpretation_level = translator.interpretation_level
        profile.quality_score = translator.quality_score
        profile.domain_skills = translator.domain_skills or []
        profile.interpretation_modes = [
            value for value, token in (("simultaneous", "同传"), ("consecutive", "交传"))
            if token in raw_type
        ]
    return person


def backfill_resource_people(db: Session) -> dict[str, int]:
    """幂等回填旧译员和招聘候选人，不删除或改写历史项目。"""
    from interpretation_models import InterpretationProjectInterpreter
    from manuscript_models import ManuscriptArrangement
    from models import TranslationProject, TranslationSubOrder, Translator
    from recruitment_models import RecruitmentCandidate

    counters = {"translators": 0, "candidates": 0, "candidate_reused": 0}
    written_ids = {
        value for (value,) in db.query(TranslationProject.translator_id)
        .filter(TranslationProject.translator_id.is_not(None)).all()
    }
    written_ids.update(
        value for (value,) in db.query(TranslationSubOrder.translator_id)
        .filter(TranslationSubOrder.translator_id.is_not(None)).all()
    )
    written_ids.update(value for (value,) in db.query(ManuscriptArrangement.translator_id).all())
    oral_ids = {value for (value,) in db.query(InterpretationProjectInterpreter.translator_id).all()}

    for translator in db.query(Translator).all():
        existed = db.query(ResourcePerson.id).filter(ResourcePerson.id == translator.id).first()
        person = sync_legacy_translator_to_talent(db, translator)
        raw_type = (translator.translation_type or "").strip()
        explicit_oral = any(token in raw_type for token in ("口译", "同传", "交传"))
        explicit_written = "笔译" in raw_type
        capability_types = {item.capability_type: item for item in person.capabilities}
        if translator.id in written_ids or explicit_written or not explicit_oral:
            if "written_translation" not in capability_types:
                person.capabilities.append(ResourceCapability(
                    capability_type="written_translation", status="active",
                    source="legacy_backfill", review_required=not explicit_written,
                ))
            elif not explicit_written and translator.id not in written_ids:
                capability_types["written_translation"].review_required = True
        if translator.id in oral_ids or explicit_oral:
            if "interpretation" not in capability_types:
                person.capabilities.append(ResourceCapability(
                    capability_type="interpretation", status="active",
                    source="legacy_backfill", review_required=False,
                ))
        if not existed:
            counters["translators"] += 1
    db.flush()

    for candidate in db.query(RecruitmentCandidate).filter(
        RecruitmentCandidate.person_id.is_(None)
    ).all():
        phone, email = extract_contact_identifiers(candidate.contact_info)
        duplicates = find_duplicate_talents(db, phone=phone, email=email)
        if len(duplicates) == 1:
            candidate.person_id = duplicates[0]["id"]
            counters["candidate_reused"] += 1
            continue
        person = ResourcePerson(
            full_name=candidate.candidate_name,
            contact_info=candidate.contact_info,
            primary_phone=phone,
            primary_email=email,
            resume_path=candidate.resume_path,
            status="standby",
            duplicate_review_required=len(duplicates) > 1,
        )
        db.add(person)
        db.flush()
        candidate.person_id = person.id
        counters["candidates"] += 1
    db.commit()
    return counters
