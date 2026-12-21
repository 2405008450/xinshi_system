from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

import interpretation_service
import workflow_models  # noqa: F401  注册 TranslationProject 使用的关系模型
from interpretation_models import (
    InterpretationLanguage,
    InterpretationProject,
    InterpretationProjectDirectionExtraLanguage,
    InterpretationProjectLanguageDirection,
    InterpretationProjectStatusHistory,
)
from interpretation_schemas import (
    PROJECT_TYPE_LABELS,
    InterpretationLanguageUpdate,
    InterpretationLanguageDirectionInput,
    InterpretationNamePreviewRequest,
    InterpretationProjectCreate,
    InterpretationProjectStatusUpdate,
    InterpretationTimeRangeInput,
)
from routers.interpretation_projects import update_language
from interpretation_service import (
    _direction_required_total,
    build_interpretation_project_name,
    ensure_interpretation_project_for_consultation,
    format_interpretation_date_ranges,
    generate_interpretation_order_no,
)
from consultation_intake import normalize_legacy_interpretation_intake
from resource_request_service import _interpretation_request_items
from resource_request_schemas import ResourceRequestItemWrite
from models import TranslationProject
from project_audit_models import ProjectOperationAudit
from schemas import TranslatorCreate
from tests.test_chat_participant_access import environment


def time_range(start, end):
    return InterpretationTimeRangeInput(scheduled_start=start, scheduled_end=end)


@pytest.mark.parametrize("sub_client", [False, True])
def test_project_client_manager_is_independent_of_customer_contacts(environment, sub_client):
    from concurrency import StaleUpdateError
    from inline_text_update import TextFieldUpdate
    from interpretation_schemas import InterpretationClientManagerUpdate
    from models import Client, SubClient
    from project_client_manager import ProjectClientManagerChange
    from routers.interpretation_projects import update_project_client_manager, update_project_text_field

    db, (actor, manager, other) = environment
    client = Client(id=uuid4(), client_code="C-TEST", client_name="客户", client_short_name="客户",
                    client_manager=actor.username, manager_contact="母客户联系方式")
    child = SubClient(id=uuid4(), parent_client_id=client.id, sub_client_code="C-TEST.001",
                      client_name="子客户", client_short_name="子客户", client_manager=other.username,
                      manager_contact="子客户联系方式")
    db.add_all([client, child])
    rows = [InterpretationProject(id=uuid4(), order_no=f"IP-TEST-{i}", client_id=client.id,
            sub_client_id=child.id if sub_client else None, contact_name="实际联系人",
            project_status="initial_follow_up", created_by=actor.id,
            updated_at=datetime(2026, 1, 1, 9, 30)) for i in range(2)]
    db.add_all(rows)
    db.commit()
    project, sibling = rows

    def find_manager(name):
        filters = {"current_client_manager": {"op": "contains", "value": name}}
        return interpretation_service.count_interpretation_projects(db, field_filters=filters)

    assert project.current_client_manager is None
    assert find_manager(actor.username) == find_manager(other.username) == 0
    old_version = project.updated_at
    with pytest.raises(HTTPException, match="账号"):
        update_project_text_field(project.id, TextFieldUpdate(field="current_client_manager", value=manager.username), db)
    payload = InterpretationClientManagerUpdate(client_manager_id=manager.id, client_manager_change_reason="客户交接",
                                                expected_updated_at=old_version)
    with pytest.raises(HTTPException, match="原因"):
        update_project_client_manager(project.id, payload.model_copy(update={"client_manager_change_reason": " "}), db, actor)
    assert db.query(ProjectClientManagerChange).count() == 0
    updated = update_project_client_manager(project.id, payload, db, actor)
    assert updated.current_client_manager == (manager.full_name or manager.username)
    assert updated.client_manager_id == manager.id
    assert sibling.current_client_manager is None
    assert updated.contact_name == "实际联系人"
    assert find_manager(updated.current_client_manager) == 1
    with pytest.raises(StaleUpdateError):
        update_project_client_manager(project.id, payload, db, actor)
    db.rollback()
    updated = update_project_client_manager(project.id, payload.model_copy(update={
        "expected_updated_at": project.updated_at, "client_manager_id": None,
        "client_manager_change_reason": "撤销分配"}), db, actor)
    assert updated.current_client_manager is None
    assert find_manager(manager.username) == 0
    history = db.query(ProjectClientManagerChange).order_by(ProjectClientManagerChange.revision).all()
    assert [(item.revision, item.new_manager_id, item.actor_user_id, item.reason) for item in history] == [
        (1, manager.id, actor.id, "客户交接"), (2, None, actor.id, "撤销分配")]
    assert history[0].previous_manager_name is None
    assert history[1].previous_manager_id == manager.id
    assert (client.client_manager, child.client_manager) == (actor.username, other.username)
    assert (client.manager_contact, child.manager_contact) == ("母客户联系方式", "子客户联系方式")


