"""新咨询关联已有业务项目（笔译/口译/标注/招聘）服务测试。"""
from uuid import uuid4

import pytest

from annotation_models import AnnotationProject
from consultation_project_link import (
    LinkConflictError,
    QuickCreateConsultationForProjectRequest,
    attach_linked_projects,
    bind_existing_project_to_consultation,
    get_project_consultation_link_status,
    list_linkable_consultations,
    list_linkable_projects,
    quick_create_consultation_for_project,
    unlink_project_from_consultation,
)
from interpretation_models import InterpretationProject
from models import Client, TranslationProject
from recruitment_models import RecruitmentProject
from schemas import ConsultationCreate
from test_chat_participant_access import environment  # noqa: F401
from test_consultation_contacts import contact_data  # noqa: F401


def _make_extra_client(db, suffix: str) -> Client:
    client = Client(
        id=uuid4(),
        client_code=f"CL-LINK-{suffix}",
        client_name=f"测试客户全称-{suffix}",
        client_short_name=f"简称{suffix}",
    )
    db.add(client)
    db.flush()
    return client


def test_list_linkable_projects_filters_and_prioritizes_same_client(contact_data):
    import crud

    db, client_a, _, _ = contact_data
    client_b = _make_extra_client(db, "B")

    existing_consult = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="笔译项目",
            status="following",
            consultation_description="已有咨询",
        ),
    )

    p_other_client = TranslationProject(
        id=uuid4(),
        order_no="FY-TEST-001",
        project_name="其他客户笔译单",
        client_id=client_b.id,
        service_content="翻译",
        language_pair="中译英",
    )
    p_same_client = TranslationProject(
        id=uuid4(),
        order_no="FY-TEST-002",
        project_name="同客户笔译单",
        client_id=client_a.id,
        service_content="排版",
        language_pair="英译中",
    )
    p_already_linked = TranslationProject(
        id=uuid4(),
        order_no="FY-TEST-003",
        project_name="已绑定咨询的笔译单",
        client_id=client_a.id,
        consultation_id=existing_consult.id,
    )
    p_migrated_annotation = TranslationProject(
        id=uuid4(),
        order_no="FY-TEST-004",
        project_name="已迁移标注的旧笔译单",
        client_id=client_a.id,
        annotation_project_id=uuid4(),
    )
    db.add_all([p_other_client, p_same_client, p_already_linked, p_migrated_annotation])
    db.flush()

    items = list_linkable_projects(db, project_type="笔译项目", client_id=client_a.id)
    order_nos = [item.order_no for item in items]
    assert order_nos == ["FY-TEST-002", "FY-TEST-001"]
    assert items[0].is_same_client is True
    assert items[1].is_same_client is False
    assert items[0].backfill["client_id"] == str(client_a.id)
    assert items[0].backfill["translation_intake"]["language_pair"] == "英译中"
    assert items[0].created_at is None or items[0].created_at.endswith("+08:00")

    searched = list_linkable_projects(db, project_type="translation", client_id=client_a.id, keyword="简称B")
    assert [item.order_no for item in searched] == ["FY-TEST-001"]


def test_list_linkable_annotation_excludes_child_orders(contact_data):
    db, client_a, _, _ = contact_data
    parent = AnnotationProject(
        id=uuid4(),
        order_no="BZ-TEST-001",
        project_name="标注母项目",
        client_id=client_a.id,
    )
    db.add(parent)
    db.flush()
    child = AnnotationProject(
        id=uuid4(),
        order_no="BZ-TEST-001-1",
        project_name="标注子订单",
        client_id=client_a.id,
        parent_project_id=parent.id,
        child_sequence_no=1,
    )
    db.add(child)
    db.flush()

    items = list_linkable_projects(db, project_type="标注项目", client_id=client_a.id)
    assert [item.order_no for item in items] == ["BZ-TEST-001"]


