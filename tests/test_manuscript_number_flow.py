"""派稿编号、检索和寄送回归。仅用内存 SQLite，邮件与附件全部替身。"""
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event

import manuscript_service as service
import resource_service
from manuscript_models import (
    ManuscriptArrangement,
    ManuscriptDeliveryMilestone,
    ManuscriptDispatch,
    ManuscriptDispatchNumber,
)
from manuscript_schemas import ManuscriptDispatchCreate, ManuscriptDispatchResponse, ManuscriptReassignmentCreate
from models import TranslationProject, Translator
from resource_models import ResourcePerson
from tests.test_arrangement_order_targets import orders
from tests.test_chat_participant_access import environment
from word_count_models import WordCountMetric


@pytest.fixture
def batch(environment, monkeypatch):
    db, (owner, _, _) = environment
    db.autoflush = False
    db.expire_on_commit = True
    now = datetime(2026, 12, 16, 0, 0, 1)
    monkeypatch.setattr(service, "business_now", lambda: now)
    monkeypatch.setattr(service, "_ensure_can_manage_manuscript", lambda *_: None)
    monkeypatch.setattr(service, "_get_project_dispatch_path", lambda *_: "fixture")
    monkeypatch.setattr(resource_service, "translator_has_capability", lambda *_: True)

    # 模拟 PostgreSQL 写入时的 UUID 和时间默认值。
    @event.listens_for(db, "before_flush")
    def defaults(session, *_):
        for row in session.new:
            if isinstance(row, (ManuscriptDispatch, ManuscriptArrangement, ManuscriptDeliveryMilestone)):
                row.id = row.id or uuid4()
                row.created_at = row.updated_at = now

    root, child, _, _ = orders(db, owner)
    root.order_no = "TP-261201-005"
    child.sub_order_no = root.order_no + ".001"
    db.add(WordCountMetric(id=uuid4(), sub_order_id=child.id, dimension="company",
                           metric_type="pages", count_value=2))
    assignments = []
    for index in (1, 2):
        person = ResourcePerson(id=uuid4(), resource_code=f"RC{index:06d}", full_name=f"测试{index}")
        translator = Translator(id=uuid4(), resource_person_id=person.id, translator_name=person.full_name,
                                translator_code=person.resource_code, email1=f"test{index}@example.com")
        db.add_all([person, translator])
        assignments.append(dict(
            translator_id=translator.id,
            planned={"pages": 1},
            translation_scope=f"第{index}页",
            email_body=f"订单号：{child.sub_order_no}\n文件名：{child.sub_project_name}",
            milestones=[dict(milestone_type="final", name="全稿", sequence_no=1,
                             planned_at=datetime(2026, 12, 17, 12))],
        ))
    db.commit()
    payload = ManuscriptDispatchCreate(entity_type="suborder", translation_project_id=child.parent_project_id,
                                       sub_order_id=child.id, arrangements=assignments)
    draft = service.create_dispatch(db, payload, owner)
    assert all(row.dispatch_order_no is None for row in draft.arrangements)
    return db, owner, draft.id, payload


def test_confirm_preserves_child_order_and_searches_both_numbers(batch):
    db, owner, batch_id, payload = batch
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    data = ManuscriptDispatchResponse.model_validate(confirmed).model_dump(mode="json")
    assert data["order_no_snapshot"] == "TP-261201-005.001"
    assert {line["dispatch_order_no"] for line in data["arrangements"]} == {
        "RC000001-TP261201-01", "RC000002-TP261201-01"
    }
    for line in data["arrangements"]:
        assert line["order_no_snapshot"] == data["order_no_snapshot"]
        assert line["sub_order_id"] == str(payload.sub_order_id)
        assert line["translation_project_id"] == str(payload.translation_project_id)
        assert line["number_record"]["assigned_at"] == "2026-12-16T00:00:01+08:00"
        assert line["number_record"]["reason"] == "confirm"
        assert line["dispatch_order_no"] in line["email_body"]
        assert line["order_no_snapshot"] not in line["email_body"]
    with pytest.raises(ValueError, match="草稿批次"):
        service.confirm_dispatch(db, batch_id, owner)
    assert db.query(ManuscriptDispatchNumber).count() == 2
    db.expunge_all()
    kw = "rc000002 261201 子订单"
    results = service.list_arrangements(db, keyword=kw)
    assert [line.dispatch_order_no for line in results] == ["RC000002-TP261201-01"]
    assert len(service.list_arrangements(db, keyword=data["order_no_snapshot"])) == 2
    page = service.get_dispatch_page(db, keyword=kw, current_user=owner)
    assert [row.id for row in page["items"]] == [batch_id]
    for descriptor, expected in [
        ({"op": "contains", "value": "rc000001 tp261201"}, 1),
        ({"op": "contains", "value": "rc000003"}, 0),
        ({"op": "is_empty"}, 0),
    ]:
        assert service.get_dispatch_page(
            db, current_user=owner, field_filters={"dispatch_order_no": descriptor}
        )["total"] == expected