def test_legacy_manager_name_and_contact_are_not_writable_by_project_forms():
    from interpretation_schemas import InterpretationProjectUpdate
    for schema in (InterpretationProjectCreate, InterpretationProjectUpdate):
        payload = schema(current_client_manager="旧经理姓名", manager_contact="旧联系方式", contact_name="真实联系人")
        assert "current_client_manager" not in payload.model_dump()
        assert "manager_contact" not in payload.model_dump()
        assert "client_manager_id" not in payload.model_fields_set
        assert payload.contact_name == "真实联系人"


def test_name_uses_same_day_period_all_locations_directions_and_types():
    payload = InterpretationNamePreviewRequest(
        time_ranges=[time_range(datetime(2026, 8, 2, 8), datetime(2026, 8, 2, 11, 30))],
        locations=["东莞", "深圳"],
        language_directions=[
            InterpretationLanguageDirectionInput(
                source_language_id=uuid4(), target_language_id=uuid4()
            )
        ],
        project_types=["escort", "consecutive"],
    )

    assert build_interpretation_project_name(payload, ["朝鲜语 ↔ 中文（简体）"]) == (
        "2026年8月2日上午东莞、深圳，朝鲜语 ↔ 中文（简体）"
        "陪同口译；会议交传口译项目"
    )


def test_small_non_business_meeting_type_is_supported():
    payload = InterpretationNamePreviewRequest(project_types=["small_non_business_meeting"])

    assert payload.project_types == ["small_non_business_meeting"]
    assert PROJECT_TYPE_LABELS["small_non_business_meeting"] == "小型（非商务）会议口译"


@pytest.mark.parametrize(("code", "label"), [
    ("tourism_escort", "旅游陪同口译"),
    ("business_escort", "商务陪同口译"),
    ("other_escort", "其他陪同口译"),
])
def test_specific_escort_types_are_accepted_and_used_in_project_name(code, label):
    payload = InterpretationNamePreviewRequest(project_types=[code], locations=['广州'],
        time_ranges=[time_range(datetime(2026, 8, 2, 8), datetime(2026, 8, 2, 11))])
    assert build_interpretation_project_name(payload, ['中文 ↔ 英语']).endswith(f"{label}项目")


def test_date_ranges_compress_same_month_and_repeated_year():
    ranges = [
        time_range(datetime(2026, 8, 10, 9), datetime(2026, 8, 20, 18)),
        time_range(datetime(2026, 9, 10, 9), datetime(2026, 9, 30, 18)),
        time_range(datetime(2027, 1, 2, 18), datetime(2027, 1, 2, 22)),
    ]

    assert format_interpretation_date_ranges(ranges) == (
        "2026年8月10-20日；9月10-30日；2027年1月2日晚上"
    )


@pytest.mark.parametrize(
    ("start", "end", "label"),
    [
        (datetime(2026, 1, 1, 8), datetime(2026, 1, 1, 12), "上午"),
        (datetime(2026, 1, 1, 13), datetime(2026, 1, 1, 18), "下午"),
        (datetime(2026, 1, 1, 18), datetime(2026, 1, 1, 23, 59), "晚上"),
        (datetime(2026, 1, 1, 12, 30), datetime(2026, 1, 1, 13, 30), ""),
    ],
)
def test_same_day_period_boundaries(start, end, label):
    assert format_interpretation_date_ranges([time_range(start, end)]) == f"2026年1月1日{label}"


def test_name_rejects_missing_required_segments():
    payload = InterpretationNamePreviewRequest()
    with pytest.raises(ValueError, match="预定时间.*项目地点.*口译方向.*项目类型"):
        build_interpretation_project_name(payload, [])