def test_bind_conflict_client_mismatch_and_unlink_lifecycle(contact_data):
    import crud

    db, client_a, _, _ = contact_data
    client_b = _make_extra_client(db, "MISMATCH")

    consult_1 = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="口译项目",
            status="following",
            consultation_description="补录口译咨询1",
        ),
    )
    consult_2 = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="口译项目",
            status="following",
            consultation_description="补录口译咨询2",
        ),
    )

    interp_a = InterpretationProject(
        id=uuid4(),
        order_no="KY-TEST-001",
        project_name="同客户口译项目",
        client_id=client_a.id,
    )
    interp_b = InterpretationProject(
        id=uuid4(),
        order_no="KY-TEST-002",
        project_name="异客户口译项目",
        client_id=client_b.id,
    )
    recruit_a = RecruitmentProject(
        id=uuid4(),
        order_no="ZP-TEST-001",
        project_name="同客户招聘项目",
        client_id=client_a.id,
    )
    db.add_all([interp_a, interp_b, recruit_a])
    db.flush()

    # 1. 跨板块绑定必须拒绝
    with pytest.raises(ValueError, match="只能关联同板块项目"):
        bind_existing_project_to_consultation(
            db, consult_1, project_type="recruitment", project_id=recruit_a.id
        )

    # 2. 客户不一致未确认时抛出 CLIENT_MISMATCH
    with pytest.raises(LinkConflictError) as mismatch_exc:
        bind_existing_project_to_consultation(
            db, consult_1, project_type="interpretation", project_id=interp_b.id, confirm_client_mismatch=False
        )
    assert mismatch_exc.value.code == "CLIENT_MISMATCH"

    # 3. 确认客户不一致后允许绑定，咨询状态自动变为 confirmed
    linked_type, linked_proj = bind_existing_project_to_consultation(
        db, consult_1, project_type="interpretation", project_id=interp_b.id, confirm_client_mismatch=True
    )
    assert linked_type == "interpretation"
    assert linked_proj.id == interp_b.id
    assert interp_b.consultation_id == consult_1.id
    assert consult_1.status == "confirmed"

    # 4. 批量挂载关联信息
    attach_linked_projects(db, [consult_1, consult_2])
    assert consult_1.interpretation_project_id == interp_b.id
    assert consult_1.linked_project_order_no == "KY-TEST-002"
    assert consult_2.linked_project_id is None

    # 5. 已被绑定的项目不能重复绑定到另一条咨询
    with pytest.raises(LinkConflictError) as proj_conflict:
        bind_existing_project_to_consultation(
            db, consult_2, project_type="interpretation", project_id=interp_b.id, confirm_client_mismatch=True
        )
    assert proj_conflict.value.code == "PROJECT_ALREADY_LINKED"

    # 6. 已绑定项目的咨询不能再绑定第二个项目
    with pytest.raises(LinkConflictError) as consult_conflict:
        bind_existing_project_to_consultation(
            db, consult_1, project_type="interpretation", project_id=interp_a.id
        )
    assert consult_conflict.value.code == "CONSULTATION_ALREADY_LINKED"

    # 7. 解绑后可重新绑定到正确项目
    unlinked = unlink_project_from_consultation(db, consult_1)
    assert unlinked["order_no"] == "KY-TEST-002"
    assert interp_b.consultation_id is None

    _, rebound = bind_existing_project_to_consultation(
        db, consult_1, project_type="interpretation", project_id=interp_a.id
    )
    assert rebound.id == interp_a.id
    assert interp_a.consultation_id == consult_1.id