def test_reassignment_preserves_prior_number_and_uses_replacement_sequence(batch, monkeypatch):
    db, owner, batch_id, payload = batch
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    first_line = next(row for row in confirmed.arrangements if row.translator_id == payload.arrangements[0].translator_id)
    previous = first_line.dispatch_order_no
    third = ResourcePerson(id=uuid4(), resource_code="RC000003", full_name="测试3")
    translator = Translator(id=uuid4(), resource_person_id=third.id, translator_name=third.full_name,
                            translator_code=third.resource_code, email1="test3@example.com")
    db.add_all([third, translator])
    db.flush()
    request = ManuscriptReassignmentCreate(
        reason="测试改派", expected_updated_at=first_line.updated_at,
        replacement=payload.arrangements[0].model_copy(update={"translator_id": translator.id}),
    )
    updated, replacement_id = service.reassign_arrangement(db, batch_id, first_line.id, request, owner)
    original = next(row for row in updated.arrangements if row.id == first_line.id)
    replacement = next(row for row in updated.arrangements if row.id == replacement_id)
    assert original.status == "cancelled"
    assert original.dispatch_order_no == previous
    assert replacement.number_record.reason == "reassign"
    assert replacement.dispatch_order_no == "RC000003-TP261201-01"
    assert replacement.dispatch_order_no in replacement.email_body
    assert replacement.reassigned_from_arrangement_id == original.id
    assert replacement.order_no_snapshot == original.order_no_snapshot
    # 第二位译员仍然有效，不能借整个新批次再占一个号。
    with pytest.raises(ValueError, match="RC000002-TP261201-01"):
        service.create_dispatch(db, payload, owner)
    assert db.query(ManuscriptDispatch).count() == 1
    monkeypatch.setattr(service, "business_now", lambda: datetime(2026, 12, 17, 0, 0))
    # 第一位译员已被改派，其已取消的历史编号仍保留。
    single = payload.model_copy(update={"arrangements": payload.arrangements[:1]})
    next_day = service.confirm_dispatch(db, service.create_dispatch(db, single, owner).id, owner)
    assert [row.dispatch_order_no for row in next_day.arrangements] == ["RC000001-TP261201-02"]
    assert all(row.number_record.assigned_at.day == 17 for row in next_day.arrangements)
    with pytest.raises(ValueError, match="RC000001-TP261201-02"):
        service.reassign_arrangement(db, batch_id, replacement.id, ManuscriptReassignmentCreate(
            reason="不得跨批次重复改派", expected_updated_at=replacement.updated_at,
            replacement=payload.arrangements[0]), owner)
    assert db.get(ManuscriptArrangement, replacement.id).status == "ready"


@pytest.mark.parametrize("status", ["ready", "failed", "sent"])
def test_duplicate_drafts_cannot_issue_another_number_or_change_file(batch, status):
    from models import TranslationSubOrder
    db, owner, batch_id, payload = batch
    one = payload.model_copy(update={"arrangements": payload.arrangements[:1]})
    other_draft = service.create_dispatch(db, one, owner)
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    line = next(a for a in confirmed.arrangements if a.translator_id == one.arrangements[0].translator_id)
    line.status = status
    db.commit()
    original = db.get(TranslationSubOrder, one.sub_order_id).sub_project_name
    with pytest.raises(ValueError, match="RC000001-TP261201-01"):
        service.create_dispatch(db, one.model_copy(update={"file_name": "不应覆盖.zip"}), owner)
    with pytest.raises(ValueError, match="RC000001-TP261201-01"):
        service.confirm_dispatch(db, other_draft.id, owner)
    assert db.get(TranslationSubOrder, one.sub_order_id).sub_project_name == original
    assert db.get(ManuscriptDispatch, other_draft.id).status == "draft"
    assert db.query(ManuscriptDispatchNumber).count() == 2
    if status == "sent":
        assert service.send_arrangement(db, line.id, owner).dispatch_order_no == "RC000001-TP261201-01"