def test_nested_payload_rejects_duplicate_bidirectional_pair_and_translator():
    first, second, translator_id = uuid4(), uuid4(), uuid4()
    with pytest.raises(ValueError, match="双向口译方向不能重复"):
        InterpretationProjectCreate(
            language_directions=[
                {"source_language_id": first, "target_language_id": second},
                {"source_language_id": second, "target_language_id": first},
            ]
        )
    with pytest.raises(ValueError, match="同一译员不能重复安排"):
        InterpretationProjectCreate(
            interpreter_assignments=[
                {"translator_id": translator_id},
                {"translator_id": translator_id},
            ]
        )


def test_multilingual_direction_normalizes_legacy_fields_and_rejects_invalid_groups():
    first, second, third, fourth, fifth, sixth = (uuid4() for _ in range(6))
    direction = InterpretationLanguageDirectionInput(
        language_ids=[first, second, third], required_count=2,
    )

    assert direction.source_language_id == first
    assert direction.target_language_id == second
    assert direction.language_ids == [first, second, third]

    with pytest.raises(ValueError, match="语种不能重复"):
        InterpretationLanguageDirectionInput(
            language_ids=[first, second, first], required_count=1,
        )
    with pytest.raises(ValueError):
        InterpretationLanguageDirectionInput(
            language_ids=[first, second, third, fourth, fifth, sixth], required_count=1,
        )


def test_multilingual_direction_group_duplicate_is_order_independent():
    first, second, third = uuid4(), uuid4(), uuid4()
    with pytest.raises(ValueError, match="双向口译方向不能重复"):
        InterpretationProjectCreate(language_directions=[
            {"language_ids": [first, second, third], "required_count": 1},
            {"language_ids": [third, first, second], "required_count": 2},
        ])


def test_multilingual_direction_model_exposes_ordered_ids_labels_and_display():
    languages = [
        InterpretationLanguage(id=uuid4(), label=label, is_custom=False)
        for label in ("中文（简体）", "英语", "日语")
    ]
    direction = InterpretationProjectLanguageDirection(
        source_language_id=languages[0].id,
        target_language_id=languages[1].id,
        required_count=2,
        source_language=languages[0],
        target_language=languages[1],
        extra_languages=[InterpretationProjectDirectionExtraLanguage(
            sequence_no=3, language_id=languages[2].id, language=languages[2],
        )],
    )

    assert direction.language_ids == [item.id for item in languages]
    assert direction.language_labels == [item.label for item in languages]
    assert direction.display == "中文（简体） ↔ 英语 ↔ 日语（2人）"


def test_resource_request_item_accepts_multilingual_and_legacy_payloads():
    first, second, third = uuid4(), uuid4(), uuid4()
    multilingual = ResourceRequestItemWrite(language_ids=[first, second, third], required_count=2)
    legacy = ResourceRequestItemWrite(source_language_id=first, target_language_id=second)

    assert multilingual.source_language_id == first
    assert multilingual.target_language_id == second
    assert legacy.language_ids == [first, second]
    with pytest.raises(ValueError, match="语种不能重复"):
        ResourceRequestItemWrite(language_ids=[first, second, first])


def test_direction_required_counts_are_required_and_summed():
    first, second, third = uuid4(), uuid4(), uuid4()
    payload = InterpretationProjectCreate(language_directions=[
        {"source_language_id": first, "target_language_id": second, "required_count": 1},
        {"source_language_id": third, "target_language_id": second, "required_count": 2},
    ])

    assert _direction_required_total(payload) == 3
    with pytest.raises(ValueError, match="每个口译方向都必须填写需求人数"):
        InterpretationProjectCreate(language_directions=[
            {"source_language_id": first, "target_language_id": second},
        ])
    with pytest.raises(ValueError):
        InterpretationProjectCreate(language_directions=[
            {"source_language_id": first, "target_language_id": second, "required_count": 0},
        ])


def test_legacy_interpretation_counts_only_use_safe_inference():
    first, second, third = str(uuid4()), str(uuid4()), str(uuid4())
    single = normalize_legacy_interpretation_intake({
        "required_interpreter_count": 3,
        "language_directions": [{"source_language_id": first, "target_language_id": second}],
    })
    evenly_known = normalize_legacy_interpretation_intake({
        "required_interpreter_count": 2,
        "language_directions": [
            {"source_language_id": first, "target_language_id": second},
            {"source_language_id": third, "target_language_id": second},
        ],
    })
    ambiguous = normalize_legacy_interpretation_intake({
        "required_interpreter_count": 3,
        "language_directions": [
            {"source_language_id": first, "target_language_id": second},
            {"source_language_id": third, "target_language_id": second},
        ],
    })

    assert single["language_directions"][0]["required_count"] == 3
    assert [item["required_count"] for item in evenly_known["language_directions"]] == [1, 1]
    assert all(item.get("required_count") is None for item in ambiguous["language_directions"])


