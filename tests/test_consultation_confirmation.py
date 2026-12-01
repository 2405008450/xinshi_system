from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from consultation_intake import apply_intake, validated_intake
from models import Client, TranslationProject
from routers.consultations import (
    ConsultationConfirmationFields,
    ConsultationConfirmationPreviewRequest,
    _build_subject_preview,
    _confirm_consultation_project,
    _confirmation_project_type,
    _confirmation_preview_values,
    _remove_customer_identifier_requirement,
    consultation_task_type_label,
    validate_consultation_required_fields,
    validate_simple_consultation,
)
from schemas import ConsultationCreate, TranslationProjectCreate
from tests.test_chat_participant_access import environment


class _FlushOnlyDb:
    def __init__(self):
        self.flush_count = 0

    def flush(self):
        self.flush_count += 1


@pytest.mark.parametrize("priority", ["", "  ", None])
def test_annotation_consultation_empty_priority_uses_default_without_mutating_intake(priority):
    intake = {"priority": priority, "task_description": "测试标注任务"}
    data = validated_intake("annotation", intake)
    assert data["priority"] == "medium"
    assert data["task_description"] == "测试标注任务"
    assert intake["priority"] == priority


@pytest.mark.parametrize("priority", ["low", "medium", "high"])
def test_annotation_consultation_preserves_explicit_priority(priority):
    assert validated_intake("annotation", {"priority": priority})["priority"] == priority


def test_annotation_consultation_still_rejects_invalid_priority():
    with pytest.raises(ValueError, match="标注项目信息有误：不支持的标注项目优先次序"):
        validated_intake("annotation", {"priority": "urgent"})
    assert validated_intake("annotation", {})["priority"] == "medium"
    assert validated_intake("translation", {"priority": "紧急"})["priority"] == "紧急"


def test_annotation_consultation_save_accepts_frontend_default_empty_priority():
    payload = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_time=datetime.fromisoformat("2026-10-14T10:00:00+08:00"),
        consultation_method="phone",
        client_source="老客户",
        source_keyword="续单",
        consultation_description="标注咨询",
        consultation_type="标注项目",
        status="following",
        project_intake={"priority": "", "project_types": ["text_annotation"],
                        "task_description": "测试标注任务"},
    )
    validate_consultation_required_fields(payload)


def test_translation_empty_customer_deadline_is_normalized_before_project_write():
    data = validated_intake("translation", {"customer_deadline_time": "  "})
    assert data["customer_deadline_time"] is None

    project = SimpleNamespace(customer_deadline_time=datetime(2026, 9, 1, 18, 0))
    db = _FlushOnlyDb()
    apply_intake(
        db,
        project_type="translation",
        project=project,
        intake={"customer_deadline_time": ""},
        sub_client_id=None,
        contact_name=None,
        customer_order_no=None,
        updated_by=None,
    )

    assert project.customer_deadline_time is None
    assert db.flush_count == 1


def test_interpretation_invalid_time_range_returns_business_friendly_error():
    with pytest.raises(ValueError, match="口译项目信息有误：预定结束时间不能早于预定开始时间"):
        validated_intake("interpretation", {
            "time_ranges": [{
                "scheduled_start": "2026-10-21T00:00:00",
                "scheduled_end": "2026-09-27T00:00:00",
            }],
        })


def test_consultation_save_rejects_invalid_interpretation_time_range():
    payload = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_time=datetime(2026, 9, 16, 10, 0),
        consultation_method="phone",
        client_source="老客户",
        source_keyword="续单",
        consultation_description="现场陪同口译",
        consultation_type="口译项目",
        status="following",
        project_intake={
            "time_ranges": [{
                "scheduled_start": "2026-10-21T00:00:00",
                "scheduled_end": "2026-09-27T00:00:00",
            }],
        },
    )

    with pytest.raises(ValueError, match="预定结束时间不能早于预定开始时间"):
        validate_consultation_required_fields(payload)


def test_translation_subject_uses_prefix_and_skips_empty_fields():
    parts, subject, missing = _build_subject_preview(
        project_type="translation",
        subject_prefix="  ***急***  ",
        order_no="TP-260812-001",
        client_short_name="信实客户",
        manager_contact=None,
        customer_order_no="不应进入笔译主题",
        project_name="信实客户-260812",
        language_pair="中文（简体）→英语（美国）",
        customer_deadline_time="2026-08-12 18:30:00",
        sub_order_count=2,
    )

    assert parts == ["***急***", "TP-260812-001", "信实客户", "中译英", "8月12日18点30分回稿", "2批"]
    assert subject == "***急***，TP-260812-001，信实客户，中译英，8月12日18点30分回稿，2批"
    assert missing == []


