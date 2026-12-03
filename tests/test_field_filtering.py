import json

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import CompileError
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from annotation_models import AnnotationProject
from annotation_service import (
    _annotation_project_ordering,
    _apply_filters as apply_annotation_filters,
    _latest_progress_expressions,
)
from crud import _apply_client_filters, _apply_consultation_filters, _apply_translation_project_filters, get_translation_projects
from field_filtering import parse_field_filters
from interpretation_models import InterpretationProject
from interpretation_service import _apply_filters as apply_interpretation_filters
from models import Client, Consultation, SubClient, TranslationProject
from recruitment_models import RecruitmentProject
from recruitment_service import _apply_filters as apply_recruitment_filters
from resource_service import _talent_query
from resource_request_service import _view_filter_sql
from routers.clients import _field_filters as client_field_filters
from routers.consultations import _field_filters as consultation_field_filters
from routers.annotation_projects import _field_filters as annotation_field_filters
from routers.interpretation_projects import _field_filters as interpretation_field_filters
from routers.recruitment_projects import _field_filters as recruitment_field_filters
from routers.resource_requests import _field_filters as request_field_filters
from routers.talents import _field_filters as talent_field_filters
from routers.translation_projects import _field_filters as translation_field_filters
from routers.manuscript_arrangements import (
    _dispatch_field_filters as manuscript_dispatch_field_filters,
    _project_field_filters as manuscript_project_field_filters,
)


def encoded(value):
    return json.dumps(value, ensure_ascii=False)


def compiled_sql(statement):
    if hasattr(statement, "statement"):
        statement = statement.statement
    try:
        return str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})).lower()
    except CompileError:
        return str(statement.compile(dialect=postgresql.dialect())).lower()


def project_query(model):
    return select(model.id).outerjoin(Client, model.client_id == Client.id).outerjoin(SubClient, model.sub_client_id == SubClient.id)


class RecordingTranslationQuery:
    def __init__(self):
        self.ordering = ()

    def options(self, *_args):
        return self

    def outerjoin(self, *_args):
        return self

    def filter(self, *_args):
        return self

    def add_columns(self, *_args):
        return self

    def order_by(self, *ordering):
        self.ordering = ordering
        return self

    def offset(self, _value):
        return self

    def limit(self, _value):
        return self

    def all(self):
        return []


class RecordingTranslationDb:
    def __init__(self):
        self.query_instance = RecordingTranslationQuery()

    def query(self, _model):
        return self.query_instance


@pytest.mark.parametrize(
    ("parser", "payload"),
    [
        (client_field_filters, {"client_name": {"op": "contains", "value": "信实"}}),
        (translation_field_filters, {"project_status": {"op": "in", "value": ["confirmed", "paused"]}}),
        (translation_field_filters, {"sub_client_short_name": {"op": "contains", "value": "子客户"}}),
        (translation_field_filters, {"translator_return_time": {"op": "between", "from": "2026-09-01", "to": "2026-09-30"}}),
        (interpretation_field_filters, {"scheduled_date": {"op": "between", "from": "2026-08-01", "to": "2026-08-31"}}),
        (recruitment_field_filters, {"candidate_count": {"op": "between", "min": 1, "max": 5}}),
        (talent_field_filters, {"duplicate_review_required": {"op": "eq", "value": True}}),
        (talent_field_filters, {"project_situation": {"op": "contains", "value": "TP-2609"}}),
        (request_field_filters, {"languages": {"op": "in", "value": ["00000000-0000-0000-0000-000000000001"]}}),
        (request_field_filters, {"demand_status": {"op": "in", "value": ["confirmed", "cancelled"]}}),
        (consultation_field_filters, {"editor_id": {"op": "in", "value": ["00000000-0000-0000-0000-000000000001"]}}),
        (consultation_field_filters, {"follow_up_count": {"op": "between", "min": 1, "max": 5}}),
        (manuscript_project_field_filters, {"project_status": {"op": "in", "value": ["confirmed", "organized"]}}),
        (manuscript_dispatch_field_filters, {"completion_status": {"op": "in", "value": ["pending"]}}),
        (manuscript_dispatch_field_filters, {"completion_remarks": {"op": "contains", "value": "已返稿"}}),
        (client_field_filters, {"english_short_name": {"op": "is_empty"}}),
        (consultation_field_filters, {"editor_id": {"op": "is_empty"}}),
        (translation_field_filters, {"customer_deadline_time": {"op": "is_empty"}}),
        (interpretation_field_filters, {"locations": {"op": "is_empty"}}),
        (recruitment_field_filters, {"service_fee_amount": {"op": "is_empty"}}),
        (request_field_filters, {"languages": {"op": "is_empty"}}),
        (manuscript_dispatch_field_filters, {"completion_status": {"op": "is_empty"}}),
    ],
)
def test_module_field_filter_contract_accepts_supported_shapes(parser, payload):
    assert parser(encoded(payload)) == payload


