"""笔译派稿号历史迁移，仅使用内存 SQLite。"""
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select, text

from business_numbering import BusinessNumberDeletionHistory
from manuscript_dispatch_numbers import ensure_dispatch_numbers, project_day, numbers_ready
from manuscript_models import ManuscriptArrangement as Line, ManuscriptDispatch as Batch
from manuscript_models import ManuscriptDispatchNumber as Number
from models import TranslationProject, TranslationSubOrder, Translator
from resource_models import ResourcePerson
from talent_edit_audit import TalentEditLog
from tests.test_chat_participant_access import environment
from tools import apply_manuscript_dispatch_number_migration as migration


@pytest.fixture
def history(environment, monkeypatch):
    db, _ = environment
    assert db.get_bind().dialect.name == "sqlite"
    Number.__table__.drop(db.connection())
    monkeypatch.setattr(migration, "_fresh_codes", lambda db, count: ["RC000010"] if count == 1 else [])
    person = ResourcePerson(id=uuid4(), resource_code="T_legacy", full_name="测试人员")
    translator = Translator(id=uuid4(), resource_person_id=person.id, translator_code=person.resource_code)
    project = TranslationProject(id=uuid4(), order_no="TP-261201-007")
    child = TranslationSubOrder(id=uuid4(), parent_project_id=project.id, sub_order_no=project.order_no + ".002")
    db.add_all([person, translator, project, child])
    lines = []
    for n, status in enumerate(["sent", "cancelled", "ready", "draft"]):
        moment = datetime(2026, 12, 16, 15, 9) + timedelta(days=n)
        header = dict(translation_project_id=project.id, sub_order_id=child.id,
                      order_no_snapshot=child.sub_order_no, status=status, created_at=moment)
        batch = Batch(id=uuid4(), confirmed_at=None if status == "draft" else moment + timedelta(seconds=1),
                      **header)
        line = Line(id=uuid4(), dispatch_id=batch.id, translator_id=translator.id,
                    translator_total_price=25, email_body="原始邮件", **header)
        db.add_all([batch, line])
        lines.append(line)
    db.commit()
    return db, person.id, translator.id, [line.id for line in lines]


def test_replay_history_preserves_projects_audit_and_retires_old_number(history, tmp_path):
    db, pid, tid, ids = history
    assert not numbers_ready(db)
    preview = migration.inventory(db)[0]
    assert (preview["draft"], preview["pending"], preview["legacy_resources"]) == (1, 3, 1)
    result = migration.migrate(db, preview["digest"], tmp_path)
    db.commit()
    db.expire_all()
    assert result["inserted"] == 3 and result["numbered"] == 3
    assert db.get(ResourcePerson, pid).resource_code == db.get(Translator, tid).translator_code == "RC000010"
    log = db.query(BusinessNumberDeletionHistory).one()
    assert log.number == "T_legacy" and log.snapshot["replacement_code"] == "RC000010"
    assert db.query(TalentEditLog).one().changes["resource_code"]["before"] == "T_legacy"
    assert [db.get(Line, key).dispatch_order_no for key in ids] == [
        "RC000010-TP261201-01", "RC000010-TP261201-02", "RC000010-TP261201-03", None,
    ]
    for key in ids[:3]:
        line = db.get(Line, key)
        assert line.order_no_snapshot == line.number_record.previous_order_no == "TP-261201-007.002"
        assert line.number_record.reason == "backfill" and line.number_record.sub_order_id == line.sub_order_id
        assert line.email_body == "原始邮件" and line.translator_total_price == 25
    assert migration.migrate(db, result["digest"], tmp_path)["inserted"] == 0
    assert db.query(BusinessNumberDeletionHistory).count() == 1
    assert db.query(Number).count() == 3
    backup, = tmp_path.glob("*.dump")
    assert json.loads(backup.read_text(encoding="utf-8"))["resources"][0]["code"] == "T_legacy"