def test_interpretation_subject_contains_customer_identifier():
    parts, subject, missing = _build_subject_preview(
        project_type="interpretation",
        subject_prefix=None,
        order_no="IP-260812-001",
        client_short_name="信实客户",
        manager_contact="张经理 13800000000",
        customer_order_no="PO-88",
        project_name="信实客户-260812",
    )

    assert parts[-2:] == ["PO-88", "信实客户-260812"]
    assert subject == "IP-260812-001，信实客户，张经理 13800000000，PO-88，信实客户-260812"
    assert missing == []


def test_customer_identifier_is_optional_in_confirmation_preview():
    parts, subject, missing = _build_subject_preview(
        project_type="interpretation",
        subject_prefix=None,
        order_no="IP-260812-002",
        client_short_name="信实客户",
        manager_contact="张经理 13800000000",
        customer_order_no=None,
        project_name="信实客户-260812",
    )

    assert parts == ["IP-260812-002", "信实客户", "张经理 13800000000", "信实客户-260812"]
    assert "客户单号/标识" not in missing
    assert subject == "IP-260812-002，信实客户，张经理 13800000000，信实客户-260812"


def test_legacy_customer_identifier_blocker_is_removed_without_hiding_other_errors():
    preview = _remove_customer_identifier_requirement({
        "missing_fields": ["客户单号/标识", "服务内容"],
        "blocking_reasons": [
            "请先填写核心字段：客户单号/项目标识、服务内容",
            "默认邮件组中没有可用用户",
        ],
        "can_send": False,
    })

    assert preview["missing_fields"] == ["服务内容"]
    assert preview["blocking_reasons"] == [
        "请先填写核心字段：服务内容",
        "默认邮件组中没有可用用户",
    ]
    assert preview["can_send"] is False

    customer_identifier_only = _remove_customer_identifier_requirement({
        "missing_fields": ["客户单号/标识"],
        "blocking_reasons": ["请先填写核心字段：客户单号/标识"],
        "can_send": False,
    })
    assert customer_identifier_only["missing_fields"] == []
    assert customer_identifier_only["blocking_reasons"] == []
    assert customer_identifier_only["can_send"] is True


def test_confirmation_prefix_length_and_translation_snapshot_schema():
    with pytest.raises(ValidationError):
        ConsultationConfirmationFields(
            expected_order_no="TP-260812-001",
            subject_prefix="急" * 51,
        )

    payload = TranslationProjectCreate(
        project_name="测试项目",
        email_subject_preview="TP-260812-001，测试客户，测试项目",
    )
    assert payload.email_subject_preview.endswith("测试项目")


@pytest.mark.parametrize(
    ("consultation_type", "task_type"),
    [
        ("配音项目", "配音项目"),
        ("字幕项目", "字幕项目"),
        ("公证项目", "公证项目"),
        ("认证项目", "认证项目"),
        ("其他项目", "其他项目"),
    ],
)
def test_translation_family_types_use_translation_confirmation_and_keep_task_type(
    consultation_type, task_type
):
    assert _confirmation_project_type(consultation_type) == "translation"
    assert consultation_task_type_label(consultation_type) == task_type


def test_simple_consultation_requires_minimum_fields_and_rejects_confirmation():
    valid = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_time=datetime(2026, 8, 31, 10, 30),
        consultation_method="phone",
        client_source="电话来访",
        consultation_description="测试咨询需求",
        consultation_type="简单咨询",
        status="following",
    )
    validate_simple_consultation(valid)

    with pytest.raises(ValueError, match="客户来源"):
        validate_simple_consultation(valid.model_copy(update={"client_source": ""}))

    with pytest.raises(ValueError, match="不能直接设为已确认"):
        validate_simple_consultation(valid.model_copy(update={"status": "success"}))

    with pytest.raises(ValueError, match="不能直接确认建项"):
        _confirmation_project_type("简单咨询")


@pytest.mark.parametrize("consultation_type", ["口译项目", "招聘项目", "标注项目"])
def test_project_consultation_requires_front_loaded_core_fields(consultation_type):
    valid = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_time=datetime(2026, 8, 31, 10, 30),
        consultation_method="phone",
        client_source="电话来访",
        source_keyword="老客户推荐",
        consultation_description="测试咨询需求",
        consultation_type=consultation_type,
        status="following",
    )
    validate_consultation_required_fields(valid)

    with pytest.raises(ValueError, match="来源关键词、咨询描述"):
        validate_consultation_required_fields(
            valid.model_copy(update={"source_keyword": "", "consultation_description": ""})
        )