@pytest.mark.parametrize(
    ("parser", "payload"),
    [
        (client_field_filters, {"unknown": {"op": "contains", "value": "x"}}),
        (translation_field_filters, {"word_count": {"op": "contains", "value": "10"}}),
        (translation_field_filters, {"translator_return_time": {"op": "contains", "value": "2026-09"}}),
        (interpretation_field_filters, {"translator_id": {"op": "contains", "value": "x"}}),
        (recruitment_field_filters, {"candidate_count": {"op": "eq", "value": 2}}),
        (talent_field_filters, {"status": {"op": "contains", "value": "active"}}),
        (request_field_filters, {"requested_at": {"op": "eq", "value": "2026-08-30"}}),
        (consultation_field_filters, {"follow_up_count": {"op": "contains", "value": "2"}}),
        (manuscript_project_field_filters, {"customer_deadline_time": {"op": "contains", "value": "2026-09"}}),
        (manuscript_dispatch_field_filters, {"unknown": {"op": "contains", "value": "x"}}),
        (translation_field_filters, {"excluded_project_status": {"op": "is_empty"}}),
    ],
)
def test_module_field_filter_contract_rejects_unknown_fields_and_wrong_operators(parser, payload):
    with pytest.raises(HTTPException) as exc_info:
        parser(encoded(payload))
    assert exc_info.value.status_code == 422


def test_parse_field_filters_rejects_malformed_json_and_empty_in_values():
    with pytest.raises(HTTPException) as malformed:
        parse_field_filters("{")
    assert malformed.value.status_code == 422

    with pytest.raises(HTTPException) as empty_values:
        parse_field_filters(encoded({"status": {"op": "in", "value": []}}))
    assert empty_values.value.status_code == 422


def test_talent_contact_filters_remain_super_admin_only():
    payload = {"primary_phone": {"op": "contains", "value": "138"}}

    assert talent_field_filters(encoded(payload), allow_contact_filters=True) == payload
    with pytest.raises(HTTPException) as exc_info:
        talent_field_filters(encoded(payload), allow_contact_filters=False)
    assert exc_info.value.status_code == 403


def test_translation_parent_and_sub_client_filters_are_independent():
    parent_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={"client_short_name": {"op": "contains", "value": "母客户"}},
    ))
    sub_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={"sub_client_short_name": {"op": "contains", "value": "子客户"}},
    ))

    assert "client.client_short_name" in parent_sql
    assert "sub_client.client_short_name" not in parent_sql.split("where", 1)[-1]
    assert "sub_client.client_short_name" in sub_sql


def test_translation_parent_and_sub_client_full_name_filters_are_independent():
    parent_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={"client_name": {"op": "contains", "value": "母客户全称"}},
    ))
    sub_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={"sub_client_name": {"op": "contains", "value": "子客户全称"}},
    ))

    assert "client.client_name ilike" in parent_sql
    assert "sub_client.client_name ilike" in sub_sql