def test_drift_and_failure_leave_no_partial_changes(history, tmp_path, monkeypatch):
    db, pid, tid, _ = history
    with pytest.raises(ValueError, match="重新预检"):
        migration.migrate(db, "mismatch", tmp_path)
    assert not inspect(db.connection()).has_table(Number.__tablename__)
    def fail(*args, **kwargs):
        raise ValueError("模拟发号失败")
    monkeypatch.setattr(migration, "ensure_dispatch_numbers", fail)
    with pytest.raises(ValueError, match="模拟发号失败"):
        migration.migrate(db, migration.inventory(db)[0]["digest"], tmp_path)
    db.rollback()
    assert db.get(ResourcePerson, pid).resource_code == db.get(Translator, tid).translator_code == "T_legacy"
    assert db.query(BusinessNumberDeletionHistory).count() == db.query(TalentEditLog).count() == 0


def test_delete_does_not_recycle_and_repeat_does_not_change_number(history, tmp_path):
    db, _, _, ids = history
    db.connection().execute(text("PRAGMA foreign_keys=ON"))
    migration.migrate(db, migration.inventory(db)[0]["digest"], tmp_path)
    db.commit()
    latest = db.get(Line, ids[2])
    number = latest.dispatch_order_no
    stamp = datetime(2026, 12, 20, 17, tzinfo=timezone.utc)
    assert ensure_dispatch_numbers(db, [latest], actor_id=None, assigned_at=stamp) == []
    db.delete(latest)
    db.commit()
    db.expire_all()
    saved = db.scalar(select(Number).where(Number.dispatch_order_no == number))
    assert saved.arrangement_id is None and saved.original_arrangement_id == ids[2]
    new = db.get(Line, ids[3])
    new.status = "ready"
    ensure_dispatch_numbers(db, [new], actor_id=None, assigned_at=stamp)
    assert new.dispatch_order_no == "RC000010-TP261201-04"
    assert new.number_record.assigned_at.day == 21


def test_validates_original_project_date():
    assert project_day("TP-20261216-007.001.002") == project_day("TP-261216-005")
    for value in ("", "IP-261216-005", "TP-261332-001"):
        with pytest.raises(ValueError, match="日期"):
            project_day(value)


def test_talent_history_search_and_workbench_share_the_same_line_numbers(history, tmp_path, monkeypatch):
    from resource_service import get_talent_project_history_page, _project_situation_condition
    from workflow_crud import _apply_translator_execution

    # 配对标注依赖 PostgreSQL JSONB @>，本用例只验笔译派稿。
    monkeypatch.setattr("annotation_paired_service.talent_participations", lambda *_: [])
    db, pid, _, ids = history
    migration.migrate(db, migration.inventory(db)[0]["digest"], tmp_path)
    db.commit()
    db.expunge_all()
    match = "rc000010-tp261201-03"
    assert db.scalars(select(ResourcePerson.id).where(
        _project_situation_condition(match, with_numbers=True)
    )).all() == [pid]
    row, = get_talent_project_history_page(db, pid, keyword=match)["items"]
    assert row["order_no"] == "TP-261201-007.002"
    assert row["dispatch_order_nos"] == [f"RC000010-TP261201-0{i}" for i in (1, 3)]
    cancelled = "RC000010-TP261201-02"
    assert not get_talent_project_history_page(db, pid, keyword=cancelled)["items"]
    assert not db.scalars(select(ResourcePerson.id).where(
        _project_situation_condition(cancelled, with_numbers=True)
    )).all()
    assert db.get(Line, ids[1]).dispatch_order_no == cancelled
    lines = [db.get(Line, key) for key in ids[:3]]
    project = db.get(TranslationProject, lines[0].translation_project_id)
    child = db.get(TranslationSubOrder, lines[0].sub_order_id)
    task = dict(project_type="translation", translation_project_id=project.id, sub_order_id=child.id,
                entity_type="suborder", current_stage_role_code="project_assistant")
    _apply_translator_execution([task], [project], [child], lines)
    entries = task["translator_execution"]["items"][0]["assigned_translators"]
    assert [item["dispatch_order_no"] for item in entries] == row["dispatch_order_nos"]
