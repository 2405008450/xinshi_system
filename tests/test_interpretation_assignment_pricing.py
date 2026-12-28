from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event

import interpretation_service as service
from interpretation_lifecycle import InterpretationLifecycle
from interpretation_models import InterpretationLanguage
from interpretation_schemas import InterpretationProjectCreate, InterpretationProjectUpdate
from resource_models import ResourcePerson
from tests.test_chat_participant_access import environment


@pytest.fixture
def edit_assignment(environment, monkeypatch):
    db, users = environment
    db.autoflush = False

    @event.listens_for(db, "before_flush")
    def assign_ids(session, *_):
        for row in session.new:
            if hasattr(row, "id") and row.id is None:
                row.id = uuid4()

    monkeypatch.setattr(service, "generate_interpretation_order_no", lambda *_: "IP-TEST-RATES")
    person = ResourcePerson(id=uuid4(), resource_code="RC-TEST", full_name="测试译员", status="standby")
    languages = [InterpretationLanguage(id=uuid4(), label=name, is_active=True, is_custom=False)
                 for name in ("中文（简体）", "俄语", "英语")]
    db.add_all([person, *languages])
    db.commit()
    project = service.create_interpretation_project(
        db, InterpretationProjectCreate(project_name="译员单价测试"), users[0].id)

    def save(direction, overtime_direction=None, count=1, multilingual=False):
        ids = [lang.id for lang in languages]
        chosen = ids if multilingual else ids[:2]
        directions = [dict(language_ids=chosen, required_count=count)]
        if not multilingual:
            directions.append(dict(language_ids=[ids[0], ids[2]], required_count=1))
        assignment = dict(translator_id=person.id, language_ids=chosen,
                          rates=[dict(direction=direction, amount=500, unit="天", quantity=1)])
        if overtime_direction:
            assignment.update(has_overtime=True, overtime=dict(pricing_mode="rates", amount=0,
                rates=[dict(direction=overtime_direction, amount=100, unit="小时", quantity=2)]))
        payload = InterpretationProjectUpdate(project_status=project.project_status,
            language_directions=directions, interpreter_assignments=[assignment])
        service.update_interpretation_project(db, project.id, payload, users[0].id)
        db.expire_all()
        return next(iter(db.get(InterpretationLifecycle, project.id).assignment_data.values()))

    return save


PAIR = "中文（简体） ↔ 俄语"
OTHER = "中文（简体） ↔ 英语"


def test_assignment_prices_survive_headcount_change(edit_assignment):
    assert edit_assignment(PAIR)["rates"][0]["direction"] == PAIR
    saved = edit_assignment(PAIR, PAIR, count=2)
    assert saved["rates"][0]["direction"] == saved["overtime"]["rates"][0]["direction"] == PAIR


def test_multilingual_legacy_prices(edit_assignment):
    label = PAIR + " ↔ 英语"
    legacy = label + "（1人）"
    saved = edit_assignment(legacy, legacy, count=3, multilingual=True)
    assert saved["rates"][0]["direction"] == saved["overtime"]["rates"][0]["direction"] == label


@pytest.mark.parametrize("regular,overtime,message", [
    (OTHER, PAIR, "译员组合单价"),
    (PAIR, OTHER, "译员加班费组合单价"),
])
def test_assignment_rejects_another_project_direction(edit_assignment, regular, overtime, message):
    with pytest.raises(HTTPException, match=message) as error:
        edit_assignment(regular, overtime)
    assert error.value.status_code == 422