def test_consultation_field_filters_compile_multi_select_ranges_and_client_text():
    query = select(Consultation.id).outerjoin(Client, Consultation.client_id == Client.id).outerjoin(
        SubClient, Consultation.sub_client_id == SubClient.id,
    )
    sql = compiled_sql(_apply_consultation_filters(
        query,
        field_filters={
            "client_short_name": {"op": "contains", "value": "信实"},
            "status": {"op": "in", "value": ["following", "emphasis"]},
            "consultation_type": {"op": "in", "value": ["笔译项目", "口译项目"]},
            "follow_up_count": {"op": "between", "min": 1, "max": 3},
        },
    ))

    assert "client.client_short_name ilike" in sql
    assert "consultation.status in" in sql
    assert "translation" in sql and "interpretation" in sql
    assert "consultation.follow_up_count >=" in sql
    assert "consultation.follow_up_count <=" in sql


def test_annotation_project_manager_filter_contract_accepts_multi_select():
    payload = {
        "project_manager_id": {
            "op": "in",
            "value": ["00000000-0000-0000-0000-000000000001"],
        },
    }

    assert annotation_field_filters(encoded(payload), Session()) == payload


def test_annotation_latest_progress_date_filter_contract_and_sql():
    payload = {
        "latest_progress_effective_on": {
            "op": "between",
            "from": "2026-09-01",
            "to": "2026-09-07",
        },
    }

    assert annotation_field_filters(encoded(payload), Session()) == payload
    sql = compiled_sql(apply_annotation_filters(
        project_query(AnnotationProject),
        field_filters=payload,
    ))
    assert "annotation_project_status_history" in sql
    assert "effective_on" in sql
    assert ">= '2026-09-01 00:00:00'" in sql
    assert "< '2026-09-08 00:00:00'" in sql


def test_annotation_latest_progress_expressions_cover_node_date_and_last_filled_time():
    effective_on, changed_at = _latest_progress_expressions()
    effective_sql = compiled_sql(effective_on)
    changed_sql = compiled_sql(changed_at)

    assert "effective_on desc" in effective_sql
    assert "changed_at desc" in effective_sql
    assert "max(annotation_project_status_history.changed_at)" in changed_sql


def test_annotation_list_sort_defaults_to_order_number():
    route = next(
        route for route in __import__("routers.annotation_projects", fromlist=["router"]).router.routes
        if route.path.endswith("/page")
    )
    sort_param = next(param for param in route.dependant.query_params if param.name == "sort")

    assert sort_param.default == "order_no_desc"


def test_annotation_list_sort_switches_to_latest_progress_node():
    effective_on, changed_at = _latest_progress_expressions()

    default_ordering = _annotation_project_ordering(
        "order_no_desc", effective_on, changed_at,
    )
    progress_ordering = _annotation_project_ordering(
        "latest_progress_desc", effective_on, changed_at,
    )

    assert "annotation_project.order_no desc" in compiled_sql(default_ordering[0])
    assert "max(annotation_project_status_history.changed_at)" in compiled_sql(progress_ordering[0])
    assert "effective_on desc" in compiled_sql(progress_ordering[1])


def test_resource_request_sql_uses_and_between_fields_and_or_inside_multi_select():
    sql, params = _view_filter_sql(field_filters={
        "project_status": {"op": "in", "value": ["in_progress", "closed"]},
        "languages": {"op": "in", "value": ["lang-a", "lang-b"]},
        "required_count": {"op": "between", "min": 2, "max": 4},
    })

    assert "current_project_status IN" in sql
    assert "EXISTS (SELECT 1 FROM resource_request_item" in sql
    assert " OR " in sql
    assert "item.required_count >=" in sql and "item.required_count <=" in sql
    assert set(params.values()) >= {"in_progress", "closed", "lang-a", "lang-b", 2, 4}