@pytest.mark.parametrize("consultation_type", ["简单咨询", "笔译项目", "口译项目", "其他项目"])
def test_all_consultation_types_require_source_and_description(consultation_type):
    payload = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_time=datetime(2026, 8, 31, 10, 30),
        consultation_method="phone",
        client_source="未知",
        source_keyword="无",
        consultation_description="无",
        consultation_type=consultation_type,
        status="following",
    )
    validate_consultation_required_fields(payload)

    with pytest.raises(ValueError, match="客户来源、咨询描述"):
        validate_consultation_required_fields(
            payload.model_copy(update={"client_source": "", "consultation_description": ""})
        )


def test_consultation_method_is_required_and_supports_optional_detail():
    payload = ConsultationCreate(
        contact_name="测试联系人",
        client_short_name="测试客户",
        consultation_method="phone",
        consultation_method_detail="总机 021-12345678，张经理 13800000000",
        client_source="未知",
        consultation_description="无",
        consultation_type="笔译项目",
        status="following",
    )
    validate_consultation_required_fields(payload)
    assert payload.consultation_method_detail.startswith("总机")

    with pytest.raises(ValueError, match="咨询方式"):
        validate_consultation_required_fields(payload.model_copy(update={"consultation_method": ""}))

    with pytest.raises(ValueError, match="具体咨询方式"):
        validate_consultation_required_fields(
            payload.model_copy(update={"consultation_method": "other", "consultation_method_detail": ""})
        )


class _ClientQuery:
    def __init__(self, client):
        self.client = client

    def filter(self, *_args):
        return self

    def first(self):
        return self.client


class _PreviewDb:
    def __init__(self, client):
        self.client = client

    def query(self, target):
        assert target is Client
        return _ClientQuery(self.client)


def test_preview_reads_manager_contact_from_linked_client(monkeypatch):
    client_id = uuid4()
    db = _PreviewDb(SimpleNamespace(
        id=client_id,
        client_short_name="客户简称",
        manager_contact="负责人联系方式",
    ))
    monkeypatch.setattr("routers.consultations.generate_order_no", lambda _db: "TP-260812-009")

    preview = _confirmation_preview_values(
        db,
        ConsultationConfirmationPreviewRequest(
            consultation_type="笔译项目",
            client_id=client_id,
            client_short_name="不能覆盖客户表简称",
            project_name="测试项目",
        ),
    )

    assert preview["client_short_name"] == "客户简称"
    assert preview["manager_contact"] == "负责人联系方式"
    assert preview["email_subject_preview"] == "TP-260812-009，客户简称"


def test_preview_prefers_manager_contact_edited_in_consultation_form(monkeypatch):
    client_id = uuid4()
    db = _PreviewDb(SimpleNamespace(
        id=client_id,
        client_short_name="客户简称",
        manager_contact="客户表旧联系方式",
    ))
    monkeypatch.setattr("routers.consultations.generate_order_no", lambda _db: "TP-260812-011")

    preview = _confirmation_preview_values(
        db,
        ConsultationConfirmationPreviewRequest(
            consultation_type="笔译项目",
            client_id=client_id,
            manager_contact="表单新联系方式",
            project_name="测试项目",
        ),
    )

    assert preview["manager_contact"] == "表单新联系方式"
    assert preview["email_subject_preview"] == "TP-260812-011，客户简称"