def test_resource_request_items_keep_each_direction_count_and_reject_incomplete_history():
    first, second, third = uuid4(), uuid4(), uuid4()
    project = SimpleNamespace(language_directions=[
        SimpleNamespace(source_language_id=first, target_language_id=second, required_count=1),
        SimpleNamespace(source_language_id=third, target_language_id=second, required_count=2),
    ])

    assert [item["required_count"] for item in _interpretation_request_items(project)] == [1, 2]
    project.language_directions[1].required_count = None
    with pytest.raises(ValueError, match="人数尚未补齐"):
        _interpretation_request_items(project)


def test_resource_request_items_keep_complete_multilingual_group():
    first, second, third = uuid4(), uuid4(), uuid4()
    project = SimpleNamespace(language_directions=[
        SimpleNamespace(
            source_language_id=first,
            target_language_id=second,
            language_ids=[first, second, third],
            required_count=2,
        ),
    ])

    assert _interpretation_request_items(project) == [{
        "source_language_id": first,
        "target_language_id": second,
        "language_ids": [first, second, third],
        "required_count": 2,
    }]


def test_interpreter_requirements_and_translator_level_validation():
    payload = InterpretationProjectCreate(
        required_interpreter_count=2,
        required_interpreter_gender="女",
        required_interpretation_level="高级",
        interpreter_special_requirements="有展会经验",
        interpreter_height_requirement="165cm以上",
        interpreter_appearance_requirement="形象专业",
        interpreter_dress_requirement="商务正装",
    )
    assert payload.required_interpreter_count == 2
    assert payload.required_interpretation_level == "高级"
    assert TranslatorCreate(translator_name="测试译员", interpretation_level="中级").interpretation_level == "中级"

    with pytest.raises(ValueError, match="口译水平要求"):
        InterpretationProjectCreate(required_interpretation_level="专家级")
    with pytest.raises(ValueError):
        TranslatorCreate(translator_name="测试译员", interpretation_level="专家级")


def test_inline_project_status_validation():
    assert InterpretationProjectStatusUpdate(project_status="in_progress").project_status == "in_progress"
    assert (
        InterpretationProjectStatusUpdate(project_status="deal_pending_execution").project_status
        == "deal_pending_execution"
    )
    with pytest.raises(ValueError, match="不支持的口译项目状态"):
        InterpretationProjectStatusUpdate(project_status="unknown")


def test_progress_record_requires_note_and_accepts_node_time():
    with pytest.raises(ValueError, match="请填写具体进度"):
        InterpretationProjectStatusUpdate(
            project_status="in_progress",
            progress_only=True,
            change_note="   ",
        )

    payload = InterpretationProjectStatusUpdate(
        project_status="deal_pending_execution",
        effective_on=datetime(2026, 9, 16, 14, 30),
        progress_only=True,
        change_note="客户已确认，等待现场执行",
    )
    assert payload.change_note == "客户已确认，等待现场执行"
    assert payload.effective_on == datetime(2026, 9, 16, 14, 30)


class StatusUpdateDb:
    def __init__(self):
        self.added = []
        self.committed = False

    def add(self, row):
        self.added.append(row)

    def flush(self):
        for row in self.added:
            if row.id is None:
                row.id = uuid4()

    def commit(self):
        self.committed = True


def test_status_change_creates_timeline_record(monkeypatch):
    project = SimpleNamespace(id=uuid4(), project_status="initial_follow_up", updated_at=None)
    db = StatusUpdateDb()
    changed_by = uuid4()
    effective_on = datetime(2026, 9, 16, 15, 0)
    monkeypatch.setattr(interpretation_service, "get_interpretation_project", lambda *_args: project)
    monkeypatch.setattr(
        "project_workbench_service.ensure_active_project_responsibilities",
        lambda *_args, **_kwargs: [],
    )

    updated = interpretation_service.update_interpretation_project_status(
        db,
        project.id,
        "deal_pending_execution",
        effective_on,
        "客户已确认报价",
        changed_by,
    )

    history = next(row for row in db.added if isinstance(row, InterpretationProjectStatusHistory))
    assert updated is project
    assert project.project_status == "deal_pending_execution"
    assert history.from_status == "initial_follow_up"
    assert history.to_status == "deal_pending_execution"
    assert history.effective_on == effective_on
    assert history.change_note == "客户已确认报价"
    assert history.changed_by == changed_by
    assert db.committed is True