def test_duplicate_legacy_pending_line_cannot_be_sent_again(batch):
    db, owner, batch_id, payload = batch
    other = service.create_dispatch(db, payload, owner)
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    for row in confirmed.arrangements:
        row.status = "sent"
    other.status = "ready"
    other.confirmed_at = confirmed.confirmed_at
    for row in other.arrangements:
        row.status = "ready"
    line_id = other.arrangements[0].id
    db.commit()
    with pytest.raises(ValueError, match="已发送"):
        service.send_arrangement(db, line_id, owner)
    assert db.query(ManuscriptDispatchNumber).count() == 2


def test_batch_preview_zip_and_retry_keep_each_resource_number(batch, monkeypatch):
    db, owner, batch_id, _ = batch
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    numbers = {row.recipient_email: row.dispatch_order_no for row in confirmed.arrangements}
    preview = service.get_arrangement_mail_preview(db, confirmed.arrangements[0].id)
    assert preview["dispatch_order_no"] in preview["body"]
    assert preview["dispatch_order_no"] in preview["body_html"]
    assert confirmed.order_no_snapshot not in preview["body"]
    sent = []

    def send(**mail):
        sent.append(mail)
        if len(sent) == 1:
            raise RuntimeError("模拟发送失败")
        return SimpleNamespace(delivery_recipient=mail["recipient_email"], delivery_mode="test",
                               message_id=mail["message_id"])

    monkeypatch.setattr(service, "send_plain_text_email", send)
    monkeypatch.setattr(service, "_manuscript_smtp_settings", lambda: SimpleNamespace(sender_email="mock@example.com"))
    monkeypatch.setattr(service, "build_manuscript_path_archive", lambda *_, **kw: kw["filename_stem"])
    monkeypatch.setattr(service, "validate_manuscript_mail_size", lambda *_: None)
    _, ok, failed, _ = service.send_dispatch(
        db, batch_id, owner, body_override=preview["body"] + "\n补充要求",
        subject_override="测试 " + preview["dispatch_order_no"]
    )
    assert (ok, failed) == (1, 1)
    _, ok, failed, skipped = service.send_dispatch(db, batch_id, owner)
    assert (ok, failed, skipped) == (1, 0, 1)
    assert sent[0]["recipient_email"] == sent[-1]["recipient_email"]
    for mail in sent:
        expected = numbers[mail["recipient_email"]]
        assert expected in mail["body"] and expected in mail["html_body"]
        assert mail["attachments"] == [expected]
        for other in set(numbers.values()) - {expected}:
            assert other not in mail["body"] + mail["html_body"] + mail["subject"]
    assert db.query(ManuscriptDispatchNumber).count() == 2


def test_distinct_projects_group_by_project_date_not_assignment_time(batch):
    db, owner, batch_id, payload = batch
    service.confirm_dispatch(db, batch_id, owner)
    for order_no, expected in [
        ("TP-261201-084", "RC000001-TP261201-02"),
        ("TP-261202-005", "RC000001-TP261202-01"),
    ]:
        project = TranslationProject(id=uuid4(), order_no=order_no, project_name="测试.pdf",
                                     project_status="confirmed", created_by=owner.id)
        db.add(project)
        db.flush()
        parent = ManuscriptDispatchCreate(entity_type="project", translation_project_id=project.id,
                                          arrangements=payload.arrangements[:1])
        confirmed = service.confirm_dispatch(db, service.create_dispatch(db, parent, owner).id, owner)
        assert confirmed.arrangements[0].dispatch_order_no == expected
        assert confirmed.arrangements[0].order_no_snapshot == order_no
        assert confirmed.arrangements[0].sub_order_id is None


def test_old_unmigrated_line_is_numbered_before_first_send(batch, monkeypatch):
    db, owner, batch_id, _ = batch
    draft = db.get(ManuscriptDispatch, batch_id)
    draft.status = "ready"
    draft.confirmed_at = datetime(2026, 12, 16, 15, 0)
    for line in draft.arrangements:
        line.status = "ready"
    line_id = draft.arrangements[0].id
    db.commit()
    monkeypatch.setattr(service, "business_now", lambda: datetime(2026, 12, 18, 12, 0))
    monkeypatch.setattr(service, "_manuscript_smtp_settings", lambda: SimpleNamespace(sender_email="mock@example.com"))
    monkeypatch.setattr(service, "build_manuscript_path_archive", lambda *_, **kw: kw["filename_stem"])
    monkeypatch.setattr(service, "validate_manuscript_mail_size", lambda *_: None)
    messages = []

    def send(**mail):
        messages.append(mail)
        return SimpleNamespace(delivery_recipient=mail["recipient_email"], delivery_mode="test",
                               message_id=mail["message_id"])

    monkeypatch.setattr(service, "send_plain_text_email", send)
    sent = service.send_arrangement(
        db, line_id, owner, body_override="订单号：TP-261201-005.001",
        body_html="<p>订单号：TP-261201-005.001</p>"
    )
    assert sent.number_record.reason == "backfill"
    assert sent.number_record.assigned_at.date() == draft.confirmed_at.date()
    assert sent.number_record.previous_order_no == "TP-261201-005.001"
    assert sent.dispatch_order_no.endswith("-TP261201-01")
    assert len(messages) == 1
    assert messages[0]["attachments"] == [sent.dispatch_order_no]
    for key in ("body", "html_body"):
        assert sent.dispatch_order_no in messages[0][key]
        assert sent.order_no_snapshot not in messages[0][key]