def test_project_field_filters_compile_relations_aggregates_and_cross_field_and():
    translation_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={
            "project_status": {"op": "in", "value": ["confirmed", "paused"]},
            "translator_name": {"op": "contains", "value": "张"},
            "word_count": {"op": "between", "min": 1000, "max": 5000},
        },
    ))
    assert "translation_project.project_status in" in translation_sql
    assert "translation_sub_order.status in" in translation_sql
    assert "translator.translator_name" in translation_sql
    assert "manuscript_arrangement.translator_name_snapshot" in translation_sql
    assert "word_count_metric" in translation_sql

    translation_role_sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={
            "project_assistant_id": {
                "op": "in",
                "value": ["00000000-0000-0000-0000-000000000001"],
            },
        },
    ))
    assert "project_role_assignment" in translation_role_sql
    assert "project_role_assignment.role_code = 'project_assistant'" in translation_role_sql
    assert "project_role_assignment.assignee_id in" in translation_role_sql


    interpretation_sql = compiled_sql(apply_interpretation_filters(
        project_query(InterpretationProject),
        field_filters={
            "project_types": {"op": "in", "value": ["onsite", "booth"]},
            "required_interpreter_count": {"op": "between", "min": 1, "max": 3},
        },
    ))
    assert "interpretation_project.project_types" in interpretation_sql
    assert "required_interpreter_count >=" in interpretation_sql
    assert " or " in interpretation_sql

    interpreter_code_sql = compiled_sql(apply_interpretation_filters(
        project_query(InterpretationProject),
        field_filters={"translator_codes": {"op": "contains", "value": "TR-001"}},
    ))
    assert "interpretation_project_interpreter" in interpreter_code_sql
    assert "translator.translator_code" in interpreter_code_sql

    annotation_sql = compiled_sql(apply_annotation_filters(
        project_query(AnnotationProject),
        field_filters={
            "has_customer_price": {"op": "eq", "value": True},
            "customer_price": {"op": "between", "min": 0.1, "max": 2.5},
            "project_manager_id": {
                "op": "in",
                "value": ["00000000-0000-0000-0000-000000000001"],
            },
        },
    ))
    assert "annotation_project_price_item" in annotation_sql
    assert "annotation_project_price_item.amount >=" in annotation_sql
    assert "project_workbench_responsibility" in annotation_sql
    assert "project_workbench_responsibility.role_code = 'project_manager'" in annotation_sql
    assert "project_workbench_responsibility.assignee_id in" in annotation_sql

    recruitment_sql = compiled_sql(apply_recruitment_filters(
        project_query(RecruitmentProject),
        field_filters={
            "headcount": {"op": "between", "min": 2, "max": 8},
            "candidate_count": {"op": "between", "min": 1, "max": 10},
        },
    ))
    assert "headcount_max >=" in recruitment_sql and "headcount_min <=" in recruitment_sql
    assert "count(recruitment_candidate.id)" in recruitment_sql


def test_translation_return_time_filter_uses_any_confirmed_parent_arrangement_and_full_days():
    sql = compiled_sql(_apply_translation_project_filters(
        project_query(TranslationProject),
        field_filters={
            "translator_return_time": {
                "op": "between",
                "from": "2026-09-01",
                "to": "2026-09-30",
            },
        },
    ))

    assert "exists (select" in sql
    assert "manuscript_arrangement.translation_project_id = translation_project.id" in sql
    assert "manuscript_arrangement.sub_order_id is null" in sql
    assert "manuscript_arrangement.planned_delivery_at is not null" in sql
    assert "manuscript_arrangement.status != 'cancelled'" in sql
    assert "manuscript_dispatch.status != 'cancelled'" in sql
    assert "manuscript_dispatch.confirmed_at is not null" in sql
    assert "manuscript_arrangement.planned_delivery_at >= '2026-09-01 00:00:00'" in sql
    assert "manuscript_arrangement.planned_delivery_at < '2026-10-01 00:00:00'" in sql