def test_project_side_status_and_linkable_consultations(contact_data):
    import crud

    db, client_a, _, _ = contact_data
    client_b = _make_extra_client(db, "C2")

    consult_same = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="招聘项目",
            status="following",
            consultation_description="同客户招聘咨询",
        ),
    )
    consult_other = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_b.id,
            consultation_type="招聘项目",
            status="following",
            consultation_description="异客户招聘咨询",
        ),
    )
    consult_wrong_type = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="笔译项目",
            status="following",
            consultation_description="笔译咨询不应出现在招聘候选中",
        ),
    )
    consult_already_bound = crud.create_consultation(
        db,
        ConsultationCreate(
            client_id=client_a.id,
            consultation_type="招聘项目",
            status="confirmed",
            consultation_description="已绑定项目的招聘咨询",
        ),
    )

    recruit_target = RecruitmentProject(
        id=uuid4(),
        order_no="ZP-SIDE-001",
        project_name="东南亚语种客服招聘",
        client_id=client_a.id,
    )
    recruit_bound = RecruitmentProject(
        id=uuid4(),
        order_no="ZP-SIDE-002",
        project_name="已关联咨询的招聘单",
        client_id=client_a.id,
        consultation_id=consult_already_bound.id,
    )
    db.add_all([recruit_target, recruit_bound])
    db.flush()

    status_before = get_project_consultation_link_status(
        db, project_type="recruitment", project_id=recruit_target.id
    )
    assert status_before.can_link is True
    assert status_before.linked_consultation is None
    assert status_before.backfill_defaults["consultation_type"] == "招聘项目"
    assert status_before.backfill_defaults["client_id"] == str(client_a.id)

    candidates = list_linkable_consultations(
        db, project_type="recruitment", client_id=client_a.id
    )
    candidate_ids = [item.id for item in candidates]
    assert candidate_ids == [consult_same.id, consult_other.id]
    assert candidates[0].is_same_client is True
    assert consult_wrong_type.id not in candidate_ids
    assert consult_already_bound.id not in candidate_ids


def test_quick_create_consultation_for_project_and_duplicate_guard(contact_data):
    from datetime import datetime

    db, client_a, _, _ = contact_data
    project = TranslationProject(
        id=uuid4(),
        order_no="FY-QUICK-001",
        project_name="紧急技术手册翻译",
        client_id=client_a.id,
        service_content="翻译",
        language_pair="英译中",
    )
    db.add(project)
    db.flush()

    payload = QuickCreateConsultationForProjectRequest(
        consultation_time=datetime.fromisoformat("2026-12-05T10:30:00+08:00"),
        consultation_method="wechat",
        client_source="老客户",
        consultation_description="客户微信直接发来加急技术手册",
    )
    linked_type, bound_project, created = quick_create_consultation_for_project(
        db,
        project_type="translation",
        project_id=project.id,
        payload=payload,
    )
    assert linked_type == "translation"
    assert bound_project.consultation_id == created.id
    assert created.status == "confirmed"
    assert created.consultation_type == "笔译项目"
    assert created.client_id == client_a.id
    assert created.project_name == "紧急技术手册翻译"

    status_after = get_project_consultation_link_status(
        db, project_type="translation", project_id=project.id
    )
    assert status_after.linked_consultation is not None
    assert status_after.linked_consultation.id == created.id
    assert status_after.linked_consultation.consultation_code == created.consultation_code

    with pytest.raises(LinkConflictError) as dup_exc:
        quick_create_consultation_for_project(
            db,
            project_type="translation",
            project_id=project.id,
            payload=payload,
        )
    assert dup_exc.value.code == "PROJECT_ALREADY_LINKED"


def test_project_link_routes_precede_dynamic_consultation_id():
    from fastapi import FastAPI
    from routers.consultations import router

    app = FastAPI()
    app.include_router(router)
    # 当前FastAPI延迟展开include_router；通过公开OpenAPI接口读取展开后的路由。
    paths = list(app.openapi()['paths'])
    by_id_idx = paths.index("/consultations/{consultation_id}")
    for static_path in (
        "/consultations/linkable-projects",
        "/consultations/linkable-consultations",
        "/consultations/project-link/{project_type}/{project_id}",
        "/consultations/project-link/{project_type}/{project_id}/quick-create",
        "/consultations/confirm-link",
    ):
        assert paths.index(static_path) < by_id_idx