class LanguageUpdateQuery:
    def __init__(self, db):
        self.db = db

    def filter(self, *_args):
        return self

    def first(self):
        self.db.query_count += 1
        if self.db.query_count == 1:
            return self.db.language
        return self.db.duplicate


class LanguageUpdateDb:
    def __init__(self, language, duplicate=None):
        self.language = language
        self.duplicate = duplicate
        self.query_count = 0
        self.committed = False

    def query(self, target):
        assert target is InterpretationLanguage
        return LanguageUpdateQuery(self)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def refresh(self, _value):
        pass


def test_custom_language_can_be_renamed_and_deactivated_without_changing_id():
    language_id = uuid4()
    language = SimpleNamespace(
        id=language_id, label="吴语", is_custom=True, is_active=True,
        updated_by=None, updated_at=None,
    )
    db = LanguageUpdateDb(language)
    user = SimpleNamespace(id=uuid4())

    renamed = update_language(
        language_id,
        InterpretationLanguageUpdate(label="吴语（上海话）", is_active=False),
        db,
        user,
    )

    assert renamed.id == language_id
    assert renamed.label == "吴语（上海话）"
    assert renamed.is_active is False
    assert renamed.updated_by == user.id
    assert db.committed is True


def test_preset_language_cannot_be_renamed_or_deactivated():
    language = SimpleNamespace(
        id=uuid4(), label="英语", is_custom=False, is_active=True,
        updated_by=None, updated_at=None,
    )
    db = LanguageUpdateDb(language)

    with pytest.raises(HTTPException, match="系统预置语种不可修改或停用") as exc_info:
        update_language(
            language.id,
            InterpretationLanguageUpdate(is_active=False),
            db,
            SimpleNamespace(id=uuid4()),
        )

    assert exc_info.value.status_code == 400
    assert db.committed is False


def test_language_update_requires_at_least_one_change():
    with pytest.raises(ValueError, match="至少需要修改一项语种信息"):
        InterpretationLanguageUpdate()


class OrderQuery:
    def __init__(self, value):
        self.value = value

    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def scalar(self):
        return self.value


class OrderDb:
    def __init__(self, value=None):
        self.value = value

    def get_bind(self):
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    def query(self, *_args):
        return OrderQuery(self.value)


def test_interpretation_order_number_matches_translation_date_format_and_increments():
    now = datetime(2026, 8, 11, 10)
    assert generate_interpretation_order_no(OrderDb(), now) == "IP-260811-001"
    assert generate_interpretation_order_no(OrderDb("IP-260811-009"), now) == "IP-260811-010"


class EnsureQuery:
    def __init__(self, db, target):
        self.db = db
        self.target = target

    def filter(self, *_args):
        return self

    def first(self):
        if self.target is InterpretationProject:
            return self.db.interpretation_project
        return self.db.translation_project


class EnsureDb:
    def __init__(self):
        self.interpretation_project = None
        self.translation_project = None
        self.added = []

    def query(self, target):
        if target is TranslationProject.id:
            return EnsureQuery(self, TranslationProject)
        return EnsureQuery(self, target)

    def add(self, value):
        self.added.append(value)
        if isinstance(value, InterpretationProject):
            self.interpretation_project = value

    def flush(self):
        pass


def test_confirmed_consultation_creation_is_idempotent(monkeypatch):
    # 此处只测试重复建项；经理事务另由真实 SQLite 会话覆盖。
    monkeypatch.setattr('project_client_manager.apply', lambda *args, **kwargs: None)
    db = EnsureDb()
    consultation = SimpleNamespace(
        id=uuid4(), client_id=uuid4(), consultation_time=datetime(2026, 8, 11, 9)
    )
    monkeypatch.setattr(
        "interpretation_service.generate_interpretation_order_no",
        lambda _db: "IP-260811-001",
    )

    project, created = ensure_interpretation_project_for_consultation(db, consultation, uuid4())
    same_project, created_again = ensure_interpretation_project_for_consultation(db, consultation, uuid4())

    assert created is True
    assert created_again is False
    assert project is same_project
    assert project.project_status == "initial_follow_up"
    assert len(db.added) == 2
    audit = next(item for item in db.added if isinstance(item, ProjectOperationAudit))
    assert audit.operation_type == "create"
    assert audit.order_no == "IP-260811-001"