def test_order_number_conflict_stops_before_project_mutation(monkeypatch):
    consultation = SimpleNamespace(
        id=uuid4(), consultation_type="笔译项目", client_id=uuid4(), client_short_name="客户"
    )
    refreshed = {
        "project_type": "translation",
        "order_no": "TP-260812-010",
        "client_short_name": "客户",
        "manager_contact": None,
        "project_name": "客户-260812",
        "customer_order_no": None,
        "subject_prefix": None,
        "subject_parts": ["TP-260812-010", "客户", "客户-260812"],
        "email_subject_preview": "TP-260812-010，客户，客户-260812",
        "missing_fields": [],
    }
    captured = {}

    def fake_preview(_db, payload):
        captured["manager_contact"] = payload.manager_contact
        return refreshed

    monkeypatch.setattr("routers.consultations._confirmation_preview_values", fake_preview)

    with pytest.raises(HTTPException) as exc_info:
        _confirm_consultation_project(
            object(),
            consultation,
            ConsultationConfirmationFields(
                expected_order_no="TP-260812-009",
                project_name="客户-260812",
                manager_contact="预览中补填的联系方式",
            ),
            uuid4(),
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["preview"]["order_no"] == "TP-260812-010"
    assert captured["manager_contact"] == "预览中补填的联系方式"


def test_confirmation_manager_contact_is_synced_to_linked_client(monkeypatch):
    client = SimpleNamespace(id=uuid4(), manager_contact=None)
    sub_client_id = uuid4()
    project = SimpleNamespace(
        id=uuid4(), project_name="旧项目名", email_subject_preview="旧主题",
        source_file_name="旧合同.pdf",
        task_type=None, project_status="pending",
    )
    consultation = SimpleNamespace(
        id=uuid4(), consultation_type="笔译项目", client_id=client.id,
        client_short_name="客户", project_name=None, customer_order_no=None,
        project_intake={}, sub_client_id=sub_client_id, contact_name=None,
        consultation_description=None, remarks=None,
    )

    class Query:
        def __init__(self, result):
            self.result = result

        def filter(self, *_args):
            return self

        def first(self):
            return self.result

    class Db:
        def query(self, model):
            return Query(client if model is Client else project if model is TranslationProject else None)

        def flush(self):
            pass

    preview = {
        "project_type": "translation", "order_no": "TP-260812-012",
        "client_short_name": "客户", "manager_contact": "预览中补填的联系方式",
        "project_name": "客户-260812", "customer_order_no": None,
        "email_subject_preview": "TP-260812-012，客户，预览中补填的联系方式，客户-260812",
        "missing_fields": [], "can_send": True, "blocking_reasons": [],
    }
    monkeypatch.setattr("routers.consultations._confirmation_preview_values", lambda *_args: preview)
    monkeypatch.setattr("routers.consultations.apply_intake", lambda *_args, **_kwargs: None)

    _confirm_consultation_project(
        Db(),
        consultation,
        ConsultationConfirmationFields(
            expected_order_no="TP-260812-012",
            project_name="修正合同.docx",
            manager_contact="  预览中补填的联系方式  ",
        ),
        uuid4(),
    )

    assert client.manager_contact == "预览中补填的联系方式"
    assert project.client_id == client.id
    assert project.sub_client_id == sub_client_id
    assert project.project_name == project.source_file_name == "修正合同.docx"
    assert consultation.project_name == "修正合同.docx"
    assert project.email_subject_preview == '旧主题'

    _confirm_consultation_project(
        Db(), consultation,
        ConsultationConfirmationFields(
            expected_order_no='TP-260812-012', email_subject='手工确认主题 TP-260812-012',
        ), uuid4(),
    )
    assert project.source_file_name == '修正合同.docx'
    assert project.email_subject_preview == '手工确认主题 TP-260812-012'


def test_reconfirmation_preview_preserves_file_name_and_uses_existing_mail_metadata(monkeypatch):
    consultation = SimpleNamespace(id=uuid4(), consultation_type='笔译项目', client_id=uuid4())
    client = SimpleNamespace(client_short_name='客户', manager_contact='经理')
    project = SimpleNamespace(order_no='TP-261009-001', project_name='历史摘要',
        source_file_name='实际文件.docx', language_pair='中文（简体）→英语（美国）',
        customer_deadline_time=datetime(2026, 10, 9, 18), sub_orders=[object(), object()])
    monkeypatch.setattr('routers.consultations.get_consultation', lambda *_: consultation)
    db = SimpleNamespace(query=lambda model: _ClientQuery(client if model is Client else project))
    preview = _confirmation_preview_values(db, ConsultationConfirmationPreviewRequest(
        consultation_id=consultation.id, consultation_type='笔译项目',
    ))
    assert preview['project_name'] == '实际文件.docx'
    assert preview['sub_order_count'] == 2
    assert preview['email_subject_preview'] == 'TP-261009-001，客户，中译英，10月9日18点回稿，2批'


@pytest.mark.parametrize('name', ['', '没有后缀', '甲.pdf；乙.docx', '目录/合同.pdf'])
@pytest.mark.parametrize('send_email', [False, True])
def test_confirmation_invalid_file_name_stops_before_any_mutation(monkeypatch, name, send_email):
    consultation = SimpleNamespace(
        id=uuid4(), consultation_type='笔译项目', client_id=uuid4(),
        project_name='原业务摘要', customer_order_no=None, project_intake={}, status='following',
    )
    snapshot = vars(consultation).copy()
    monkeypatch.setattr('routers.consultations._confirmation_preview_values', lambda *_: {
        'project_type': 'translation', 'order_no': 'TP-test', 'project_name': name,
        'can_send': False, 'blocking_reasons': ['邮箱未配置'],
    })
    monkeypatch.setattr('routers.consultations.validate_internal_users', lambda *_: None)
    db = SimpleNamespace(query=lambda _: _ClientQuery(None))
    with pytest.raises(HTTPException) as error:
        _confirm_consultation_project(db, consultation, ConsultationConfirmationFields(
            expected_order_no='TP-test', project_name=name,
            to_user_ids=[uuid4()] if send_email else [],
        ), uuid4())
    assert error.value.status_code == 422
    assert error.value.detail['fieldErrors'][0]['path'] == 'project_name'
    assert vars(consultation) == snapshot


@pytest.mark.parametrize('name', [None, '', '修正文件.pdf'])
def test_translation_preview_does_not_generate_business_summary(monkeypatch, name):
    monkeypatch.setattr('routers.consultations.generate_order_no', lambda _: 'TP-test')
    payload = {'consultation_type': '笔译项目', 'client_short_name': '测试客户'}
    if name is not None:
        payload['project_name'] = name
    preview = _confirmation_preview_values(object(), ConsultationConfirmationPreviewRequest(**payload))
    assert preview['project_name'] == (name or '')


@pytest.mark.parametrize('name', ['', '修正文件.pdf', '母项目名称'])
def test_existing_project_preview_respects_explicit_name(monkeypatch, name):
    consultation = SimpleNamespace(id=uuid4(), consultation_type='笔译项目', client_id=None)
    project = SimpleNamespace(order_no='TP-test', project_name='旧文件.pdf', source_file_name='旧文件.pdf', sub_orders=[object()])
    monkeypatch.setattr('routers.consultations.get_consultation', lambda *_: consultation)
    db = SimpleNamespace(query=lambda _: _ClientQuery(project))
    preview = _confirmation_preview_values(db, ConsultationConfirmationPreviewRequest(
        consultation_id=consultation.id, consultation_type='笔译项目', project_name=name,
    ))
    assert preview['project_name'] == name


def test_confirmation_creates_and_reuses_project_in_isolated_database(environment, monkeypatch):
    from sqlalchemy import event
    from interpretation_models import InterpretationLanguage
    from models import Consultation
    from tests.test_consultation_translation_draft import intake
    db, (owner, _, _) = environment

    def assign_ids(session, *_):
        for row in session.new:
            if hasattr(row, 'id') and row.id is None:
                row.id = uuid4()

    event.listen(db, 'before_flush', assign_ids)
    client = Client(id=uuid4(), client_name='隔离确认测试')
    prepared = intake()
    source_name = prepared['translation_draft']['source_file_name']
    consultation = Consultation(id=uuid4(), consultation_code='EQ-261103-990', client_id=client.id, consultation_type='笔译项目',
                                project_name='旧业务摘要', project_intake=prepared, status='following')
    db.add_all([client, consultation, *[InterpretationLanguage(id=uuid4(), label=label) for label in ("\u4e2d\u6587", "\u82f1\u8bed")]])
    db.flush()
    monkeypatch.setattr('routers.consultations._confirmation_preview_values', lambda _db, payload: {
        'project_type': 'translation', 'order_no': 'TP-261103-990',
        'project_name': payload.project_name or '', 'email_subject_preview': '测试主题',
    })
    fields = ConsultationConfirmationFields(expected_order_no='TP-261103-990', project_intake=prepared)
    first, _ = _confirm_consultation_project(db, consultation, fields, owner.id)
    second, _ = _confirm_consultation_project(db, consultation, fields, owner.id)
    assert first.id == second.id
    assert db.query(TranslationProject).filter_by(consultation_id=consultation.id).count() == 1
    assert first.project_name == first.source_file_name == consultation.project_name == source_name


def test_confirmation_preserves_parent_name_with_sub_orders(monkeypatch):
    project = SimpleNamespace(id=uuid4(), source_file_name='旧母项目', project_name='旧母项目',
                              sub_orders=[object()], project_status='pending', email_subject_preview='旧主题')
    consultation = SimpleNamespace(id=uuid4(), consultation_type='笔译项目', client_id=None,
        customer_order_no=None, project_intake={}, sub_client_id=None, contact_name=None)
    db = SimpleNamespace(query=lambda _: _ClientQuery(project), flush=lambda: None)
    monkeypatch.setattr('routers.consultations._confirmation_preview_values', lambda *_: {
        'project_type': 'translation', 'order_no': 'TP-test', 'project_name': '新母项目',
        'email_subject_preview': '预览主题',
    })
    monkeypatch.setattr('routers.consultations.apply_intake', lambda *a, **kw: None)
    _confirm_consultation_project(db, consultation, ConsultationConfirmationFields(
        expected_order_no='TP-test', project_name='新母项目'), uuid4())
    assert project.project_name == project.source_file_name == '新母项目'
