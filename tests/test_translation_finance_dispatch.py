"""从财务实际入口核对派稿号，避免项目列表通过而独立计价树漏读。仅内存 SQLite。"""
import inspect
from datetime import date, datetime
from uuid import uuid4

import pytest
from fastapi.params import Param
from sqlalchemy import event

from manuscript_dispatch_numbers import ensure_dispatch_numbers
from manuscript_models import ManuscriptArrangement as Line, ManuscriptDispatch as Batch
from models import Client, TranslationProject, TranslationSubOrder, Translator
from tests.test_chat_participant_access import environment
import translation_customer_finance as finance
from translation_dispatch_view import attach_dispatch_orders


@pytest.fixture
def finance_orders(environment):
    db, (actor, *_) = environment
    client = Client(id=uuid4(), client_name="测试客户", client_code="TEST123")
    project = TranslationProject(id=uuid4(), order_no="TP-260930-018", client_id=client.id,
                                 project_name="母项目", created_by=actor.id, project_status="confirmed")
    child = TranslationSubOrder(id=uuid4(), parent_project_id=project.id, status="confirmed",
                                sub_order_no=project.order_no+".001", sub_project_name=project.order_no+"_外派专检.zip")
    db.add_all([client, project, child])
    people = [Translator(id=uuid4(), translator_code=code, translator_name=f"测试译员{i}")
              for i, code in enumerate(["RC000001", "RC000189"])]
    db.add_all(people)
    lines = []
    for i, status in enumerate(["sent", "ready", "sent", "cancelled", "draft"]):
        person = people[bool(i)]
        moment = datetime(2026, 10, 4+i, 12)
        common = dict(translation_project_id=project.id, sub_order_id=child.id if i else None,
                      order_no_snapshot=child.sub_order_no if i else project.order_no,
                      status=status, created_at=moment)
        batch = Batch(id=uuid4(), confirmed_at=moment if status != "draft" else None, **common)
        line = Line(id=uuid4(), dispatch_id=batch.id, translator_id=person.id,
                    translator_name_snapshot=person.translator_name, translator_total_price=555,
                    email_body="邮件原文", recipient_email="private@example.com", **common)
        db.add_all([batch, line])
        lines.append(line)
    db.flush()
    ensure_dispatch_numbers(db, lines[:-1], actor_id=None, assigned_at=None, migration_id=uuid4())
    db.commit()
    db.expunge_all()
    params = {k: p.default.default if isinstance(p.default, Param) else p.default
              for k, p in inspect.signature(finance.page).parameters.items()}
    params.update(db=db, user=actor, limit=10, skip=0, include_payment_status=True)
    return db, params, project.id, child.id


def check_orders(root, pid, cid):
    assert root["order_no"] == "TP-260930-018"
    assert [d["dispatch_order_no"] for d in root["dispatch_orders"]] == ["RC000001-TP260930-01"]
    child, = root["children"]
    assert child["order_no"] == "TP-260930-018.001"
    assert child["project_name"] == "TP-260930-018_外派专检.zip"
    entries = child["dispatch_orders"]
    assert [(d["dispatch_order_no"], d["status"]) for d in entries] == [
        ("RC000189-TP260930-01", "ready"), ("RC000189-TP260930-02", "sent")]
    for entry in entries:
        assert entry["translation_project_id"] == str(pid) and entry["sub_order_id"] == str(cid)
        assert entry["number_record"]["previous_order_no"] == child["order_no"]
        assert entry["number_record"]["assigned_at"].endswith("+08:00")
        assert not set(entry).intersection({"recipient_email", "email_body", "translator_total_price"})


@pytest.mark.parametrize("paginate", [False, True])
def test_master_page_and_statement_picker_keep_both_dispatches(finance_orders, paginate):
    db, params, pid, cid = finance_orders
    params.update(paginate_children=paginate, count_parent_orders=paginate,
                  keyword="rc000189-tp260930-02 测试客户")
    reads = []
    def capture(_conn, _cursor, sql, *_):
        if "FROM manuscript_dispatch_number" in sql:
            reads.append(sql)
    event.listen(db.bind, "before_cursor_execute", capture)
    try:
        result = finance.page(**params)
    finally:
        event.remove(db.bind, "before_cursor_execute", capture)
    root, = result["items"]
    check_orders(root, pid, cid)
    assert result["total"] == (2 if paginate else 1)
    assert len(reads) == 1
    match, = root["matched_child_dispatch_orders"]
    assert match["dispatch_order_no"] == "RC000189-TP260930-02"
    assert finance.page(**{**params, "keyword":"RC000189-TP260930-03"})["total"] == 0  # 已取消
    assert finance.page(**{**params, "keyword":"RC000189-TP260930-99"})["total"] == 0


def test_hidden_children_and_private_financial_fields(finance_orders):
    db, params, pid, cid = finance_orders
    root = dict(id=str(pid), root_id=str(pid), children=[])
    attach_dispatch_orders(db, [root], keyword="RC000189-TP260930-02")
    assert root["matched_child_dispatch_orders"][0]["sub_order_id"] == str(cid)
    assert len(root["dispatch_orders"]) == 1
    detail = finance.detail(pid, db=db)
    check_orders(detail["item"], pid, cid)
    # 客户单据、发票和金额计算走原始财务树，不带内部译员标识。
    for raw in (finance.read(db, pid), finance.read(db, pid, invoice_only=True)):
        assert "dispatch_orders" not in str(raw["item"])
        assert "RC000189" not in str(raw["item"])
        assert raw["item"]["billing_totals"] == detail["item"]["billing_totals"]


def test_dashboard_tasks_show_only_their_own_order_and_respect_permissions(finance_orders, monkeypatch):
    from project_arrangement import ProjectArrangement
    from project_arrangement_targets import ArrangementOrderTarget
    from workbench_project_tasks import search

    db, params, pid, cid = finance_orders
    owner = params["user"]
    day = date(2026, 10, 5)
    for content in ["核对母单", "核对专检"]:
        task = ProjectArrangement(id=uuid4(), project_id=pid, assignee_id=owner.id,
                                  assigned_by=owner.id, content=content, work_date=day)
        db.add(task)
    db.flush()
    db.add(ArrangementOrderTarget(arrangement_id=task.id, sub_order_id=cid,
                                  order_no="TP-260930-018.001", project_name="专检", order_level=2))
    db.commit()
    child, = search(db, owner, day, keyword="RC000189-TP260930-02 核对")["items"]
    assert child["order_no"] == "TP-260930-018.001"
    assert [d["dispatch_order_no"] for d in child["dispatch_orders"]] == [
        "RC000189-TP260930-01", "RC000189-TP260930-02"]
    root, = search(db, owner, day, filters={"order_no": "RC000001-TP260930-01"})["items"]
    assert root["order_no"] == "TP-260930-018"
    assert len(root["dispatch_orders"]) == 1
    monkeypatch.setattr("workbench_project_tasks.user_has_permission", lambda *_: False)
    assert search(db, owner, day, keyword="RC000189")["total"] == 0
    assert all("dispatch_orders" not in row for row in search(db, owner, day)["items"])