def test_historical_mail_html_and_custom_body_use_correct_order_no():
    number = "RC000001-TP261201-01"
    html = "<p>订单号：<strong>TP-261201-005.001</strong></p><p>文件名：TP-261201-005.001.pdf</p>"
    assert service._numbered_mail_body(html, number, order_no="TP-261201-005.001", html=True) == (
        f"<p>订单号：<strong>{number}</strong></p><p>文件名：TP-261201-005.001.pdf</p>"
    )
    assert service._numbered_mail_body("请按时交稿。", number) == f"派稿单号：{number}\n请按时交稿。"


@pytest.mark.parametrize("html", [False, True])
def test_mail_updates_only_the_identified_dispatch_field(html):
    number, source = "RC000189-TP260930-02", "TP-260930-018.001"
    def render(text):
        return service.plain_text_to_html(text) if html else text

    def update(body):
        return service._numbered_mail_body(body, number, order_no=source, html=html)

    header = "测试译员您好：\n\n现安排您处理以下稿件：\n"
    detail = (f"\n项目名称：TP-260930-018_外派专检.zip\n项目订单号：{source}\n"
              f"订单号：{source}\n订单号：ABC\n订单号：{source}.pdf\n原派稿单号：{source}")
    legacy = render(header + f"订单号：{source}" + detail)
    expected = render(header + f"订单号：{number}" + detail)
    assert update(legacy) == expected == update(expected)
    # 明确的派稿字段优先，其他未标明用途的同号字段不改。
    for label in ("派稿单号", "派稿订单号", "外派订单号"):
        body = f"订单号：{source}\n{label}：确认后自动生成" + detail
        assert update(render(body)) == render(body.replace("确认后自动生成", number))
    for text in [f"订单号：{source}.pdf", "订单号：TP-260930-018", f"附件：{number}.zip",
                 f"其他项目\n订单号：{source}", "订单号：ABC", "派稿单号：客户提供的编号"]:
        assert update(render(text)) == render(f"派稿单号：{number}\n" + text)


def test_batch_mail_preserves_reference_numbers_and_filenames(batch, monkeypatch):
    db, owner, batch_id, _ = batch
    confirmed = service.confirm_dispatch(db, batch_id, owner)
    sample = confirmed.arrangements[0].dispatch_order_no
    numbers = {row.recipient_email: row.dispatch_order_no for row in confirmed.arrangements}
    detail = f"\n订单号：{confirmed.order_no_snapshot}\n文件：{sample}.zip\n参考单号：{sample}"
    sent = []

    def send(**mail):
        sent.append(mail)
        return SimpleNamespace(delivery_recipient=mail["recipient_email"], delivery_mode="test",
                               message_id=mail["message_id"])

    monkeypatch.setattr(service, "send_plain_text_email", send)
    monkeypatch.setattr(service, "_manuscript_smtp_settings", lambda: SimpleNamespace(sender_email="mock@example.com"))
    monkeypatch.setattr(service, "build_manuscript_path_archive", lambda *_, **kw: kw["filename_stem"])
    monkeypatch.setattr(service, "validate_manuscript_mail_size", lambda *_: None)
    _, ok, failed, _ = service.send_dispatch(
        db, batch_id, owner, body_override=f"派稿单号：{sample}" + detail, subject_override=f"派稿 {sample} {sample}.zip"
    )
    assert (ok, failed) == (2, 0)
    for mail in sent:
        current = numbers[mail["recipient_email"]]
        assert mail["body"] == f"派稿单号：{current}" + detail
        assert mail["subject"] == f"派稿 {current} {sample}.zip"
        assert service.plain_text_to_html(mail["body"]) in mail["html_body"]