def test_translation_return_time_filter_rejects_invalid_dates():
    with pytest.raises(HTTPException) as exc_info:
        _apply_translation_project_filters(
            project_query(TranslationProject),
            field_filters={
                "translator_return_time": {
                    "op": "between",
                    "from": "不是日期",
                    "to": "2026-09-30",
                },
            },
        )

    assert exc_info.value.status_code == 422


@pytest.mark.parametrize(
    ("sort_mode", "expected_sql"),
    [
        ("unfinished_first_order_no_desc", "translation_project.project_status in"),
        ("customer_deadline_time_asc", "translation_project.customer_deadline_time asc"),
        ("customer_deadline_time_desc", "translation_project.customer_deadline_time desc"),
        ("translator_return_time_desc", "min(manuscript_arrangement.planned_delivery_at)"),
        ("translator_return_time_asc", "min(manuscript_arrangement.planned_delivery_at)"),
    ],
)
def test_translation_time_sort_modes_ignore_business_status_priority(sort_mode, expected_sql):
    db = RecordingTranslationDb()

    assert get_translation_projects(db, sort=sort_mode) == []

    ordering_sql = " ".join(compiled_sql(item) for item in db.query_instance.ordering)
    assert expected_sql in ordering_sql
    assert "translation_project.order_no" in ordering_sql
    if sort_mode != "unfinished_first_order_no_desc":
        assert "translation_project.project_status" not in ordering_sql
        assert "nulls last" in ordering_sql
    if sort_mode.startswith("translator_return_time_"):
        assert "manuscript_arrangement.sub_order_id is null" in ordering_sql
        assert "manuscript_dispatch.confirmed_at is not null" in ordering_sql


def test_client_and_talent_field_filters_compile_to_related_record_predicates():
    client_sql = compiled_sql(_apply_client_filters(
        select(Client.id),
        field_filters={
            "client_name": {"op": "contains", "value": "科技"},
            "client_status": {"op": "in", "value": ["active", "pending"]},
        },
    ))
    assert "client.client_name" in client_sql
    assert "sub_client.client_name" in client_sql
    assert "coalesce(client.client_status" in client_sql
    assert "in ('active', 'pending')" in client_sql

    talent_sql = compiled_sql(_talent_query(Session(), field_filters={
        "capability_types": {"op": "in", "value": ["written_translation", "interpretation"]},
        "years_experience": {"op": "between", "min": 3, "max": 10},
        "duplicate_review_required": {"op": "eq", "value": False},
    }))
    assert "resource_capability.capability_type in" in talent_sql
    assert "written_translation" in talent_sql
    assert "interpretation" in talent_sql
    assert "resource_career_profile.years_experience >=" in talent_sql
    assert "duplicate_review_required = false" in talent_sql


def test_talent_summary_filters_compile_to_aggregate_and_project_predicates():
    talent_sql = compiled_sql(_talent_query(Session(), field_filters={
        "region_summary": {"op": "contains", "value": "上海"},
        "education_summary": {"op": "contains", "value": "本科"},
        "language_summary": {"op": "contains", "value": "英语"},
        "project_situation": {"op": "contains", "value": "TP-2609"},
    }))

    assert "resource_person.ancestral_home ilike" in talent_sql
    assert "resource_person.native_place ilike" in talent_sql
    assert "resource_person.residence_address ilike" in talent_sql
    assert "resource_person.highest_education in ('bachelor')" in talent_sql
    assert "resource_education_experience.institution ilike" in talent_sql
    assert "resource_education_experience.major ilike" in talent_sql
    assert "interpretation_language.label ilike" in talent_sql
    assert "resource_certificate.name ilike" in talent_sql
    assert "resource_certificate.issuer ilike" in talent_sql
    for table in [
        "translation_project", "translation_sub_order", "manuscript_arrangement",
        "interpretation_project_interpreter", "annotation_project_assignee",
        "annotation_trial_record", "recruitment_candidate",
    ]:
        assert table in talent_sql
    assert "exists" in talent_sql
    assert "union all" in talent_sql
